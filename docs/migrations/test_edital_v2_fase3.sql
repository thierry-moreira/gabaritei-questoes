-- ============================================================================
-- Testes transacionais — Edital em Questões v2, Fase 3
--
-- Verifica contrato, segurança e o catálogo. Não cria edital de teste: a
-- criação exige uma sessão autenticada e é exercitada pelos testes Python e
-- pelo uso real. A transação termina com ROLLBACK.
--
-- Executar em ambiente de desenvolvimento/teste:
--   psql -f docs/migrations/test_edital_v2_fase3.sql
-- ou via MCP execute_sql.
-- ============================================================================

begin;

-- ----------------------------------------------------------------------------
-- 1. Funções: assinatura, SECURITY INVOKER e search_path
-- ----------------------------------------------------------------------------
do $$
begin
    assert exists (
        select 1 from pg_proc
        where oid = 'public.fn_edital_catalogo()'::regprocedure
          and prorettype = 'jsonb'::regtype
          and prosecdef is false
          and proconfig @> array['search_path=""']
    ), 'fn_edital_catalogo ausente, não jsonb ou não SECURITY INVOKER';

    assert exists (
        select 1 from pg_proc
        where oid = 'public.fn_edital_criar(integer, text, jsonb, bigint, date)'::regprocedure
          and prorettype = 'jsonb'::regtype
          and prosecdef is false
          and proconfig @> array['search_path=""']
    ), 'fn_edital_criar ausente, não jsonb ou não SECURITY INVOKER';

    assert position(
        'eh_dono_do_aluno'
        in pg_get_functiondef(
            'public.fn_edital_criar(integer, text, jsonb, bigint, date)'::regprocedure
        )
    ) > 0, 'fn_edital_criar não checa a posse do aluno';

    assert position(
        'auth.uid()'
        in pg_get_functiondef(
            'public.fn_edital_criar(integer, text, jsonb, bigint, date)'::regprocedure
        )
    ) > 0, 'fn_edital_criar não checa auth.uid()';
end $$;

-- ----------------------------------------------------------------------------
-- 2. Grants: authenticated executa, anon não executa
-- ----------------------------------------------------------------------------
do $$
begin
    assert exists (
        select 1 from information_schema.routine_privileges
        where routine_schema = 'public'
          and routine_name = 'fn_edital_catalogo'
          and grantee = 'authenticated'
          and privilege_type = 'EXECUTE'
    ), 'authenticated sem EXECUTE em fn_edital_catalogo';

    assert exists (
        select 1 from information_schema.routine_privileges
        where routine_schema = 'public'
          and routine_name = 'fn_edital_criar'
          and grantee = 'authenticated'
          and privilege_type = 'EXECUTE'
    ), 'authenticated sem EXECUTE em fn_edital_criar';

    assert not exists (
        select 1 from information_schema.routine_privileges
        where routine_schema = 'public'
          and routine_name in ('fn_edital_catalogo', 'fn_edital_criar')
          and grantee = 'anon'
          and privilege_type = 'EXECUTE'
    ), 'anon não deveria executar as RPCs da Fase 3';
end $$;

-- ----------------------------------------------------------------------------
-- 3. Catálogo responde o contrato esperado
-- ----------------------------------------------------------------------------
do $$
declare
    v_catalogo jsonb;
begin
    v_catalogo := public.fn_edital_catalogo();

    assert jsonb_typeof(v_catalogo) = 'object',
        'fn_edital_catalogo não devolveu um objeto';
    assert jsonb_typeof(v_catalogo -> 'materias') = 'array',
        'fn_edital_catalogo não devolveu a lista de matérias';
    assert jsonb_typeof(v_catalogo -> 'topicos') = 'array',
        'fn_edital_catalogo não devolveu a lista de tópicos';

    assert not exists (
        select 1
        from jsonb_array_elements(v_catalogo -> 'materias') materia
        where coalesce((materia ->> 'total_questoes')::integer, 0) < 0
           or coalesce((materia ->> 'topicos_com_questoes')::integer, 0) < 0
    ), 'catálogo devolveu contagem negativa de matérias';

    assert not exists (
        select 1
        from jsonb_array_elements(v_catalogo -> 'topicos') topico
        where coalesce((topico ->> 'total_questoes')::integer, 0) < 0
    ), 'catálogo devolveu contagem negativa de tópicos';
end $$;

-- ----------------------------------------------------------------------------
-- 4. Sem auth.uid(), a criação é negada antes de qualquer escrita
-- ----------------------------------------------------------------------------
do $$
begin
    begin
        perform public.fn_edital_criar(
            1,
            'Edital de teste transacional',
            '[{"id_materia": 1, "topicos": [{"id_topico": 1}]}]'::jsonb,
            null,
            null
        );

        assert false, 'fn_edital_criar deveria negar chamada sem auth.uid()';
    exception
        when sqlstate '42501' then
            null;  -- esperado: usuário não autorizado
    end;
end $$;

rollback;
