# 📁 Documentação Técnica: `rotas/caderno.py` (Gestão de Cadernos de Questões)

O módulo de **Cadernos de Estudos** oferece uma solução robusta para organização personalizada de conteúdos dentro do Gabaritei. Ele atua como um sistema de pastas virtuais onde os estudantes agrupam questões por afinidade, tema ou estratégia de revisão, contando com análises de acertos e erros contextualizadas por caderno.

---

## 🛠️ Arquitetura de Dados

O ecossistema de cadernos de estudos é sustentado por duas tabelas principais e uma visão consolidada no Supabase:

```mermaid
erDiagram
    users ||--o{ cadernos : "cria"
    cadernos ||--o{ caderno_questoes : "contem"
    questoes ||--o{ caderno_questoes : "associada"
    caderno_questoes }|--|| view_questoes_completa : "busca detalhes"

    cadernos {
        uuid id_caderno PK
        int id_usuario FK
        text nome_caderno
        timestamptz criado_em
        bigint progresso_questao_id FK
    }

    caderno_questoes {
        uuid id_caderno PK
        bigint id_questao PK
        int id_usuario FK
        int ordem
    }
```

*   **`cadernos`**: Armazena a estrutura do caderno de forma isolada por usuário.
*   **`caderno_questoes`**: Tabela associativa (junção n-para-n) que mapeia o vínculo atômico entre um caderno e uma questão.
*   **`view_questoes_completa`**: View unificada que consolida textos bases, enunciados, alternativas e taxonomia das questões de modo a evitar múltiplos joins custosos nas rotas de visualização.

---

## 🔄 Fluxo de Trabalho e Ciclo de Vida do Caderno

O diagrama de sequência abaixo descreve a criação e alimentação de um caderno, destacando as travas de segurança:

```mermaid
sequenceDiagram
    autonumber
    actor Aluno
    participant FE as Frontend (JS)
    participant BE as Backend (Flask)
    participant DB as Banco de Dados (Supabase)

    Aluno->>FE: Clicar em "Novo Caderno" em Meus Cadernos
    FE->>BE: POST /api/cadernos/contar {filtros}
    BE->>DB: HEAD + count em view_questoes_completa
    DB-->>BE: total (sem baixar questões)
    BE-->>FE: {total, limite: 500}

    Aluno->>FE: Clicar em "Gerar caderno"
    FE->>BE: POST /api/cadernos/gerar {nome, id_pasta, quantidade, ordem, filtros}
    BE->>BE: Reexecuta os filtros no servidor (nunca confia em IDs do cliente)
    BE->>DB: RPC criar_caderno_com_questoes(nome, pasta, aluno, ids[])
    Note over DB: Transação única: caderno + vínculos<br/>ou nada (rollback)
    DB-->>BE: {id_caderno, total}
    BE-->>FE: {success: true, caderno, total_questoes}
    FE-->>Aluno: Toast de sucesso; modal permanece aberto com filtros para criar em série
    Note over FE: Ao fechar o modal após criar, a listagem é recarregada

    Aluno->>FE: Clicar em "Salvar na Pasta" (Questão Q)
    FE->>BE: POST /api/cadernos/salvar {id_caderno, id_questao}
    BE->>DB: INSERT INTO caderno_questoes {id_caderno, id_questao, id_usuario}
    Note over DB: Trigger atribui a próxima ordem
    alt Inserção bem sucedida
        DB-->>BE: Confirmado
        BE-->>FE: Retorna JSON {success: true}
        FE-->>Aluno: Alerta verde "Salvo com sucesso!"
    else Questão duplicada no caderno
        DB-->>BE: Erro "Unique Constraint Violation"
        BE-->>FE: Retorna JSON {success: false, error: "Questão já cadastrada"}
        FE-->>Aluno: Alerta amarelo "Esta questão já está neste caderno"
    end
```

---

## 🧭 Detalhamento das Rotas e Integrações de API

### 1. Painel e Listagem Física (`/aluno/meus_cadernos`)
*   **Método**: `GET`
*   **Acesso**: `@aluno_required` (Restrito a estudantes autenticados).
*   **Lógica**: Carrega de forma síncrona todos os cadernos cuja propriedade pertence ao estudante ativo (`current_user.id`) e renderiza o template dinâmico `questoes/cadernos.html`.
*   **Robustez**: Em caso de falha de conexão ou timeout com o Supabase, um fallback elegante exibe uma tela limpa informando a instabilidade momentânea sem derrubar a aplicação.

### 2. Painel de Estudos e Desempenho Contextual (`/aluno/caderno/<id_caderno>`)
*   **Método**: `GET`
*   **Acesso**: `@aluno_required`
*   **Lógica**:
    1. Recupera o nome do caderno e o ponteiro `cadernos.progresso_questao_id` (quando a migration `caderno_progresso_retomada.sql` está aplicada; sem ela, a rota segue funcionando e apenas não persiste o cache).
    2. Carrega os IDs das questões na ordem gravada em `caderno_questoes.ordem` (em ambiente sem a migration `caderno_filtros_ordem`, usa o fallback sem ordenação explícita).
    3. Cruza os IDs com o histórico **do caderno** (`historico_respostas` filtrado por `id_usuario` + `id_caderno`) para obter respondidas, acertos e erros apenas das tentativas feitas naquele caderno. Respostas da página geral ou de outro caderno ficam de fora, então um caderno novo começa zerado mesmo que o aluno já tenha respondido as mesmas questões em outro lugar.
    4. Busca os detalhes somente das **10 questões da página atual** na `view_questoes_completa` (`.in_("id_questao", ids_pagina)`), reduzindo o payload em cadernos grandes.
*   **Retomada automática**: a posição de retomada é a **primeira questão ainda não respondida** na ordem do caderno. Com 50 questões, 21 respondidas e 10 por página, a próxima abertura cai na página 3, na questão 22. Se todas foram respondidas, retoma a última questão (fim do caderno). Sem `?page=` na URL, a rota responde `302` para `?page=N#questao-<id>`; com `?page=` explícito, respeita a navegação do aluno (a página é limitada entre 1 e o total). O ponteiro é recalculado a cada abertura e também após cada resposta enviada pela própria página do caderno, corrigindo respostas feitas em outra tela e questões removidas do caderno. O cache fica em `cadernos.progresso_questao_id` (FK para `questoes`, `ON DELETE SET NULL`) e nunca substitui o histórico como fonte de verdade.
*   **Paginação**: 10 questões por página, com o mesmo componente `templates/components/pagination.html` da tela de Questões. O cabeçalho mostra "X de Y respondidas" e "Página A de B".
*   **Coloração de Desempenho**: As questões resolvidas são renderizadas com badges indicativas:
    *   `Badge Verde (Acerto)`: Se o ID da questão está presente em `ids_acertos`.
    *   `Badge Vermelha (Erro)`: Se o ID da questão está presente em `ids_erros`.
*   **Cronômetro da sessão**: ao abrir o caderno, o frontend inicia um contador local (`static/js/caderno_timer.js`) exibido no cabeçalho, com botão para pausar/retomar. O mostrador é calculado a partir de `Date.now()` (não da soma de ticks), então permanece preciso mesmo com a aba em segundo plano. O estado (tempo acumulado e pausado/andamento) é guardado em `sessionStorage` por caderno, então trocar de página ou recarregar dentro da mesma aba não zera a contagem; fechar a aba encerra a sessão. O objeto `window.CadernoTimer` expõe `pause()`, `resume()`, `isRunning()`, `getElapsedSeconds()`, `getQuestionElapsedMs(id)` e `stopQuestion(id)`.
*   **Tempo por questão**: além do contador da sessão, o mesmo script observa a visibilidade dos cards (`IntersectionObserver`, com fallback sem ele) e acumula, por questão, apenas o tempo em que o card esteve na tela e o cronômetro estava rodando. Ao responder, `static/js/questoes_common.js` lê `getQuestionElapsedMs(id)`, envia `tempo_resposta_ms` junto de `id_caderno` para `/aluno/responder` e chama `stopQuestion(id)`. O backend valida o valor (inteiro entre 1 ms e 24 h) e só grava quando a resposta partiu do caderno; respostas antigas ou fora do caderno ficam com a coluna `NULL`.

### 3. Estatísticas do Caderno (`/aluno/caderno/<id_caderno>/estatisticas`)
*   **Método**: `GET`
*   **Acesso**: `@aluno_required` + `@limiter.exempt`
*   **Lógica**: valida a posse do caderno com o mesmo guard da visualização (caderno alheio/inexistente devolve **404**) e agrega, em `estatisticas_caderno.py`, o histórico de todas as questões do caderno. A tela é `templates/questoes/caderno_estatisticas.html`, com `static/js/caderno_estatisticas.js` (Chart.js) e `static/css/caderno_estatisticas.css`.
*   **Fonte de verdade**: `historico_respostas` filtrado por `id_usuario` + `id_caderno` (o mesmo caderno da rota). Respostas globais (`id_caderno IS NULL`) e de outros cadernos não entram na agregação. Uma questão pode ter várias tentativas dentro do caderno; a situação atual usa a **tentativa mais recente** (`criado_em`, desempatada por `id_historico`). "Respondidas" conta IDs distintos com pelo menos uma tentativa no caderno.
*   **Métricas**:
    *   total, respondidas e não respondidas;
    *   acerto nas respondidas (acertos ÷ respondidas) e acerto no total do caderno (acertos ÷ total), com alternância na interface;
    *   acerto e relevância por tópico e por subtópico (relevância = questões do grupo ÷ total do caderno);
    *   tempo médio por questão (média das tentativas com tempo medido) e tempo médio por grupo (média dos tempos médios das questões do grupo, para não inflar grupos com muitas tentativas);
    *   tabela por questão com posição, página de retomada, situação, tentativas e tempo médio.
*   **Dados de apoio**: tópico/subtópico vêm de `view_questoes_completa`; como a view não expõe `nome_subtopico`, os nomes são buscados em `subtopicos` apenas para os IDs presentes no caderno. Consultas são feitas em lotes de 100 IDs.
*   **Degradação**: se a coluna `id_caderno` ainda não existir, o histórico do caderno é tratado como vazio (a página abre, mas não há como isolar tentativas antigas); sem `tempo_resposta_ms`, a consulta cai para a versão sem tempo e a página mostra "sem tempo medido". Caderno sem questões exibe um estado vazio com atalho para Meus Cadernos.
*   **Acesso na interface**: botão "Estatísticas" no cabeçalho de `visualizar.html` e item no menu de cada card em `cadernos.html`.

### 4. API assíncrona de CRUD (`/api/cadernos/...`)

Para garantir uma experiência de uso rápida e sem reloads na interface web, as seguintes APIs em formato JSON são implementadas:

*   **`listar_cadernos`** (`GET /api/cadernos`):
    Retorna uma lista contendo todos os cadernos criados pelo usuário. Muito usada em combos suspensos (dropdowns) na tela de resolução de questões globais.
*   **`criar_caderno`** (`POST /api/cadernos/novo`):
    Cria a entidade caderno para o usuário autenticado, sem questões (usado pelo atalho da tela de Questões).
*   **`contar_questoes_caderno`** (`POST /api/cadernos/contar`):
    Recebe `{filtros}` e responde apenas `{total, limite, total_limitado}` usando `HEAD` + `count=exact` na `view_questoes_completa`; não baixa questões. É a contagem em tempo real do modal de geração.
*   **`gerar_caderno_com_filtros`** (`POST /api/cadernos/gerar`):
    Recebe `{nome, id_pasta, quantidade, ordem, filtros}`. O backend valida nome (até 120), pasta (dono), quantidade (1..500) e reexecuta a consulta de questões publicadas — o cliente não envia IDs. A criação do caderno e o INSERT em lote dos vínculos acontecem dentro da RPC transacional `criar_caderno_com_questoes`; zero resultados ou qualquer erro não deixam caderno vazio/parcial. Em ambiente sem a migration `caderno_filtros_ordem.sql`, a rota responde **503** com a instrução de aplicação (no projeto de produção ela está aplicada desde 2026-12-10).
*   **`salvar_na_pasta`** (`POST /api/cadernos/salvar`):
    Valida que `id_caderno` pertence ao aluno autenticado antes de inserir o vínculo; caderno alheio/inexistente devolve **404** sem INSERT. Protege o banco de redundâncias, capturando violações de chaves únicas (`duplicate key`) e convertendo-as em avisos amigáveis. A FK composta `(id_caderno, id_usuario) -> cadernos(id_caderno, id_usuario)` é o backstop no banco.
*   **`remover_questao_caderno`** (`POST /api/cadernos/remover_questao`):
    Desfaz a relação na tabela `caderno_questoes` mantendo a integridade da questão e do caderno no sistema.
*   **`excluir_caderno`** (`POST /api/cadernos/excluir/<id_caderno>`):
    Deleta o caderno. O relacionamento em banco garante a remoção em cascata (`ON DELETE CASCADE`) dos vínculos das questões sem gerar órfãos.

---

## 🔐 Blindagem e Padrões de Segurança

> [!IMPORTANT]
> **Defesa Estrita contra IDOR (Insecure Direct Object Reference)**:
> Nenhuma query SQL de leitura, alteração ou exclusão confia no ID do usuário vindo da requisição sem passar pela sessão do servidor. Todas as operações atômicas no banco de dados aplicam obrigatoriamente a cláusula de isolamento:
> ```python
> .eq("id_usuario", current_user.id)
> ```
> Na visualização (`visualizar_caderno`), o filtro vai tanto em `cadernos` quanto em `caderno_questoes` e caderno alheio devolve **404**. Na escrita (`salvar_na_pasta`), o `id_caderno` do payload é validado contra `current_user.id` antes do INSERT. No banco, a FK composta `caderno_questoes (id_caderno, id_usuario) -> cadernos (id_caderno, id_usuario)` e as policies de INSERT/UPDATE repetem a regra — isso garante que um estudante malicioso jamais consiga visualizar, criar cadernos no nome de outros alunos, deletar cadernos alheios ou adulterar relacionamentos de terceiros trocando IDs (UUID/numéricos) no payload HTTP.

> [!NOTE]
> **Isenção de Rate Limits (`@limiter.exempt`)**:
> As APIs assíncronas de cadernos são isentas de rate limit agressivos para prevenir que interações rápidas do usuário (ex: adicionar rapidamente várias questões a pastas diferentes ou criar múltiplos cadernos de revisão em sequência) gerem falsos positivos no sistema de segurança, impedindo o fluxo de estudos.

---

## 🧩 Filtros compartilhados e frontend do criador

- **Fonte única dos filtros:** `filtros_questoes.py` normaliza query string/JSON, carrega catálogos, aplica os filtros na `view_questoes_completa`, conta com `HEAD` + count exato e seleciona os IDs. **Tag e escolaridade usam checkboxes e aceitam múltiplos valores**, repetidos na query string ou enviados como arrays no JSON; valores diferentes dentro do mesmo campo são combinados com `OR`. As tags permitidas são **Miscelânea**, **Jurisprudência/Súmula** e **Doutrina**, validadas por allowlist e pesquisadas tanto no array `tags` quanto na coluna legada somente quando `tags` é `NULL`. Links e payloads antigos com um único valor continuam aceitos. `rotas/questao.py` e `rotas/caderno.py` usam o mesmo módulo — não existe uma segunda regra de filtros para cadernos.
- **Macro Jinja único:** `templates/components/sidebar_filtros.html` expõe `render_filtros_campos(...)` (campos puros) usado pela sidebar de Questões e pelo modal `#modalGerarCaderno`. `render_sidebar_filtros` continua montando o accordion, filtros salvos e botões da tela de Questões.
- **JS compartilhado:** `static/js/filtros_questoes.js` cuida de busca, cascatas (matéria → assunto e órgão → cargo), leitura/limpeza de estado, chips e do evento `filtros:alterados`. `questoes_common.js` apenas delega; `criador_caderno.js` consome o mesmo estado no modal.
- **Tópico e subtópicos:** marcar um tópico inclui implicitamente todos os seus subtópicos. Só o tópico aparece marcado e o filtro viaja como `id_topico`; a `view_questoes_completa` deriva o tópico do subtópico de cada questão, então a seleção cobre todos os filhos sem gerar chips extras. Subtópicos individuais continuam selecionáveis quando o tópico não está marcado. Tópicos e subtópicos de ramos diferentes são combinados com `OR`; assim, selecionar um assunto sem questões não zera a contagem dos demais.
- **Órgão e cargo:** mesma semântica de grupo. Marcar o órgão envia apenas `id_orgao` e cobre todos os cargos dele (a view já associa cada questão ao órgão); só o órgão aparece marcado. Marcar um cargo específico desmarca o órgão pai para evitar filtros redundantes. Órgãos e cargos de ramos diferentes também são combinados com `OR`.
- **Contagem em tempo real:** cada alteração de filtro agenda (debounce de 400 ms) um POST em `/api/cadernos/contar`; o botão "Gerar caderno" só habilita quando há nome, quantidade válida (1..500 ou vazio = todas) e total > 0.
- **Ordem:** "Padrão (ID)" usa `id_questao`; "Aleatória" usa a coluna `ordem_aleatoria` já existente na view. A ordem escolhida é gravada em `caderno_questoes.ordem` e respeitada em `visualizar_caderno`.
- **Criação em série:** após o sucesso, o modal permanece aberto com filtros, pasta, quantidade e nome preservados, e o retorno é um toast não bloqueante. A listagem só é recarregada quando o modal é fechado, permitindo gerar vários cadernos sem reconfigurar os filtros.
- **Layout do modal:** workspace em abas para as 9 categorias de filtro, incluindo tag, com listas de rolagem própria e painel de resumo. Acima de 1100 px o resumo fica em coluna fixa à direita; abaixo disso, os filtros mantêm altura limitada e o resumo desce no corpo rolável do modal.

> [!NOTE]
> **Migration aplicada em 2026-12-10** (versão `20261210140149`):
> `docs/migrations/caderno_filtros_ordem.sql` alinha
> `caderno_questoes.id_questao` para `bigint`, adiciona `ordem`, trigger, índice
> único e a RPC transacional. A geração por filtros está ativa. O fallback sem
> ordenação e a resposta **503** permanecem apenas como proteção para ambientes
> onde a migration ainda não foi aplicada.

> [!NOTE]
> **Retomada em cadernos** (`docs/migrations/caderno_progresso_retomada.sql`,
> aplicada em 2026-12-11 na versão `20261211235912`):
> adiciona `cadernos.progresso_questao_id bigint` (FK para `questoes` com
> `ON DELETE SET NULL`) e um índice parcial para a FK. A migration é
> idempotente e não altera RLS/grants: a policy de UPDATE owner-only de
> `cadernos` já cobre o novo campo. Sem a coluna, a rota continua calculando a
> retomada pelo histórico, mas não persiste o cache.

> [!NOTE]
> **Histórico isolado por caderno** (`docs/migrations/historico_respostas_id_caderno.sql`,
> aplicada em 2026-12-12 na versão `20261212014914`):
> adiciona `historico_respostas.id_caderno uuid` nullable, FK para `cadernos`
> com `ON DELETE CASCADE`, índice parcial `(id_usuario, id_caderno, id_questao)`
> e grants por coluna. A página do caderno, a retomada e as estatísticas leem
> somente as tentativas com o UUID do caderno; a página geral de questões e a
> vitrine SEO leem somente `id_caderno IS NULL`. A validação de ownership em
> `/aluno/responder` confirma em `caderno_questoes` que a questão pertence ao
> caderno do aluno antes de gravar o vínculo. Sem a coluna, a resposta continua
> sendo gravada sem origem e o histórico do caderno aparece vazio.
