-- ============================================================================
-- Testes transacionais — índice da FK e RLS do vínculo por caderno
--
-- Executa dentro de uma transação que faz rollback no final.
-- Verifica:
--   * o índice parcial começa por id_caderno (cobre a FK);
--   * a policy de INSERT existe com a checagem de caderno;
--   * como usuário autenticado, grava resposta global e do próprio caderno;
--   * rejeita resposta apontando para caderno de outro aluno;
--   * a tentativa global continua permitida.
--
-- Aplicar via: psql -f docs/migrations/test_historico_respostas_caderno_fk_rls.sql
-- ou via MCP execute_sql (que roda em transação implícita).
-- ============================================================================

begin;

-- ----------------------------------------------------------------------------
-- 1. Estrutura: índice e policy
-- ----------------------------------------------------------------------------
do $$
declare
    v_leading text;
    v_pred text;
begin
    select a.attname, pg_get_expr(i.indpred, i.indrelid)
      into v_leading, v_pred
    from pg_index i
    join pg_attribute a
      on a.attrelid = i.indrelid
     and a.attnum = i.indkey[0]
    where i.indexrelid = to_regclass('public.historico_respostas_caderno_idx');

    assert v_leading = 'id_caderno',
        format('Esperava índice começando por id_caderno, obtido %s',
               coalesce(v_leading, 'NULL'));
    assert v_pred is not null,
        'O índice historico_respostas_caderno_idx deveria ser parcial';

    assert exists (
        select 1
        from pg_policies
        where schemaname = 'public'
          and tablename = 'historico_respostas'
          and policyname = 'anon_escreve_dados_aluno'
          and cmd = 'INSERT'
          and with_check like '%cadernos%'
    ), 'policy de INSERT sem checagem de caderno';
end $$;

-- ----------------------------------------------------------------------------
-- 2. Contexto: um aluno com Auth e outro dono do caderno alheio
-- ----------------------------------------------------------------------------
do $$
declare
    v_attacker_id integer;
    v_attacker_auth uuid;
    v_victim_id integer;
    v_own_caderno uuid;
    v_foreign_caderno uuid;
    v_questao integer;
begin
    select id, auth_id
      into v_attacker_id, v_attacker_auth
    from public.usuarios
    where auth_id is not null
    order by id
    limit 1;

    if v_attacker_id is null then
        raise exception 'O teste precisa de um usuário com auth_id';
    end if;

    select id
      into v_victim_id
    from public.usuarios
    where id <> v_attacker_id
    order by id
    limit 1;

    if v_victim_id is null then
        raise exception 'O teste precisa de um segundo usuário (dono do caderno alheio)';
    end if;

    select id_questao::integer
      into v_questao
    from public.questoes
    where id_questao <= 2147483647
    order by id_questao
    limit 1;

    if v_questao is null then
        raise exception 'O teste precisa de pelo menos uma questão cadastrada';
    end if;

    insert into public.cadernos (nome_caderno, id_usuario)
    values ('teste_rls_proprio', v_attacker_id)
    returning id_caderno into v_own_caderno;

    insert into public.cadernos (nome_caderno, id_usuario)
    values ('teste_rls_alheio', v_victim_id)
    returning id_caderno into v_foreign_caderno;

    perform set_config('gabaritei.test_attacker_id', v_attacker_id::text, true);
    perform set_config('gabaritei.test_attacker_auth', v_attacker_auth::text, true);
    perform set_config('gabaritei.test_own_caderno', v_own_caderno::text, true);
    perform set_config('gabaritei.test_foreign_caderno', v_foreign_caderno::text, true);
    perform set_config('gabaritei.test_questao', v_questao::text, true);
end $$;

-- ----------------------------------------------------------------------------
-- 3. Comportamento como o aluno autenticado
-- ----------------------------------------------------------------------------
select set_config(
    'request.jwt.claims',
    jsonb_build_object(
        'sub', current_setting('gabaritei.test_attacker_auth'),
        'role', 'authenticated'
    )::text,
    true
);

set local role authenticated;

do $$
declare
    v_questao integer := current_setting('gabaritei.test_questao')::integer;
    v_usuario text := current_setting('gabaritei.test_attacker_id');
    v_proprio uuid := current_setting('gabaritei.test_own_caderno')::uuid;
    v_alheio uuid := current_setting('gabaritei.test_foreign_caderno')::uuid;
    v_linhas integer;
begin
    -- Resposta global continua permitida.
    insert into public.historico_respostas
        (id_usuario, id_questao, is_correct, id_caderno)
    values
        (v_usuario, v_questao, true, null);

    get diagnostics v_linhas = row_count;
    assert v_linhas = 1, 'A resposta global deveria ter sido gravada';

    -- Resposta no próprio caderno continua permitida.
    insert into public.historico_respostas
        (id_usuario, id_questao, is_correct, id_caderno)
    values
        (v_usuario, v_questao, false, v_proprio);

    get diagnostics v_linhas = row_count;
    assert v_linhas = 1, 'A resposta no próprio caderno deveria ter sido gravada';

    -- Caderno de outro aluno deve ser rejeitado pelo RLS (42501).
    begin
        insert into public.historico_respostas
            (id_usuario, id_questao, is_correct, id_caderno)
        values
            (v_usuario, v_questao, true, v_alheio);

        raise exception 'INSERT em caderno alheio deveria falhar';
    exception
        when insufficient_privilege then
            null;
    end;
end $$;

reset role;

rollback;

select 'Todos os testes passaram' as resultado;
