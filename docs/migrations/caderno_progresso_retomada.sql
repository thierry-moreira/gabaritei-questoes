-- ============================================================================
-- Retomada automática do estudo em cadernos
--
-- Guarda em `cadernos.progresso_questao_id` a próxima questão a estudar
-- (primeira ainda não respondida na ordem de `caderno_questoes.ordem`). A rota
-- `/aluno/caderno/<id>` recalcula a posição a partir de `historico_respostas`
-- a cada abertura e redireciona para a página + âncora da questão; a rota de
-- resposta também atualiza o ponteiro.
--
-- O valor é apenas um cache de retomada (a fonte de verdade continua sendo o
-- histórico): se a questão for removida do caderno ou o aluno responder em
-- outra tela, a próxima abertura corrige o ponteiro. A FK com
-- ON DELETE SET NULL evita apontar para uma questão apagada.
--
-- IDEMPOTENTE: pode ser reaplicada. Aplicar via MCP (apply_migration) ou SQL
-- Editor. Não inclui begin/commit (o apply_migration controla a transação).
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Coluna nullable (metadata-only, sem reescrita da tabela)
-- ----------------------------------------------------------------------------
alter table public.cadernos
    add column if not exists progresso_questao_id bigint;

comment on column public.cadernos.progresso_questao_id is
    'Próxima questão a retomar no caderno (primeira não respondida na ordem). '
    'Cache recalculado a partir de historico_respostas; NULL = sem retomada.';

-- ----------------------------------------------------------------------------
-- 2. FK para questões (SET NULL ao apagar a questão)
--
-- Verifica qualquer FK existente na coluna (e não só o nome da constraint)
-- para manter a idempotência mesmo se uma tentativa anterior tiver usado outro
-- nome. A FK em si é a garantia de integridade; a pertença ao caderno é
-- validada na aplicação porque `cadernos` é o lado pai de `caderno_questoes`.
-- ----------------------------------------------------------------------------
do $$
begin
    if not exists (
        select 1
        from pg_constraint c
        join pg_attribute a
          on a.attrelid = c.conrelid
         and a.attnum = any (c.conkey)
        where c.contype = 'f'
          and c.conrelid = 'public.cadernos'::regclass
          and c.confrelid = 'public.questoes'::regclass
          and a.attname = 'progresso_questao_id'
    ) then
        alter table public.cadernos
            add constraint cadernos_progresso_questao_fkey
            foreign key (progresso_questao_id)
            references public.questoes (id_questao)
            on update cascade
            on delete set null;
    end if;
end $$;

-- ----------------------------------------------------------------------------
-- 3. Índice da FK (parcial: só linhas com retomada)
--
-- A FK não é indexada automaticamente pelo Postgres. O índice parcial cobre
-- o `ON DELETE SET NULL` e mantém o tamanho mínimo, já que a maioria dos
-- cadernos pode ficar sem ponteiro (ou com poucos cadernos por aluno).
-- ----------------------------------------------------------------------------
create index if not exists cadernos_progresso_questao_idx
    on public.cadernos (progresso_questao_id)
    where progresso_questao_id is not null;

-- ----------------------------------------------------------------------------
-- 4. Verificação final
-- ----------------------------------------------------------------------------
do $$
begin
    if not exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'cadernos'
          and column_name = 'progresso_questao_id'
          and data_type = 'bigint'
    ) then
        raise exception 'cadernos.progresso_questao_id não foi criada como bigint';
    end if;

    if not exists (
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
    ) then
        raise exception 'FK de progresso_questao_id com ON DELETE SET NULL ausente';
    end if;

    if not exists (
        select 1
        from pg_indexes
        where schemaname = 'public'
          and tablename = 'cadernos'
          and indexname = 'cadernos_progresso_questao_idx'
    ) then
        raise exception 'índice cadernos_progresso_questao_idx ausente';
    end if;
end $$;
