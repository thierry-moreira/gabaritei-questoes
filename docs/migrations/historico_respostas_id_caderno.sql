-- ============================================================================
-- Histórico isolado por caderno
--
-- `historico_respostas.id_caderno` identifica a origem da tentativa:
--   * NULL      -> resposta feita na página geral de questões (histórico
--                  global usado pelos badges/filtros de /aluno/questoes);
--   * UUID      -> resposta feita dentro de um caderno, usada somente pelo
--                  caderno (status, retomada e estatísticas).
--
-- O vínculo é opcional para preservar todo o histórico já existente. Cadernos
-- criados antes desta migration começam com histórico de caderno vazio, pois
-- não há como distinguir com segurança quais tentativas antigas vieram de um
-- caderno e quais vieram da página geral.
--
-- A FK com ON DELETE CASCADE remove as tentativas do caderno quando ele é
-- excluído. Respostas globais (id_caderno NULL) não são afetadas.
--
-- IDEMPOTENTE: pode ser reaplicada. Aplicar via MCP (apply_migration) ou SQL
-- Editor. Não inclui begin/commit (o apply_migration controla a transação).
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Coluna nullable
-- ----------------------------------------------------------------------------
alter table public.historico_respostas
    add column if not exists id_caderno uuid;

comment on column public.historico_respostas.id_caderno is
    'Caderno de origem da tentativa; NULL = resposta da página geral de questões.';

-- ----------------------------------------------------------------------------
-- 2. FK para o caderno, com exclusão em cascata
-- ----------------------------------------------------------------------------
do $$
begin
    if not exists (
        select 1
        from pg_constraint
        where conrelid = 'public.historico_respostas'::regclass
          and conname = 'historico_respostas_id_caderno_fkey'
    ) then
        alter table public.historico_respostas
            add constraint historico_respostas_id_caderno_fkey
            foreign key (id_caderno)
            references public.cadernos(id_caderno)
            on update cascade
            on delete cascade;
    end if;
end $$;

-- ----------------------------------------------------------------------------
-- 3. Índice para as consultas escopadas por usuário + caderno + questão
-- ----------------------------------------------------------------------------
create index if not exists historico_respostas_caderno_idx
    on public.historico_respostas (id_usuario, id_caderno, id_questao)
    where id_caderno is not null;

-- ----------------------------------------------------------------------------
-- 4. Grants por coluna (a tabela não usa GRANT de tabela inteira)
-- ----------------------------------------------------------------------------
grant select (id_caderno)
    on public.historico_respostas to anon, authenticated, service_role;

grant insert (id_caderno)
    on public.historico_respostas to authenticated, service_role;

grant update (id_caderno)
    on public.historico_respostas to authenticated, service_role;

-- ----------------------------------------------------------------------------
-- 5. Verificação final
-- ----------------------------------------------------------------------------
do $$
begin
    if not exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'historico_respostas'
          and column_name = 'id_caderno'
          and data_type = 'uuid'
    ) then
        raise exception 'historico_respostas.id_caderno não foi criada como uuid';
    end if;

    if not exists (
        select 1
        from pg_constraint
        where conrelid = 'public.historico_respostas'::regclass
          and conname = 'historico_respostas_id_caderno_fkey'
          and confdeltype = 'c'
    ) then
        raise exception 'FK de id_caderno ausente ou sem ON DELETE CASCADE';
    end if;

    if not exists (
        select 1
        from pg_indexes
        where schemaname = 'public'
          and tablename = 'historico_respostas'
          and indexname = 'historico_respostas_caderno_idx'
    ) then
        raise exception 'índice historico_respostas_caderno_idx ausente';
    end if;

    if not exists (
        select 1
        from information_schema.column_privileges
        where table_schema = 'public'
          and table_name = 'historico_respostas'
          and column_name = 'id_caderno'
          and grantee = 'authenticated'
          and privilege_type = 'INSERT'
    ) then
        raise exception 'authenticated sem INSERT em id_caderno';
    end if;
end $$;
