-- ============================================================================
-- Testes transacionais — Edital em Questões v2, Fase 1
--
-- Verifica apenas estrutura e contrato de segurança. Não cria edital nem
-- resposta: os testes funcionais das RPCs entram nas fases seguintes, quando o
-- app já usa o motor v2.
--
-- Executar em ambiente de desenvolvimento/teste:
--   psql -f docs/migrations/test_edital_v2_fase1.sql
-- ou via MCP execute_sql. A transação termina com ROLLBACK.
-- ============================================================================

begin;

-- ----------------------------------------------------------------------------
-- 1. Colunas, tipos e comentários
-- ----------------------------------------------------------------------------
do $$
begin
    assert exists (
        select 1 from information_schema.columns
        where table_schema = 'public'
          and table_name = 'historico_respostas'
          and column_name = 'id_edital'
          and data_type = 'integer'
          and is_nullable = 'YES'
    ), 'historico_respostas.id_edital ausente ou com tipo/nullable errado';

    assert exists (
        select 1 from information_schema.columns
        where table_schema = 'public'
          and table_name = 'historico_respostas'
          and column_name = 'origem'
          and data_type = 'text'
    ), 'historico_respostas.origem ausente';

    assert exists (
        select 1 from information_schema.columns
        where table_schema = 'public'
          and table_name = 'historico_respostas'
          and column_name = 'request_id'
          and data_type = 'uuid'
    ), 'historico_respostas.request_id ausente';

    assert exists (
        select 1 from information_schema.columns
        where table_schema = 'public'
          and table_name = 'editais_materias'
          and column_name = 'peso'
          and data_type = 'numeric'
    ), 'editais_materias.peso ausente';

    assert exists (
        select 1 from information_schema.columns
        where table_schema = 'public'
          and table_name = 'editais_topicos'
          and column_name = 'peso'
          and data_type = 'numeric'
    ), 'editais_topicos.peso ausente';

    assert exists (
        select 1 from information_schema.columns
        where table_schema = 'public'
          and table_name = 'editais_ciclo'
          and column_name = 'status'
          and data_type = 'text'
          and is_nullable = 'NO'
    ), 'editais_ciclo.status ausente';

    assert exists (
        select 1 from information_schema.columns
        where table_schema = 'public'
          and table_name = 'editais_ciclo'
          and column_name = 'banca_alvo_id'
          and data_type = 'bigint'
    ), 'editais_ciclo.banca_alvo_id ausente';

    assert exists (
        select 1 from information_schema.columns
        where table_schema = 'public'
          and table_name = 'editais_ciclo'
          and column_name = 'data_prova'
          and data_type = 'date'
    ), 'editais_ciclo.data_prova ausente';

    assert col_description('public.historico_respostas'::regclass,
                           (select attnum from pg_attribute
                             where attrelid = 'public.historico_respostas'::regclass
                               and attname = 'request_id')) is not null,
        'Comentário de request_id ausente';

    assert col_description('public.editais_materias'::regclass,
                           (select attnum from pg_attribute
                             where attrelid = 'public.editais_materias'::regclass
                               and attname = 'questoes_resolvidas')) like 'OBSOLETO%',
        'Coluna legada questoes_resolvidas não foi marcada como obsoleta';

    assert col_description('public.editais_topicos'::regclass,
                           (select attnum from pg_attribute
                             where attrelid = 'public.editais_topicos'::regclass
                               and attname = 'questoes_acertadas')) like 'OBSOLETO%',
        'Coluna legada questoes_acertadas não foi marcada como obsoleta';
end $$;

-- ----------------------------------------------------------------------------
-- 2. FKs não destrutivas e unicidade
-- ----------------------------------------------------------------------------
do $$
begin
    assert exists (
        select 1 from pg_constraint
        where conname = 'historico_respostas_id_edital_fkey'
          and conrelid = 'public.historico_respostas'::regclass
          and confdeltype = 'n'
          and convalidated
    ), 'FK de id_edital ausente, sem SET NULL ou não validada';

    assert exists (
        select 1 from pg_constraint
        where conname = 'editais_materias_edital_materia_unica'
          and conrelid = 'public.editais_materias'::regclass
          and contype = 'u'
    ), 'Unicidade (id_edital, id_materia) ausente';

    assert exists (
        select 1 from pg_constraint
        where conname = 'editais_topicos_materia_topico_unico'
          and conrelid = 'public.editais_topicos'::regclass
          and contype = 'u'
    ), 'Unicidade (id_edital_materia, id_topico) ausente';

    assert exists (
        select 1 from pg_constraint
        where conname = 'editais_progresso_materia_atual_fkey'
          and conrelid = 'public.editais_progresso'::regclass
          and confdeltype = 'n'
    ), 'FK de matéria atual ausente ou sem SET NULL';

    assert exists (
        select 1 from pg_constraint
        where conname = 'editais_progresso_topico_atual_fkey'
          and conrelid = 'public.editais_progresso'::regclass
          and confdeltype = 'n'
    ), 'FK de tópico atual ausente ou sem SET NULL';

    assert exists (
        select 1 from pg_constraint
        where conname = 'editais_ciclo_status_check'
          and conrelid = 'public.editais_ciclo'::regclass
          and convalidated
    ), 'Check de status ausente';

    assert exists (
        select 1 from pg_indexes
        where schemaname = 'public'
          and tablename = 'historico_respostas'
          and indexname = 'historico_respostas_request_id_unico'
          and indexdef like '%UNIQUE%'
          and indexdef like '%request_id IS NOT NULL%'
    ), 'Índice único de idempotência ausente ou sem predicado';

    assert exists (
        select 1 from pg_indexes
        where schemaname = 'public'
          and tablename = 'historico_respostas'
          and indexname = 'historico_respostas_edital_idx'
          and indexdef like '%id_edital IS NOT NULL%'
    ), 'Índice do histórico por edital ausente';
end $$;

-- ----------------------------------------------------------------------------
-- 3. Grants por coluna no histórico
-- ----------------------------------------------------------------------------
do $$
begin
    assert exists (
        select 1 from information_schema.column_privileges
        where table_schema = 'public'
          and table_name = 'historico_respostas'
          and column_name = 'id_edital'
          and grantee = 'authenticated'
          and privilege_type = 'INSERT'
    ), 'authenticated sem INSERT em id_edital';

    assert exists (
        select 1 from information_schema.column_privileges
        where table_schema = 'public'
          and table_name = 'historico_respostas'
          and column_name = 'origem'
          and grantee = 'authenticated'
          and privilege_type = 'SELECT'
    ), 'authenticated sem SELECT em origem';

    assert exists (
        select 1 from information_schema.column_privileges
        where table_schema = 'public'
          and table_name = 'historico_respostas'
          and column_name = 'request_id'
          and grantee = 'anon'
          and privilege_type = 'SELECT'
    ), 'anon sem SELECT em request_id';
end $$;

-- ----------------------------------------------------------------------------
-- 4. Funções: assinatura, SECURITY INVOKER e grants
-- ----------------------------------------------------------------------------
do $$
begin
    assert exists (
        select 1 from pg_proc
        where oid = 'public.fn_edital_desempenho(integer, integer)'::regprocedure
          and prorettype = 'jsonb'::regtype
          and prosecdef is false
          and proconfig @> array['search_path=""']
    ), 'fn_edital_desempenho ausente, não jsonb ou não SECURITY INVOKER';

    assert exists (
        select 1 from pg_proc
        where oid = 'public.fn_edital_desempenho_subtopicos(integer, integer, boolean)'::regprocedure
          and prorettype = 'jsonb'::regtype
          and prosecdef is false
    ), 'fn_edital_desempenho_subtopicos ausente ou insegura';

    assert exists (
        select 1 from pg_proc
        where oid = 'public.fn_edital_incidencia(integer, integer)'::regprocedure
          and prorettype = 'jsonb'::regtype
          and prosecdef is false
    ), 'fn_edital_incidencia ausente ou insegura';

    assert exists (
        select 1 from pg_proc
        where oid = 'public.fn_edital_cotas_ciclo(integer, integer)'::regprocedure
          and prorettype = 'jsonb'::regtype
          and prosecdef is false
    ), 'fn_edital_cotas_ciclo ausente ou insegura';

    assert exists (
        select 1 from pg_proc
        where oid = 'public.fn_edital_pool(integer, integer, integer, text, bigint[], integer, integer)'::regprocedure
          and prorettype = 'record'::regtype
          and prosecdef is false
    ), 'fn_edital_pool ausente ou insegura';

    assert exists (
        select 1 from pg_proc
        where oid = 'public.fn_edital_registrar_resposta(integer, integer, integer, integer, uuid, integer)'::regprocedure
          and prorettype = 'jsonb'::regtype
          and prosecdef is false
    ), 'fn_edital_registrar_resposta ausente ou insegura';

    assert has_function_privilege(
        'authenticated',
        'public.fn_edital_desempenho(integer, integer)',
        'EXECUTE'
    ), 'authenticated sem EXECUTE em fn_edital_desempenho';

    assert has_function_privilege(
        'authenticated',
        'public.fn_edital_pool(integer, integer, integer, text, bigint[], integer, integer)',
        'EXECUTE'
    ), 'authenticated sem EXECUTE em fn_edital_pool';

    assert has_function_privilege(
        'authenticated',
        'public.fn_edital_registrar_resposta(integer, integer, integer, integer, uuid, integer)',
        'EXECUTE'
    ), 'authenticated sem EXECUTE em fn_edital_registrar_resposta';

    assert not has_function_privilege(
        'anon',
        'public.fn_edital_registrar_resposta(integer, integer, integer, integer, uuid, integer)',
        'EXECUTE'
    ), 'anon não deveria executar fn_edital_registrar_resposta';
end $$;

rollback;

select 'Todos os testes estruturais da Fase 1 passaram' as resultado;
