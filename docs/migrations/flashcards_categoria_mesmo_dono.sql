-- F-03 — Categoria e flashcard devem pertencer ao mesmo aluno.
-- Idempotente. Não inclui BEGIN/COMMIT: apply_migration controla a transação.

-- Não apaga nem reatribui dados. Uma inconsistência pré-existente interrompe a
-- migration para que os registros sejam remediatos explicitamente.
do $$
begin
    if exists (
        select 1
        from public.flashcards f
        left join public.flashcard_categorias c
            on c.id_categoria = f.id_categoria
        where f.id_categoria is not null
          and (
              c.id_categoria is null
              or c.id_usuario is distinct from f.id_usuario
          )
    ) then
        raise exception
            'flashcards_categoria_mesmo_dono: existem cards sem categoria válida ou com dono divergente; remedeie os dados antes de aplicar a constraint';
    end if;
end $$;

-- A chave primária continua sendo id_categoria. A UNIQUE composta é o alvo
-- necessário para a FK que também verifica o dono.
alter table public.flashcards
    drop constraint if exists flashcards_categoria_dono_fkey;
alter table public.flashcards
    drop constraint if exists flashcards_id_categoria_fkey;
alter table public.flashcard_categorias
    drop constraint if exists flashcard_categorias_id_dono_unico;

alter table public.flashcard_categorias
    add constraint flashcard_categorias_id_dono_unico
    unique (id_categoria, id_usuario);

alter table public.flashcards
    add constraint flashcards_categoria_dono_fkey
    foreign key (id_categoria, id_usuario)
    references public.flashcard_categorias (id_categoria, id_usuario)
    on delete cascade;

-- Cobre joins pela FK e a verificação de dono sem depender de seq scan.
create index if not exists flashcards_categoria_dono_idx
    on public.flashcards (id_categoria, id_usuario);

-- Defesa em profundidade no Data API. id_categoria é nullable no schema;
-- preserva-se esse comportamento, mas toda categoria informada deve ser do
-- mesmo dono do card. A RLS da categoria também restringe a subconsulta.
drop policy if exists anon_escreve_dados_aluno on public.flashcards;
create policy anon_escreve_dados_aluno on public.flashcards
    for insert to authenticated
    with check (
        public.eh_dono_do_aluno(id_usuario)
        and (
            id_categoria is null
            or exists (
                select 1
                from public.flashcard_categorias c
                where c.id_categoria = flashcards.id_categoria
                  and c.id_usuario = flashcards.id_usuario
            )
        )
    );

drop policy if exists anon_atualiza_dados_aluno on public.flashcards;
create policy anon_atualiza_dados_aluno on public.flashcards
    for update to authenticated
    using (
        public.eh_dono_do_aluno(id_usuario)
        and (
            id_categoria is null
            or exists (
                select 1
                from public.flashcard_categorias c
                where c.id_categoria = flashcards.id_categoria
                  and c.id_usuario = flashcards.id_usuario
            )
        )
    )
    with check (
        public.eh_dono_do_aluno(id_usuario)
        and (
            id_categoria is null
            or exists (
                select 1
                from public.flashcard_categorias c
                where c.id_categoria = flashcards.id_categoria
                  and c.id_usuario = flashcards.id_usuario
            )
        )
    );

-- Rollback manual, somente após backup e em janela controlada:
-- 1. Recriar as policies INSERT/UPDATE originais com eh_dono_do_aluno.
-- 2. Remover flashcards_categoria_dono_fkey.
-- 3. Recriar flashcards_id_categoria_fkey apenas por id_categoria.
-- 4. Remover flashcards_categoria_dono_idx e a UNIQUE composta.
