-- ============================================================================
-- Testes transacionais — tempo de resposta por tentativa
--
-- Executa dentro de uma transação que faz rollback no final.
-- Verifica: coluna integer nullable, CHECK de 24 h, grants por coluna e
-- persistência de um valor válido.
--
-- Aplicar via: psql -f docs/migrations/test_historico_respostas_tempo_resposta.sql
-- ou via MCP execute_sql (que roda em transação implícita).
-- ============================================================================

begin;

-- ----------------------------------------------------------------------------
-- 1. Estrutura e grants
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
      and column_name = 'tempo_resposta_ms';

    assert v_tipo = 'integer',
        format('Esperava integer em tempo_resposta_ms, obtido %s', coalesce(v_tipo, 'NULL'));
    assert v_nullable = 'YES',
        'tempo_resposta_ms deveria aceitar NULL';
end $$;

do $$
begin
    assert exists (
        select 1
        from pg_constraint
        where conrelid = 'public.historico_respostas'::regclass
          and conname = 'historico_respostas_tempo_resposta_check'
    ), 'CHECK de tempo_resposta_ms ausente';

    assert exists (
        select 1
        from information_schema.column_privileges
        where table_schema = 'public'
          and table_name = 'historico_respostas'
          and column_name = 'tempo_resposta_ms'
          and grantee = 'authenticated'
          and privilege_type = 'SELECT'
    ), 'authenticated sem SELECT em tempo_resposta_ms';

    assert exists (
        select 1
        from information_schema.column_privileges
        where table_schema = 'public'
          and table_name = 'historico_respostas'
          and column_name = 'tempo_resposta_ms'
          and grantee = 'authenticated'
          and privilege_type = 'INSERT'
    ), 'authenticated sem INSERT em tempo_resposta_ms';
end $$;

-- ----------------------------------------------------------------------------
-- 2. Persistência e CHECK
-- ----------------------------------------------------------------------------
do $$
declare
    v_questao integer;
    v_id uuid;
begin
    select id_questao::integer into v_questao
    from public.questoes
    where id_questao <= 2147483647
    order by id_questao
    limit 1;

    if v_questao is null then
        raise exception 'O teste precisa de pelo menos uma questão cadastrada';
    end if;

    begin
        insert into public.historico_respostas
            (id_usuario, id_questao, is_correct, tempo_resposta_ms)
        values
            ('teste_tempo_resposta', v_questao, true, 0);
        assert false, 'CHECK deveria rejeitar tempo_resposta_ms = 0';
    exception when check_violation then
        -- esperado
    end;

    begin
        insert into public.historico_respostas
            (id_usuario, id_questao, is_correct, tempo_resposta_ms)
        values
            ('teste_tempo_resposta', v_questao, true, 86400001);
        assert false, 'CHECK deveria rejeitar tempo acima de 24 h';
    exception when check_violation then
        -- esperado
    end;

    insert into public.historico_respostas
        (id_usuario, id_questao, is_correct, tempo_resposta_ms)
    values
        ('teste_tempo_resposta', v_questao, true, 12345)
    returning id_historico into v_id;

    assert (
        select tempo_resposta_ms
        from public.historico_respostas
        where id_historico = v_id
    ) = 12345, 'O tempo de resposta não foi persistido';

    insert into public.historico_respostas
        (id_usuario, id_questao, is_correct, tempo_resposta_ms)
    values
        ('teste_tempo_resposta', v_questao, false, null)
    returning id_historico into v_id;

    assert (
        select tempo_resposta_ms
        from public.historico_respostas
        where id_historico = v_id
    ) is null, 'tempo_resposta_ms deveria aceitar NULL';
end $$;

-- ----------------------------------------------------------------------------
-- 3. Cleanup (rollback automático da transação)
-- ----------------------------------------------------------------------------
rollback;

-- Fim dos testes
select 'Todos os testes passaram' as resultado;
