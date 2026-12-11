-- ============================================================================
-- F-XX — Pastas para organizar cadernos
--
-- Cria a tabela `pastas`, adiciona `id_pasta` em `cadernos` e impõe:
--   * dono da pasta = dono do caderno (FK composta)
--   * limite de 50 pastas por usuário
--   * limite de 25 cadernos por pasta
--   * exclusão em cascata: pasta → cadernos → caderno_questoes
--   * RLS owner-only consistente com as demais tabelas do aluno
--
-- IDEMPOTENTE: pode ser reaplicada. Aplicar via MCP (apply_migration) ou SQL
-- Editor. Testes transacionais: docs/migrations/test_pastas_cadernos.sql.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 0. Validação prévia: falha se já houver dados incompatíveis.
--     Não apaga nem reescreve dados de aluno: a correção deve ser explícita.
-- ----------------------------------------------------------------------------
do $$
begin
    -- Tabela pastas ainda não existe na primeira execução, então ignora se não existir
    if exists (select 1 from information_schema.tables where table_schema = 'public' and table_name = 'pastas') then
        if exists (
            select 1
            from public.cadernos c
            join public.pastas p on p.id_pasta = c.id_pasta
            where c.id_usuario <> p.id_usuario
        ) then
            raise exception
                'F-XX: existem cadernos vinculados a pastas de outro usuário; corrija antes de aplicar';
        end if;
    end if;
end $$;

-- ----------------------------------------------------------------------------
-- 1. Tabela pastas
-- ----------------------------------------------------------------------------
create table if not exists public.pastas (
    id_pasta uuid primary key default gen_random_uuid(),
    id_usuario integer not null
        references public.usuarios(id) on delete cascade,
    nome_pasta text not null,
    criado_em timestamptz default now()
);

-- Índice único para ser alvo da FK composta
create unique index if not exists pastas_id_pasta_id_usuario_uidx
    on public.pastas (id_pasta, id_usuario);

-- Índice para listagem rápida das pastas do usuário
create index if not exists idx_pastas_usuario on public.pastas (id_usuario);

-- ----------------------------------------------------------------------------
-- 2. Coluna id_pasta em cadernos + FK composta
-- ----------------------------------------------------------------------------
alter table public.cadernos
    add column if not exists id_pasta uuid;

-- FK composta: garante que o caderno pertença ao mesmo dono da pasta
alter table public.cadernos
    drop constraint if exists cadernos_id_pasta_fkey;

alter table public.cadernos
    add constraint cadernos_id_pasta_fkey
    foreign key (id_pasta, id_usuario)
    references public.pastas (id_pasta, id_usuario)
    on update cascade
    on delete cascade;

-- Índice para listagem de cadernos por pasta
create index if not exists idx_cadernos_pasta on public.cadernos (id_pasta);

-- ----------------------------------------------------------------------------
-- 3. Habilitar RLS e remover grants excessivos
-- ----------------------------------------------------------------------------
alter table public.pastas enable row level security;

-- Revoga grants padrão (o projeto já faz isso em outras migrations, repetimos por segurança)
revoke all on table public.pastas from anon, authenticated;
revoke truncate on table public.pastas from anon, authenticated;

-- Grants mínimos necessários
grant select, insert, update, delete on table public.pastas to authenticated;

-- ----------------------------------------------------------------------------
-- 4. Policies RLS owner-only
-- ----------------------------------------------------------------------------
-- SELECT
drop policy if exists anon_le_dados_aluno on public.pastas;
create policy anon_le_dados_aluno on public.pastas
    for select to anon, authenticated
    using (public.eh_dono_do_aluno(id_usuario));

-- INSERT
drop policy if exists anon_escreve_dados_aluno on public.pastas;
create policy anon_escreve_dados_aluno on public.pastas
    for insert to anon, authenticated
    with check (
        public.eh_dono_do_aluno(id_usuario)
    );

-- UPDATE
drop policy if exists anon_atualiza_dados_aluno on public.pastas;
create policy anon_atualiza_dados_aluno on public.pastas
    for update to anon, authenticated
    using (
        public.eh_dono_do_aluno(id_usuario)
    )
    with check (
        public.eh_dono_do_aluno(id_usuario)
    );

-- DELETE
drop policy if exists anon_exclui_dados_aluno on public.pastas;
create policy anon_exclui_dados_aluno on public.pastas
    for delete to anon, authenticated
    using (
        public.eh_dono_do_aluno(id_usuario)
    );

-- ----------------------------------------------------------------------------
-- 5. Trigger: limite de 50 pastas por usuário
-- ----------------------------------------------------------------------------
create or replace function private.limite_pastas_por_usuario()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
    v_contagem bigint;
begin
    -- Trava a linha do usuário para serializar inserções concorrentes
    perform 1 from public.usuarios where id = new.id_usuario for share skip locked;

    -- Conta pastas do mesmo usuário
    select count(*)
    into v_contagem
    from public.pastas
    where id_usuario = new.id_usuario;

    if v_contagem >= 50 then
        raise exception 'Limite de 50 pastas por usuário atingido'
            using errcode = 'P0001';
    end if;

    return new;
end $$;

drop trigger if exists trg_limite_pastas_usuario on public.pastas;
create trigger trg_limite_pastas_usuario
before insert on public.pastas
for each row
execute function private.limite_pastas_por_usuario();

-- ----------------------------------------------------------------------------
-- 6. Trigger: limite de 25 cadernos por pasta
-- ----------------------------------------------------------------------------
create or replace function private.limite_cadernos_por_pasta()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
    v_contagem bigint;
    v_pasta_antiga uuid;
begin
    -- Só aplica limite se houver pasta (id_pasta não é null)
    if new.id_pasta is null then
        return new;
    end if;

    -- No UPDATE, pode estar mudando de pasta; precisamos saber a pasta antiga
    if tg_op = 'UPDATE' then
        v_pasta_antiga := old.id_pasta;
    end if;

    -- Trava a linha da pasta alvo para serializar inserções concorrentes
    perform 1
    from public.pastas
    where id_pasta = new.id_pasta
    for share skip locked;

    select count(*)
    into v_contagem
    from public.cadernos
    where id_pasta = new.id_pasta;

    -- No UPDATE para a mesma pasta, não conta o próprio caderno duas vezes
    if tg_op = 'UPDATE' and v_pasta_antiga = new.id_pasta then
        v_contagem := v_contagem - 1;
    end if;

    if v_contagem >= 25 then
        raise exception 'Limite de 25 cadernos por pasta atingido'
            using errcode = 'P0001';
    end if;

    return new;
end $$;

drop trigger if exists trg_limite_cadernos_pasta on public.cadernos;
create trigger trg_limite_cadernos_pasta
before insert or update of id_pasta on public.cadernos
for each row
execute function private.limite_cadernos_por_pasta();

-- ----------------------------------------------------------------------------
-- 7. Comments para documentação
-- ----------------------------------------------------------------------------
comment on table public.pastas is
    'F-XX: Pastas para organizar cadernos. Dono = id_usuario. RLS owner-only.';
comment on column public.pastas.id_pasta is 'PK da pasta';
comment on column public.pastas.id_usuario is 'Dono da pasta (FK → usuarios.id ON DELETE CASCADE)';
comment on column public.pastas.nome_pasta is 'Nome da pasta (único por usuário não exigido, mas recomendado pela UI)';
comment on column public.cadernos.id_pasta is 'FK composta → pastas(id_pasta, id_usuario) ON DELETE CASCADE';
comment on constraint cadernos_id_pasta_fkey on public.cadernos is
    'F-XX: Caderno só pode estar em pasta do mesmo dono. Excluir pasta exclui cadernos (cascata).';
comment on function private.limite_pastas_por_usuario is
    'F-XX: Impede mais de 50 pastas por usuário. Trava linha do usuário (FOR SHARE) para evitar race condition.';
comment on function private.limite_cadernos_por_pasta is
    'F-XX: Impede mais de 25 cadernos por pasta. Trava linha da pasta (FOR SHARE) para evitar race condition.';