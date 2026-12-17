# Adendo de remediação da auditoria de segurança — 17/12/2026

Este adendo preserva o relatório original e registra as correções verificadas depois dele. Não altera as evidências nem as condições de explorabilidade descritas na auditoria inicial.

## Resultado por achado

| Achado | Situação | Correção e evidência |
|---|---|---|
| F-01 — `FLASK_SECRET_KEY` pública/fraca | **Corrigido** | `configuracao_seguranca.py` rejeita ausência, placeholders, menos de 32 bytes, baixa variedade e padrões repetidos antes da configuração do Flask. O Electron mantém 32 bytes aleatórios por instalação. Testes unitários e subprocessos de startup cobrem placeholder rejeitado e chave válida aceita, sem revelar segredos. |
| F-02 — sessão serializada em log | **Corrigido** | `aluno_required` registra somente `is_authenticated` e `role`. Teste com refresh/access tokens e cookie fictícios comprova que nenhum aparece no warning. Nenhum log antigo foi compartilhado durante a remediação; rotação continua necessária se o operador identificar exposição prévia. |
| F-03 — categoria cross-tenant em flashcards | **Corrigido na rota e no banco** | A rota valida categoria e dono antes do INSERT e retorna 404 sem inserir. A migration `flashcards_categoria_mesmo_dono` foi aplicada em produção na versão `20261217003136`, com UNIQUE composta, FK composta, índice e RLS para INSERT/UPDATE. A pré-checagem encontrou 8 cards, nenhum inconsistente. O teste com dois usuários aprovou FK, RLS, INSERT e UPDATE com rollback. |
| F-04 — HTML/Markdown sem sanitização e CSP permissiva | **Corrigido** | `nh3` sanitiza gravações e o filtro Jinja `rich_html`; DOMPurify 3.5.1 sanitiza Markdown/HTML no navegador. Conteúdo manual usa DOM seguro. `script-src` não contém `unsafe-inline`; scripts usam nonce único e handlers foram migrados para delegação com allowlist. KaTeX 0.19.1 usa `trust:false`. Payloads de script, SVG, handlers e `javascript:` foram testados, junto com `<b>`, `<mark>` e LaTeX legítimos. |

## Controles transversais

- Gitleaks 8.30.1 executado com `pre-commit run --all-files`: **aprovado**, sem baseline ou exceções.
- Hook em `.pre-commit-config.yaml` e workflow `.github/workflows/security.yml` adicionados para testes, auditoria de dependências e varredura de segredos.
- `npm audit`: **0 vulnerabilidades** após atualizações e overrides compatíveis.
- `pip-audit`: **nenhuma vulnerabilidade conhecida** no ambiente atual.
- Compressão manual duplicada removida; Flask-Compress usa MIME allowlist e `COMPRESS_STREAMS=False`.
- Documentos históricos do motor anterior de editais foram removidos; a referência v2 foi preservada.

## Pendências explícitas

1. **Supabase Auth — leaked password protection:** o advisor `auth_leaked_password_protection` continua ativo porque essa configuração exige ação no Dashboard/Auth, fora das ferramentas de migration. Ativar em Authentication → Password Security e testar cadastro/recuperação com senha conhecida como vazada e senha segura.
2. **Endpoint legado `POST /api/responder`:** mantido temporariamente. Não há caller no frontend nem log local, mas a observação começou em 12/12 e em 16/12 ainda não completava sete dias. Revisar a partir de 19/12 e remover somente após confirmar ausência de chamadas em todos os ambientes.
3. **Tokens em logs antigos:** se o operador tiver compartilhado logs anteriores à correção F-02, encerrar sessões e rotacionar tokens potencialmente expostos.

## Evidências de validação

- A configuração local atual foi aceita no novo startup, sem alterar o `.env`.
- Baseline anterior: 423 testes Python e 128 testes Jest aprovados.
- Após as correções: **437 testes Python** e **143 testes Jest** aprovados.
- Todos os 40 templates Jinja compilados; nenhum handler HTML inline, URL `javascript:` ou script executável sem nonce encontrado nos templates.
- Migration F-03 executada duas vezes com rollback antes da aplicação e testada novamente após aplicada, sem persistir fixtures.
- Advisors posteriores à migration: nenhum novo achado de schema/performance; resta somente o aviso externo do Supabase Auth.
- Build Tailwind concluído e pipeline `desktop/build.ps1` concluído, gerando `desktop/dist/Gabaritei.exe` e o portátil `win-unpacked`.
- Smoke test do backend PyInstaller: login e `static/js/vendor/purify.min.js` responderam 200; CSP continha nonce e não continha `'unsafe-inline'` em `script-src`. A importação da extensão nativa `nh3` funcionou no pacote.
