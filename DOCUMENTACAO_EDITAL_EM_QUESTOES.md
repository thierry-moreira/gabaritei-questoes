# Edital em Questões — registro histórico da implementação anterior à v2

> **Documento histórico:** descreve o código e o catálogo analisados em **13/12/2026**, antes da implementação do Edital em Questões v2. Não representa o funcionamento atual. Consulte [`docs/EDITAL_EM_QUESTOES_V2.md`](docs/EDITAL_EM_QUESTOES_V2.md) para a arquitetura vigente.
>
> Documento de engenharia reversa do código-fonte e do catálogo do Supabase.  
> Data da análise: **13/12/2026**.  
> Escopo: criação, listagem, estudo, resposta, avanço adaptativo, dashboard, exclusão, segurança e integrações.

## 1. Resumo executivo

O Edital em Questão é um **ciclo de questões adaptativo por matéria e tópico**. O aluno escolhe matérias e assuntos; o backend mantém um ponteiro para o tópico atual, define uma meta de questões e usa o desempenho acumulado para escolher os próximos assuntos.

A implementação analisada tinha estas características:

- Flask renderiza páginas Jinja; não é uma SPA.
- O navegador usa `fetch` para carregar tópicos no cadastro e enviar respostas. Para obter outra questão, recarrega a página inteira.
- O algoritmo usa regras matemáticas e sorteio ponderado em Python. **Não há IA na escolha do ciclo**, apesar de o dashboard exibir “Gerido por IA”.
- As quatro tabelas próprias são `editais_ciclo`, `editais_materias`, `editais_topicos` e `editais_progresso`.
- A resposta também grava em `historico_respostas`, integrando-se ao histórico global do aluno.
- Somente questões globalmente inéditas são oferecidas pelo ciclo.
- As escritas são várias chamadas PostgREST independentes, **sem transação única**.
- **Bloqueador atual:** `rotas/edital.py` chama a RPC `increment`, mas nenhuma função com esse nome existe no catálogo do banco consultado. A consequência esperada é falha ao avançar o ciclo. Este documento descreve o algoritmo codificado e separa essa inferência da observação estática.

## 2. Evidências e limites da análise

Foram examinados:

1. Código-fonte de backend, templates, JavaScript e CSS.
2. Documentação e migrations versionadas.
3. Catálogo somente leitura do projeto Supabase **Projeto Gabaritei Questões**: colunas, constraints, índices, policies, funções e definição da view.
4. Busca por testes da funcionalidade em `tests`.
5. Verificação de sintaxe dos dois JavaScripts específicos.

Não foram executadas respostas, criação ou exclusão de editais no banco, nem teste de ponta a ponta no navegador. Portanto, falhas decorrentes da RPC ausente são uma **consequência técnica esperada**, não um evento observado em runtime. Artefatos duplicados em `build_backend` e `dist_backend` ficaram fora do escopo.

## 3. Arquitetura e fluxo geral

```mermaid
flowchart LR
    U[Aluno] --> B[Jinja + JavaScript no navegador]
    B -->|GET/POST HTTP| F[Flask - blueprint edital]
    B -->|GET /api/topicos/:id| A[Blueprint api]
    B -->|IA, comentários e feedback| Q[Blueprint questao]
    F --> S[safe_execute]
    A --> S
    S -->|Supabase SDK / PostgREST| DB[(PostgreSQL Supabase)]
    F -->|Auth do Flask| L[aluno_required]
    DB -->|JWT + RLS owner-only| DB
```

O blueprint é criado em `rotas/edital.py` e registrado em `app.py`. O Supabase usa `SUPABASE_ANON_KEY` mais o JWT do aluno; a autorização efetiva das linhas ocorre por RLS.

## 4. Mapa dos arquivos

| Responsabilidade | Arquivo |
|---|---|
| Rotas e algoritmo adaptativo | [`rotas/edital.py`](E:/Programação/gabaritei-questoes/rotas/edital.py) |
| Registro do blueprint | [`app.py`](E:/Programação/gabaritei-questoes/app.py) |
| Cliente Supabase e autenticação | [`banco_dados_aluno.py`](E:/Programação/gabaritei-questoes/banco_dados_aluno.py) |
| Retry das queries e proteção de aluno | [`utils.py`](E:/Programação/gabaritei-questoes/utils.py) |
| API pública de tópicos por matéria | [`rotas/api.py`](E:/Programação/gabaritei-questoes/rotas/api.py) |
| Página inicial/listagem | [`templates/editais/index.html`](E:/Programação/gabaritei-questoes/templates/editais/index.html) |
| Modal de criação | [`templates/components/modal_edital.html`](E:/Programação/gabaritei-questoes/templates/components/modal_edital.html) |
| Tela de estudo | [`templates/editais/estudar.html`](E:/Programação/gabaritei-questoes/templates/editais/estudar.html) |
| Dashboard | [`templates/editais/dashboard.html`](E:/Programação/gabaritei-questoes/templates/editais/dashboard.html) |
| Macros específicas | [`templates/components/edital_components.html`](E:/Programação/gabaritei-questoes/templates/components/edital_components.html) |
| JS do formulário de criação | [`static/js/edital_premium.js`](E:/Programação/gabaritei-questoes/static/js/edital_premium.js) |
| JS de resposta e IA | [`static/js/aluno_estudar_edital.js`](E:/Programação/gabaritei-questoes/static/js/aluno_estudar_edital.js) |
| JS compartilhado de questões | [`static/js/questoes_common.js`](E:/Programação/gabaritei-questoes/static/js/questoes_common.js) |
| Componentes compartilhados | [`question_atoms.html`](E:/Programação/gabaritei-questoes/templates/components/question_atoms.html), [`question_header.html`](E:/Programação/gabaritei-questoes/templates/components/question_header.html), [`ai_atoms.html`](E:/Programação/gabaritei-questoes/templates/components/ai_atoms.html) |
| Estilo do painel e modal | [`static/css/aluno_editais.css`](E:/Programação/gabaritei-questoes/static/css/aluno_editais.css) |
| Navegação, flash, CSRF e confirmações | [`templates/base_aluno.html`](E:/Programação/gabaritei-questoes/templates/base_aluno.html) |
| RLS versionada | [`rls_owner_only_e_conteudo_publico.sql`](E:/Programação/gabaritei-questoes/docs/migrations/rls_owner_only_e_conteudo_publico.sql) |
| Documentação histórica | [`docs/rotas/edital.py.md`](E:/Programação/gabaritei-questoes/docs/rotas/edital.py.md) |

## 5. Rotas e contratos HTTP

O blueprint declara **sete rotas**. Todas usam `@aluno_required` e `@limiter.exempt`; os POSTs são protegidos pelo `CSRFProtect` global.

| Método e rota | Função | Entrada | Saída principal |
|---|---|---|---|
| `GET /aluno/editais` | `painel_editais` | Sessão do aluno | Renderiza `editais/index.html` |
| `POST /aluno/editais/criar` | `criar_edital` | Form: `titulo`, `materias[]`, `topicos[]`, CSRF | Redirect para o painel com flash |
| `GET /aluno/editais/estudar/<id_edital>` | `estudar_edital` | ID inteiro na URL | Renderiza uma questão ou redireciona |
| `POST /aluno/editais/responder` | `responder_edital` | JSON: `id_edital`, `id_questao`, `alternativa`; header CSRF | JSON com correção e estado do avanço |
| `POST /aluno/editais/pular/<id_edital>` | `pular_topico_edital` | ID inteiro na URL e CSRF | Redirect para estudo |
| `GET /aluno/editais/dashboard/<id_edital>` | `dashboard_edital` | ID inteiro na URL | Renderiza `editais/dashboard.html` |
| `POST /aluno/editais/excluir/<id_edital>` | `excluir_edital` | ID convertido para inteiro e CSRF | Redirect para o painel |

## 6. Modelo de dados real no Supabase

Os dados abaixo foram confirmados no catálogo atual, não inferidos da documentação antiga. Todos os IDs próprios e de usuário são `integer`, não `bigint`/`uuid`.

```mermaid
erDiagram
    usuarios ||--o{ editais_ciclo : possui
    editais_ciclo ||--o{ editais_materias : contem
    editais_materias ||--o{ editais_topicos : contem
    editais_ciclo ||--|| editais_progresso : possui
    materias ||--o{ editais_materias : classifica
    topicos ||--o{ editais_topicos : classifica
```

### 6.1 `editais_ciclo`

Cabeçalho do plano.

| Coluna | Tipo/default | Uso |
|---|---|---|
| `id_edital` | `integer`, serial, PK, NOT NULL | Identificador usado nas URLs |
| `id_usuario` | `integer`, nullable, FK → `usuarios.id` | Dono e filtro RLS |
| `titulo` | `text`, NOT NULL | Nome exibido nos cards/dashboard |
| `criado_em` | `timestamptz`, default `now()` | Ordenação e data do card |

### 6.2 `editais_materias`

Matéria incluída em um edital e estatísticas acumuladas.

| Coluna | Tipo/default | Uso atual |
|---|---|---|
| `id_edital_materia` | `integer`, serial, PK | ID interno da matéria no ciclo |
| `id_edital` | `integer`, FK → `editais_ciclo`, CASCADE | Vínculo com o cabeçalho |
| `id_materia` | `integer`, FK → `materias` | Taxonomia global |
| `ordem` | `integer`, NOT NULL | Primeira matéria e ordenação do dashboard |
| `questoes_resolvidas` | `integer`, default 0 | Base da taxa e do peso da matéria |
| `questoes_acertadas` | `integer`, default 0 | Base da taxa e do peso da matéria |
| `id_usuario` | `integer`, FK → `usuarios.id`, CASCADE | RLS |
| `qtd_questoes_por_topico` | `integer`, default 5 | **Legada; não lida nem escrita pelo código atual** |
| `qtd_topicos_por_vez` | `integer`, default 1 | **Legada; não lida nem escrita pelo código atual** |

### 6.3 `editais_topicos`

Tópico incluído no ciclo, com estatísticas próprias.

| Coluna | Tipo/default | Uso atual |
|---|---|---|
| `id_edital_topico` | `integer`, serial, PK | ID usado no histórico e nos pesos |
| `id_edital_materia` | `integer`, FK → `editais_materias`, CASCADE | Vínculo hierárquico |
| `id_topico` | `integer`, FK → `topicos` | Taxonomia usada para buscar questões |
| `questoes_resolvidas` | `integer`, default 0 | Desempenho, meta e dashboard |
| `questoes_acertadas` | `integer`, default 0 | Desempenho, meta e dashboard |
| `concluido` | `boolean`, default false | Esgotamento/pulo na rodada da matéria |
| `ultimo_estudado_em` | `timestamptz`, nullable | Penalidade por domínio e recência em dias |
| `vezes_estudado` | `integer`, default 0 | Selecionado pelo código, mas não entra no peso |
| `id_usuario` | `integer`, FK → `usuarios.id`, CASCADE | RLS |

### 6.4 `editais_progresso`

Estado mutável do ponteiro. Há no máximo uma linha por edital porque `id_edital` é a PK.

| Coluna | Tipo/default | Uso atual |
|---|---|---|
| `id_edital` | `integer`, PK e FK → `editais_ciclo`, CASCADE | Identifica o progresso |
| `materia_atual_id` | `integer`, nullable | ID de `editais_materias`; **sem FK no banco** |
| `topico_atual_id` | `integer`, nullable | ID de `editais_topicos`; **sem FK no banco** |
| `questoes_resolvidas_neste_topico` | `integer`, default 0 | Contador comparado à meta |
| `meta_dinamica` | `integer`, default 10 | Quantidade-alvo da passagem atual |
| `historico_topicos` | `jsonb`, default `[]` | IDs dos últimos cinco tópicos, mais recente primeiro |
| `id_usuario` | `integer`, FK → `usuarios.id`, CASCADE | RLS |
| `topicos_resolvidos_nesta_materia` | `integer`, default 0 | **Legada; não utilizada pelo código atual** |

Não existem constraints de unicidade para impedir a mesma matéria ou o mesmo tópico duplicado no edital. Os ponteiros atuais têm índices, mas não FKs.

### 6.5 Índices, cascatas e RLS

- Há índices nas PKs, em `id_usuario` e nas principais FKs/ponteiros.
- Excluir `editais_ciclo` apaga matérias e progresso por CASCADE; excluir uma matéria apaga seus tópicos por CASCADE.
- As quatro tabelas têm policies `SELECT`, `INSERT`, `UPDATE` e `DELETE` para `anon, authenticated`, condicionadas a `eh_dono_do_aluno(id_usuario)`.
- O papel `anon` teve grants de escrita revogados; na prática, a escrita do app requer JWT `authenticated` do dono.
- Sem JWT, o SELECT privado tende a retornar zero linhas, e não uma lista pública.
- A RLS é indispensável porque várias queries internas filtram somente por `id_edital`, sem repetir `id_usuario`.

### 6.6 Tabelas e view externas consumidas

| Recurso | Como o edital usa |
|---|---|
| `materias` | Preenche o select do modal e fornece `nome_materia` |
| `topicos` | API de seleção, nome do assunto e FK dos tópicos do ciclo |
| `view_questoes_completa` | Busca o pool por `id_topico`; deriva esse ID por `questoes → subtopicos → topicos` |
| `alternativas_questao` | Renderiza letras/textos e calcula o gabarito no servidor |
| `questoes` | Busca `comentario_gabarito` durante a resposta |
| `historico_respostas` | Exclui questões já respondidas globalmente e registra cada resposta do ciclo |

A definição atual da view não filtra `status` explicitamente, mas roda com `security_invoker`; a RLS das tabelas-base limita questões/alternativas a conteúdo publicado. A view traz enunciado, imagem, texto-base, metadados, taxonomia e `resposta_correta`, mas não traz `taxa_acerto`.

## 7. Painel e criação de um edital

### 7.1 Renderização do painel

`painel_editais` executa duas consultas:

1. `editais_ciclo.select('*').eq('id_usuario', current_user.id).order('criado_em', desc=True)`;
2. `materias.select('*').order('nome_materia')`.

O template mostra cards com título, data, **Continuar Ciclo**, **Estatísticas** e **Excluir**, ou um estado vazio. A exclusão abre uma confirmação SweetAlert e submete o form com CSRF. O menu desktop/mobile aponta para `/aluno/editais`.

### 7.2 Montagem do formulário no navegador

O modal começa com um bloco de matéria. O fluxo de `edital_premium.js` é:

1. Ao trocar a matéria, limpa seleção anterior e desabilita o dropdown de assuntos.
2. Faz `GET /api/topicos/<id_materia>`.
3. A API consulta `topicos.select('*').eq('id_materia', id)` e devolve o array JSON; tem rate limit de 60/minuto.
4. O JS ordena alfabeticamente com `localeCompare`, cria checkboxes e a opção **Marcar Todo o Edital**.
5. A cada seleção, grava os IDs no hidden como CSV, por exemplo `"12,18,27"`, e atualiza o texto do botão.
6. **Adicionar Matéria** clona o primeiro bloco e limpa seus valores; **Remover** é bloqueado quando só resta um bloco.
7. Não há deduplicação visual de matérias nem persistência do rascunho do modal.

Os arrays enviados são posicionais: `materias[0]` corresponde ao CSV `topicos[0]`, e assim por diante.

Exemplo de payload:

```text
titulo=Polícia Federal - Agente
materias[]=3
topicos[]=12,18,27
materias[]=7
topicos[]=40,41
csrf_token=...
```

### 7.3 Persistência no backend

`criar_edital` executa, em sequência:

1. Insere `editais_ciclo(id_usuario, titulo)` e recupera `id_edital`.
2. Percorre as matérias pela posição dos arrays. Matéria com CSV vazio é ignorada.
3. Insere cada `editais_materias` com `ordem` incremental apenas entre matérias válidas.
4. Divide o CSV por vírgula e insere uma linha `editais_topicos` por ID.
5. Guarda a primeira matéria válida e o primeiro tópico inserido nela.
6. Calcula a meta desse primeiro tópico; como ele ainda tem zero resolvidas, normalmente a meta é 20.
7. Insere `editais_progresso` com os ponteiros, meta e histórico `[]`.
8. Redireciona ao painel com flash de sucesso.

Se nenhum tópico válido produzir ponteiros, o cabeçalho é deletado. Exceções também tentam deletar o cabeçalho; as FKs CASCADE removem filhos já inseridos. Isso é uma compensação manual, **não uma transação**, e uma falha na própria limpeza pode deixar dados parciais.

Validações presentes: `required` no HTML para título/select, `NOT NULL` no banco e conversão `int`. Não há validação backend de título não vazio, pertencimento do tópico à matéria selecionada, duplicidades ou tamanho máximo das listas.

### 7.4 Estado inicial

O primeiro tópico é escolhido pela ordem do formulário, sem sorteio. Na criação, o código **não** atualiza `ultimo_estudado_em` nem `vezes_estudado`; esses campos só são tratados no avanço para um novo tópico.

## 8. Carregamento de uma questão

`estudar_edital(id_edital)` segue este caminho:

1. Confirma a posse em `editais_ciclo` por `id_edital + id_usuario`.
2. Busca toda a linha de `editais_progresso` por `id_edital`.
3. Lê matéria atual, tópico atual, meta (fallback 10) e contador atual.
4. Busca o nome da matéria por embed `editais_materias.select('materias(nome_materia)')`.
5. Busca `id_topico` e nome por embed `editais_topicos.select('id_topico, topicos(nome_topico)')`.
6. Busca **todos** os `id_questao` do aluno em `historico_respostas`, sem paginação explícita no código.
7. Consulta `view_questoes_completa` pelo `id_topico` real e aplica `NOT IN` aos IDs já respondidos.
8. Limita o retorno a 50 registros, sem `ORDER BY`, e escolhe um com `random.choice`.
9. Busca todas as alternativas da questão e as ordena por letra em Python.
10. Renderiza `editais/estudar.html` com `id_edital`, matéria, tópico, meta, contador e questão.

Consulta conceitual do pool:

```sql
SELECT *
FROM view_questoes_completa
WHERE id_topico = :id_topico
  AND id_questao NOT IN (:ids_ja_respondidos)
LIMIT 50;
```

Consequências importantes:

- “Inédita” significa inédita **em toda a plataforma**, inclusive respostas de questões comuns, cadernos ou simulados que estejam no histórico.
- O sorteio não percorre necessariamente todo o universo disponível: primeiro o banco devolve até 50 linhas sem ordenação garantida; só depois o Python sorteia.
- O tamanho do filtro `NOT IN` cresce com todo o histórico do aluno.
- Se o pool vier vazio, o backend chama imediatamente `_avancar_ciclo_edital(..., marcar_concluido=True)` e redireciona para a mesma rota.
- Por causa desse redirect, o bloco `{% else %}` do template com “Poxa, acabaram as questões!” e o botão manual de pular **não é alcançado no fluxo normal**. Não há botão de pular visível quando uma questão existe.
- Se `topico_atual_id` for nulo, há mensagem de edital 100% concluído; entretanto, o algoritmo atual nunca grava esse ponteiro como nulo. Não existe um estado final de ciclo efetivamente produzido pelo código.

## 9. Resposta: navegador, backend e efeitos colaterais

### 9.1 Contrato do navegador

O formulário carrega `data-id-edital`, `data-csrf-token` e um hidden `id_questao`. Ao clicar em **Responder e Avançar**, `aluno_estudar_edital.js`:

1. Exige um radio `res` marcado.
2. Desabilita o botão e mostra “Analisando...”.
3. Envia:

```json
{
  "id_edital": 123,
  "id_questao": "456",
  "alternativa": "B"
}
```

4. Faz `POST /aluno/editais/responder` com JSON e `X-CSRFToken`.
5. Em sucesso, desabilita as alternativas, pinta a correta de verde e uma escolha errada de vermelho, esconde o botão e exibe o feedback.
6. **Próxima Questão do Ciclo** executa `location.reload()`, reiniciando todo o carregamento do backend.

Em exceção de rede/parsing, o botão é reabilitado. Se o servidor responder JSON com `sucesso: false`, porém, não existe ramo de erro: o botão pode permanecer desabilitado e sem feedback.

### 9.2 Processamento no backend

`responder_edital`:

1. Lê o JSON e valida a posse do edital antes do `try` principal.
2. Busca `id_alternativa`, `letra` e `is_correct` das alternativas da questão, ordenadas por letra.
3. Determina a letra correta no servidor, localiza o ID da alternativa marcada e calcula `foi_correta`.
4. Busca `comentario_gabarito` em `questoes`.
5. Insere em `historico_respostas`: usuário, questão, acerto e alternativa marcada. Não grava `id_edital`, origem ou tempo de resposta.
6. Relê `editais_progresso` e incrementa o contador lógico da passagem.
7. Lê e regrava `questoes_resolvidas/questoes_acertadas` do tópico atual.
8. Lê e regrava os mesmos contadores da matéria atual.
9. Se o novo contador for maior ou igual à meta, chama `_avancar_ciclo_edital`; senão, atualiza `questoes_resolvidas_neste_topico`.
10. Retorna:

```json
{
  "sucesso": true,
  "correta": false,
  "letra_correta": "C",
  "comentario": "Texto do gabarito",
  "ciclo_avancou": false,
  "msg_avanco": ""
}
```

O JS atual usa `sucesso`, `correta` e `letra_correta`, mas **ignora** `comentario`, `ciclo_avancou` e `msg_avanco`. A mensagem “Avançando para...” não aparece nessa tela.

### 9.3 Consistência e validação

- Histórico, estatísticas e progresso são escritas separadas. Uma falha posterior pode deixar histórico gravado sem avanço ou contadores parcialmente atualizados.
- Os incrementos são read-modify-write; requisições concorrentes podem perder atualizações.
- Não há verificação de que `id_questao` pertence ao tópico atual ou à questão exibida. Um payload arbitrário pode registrar uma questão e creditar contadores no tópico/materia atual.
- O botão evita duplo clique comum, mas o endpoint não tem idempotência.
- O comentário só usa o fallback `"Sem comentário."` se a consulta não devolver linha; uma linha com coluna nula pode devolver `null` no JSON.

## 10. Algoritmo adaptativo

### 10.1 Camada 1 — escolha da matéria

Para cada matéria do edital, `_calcular_desempenho_materia` consulta seus contadores. Sem resolvidas, a taxa é 0. Com resolvidas:

```text
taxa = questoes_acertadas / questoes_resolvidas
```

`_selecionar_proxima_materia` atribui:

| Taxa | Peso | Classificação usada no dashboard |
|---|---:|---|
| `taxa <= 40%` | 100 | `muito_ruim` |
| `40% < taxa <= 60%` | 75 | `ruim` |
| `60% < taxa <= 80%` | 50 | `regular` |
| `taxa > 80%` | 25 | `bom` |

A seleção é uma roleta ponderada:

```text
P(matéria i) = peso i / soma dos pesos
```

Uma matéria nova recebe peso 100. Uma única matéria é retornada diretamente. A coluna `ordem` não influencia esse sorteio; ela só define o primeiro tópico e a apresentação ordenada.

### 10.2 Camada 2 — peso do tópico

Para cada tópico não concluído da matéria sorteada, `_calcular_peso_topico` começa com 50 e aplica:

| Fator | Regra |
|---|---|
| Desempenho com histórico | `peso += (1 - taxa_acerto) * 100 * 0.5` |
| Novidade | Se `resolvidas == 0`, `peso += 15` |
| Último tópico no histórico | `peso -= 20` |
| Penúltimo tópico no histórico | `peso -= 10` |
| Demais posições do histórico | Sem penalidade |
| Domínio (`taxa >= 80%`) e estudado há menos de 3 dias | `peso -= 30` |
| Domínio e estudado há 3 dias ou mais | `peso -= 10` |
| Domínio sem `ultimo_estudado_em` | `peso -= 10` |
| Limite inferior | `peso = max(0, peso)` |

Exemplos sem penalidade de recência:

- Novo: `50 + 15 = 65`.
- 0% de acerto: `50 + 50 = 100`.
- 50%: `50 + 25 = 75`.
- 100%, estudado hoje: `50 - 30 = 20`.
- 100%, estudado há pelo menos 3 dias: `50 - 10 = 40`.

`historico_topicos` contém até cinco IDs e é atualizado antes do cálculo, colocando o tópico que acabou de sair no índice zero. `vezes_estudado` é lido na query, mas não participa da fórmula.

Os tópicos são ordenados por peso decrescente. Os três primeiros entram em outro sorteio ponderado; com apenas um candidato, ele é escolhido diretamente. Isso combina prioridade com variabilidade, sem garantir uma sequência fixa.

### 10.3 Meta dinâmica

Se a consulta não devolver dados, o fallback é 15. Se a linha existe e `questoes_resolvidas == 0`, a meta é 20. Nos demais casos:

```text
taxa_percent = acertadas / resolvidas * 100
meta = round(10 + (100 - taxa_percent) * 0.25)
meta = max(5, min(30, meta))
```

Exemplos:

| Acerto | Fórmula antes do clamp | Meta final |
|---:|---:|---:|
| 0% | 35 | 30 |
| 40% | 25 | 25 |
| 60% | 20 | 20 |
| 80% | 15 | 15 |
| 100% | 10 | 10 |

Embora o limite inferior seja 5, para taxas válidas entre 0% e 100% a fórmula nunca desce de 10. A meta é recalculada ao escolher o próximo tópico e exibida como previsão no dashboard.

### 10.4 Máquina de avanço

```mermaid
flowchart TD
    A[Início do avanço] --> B[Lê progresso e tópico atual]
    B --> C{marcar_concluido?}
    C -->|Sim| D[Marca tópico atual concluído]
    C -->|Não| E[Mantém tópico elegível]
    D --> F[Atualiza histórico dos últimos 5]
    E --> F
    F --> G[Busca matérias e calcula peso de cada]
    G --> H[Sorteia matéria]
    H --> I[Busca tópicos não concluídos]
    I -->|Vazio| J[Reabre todos os tópicos dessa matéria]
    J --> I
    I -->|Com dados| K[Calcula pesos e sorteia entre top 3]
    K --> L[Calcula meta dinâmica]
    L --> M[Chama RPC increment]
    M --> N[Atualiza último estudo e vezes_estudado]
    N --> O[Grava novos ponteiros, zera contador e salva histórico]
    O --> P[Retorna sucesso, mensagem e meta]
```

O avanço ocorre em três situações:

| Gatilho | `marcar_concluido` | Efeito |
|---|---|---|
| Meta atingida após resposta | `false` | Troca de tópico, mas não o marca como esgotado |
| Sem questões inéditas | `true` | Marca o atual como concluído e redireciona |
| Pular tópico | `true` | Marca como concluído e redireciona |

Quando todos os tópicos da **matéria sorteada** estão concluídos, todos são reabertos (`concluido=false`). O ciclo é contínuo; isso não representa conclusão definitiva do edital.

### 10.5 Escritas e divergência da RPC

Depois da escolha, o código:

1. Chama `supabase.rpc('increment', {'row_id': id_topico})`.
2. Atualiza `ultimo_estudado_em` para UTC agora.
3. Relê `vezes_estudado`, soma 1 e grava novamente.
4. Atualiza matéria/tópico atuais, zera o contador, grava meta e histórico.
5. Busca o nome da matéria e monta a mensagem.

**Achado confirmado:** não existe função `increment` em nenhum schema do catálogo consultado. Como `safe_execute` propaga a exceção após retries, o fluxo esperado é:

- resposta que atinge a meta: histórico e contadores já podem ter sido gravados, mas o endpoint retorna erro 500;
- esgotamento/pulo: o tópico pode ter sido marcado concluído, mas o avanço não termina e a rota apresenta erro/flash;
- as atualizações posteriores à RPC não são executadas.

Além disso, se a RPC for recriada para incrementar `vezes_estudado`, o passo manual seguinte poderá incrementar o mesmo campo uma segunda vez. A definição original não está no repositório, portanto sua intenção exata é desconhecida.

## 11. Dashboard de desempenho

`dashboard_edital` valida a posse e executa uma consulta aninhada:

```python
editais_materias.select(
    '*, materias(nome_materia), editais_topicos(*, topicos(nome_topico))'
).eq('id_edital', id).order('ordem')
```

Também lê `historico_topicos` do progresso. Para cada matéria e tópico, o backend acrescenta campos derivados aos dicionários antes de enviar ao Jinja.

### 11.1 Indicadores calculados

- `taxa_acerto` da matéria/tópico: `round(acertos / resolvidas * 100)` ou 0 sem resolvidas.
- `desempenho_geral`: acertos de todas as matérias ÷ resolvidas de todas as matérias × 100; é ponderado pelo volume, não média simples das porcentagens.
- `total_resolvidas`: soma dos contadores das matérias.
- `peso_materia` e `nivel`: mesmas faixas da roleta; atualmente não são exibidos diretamente pelo template.
- `peso_adaptativo`: recalcula o peso do tópico com o histórico atual.
- `meta_dinamica`: recalcula a meta individual.
- `pontos_atencao`: tópicos com pelo menos 3 resolvidas e acerto abaixo de 60%, ordenados pela menor taxa.
- `topicos_prioridade`: todos os tópicos ordenados pelo peso decrescente; a tabela mostra os 10 primeiros.

### 11.2 Classificação visual

| Peso adaptativo | Prioridade | Badge |
|---|---|---|
| `>= 80` | Alta | Vermelha |
| `>= 50 e < 80` | Média | Amarela |
| `< 50` | Baixa | Verde |

O dashboard renderiza três cards (acerto global, resolvidas e “Modo Ciclo Adaptativo”), ranking de prioridades, alertas críticos com link **Revisar**, e um acordeão por disciplina com todos os tópicos e link **Treinar**.

As barras do acordeão representam **taxa de acerto**, não percentual de conclusão. O ícone de tópico concluído aparece quando `concluido=true`.

Os links Revisar/Treinar levam a `questao.resolver_questoes` com `id_materia` e `id_topico`, portanto saem do ciclo e usam o módulo normal de questões. Essa prática entra no histórico global, mas não chama as atualizações de `editais_*`; assim, não incrementa diretamente os contadores do edital.

### 11.3 Custo e defeito de renderização

Além das 3 consultas iniciais, cada tópico provoca duas novas consultas: uma para peso e outra para meta. O total é `3 + 2 × quantidade_de_tópicos`, um padrão N+1.

Na tabela de prioridades, o Jinja tenta definir `m_nome` dentro de loops aninhados. Um teste isolado confirmou a regra de escopo do Jinja: atribuição dentro do loop não permanece após o loop. Por isso, a matéria no ranking tende a ser renderizada vazia; a associação deveria ser preparada no backend ou usar `{% set %}` em `namespace`.

## 12. Renderização detalhada do frontend

### 12.1 Página de estudo

A página estende `base_aluno.html` e carrega `aluno_questoes.css`. A macro `render_study_header` mostra matéria, tópico, `feitas / meta` e uma barra de progresso. O percentual é calculado no Jinja e protegido contra meta zero.

Para a questão:

- `question_header.html` mostra ID, dificuldade, matéria, tópico e metadados de banca/órgão/cargo/ano/nível.
- Como a view atual não fornece `taxa_acerto`, o cabeçalho tende a mostrar **Não avaliada**.
- `question_atoms.html` renderiza texto-base expandido, enunciado, imagem e radios de alternativas.
- Enunciado, texto-base, alternativas e comentário do professor usam o filtro Jinja `safe`.
- Há botões de comentários, IA, resposta, próxima questão e reportar erro.
- A “tesoura” apenas alterna uma classe visual para eliminar alternativa; não altera dados.
- `modais_questao.html` fornece o modal de reporte.

O atributo `data-correta` do botão de IA recebe `questao.resposta_correta`. Embora o acerto seja calculado no servidor, **a letra correta já fica exposta no HTML antes da resposta**. O JS de IA atual nem utiliza esse atributo.

### 12.2 Atualização após resposta

Não há renderização parcial pelo servidor. O JavaScript manipula classes e `innerHTML` no DOM existente. A meta/contador do cabeçalho não é incrementada visualmente após a resposta; só é atualizada no reload da próxima questão.

O backend pode devolver `ciclo_avancou=true`, mas a interface não muda seu comportamento com isso. Em ambos os casos, aguarda o usuário clicar em próxima.

### 12.3 IA, comentários e feedback

| Recurso | Chamada | Comportamento no edital |
|---|---|---|
| IA Explica | `POST /api/ia_explica` | Envia questão/materia, mostra spinner e converte Markdown com `marked` |
| Listar comentários | `GET /api/comentarios/<id>?page=N` | Carrega ao expandir o collapse |
| Criar comentário | `POST /api/comentarios` | Compartilhado por `questoes_common.js` |
| Denunciar comentário | `POST /api/comentarios/<id>/reportar` | Modal SweetAlert e moderação humana |
| Reportar questão | `POST /api/feedback` | Modal compartilhado |
| Reportar resposta IA | `POST /api/feedback_ia` | Infraestrutura compartilhada de feedback |

`questoes_common.js` é carregado antes de `aluno_estudar_edital.js`. Os dois definem `chamarIA`; a segunda definição sobrescreve a primeira no escopo global. A versão específica do edital é mais simples e não reutiliza todo o tratamento de LaTeX da versão comum.

O badge de comentários começa em 0 e não possui o ID `contador-comentarios-<id>` esperado pelo JS compartilhado; portanto, o incremento otimista desse badge não encontra o elemento nessa tela.

### 12.4 Painel, modal e responsividade

Bootstrap fornece grid, modal, dropdown, collapse e acordeão. `aluno_editais.css` define o cabeçalho do modal, blocos clonáveis, inputs, dropdown e botão tracejado de adicionar matéria. O estudo reutiliza o design de questões; o dashboard contém estilos inline e classes Bootstrap. Não há framework JavaScript nem estado client-side centralizado.

## 13. Inventário consolidado das chamadas ao banco

Todas as operações do módulo usam o SDK Supabase/PostgREST; não há SQLAlchemy nem models ORM. `safe_execute(query).execute()` faz até 3 tentativas, com pausa de 0,5 s. Erros `23505`, `23503`, `23502`, `23514`, `42501`, `42703` e `22P02` não são retentados.

### 13.1 Por função auxiliar

| Função | Operações |
|---|---|
| `_calcular_desempenho_materia` | SELECT de resolvidas/acertadas em `editais_materias` por ID |
| `_calcular_peso_topico` | SELECT de estatísticas, último estudo e vezes em `editais_topicos` por ID |
| `_calcular_meta_dinamica` | SELECT de resolvidas/acertadas em `editais_topicos` por ID |
| `_selecionar_proxima_materia` | Uma leitura por matéria; sorteio somente em memória |

### 13.2 Por fluxo

| Fluxo | Chamadas em condições normais |
|---|---|
| Painel | 2: editais do usuário + matérias |
| API de tópicos | 1: tópicos da matéria |
| Criar | `3 + M + T`: cabeçalho, M matérias, T tópicos, meta e progresso |
| Estudar com questão | 7: posse, progresso, matéria, tópico, histórico, pool e alternativas |
| Responder sem avançar | 10: posse, alternativas, comentário, histórico, progresso, leitura+update do tópico, leitura+update da matéria e update do progresso |
| Dashboard | `3 + 2T`: edital, histórico, árvore aninhada, peso e meta por tópico |
| Excluir | 1 DELETE no cabeçalho com filtro do dono |
| Avançar sem reset | `10 + M + T`: progresso, matérias, peso das M matérias, tópicos, peso dos T candidatos, meta, RPC, último estudo, leitura+update de vezes, progresso e nome da matéria |
| Avançar com `marcar_concluido` | Soma 1 UPDATE ao anterior |
| Avançar com rodada esgotada | Soma 1 UPDATE de reset e 1 novo SELECT |

`M` é o número de matérias; `T` é o número de tópicos considerados no contexto. Retries podem multiplicar as chamadas HTTP. A criação e a resposta mostram que o custo cresce rapidamente e que o algoritmo faz muitas idas ao banco para dados que poderiam ser carregados em lote.

## 14. Segurança, autenticação e posse

| Rota | Proteção de aplicação |
|---|---|
| Painel | `aluno_required` e filtro `id_usuario` |
| Criar | `aluno_required`, CSRF e `current_user.id` nas inserções |
| Estudar | `aluno_required` e consulta explícita de posse |
| Responder | `aluno_required`, CSRF e consulta explícita de posse |
| Pular | `aluno_required` e CSRF; **sem checagem explícita de posse** |
| Dashboard | `aluno_required` e consulta explícita de posse |
| Excluir | `aluno_required`, CSRF e `id_usuario` no DELETE |

A ausência de checagem em `pular_topico_edital` já aparece na auditoria do repositório como risco latente. A RLS owner-only é a barreira atual contra acesso cruzado, mas uma defesa explícita na rota evitaria dependência exclusiva dessa configuração.

Outros pontos:

- As rotas de edital são isentas de rate limit; respostas automatizadas não têm um limite específico.
- O gabarito é calculado no backend, mas também vaza no atributo HTML `data-correta`.
- A API `/api/topicos/<id>` é pública por ser taxonomia, não exige `aluno_required` e tem 60 requisições/minuto.
- O enunciado e campos relacionados usam `safe`; a segurança depende da curadoria do conteúdo administrativo.
- O frontend usa `textContent` para nome/texto de comentários da comunidade, reduzindo XSS nessa parte.

## 15. Exclusão e ciclo de vida dos dados

`excluir_edital` converte o parâmetro para inteiro e executa:

```python
supabase.table('editais_ciclo').delete() \
    .eq('id_edital', int(id_edital)) \
    .eq('id_usuario', current_user.id)
```

Se houver dados retornados, mostra sucesso; caso contrário, informa falta de permissão ou inexistência. As cascatas apagam:

```text
editais_ciclo
├── editais_materias
│   └── editais_topicos
└── editais_progresso
```

`historico_respostas` não tem `id_edital` e **não é apagado**. Assim, a exclusão remove configuração, estatísticas e ponteiro do ciclo, mas preserva o histórico global de questões.

Não há edição, arquivamento, pausa, duplicação, reordenação ou reset manual do edital no módulo atual. Para alterar matérias/tópicos pela UI, o caminho disponível é excluir e criar novamente.

## 16. Estado e regras que não existem atualmente

Para delimitar o baseline antes da refatoração:

- Não há importação de PDF/texto de um edital real; “edital” é uma seleção da taxonomia já cadastrada.
- Não há cronograma por data, calendário, carga horária ou distribuição semanal.
- Não há controle manual de pesos ou sequência após a criação.
- Não há revisão de questões erradas dentro do ciclo; apenas inéditas são selecionadas.
- Não há registro de duração da sessão ou tempo de resposta.
- Não há histórico de tentativas ligado ao edital nem auditoria das trocas de tópico.
- Não há métrica real de percentual total concluído nem estado final consistente.
- Não há uso de IA no motor de priorização; IA é apenas uma integração opcional para explicar a questão.
- Não há endpoint JSON para dashboard/listagem; o conteúdo principal é server-side rendered.

## 17. Inconsistências e riscos priorizados

| Prioridade | Achado | Impacto |
|---|---|---|
| **P0** | RPC `increment` ausente no banco | Avanço do ciclo deve falhar após writes parciais |
| **P0** | Resposta/avanço sem transação | Histórico, estatísticas e ponteiro podem divergir |
| **P1** | Questão enviada não é validada contra o tópico atual | Integridade dos contadores e do histórico |
| **P1** | Contadores read-modify-write e sem idempotência | Lost updates e duplicidade em concorrência |
| **P1** | `sucesso:false` não tratado no JS | Botão travado e ausência de feedback |
| **P1** | N+1 no avanço/dashboard e histórico completo por questão | Latência e degradação conforme o uso cresce |
| **P1** | Pular sem guard explícito de posse | Risco latente caso RLS seja alterada |
| **P2** | Não há finalização real nem botão de pular no fluxo comum | Estado de 100% e parte do template ficam inalcançáveis |
| **P2** | Matéria do ranking calculada em escopo inválido de Jinja | Badge de matéria vazio |
| **P2** | `data-correta` expõe o gabarito no HTML | Aluno pode inspecionar a resposta antes de responder |
| **P2** | Dashboard diz “Gerido por IA” | Descrição não corresponde ao algoritmo determinístico/estocástico |
| **P2** | Comentário, avanço e mensagem do JSON ignorados | Contrato backend/frontend parcialmente morto |
| **P2** | Função `chamarIA` duplicada | Comportamento depende da ordem dos scripts |
| **P3** | Colunas legadas e falta de unicidades | Modelo confuso e possibilidade de duplicidades |
| **P3** | Badge de comentários sem ID esperado | Contador visual permanece zerado após comentário |

## 18. Recomendações para a refatoração

Estas são **propostas**, não comportamento existente.

### Fase 1 — restabelecer consistência

1. Resolver explicitamente a RPC ausente: remover a chamada se o update manual for a regra desejada ou criar uma função documentada, sem duplo incremento.
2. Validar edital, questão, tópico atual e alternativa antes de qualquer escrita.
3. Mover o processamento da resposta para uma RPC transacional que registre tentativa, atualize contadores atomicamente e avance quando necessário.
4. Definir idempotência da resposta e proteção contra concorrência.
5. Adicionar guard de posse em pular e manter RLS como segunda barreira.
6. Criar testes antes de mudar pesos/fórmulas para preservar ou alterar o comportamento conscientemente.

### Fase 2 — separar regras de acesso a dados

Uma divisão compatível com o problema seria:

```text
rotas/edital.py                 HTTP, validação e renderização
services/edital_service.py      casos de uso e transições
services/edital_algoritmo.py    funções puras de peso, meta e sorteio
repositories/edital_repo.py     consultas e writes Supabase
templates/editais/              apresentação
static/js/                      contrato HTTP e interações
```

Esses módulos são uma sugestão de destino; atualmente toda a lógica está concentrada em `rotas/edital.py`.

Outras melhorias estruturais:

- Carregar matérias/tópicos e estatísticas em lote; calcular peso e meta sobre os dados já buscados.
- Substituir o `NOT IN` com todo o histórico por consulta anti-join/RPC paginada no banco.
- Definir ordenação estável ou sorteio no banco para o pool de questões.
- Modelar explicitamente estados como `ativo`, `concluido`, `pausado` e `arquivado`.
- Decidir se `concluido` significa meta cumprida, esgotamento ou conclusão pedagógica; hoje esses conceitos se misturam.
- Adicionar FKs aos ponteiros e constraints de unicidade se duplicatas não forem desejadas.
- Remover ou recolocar em uso as colunas legadas por migration planejada.

### Fase 3 — alinhar a experiência

- Tratar `response.ok`, JSON de erro e reabilitar controles em todos os caminhos.
- Exibir ou remover do contrato `comentario`, `ciclo_avancou` e `msg_avanco`.
- Atualizar contador/meta sem reload ou adotar explicitamente navegação entre URLs.
- Disponibilizar pular de verdade e estados vazio/final alcançáveis.
- Corrigir o escopo de `m_nome`, o badge de comentários e a duplicação de `chamarIA`.
- Remover `data-correta` se não for necessário e trocar o texto “Gerido por IA”.
- Acrescentar edição/pausa/reset somente após definir as regras de estado.

## 19. Estratégia de testes recomendada

Não foram encontrados testes dedicados a `rotas/edital.py` em `tests`, embora o README geral afirme cobertura de editais. Essa divergência deve ser considerada antes da refatoração.

| Camada | Casos essenciais |
|---|---|
| Funções puras | Faixas de matéria, novidade, recência, domínio, peso zero, top 3 e metas-limite |
| Estado | Primeiro tópico, meta atingida, esgotamento, reset da rodada, pular e conclusão |
| Resposta | Acerto/erro, alternativa inexistente, questão fora do tópico, duplo POST e concorrência |
| Autorização | Todas as rotas com edital próprio/alheio e sem autenticação |
| Banco | Atomicidade, cascatas, RLS, RPC e constraints |
| Frontend | Sem alternativa, sucesso, `sucesso:false`, erro HTTP/rede e próxima questão |
| Renderização | Estado vazio, ranking com matéria, dashboard sem dados e tópico concluído |

Para o sorteio, injetar uma fonte aleatória ou fixar a seed nos testes. Para regras temporais, injetar o relógio em vez de depender diretamente de `datetime.now`.

## 20. Referências rápidas no código

| Assunto | Local |
|---|---|
| Constantes e pesos | [`rotas/edital.py:12-24`](E:/Programação/gabaritei-questoes/rotas/edital.py) |
| Peso da matéria | [`rotas/edital.py:27-79`](E:/Programação/gabaritei-questoes/rotas/edital.py) |
| Peso do tópico | [`rotas/edital.py:82-130`](E:/Programação/gabaritei-questoes/rotas/edital.py) |
| Meta | [`rotas/edital.py:133-154`](E:/Programação/gabaritei-questoes/rotas/edital.py) |
| Avanço | [`rotas/edital.py:157-282`](E:/Programação/gabaritei-questoes/rotas/edital.py) |
| Painel/criação | [`rotas/edital.py:285-375`](E:/Programação/gabaritei-questoes/rotas/edital.py) |
| Estudo | [`rotas/edital.py:378-472`](E:/Programação/gabaritei-questoes/rotas/edital.py) |
| Resposta | [`rotas/edital.py:475-574`](E:/Programação/gabaritei-questoes/rotas/edital.py) |
| Pular/dashboard/exclusão | [`rotas/edital.py:577-728`](E:/Programação/gabaritei-questoes/rotas/edital.py) |
| Resposta no navegador | [`aluno_estudar_edital.js:6-84`](E:/Programação/gabaritei-questoes/static/js/aluno_estudar_edital.js) |
| Modal dinâmico | [`edital_premium.js:6-142`](E:/Programação/gabaritei-questoes/static/js/edital_premium.js) |
| Componentes do edital | [`edital_components.html`](E:/Programação/gabaritei-questoes/templates/components/edital_components.html) |

## 21. Validação desta documentação

- Os dois arquivos JavaScript específicos passaram em `node --check`.
- O comportamento de escopo do Jinja foi reproduzido em teste isolado.
- O esquema, constraints, índices, policies, view e ausência da RPC foram verificados diretamente no catálogo do Supabase em 13/12/2026.
- O documento foi construído sem alterar código ou dados da aplicação.

---

**Conclusão:** a funcionalidade já possui uma proposta pedagógica clara e um modelo enxuto de quatro tabelas, mas o motor está acoplado às rotas e depende de muitas escritas/leituras independentes. A prioridade recomendada é primeiro corrigir avanço, atomicidade e validação; depois separar algoritmo/repositório e reduzir N+1; por fim evoluir UX e recursos de planejamento.
