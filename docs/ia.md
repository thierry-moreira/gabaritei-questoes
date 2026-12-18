# Documentação Técnica: IA com BYOK (Bring Your Own Key)

## Visão Geral

O app do aluno **não tem chave de IA própria**: cada aluno usa a **própria chave de API** (OpenAI, Google Gemini ou Anthropic), configurada em **Configurações da conta → Inteligência Artificial**. O dev configura a dele pela própria UI, como qualquer aluno — a antiga `OPENAI_API_KEY` do `.env` não existe mais.

| Camada | Arquivo | Responsabilidade |
|---|---|---|
| Provedores | `provedores_ia.py` | Listas oficiais de modelos, dispatch por provedor, pings de validação, tradução de payload/imagens |
| Contexto legal | `legislacao.py` | Recuperação **fail-open** de trechos curados (RPC `buscar_legislacao`) para grounding contra alucinação de dispositivos legais |
| Armazenamento local | `banco_local.py` | SQLite em `GABARITEI_LOCAL_DIR` com a chave cifrada via **DPAPI** |
| UI + endpoints | `rotas/conta.py` + `templates/aluno/conta.html` | Card de configuração, `POST /api/ia/config`, `POST /api/ia/config/remover` |
| Consumo | `rotas/questao.py` | `/api/ia_explica` e `/api/ia/gerar_estudo` chamam `chamar_ia()` |

## O que NÃO muda (congelado)

- **System prompts** byte a byte — continuam definidos nas rotas. Exceção **condicional**: com contexto legislativo recuperado (seção abaixo), um bloco é *anexado* ao system prompt da `/api/ia_explica`; sem contexto, o prompt é literalmente o congelado.
- `/api/ia_explica`: `temperature=0.0, top_p=0.1, presence_penalty=0.0, frequency_penalty=0.0`.
- `/api/ia/gerar_estudo`: `TEMPERATURE_GPT = 0.3`.
- Caches e persistência no Supabase preservados: `explicacoes_ia` (global por questão), `ia_cache_estudo` (global por questão+tipo), `resumos_estudo`/`flashcards` (por aluno). A gravação dos caches globais passa pela Edge Function `secure-global-write` (ver `docs/banco_dados.md`), que valida o JWT do aluno e o rate limit; uma falha no cache nunca impede a entrega do conteúdo gerado.

## Sanitização de HTML, Markdown e fórmulas

- Explicações, resumos e flashcards gerados passam por `sanitizacao.sanitizar_html_rico` (`nh3`) antes da gravação. Essa defesa não depende das instruções do prompt.
- Todo Markdown/HTML dinâmico no navegador passa por `static/js/sanitizacao.js` e DOMPurify antes de `innerHTML`; mensagens sem necessidade de HTML usam `textContent` ou DOM seguro.
- A allowlist preserva formatação necessária (`b`, `strong`, `mark`, listas, tabelas, imagens e links HTTP/HTTPS), removendo scripts, handlers, URLs perigosas e conteúdo ativo. Se uma biblioteca não carregar, a saída degrada para texto escapado.
- O KaTeX usa a versão 0.19.1, com `trust: false`, e só processa o DOM já sanitizado. Enunciados, alternativas e textos de apoio ricos usam o filtro Jinja `rich_html`.

## Contexto legislativo (RAG leve)

Para o modelo não alucinar (nem citar revogados) dispositivos legais, a `/api/ia_explica` recupera trechos do corpus curado `legislacao_artigos` e os injeta no prompt antes de gerar:

- **Recuperação**: `legislacao.recuperar_legislacao(enunciado, id_subtopico=...)` → RPC `buscar_legislacao` — busca **lexical/estruturada** (FTS em português em duas passadas — AND e fallback OR ranqueado — + escopo taxonômico obrigatório: com tópico resolvido, somente artigos desse tópico; sem tópico, mas com matéria, somente artigos da matéria; FTS global apenas em chamadas sem qualquer taxonomia. Tópico sem corpus ou sem acerto lexical devolve lista vazia, nunca legislação de outra matéria), **sem embeddings**: legislação é altamente lexical ("art. 117 Lei 8.112") e a camada BYOK não tem API de embeddings compatível entre OpenAI, Gemini e Anthropic. Máx. 5 trechos × 1.500 caracteres; enunciado limpo de HTML antes da busca.
- **Fail-open**: qualquer falha (RPC inexistente, rede, enunciado curto demais) devolve lista vazia e a geração segue **idêntica** ao fluxo sem RAG — uma chamada única, sem retry, propositadamente (o contrato é enriquecimento, não dependência).
- **Prompt**: com contexto, o bloco `CONTEXTO LEGISLATIVO OFICIAL` é anexado ao system prompt (regras: citar **apenas** dispositivos transcritos no contexto; o `textos_base` da banca prevalece; `VIGÊNCIA ENCERRADA` mantém o Alerta de Desatualização) e os trechos entram no prompt do usuário sob "Contexto legislativo oficial". Sem contexto, prompts permanecem os congelados.
- **Auditoria**: IDs/referências dos trechos usados são enviados junto do cache global (`explicacoes_ia.contexto_legislacao`, jsonb, gravação via Edge Function `secure-global-write`). Linhas antigas ficam `NULL` (geradas sem contexto); para regerar uma com RAG, o painel apaga a linha e o próximo aluno com chave gera de novo.
- **Custo**: o retrieval é **uma única query PostgREST por geração inédita**, amortizada pelo cache global — paga por 1 aluno, servida a todos.
- **Falha no cache**: se a Edge Function não conseguir gravar (rate limit, schema antigo, indisponibilidade), o cache é apenas ignorado — a explicação já gerada é devolvida normalmente ao aluno.
- **Ingestão**: exclusiva do painel administrativo (service_role) — ver `docs/migrations/legislacao_busca.sql`; o app do aluno só consulta.

## Feedback das respostas da IA (triagem humana)

Toda resposta gerada (explicação, resumo ou flashcard) tem um botão 🚩 que abre o reporte de problema (`POST /api/feedback_ia` → tabela `feedbacks_ia`, relato anônimo com blocklist local). A gravação passa pela Edge Function `secure-global-write` (operação `feedback_ai`), que valida o JWT do aluno, o motivo, a questão publicada e o rate limit de 10 feedbacks/hora antes de inserir com `service_role` — `anon`/`authenticated` não têm INSERT direto na tabela. A triagem acontece no painel admin, na seção "Respostas da IA" da página de feedbacks, com a ação-chave **Invalidar cache**: apaga a resposta cacheada (`explicacoes_ia`/`ia_cache_estudo`) para a próxima geração recriar o conteúdo do zero — a correção do conteúdo é sempre regenerar, nunca editar o cache à mão. Motivos aceitos: `conteudo_incorreto`, `citacao_legal`, `desatualizado`, `formatacao`, `outro`.

## Modelos pré-configurados (`PROVEDORES`)

| Provedor | Modelos (nesta ordem) | Padrão pré-selecionado |
|---|---|---|
| **OpenAI** | `gpt-6.1-sol` · `gpt-5.6-luna` · `gpt-5.6-terra` · `gpt-6-sol` · `gpt-5.2-2025-12-11` · `gpt-5-2025-08-07` · `gpt-5.4-2026-03-05` | `gpt-5.6-luna` |
| **Google Gemini** | `gemini-4-argon` · `gemini-3.8-flash` · `gemini-3.1-pro-preview` · `gemini-3.5-flash-lite` | `gemini-4-argon` |
| **Anthropic Claude** | `claude-haiku-5-5` · `claude-sonnet-5-5` | `claude-sonnet-5-5` |

Além das listas, o aluno pode digitar um **modelo personalizado** (valores futuros mudam de ID rápido).

## Transporte por provedor

- **OpenAI**: SDK `openai` oficial; role `developer` (como sempre foi).
- **Google Gemini**: endpoint **OpenAI-compatível** do Google (`/v1beta/openai/`) — mesmo SDK, trocando apenas `base_url`; role convertida para `system`.
- **Anthropic**: Messages API **nativa** via `requests` (não existe compat OpenAI); `max_tokens=8192`; imagens são baixadas e convertidas para base64 (limite 8 MB; falha individual → gera sem a imagem, como o fluxo já tolera).

Parâmetros não suportados por um **provedor** são omitidos com log (ex.: `presence_penalty`/`frequency_penalty` não existem na Anthropic **nem no endpoint OpenAI-compat do Gemini** — que aceita apenas `temperature`/`top_p` e rejeita os penalties com 400 `Unknown name "frequency_penalty": Cannot find field`; ver `_PARAMETROS_SUPORTADOS`).

### Modelos de raciocínio (família gpt-5/6) e parâmetros de sampling

Os modelos de raciocínio da OpenAI (`gpt-5.6-luna`, `gpt-6.1-sol` etc.) **não aceitam parâmetros de sampling** — a API rejeita `temperature`/`top_p`/penalties com 400 `unsupported_value` ("Only the default (1) value is supported"). Nesses modelos o determinismo pedagógico não vem do `temperature`, e sim da própria cadeia de raciocínio — por isso a OpenAI os removeu.

**Como a camada lida:** os parâmetros calibrados são **sempre enviados na 1ª tentativa** (congelamento preservado); se o modelo rejeitar um deles (o erro traz o `param` exato), a camada o remove e **repete a chamada** (máx. 2 repetições) com o default do modelo. Modelos que aceitam sampling (família gpt-4o, antigos e futuros) continuam recebendo exatamente a configuração calibrada. O mesmo mecanismo defensivo cobre o caminho REST da Anthropic (`_param_rejeitado` + loop de tentativas).

## Segurança da chave

1. **Nunca no Supabase** — a chave só sai da máquina em direção ao próprio provedor escolhido.
2. **Nunca em plaintext em disco (Windows)** — o SQLite guarda um blob **DPAPI** (`CryptProtectData` via `ctypes`, sem dependências): só o mesmo usuário do Windows decifra. Fora do Windows: fallback base64 com aviso no log.
3. **Nunca em logs**; endpoints devolvem apenas a máscara (`sk-1…5555` via `mascarar_chave`).
4. **Por usuário logado** (`config_ia.id_usuario` é PK) — contas distintas na mesma máquina ficam isoladas.
5. Reset dos dados e exclusão da conta apagam também a config local (LGPD).

## "Salvar e testar" (validação sem custo)

`testar_chave()` faz 2 **GETs gratuitos**: listar `/models` e recuperar `/models/{modelo}` — valida chave **e** modelo sem gastar tokens. Erros mapeados: 401/403 → chave inválida; 404 → modelo inválido.

## Erros amigáveis (`ErroIA.codigo`)

`sem_config`, `chave_invalida`, `modelo_invalido`, `rate_limit`, `falha_rede`, `resposta_vazia`, `sem_credito`.

**Falta de crédito:** a Anthropic responde **402 `billing_error`** (a API não tem free tier — a chave exige créditos ativos no Console) e a OpenAI usa `429 insufficient_quota`. Ambos são traduzidos para uma mensagem clara ("Sua conta no provedor está sem créditos/billing ativo...") — tanto no "Salvar e testar" quanto na geração.

## Custos

Cada geração é cobrada na conta do próprio aluno no provedor. Os caches globais (`explicacoes_ia`, `ia_cache_estudo`) reduzem drasticamente o custo coletivo: a primeira geração de uma questão é paga por um aluno; todos os demais pegam do cache — **inclusive alunos sem chave configurada**. Os caches (global e do próprio caderno) são consultados **antes** do check de BYOK: sem chave, o aluno ainda recebe qualquer explicação/resumo/flashcard já presente no banco; apenas **gerações inéditas** exigem a chave (e respondem com mensagem tratada + atalho para Configurações da conta).
