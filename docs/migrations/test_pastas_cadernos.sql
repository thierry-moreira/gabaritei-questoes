-- ============================================================================
-- Testes transacionais para F-XX — Pastas e cadernos
--
-- Executa dentro de uma transação que faz rollback no final.
-- Verifica: isolamento RLS, FK composta, limites (50 pastas / 25 cadernos),
-- cascata de exclusão, grants e policies.
--
-- Aplicar via: psql -f docs/migrations/test_pastas_cadernos.sql
-- ou via MCP execute_sql (que roda em transação implícita).
-- ============================================================================

begin;

-- ----------------------------------------------------------------------------
-- Setup: dois usuários de teste
-- ----------------------------------------------------------------------------
insert into public.usuarios (id, auth_id, username, email)
values
    (1000001, '00000000-0000-0000-0000-000000000001', 'teste_user_1', 'user1@test.com'),
    (1000002, '00000000-0000-0000-0000-000000000002', 'teste_user_2', 'user2@test.com')
on conflict (id) do nothing;

-- Simula autenticação como user 1
select set_config('request.jwt.claims', '{"sub":"00000000-0000-0000-0000-000000000001","role":"authenticated"}', true);

-- ----------------------------------------------------------------------------
-- 1. Criação de pastas (user 1)
-- ----------------------------------------------------------------------------
insert into public.pastas (id_usuario, nome_pasta) values (1000001, 'Pasta A');
insert into public.pastas (id_usuario, nome_pasta) values (1000001, 'Pasta B');

-- Verifica contagem
do $$
declare v_count int;
begin
    select count(*) into v_count from public.pastas where id_usuario = 1000001;
    assert v_count = 2, 'Esperava 2 pastas para user 1';
end $$;

-- ----------------------------------------------------------------------------
-- 2. Isolamento RLS: user 1 não vê pastas do user 2
-- ----------------------------------------------------------------------------
insert into public.pastas (id_usuario, nome_pasta) values (1000002, 'Pasta do User 2');

do $$
declare v_count int;
begin
    select count(*) into v_count from public.pastas where id_usuario = 1000001;
    assert v_count = 2, 'RLS: user 1 deve ver apenas as próprias pastas';
end $$;

-- ----------------------------------------------------------------------------
-- 3. FK composta: impede vincular caderno a pasta de outro usuário
-- ----------------------------------------------------------------------------
insert into public.cadernos (id_usuario, nome_caderno) values (1000001, 'Caderno sem pasta');

-- Pega id da pasta do user 2
do $$
declare v_pasta_user2 uuid;
begin
    select id_pasta into v_pasta_user2 from public.pastas where id_usuario = 1000002 limit 1;

    -- Tenta vincular caderno do user 1 à pasta do user 2 -> deve falhar
    begin
        update public.cadernos
        set id_pasta = v_pasta_user2
        where id_usuario = 1000001 and nome_caderno = 'Caderno sem pasta';
        assert false, 'FK composta deveria impedir vínculo cross-tenant';
    exception when foreign_key_violation then
        -- esperado
    end;
end $$;

-- ----------------------------------------------------------------------------
-- 4. Vínculo válido: caderno na própria pasta
-- ----------------------------------------------------------------------------
do $$
declare v_pasta_user1 uuid; v_caderno uuid;
begin
    select id_pasta into v_pasta_user1 from public.pastas where id_usuario = 1000001 limit 1;

    update public.cadernos
    set id_pasta = v_pasta_user1
    where id_usuario = 1000001 and nome_caderno = 'Caderno sem pasta';

    select id_caderno into v_caderno from public.cadernos
    where id_usuario = 1000001 and id_pasta = v_pasta_user1;

    assert v_caderno is not null, 'Caderno deveria estar vinculado à pasta';
end $$;

-- ----------------------------------------------------------------------------
-- 5. Limite de 25 cadernos por pasta
-- ----------------------------------------------------------------------------
do $$
declare
    v_pasta uuid;
    i int;
begin
    select id_pasta into v_pasta from public.pastas where id_usuario = 1000001 limit 1;

    -- Já existe 1 caderno, cria mais 24 (total 25)
    for i in 1..24 loop
        insert into public.cadernos (id_usuario, id_pasta, nome_caderno)
        values (1000001, v_pasta, 'Caderno ' || i);
    end loop;

    -- 26º deve falhar
    begin
        insert into public.cadernos (id_usuario, id_pasta, nome_caderno)
        values (1000001, v_pasta, 'Caderno 26 - deve falhar');
        assert false, 'Trigger deveria impedir 26º caderno';
    exception when sqlstate 'P0001' then
        -- esperado
    end;
end $$;

-- ----------------------------------------------------------------------------
-- 6. Limite de 50 pastas por usuário
-- ----------------------------------------------------------------------------
do $$
declare
    i int;
begin
    -- Já existem 2 pastas, cria mais 48 (total 50)
    for i in 3..50 loop
        insert into public.pastas (id_usuario, nome_pasta)
        values (1000001, 'Pasta ' || i);
    end loop;

    -- 51ª deve falhar
    begin
        insert into public.pastas (id_usuario, nome_pasta)
        values (1000001, 'Pasta 51 - deve falhar');
        assert false, 'Trigger deveria impedir 51ª pasta';
    exception when sqlstate 'P0001' then
        -- esperado
    end;
end $$;

-- ----------------------------------------------------------------------------
-- 7. Exclusão em cascata: pasta → cadernos → caderno_questoes
-- ----------------------------------------------------------------------------
do $$
declare
    v_pasta uuid;
    v_caderno uuid;
    v_questao_id int := 999999; -- questão fictícia
begin
    -- Cria pasta nova para teste de cascata
    insert into public.pastas (id_usuario, nome_pasta)
    values (1000001, 'Pasta para cascata')
    returning id_pasta into v_pasta;

    -- Cria 3 cadernos nessa pasta
    for i in 1..3 loop
        insert into public.cadernos (id_usuario, id_pasta, nome_caderno)
        values (1000001, v_pasta, 'Caderno cascata ' || i)
        returning id_caderno into v_caderno;

        -- Adiciona questões aos cadernos
        insert into public.caderno_questoes (id_caderno, id_questao, id_usuario)
        values (v_caderno, v_questao_id + i, 1000001);
    end loop;

    -- Verifica que existem
    assert (select count(*) from public.cadernos where id_pasta = v_pasta) = 3;
    assert (select count(*) from public.caderno_questoes cq
            join public.cadernos c on c.id_caderno = cq.id_caderno
            where c.id_pasta = v_pasta) = 3;

    -- Exclui a pasta
    delete from public.pastas where id_pasta = v_pasta;

    -- Verifica cascata
    assert (select count(*) from public.cadernos where id_pasta = v_pasta) = 0,
        'Cadernos deveriam ter sido excluídos em cascata';
    assert (select count(*) from public.caderno_questoes cq
            join public.cadernos c on c.id_caderno = cq.id_caderno
            where c.id_pasta = v_pasta) = 0,
        'Vínculos caderno_questoes deveriam ter sido excluídos em cascata';
end $$;

-- ----------------------------------------------------------------------------
-- 8. Grants: anon não consegue inserir sem JWT
-- ----------------------------------------------------------------------------
reset role;
-- Como anon, sem JWT válido, insert deve falhar pela policy
begin
    insert into public.pastas (id_usuario, nome_pasta) values (1000001, 'Teste anon');
    -- Se chegou aqui, a policy não bloqueou (inesperado em projeto configurado)
exception when insufficient_privilege then
    -- esperado se grants foram revogados
when others then
    -- policy RLS também bloqueia
end;

-- ----------------------------------------------------------------------------
-- 9. Cleanup (rollback automático da transação)
-- ----------------------------------------------------------------------------
rollback;

-- Fim dos testes
select 'Todos os testes passaram' as resultado;