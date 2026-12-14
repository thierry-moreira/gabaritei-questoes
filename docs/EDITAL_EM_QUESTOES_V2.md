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
