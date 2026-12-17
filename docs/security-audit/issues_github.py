# -*- coding: utf-8 -*-
"""Issues completas, prontas para copiar e colar no GitHub."""

ISSUES = [
    {
        "title": "[Segurança] Rejeitar FLASK_SECRET_KEY pública ou fraca no startup",
        "labels": "security, severity:medium, configuration, secrets",
        "body": """# [Segurança] Rejeitar FLASK_SECRET_KEY pública ou fraca no startup

**Labels sugeridas:** `security`, `severity:medium`, `configuration`, `secrets`

## Descrição do problema

`.env.example` distribui o valor público
`FLASK_SECRET_KEY=sua_chave_secreta_flask_aqui`. A inicialização verifica
apenas se a variável está ausente, aceitando esse placeholder e qualquer
segredo curto/fraco. Essa chave assina a sessão Flask e os tokens CSRF.

## Evidência

```dotenv
# .env.example:14-15
# Chave secreta de sessão e proteção CSRF
FLASK_SECRET_KEY=sua_chave_secreta_flask_aqui
```

```python
# app.py:66-71
_secret_key = os.getenv("FLASK_SECRET_KEY")
if not _secret_key:
    logger.error("FLASK_SECRET_KEY não configurada")
    sys.exit(1)
app.config['SECRET_KEY'] = _secret_key
```

## Por que é explorável

Se o operador copiar `.env.example` para `.env` sem substituir o valor, um
atacante conhece a chave de assinatura e pode forjar cookies de sessão e
tokens CSRF. A RLS ainda exige um JWT Supabase válido para dados, mas a
integridade da sessão Flask não pode mais ser considerada uma barreira.

**Condição necessária:** configuração com o placeholder ou outro segredo
conhecido/fraco. O Electron empacotado gera 32 bytes aleatórios em
`desktop/main.js:49-57`, portanto esse caminho não usa o default.

## Impacto

- Comprometimento da integridade da sessão e da proteção CSRF.
- Possível falsificação de estados de autenticação no Flask, limitada pela
  necessidade adicional de autenticação Supabase para acesso aos dados.
- Persistência silenciosa de configuração insegura entre ambientes.

## Sugestão de correção

1. Rejeitar o placeholder conhecido, valores vazios, curtos ou de baixa
   entropia antes de configurar `SECRET_KEY`.
2. Exigir pelo menos 32 bytes aleatórios e mostrar instrução para gerar com
   `secrets.token_hex(32)`.
3. Manter o comportamento atual de gerar uma chave aleatória persistente no
   Electron, protegida pelo perfil do usuário do SO.
4. Adicionar testes de startup com placeholder, valor curto e valor válido.

## Critérios de aceite

- [ ] O app não inicia com `sua_chave_secreta_flask_aqui`.
- [ ] O app rejeita segredos vazios, curtos ou listados como placeholders.
- [ ] Uma chave de 32 bytes ou mais inicia normalmente.
- [ ] A mensagem de erro orienta a gerar uma chave segura sem exibir o valor.
- [ ] Testes automatizados cobrem todos os casos.
""",
    },
    {
        "title": "[Segurança] Remover refresh token do log de autorização",
        "labels": "security, severity:low, logging, secrets",
        "body": """# [Segurança] Remover refresh token do log de autorização

**Labels sugeridas:** `security`, `severity:low`, `logging`, `secrets`

## Descrição do problema

`aluno_required` registra `dict(session)` quando bloqueia uma requisição.
A sessão Flask contém `auth_refresh_token`, gravado no login e atualizado
nas renovações do Supabase Auth. O Electron encaminha stdout/stderr do
backend ao console, permitindo que o token apareça em logs ou coletores.

## Evidência

```python
# utils.py:159-160
if not current_user.is_authenticated or current_user.role != 'aluno':
    logger.warning(
        f"aluno_required BLOCKED: ... session={dict(session)}"
    )
```

```python
# rotas/auth.py:43-45
s = sessao_atual()
if s and s.refresh_token:
    session['auth_refresh_token'] = s.refresh_token
```

```javascript
// desktop/main.js:91-92
backend.stdout.on('data', (d) => console.log(`[backend] ${d}`.trimEnd()));
backend.stderr.on('data', (d) => console.error(`[backend] ${d}`.trimEnd()));
```

## Por que é explorável

Uma requisição negada com sessão presente pode serializar o refresh token.
Quem tiver acesso ao console/log enquanto ele estiver válido pode tentar
restaurar a sessão Supabase do aluno. São necessárias as condições de token
válido e acesso local aos logs; não é uma exposição pública remota direta.

## Impacto

- Possível sequestro da sessão Supabase e acesso aos dados do aluno.
- Persistência acidental de credenciais em suporte, terminal ou coletores.
- Maior tempo de exposição quando logs são retidos ou compartilhados.

## Sugestão de correção

1. Remover `dict(session)` do warning.
2. Registrar apenas `is_authenticated` e `role`, sem IDs, cookies ou tokens.
3. Revisar logs antigos e rotacionar tokens se houver compartilhamento.
4. Criar teste que configura uma sessão com tokens fictícios e verifica que
   nenhum deles aparece no log de bloqueio.

## Critérios de aceite

- [ ] Nenhum log contém `auth_refresh_token`, access token ou cookie.
- [ ] O warning mantém somente flags não sensíveis necessárias ao diagnóstico.
- [ ] O teste de regressão falha se um token fictício for serializado.
- [ ] Tokens potencialmente expostos em logs antigos foram rotacionados.
""",
    },
    {
        "title": "[Segurança] Validar dono da categoria ao criar flashcard",
        "labels": "security, severity:low, backend, idor, database",
        "body": """# [Segurança] Validar dono da categoria ao criar flashcard

**Labels sugeridas:** `security`, `severity:low`, `backend`, `idor`, `database`

## Descrição do problema

`POST /api/flashcards/criar` aceita `id_categoria` do JSON e grava o card
com o `id_usuario` do chamador, sem verificar se a categoria pertence a ele.
A policy valida o dono do card, mas não a relação entre card e categoria.
A FK atual também referencia somente o ID da categoria.

## Evidência

```python
# rotas/flashcards.py:118,126-133
id_cat = dados.get('id_categoria')
user_id_str = str(current_user.id)
query = supabase.table("flashcards").insert({
    "id_usuario": user_id_str,
    "id_categoria": id_cat,
    "frente": frente,
    "verso": verso,
    "proxima_revisao": datetime.now().isoformat()
})
```

No banco real, a policy de INSERT de `flashcards` contém apenas
`eh_dono_do_aluno(id_usuario)` e a constraint
`flashcards_id_categoria_fkey` é:
`FOREIGN KEY (id_categoria) REFERENCES flashcard_categorias(id_categoria)
ON DELETE CASCADE`.

## Por que é explorável

Qualquer aluno autenticado que conheça o UUID de uma categoria alheia pode
criar um card próprio associado a ela. A listagem da vítima continua
protegida porque `gerenciar_categoria` filtra `id_usuario` em
`rotas/flashcards.py:50-54`. Portanto o problema confirmado é a referência
cross-tenant, não a leitura ou poluição visível do baralho da vítima.

## Impacto

- Violação da invariante de integridade entre categoria e flashcards.
- Dados do atacante passam a depender do ciclo de vida de uma categoria
  alheia, inclusive do `ON DELETE CASCADE`.
- Risco de regressão para exposição real se consultas futuras filtrarem
  apenas por `id_categoria`.

## Sugestão de correção

1. Antes do INSERT, consultar `flashcard_categorias` com `id_categoria` e
   `id_usuario=current_user.id`; retornar 404 se não existir.
2. Criar `UNIQUE(id_categoria, id_usuario)` em `flashcard_categorias` e uma
   FK composta de `(id_categoria, id_usuario)` em `flashcards`.
3. Reforçar a policy com `EXISTS` de categoria do mesmo dono.
4. Adicionar testes com dois usuários e com categoria inexistente.

## Critérios de aceite

- [ ] O usuário B recebe 404 ao criar card na categoria do usuário A.
- [ ] O PostgREST direto também rejeita a associação cross-tenant.
- [ ] A criação no próprio baralho continua funcionando.
- [ ] A FK/policy garante categoria e card com o mesmo `id_usuario`.
- [ ] Testes de regressão cobrem rota e banco.
""",
    },
    {
        "title": "[Segurança] Sanitizar HTML e Markdown antes de innerHTML e |safe",
        "labels": "security, severity:low, frontend, xss, hardening",
        "body": """# [Segurança] Sanitizar HTML e Markdown antes de innerHTML e |safe

**Labels sugeridas:** `security`, `severity:low`, `frontend`, `xss`, `hardening`

## Descrição do problema

Explicações, resumos e flashcards usam `marked.parse`, substituições de
Markdown e `|safe` antes de `innerHTML`, sem DOMPurify, bleach ou nh3.
O CSP também permite `'unsafe-inline'` em `script-src`.

O conteúdo de IA é armazenado em caches globais. Entretanto, nesta revisão
não foi confirmado um campo Flask que permita a um aluno gravar texto
arbitrário nesses caches, e os flashcards manuais são owner-only. Assim,
esta issue trata defesa em profundidade, não um XSS cross-user ativo.

## Evidência

```javascript
// static/js/questoes_common.js:57-60,94-104
let explicacaoConvertida = data.explicacao
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&amp;/g, '&');
let htmlRaw = marked.parse(textoProtegido, { breaks: true, gfm: true });
divTexto.innerHTML = htmlRaw;
```

```javascript
// templates/resumos/ver_materia.html:152-155
const raw = el.textContent.trim();
el.innerHTML = marked.parse(raw, { breaks: true, gfm: true });
```

```html
<!-- templates/flashcards/gerenciar.html:39,42 -->
<div>{{ card.frente|safe }}</div>
<div>{{ card.verso|safe }}</div>
```

```python
# app.py:197-200
'script-src': [
    "'self'",
    "'unsafe-inline'",
    'https://cdn.jsdelivr.net',
]
```

O fluxo global aparece em `rotas/questao.py:750-752,860-891,938-951,
1082-1088`.

## Por que é explorável

`marked.parse` não é sanitizador. Se HTML malicioso chegar à resposta do
provedor/cache, ou se conteúdo hoje privado passar a ser compartilhado,
handlers como `onerror` podem executar no mesmo-origin, permitidos pelo CSP
atual. A condição de influência sobre o conteúdo é obrigatória; auto-XSS não
é considerado ataque contra outro aluno.

## Impacto

- Possível execução de JavaScript e ações same-origin se o vetor for
  influenciado por um atacante.
- Maior exposição futura ao compartilhar/importar materiais de estudo.
- Ausência de uma fronteira uniforme para revisar novos sinks de HTML.

## Sugestão de correção

1. Aplicar DOMPurify com allowlist mínima antes de qualquer `innerHTML`
   produzido por Markdown/IA.
2. Usar `textContent` para flashcards manuais e conteúdo sem HTML necessário.
3. Sanitizar também na escrita como defesa adicional, sem depender de prompts.
4. Migrar scripts inline para arquivos/nonces/hashes e remover
   `'unsafe-inline'` do `script-src`.
5. Criar testes com `<img src=x onerror=...>`, links `javascript:` e HTML
   permitido para garantir que a formatação legítima continue funcionando.

## Critérios de aceite

- [ ] Todo Markdown passa por sanitizador antes de `innerHTML`.
- [ ] Conteúdo manual usa `textContent` ou sanitização equivalente.
- [ ] Payloads com handlers e `javascript:` não executam nem produzem links
      ativos.
- [ ] Tags necessárias, como `<b>` e `<mark>`, continuam renderizando.
- [ ] O CSP de produção não contém `'unsafe-inline'` em `script-src`.
""",
    },
]
