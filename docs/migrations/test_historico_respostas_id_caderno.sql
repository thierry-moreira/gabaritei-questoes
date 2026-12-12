-- ============================================================================
-- Testes transacionais — histórico isolado por caderno
--
-- Executa dentro de uma transação que faz rollback no final.
-- Verifica: coluna uuid nullable, FK com ON DELETE CASCADE, índice, grants por
-- coluna, persistência do vínculo e preservação de respostas globais (NULL).
--
-- Aplicar via: psql -f docs/migrations/test_historico_respostas_id_caderno.sql
-- ou via MCP execute_sql (que roda em transação implícita).
-- ============================================================================

begin;

-- ----------------------------------------------------------------------------
-- 1. Estrutura, FK e índice
-- ----------------------------------------------------------------------------
do $$
declare
    v_tipo text;
    v_nullable text;
begin
    select data_type, is_nullable
      into v_tipo, v_nullable
    from information_schema.columns
    where table_schema = 'public'
      and table_name = 'historico_respostas'
      and column_name = 'id_caderno';

    assert v_tipo = 'uuid',
        format('Esperava uuid em id_caderno, obtido %s', coalesce(v_tipo, 'NULL'));
    assert v_nullable = 'YES',
        'id_caderno deveria aceitar NULL (respostas globais)';

    assert exists (
        select 1
        from pg_constraint
        where conrelid = 'public.historico_respostas'::regclass
          and conname = 'historico_respostas_id_caderno_fkey'
          and confdeltype = 'c'
    ), 'FK de id_caderno ausente ou sem ON DELETE CASCADE';

    assert exists (
        select 1
        from pg_indexes
        where schemaname = 'public'
          and tablename = 'historico_respostas'
          and indexname = 'historico_respostas_caderno_idx'
    ), 'índice historico_respostas_caderno_idx ausente';
end $$;

-- ----------------------------------------------------------------------------
-- 2. Grants por coluna
-- ----------------------------------------------------------------------------
do $$
begin
    assert exists (
        select 1
        from information_schema.column_privileges
        where table_schema = 'public'
          and table_name = 'historico_respostas'
          and column_name = 'id_caderno'
          and grantee = 'authenticated'
          and privilege_type = 'SELECT'
    ), 'authenticated sem SELECT em id_caderno';

    assert exists (
        select 1
        from information_schema.column_privileges
        where table_schema = 'public'
          and table_name = 'historico_respostas'
          and column_name = 'id_caderno'
          and grantee = 'authenticated'
          and privilege_type = 'INSERT'
    ), 'authenticated sem INSERT em id_caderno';

    assert exists (
        select 1
        from information_schema.column_privileges
        where table_schema = 'public'
          and table_name = 'historico_respostas'
          and column_name = 'id_caderno'
          and grantee = 'anon'
          and privilege_type = 'SELECT'
    ), 'anon sem SELECT em id_caderno';
end $$;

-- ----------------------------------------------------------------------------
-- 3. Persistência, isolamento e cascade
-- ----------------------------------------------------------------------------
do $$
declare
    v_questao integer;
    v_usuario integer;
    v_caderno uuid;
    v_hist_caderno uuid;
    v_hist_global uuid;
begin
    select id_questao::integer into v_questao
    from public.questoes
    where id_questao <= 2147483647
    order by id_questao
    limit 1;

    if v_questao is null then
        raise exception 'O teste precisa de pelo menos uma questão cadastrada';
    end if;

    select id into v_usuario
    from public.usuarios
    order by id
    limit 1;

    if v_usuario is null then
        raise exception 'O teste precisa de pelo menos um usuário cadastrado';
    end if;

    insert into public.cadernos (nome_caderno, id_usuario)
    values ('teste_id_caderno', v_usuario)
    returning id_caderno into v_caderno;

    insert into public.historico_respostas
        (id_usuario, id_questao, is_correct, id_caderno)
    values
        ('teste_id_caderno', v_questao, true, v_caderno)
    returning id_historico into v_hist_caderno;

    assert (
        select id_caderno
        from public.historico_respostas
        where id_historico = v_hist_caderno
    ) = v_caderno, 'O vínculo id_caderno não foi persistido';

    insert into public.historico_respostas
        (id_usuario, id_questao, is_correct, id_caderno)
    values
        ('teste_id_caderno', v_questao, false, null)
    returning id_historico into v_hist_global;

    delete from public.cadernos where id_caderno = v_caderno;

    assert not exists (
        select 1
        from public.historico_respostas
        where id_historico = v_hist_caderno
    ), 'A tentativa do caderno deveria ser removida em cascata';

    assert exists (
        select 1
        from public.historico_respostas
        where id_historico = v_hist_global
    ), 'A tentativa global (id_caderno NULL) não deveria ser removida';
end $$;

-- ----------------------------------------------------------------------------
-- 4. Cleanup (rollback automático da transação)
-- ----------------------------------------------------------------------------
rollback;

-- Fim dos testes
select 'Todos os testes passaram' as resultado;
