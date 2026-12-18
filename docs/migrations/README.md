# Migrations do banco (Supabase)

Este diretório é a **fonte de verdade versionada** das mudanças de schema/RLS
aplicadas ao projeto Supabase `ivhuaevrrkrnagbqmnwc` (produção). O histórico
executado fica em `supabase_migrations.schema_migrations` e pode ser conferido
com `list_migrations` (MCP) ou no dashboard.

## Como aplicar

1. **Via MCP (recomendado):** use `apply_migration` com o conteúdo do arquivo
   `.sql` e um `name` curto (ex.: `rls_owner_only_e_conteudo_publico`). A
   ferramenta executa a migration em transação e registra a versão.
2. **Via SQL Editor:** cole o conteúdo do arquivo e execute. Os arquivos são
   idempotentes (`drop policy if exists` / `create or replace`) e podem ser
   reaplicados com segurança.
3. **Não** inclua `begin`/`commit` no arquivo de migration: o `apply_migration`
   já controla a transação. Scripts de teste (como `test_rls_f01.sql`) são a
   exceção — eles abrem transação e terminam em `rollback` de propósito.

Depois de aplicar uma migration que mexa em RLS/grants, rode os advisors de
segurança (`get_advisors` tipo `security`) e o teste correspondente.

## Flashcards com categoria do mesmo dono — aplicado em 17/12/2026 (versão `20261217003136`)

- Migration: `flashcards_categoria_mesmo_dono.sql`.
- Garantias: pré-checagem sem apagar dados, `UNIQUE(id_categoria,id_usuario)`, FK composta com `ON DELETE CASCADE`, índice de suporte e policies de INSERT/UPDATE com validação da categoria.
- Compatibilidade: `id_categoria NULL` permanece permitido. A pré-checagem encontrou 8 cards, nenhum sem categoria e nenhum com dono divergente.
- Validação: migration executada duas vezes com rollback antes da aplicação; depois, `test_flashcards_categoria_mesmo_dono.sql` aprovou estrutura, FK, RLS, INSERT e UPDATE cross-tenant com rollback e sem persistir fixtures.
- Advisors posteriores: nenhum achado novo de schema/performance; permanece apenas o aviso externo `auth_leaked_password_protection`, que exige configuração no Supabase Auth.

## Edital em Questões v2 — aplicado em produção em 14/12/2026

Arquivos, na ordem obrigatória:

| Ordem | Arquivo | Papel |
|---|---|---|
| 1 | `edital_v2_fase1_fundacao.sql` | Histórico com edital/origem/tempo/request_id, RLS do vínculo, ciclo, alvos e filtros, blocos, pesos, modelos, índices e comentários de obsolescência. |
| 2 | `edital_v2_fase1_consultas.sql` | Desempenho global por tópico/subtópico, incidência, cotas do ciclo, evolução e cards agregados. |
| 3 | `edital_v2_fase1_pool_resposta.sql` | Pools inédita/errada/acertada antiga, resposta idempotente e avanço de ciclo com guarda de concorrência. |
| 4 | `edital_v2_fase3_cadastro.sql` | Catálogo e salvamento transacional completo. |
| 5 | `edital_v2_fase3_modelo_ficticio.sql` | Exemplo de modelo claramente fictício e não publicado. |
| 6 | `edital_v2_fase1_indice_blocos_usuario.sql` | Incremento posterior aos advisors para cobrir a FK `editais_blocos.id_usuario`. |
| 7 | `edital_v2_cards_colunas_historico_explicitas.sql` | Corrige `id_edital` ambíguo nos cards após a nova coluna do histórico; incluída na integração. |
| 8 | `edital_v2_historico_por_edital.sql` | Isola métricas, inéditas, revisões, cards, evolução e pools pelo `id_edital`, sem backfill do histórico global. |
| 9 | `edital_v2_escolaridade_multipla.sql` | Aceita arrays de escolaridades no pool com `OR`, preservando o formato legado em string e a lista vazia como ausência de filtro. |

Testes:

- `test_edital_v2_fase1.sql` e `test_edital_v2_fase3.sql`: asserções estruturais com `rollback`;
- `test_edital_v2_integracao.sql`: criação, RLS entre dois alunos, idempotência e escolaridade múltipla/legada com `rollback`;
- `tests/edital/`: funções puras, serviços, repositório, rotas e renderização;
- `static/js/__tests__/edital_estudo.test.js`: sessão sem reload e cronômetro;
- `static/js/__tests__/edital_wizard.test.js`: restauração da escolaridade legada e envio de múltiplos valores;
- `static/js/__tests__/progresso.test.js`: aplicação e limites das barras compartilhadas.

> **Aplicação autorizada e concluída neste ambiente de produção em 14/12/2026, com isolamento do histórico revisado em 15/12/2026.** As cinco migrations principais e os três incrementos foram registrados no histórico. Os dois testes estruturais e a integração transacional com dois usuários passaram com `rollback`, sem persistir dados de teste. A integração também comprova que resposta global anterior não contamina edital novo. Os testes Python/Jest e a análise `pglast` foram executados. O modo de compatibilidade permanece apenas para outros bancos sem as migrations.
>
> **Escolaridade múltipla aplicada em 18/12/2026 (versão `20261218084507`).** A migration `edital_v2_escolaridade_multipla` atualiza somente `fn_edital_pool`, sem mudar assinatura, RLS ou grants. A integração transacional validou arrays com correspondência por `OR`, exclusão quando nenhum valor corresponde, string legada e array vazio. O teste isola a questão via `p_excluir` para evitar o caráter aleatório do corte do pool. Nenhum dado de teste persistiu.

As colunas/tabelas legadas não são removidas. `editais_progresso` e os contadores antigos não são mais escritos pelo fluxo v2. A edição de um edital substitui apenas sua configuração por RPC transacional; o histórico global de respostas é preservado.

## Tag das questões na view do aluno (aplicada em 2026-12-12)

Arquivos:

| Arquivo | Papel |
|---|---|
| `questoes_tag_view.sql` | **Aplicada em 2026-12-12 (versão `20261212151404`).** Projeta `questoes.tag` ao final de `view_questoes_completa`, preservando `security_invoker = true`. |
| `tests/test_caderno.py` | Testa a normalização e o filtro exato da tag na view compartilhada por Questões e Cadernos. |

A migration não altera linhas, políticas RLS, grants nem permissões da view.
Ela é necessária porque o app consulta `view_questoes_completa`, que antes não
projetava a nova coluna `questoes.tag`. Depois da atualização, o app aplica
`.eq("tag", valor)` diretamente na view, evitando carregar listas de IDs ou
fazer filtros incompletos. O catálogo compartilhado pelo filtro é uma allowlist
de três valores: `Miscelânea`, `Jurisprudência/Súmula` e `Doutrina`.

### Validação

- A view expõe `tag text` como última coluna e continua com
  `security_invoker = true`.
- A consulta pelo Data API com a chave anon e `.eq("tag", "Miscelânea")`
  funcionou. No momento da aplicação ainda não havia tags preenchidas, então o
  resultado esperado foi zero questões.
- Os advisors de segurança e performance não apontaram problemas novos
  relacionados à migration.

## Caderno por filtros — ordem, tipo e RPC transacional (aplicada em 2026-12-10)

Arquivos:

| Arquivo | Papel |
|---|---|
| `caderno_filtros_ordem.sql` | **Aplicada em 2026-12-10 (versão `20261210140149`).** Alinha `caderno_questoes.id_questao` para `bigint`, adiciona `caderno_questoes.ordem`, backfill, trigger de ordem automática, índice único `(id_caderno, ordem) INCLUDE (id_questao)` e a RPC `public.criar_caderno_com_questoes(text, uuid, integer, bigint[])`. |
| `tests/test_caderno.py` | Testes Python da contagem, geração, ordem, 0 resultados, pasta estrangeira, validação de quantidade e 503 sem migration. |

### O que a migration garante

- **Tipo alinhado:** `caderno_questoes.id_questao` passa de `integer` para
  `bigint`, igual a `questoes.id_questao`. Isso elimina o cast de atribuição no
  INSERT em lote e evita que IDs grandes quebrem a geração ou o fluxo de
  salvar questão avulsa.
- **Ordem de exibição:** `caderno_questoes.ordem` é `NOT NULL`, positiva e
  protegida por um índice único `(id_caderno, ordem) INCLUDE (id_questao)`.
  O backfill usa `row_number()` por caderno (ID da questão como desempate) e
  posiciona as linhas nulas depois do maior `ordem` existente — reaplicar não
  reordena nem cria posições duplicadas. O `INCLUDE` permite index-only scan
  na leitura ordenada (`id_questao, ordem`).
- **Fluxo antigo preservado:** o trigger `trg_atribuir_ordem_caderno_questao`
  preenche `ordem` com `max(ordem)+1` quando `/api/cadernos/salvar` insere sem
  a coluna. A linha do caderno é travada (`FOR UPDATE`) para serializar
  INSERTs concorrentes.
- **Geração atômica:** a RPC `criar_caderno_com_questoes` roda
  `SECURITY INVOKER` (RLS do JWT continua valendo), confere o dono via
  `public.eh_dono_do_aluno`, valida pasta/nome/limite de 500, descarta questões
  não publicadas, deduplica preservando a ordem e insere caderno + vínculos em
  uma única transação. Qualquer erro desfaz tudo — não sobra caderno vazio nem
  parcial.
- **Limite de pasta mantido:** o trigger existente
  `trg_limite_cadernos_pasta` continua valendo (25 cadernos por pasta) e o app
  converte `P0001` em mensagem amigável.
- **Permissões:** `EXECUTE` da RPC revogado de `public`/`anon` e concedido
  apenas a `authenticated`. A função de trigger em `private` também tem
  `EXECUTE` revogado de `public`, `anon`, `authenticated` e `service_role`
  (trigger não depende do privilégio do chamador).

### Como aplicar (histórico)

1. Aplicada em 2026-12-10 via MCP `apply_migration`, com o nome
   `caderno_filtros_ordem` (versão `20261210140149`).
2. Não há script SQL de teste próprio; a validação é feita pelos testes Python
   (`tests.test_caderno` e `tests.test_aluno_questoes`) e pelo fluxo manual:
   Meus Cadernos → Novo Caderno → filtrar → conferir contagem → gerar.
3. A rota **503** e o fallback de `visualizar_caderno` continuam no código como
   proteção para ambientes onde a migration ainda não foi aplicada (a coluna
   ausente gera `42703`). No projeto de produção, a geração já está ativa.

> [!NOTE]
> Na aplicação, `caderno_questoes` tinha **0 linhas**, então o `ALTER TYPE`, o
> backfill e a constraint única foram instantâneos. Em uma base grande, agende
> a janela de manutenção: `ALTER TABLE ... TYPE` e a criação da constraint
> pedem lock exclusivo da tabela.

### Validação feita

- Antes da aplicação, o arquivo foi executado **duas vezes** em uma transação
  com `ROLLBACK`, validando sintaxe, dependências, backfill, constraints,
  funções e idempotência.
- Depois da aplicação, a estrutura foi conferida no banco: `id_questao` é
  `bigint`, `ordem` é `NOT NULL`, a unique `(id_caderno, ordem) INCLUDE
  (id_questao)` e o check `ordem > 0` existem, e RPC/trigger/função estão
  criados.
- A RPC foi testada de ponta a ponta com JWT simulado (`authenticated`) dentro
  de uma transação com `ROLLBACK`: geração padrão, preservação da ordem
  recebida, deduplicação, lista vazia (`22023`), pasta inexistente (`P0002`),
  nome vazio (`22023`), dono divergente (`42501`) e o trigger do fluxo
  `/api/cadernos/salvar`. Os 8 cenários passaram e nada persistiu.
- Advisors após a aplicação: nenhum achado novo de segurança ligado a esta
  migration. O advisor de performance segue apontando FKs compostas sem índice
  dedicado (`caderno_questoes_caderno_dono_fkey`, `cadernos_id_pasta_fkey`) —
  achados pré-existentes, sem impacto com a tabela vazia; avaliar índice
  composto se o volume crescer.

### Rollback manual

```sql
drop function if exists public.criar_caderno_com_questoes(text, uuid, integer, bigint[]);
drop trigger if exists trg_atribuir_ordem_caderno_questao on public.caderno_questoes;
drop function if exists private.atribuir_ordem_caderno_questao();
alter table public.caderno_questoes drop constraint if exists caderno_questoes_ordem_unica;
alter table public.caderno_questoes drop constraint if exists caderno_questoes_ordem_positiva;
alter table public.caderno_questoes drop column if exists ordem;
-- Só reverta o tipo se todos os IDs de questão couberem em integer:
-- alter table public.caderno_questoes alter column id_questao type integer;
```

> [!WARNING]
> O rollback acima apaga a ordem gravada. Use apenas em ambiente de teste ou
> com backup; em produção, o normal é manter a migration aplicada. Reverter
> `id_questao` para `integer` pode falhar se existir vínculo com ID maior que
> 2.147.483.647.

## Retomada do estudo em cadernos (aplicada em 2026-12-11)

Arquivos:

| Arquivo | Papel |
|---|---|
| `caderno_progresso_retomada.sql` | **Aplicada em 2026-12-11 (versão `20261211235912`).** Adiciona `cadernos.progresso_questao_id bigint`, FK para `questoes(id_questao)` com `ON UPDATE CASCADE`/`ON DELETE SET NULL` e índice parcial `cadernos_progresso_questao_idx`. |
| `test_caderno_progresso_retomada.sql` | Teste transacional (rollback): tipo da coluna, FK/SET NULL, índice parcial, persistência do ponteiro e rejeição de questão inexistente. |
| `tests/test_progresso_caderno.py` | Testes unitários da primeira não respondida, página, total de páginas e atualização após resposta. |
| `tests/test_caderno.py` | Regressão da paginação, redirect `?page=N#questao-<id>`, progresso persistido e retomada da última questão. |

### O que a migration garante

- **Cache de retomada:** `progresso_questao_id` guarda a próxima questão a
  estudar (primeira não respondida na ordem do caderno). O histórico continua
  sendo a fonte de verdade: a rota recalcula a posição a cada abertura e grava
  o cache.
- **Integridade:** a FK para `questoes` impede IDs inválidos e o
  `ON DELETE SET NULL` limpa o ponteiro quando a questão é apagada. A FK é
  indexada por um índice parcial (`WHERE progresso_questao_id IS NOT NULL`),
  que cobre o `SET NULL` sem indexar a maioria dos cadernos sem progresso.
- **Sem mudança de RLS:** a policy de UPDATE owner-only de `cadernos`
  (`eh_dono_do_aluno(id_usuario)`) já autoriza o dono a gravar o campo; a
  leitura owner-only também já cobre a coluna. Nenhum grant novo é necessário.
- **Compatibilidade:** sem a coluna, as rotas continuam funcionando e apenas
  não persistem o cache (fallback com `42703`); o restante da retomada é
  calculado pelo histórico.

### Como rodar o teste

1. Execute `test_caderno_progresso_retomada.sql` no SQL Editor ou via MCP
   `execute_sql`. O script usa uma questão real apenas como referência e
   termina com `ROLLBACK` — nada fica no banco.
2. Resultado esperado: `Todos os testes passaram`.
3. Depois da aplicação, confira a coluna/constraint/índice e rode os advisors
   de segurança e performance.

### Rollback manual

```sql
drop index if exists public.cadernos_progresso_questao_idx;
alter table public.cadernos
    drop constraint if exists cadernos_progresso_questao_fkey;
alter table public.cadernos
    drop column if exists progresso_questao_id;
```

## F-01 — RLS owner-only + conteúdo público

Arquivos:

| Arquivo | Papel |
|---|---|
| `rls_owner_only_e_conteudo_publico.sql` | Migration aplicada em produção (versão `20261103010532`). Recria o SELECT owner-only nas 16 tabelas de dados do aluno, endurece grants e cria as views/RPC de conteúdo público. |
| `test_rls_f01.sql` | Teste transacional (rollback) com dois usuários fictícios e `anon` sem JWT. 40 asserções. |

### O que a migration garante

- **Sem JWT (`anon`):** 0 linhas em `usuarios`, `historico_respostas`,
  `comentarios_questao`, `flashcards`, `flashcard_categorias`,
  `resumos_estudo`, `cadernos`, `caderno_questoes`, `filtros_salvos`,
  `simulados`, `simulados_questoes`, `simulados_resultados` e `editais_*`.
  O SELECT de `anon` é mantido (retorna 200 com 0 linhas) para que a
  restauração de sessão do `load_user` não quebre com `permission denied`;
  quem barra as linhas é a policy owner-only.
- **Com JWT:** cada aluno lê apenas as próprias linhas. `usuarios` usa
  `auth.uid() = auth_id`; as demais usam `eh_dono_do_aluno(id_usuario)`;
  `simulados` usa `id_criador`; `simulados_questoes` usa o dono do simulado pai.
- **Conteúdo público separado:** `view_comentarios_publicos`,
  `view_simulados_publicos`, `view_simulados_questoes_publicas` e a RPC
  `ranking_simulado(uuid)` expõem somente colunas/filtros públicos — nunca
  `id_usuario`, `id_criador`, `auth_id` ou e-mail. A lógica privilegiada que
  atravessa o RLS owner-only vive nas views `private.view_*` e em
  `private.ranking_simulado(uuid)`; em `public` ficam apenas wrappers
  `security_invoker` (views e função) com a mesma projeção (ver as seções
  **Lint 0010** e **Lint 0029** abaixo, que substituem o desenho original
  `security_invoker = false`/`SECURITY DEFINER`). A segurança está no filtro e
  na lista explícita de colunas.
- **Defesa em profundidade:** `TRUNCATE` revogado de `anon` e `authenticated`
  (RLS não cobre TRUNCATE) e `INSERT/UPDATE/DELETE` revogados de `anon` nas
  tabelas de dados do aluno (escrita sempre sai com JWT).

### Como rodar o teste

1. Confirme que existe pelo menos uma questão com `status = 'publicada'`
   (o teste usa uma questão real somente como referência).
2. Execute `test_rls_f01.sql` no SQL Editor ou via MCP `execute_sql`.
3. Resultado esperado:

```json
{ "passou": true, "total": 40, "falhas": 0, "resultados": [ ... ] }
```

O script cria dois usuários fictícios com `auth_id` fixos, um simulado
público e um privado para cada, resultados, histórico e comentários; consulta
como `anon`, como o aluno A e como o aluno B; e termina com `ROLLBACK` — nada
fica no banco. Se `passou = false`, a coluna `resultados` mostra `esperado` x
`obtido` de cada asserção.

### Rollback manual

A migration é idempotente e não apaga dados de alunos. Se precisar reverter as
views/RPC públicas, remova os grants e os objetos criados no final do arquivo;
as policies owner-only devem permanecer (são o estado seguro esperado).

## Lint 0010 — Security Definer View nas projeções públicas

Arquivos:

| Arquivo | Papel |
|---|---|
| `security_invoker_views_publicas.sql` | Migration aplicada em produção (versão `20261109170050`). Cria o schema `private`, move para lá a lógica privilegiada das três views e recria os nomes públicos como wrappers `security_invoker = true`. |
| `test_security_invoker_views.sql` | Teste transacional (rollback): metadados dos wrappers/views internas, grants e consultas reais como `anon`/`authenticated`. 26 asserções. |

### O que a migration garante

- **Lint 0010 zerado:** os wrappers `public.view_comentarios_publicos`,
  `public.view_simulados_publicos` e `public.view_simulados_questoes_publicas`
  usam `security_invoker = true` (e `security_barrier = true`), então o
  advisor não os reporta mais como `security_definer_view`.
- **Lógica privilegiada isolada:** as definições que precisam atravessar o
  RLS owner-only vivem em `private.view_*` (`security_invoker = false`). O
  schema `private` não está em `pgrst.db_schemas` e não tem rota `/rest/v1`
  nem GraphQL; os grants são apenas `USAGE` no schema e `SELECT` nas views,
  para os papéis que passam pelo wrapper.
- **Mesma projeção pública:** os wrappers expõem exatamente as colunas de
  antes — comentários sem `id_usuario`/`auth_id`; simulados sem
  `id_criador`/e-mail (com `eh_meu` calculado a partir do `auth.uid()`);
  vínculos apenas `(id_simulado, id_questao)`. Nenhuma rota do app mudou.
- **Filtros preservados:** comentários somente de questões
  `status = 'publicada'`; simulados e vínculos somente `eh_privado = false`.
- **Grants preservados:** `anon` só lê o wrapper de comentários;
  `authenticated` lê os três; `service_role` mantém acesso às views internas.
- **F-04 intacto:** a policy de `simulados_resultados` continua consultando
  `public.view_simulados_publicos` (agora wrapper), então o `WITH CHECK`
  segue barrando resultado em simulado privado alheio (`42501`).

### Como rodar o teste

1. Confirme que existem pelo menos **duas** questões com
   `status = 'publicada'`.
2. Execute `test_security_invoker_views.sql` no SQL Editor ou via MCP
   `execute_sql`.
3. Resultado esperado:

```json
{ "passou": true, "total": 26, "falhas": 0, "resultados": [ ... ] }
```

O script cria dois alunos, simulados públicos/privados e comentários dentro de
uma transação, confere os `reloptions` das views, os grants e o comportamento
como `anon`/A/B, e termina com `ROLLBACK` — nada fica no banco.

## Lint 0029 — Security Definer Function no ranking

Arquivos:

| Arquivo | Papel |
|---|---|
| `ranking_simulado_private_wrapper.sql` | Migration aplicada em produção (versão `20261109171200`). Move a lógica `SECURITY DEFINER` para `private.ranking_simulado` e recria `public.ranking_simulado` como wrapper `SECURITY INVOKER` com a mesma assinatura. |
| `test_ranking_invoker.sql` | Teste transacional (rollback): metadados, grants e ranking público/privado como A/B/anon. 11 asserções. |

### O que a migration garante

- **Lint 0029 zerado:** `public.ranking_simulado(uuid)` deixou de ser
  `SECURITY DEFINER`; o advisor não reporta mais função definer executável
  por `authenticated` ou `anon` em `public`.
- **Lógica privilegiada isolada:** a leitura cross-tenant de
  `simulados_resultados` (necessária para o ranking) fica em
  `private.ranking_simulado`, `SECURITY DEFINER` com `search_path = ''`. O
  schema `private` não está em `pgrst.db_schemas` e não tem rota
  `/rest/v1` nem GraphQL.
- **F-05 preservado:** a função interna continua exigindo `auth.uid()`,
  liberando ranking de simulado público para qualquer autenticado e o privado
  apenas para o criador; devolve somente username + métricas, nunca
  `id_usuario`.
- **App inalterado:** o cliente continua chamando
  `rpc('ranking_simulado', { p_id_simulado })`; o wrapper em `public` tem a
  mesma assinatura e o mesmo formato de retorno.
- **Grants:** `authenticated` executa o wrapper; `anon` não executa nem o
  wrapper nem a função interna (`42501`).

### Como rodar o teste

1. Execute `test_ranking_invoker.sql` no SQL Editor ou via MCP
   `execute_sql`. Não depende de questões publicadas.
2. Resultado esperado:

```json
{ "passou": true, "total": 11, "falhas": 0, "resultados": [ ... ] }
```

O script cria dois alunos, um simulado público e um privado, resultados dos
dois alunos, e confere o ranking como criador, como outro aluno e como `anon`;
termina com `ROLLBACK` — nada fica no banco.

## Lint 0006 — Multiple Permissive Policies no UPDATE de usuarios

Arquivos:

| Arquivo | Papel |
|---|---|
| `usuarios_update_policy_consolidada.sql` | Migration aplicada em produção (versão `20261109171733`). Substitui `anon_atualiza_dados_aluno` + `relink_perfil_legado` por uma única policy `usuarios_update_proprio_ou_relink` em `public.usuarios`. |
| `test_usuarios_update_consolidada.sql` | Teste transacional (rollback): relink por e-mail, isolamento entre alunos, bloqueio como `anon` e contagem de policies. 9 asserções. |

### O que a migration garante

- **Lint 0006 zerado:** `public.usuarios` passa a ter **uma** policy
  permissiva de UPDATE para `authenticated` (e `anon`); o advisor de
  performance não reporta mais `multiple_permissive_policies`.
- **Relink preservado:** o `USING` da policy única aceita o próprio perfil
  (`auth.uid() = auth_id`) **ou** uma linha legada (`auth_id IS NULL`) cujo
  e-mail confirmado do JWT (`auth.jwt()->>'email'`, comparado com `lower()`)
  bate com o e-mail da linha. O app continua fazendo
  `UPDATE ... WHERE auth_id IS NULL` no 1º login pós-Auth.
- **Sem escalada de privilégio:** o `WITH CHECK` exige
  `auth.uid() = auth_id` (o `eh_app_aluno()` foi removido depois pela
  migration `secure_global_writes`), então o resultado do UPDATE precisa ficar
  vinculado ao próprio usuário — ninguém adota a linha para
  terceiros nem troca o `auth_id` alheio (tentativa falha com `42501`).
- **Defesa em profundidade mantida:** `anon` continua sem grant de UPDATE e a
  policy não amplia privilégio nenhum; o JWT do dono é a fronteira.
- **Sem mudança no app:** `_relinkar_perfil_legado` e `_criar_perfil` não
  precisaram de alteração de código.

### Como rodar o teste

1. Execute `test_usuarios_update_consolidada.sql` no SQL Editor ou via MCP
   `execute_sql`. Não depende de questões publicadas.
2. Resultado esperado:

```json
{ "passou": true, "total": 9, "falhas": 0, "resultados": [ ... ] }
```

O script cria dois perfis legados e um aluno com `auth_id`, adota apenas a
linha de mesmo e-mail como aluno A, confere que a linha de B e o segundo
legado ficam intactos e termina com `ROLLBACK` — nada fica no banco.

## F-07 — Feed público de comentários sem UUID do autor

Não exige migration adicional: o endpoint usa `view_comentarios_publicos`,
criada pela migration F-01 (`rls_owner_only_e_conteudo_publico.sql`) e
convertida em wrapper `security_invoker` pela migration
`security_invoker_views_publicas`, cuja projeção não inclui
`id_usuario`/`auth_id` e filtra questões publicadas. Em
`rotas/questao.py`, o `GET /api/comentarios/<id_questao>` seleciona e serializa
somente `id_comentario`, `nome_usuario`, `texto_comentario` e `criado_em`,
entrega 20 comentários por página (`?page=1`, `?page=2`, ...), rejeita offsets
acima de 10.000 e aplica rate limit de 60/minuto por IP. O teste de regressão
em `tests/test_aluno_questoes.py` verifica a projeção, o limite de página, o
offset e a configuração do rate limit; a interface expõe o botão para carregar
comentários anteriores.

## F-03 — Vínculo de questão só no próprio caderno

Arquivos:

| Arquivo | Papel |
|---|---|
| `caderno_questoes_dono_fk.sql` | Migration aplicada em produção (versão `20261103012334`). Torna `caderno_questoes.id_usuario` obrigatório, cria FK composta `(id_caderno, id_usuario) -> cadernos(id_caderno, id_usuario)` e reforça as policies de INSERT/UPDATE. |
| `test_f03.sql` | Teste transacional (rollback) com dois usuários: RLS + constraint + cascade. 12 asserções. |

### O que a migration garante

- **App:** `salvar_na_pasta` valida que `id_caderno` pertence a
  `current_user.id` antes do INSERT; caderno alheio/inexistente devolve **404**
  (sem revelar a existência) e não executa o INSERT.
- **Banco:** a FK composta amarra o dono do vínculo ao dono do caderno. Um
  INSERT/UPDATE com `id_usuario` divergente de `cadernos.id_usuario` falha com
  `23503`, inclusive via `service_role` (a FK não depende de RLS).
  `id_usuario` NULL falha com `23502`.
- **RLS:** as policies de INSERT/UPDATE de `caderno_questoes` também exigem
  `EXISTS (cadernos c WHERE c.id_caderno = ... AND c.id_usuario = ...)`. A
  subconsulta passa pela policy owner-only de `cadernos`, então um aluno não
  consegue nem spoofar o `id_usuario` do dono.
- **Cascade:** apagar o caderno continua removendo os vínculos
  (`ON DELETE CASCADE`); mover o dono do caderno propaga para os vínculos
  (`ON UPDATE CASCADE`).
- **Dados legados:** se existir vínculo cross-tenant ou `id_usuario` NULL, a
  migration **falha antes de alterar** a tabela com uma mensagem clara. Nada é
  apagado ou reescrito silenciosamente. Em produção (2026-11-03) havia 0
  cadernos e 0 vínculos, então a aplicação foi no-op. Para inspecionar um
  ambiente com conflito:

  ```sql
  select cq.id_caderno, cq.id_questao, cq.id_usuario,
         c.id_usuario as dono_do_caderno
  from public.caderno_questoes cq
  join public.cadernos c using (id_caderno)
  where cq.id_usuario is distinct from c.id_usuario;
  ```

  A decisão é explícita: remover o vínculo (poluição cross-tenant) ou
  reatribuir `id_usuario` ao dono do caderno. Rode o `test_f03.sql` depois.

### Como rodar o teste

1. Confirme que existem pelo menos **duas** questões com
   `status = 'publicada'` (a segunda isola a FK da PK composta).
2. Execute `test_f03.sql` no SQL Editor ou via MCP `execute_sql`.
3. Resultado esperado:

```json
{ "passou": true, "total": 12, "falhas": 0, "resultados": [ ... ] }
```

O teste usa o JWT do aluno e não depende de nenhum segredo de app.

## F-04 — Resultado de simulado só em simulado público ou do próprio aluno

Arquivos:

| Arquivo | Papel |
|---|---|
| `simulados_resultados_visibilidade.sql` | Migration aplicada em produção (versão `20261103013458`). Reforça as policies de INSERT/UPDATE de `simulados_resultados` para exigir simulado público ou do próprio aluno. |
| `test_f04.sql` | Teste transacional (rollback) com dois usuários: INSERT/UPDATE cross-tenant, spoof de `id_usuario` e ranking. 13 asserções. |

### O que a correção garante

- **App (guard único):** `_simulado_do_usuario_ou_none` é a única porta de
  entrada de `fazer_simulado`, `corrigir_simulado`, `ver_ranking_simulado` e
  `baixar_pdf_simulado`. Ele retorna a linha somente quando o simulado é
  público ou pertence a `current_user.id`; simulado privado de outro aluno e
  simulado inexistente produzem a mesma resposta (flash + redirect), sem
  revelar que o ID existe.
- **Sem consulta indevida:** o guard roda **antes** de
  `_ids_questoes_do_simulado`, da consulta de gabarito
  (`alternativas_questao.is_correct`), do INSERT em `simulados_resultados` e
  da RPC `ranking_simulado`. O não-dono não chega a carregar questões,
  gabarito, resultados nem ranking.
- **Banco:** as policies de INSERT/UPDATE de `simulados_resultados` agora
  exigem `eh_dono_do_aluno(id_usuario)` **e** que
  `id_simulado` exista em `view_simulados_publicos` (público) **ou** em
  `simulados` com `eh_dono_do_aluno(id_criador)` (privado do próprio aluno).
  Um INSERT/UPDATE cross-tenant via PostgREST/JWT falha com `42501`, mesmo
  que o cliente spoofe `id_usuario`.
- **Ranking:** a RPC `ranking_simulado` (wrapper público `SECURITY INVOKER`
  sobre `private.ranking_simulado`) já libera o privado apenas para o
  criador; o guard da rota e a policy de `simulados_resultados` fecham as
  pontas de leitura e escrita. Isso cobre também os achados F-05 (ranking) e
  F-06 (PDF), que usam o mesmo guard.
- **Dados legados:** se existir resultado em simulado privado de outro aluno,
  a migration **falha antes de alterar** as policies com uma mensagem clara.
  Em produção (2026-11-03) havia 0 resultados, então a aplicação foi no-op.
  Para inspecionar:

  ```sql
  select r.id, r.id_simulado, r.id_usuario, s.id_criador
  from public.simulados_resultados r
  join public.simulados s on s.id = r.id_simulado
  where s.eh_privado is true
    and s.id_criador is distinct from r.id_usuario;
  ```

### Como rodar o teste

1. Execute `test_f04.sql` no SQL Editor ou via MCP `execute_sql`. Não depende
   de questões publicadas: usa apenas `usuarios`, `simulados` e
   `simulados_resultados`.
2. Resultado esperado:

```json
{ "passou": true, "total": 13, "falhas": 0, "resultados": [ ... ] }
```

O teste cria dois alunos e dois simulados privados (um por aluno) mais um
público, exercita INSERT/UPDATE como `authenticated` com JWT do aluno e
consulta o ranking dos dois lados. Termina com `ROLLBACK` — nada fica no banco.

## F-11 — XSS armazenado em comentários (username e texto)

Arquivos:

| Arquivo | Papel |
|---|---|
| `comentarios_username_xss.sql` | Migration aplicada em produção (versão `20261103015702`). Adiciona CHECKs de formato em `usuarios.username` e `comentarios_questao.nome_usuario` e de tamanho/conteúdo em `comentarios_questao.texto_comentario`. |
| `test_f11.sql` | Teste transacional (rollback) com 8 asserções: allowlist de username, nome denormalizado e limites do texto. |

### O que a correção garante

- **App (saída):** o feed de comentários em `static/js/questoes_common.js`
  monta cada card com `createElement`/`textContent`/`createTextNode`; nome,
  texto e id do comentário nunca passam por `innerHTML` nem por template
  literal. Um payload `<img src=x onerror=...>` é exibido como texto e não
  executa.
- **App (entrada):** `utils.validar_username` normaliza espaços e aplica a
  allowlist de 2–30 caracteres (`letras`, números, espaço, ponto, hífen,
  sublinhado) no cadastro (`/aluno/criar`) e na edição de perfil
  (`/aluno/conta/`). `utils.validar_texto_comentario` rejeita texto vazio,
  acima de 1000 caracteres ou com caracteres de controle. O `id_questao` do
  payload precisa ser inteiro. Username legado fora do formato não é copiado
  para o comentário: o app grava `"Concurseiro"` como fallback.
- **App (perfil):** `_criar_perfil` usa o prefixo do e-mail como sugestão no
  primeiro login; o valor é sanitizado para a mesma allowlist e truncado
  antes de receber o sufixo `_hex`, então o username final nunca ultrapassa
  30 caracteres.
- **Banco:** as constraints `usuarios_username_formato`,
  `comentarios_nome_usuario_formato` e `comentarios_texto_valido` rejeitam
  com `23514` um INSERT/UPDATE direto via PostgREST que tente gravar HTML no
  nome, texto vazio/longo demais ou caracteres de controle. O **texto** do
  comentário continua armazenado como o aluno digitou (inclusive `<` e `>`
  legítimos); a defesa contra HTML no texto é a codificação de saída.
- **CSP (defesa em profundidade):** `app.py` passou a enviar
  `object-src 'none'`, `base-uri 'self'`, `frame-ancestors 'self'` e
  `form-action 'self'`. O `script-src` **mantém** `'unsafe-inline'` porque o
  app usa scripts/handlers inline em várias telas; removê-lo exigiria nonces
  em todos eles e migração dos `onclick`/`onload` para listeners — fica como
  endurecimento futuro, sem ser a defesa principal deste achado.
- **Dados legados:** a migration **falha antes de alterar** as tabelas se
  houver username ou comentário fora do padrão, com mensagem clara. Em
  produção (2026-11-03) havia 1 usuário e 0 comentários, todos dentro do
  padrão, então a aplicação foi no-op.

### Como rodar o teste

1. Confirme que existe pelo menos uma questão (o teste usa uma questão real
   apenas como referência para o INSERT de comentário).
2. Execute `test_f11.sql` no SQL Editor ou via MCP `execute_sql`.
3. Resultado esperado:

```json
{ "passou": true, "total": 8, "falhas": 0, "resultados": [ ... ] }
```

O teste cria um usuário e um comentário válidos, tenta os payloads proibidos
(HTML no username/nome, 31 caracteres, texto vazio, 1001 caracteres e
caractere de controle) e termina com `ROLLBACK` — nada fica no banco.

## Tempo de resposta por tentativa (estatísticas do caderno)

Arquivos:

| Arquivo | Papel |
|---|---|
| `historico_respostas_tempo_resposta.sql` | **Aplicada em 2026-12-12 (versão `20261212011213`).** Adiciona `historico_respostas.tempo_resposta_ms integer` nullable, CHECK de sanidade (1 ms a 24 h), comentário de coluna e grants de SELECT/INSERT/UPDATE por coluna para `anon`, `authenticated` e `service_role`. |
| `test_historico_respostas_tempo_resposta.sql` | Teste transacional (rollback): tipo/nullable, CHECK de 24 h, grants por coluna, persistência de um valor válido e aceitação de `NULL`. |
| `tests/test_estatisticas_caderno.py` | Agregação da última tentativa, acerto nas respondidas/total, relevância de tópicos/subtópicos, tempo médio e fallback sem a coluna. |
| `tests/test_aluno_questoes.py` | Regressão de `/aluno/responder`: grava tempo válido no caderno, ignora fora do caderno/tempo inválido e retenta sem a coluna se a migration estiver pendente. |

### O que a migration garante

- **Medição opcional:** a coluna é `NULL` para respostas antigas e para
  respostas fora da página do caderno. O frontend mede apenas o período em que
  o card esteve visível e o cronômetro da sessão estava rodando; ao responder,
  envia `tempo_resposta_ms` junto de `id_caderno`.
- **Sanidade:** a CHECK aceita `NULL` ou inteiro entre `1` e `86.400.000`
  (24 h). O backend usa o mesmo limite (`estatisticas_caderno.py`) e descarta
  valores inválidos sem rejeitar a resposta.
- **Compatibilidade:** sem a coluna, o INSERT em `/aluno/responder` é repetido
  sem `tempo_resposta_ms` (erros `42703`/`PGRST204`) e a página de estatísticas
  continua abrindo, apenas exibindo "sem tempo medido".
- **Grants:** a tabela usa privilégios por coluna; a migration concede
  `SELECT` para os três papéis e `INSERT`/`UPDATE` para `authenticated` e
  `service_role`, seguindo o padrão das demais colunas do histórico.

### Como rodar o teste

1. Execute `test_historico_respostas_tempo_resposta.sql` no SQL Editor ou via
   MCP `execute_sql`. O script usa uma questão real apenas como referência e
   termina com `ROLLBACK` — nada fica no banco.
2. Resultado esperado: `Todos os testes passaram`.
3. A página de estatísticas de um caderno fica em
   `/aluno/caderno/<id_caderno>/estatisticas`; a agregação está em
   `estatisticas_caderno.py` e não importa Flask.

## Histórico isolado por caderno (aplicada em 2026-12-12)

Arquivos:

| Arquivo | Papel |
|---|---|
| `historico_respostas_id_caderno.sql` | **Aplicada em 2026-12-12 (versão `20261212014914`).** Adiciona `historico_respostas.id_caderno uuid` nullable, FK para `cadernos(id_caderno)` com `ON UPDATE CASCADE`/`ON DELETE CASCADE`, índice parcial `(id_usuario, id_caderno, id_questao)` — reordenado para `(id_caderno, id_usuario, id_questao)` pela migration `historico_respostas_caderno_fk_rls` — e grants de SELECT/INSERT/UPDATE por coluna. |
| `test_historico_respostas_id_caderno.sql` | Teste transacional (rollback): tipo/nullable, FK em cascata, índice, grants por coluna, persistência do vínculo e preservação da resposta global (`id_caderno NULL`). |
| `tests/test_progresso_caderno.py` | Normalização do UUID, validação de que a questão pertence ao caderno do aluno e leitura do histórico filtrada por `id_caderno`. |
| `tests/test_estatisticas_caderno.py` | Agregação por caderno e fallback quando `id_caderno`/`tempo_resposta_ms` ainda não existem. |
| `tests/test_aluno_questoes.py` | Validação de ownership no `/aluno/responder`, gravação de `id_caderno`/tempo e retry sem as colunas novas. |
| `tests/test_caderno.py` | Visualização e estatísticas consultam o histórico com `id_usuario` + `id_caderno`. |

### O que a migration garante

- **Origem explícita:** `id_caderno = NULL` identifica respostas da página geral
  de questões (histórico global); um UUID identifica a tentativa feita dentro
  daquele caderno. A página do caderno, a retomada e as estatísticas filtram
  pelo UUID; a página geral e a vitrine SEO leem somente `NULL`.
- **Cadernos novos começam zerados:** toda resposta enviada pela página do
  caderno grava `id_caderno`, então os badges/contadores do caderno contam
  apenas o que foi respondido ali.
- **Sem contaminação cruzada:** o backend valida o UUID e confirma em
  `caderno_questoes` que a questão pertence a um caderno do próprio aluno antes
  de gravar o vínculo. Um UUID arbitrário no payload não autoriza a escrita; a
  resposta cai no histórico global (`id_caderno NULL`) e a retomada não avança.
- **Exclusão em cascata:** apagar o caderno remove as tentativas feitas nele.
  As respostas globais do aluno não são afetadas.
- **Integridade/consulta:** a FK impede UUID de caderno inexistente e o índice
  parcial `(id_caderno, id_usuario, id_questao)` cobre tanto o `ON DELETE
  CASCADE` quanto a leitura quente do painel, sem indexar as respostas globais.
- **Vínculo ao dono no banco:** a policy de INSERT exige que `id_caderno`
  pertença ao mesmo `id_usuario` (migration `historico_respostas_caderno_fk_rls`);
  respostas globais (`NULL`) continuam permitidas.
- **Compatibilidade:** sem a coluna, o INSERT de `/aluno/responder` é repetido
  sem `id_caderno` (e depois sem `tempo_resposta_ms` se preciso), e as telas do
  caderno tratam o histórico como vazio em vez de falhar. Tentativas antigas
  ficam com `id_caderno NULL`; cadernos criados antes da migration começam com
  histórico de caderno vazio, pois não há como atribuir o passado com segurança.

### Como rodar o teste

1. Execute `test_historico_respostas_id_caderno.sql` no SQL Editor ou via MCP
   `execute_sql`. O script usa uma questão e um usuário reais apenas como
   referência e termina com `ROLLBACK` — nada fica no banco.
2. Resultado esperado: `Todos os testes passaram`.
3. Depois da aplicação, confira a coluna/constraint/índice e rode os advisors
   de segurança e performance.

### Rollback manual

```sql
-- Restaura a policy de INSERT anterior antes de remover a coluna.
drop policy if exists anon_escreve_dados_aluno on public.historico_respostas;
create policy anon_escreve_dados_aluno on public.historico_respostas
    as permissive for insert to anon, authenticated
    with check (public.eh_dono_do_aluno(id_usuario));

drop index if exists public.historico_respostas_caderno_idx;
alter table public.historico_respostas
    drop constraint if exists historico_respostas_id_caderno_fkey;
alter table public.historico_respostas
    drop column if exists id_caderno;
```

> [!WARNING]
> O rollback descarta os vínculos de origem das tentativas. As respostas
> continuam no histórico, mas passam a ser tratadas como globais na página de
> questões. Use apenas em ambiente de teste ou com backup.

## Correção do índice da FK e RLS do vínculo por caderno (aplicada em 2026-12-12)

Arquivos:

| Arquivo | Papel |
|---|---|
| `historico_respostas_caderno_fk_rls.sql` | **Aplicada em 2026-12-12 (versão `20261212021016`).** Reordena `historico_respostas_caderno_idx` para `(id_caderno, id_usuario, id_questao)` — cobre a FK do `ON DELETE CASCADE` e mantém a leitura do painel — e recria a policy de INSERT de `historico_respostas` exigindo que `id_caderno` pertença ao mesmo aluno. |
| `test_historico_respostas_caderno_fk_rls.sql` | Teste transacional (rollback): primeira coluna do índice, predicado parcial, policy com checagem de caderno e comportamento real do RLS (global + próprio caderno passam; caderno alheio falha com `42501`). |

### O que a correção garante

- **Índice da FK:** o advisor `unindexed_foreign_keys` deixa de apontar
  `historico_respostas_id_caderno_fkey`; o mesmo índice continua atendendo a
  consulta `(id_usuario, id_caderno, id_questao)` do painel.
- **RLS do vínculo:** mesmo que alguém chame o PostgREST direto com o JWT do
  aluno, não consegue gravar `historico_respostas.id_caderno` apontando para o
  caderno de outro aluno. A validação da rota `/aluno/responder` continua
  existindo como primeira barreira; a policy é a segunda.
- **Compatibilidade:** respostas globais (`id_caderno NULL`) e respostas no
  próprio caderno seguem funcionando; o app já envia `id_usuario` como texto e
  `id_caderno` validado.

### Como rodar o teste

1. Execute `test_historico_respostas_caderno_fk_rls.sql` no SQL Editor ou via
   MCP `execute_sql`. O script usa um usuário com Auth e um segundo usuário
   apenas como referência; termina com `ROLLBACK`.
2. Resultado esperado: `Todos os testes passaram`.
3. O teste troca para o papel `authenticated` e simula o JWT via
   `request.jwt.claims`, então valida a policy de verdade (não só o texto).

### Rollback da correção

```sql
drop index if exists public.historico_respostas_caderno_idx;
create index if not exists historico_respostas_caderno_idx
    on public.historico_respostas (id_usuario, id_caderno, id_questao)
    where id_caderno is not null;

drop policy if exists anon_escreve_dados_aluno on public.historico_respostas;
create policy anon_escreve_dados_aluno on public.historico_respostas
    as permissive for insert to anon, authenticated
    with check (public.eh_dono_do_aluno(id_usuario));
```

> [!WARNING]
> O rollback da correção restaura a policy antiga e volta a permitir o vínculo
> com caderno alheio se a rota for contornada. Use apenas para diagnóstico.

## Outras migrations

- `legislacao_busca.sql` — corpus/FTS de legislação e função
  `buscar_legislacao` usada pelo RAG leve (ver `docs/ia.md`).
- `legislacao_batch*.sql` / `legislacao_prioridade_tematica.sql` — ingestão do
  corpus, aplicadas pelo pipeline do painel administrativo (fora deste repo).
