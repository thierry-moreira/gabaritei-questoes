# Edital em Questões v2 — Implementação e registro de decisões

## Visão geral

O fluxo foi reorganizado em `rotas/edital.py` (HTTP), `services/edital_service.py` (casos de uso), `services/edital_algoritmo.py` (funções puras), `services/edital_config.py` (constantes) e `repositories/edital_repo.py` (Supabase). O histórico de cada edital é isolado por `historico_respostas.id_edital`, como ocorre com `id_caderno`; os contadores e `editais_progresso` não são mais escritos pelo fluxo v2.

## Fases 0 e 1 — Hotfix e fundação

- Removida a dependência da RPC `increment` e do avanço por ponteiro/meta legados.
- O antigo modal, seus helpers JavaScript, as macros específicas e a rota de compatibilidade `pular` foram removidos após não restarem consumidores no fluxo atual.
- Resposta valida edital, questão, tópico e alternativa; comentário nulo retorna `Sem comentário.`.
- `request_id` UUID é obrigatório no fluxo de edital e único por aluno no banco.
- O histórico recebe edital, origem, tempo e idempotência. Sua policy de INSERT valida também a posse do edital. Desempenho, inéditas, revisões, subtópicos, cards, evolução e pool são calculados somente com respostas vinculadas ao mesmo `id_edital`; respostas globais ou de cadernos não contaminam um edital novo.
- Foram modelados status, alvos, filtros rígidos, data da prova, sessão, número/início do ciclo, blocos, notas mínimas e pesos manuais.
- `editais_blocos` usa RLS owner-only. `editais_modelos` permite leitura autenticada apenas de registros publicados; escrita administrativa fica com `service_role`.
- Colunas legadas foram apenas comentadas como obsoletas; nenhuma coluna/tabela foi removida.
- RPCs usam `SECURITY INVOKER`, `search_path` vazio, validação explícita de usuário e posse, além da RLS.

## Fase 2 — Motor

- Importância da matéria usa quantidade × pontos × peso do bloco, preenchimento parcial pela média e sobrescrita manual; tudo normalizado para soma 1.
- Importância do tópico combina a matéria com incidência/Laplace ou peso manual. Abaixo de 20 questões-alvo na matéria inteira, usa o banco global.
- Domínio usa prior `+2/+4`; respostas decaem com meia-vida de 30 dias.
- Necessidade combina falta de domínio, cobertura, recência e erros pendentes. Prioridade usa o piso de 0,10.
- O ciclo tem `clamp(10 × tópicos, 60, 600)`, cotas proporcionais e mínimo 3. O piso pode ampliar ciclos com muitas matérias, decisão registrada para preservar a regra literal `max(3, round(...))`.
- Sessão é decidida questão a questão com 60/20/20, modo foco, máximo de três seguidas e cobertura forçada após 21 dias.
- O pool segue inédita → errada com pelo menos 2 dias → acertada antiga com pelo menos 30 dias. O subtópico menos respondido vem primeiro; empates são sorteados e alvos recebem peso 2.
- “Dominado” e “banco esgotado” são derivados separadamente. Esgotamento considera os três pools e não grava `concluido`.
- Fechamento do ciclo incrementa o número e reinicia a data por RPC com o número esperado como guarda contra avanço duplo.

## Fase 3 — Cadastro

- Wizard em Conteúdo, Pesos e Preferências.
- O seletor Matéria/Assunto foi extraído de `sidebar_filtros.html` e usa o mesmo `FiltrosQuestoes` de Questões/Cadernos. Subtópicos selecionados incluem o tópico pai no planejamento.
- Quantidade, pontos, blocos, nota mínima e pesos manuais são opcionais. A prévia chama o endpoint e reutiliza as funções Python.
- Criação e edição usam `fn_edital_salvar` transacional. Editar não recria histórico nem grava `editais_progresso`.
- Modelos publicados podem pré-preencher o wizard ou criar por endpoint. O seed é fictício e permanece não publicado.
- Importação por IA apenas sugere IDs da taxonomia para revisão; não salva diretamente.

## Fase 4 — Estudo e dashboard

- `POST .../proxima` seleciona uma questão e devolve JSON + parcial Jinja sem gabarito. O frontend troca somente o contêiner no DOM.
- Categoria e motivo estruturado são exibidos. Progresso de sessão/ciclo e avanço de ciclo não exigem reload.
- O cronômetro desconta o tempo em aba oculta. Erros HTTP, `sucesso:false` e rede reabilitam os controles.
- Cabeçalho, alternativas, tesoura, IA, comentários e reporte usam os componentes existentes. Comentários foram delegados para também funcionar em parciais inseridos por fetch.
- Cartões, aproveitamento, cobertura, desempenho por tópico/subtópico e tempo foram extraídos para `estatisticas_shared.html`, usado por Caderno e Edital.
- O dashboard inclui ciclo, cobertura ponderada, nota/confiança, risco por bloco, matriz clicável, top 10, atenção, pouco banco e evolução semanal.
- Cards são agregados em uma única RPC e recebem nota projetada e progresso do ciclo.
- A listagem possui fallback de leitura para bancos sem `fn_edital_cards`: usa `editais_ciclo`, exibe aviso de compatibilidade e não fabrica métricas. Páginas HTML dependentes de RPCs ausentes redirecionam para essa listagem; APIs continuam retornando 503 estruturado.

## Fase 5 — Planejamento por prova

- Sem data: 60/20/20. Mais de 45 dias antes: cobertura 40/20/40. Entre 45 e 14 dias: reforço 60/25/15. Nos 14 dias finais: revisão 35/50/15.
- Meta diária opcional, volume feito hoje e quantidade restante aparecem no dashboard.
- Alertas de nota mínima aparecem no dashboard e nos cards.

## Validação e pendências

- Funções puras usam `rng` e `agora` injetados; a distribuição foi testada com seed fixa e tolerância explícita.
- Testes cobrem fórmulas, 60/20/20, três seguidas, 21 dias, cotas, pools, resposta, idempotência de orquestração, autorização, CSRF, cadastro, renderização e sessão DOM.
- As migrations foram aplicadas em produção em 14/12/2026, na ordem versionada, e analisadas previamente com `pglast`.
- Os testes estruturais das Fases 1 e 3 passaram no banco real.
- A integração transacional passou com rollback: criação de edital, bloco/matéria/tópico, resposta, duplo POST idempotente, desempenho, cards e isolamento entre dois usuários. Uma resposta global anterior ao edital não altera suas métricas nem tira a questão do pool inédita. Nenhum dado de teste persistiu. A ambiguidade de `id_edital` nos cards foi corrigida pela migration incremental `edital_v2_cards_colunas_historico_explicitas`.
- Em 15/12/2026, a decisão de produto foi confirmada: o histórico do edital é separado do histórico geral, como nos cadernos. Não há backfill de respostas antigas. O edital real `57`, que tinha 0 respostas próprias e 20 globais, passou a apresentar 0 respostas também em desempenho, cards, subtópicos e evolução após a migration `edital_v2_historico_por_edital`.
- O advisor de FK foi corrigido pelo índice incremental `ix_editais_blocos_usuario`; os demais achados de FK são preexistentes e os índices novos aparecem como “unused” por ainda não terem tráfego.
- O modo de compatibilidade continua disponível para outros bancos sem as migrations, mas deixa de ser necessário neste ambiente.
- **Pendente apenas:** aceite manual do wizard e da sessão em navegador. A proteção global contra senhas vazadas desabilitada é um achado separado, fora do escopo do Edital.
