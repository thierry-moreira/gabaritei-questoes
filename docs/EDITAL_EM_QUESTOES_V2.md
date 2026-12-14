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
