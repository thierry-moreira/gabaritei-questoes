import os
from dotenv import load_dotenv
from typing import cast
from supabase import create_client, Client
from supabase.lib.client_options import SyncClientOptions

# App do ALUNO: usa a ANON key — pública por definição (vai embarcada no
# binário) e protegida pelas policies RLS. A identidade e as escritas do aluno
# são autorizadas pelo JWT e pelo dono da linha, sem nenhum segredo de app.
# A service_role (SUPABASE_KEY em banco_dados.py) é EXCLUSIVA do painel
# administrativo — jamais embarcar no app do aluno. O nome exportado é o mesmo
# `supabase` de propósito: rotas e testes (patches) não mudam.
load_dotenv()

url = cast(str, os.environ.get("SUPABASE_URL"))
anon_key = cast(str, os.environ.get("SUPABASE_ANON_KEY"))

if not url or not anon_key:
    raise ValueError("ERRO CRÍTICO: As credenciais do Supabase (SUPABASE_URL/SUPABASE_ANON_KEY) não foram encontradas no .env (app do aluno)")

opts = SyncClientOptions(
    postgrest_client_timeout=30,
    headers={"Connection": "close"}
)

supabase: Client = create_client(url, anon_key, options=opts)


# ---------------------------------------------------------------------------
# E-MAILS DO AUTH → PÁGINA PÚBLICA (GitHub Pages)
# ---------------------------------------------------------------------------
# O app é local (127.0.0.1), então o link dos e-mails do Supabase Auth
# (confirmação de cadastro e recuperação de senha) não pode apontar para o
# Site URL local. O clique confirma a conta no servidor do Supabase e
# redireciona para esta página pública, que informa o aluno (e, no caso de
# recuperação de senha, permite definir a nova senha direto nela).
# Fonte da página: site/ do repo — publicada em https://...github.io (ver
# site/README.md). A URL também deve estar na allow list "Redirect URLs"
# do dashboard do Auth (Authentication > URL Configuration).
URL_POS_EMAIL = "https://thierry-moreira.github.io/gabaritei-questoes/"


# ---------------------------------------------------------------------------
# AUTH COM SENHA (Supabase Auth) — identidade real por usuário
# ---------------------------------------------------------------------------
# O client é ÚNICO e a identidade muda com o login: o SDK encadeia o
# access_token nas queries postgrest automaticamente (on_auth_state_change).
# O processo Flask do app desktop atende UM usuário por vez; a identidade
# troca no login/logout.
#
# RLS: as escritas exigem o dono via auth.uid(); a leitura das tabelas de dados
# do aluno também é owner-only (migration consolidar_rls_select_unico_dados_aluno /
# rls_owner_only_e_conteudo_publico): sem JWT o papel anon lê 0 linhas. O que é
# público por desenho (comentários, simulados públicos e ranking) é lido por
# views/RPC com colunas públicas — ver docs/banco_dados.md.

def entrar_com_senha(email: str, senha: str):
    """Login email+senha. A partir daqui TODAS as queries saem com o JWT do
    usuário (auth.uid() passa a identificar o dono nas policies)."""
    return supabase.auth.sign_in_with_password({"email": email, "password": senha})


def criar_conta_auth(email: str, senha: str):
    """Cria a conta no Supabase Auth. Com 'Confirm email' desligado devolve
    sessão pronta; ligado, devolve user pendente de confirmação (sem sessão).
    O e-mail de confirmação redireciona para a página pública (URL_POS_EMAIL)."""
    return supabase.auth.sign_up({
        "email": email,
        "password": senha,
        "options": {"email_redirect_to": URL_POS_EMAIL},
    })


def restaurar_sessao(refresh_token: str):
    """Restaura a sessão de um boot anterior a partir do refresh token
    (guardado na sessão Flask). Reautentica o client global."""
    return supabase.auth.refresh_session(refresh_token)


def sessao_atual():
    """Sessão Auth corrente (None se o client está anônimo/expirado)."""
    return supabase.auth.get_session()


def sair_auth():
    """Limpa a identidade do client global (volta a anônimo)."""
    supabase.auth.sign_out()


def pedir_reset_senha(email: str):
    """Dispara o e-mail de recuperação do Supabase (requer SMTP configurado
    no dashboard do projeto). O link redireciona para a página pública
    (URL_POS_EMAIL), onde o aluno define a nova senha."""
    supabase.auth.reset_password_for_email(
        email, options={"redirect_to": URL_POS_EMAIL})