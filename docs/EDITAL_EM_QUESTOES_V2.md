# Edital em Questões v2 — Registro de decisões

Este arquivo registra as decisões tomadas durante a implementação faseada do
Edital em Questões v2. Ele é atualizado ao final de cada fase; o plano
funcional aprovado continua sendo a referência de produto.

## Decisões de produto (defaults do plano)

- Pesos de matéria e tópico são opcionais e normalizados em um único grau de
  importância; quando não informados, a incidência histórica é inferida com
  suavização de Laplace e pode ser sobrescrita manualmente.
- O desempenho vem de `historico_respostas`, não dos contadores legados
  (`questoes_resolvidas`/`questoes_acertadas`), que passam a ser obsoletos.
- A entrega padrão é uma sessão mista questão a questão (60% prioridade,
  20% revisão, 20% cobertura), com modo foco opcional.
- O ciclo usa cotas por matéria e calcula conclusão real; "banco esgotado" é
  um estado derivado, distinto de "dominado".
- A banca-alvo é preferência suave (peso 2×), nunca filtro rígido.
- O cadastro usa assistente em três etapas, com modelos prontos e importação
  opcional de texto por IA na etapa 3b.
- O dashboard reutiliza os parciais de estatísticas de caderno e adiciona
  apenas os blocos específicos do edital.

## Fase 0 — Hotfix do ciclo atual

- Removida a chamada à RPC `increment`: ela não existe no banco e quebrava o
  avanço de ciclo. `vezes_estudado` continua sendo incrementado por escrita
  explícita, como antes da tentativa de RPC.
- `responder_edital` valida, antes de qualquer escrita, se o edital pertence
  ao aluno, se há tópico ativo e se a questão enviada pertence a esse tópico.
  Também rejeita questão sem gabarito e alternativa inválida.
- `pular_topico_edital` ganhou checagem explícita de posse do edital, além da
  proteção por RLS.
- `comentario_gabarito` nulo agora retorna "Sem comentário." em vez de
  derrubar a requisição.
- O JS do ciclo trata `sucesso: false`, respostas HTTP de erro e falhas de
  rede sem deixar o botão travado; exibe comentário e mensagem de avanço de
  ciclo.
- O gabarito não é mais embutido no HTML (`data-correta`) e o rótulo
  "Gerido por IA" foi trocado por "Ciclo adaptativo".
- A função `chamarIA` duplicada foi removida do JS do edital; a versão
  compartilhada em `questoes_common.js` é a única.
- Testes da fase: `tests/edital/test_hotfix.py`. Suíte completa executada
  antes da fase: 299 testes, todos passando.

## Fase 1 — Fundação de dados

- O histórico global (`historico_respostas`) passa a aceitar vínculo opcional
  com o edital (`id_edital`), origem e `request_id`. Tentativas antigas
  continuam sem vínculo e não são atribuídas retroativamente a editais.
- `request_id` é opcional, mas quando enviado garante idempotência por aluno.
  O índice único é parcial (`where request_id is not null`) para não quebrar
  os fluxos legados que ainda não enviam a chave.
- Pesos manuais opcionais (`numeric`) em matéria e tópico; `NULL` significa
  inferir da incidência histórica. A normalização em um único grau de
  importância fica no motor da Fase 2.
- `editais_ciclo` ganha `status`, `banca_alvo_id`, `data_prova` e
  `atualizado_em`. A banca-alvo continua sendo preferência suave 2×, nunca
  filtro rígido.
- Colunas legadas de contadores continuam existindo, mas foram marcadas como
  obsoletas por `COMMENT`. Nenhuma coluna, tabela ou dado foi removido.
- Desempenho e conclusão são derivados da última tentativa por questão em
  `historico_respostas`; a soma de tentativas e os contadores legados não são
  usados pelo motor v2.
- As migrations são idempotentes e não destrutivas. FKs novas usam
  `NOT VALID` + `VALIDATE`; a unicidade da taxonomia do edital falha cedo, com
  mensagem clara, se um banco de teste já tiver duplicatas — nada é apagado
  automaticamente.
- As RPCs v2 são `SECURITY INVOKER`, com `search_path` vazio, validação
  explícita de `auth.uid()`/`eh_dono_do_aluno` e de posse do edital. Leitura e
  escrita continuam sujeitas à RLS; `anon` não executa as RPCs.
- `fn_edital_pool` devolve os sinais de prioridade, revisão e cobertura, além
  da prioridade base. A proporção 60/20/20 e as cotas ficam no motor Python da
  Fase 2. Os papéis são mutuamente exclusivos: cobertura = nunca respondida;
  revisão = vencida; prioridade = respondida e ainda não vencida. Quando um
  papel está vazio, o motor redistribui a proporção.
- `fn_edital_registrar_resposta` grava o histórico e atualiza
  `editais_ciclo.atualizado_em` na mesma transação. Ela devolve gabarito,
  letra, comentário e desempenho atualizado de tópico/matéria. Duplo clique ou
  retry com o mesmo `request_id` devolve a resposta já gravada com
  `duplicada: true`.
- O repositório `repositories/edital_repo.py` isola nomes de RPCs, parâmetros e
  normalização. Se a migration ainda não estiver aplicada, a rota recebe
  `MigracaoEditalPendente` para exibir uma mensagem amigável (HTTP 503).
- As migrations ficam em `docs/migrations/edital_v2_fase1_*.sql` e NÃO são
  aplicadas automaticamente pelo app. Devem ser aplicadas primeiro em
  desenvolvimento/teste; o teste estrutural `test_edital_v2_fase1.sql` roda em
  transação e termina em `rollback`.
- Testes da fase: `tests/edital/test_repo_fase1.py`. Suíte completa após a
  fase: 312 testes, todos passando.

## Fase 2 — Motor adaptativo e casos de uso

- A configuração numérica fica em `services/edital_config.py`. O motor
  (`services/edital_algoritmo.py`) é puro: não importa Flask, Supabase nem o
  repositório. Aleatoriedade (`rng`) e relógio (`agora`) são injetáveis para
  deixar testes e simulações determinísticos.
- Importância: peso manual quando presente; caso contrário, incidência
  histórica com suavização de Laplace (`alfa = 1`). Sem peso manual nem
  incidência, a divisão é uniforme. O resultado é normalizado em 0..100 e soma
  100; a diferença de arredondamento vai para o maior item.
- Meta dinâmica do tópico: `round(10 + (100 - taxa) * 0,25)`, limitada a 5..30,
  com tópico novo valendo 20. A meta nunca pede mais questões do que restam no
  banco; tópico sem questões publicadas tem meta zero.
- `dominado` exige acerto ≥ 80%, mínimo de tentativas `min(10, total)` e
  cobertura ≥ 80% do banco. `banco_esgotado` é apenas
  `resolvidas >= total_questoes`. Os estados expostos são `sem_questoes`,
  `sem_tentativas`, `em_estudo`, `dominado` e `banco_esgotado`; conclusão é
  sempre resolvidas/total (percentual real, não a meta).
- Revisão espaçada: erro volta em 3 dias, acerto é retido por 7 dias. O rótulo
  de prioridade usa as faixas do dashboard: alta ≥ 80, média ≥ 50.
- Cotas do ciclo por matéria:
  `score = importancia * (0,5 + 0,5 * (1 - taxa)) * (0,5 + 0,5 * (1 - cobertura))`.
  A distribuição é inteira, com mínimo de 1 para matéria elegível, teto na
  capacidade do banco e redistribuição quando uma matéria esgota. Matéria com
  todos os tópicos concluídos fica inelegível. O ciclo padrão tem 40 questões.
- Sessão mista entrega 60% prioridade / 20% revisão / 20% cobertura, questão a
  questão. Cotas por papel e intercalação usam smooth weighted round-robin; se
  um papel está vazio, os demais absorvem as vagas. Uma questão repetida entre
  papéis fica no primeiro (prioridade > revisão > cobertura).
- Foco por matéria/tópico filtra as três listas. Se o foco não tiver questões,
  a sessão cai para o edital inteiro e sinaliza `foco_vazio`. Se nada estiver
  vencido, o motor força uma revisão consultando o pool com intervalos zero e
  sinaliza `revisao_forcada`.
- `services/edital_service.py` expõe `listar_editais`, `obter_painel`,
  `calcular_plano_ciclo`, `montar_sessao` e `registrar_resposta`. O repositório
  é injetável (`repo=`), a posse do edital é checada antes das RPCs e os erros
  de domínio são `EditalNaoEncontrado` e `DadosEditalInvalidos`. Nenhum módulo
  de serviço importa Flask.
- `obter_painel` combina `fn_edital_desempenho` e `fn_edital_incidencia`,
  normaliza importância, calcula estados/meta e devolve matérias, tópicos,
  ranking e totais prontos para os templates. O painel não grava nada.
- `calcular_plano_ciclo` apenas simula as cotas; a gravação do ciclo e a UI de
  estudo continuam nas próximas fases. `registrar_resposta` valida IDs e
  `request_id` antes de delegar à RPC transacional/idempotente da Fase 1.
- Testes da fase: `tests/edital/test_algoritmo.py` (funções puras) e
  `tests/edital/test_service.py` (casos de uso com repositório fake). Suíte
  completa após a fase: 376 testes, todos passando.
- As rotas do edital ainda usam o fluxo legado; a troca para o serviço e os
  templates novos ficam para a fase de UI.

## Fase 3 — Assistente de cadastro

- O cadastro deixou de ser um modal com inserts separados e virou um
  assistente em três etapas: (1) dados do concurso, (2) matérias e (3)
  assuntos. A etapa 3 tem duas abas: seleção manual (3a) e importação de texto
  por IA (3b). Tudo é revisável antes de criar.
- "Modelos prontos" são, nesta versão, um edital existente do próprio aluno.
  Não existe catálogo curado por concurso. A duplicação copia matérias,
  tópicos e pesos para o formulário; nada é gravado até o aluno confirmar.
- `fn_edital_catalogo()` devolve matérias e tópicos em listas planas, com a
  contagem de questões publicadas pela hierarquia real
  questão → subtópico → tópico → matéria. O assistente desabilita
  matéria/tópico sem questões.
- `fn_edital_criar(p_id_usuario, p_titulo, p_estrutura, p_banca_alvo_id,
  p_data_prova)` cria edital, matérias, tópicos e o progresso legado inicial
  (primeiro tópico, meta 20) na mesma transação. Valida título (3..160),
  banca/data, taxonomia, duplicatas, limites (1..60 matérias, até 400 tópicos)
  e pesos 0..100. Qualquer erro desfaz tudo.
- Os pesos manuais são opcionais e viajam como `numeric(6,3)`; a ausência
  continua significando "inferir da incidência" no motor da Fase 2.
- O repositório ganhou `obter_catalogo`, `listar_bancas`, `criar_edital` e
  `obter_estrutura_edital`. A estrutura devolvida é a mesma aceita por
  `criar_edital`, o que permite duplicar um edital sem tratamento especial.
- A importação por IA usa o provedor BYOK do aluno. O prompt pede apenas nomes
  de matérias e tópicos em JSON; nunca IDs. O Python normaliza (sem acentos,
  caixa ou pontuação) e casa com o catálogo: exato > contido > tokens >
  similaridade (`difflib`), com limiares 0,82 para matéria e 0,86 para tópico.
  Tópico encontrado em outra matéria usa fallback global e a matéria também é
  marcada. Nomes não encontrados voltam em `nao_encontrados` para revisão;
  nada é salvo no banco.
- Limites da importação: texto de 40 a 20.000 caracteres, até 200 nomes, nomes
  até 160 caracteres. A rota responde 400 para texto/configuração inválida,
  422 para resposta sem resultado e 503 quando a migration não foi aplicada.
- Rotas novas: `GET /aluno/editais/novo`, `POST /aluno/editais/criar` (JSON),
  `GET /aluno/editais/<id>/modelo` e `POST /aluno/editais/importar`. Todas usam
  `@aluno_required`; os POST têm CSRF e limite de taxa (30/h e 10/h). A
  listagem agora usa o serviço e o botão "Criar Novo Edital" abre o assistente;
  o modal legado deixou de ser incluído (arquivo preservado).
- O wizard reutiliza o tema escuro e os tokens existentes, sem biblioteca nova.
  O catálogo é renderizado no servidor; o JS controla seleção, pesos,
  navegação, modelo e importação.
- Testes da fase: `tests/edital/test_repo_fase3.py`,
  `tests/edital/test_service_fase3.py`, `tests/edital/test_importacao.py` e
  `tests/edital/test_rotas_fase3.py`. A suíte completa após a fase tem
  443 testes, todos passando.
- A Fase 3 pressupõe as migrations da Fase 1 aplicadas. O app continua sem
  aplicá-las no deploy.

## Fase 4 — UI de estudo e dashboard adaptativos

- A tela de estudo monta uma sessão mista pelo serviço da Fase 2 e aceita foco
  por matéria/tópico, tamanho (1..100), `nova` e posição (`pos`). A fila no
  cookie assinado do Flask contém apenas IDs de questões e papéis; enunciados,
  alternativas e comentários são recarregados do banco a cada acesso.
- A posse do edital é validada em toda requisição de estudo, inclusive em
  sessões vazias ou concluídas. O repositório também exige questão publicada
  e vínculo de matéria e tópico com o edital. Questões removidas ou fora do
  escopo são ignoradas; não se confia em conteúdo guardado no cookie.
- A leitura da questão seleciona somente campos de exibição, sem buscar o
  gabarito ou o comentário do professor. A consulta de alternativas também
  não lê `is_correct`. O serviço resolve a letra marcada para o ID da
  alternativa no servidor e registra a resposta pela RPC transacional e
  idempotente da Fase 1, com `request_id` e tempo de resposta. A rota recebe
  a posição e confere sua correspondência com a questão na fila antes de
  avançar; devolve o feedback e a URL da próxima questão.
- A resposta mantém `@aluno_required`, CSRF global e checagem explícita de
  posse/escopo antes da escrita. O dashboard é somente leitura: combina
  `obter_painel` e `calcular_plano_ciclo`, exibe ranking, cotas por matéria,
  importância, cobertura real, desempenho e pontos de atenção (mínimo de 3
  tentativas e taxa abaixo de 60%).
- A UI diferencia `dominado`, `banco_esgotado`, `sem_questoes` e ausência de
  tentativas; informa banca-alvo e data da prova e oferece foco em matéria ou
  tópico. Se o foco não tiver questões, o serviço usa o edital inteiro e a
  tela sinaliza o fallback. A lista também apresenta os estados ativo,
  pausado, concluído e arquivado.
- O endpoint legado de pular tópico e seus helpers são preservados, mas não
  são mais usados pela nova tela; a sessão nova não lê nem grava
  `editais_progresso`. Nenhuma migration foi criada ou aplicada nesta fase.
- Testes da fase: `tests/edital/test_repo_fase4.py`,
  `tests/edital/test_service_fase4.py`, `tests/edital/test_rotas_fase4.py` e
  adaptação de `tests/edital/test_hotfix.py`. A suíte completa após a fase tem
  480 testes, todos passando.
- A Fase 4 depende das migrations da Fase 1 aplicadas para as RPCs de pool,
  desempenho, cotas e registro de resposta. O app não aplica migrations no
  deploy; com RPCs ausentes, a rota responde com o aviso/erro de migration
  pendente, sem gravar respostas por chamadas separadas.
