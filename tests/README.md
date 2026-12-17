# Especificação da Suíte de Testes Unitários e Integração
## Gabaritei Questões

Este documento serve como guia técnico e especificação para a manutenção, execução e expansão futura da suíte de testes do projeto **Gabaritei Questões**. Os testes foram arquitetados para serem extremamente rápidos, leves e isolados de serviços externos.

---

## 🛡️ Princípios de Design dos Testes

Para garantir a confiabilidade e a velocidade de execução da suíte, todos os testes devem seguir estritamente as diretrizes abaixo:

1. **Isolamento de Rede:** Nenhuma requisição HTTP real deve ser disparada durante a execução dos testes. Chamadas para APIs externas (como os serviços de IA) devem ser interceptadas e simuladas usando `unittest.mock`.
2. **Isolamento de Banco de Dados:** Nenhuma conexão real com o Supabase ou PostgreSQL deve ser efetuada. Interações com o banco de dados são mockadas simulando as respostas retornadas pelo wrapper `safe_execute` ou pela biblioteca do Supabase.
3. **Nativo e Leve:** A suíte de testes utiliza estritamente a biblioteca nativa `unittest` do Python. Isso elimina a necessidade de instalar pacotes adicionais e garante compatibilidade total com o ambiente existente.
4. **Sem Alterações na Infraestrutura:** Não é permitido modificar os arquivos `.env` ou `requirements.txt` apenas para fins de testes.

> [!NOTE]
> **Exceção conhecida:** em testes de rotas autenticadas que não mockam `calcular_ofensiva_usuario`, o `context_processor` pode disparar GETs anônimos ao Supabase (flashcards e histórico) com o IP de teste. Essas consultas não fornecem dados ao teste e seus erros são engolidos; ainda assim, aparecem nos logs do `httpx`. Sem rede, elas caem nos retries e a suíte fica mais lenta. Para isolamento total, mocke também `utils.calcular_ofensiva_usuario` e a consulta de flashcards do processor.

---

## 📂 Estrutura de Arquivos e Cobertura

A suíte de testes está localizada no diretório `tests/` e está organizada da seguinte forma:

```
caminho_do_projeto\tests\
├── __init__.py          # Inicializa o diretório como um módulo Python
├── test_modelos.py      # Testes de validação dos modelos e estruturas de dados
├── test_utils.py        # Testes de funções utilitárias e regras de negócio isoladas
├── test_rotas.py        # Honeypots administrativos e prévia navegável do PDF
├── test_auth.py         # Testes de autenticação, login, cadastro e sessões
├── test_aluno_questoes.py # Testes do dashboard, resolução e streaks (Fase 4)
├── test_ia_chat.py        # Testes de IA, explicações, resumos e flashcards (Fase 6)
├── test_conta.py          # Testes de atualização de perfil, reset de dados e exclusão de conta
├── test_api.py            # Testes de cascata de matérias, cargos e preferências de tema
├── test_flashcards.py     # Testes do sistema de flashcards e algoritmo SM-2 customizado
├── test_caderno.py        # Testes de coleções de questões e criação de cadernos
├── test_resumos.py        # Testes do painel de resumos por matéria e exclusão
├── test_feedback_ia.py    # Reporte de problemas em respostas da IA (triagem no painel admin)
├── test_legislacao.py     # Contexto legislativo (RAG leve): recuperação fail-open e blocos de prompt
├── test_provedores_ia.py  # Camada BYOK: provedores, banco local, pings e fallback de parâmetros
└── perf_guard\            # Oráculos de equivalência das otimizações de performance
    ├── test_ofensiva.py
    ├── test_alternativas_lote.py
    └── test_painel_metricas.py
```

No estado atual a suíte soma **437 testes Python**, executados com `python -m unittest discover -s tests`, e **143 testes Jest**, executados com `npm test`.

### 1. Modelos (`test_modelos.py`)
Valida o comportamento das classes de dados (representando tabelas e registros do Supabase), garantindo consistência na modelagem e lógica interna.
- **Classes testadas:** `User`, `UserMeta`, etc.
- **Foco:** Validação de inicialização de atributos, tipos de dados e lógica interna dos modelos sem persistência.

### 2. Utilitários (`test_utils.py`)
Garante o correto funcionamento de funções de suporte críticas e segurança do sistema.
- **Funções testadas:**
  - `slugify`: Geração de URLs amigáveis.

### 3. Honeypots e Prévia de PDF (`test_rotas.py`)
Valida as proteções preventivas contra acessos automatizados indevidos e a entrega da prévia navegável do simulado.
- **Rotas testadas:**
  - `/admin`, `/admin/` e `/admin/login` (honeypot de segurança que bloqueia acessos maliciosos com 404).
  - `/` (raiz redireciona à tela de login — ex-landing de apresentação aposentada).
  - `/simulado/<id>/pdf` (retorna HTML navegável com o botão `imprimirOuPDF`, inclusive com UA do app desktop; não existe mais PDF inline via WeasyPrint).

### 4. Autenticação e Sessões (`test_auth.py`)
Valida o fluxo completo de controle de acesso do aluno à plataforma.
- **Fluxos testados (login real com e-mail + senha, Supabase Auth):**
  - Tela de login (`/aluno/login`): sem sessão salva renderiza a tela com e-mail/senha; com refresh token salvo restaura a sessão e redireciona ao `/aluno/painel`; refresh expirado/revogado limpa o token e mostra o login normal.
  - `POST /aluno/entrar` (credenciais corretas entram e redirecionam; conta sem perfil cria/re-linka e entra; e-mail/senha vazios e credenciais inválidas retornam flash de erro).
  - `_criar_perfil` (adota a linha legada `auth_id IS NULL` em vez de duplicar; cria linha nova com o `auth_id` do JWT quando não há legado; colisão de username `23505` tenta sufixo `_hex`; falha não-recuperável retorna `None` sem propagar exceção — flash amigável na rota).
  - `POST /aluno/criar` (cadastro completo cria conta Auth + perfil e entra; senha curta bloqueada antes do Auth; senhas que não conferem bloqueiam antes do Auth; "Confirm email" ligado pede confirmação; e-mail já cadastrado orienta login/recuperação).
  - `POST /aluno/esqueci` (dispara o reset de senha com e-mail normalizado; e-mail vazio bloqueado).
  - `/logout` limpa a sessão do aluno (incluindo o refresh token) e preserva sessões administrativas protegidas.
- **Mocks importantes:**
  - `@patch('rotas.auth.entrar_com_senha')` / `@patch('rotas.auth.criar_conta_auth')` / `@patch('rotas.auth.pedir_reset_senha')` para simular o Supabase Auth (login, cadastro e reset).
  - `@patch('rotas.auth.sessao_atual')` / `@patch('rotas.auth.restaurar_sessao')` para os fluxos de sessão lembrada entre execuções.
  - `@patch('rotas.auth._linha_do_usuario_auth')` / `@patch('rotas.auth._criar_perfil')` / `@patch('rotas.auth._entrar_flask')` para o vínculo Auth↔perfil do aluno.
  - `@patch('rotas.auth.supabase')` para os testes unitários de `_criar_perfil` (cadeia `table().update().is_().execute()` do re-link e `table().insert().execute()` da criação).

### 5. Ecossistema do Aluno e Questões (`test_aluno_questoes.py`) [Fase 4 - Consolidada]
Valida os dashboards de estatísticas do aluno e a lógica de resolução de questões com streaks.
- **Fluxos testados:**
  - `/aluno/painel` (ofensiva/streak em Brasília, dados agregados por data, taxas de acerto).
  - `/aluno/dashboard_detalhado` (esquecimento, melhor matéria — exige ≥5 questões respondidas e ≥60% de acerto —, redirecionamento se histórico estiver vazio).
  - `/aluno/questoes` (filtro de status: ausência do parâmetro equivale a `todas`; `status=nao_respondidas` explícito continua selecionando a opção correta na sidebar).
  - `/aluno/responder` e `/api/responder` (envio de respostas e incremento de streak no banco).
  - `/api/comentarios` (blocklist local de moderação antes da inserção — sem IA).
  - `/api/comentarios/<id>/reportar` (denúncia para triagem no painel do admin: motivo obrigatório, uuid validado, 1 denúncia por comentário/aluno → 409 duplicado, 404 inexistente).
- **Mocks importantes:**
  - Simulação de histórico de respostas e tabelas do banco de dados no Supabase.

### 6. Integração com IA (`test_ia_chat.py`) [Fase 6 - Consolidada]
Valida a lógica dos fluxos acionados por Inteligência Artificial na plataforma.
- **Fluxos testados:**
  - `/api/ia_explica` (validação de cache local `explicacoes_ia` e geração via camada BYOK com limpeza de strings desnecessárias — com regressão dos parâmetros congelados: temperature=0.0, top_p=0.1, presence/frequency=0.0). Inclui o **RAG leve de legislação**: trechos recuperados entram no system prompt (bloco condicional), no prompt do usuário e a evidência é gravada no cache (`contexto_legislacao`); com a coluna ainda inexistente no Supabase (42703), o cache é gravado sem a evidência sem perder a explicação.
  - `/api/ia/gerar_estudo` (criação de resumos e flashcards, validação de cache de usuário em `resumos_estudo` ou `flashcards`, consulta a cache global `ia_cache_estudo` e gravação correta de novos materiais gerados; TEMPERATURE_GPT=0.3 congelada).
- **Mocks importantes:**
  - Mock da camada BYOK (`chamar_ia` e `ia_configurada` em `rotas.questao`) substituindo o antigo cliente global `client_gpt`.
  - Mock de banco de dados nas consultas de cache e persistência de materiais de IA.
  - `rotas.questao.recuperar_legislacao` mockado nos testes de geração (o retrieval real só roda no app; ver `test_legislacao.py` para a unitária).
  - Banco local da chave de IA isolado em tmpdir via `GABARITEI_LOCAL_DIR` (setUp/tearDown).

### 7. Painel da Conta do Usuário (`test_conta.py`)
Valida as rotas de atualização de informações cadastrais do aluno, redefinição de dados de estudo e exclusão permanente de conta.
- **Fluxos testados:**
  - `/aluno/conta/` (GET com o card "Inteligência Artificial" e status mascarado da chave; POST para atualização de username e e-mail).
  - `/api/ia/config` (BYOK: provedor validado contra as listas oficiais, chave testada por ping gratuito, salvamento local — resposta só com a máscara; rejeita provedor não suportado e chave curta).
  - `/api/ia/config/remover` (apaga a chave local — LGPD; resposta inclui `removido`).
  - `/aluno/conta/resetar-dados` (validação de frase secreta "RESETAR MEUS DADOS" e exclusão em massa das tabelas do Supabase de progresso do aluno).
  - `/aluno/conta/excluir` (validação de frase secreta "EXCLUIR MINHA CONTA", exclusão física de registros e logout da sessão).
- **Mocks importantes:**
  - Mock rigoroso das deleções em cascata de tabelas de histórico do Supabase via `safe_execute`.

### 8. APIs Dinâmicas do Sistema (`test_api.py`)
Valida os endpoints secundários que fornecem dados estruturados JSON e salvam preferências do usuário em tempo de execução.
- **Fluxos testados:**
  - `/api/get_assuntos_cascata` (geração de estrutura hierárquica em árvore correlacionando matérias a tópicos e subtópicos associados; leitura pública — funciona sem sessão Flask válida).
  - `/api/topicos/<id_materia>` (listagem individual de tópicos por matéria).
  - Rotas legadas `/api/cargos/<id_orgao>` e `/api/subtopicos/<id_topico>` removidas e retornando `404`.
  - `/api/usuario/preferencias` (validação e salvamento de tema visual dark/light no banco).
- **Mocks importantes:**
  - Simulação de retornos encadeados de tópicos e subtópicos via `safe_execute`.
  - Simulação de updates e selects de preferências do perfil do usuário no Supabase.

### 9. Repetição Espaçada e Flashcards (`test_flashcards.py`)
Valida a segurança das rotas de usuários autenticados, a criação de cards/categorias de estudo e a integridade matemática do algoritmo SM-2 customizado.
- **Fluxos testados:**
  - `/aluno/flashcards` (dashboard inicial com listagem e contador de revisão).
  - `/aluno/flashcards/categoria/<id>` (gerenciamento e listagem de cards).
  - `/aluno/flashcards/estudar/<id>` (carregamento de cartões agendados).
  - `/aluno/flashcards/estudar` (alias que redireciona com `302` para `/aluno/flashcards/estudar/todos`).
  - `/aluno/flashcards/estudar/todos` sem cards vencidos (estado vazio renderizado com “Tudo revisado por aqui!” e sem a frase “Aguardando...”).
  - `/api/flashcards/categoria/nova` e `/api/flashcards/criar` (criação e validação de nomes/perguntas).
  - `/api/flashcards/revisar` (algoritmo adaptativo SM-2 ajustando dinamicamente intervalo e fator de facilidade para qualidades 0, 1, 2 e 3; card inexistente/de outro aluno → `404`; qualidade fora de 0–3 → `400`).
  - Exclusão via APIs de categorias e cartões individuais.
- **Mocks importantes:**
  - Mock de `flask_login.utils._get_user` simulando o usuário autenticado.
  - Simulação de retornos de inserção, deleção e queries de intervalo no Supabase.
  - A revisão usa `safe_execute()` + `maybe_single()`; os mocks refletem essa cadeia, inclusive o retorno `None` para card inexistente.
- **Validação complementar (manual):** o comportamento JavaScript do progresso vazio (`0 cards`), o flip, a trava de duplo clique e o alerta de erro de rede são validados no navegador, pois não fazem parte do teste de renderização do Flask.

### 10. Coleções de Questões (`test_caderno.py`)
Valida a criação de cadernos e a gestão individual de pastas de questões.
- **Fluxos testados:**
  - `/aluno/meus_cadernos` (painel geral com listagem de coleções e modal de geração por filtros).
  - `/aluno/caderno/<id>` (detalhamento integrado com histórico de acertos e erros, respeitando `caderno_questoes.ordem`).
  - `/api/cadernos/novo` (inserção e criação bem-sucedida de caderno).
  - `/api/cadernos/contar` (normalização dos filtros, limite de 500 e uso do histórico quando o status não é "todas").
  - `/api/cadernos/gerar` (RPC transacional, ordem padrão/aleatória, 0 resultados sem criar nada, pasta de outro aluno, quantidade fora de 1..500 e 503 quando a migration não foi aplicada).
  - `/api/cadernos/salvar` (inserção e captura de erro de chave estrangeira duplicada do Supabase).
  - Exclusão completa de cadernos e desvinculação individual de questões.
- **Mocks importantes:**
  - Injeção de estado `id_usuario` na sessão do Flask client.
  - `contar_questoes`, `selecionar_ids_questoes` e `carregar_historico_respostas` são substituídos para isolar a rota da consulta real.
  - A migration `docs/migrations/caderno_filtros_ordem.sql` não é aplicada nos testes; o caminho 503 é coberto explicitamente.

### 11. Resumos Teóricos (`test_resumos.py`)
Valida o agrupamento de resumos teóricos por matérias e a exclusão de resumos e cadernos.
- **Fluxos testados:**
  - `/aluno/resumos` (dashboard agrupando quantidades de resumos por disciplina).
  - `/aluno/resumos/materia/<id>` (detalhamento de resumos com data de criação com tratamento de erro 404).
  - `/api/resumos/excluir/<id>` (remoção física de arquivos e registros).
  - `/api/resumos/excluir-materia/<id>` (remoção de todos os resumos do aluno na matéria).

### 12. Camada BYOK de IA (`test_provedores_ia.py`)
Valida o núcleo do BYOK sem nenhuma rede real (pings e SDKs mockados).
- **Fluxos testados:**
  - Listas oficiais de modelos por provedor (regressão das listas aprovadas) e `TEMPERATURE_GPT = 0.3` congelada.
  - `banco_local`: roundtrip salvar/ler/remover com DPAPI real em tmpdir, isolamento por usuário, máscara da chave e chave nunca em plaintext no arquivo.
  - `chamar_ia`: erro amigável sem config; dispatch OpenAI (role `developer`), Gemini (base_url do Google, role `system`) e Anthropic (payload nativo com `x-api-key`, penalties omitidos, 401 → `chave_invalida`).
  - `testar_chave`: pings 401/404/200 mockados e provedor desconhecido.
  - Retry de parâmetros rejeitados por MODELO: 400 `unsupported_value` em `temperature` (família gpt-5/6 de raciocínio) → a 1ª chamada envia os calibrados, a 2ª vem sem o parâmetro rejeitado; 400 sem param conhecido propaga sem loop; caminho REST da Anthropic com a mesma guarda.

### 13. Contexto Legislativo — RAG Leve (`test_legislacao.py`)
Valida o grounding de `/api/ia_explica` contra o corpus curado `legislacao_artigos` (módulo `legislacao.py`), sem nenhuma rede real.
- **Fluxos testados:**
  - `limpar_html`: remoção de tags/entidades do enunciado e normalização de espaços antes da busca lexical.
  - `recuperar_legislacao`: normalização dos trechos retornados pela RPC `buscar_legislacao`, envio da taxonomia (`p_id_materia`/`p_id_topico`), clamping do limite, truncagem de textos longos, ignoração de linhas inválidas; **fail-open** (RPC ausente/rede → lista vazia, nunca exceção); enunciado curto não dispara busca.
  - `montar_bloco_contexto`: bloco numerado com anotação de vigência — `VIGÊNCIA ENCERRADA` para redações históricas, "vigente desde" para atuais.
  - `montar_evidencia`: forma `{id, referência}` gravada em `explicacoes_ia.contexto_legislacao`.
- **Mocks importantes:**
  - `@patch('legislacao.supabase')` — a cadeia `rpc().execute()` é simulada; o app real só chama a RPC no Supabase (migration `legislacao_busca`).
  - Testes de rota com contexto ficam em `test_ia_chat.py` (seção 6), com `rotas.questao.recuperar_legislacao` mockado.

### 14. Feedback de Respostas da IA (`test_feedback_ia.py`)
Valida o reporte anônimo de problemas em conteúdos gerados pela IA (`POST /api/feedback_ia`) — explicações, resumos e flashcards — que alimenta a triagem humana do painel admin (tabela `feedbacks_ia`).
- **Fluxos testados:** envio válido grava `id_questao`/`tipo`/`motivo`/`relato`; tipo fora do catálogo → `400`; motivo fora do catálogo → `400`; blocklist local de moderação bloqueia relato impróprio (sem IA); relato longo é truncado em 1000 caracteres.
- **Mocks importantes:** `rotas.questao.safe_execute`/`rotas.questao.supabase` para a inserção; `current_user` mockado nos módulos `utils` e `rotas.questao` (padrão do `test_ia_chat.py`).

---

## 🛠️ Padrões de Implementação (Guia de Manutenção)

Para manter os testes robustos durante modificações no código da aplicação, utilize os padrões de mock descritos a seguir:

### A. Simulação do Banco de Dados (`safe_execute`)
Como a aplicação utiliza a função centralizada `safe_execute` para consultas ao banco, você pode facilmente mockar consultas de login e carregamento de registros:

```python
@patch('rotas.auth.safe_execute')
def test_exemplo_consulta(self, mock_safe_execute):
    # Simula o retorno de um registro de usuário ativo no Supabase
    mock_res = MagicMock()
    mock_res.data = [{
        'id': 123,
        'email': 'teste@gabaritei.com',
        'role': 'aluno',
        'email_verificado': True
    }]
    mock_safe_execute.return_value = mock_res

    # Chame o cliente de testes ou a função que executa a query
    response = self.client.get('/alguma-rota-que-consulta')
```

### B. Simulação do Usuário Logado (`current_user`)
Para testar rotas que se comportam de forma diferente caso o usuário esteja autenticado ou não, mocke o objeto global `current_user`:

```python
@patch('rotas.auth.current_user')
def test_rota_protegida(self, mock_current_user):
    # Define o usuário como logado e com cargo de aluno
    mock_current_user.is_authenticated = True
    mock_current_user.role = 'aluno'
    
    response = self.client.get('/aluno/painel')
    self.assertEqual(response.status_code, 200)
```

### C. Captura e Verificação de Mensagens Flash
Muitas rotas utilizam `flash()` do Flask para exibir alertas. Você pode inspecionar a sessão do cliente de teste assim:

```python
response = self.client.post('/aluno/login', data={'email': 'errado@email.com', 'password': '123'})

# Abre a transação de sessão para ler os flashes gerados
with self.client.session_transaction() as sess:
    flashes = sess.get('_flashes', [])
    # Verifica se a mensagem de erro específica foi exibida
    self.assertTrue(any("E-mail ou senha" in msg[1] for msg in flashes))
```

### D. Mocking de Respostas de APIs JSON (`jsonify`)
Ao testar rotas que devolvem dados no formato JSON (como envios de resposta ou APIs de meta), você pode fazer requisições enviando dados em JSON e inspecionando o retorno direto do dicionário:

```python
# Simula uma requisição POST enviando JSON
response = self.client.post('/aluno/api/set-meta', json={"meta": 10})
self.assertEqual(response.status_code, 200)

# Obtém e valida o retorno JSON decodificado
dados_retorno = response.get_json()
self.assertTrue(dados_retorno.get('success'))
```

---

### 15. Guards de performance (`perf_guard/`)

Reúne 9 testes de caracterização criados antes das otimizações de performance. Eles usam o comportamento anterior como oráculo e não acessam banco ou rede:

- `test_ofensiva.py`: sequências, lacunas, duplicados, datas futuras, virada de fuso, formatos legados e entradas inválidas do cálculo global de ofensiva;
- `test_alternativas_lote.py`: conteúdo e ordenação das alternativas agrupadas em lote, questões sem alternativas e páginas vazias;
- `test_painel_metricas.py`: equivalência das métricas do painel, limites de semana, gráfico de 30 dias, lacunas, duplicados e fallback para datas inválidas.

Para executar apenas esses guards:

```powershell
venv\Scripts\python.exe -m unittest discover -s tests\perf_guard -t . -v
```

---

## 🚀 Como Executar a Suíte de Testes

### 🖥️ No Windows (Console Nativo)
Um script de automação em lote (`.bat`) codificado em ASCII foi disponibilizado no diretório raiz do projeto para simplificar a execução.

Abra o prompt de comando (`cmd` ou `PowerShell`) na raiz do projeto e execute:
```cmd
.\rodar_testes.bat
```
Este script inicializa automaticamente o ambiente virtual (`venv`), roda todos os testes e exibe um sumário detalhado em cores na tela.

### 🐍 Usando Python Diretamente
Se preferir executar manualmente por linha de comando com o ambiente virtual ativado:
```bash
python -m unittest discover -s tests
```

Para rodar apenas um arquivo de teste específico:
```bash
python -m unittest tests/test_auth.py
```

> [!NOTE]
> O comando canônico é `unittest`. `pytest tests -q` falha na **coleta** de `tests/test_provedores_ia.py`: a função `testar_chave` (importada de `provedores_ia.py`) começa com `test` e o pytest tenta tratá-la como caso de teste, pedindo fixtures para os parâmetros `provedor`, `chave` e `modelo`. Isso não indica falha da suíte — com `unittest` os 290 testes passam.

---

## 📈 Futuras Expansões (Próximos Passos recomendados)

Ao adicionar novos recursos ao **Gabaritei Questões**, certifique-se de expandir a suíte seguindo estas fases propostas:

1. **Painel do Aluno e Questões (Fase 4 - Consolidada):** Cobertura completa de painéis estatísticos, cálculo de curvas de esquecimento e resolução de questões com streak.
2. **Integração com IA (Fase 6 - Consolidada):** Cobertura de explicações pedagógicas com suporte visual e persistência (/api/ia_explica) e geração de resumos/flashcards (/api/ia/gerar_estudo).
