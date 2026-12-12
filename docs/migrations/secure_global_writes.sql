-- ============================================================================
-- secure_global_writes — escritas globais somente pela Edge Function
--
-- Estado representado pela migration aplicada em produção em 2026-11-11
-- (versão 20261111052459), registrado aqui para reprodutibilidade.
--
-- * Feedbacks e caches de IA não aceitam escrita direta de anon/authenticated;
-- * o aluno usa secure-global-write com JWT, perfil, payload e rate limit;
-- * a função legacy eh_app_aluno/x-app-token não participa mais da autorização;
-- * app_private.global_write_rate_limits não tem policies: RLS nega acesso de
--   clientes por padrão. Não crie policies para essa tabela.
--
-- IDEMPOTENTE. Aplicar com apply_migration, que controla a transação. Não
-- aplique migrations anteriores que recriem eh_app_aluno ou suas condições.
-- ============================================================================

create schema if not exists app_private;

create table if not exists app_private.global_write_rate_limits (
    user_id uuid not null,
    action text not null,
    window_started_at timestamptz not null,
    request_count integer not null,
    constraint global_write_rate_limits_pkey primary key (user_id, action),
    constraint global_write_rate_limits_action_check check (
        action in ('cache_explanation', 'cache_study', 'feedback')
    ),
    constraint global_write_rate_limits_request_count_check check (request_count > 0)
);

alter table app_private.global_write_rate_limits enable row level security;

revoke all on app_private.global_write_rate_limits from anon, authenticated;

revoke insert, update, delete on table
    public.feedbacks_questoes,
    public.feedbacks_ia,
    public.ia_cache_estudo,
    public.explicacoes_ia
from anon, authenticated;

-- As tabelas de dados do aluno continuam com suas policies owner-only. As
-- versões atuais das migrations F-01/F-03/F-04 e de usuarios não chamam mais
-- esta função; por isso ela pode ser removida com segurança.
drop function if exists public.eh_app_aluno();

comment on table app_private.global_write_rate_limits is
    'Rate limit interno da Edge Function secure-global-write. RLS sem policies: acesso de clientes negado por padrão.';
