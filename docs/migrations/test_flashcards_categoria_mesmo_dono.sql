-- Teste transacional da F-03. Requer a migration homônima já aplicada.
-- Cria dois alunos fictícios e termina com ROLLBACK; nenhum dado persiste.
begin;

with a as (
    insert into public.usuarios (username, email, auth_id)
    values (
        'f03_a_' || substr(md5(random()::text), 1, 10),
        'f03_a_' || substr(md5(random()::text), 1, 10) || '@example.invalid',
        'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'
    )
    returning id
)
select set_config('f03.a_id', id::text, true) from a;

with b as (
    insert into public.usuarios (username, email, auth_id)
    values (
        'f03_b_' || substr(md5(random()::text), 1, 10),
        'f03_b_' || substr(md5(random()::text), 1, 10) || '@example.invalid',
        'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'
    )
    returning id
)
select set_config('f03.b_id', id::text, true) from b;

with c as (
    insert into public.flashcard_categorias (id_usuario, nome_categoria)
    values (current_setting('f03.a_id'), 'F03 categoria A')
    returning id_categoria
)
select set_config('f03.categoria_a', id_categoria::text, true) from c;

with c as (
    insert into public.flashcard_categorias (id_usuario, nome_categoria)
    values (current_setting('f03.b_id'), 'F03 categoria B')
    returning id_categoria
)
select set_config('f03.categoria_b', id_categoria::text, true) from c;

-- A FK rejeita a divergência mesmo quando o chamador privilegiado não passa
-- pela RLS. Isso prova defesa independente da rota e da policy.
do $$
begin
    begin
        insert into public.flashcards (id_usuario, id_categoria, frente, verso)
        values (
            current_setting('f03.a_id'),
            current_setting('f03.categoria_b')::uuid,
            'frente',
            'verso'
        );
        assert false, 'FK aceitou categoria de outro aluno';
    exception
        when foreign_key_violation then null;
    end;
end $$;

-- Confirma a estrutura da FK composta e da UNIQUE alvo.
do $$
begin
    assert exists (
        select 1 from pg_constraint
        where conrelid = 'public.flashcards'::regclass
          and conname = 'flashcards_categoria_dono_fkey'
          and contype = 'f'
          and pg_get_constraintdef(oid) like 'FOREIGN KEY (id_categoria, id_usuario)%'
    ), 'FK composta não encontrada';
    assert exists (
        select 1 from pg_constraint
        where conrelid = 'public.flashcard_categorias'::regclass
          and conname = 'flashcard_categorias_id_dono_unico'
          and contype = 'u'
    ), 'UNIQUE composta não encontrada';
end $$;

-- Aluno A autenticado: cria na própria categoria, mas INSERT e UPDATE para a
-- categoria de B são rejeitados pela RLS ou pela FK.
select set_config(
    'request.jwt.claims',
    '{"sub":"aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa","role":"authenticated"}',
    true
);
set local role authenticated;

do $$
declare
    v_card uuid;
begin
    insert into public.flashcards (id_usuario, id_categoria, frente, verso)
    values (
        current_setting('f03.a_id'),
        current_setting('f03.categoria_a')::uuid,
        'frente própria',
        'verso próprio'
    )
    returning id_flashcard into v_card;

    begin
        insert into public.flashcards (id_usuario, id_categoria, frente, verso)
        values (
            current_setting('f03.a_id'),
            current_setting('f03.categoria_b')::uuid,
            'cross-tenant',
            'cross-tenant'
        );
        assert false, 'RLS/FK permitiu INSERT cross-tenant';
    exception
        when insufficient_privilege or foreign_key_violation then null;
    end;

    begin
        update public.flashcards
        set id_categoria = current_setting('f03.categoria_b')::uuid
        where id_flashcard = v_card;
        assert false, 'RLS/FK permitiu UPDATE cross-tenant';
    exception
        when insufficient_privilege or foreign_key_violation then null;
    end;

    assert (select count(*) from public.flashcards where id_flashcard = v_card) = 1,
        'Card da própria categoria não foi preservado';
    assert (select id_categoria from public.flashcards where id_flashcard = v_card)
        = current_setting('f03.categoria_a')::uuid,
        'UPDATE inválido alterou a categoria própria';
end $$;

reset role;
rollback;
select 'F-03 aprovada: FK, RLS, INSERT e UPDATE cross-tenant (rollback)' as resultado;
