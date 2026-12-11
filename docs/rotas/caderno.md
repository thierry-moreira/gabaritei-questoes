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
    1. Recupera o nome do caderno e a lista dos IDs das questões associadas a ele (ordenada por `caderno_questoes.ordem`; em ambiente sem a migration aplicada, usa o fallback sem ordenação explícita).
    2. Busca o bloco detalhado das questões diretamente através da `view_questoes_completa` usando filtragem em massa (`.in_("id_questao", ids_questoes)`).
    3. Cruza os IDs com o histórico do estudante (`historico_respostas`) para obter os acertos e erros ocorridos especificamente nessas questões.
*   **Coloração de Desempenho**: As questões resolvidas são renderizadas com badges indicativas:
    *   `Badge Verde (Acerto)`: Se o ID da questão está presente em `ids_acertos`.
    *   `Badge Vermelha (Erro)`: Se o ID da questão está presente em `ids_erros`.

### 3. API assíncrona de CRUD (`/api/cadernos/...`)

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

- **Fonte única dos filtros:** `filtros_questoes.py` normaliza query string/JSON, carrega catálogos, aplica os filtros na `view_questoes_completa`, conta com `HEAD` + count exato e seleciona os IDs. `rotas/questao.py` e `rotas/caderno.py` usam o mesmo módulo — não existe uma segunda regra de filtros para cadernos.
- **Macro Jinja único:** `templates/components/sidebar_filtros.html` expõe `render_filtros_campos(...)` (campos puros) usado pela sidebar de Questões e pelo modal `#modalGerarCaderno`. `render_sidebar_filtros` continua montando o accordion, filtros salvos e botões da tela de Questões.
- **JS compartilhado:** `static/js/filtros_questoes.js` cuida de busca, cascatas (matéria → assunto e órgão → cargo), leitura/limpeza de estado, chips e do evento `filtros:alterados`. `questoes_common.js` apenas delega; `criador_caderno.js` consome o mesmo estado no modal.
- **Tópico e subtópicos:** marcar um tópico inclui implicitamente todos os seus subtópicos. Só o tópico aparece marcado e o filtro viaja como `id_topico`; a `view_questoes_completa` deriva o tópico do subtópico de cada questão, então a seleção cobre todos os filhos sem gerar chips extras. Subtópicos individuais continuam selecionáveis quando o tópico não está marcado.
- **Órgão e cargo:** mesma semântica de grupo. Marcar o órgão envia apenas `id_orgao` e cobre todos os cargos dele (a view já associa cada questão ao órgão); só o órgão aparece marcado. Marcar um cargo específico desmarca o órgão pai para evitar filtros redundantes.
- **Contagem em tempo real:** cada alteração de filtro agenda (debounce de 400 ms) um POST em `/api/cadernos/contar`; o botão "Gerar caderno" só habilita quando há nome, quantidade válida (1..500 ou vazio = todas) e total > 0.
- **Ordem:** "Padrão (ID)" usa `id_questao`; "Aleatória" usa a coluna `ordem_aleatoria` já existente na view. A ordem escolhida é gravada em `caderno_questoes.ordem` e respeitada em `visualizar_caderno`.
- **Criação em série:** após o sucesso, o modal permanece aberto com filtros, pasta, quantidade e nome preservados, e o retorno é um toast não bloqueante. A listagem só é recarregada quando o modal é fechado, permitindo gerar vários cadernos sem reconfigurar os filtros.
- **Layout do modal:** workspace em abas para as 8 categorias de filtro, com listas de rolagem própria e painel de resumo. Acima de 1100 px o resumo fica em coluna fixa à direita; abaixo disso, os filtros mantêm altura limitada e o resumo desce no corpo rolável do modal.

> [!NOTE]
> **Migration aplicada em 2026-12-10** (versão `20261210140149`):
> `docs/migrations/caderno_filtros_ordem.sql` alinha
> `caderno_questoes.id_questao` para `bigint`, adiciona `ordem`, trigger, índice
> único e a RPC transacional. A geração por filtros está ativa. O fallback sem
> ordenação e a resposta **503** permanecem apenas como proteção para ambientes
> onde a migration ainda não foi aplicada.
