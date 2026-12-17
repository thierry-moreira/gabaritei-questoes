# -*- coding: utf-8 -*-
"""Dados verificados da auditoria de 16/12/2026.

As evidências combinam código, histórico Git, bundle Electron e metadados
somente de esquema do Supabase real. Nenhum dado pessoal foi consultado.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Finding:
    fid: str
    severity: str
    category: str
    title: str
    location: str
    description: str
    impact: str
    fix: str
    condicao: str = ""


@dataclass(frozen=True)
class Category:
    code: str
    name: str
    mapping: str


CATEGORIES = [
    Category("1", "Isolamento de inquilino/dono",
             "Supabase/PostgREST: RLS owner-only, views públicas e filtros manuais por current_user.id."),
    Category("2", "Permissão definida no navegador",
             "Flask-Login + aluno_required. Não há UI/rota administrativa; o papel é fixado como aluno no servidor."),
    Category("3", "IDOR",
             "Handlers Flask e RPCs que recebem IDs por path, query ou body e precisam validar posse/visibilidade."),
    Category("4", "Chaves expostas e segredos",
             "Código, .env(.example), 82 commits, app.asar, logs de sessão e validação de startup."),
    Category("5", "Inputs sem tratamento (XSS)",
             "Jinja2/JavaScript: marked.parse, innerHTML, |safe, CSP e presença/ausência de sanitizadores."),
]


FINDINGS = [
    Finding(
        "F-01", "Média", "4",
        "Placeholder público de FLASK_SECRET_KEY é aceito na inicialização",
        ".env.example:14-15; app.py:66-71",
        "O exemplo distribui o valor conhecido 'sua_chave_secreta_flask_aqui'. A inicialização "
        "somente verifica se FLASK_SECRET_KEY está ausente; não rejeita o placeholder nem valores "
        "curtos/fracos antes de configurar a assinatura de sessão e CSRF.",
        "Se um ambiente subir com o exemplo sem alteração, um atacante conhece a chave usada para "
        "assinar cookies Flask e tokens CSRF e pode forjar esses artefatos. A RLS limita o acesso "
        "direto ao banco sem um JWT Supabase válido, mas a integridade da sessão deixa de ser uma "
        "fronteira confiável.",
        "Rejeitar placeholders e segredos com entropia/tamanho insuficiente (mínimo recomendado: "
        "32 bytes aleatórios), falhar a inicialização com mensagem orientativa e testar o caso.",
        "Explorável somente quando FLASK_SECRET_KEY permanece com o placeholder ou outro valor "
        "conhecido/fraco. No Electron empacotado, desktop/main.js:49-57 gera 32 bytes aleatórios; "
        "o .env local atual não usa o placeholder.",
    ),
    Finding(
        "F-02", "Baixa", "4",
        "Log de acesso negado serializa a sessão e pode revelar refresh token",
        "utils.py:156-161; rotas/auth.py:43-45; app.py:271-289; desktop/main.js:91-92",
        "aluno_required grava dict(session) no warning de bloqueio. A mesma sessão guarda "
        "auth_refresh_token no login e nas renovações. O shell encaminha stdout/stderr do backend "
        "ao console, portanto o segredo pode aparecer em logs de desenvolvimento ou coletores.",
        "Quem obtiver o log enquanto o token estiver válido pode tentar restaurar a sessão Supabase "
        "do aluno e acessar seus dados. A exploração exige uma requisição bloqueada com sessão "
        "presente, token ainda válido e acesso ao console/log; nenhum token foi exibido na auditoria.",
        "Remover dict(session) do log e registrar apenas flags não sensíveis (autenticado/papel). "
        "Adicionar teste garantindo que refresh/access tokens nunca sejam serializados; rotacionar "
        "tokens caso logs antigos tenham sido compartilhados.",
        "O log em arquivo de endpoints legados usa logger separado; este warning vai ao console por "
        "padrão. A severidade considera a necessidade de acesso local aos logs.",
    ),
    Finding(
        "F-03", "Baixa", "3",
        "Criação de flashcard aceita categoria pertencente a outro aluno",
        "rotas/flashcards.py:114-135 (especialmente 118 e 127-133)",
        "criar_card lê id_categoria do JSON e insere o card com o id_usuario do chamador, sem "
        "consultar a categoria. A policy confirmada no banco valida apenas o dono do card; a FK "
        "flashcards_id_categoria_fkey referencia somente o ID da categoria, não o par categoria+dono.",
        "Um aluno autenticado pode criar uma referência cross-tenant apontando para a categoria de "
        "outro aluno. Não há vazamento do card na listagem da vítima: gerenciar_categoria filtra "
        "id_usuario em rotas/flashcards.py:50-54. O impacto confirmado é de integridade referencial, "
        "não leitura ou poluição visível do baralho alheio.",
        "Antes do INSERT, exigir categoria com id_categoria e id_usuario=current_user.id, retornando "
        "404. Reforçar no banco com UNIQUE(id_categoria,id_usuario), FK composta e/ou policy EXISTS. "
        "Adicionar teste com dois usuários.",
        "Explorável por qualquer aluno autenticado que conheça um UUID de categoria. A listagem da "
        "vítima permanece isolada; a severidade baixa reflete esse impacto limitado.",
    ),
    Finding(
        "F-04", "Baixa", "5",
        "HTML e Markdown dinâmicos são renderizados sem sanitização",
        "static/js/questoes_common.js:57-60,94-104; templates/resumos/ver_materia.html:152-155; "
        "templates/flashcards/estudar.html:89-93,116-117; templates/flashcards/gerenciar.html:39-42; app.py:197-200",
        "marked.parse e substituições de Markdown alimentam innerHTML sem DOMPurify; flashcards "
        "também usam |safe. Não há DOMPurify, bleach ou nh3 nas dependências. O CSP permite "
        "'unsafe-inline' em script-src. Explicações e materiais de IA são lidos/gravados em caches "
        "globais em rotas/questao.py:750-752,860-891,938-951,1082-1088.",
        "Se HTML malicioso chegar ao conteúdo de IA/cache ou se material hoje privado for "
        "compartilhado, handlers como onerror podem executar no mesmo-origin. No estado atual, "
        "flashcards manuais são owner-only e não foi confirmado um campo Flask que permita a um "
        "aluno gravar texto arbitrário no cache global; portanto não se afirma XSS cross-user ativo.",
        "Aplicar DOMPurify com allowlist antes de todo innerHTML gerado por Markdown, usar textContent "
        "para conteúdo manual, sanitizar na escrita como defesa adicional e migrar o CSP para "
        "nonces/hashes sem unsafe-inline. Cobrir explicação, resumo e flashcard com payloads.",
        "Achado de defesa em profundidade. A exploração depende de influência sobre a saída do "
        "provedor/cache ou de futuro compartilhamento/importação de conteúdo; auto-XSS não foi "
        "tratado como ataque cross-user.",
    ),
]


STRENGTHS = [
    ("RLS owner-only confirmado no banco real",
     "pg_class/pg_policies; rls_owner_only_e_conteudo_publico.sql:28-123",
     "As 41 tabelas dos schemas inspecionados têm RLS habilitado. As policies de dados do aluno "
     "derivam o dono de auth.uid(); eh_dono_do_aluno vincula usuarios.auth_id ao JWT."),
    ("Conteúdo público separado e sem identificadores privados",
     "security_invoker_views_publicas.sql:35-49,54-76,100-128; rotas/questao.py:515-539",
     "Views públicas projetam colunas explícitas, ocultam id_usuario/id_criador e filtram conteúdo "
     "publicado/público. Comentários têm segunda projeção mínima no servidor."),
    ("Cobertura integral dos handlers e autorização no servidor",
     "rotas/*.py; utils.py:156-163; app.py:372-377",
     "Todos os 84 handlers/88 decorators foram inventariados. Rotas privadas usam aluno_required; "
     "o papel é fixado como aluno no backend e não existe gate administrativo no frontend."),
    ("Posse reforçada em cadernos",
     "rotas/caderno.py:174-212,670-720,732-780; progresso_caderno.py:132-223",
     "Leitura, movimentação e escrita validam current_user.id. A FK composta e as policies do banco "
     "impedem vínculo de questão a caderno de outro aluno."),
    ("Guard único para simulados privados",
     "rotas/simulado.py:49-70,339-350,381-399,473-509",
     "Fazer, corrigir, ranking e PDF chamam o mesmo guard antes de questões/gabarito/resultados. "
     "A RPC de ranking restringe privado ao criador e a policy limita resultados."),
    ("RPCs de editais validam identidade e posse",
     "edital_v2_fase1_consultas.sql:3-12,78-108; edital_v2_fase1_pool_resposta.sql:43-60; edital_v2_fase3_cadastro.sql:24-39",
     "Funções SECURITY INVOKER rejeitam auth.uid() ausente, exigem eh_dono_do_aluno e validam o "
     "edital. Services também carregam o objeto com id_usuario antes das operações."),
    ("XSS de comentários corrigido",
     "static/js/questoes_common.js:189-245; rotas/questao.py:557-585; utils.py:75-119",
     "Nome e texto são inseridos com textContent/createTextNode. Username usa allowlist e comentário "
     "tem tipo, tamanho e controles validados; não há interpolação no innerHTML."),
    ("Correção de resposta calculada no servidor",
     "rotas/questao.py:113-127,457-494",
     "A rota principal e a legada consultam alternativa/gabarito. O is_correct enviado pelo cliente "
     "na rota legada é ignorado, eliminando a falha anterior de placar confiável ao navegador."),
    ("Nenhum segredo real no histórico ou bundle",
     "82 commits; desktop/dist/win-unpacked/resources/app.asar; .gitignore:11-16",
     "A varredura encontrou apenas placeholders/fixtures e JWTs role=anon. Não houve service_role, "
     "chave privada ou chave de IA no histórico/app.asar. .env nunca foi rastreado."),
    ("Controles de plataforma e sessão",
     "app.py:66-81,189-244; desktop/main.js:132-137",
     "Ausência de FLASK_SECRET_KEY interrompe o startup; CSRF é global, cookie HttpOnly/SameSite=Lax; "
     "Electron usa contextIsolation, sandbox e nodeIntegration=false."),
]


WEAKNESSES = [
    ("Média", "Validação de startup incompleta",
     "O fail-fast cobre ausência, mas não rejeita o segredo público do exemplo nem valores fracos. "
     "A segurança depende de o operador substituir corretamente a configuração."),
    ("Baixa", "Credencial de sessão pode vazar por observabilidade",
     "O warning de autorização serializa toda a sessão. Logs devem conter metadados mínimos, nunca "
     "refresh tokens ou outros valores usados para restaurar identidade."),
    ("Baixa", "Uma relação ainda não amarra pai e filho ao mesmo dono",
     "Flashcards validam o dono do novo registro, mas não o dono da categoria. O RLS por linha não "
     "substitui uma invariante referencial entre categoria e card."),
    ("Baixa", "Renderização rica exige uma fronteira explícita de sanitização",
     "Markdown, HTML de IA e |safe coexistem com unsafe-inline. O vetor cross-user não foi confirmado, "
     "mas a ausência de sanitizador torna futuras integrações mais frágeis."),
]


RECOMMENDATIONS = [
    ("P1", "Rejeitar segredos de sessão públicos ou fracos",
     "Validar placeholder, tamanho e entropia antes de atribuir SECRET_KEY; documentar geração segura "
     "e adicionar teste de startup para cada valor rejeitado.", "F-01"),
    ("P1", "Eliminar segredos dos logs",
     "Trocar dict(session) por flags não sensíveis, revisar logs antigos e rotacionar tokens se houver "
     "compartilhamento. Criar teste de não vazamento.", "F-02"),
    ("P1", "Validar a categoria antes de criar flashcards",
     "Checar posse na rota e adicionar invariante composta no banco. Testar o usuário B contra uma "
     "categoria do usuário A.", "F-03"),
    ("P2", "Sanitizar toda renderização HTML/Markdown",
     "Adicionar DOMPurify com allowlist, preferir textContent quando HTML não for necessário e planejar "
     "remoção de unsafe-inline com nonces/hashes.", "F-04"),
    ("P2", "Adicionar testes cross-tenant e de exploração negativa",
     "Cobrir dois usuários e anon em cadernos, flashcards, resumos, simulados e editais; incluir "
     "payloads de XSS e startup com segredo padrão.", "F-01 a F-04"),
    ("P2", "Habilitar proteção contra senhas vazadas",
     "O Security Advisor do projeto real aponta auth_leaked_password_protection desativado. Ativar no "
     "Supabase Auth e validar o fluxo de cadastro/recuperação.", "Transversal"),
    ("P3", "Automatizar higiene de segredos e RLS",
     "Adicionar gitleaks no pré-commit/CI, testes de policies e revisão periódica do Security Advisor; "
     "manter migrations e banco sem drift.", "Transversal"),
]


TRECHOS = {
    "F-01": """# .env.example:14-15
# Gerar com secrets.token_hex(32)
FLASK_SECRET_KEY=sua_chave_secreta_flask_aqui

# app.py:66-71
_secret_key = os.getenv("FLASK_SECRET_KEY")
if not _secret_key:
    sys.exit(1)
app.config['SECRET_KEY'] = _secret_key
# Placeholder e segredos curtos não são rejeitados.""",
    "F-02": """# utils.py:159-160
if not current_user.is_authenticated or current_user.role != 'aluno':
    logger.warning(
        f"... session={dict(session)}"
    )

# rotas/auth.py:43-45
s = sessao_atual()
if s and s.refresh_token:
    session['auth_refresh_token'] = s.refresh_token""",
    "F-03": """# rotas/flashcards.py:118,126-133
id_cat = dados.get('id_categoria')
user_id_str = str(current_user.id)
query = supabase.table("flashcards").insert({
    "id_usuario": user_id_str,
    "id_categoria": id_cat,
    "frente": frente,
    "verso": verso,
})
# Nenhuma consulta valida a posse da categoria.""",
    "F-04": """// static/js/questoes_common.js:94,101
let htmlRaw = marked.parse(textoProtegido,
                           { breaks: true, gfm: true });
divTexto.innerHTML = htmlRaw;

<!-- templates/flashcards/gerenciar.html:39,42 -->
{{ card.frente|safe }}
{{ card.verso|safe }}

# app.py:197-200
'script-src': ["'self'", "'unsafe-inline'",
               'https://cdn.jsdelivr.net']""",
}


def _decorator_name(node):
    if isinstance(node, ast.Call):
        node = node.func
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Name):
        return node.id
    return ""


def _route_inventory():
    """Inventário estático completo; a revisão manual classifica cada handler."""
    root = Path(__file__).resolve().parents[2] / "rotas"
    public_notes = {
        "index": "Redirecionamento; não consulta dados.",
        "login_aluno": "Tela/restauração da própria autenticação.",
        "entrar": "Login Supabase Auth; rota pública intencional.",
        "criar_usuario": "Cadastro Supabase Auth; rota pública intencional.",
        "esqueci_senha": "Recuperação da própria conta; mensagem genérica.",
        "logout": "Encerra somente a sessão do chamador.",
        "get_assuntos_cascata": "Taxonomia pública; sem dados de aluno.",
        "get_topicos": "Taxonomia pública; sem dados de aluno.",
        "resolver_questoes": "Conteúdo publicado; histórico somente se autenticado e por current_user.id.",
        "visualizar_questao_seo": "Conteúdo publicado; histórico por current_user.id quando autenticado.",
        "buscar_comentarios": "Feed público com colunas mínimas, paginação e rate limit.",
    }
    owner_notes = {
        "visualizar_caderno": "Posse por current_user.id em caderno, vínculos e histórico.",
        "estatisticas_caderno": "Posse do caderno + id_usuario nas agregações.",
        "salvar_na_pasta": "Valida caderno do chamador antes do INSERT; FK composta no banco.",
        "fazer_simulado": "Guard de visibilidade antes das questões.",
        "corrigir_simulado": "Guard antes do gabarito; resultado usa current_user.id.",
        "ver_ranking_simulado": "Guard + RPC pública/privada por criador.",
        "baixar_pdf_simulado": "Guard antes de questões/gabarito.",
        "criar_card": "id_usuario no card; id_categoria NÃO validado (F-03).",
        "salvar_resposta": "Dono do histórico + correção calculada no servidor.",
        "responder_questao": "Dono + gabarito no servidor + posse do caderno, se informado.",
        "estudar_edital": "validar_posse_edital(id_edital,current_user.id).",
        "responder_edital": "Posse no service e na RPC; alternativa calculada no servidor.",
    }
    rows = []
    for path in sorted(root.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            decorators = [_decorator_name(d) for d in node.decorator_list]
            for dec in node.decorator_list:
                if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)
                        and dec.func.attr == "route" and dec.args
                        and isinstance(dec.args[0], ast.Constant)):
                    continue
                methods = ["GET"]
                for kw in dec.keywords:
                    if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple)):
                        methods = [e.value for e in kw.value.elts if isinstance(e, ast.Constant)]
                route = f"{','.join(methods)} {dec.args[0].value}"
                location = f"rotas/{path.name}:{dec.lineno}"
                protected = "aluno_required" in decorators or "login_required" in decorators
                if node.name == "criar_card":
                    status = "Baixo"
                elif protected:
                    status = "OK"
                else:
                    status = "Pública"
                control = owner_notes.get(node.name)
                if control is None:
                    if protected:
                        control = "aluno_required; acesso e filtros revisados."
                    else:
                        control = public_notes.get(node.name, "Rota pública revisada; sem ID privado.")
                rows.append((route, location, control, status))
    return rows


ROUTES = _route_inventory()
assert len(ROUTES) == 88, f"Inventário de rotas mudou: {len(ROUTES)} decorators"
