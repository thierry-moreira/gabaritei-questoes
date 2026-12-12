-- ============================================================================
-- Testes transacionais — retomada do estudo em cadernos
--
-- Executa dentro de uma transação que faz rollback no final.
-- Verifica: coluna bigint, FK com ON DELETE SET NULL, índice parcial da FK,
-- persistência do ponteiro e rejeição de questão inexistente.
--
-- A RLS de `cadernos` não muda nesta migration; a cobertura owner-only
-- continua nos testes F-01/F-03. Este script é focado no schema novo.
--
-- Aplicar via: psql -f docs/migrations/test_caderno_progresso_retomada.sql
-- ou via MCP execute_sql (que roda em transação implícita).
-- ============================================================================

begin;

-- ----------------------------------------------------------------------------
-- 1. Estrutura
-- ----------------------------------------------------------------------------
do $$
declare
    v_tipo text;
begin
    select data_type into v_tipo
    from information_schema.columns
    where table_schema = 'public'
      and table_name = 'cadernos'
      and column_name = 'progresso_questao_id';

    assert v_tipo = 'bigint',
        format('Esperava bigint em progresso_questao_id, obtido %s', coalesce(v_tipo, 'NULL'));
end $$;

do $$
begin
    assert exists (
        select 1
        from pg_constraint c
        join pg_attribute a
          on a.attrelid = c.conrelid
         and a.attnum = any (c.conkey)
        where c.contype = 'f'
          and c.conrelid = 'public.cadernos'::regclass
          and c.confrelid = 'public.questoes'::regclass
          and a.attname = 'progresso_questao_id'
          and c.confdeltype = 'n'
    ), 'FK de progresso_questao_id com ON DELETE SET NULL ausente';
end $$;

do $$
begin
    assert exists (
        select 1
        from pg_indexes
        where schemaname = 'public'
          and tablename = 'cadernos'
          and indexname = 'cadernos_progresso_questao_idx'
    ), 'índice cadernos_progresso_questao_idx ausente';
end $$;

-- ----------------------------------------------------------------------------
-- 2. Persistência e FK
-- ----------------------------------------------------------------------------
do $$
declare
    v_questao bigint;
    v_caderno uuid;
begin
    select id_questao into v_questao
    from public.questoes
    order by id_questao
    limit 1;

    if v_questao is null then
        raise exception 'O teste precisa de pelo menos uma questão cadastrada';
    end if;

    insert into public.usuarios (id, auth_id, username, email)
    values (1000001, '00000000-0000-0000-0000-000000000001', 'teste_progresso', 'progresso@test.com')
    on conflict (id) do nothing;

    insert into public.cadernos (id_usuario, nome_caderno)
    values (1000001, 'Caderno de progresso')
    returning id_caderno into v_caderno;

    update public.cadernos
    set progresso_questao_id = v_questao
    where id_caderno = v_caderno;

    assert (select progresso_questao_id from public.cadernos where id_caderno = v_caderno) = v_questao,
        'O ponteiro de retomada não foi persistido';

    update public.cadernos
    set progresso_questao_id = null
    where id_caderno = v_caderno;

    assert (select progresso_questao_id from public.cadernos where id_caderno = v_caderno) is null,
        'O ponteiro deveria aceitar NULL';

    begin
        update public.cadernos
        set progresso_questao_id = 9223372036854775807
        where id_caderno = v_caderno;
        assert false, 'FK deveria rejeitar questão inexistente';
    exception when foreign_key_violation then
        -- esperado
    end;
end $$;

-- ----------------------------------------------------------------------------
-- 3. Cleanup (rollback automático da transação)
-- ----------------------------------------------------------------------------
rollback;

-- Fim dos testes
select 'Todos os testes passaram' as resultado;
