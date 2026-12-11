-- ============================================================================
-- Caderno gerado por filtros — ordem, tipo e RPC transacional
--
-- Habilita a criação transacional de um caderno a partir dos filtros da tela
-- de Questões (POST /api/cadernos/gerar):
--   * alinha `caderno_questoes.id_questao` com `questoes.id_questao` (bigint),
--     evitando cast de atribuição/overflow no INSERT em lote;
--   * `caderno_questoes.ordem` guarda a ordem de exibição escolhida na
--     geração (padrão por ID ou aleatória);
--   * trigger preenche `ordem` para o fluxo antigo de salvar uma questão
--     avulsa em um caderno (POST /api/cadernos/salvar), sem quebrar a rota;
--   * índice único (id_caderno, ordem) para leitura ordenada e para impedir
--     duas questões na mesma posição;
--   * RPC `public.criar_caderno_com_questoes(...)` cria o caderno e insere os
--     vínculos em uma única transação. Qualquer erro (nome inválido, pasta de
--     outro usuário, limite de 25 cadernos por pasta, nenhuma questão
--     publicada) desfaz tudo: não sobra caderno vazio nem caderno parcial.
--
-- IDEMPOTENTE: pode ser reaplicada. Aplicar via MCP (apply_migration) ou SQL
-- Editor. NÃO é aplicada automaticamente pelo deploy do app. Enquanto ela não
-- estiver aplicada, a rota /api/cadernos/gerar responde 503 com instrução.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Tipos e ordem de exibição
-- ----------------------------------------------------------------------------

-- 1.1 `questoes.id_questao` é bigint, mas `caderno_questoes.id_questao` nasceu
-- integer. Alinha os tipos para que a RPC receba bigint[] sem cast de
-- atribuição e para que IDs grandes não quebrem o fluxo de salvar.
do $$
begin
    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'caderno_questoes'
          and column_name = 'id_questao'
          and data_type = 'integer'
    ) then
        alter table public.caderno_questoes
            alter column id_questao type bigint;
    end if;
end $$;

-- 1.2 Coluna de ordem
alter table public.caderno_questoes
    add column if not exists ordem integer;

-- 1.3 Backfill idempotente: só linhas nulas. Numera dentro de cada caderno e
-- posiciona depois do maior `ordem` já existente, sem colidir com valores
-- antigos se a migration for reaplicada em banco parcialmente migrado.
with pendentes as (
    select
        id_caderno,
        id_questao,
        row_number() over (
            partition by id_caderno
            order by id_questao
        ) as posicao
    from public.caderno_questoes
    where ordem is null
),
maximos as (
    select
        id_caderno,
        coalesce(max(ordem), 0) as base
    from public.caderno_questoes
    group by id_caderno
)
update public.caderno_questoes cq
set ordem = m.base + p.posicao
from pendentes p
join maximos m on m.id_caderno = p.id_caderno
where cq.id_caderno = p.id_caderno
  and cq.id_questao = p.id_questao
  and cq.ordem is null;

alter table public.caderno_questoes
    alter column ordem set not null;

-- 1.4 Constraints: criação idempotente com DO block (Postgres não aceita
-- `add constraint if not exists`).
do $$
begin
    if not exists (
        select 1
        from pg_constraint
        where conname = 'caderno_questoes_ordem_positiva'
          and conrelid = 'public.caderno_questoes'::regclass
    ) then
        alter table public.caderno_questoes
            add constraint caderno_questoes_ordem_positiva check (ordem > 0);
    end if;
end $$;

-- Índice único (com INCLUDE para leitura index-only): acelera
-- `SELECT id_questao, ordem WHERE id_caderno = ... ORDER BY ordem` e impede
-- posições duplicadas no mesmo caderno. O trigger e a RPC já mantêm a
-- unicidade; a constraint é a defesa em profundidade no banco.
do $$
begin
    if not exists (
        select 1
        from pg_constraint
        where conname = 'caderno_questoes_ordem_unica'
          and conrelid = 'public.caderno_questoes'::regclass
    ) then
        if exists (
            select 1
            from public.caderno_questoes
            group by id_caderno, ordem
            having count(*) > 1
        ) then
            raise exception
                'Existem posições duplicadas em caderno_questoes; corrija antes de aplicar a constraint de ordem única.'
                using errcode = '23505';
        end if;

        alter table public.caderno_questoes
            add constraint caderno_questoes_ordem_unica
            unique (id_caderno, ordem) include (id_questao);
    end if;
end $$;

comment on column public.caderno_questoes.ordem is
    'Posição da questão no caderno (1..N), preservada na geração por filtros.';

comment on constraint caderno_questoes_ordem_unica on public.caderno_questoes is
    'Garante uma única posição por questão dentro de cada caderno.';

-- ----------------------------------------------------------------------------
-- 2. Trigger: preenche ordem no fluxo de salvar questão avulsa
--
-- O INSERT de /api/cadernos/salvar não envia `ordem`. O trigger atribui o
-- próximo número, mantendo o comportamento antigo (a questão entra no fim).
-- Trava a linha do caderno (FOR UPDATE) para serializar INSERTs concorrentes
-- no mesmo caderno e evitar duas questões com a mesma posição.
--
-- SECURITY DEFINER é intencional: a função vive em schema privado, só é
-- chamada como trigger (não é um endpoint) e precisa enxergar a linha do
-- caderno mesmo com RLS. O search_path vazio evita sequestro de schema.
-- ----------------------------------------------------------------------------
create or replace function private.atribuir_ordem_caderno_questao()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
    v_proxima integer;
begin
    if new.ordem is not null then
        return new;
    end if;

    perform 1
    from public.cadernos
    where id_caderno = new.id_caderno
    for update;

    select coalesce(max(ordem), 0) + 1
    into v_proxima
    from public.caderno_questoes
    where id_caderno = new.id_caderno;

    new.ordem := v_proxima;
    return new;
end $$;

drop trigger if exists trg_atribuir_ordem_caderno_questao on public.caderno_questoes;
create trigger trg_atribuir_ordem_caderno_questao
before insert on public.caderno_questoes
for each row
execute function private.atribuir_ordem_caderno_questao();

-- Função de trigger não é chamável diretamente, mas revogamos EXECUTE por
-- menor privilégio (o trigger continua funcionando normalmente).
revoke all on function private.atribuir_ordem_caderno_questao()
    from public, anon, authenticated, service_role;

comment on function private.atribuir_ordem_caderno_questao is
    'Posição automática no fim do caderno para INSERTs sem ordem (rota salvar).';

-- ----------------------------------------------------------------------------
-- 3. RPC transacional: cria caderno + vínculos em uma única operação
--
-- SECURITY INVOKER: roda com o JWT do aluno, portanto RLS e triggers de limite
-- continuam valendo. `public.eh_dono_do_aluno` garante que p_id_usuario é o
-- aluno autenticado; a FK composta (id_caderno, id_usuario) e a policy de
-- caderno_questoes fecham a porta para vínculo cross-tenant.
-- ----------------------------------------------------------------------------
create or replace function public.criar_caderno_com_questoes(
    p_nome text,
    p_id_pasta uuid,
    p_id_usuario integer,
    p_ids_questao bigint[]
)
returns table (id_caderno uuid, total integer)
language plpgsql
security invoker
set search_path = ''
as $$
declare
    v_nome text;
    v_id_caderno uuid;
    v_ids bigint[];
    v_total integer;
begin
    -- Dono: p_id_usuario precisa ser o aluno do JWT atual.
    if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then
        raise exception 'Usuário não autorizado a criar caderno'
            using errcode = '42501';
    end if;

    v_nome := btrim(coalesce(p_nome, ''));
    if v_nome = '' or char_length(v_nome) > 120 then
        raise exception 'Nome do caderno inválido'
            using errcode = '22023';
    end if;

    -- A pasta, quando informada, precisa existir e pertencer ao mesmo aluno.
    if p_id_pasta is not null then
        if not exists (
            select 1
            from public.pastas p
            where p.id_pasta = p_id_pasta
              and p.id_usuario = p_id_usuario
        ) then
            raise exception 'Pasta não encontrada'
                using errcode = 'P0002';
        end if;
    end if;

    if p_ids_questao is null or cardinality(p_ids_questao) = 0 then
        raise exception 'Nenhuma questão selecionada'
            using errcode = '22023';
    end if;

    if cardinality(p_ids_questao) > 500 then
        raise exception 'Quantidade máxima de 500 questões por caderno'
            using errcode = '22023';
    end if;

    -- Deduplica preservando a ordem recebida e mantém apenas questões
    -- publicadas. Se nada sobrar, aborta antes de criar o caderno.
    with deduplicadas as (
        select
            t.id_questao,
            min(t.posicao) as posicao
        from unnest(p_ids_questao) with ordinality as t(id_questao, posicao)
        where t.id_questao is not null
        group by t.id_questao
    ),
    publicadas as (
        select d.id_questao, d.posicao
        from deduplicadas d
        join public.questoes q
          on q.id_questao = d.id_questao
         and q.status = 'publicada'
    )
    select array_agg(id_questao order by posicao)
    into v_ids
    from publicadas;

    if v_ids is null or cardinality(v_ids) = 0 then
        raise exception 'Nenhuma questão publicada encontrada'
            using errcode = '22023';
    end if;

    v_total := cardinality(v_ids);

    insert into public.cadernos (id_usuario, nome_caderno, id_pasta)
    values (p_id_usuario, v_nome, p_id_pasta)
    returning cadernos.id_caderno into v_id_caderno;

    -- INSERT em lote, com `ordem` explícita (o trigger não recalcula).
    with ordenadas as (
        select
            t.id_questao,
            row_number() over (order by t.posicao) as ordem
        from unnest(v_ids) with ordinality as t(id_questao, posicao)
    )
    insert into public.caderno_questoes (id_caderno, id_questao, id_usuario, ordem)
    select v_id_caderno, o.id_questao, p_id_usuario, o.ordem::integer
    from ordenadas o
    order by o.ordem;

    return query select v_id_caderno, v_total;
end $$;

comment on function public.criar_caderno_com_questoes(text, uuid, integer, bigint[]) is
    'Cria caderno e vínculos em uma transação. Valida dono, pasta, nome, limite de 500 e questões publicadas; preserva a ordem enviada.';

-- ----------------------------------------------------------------------------
-- 4. Permissões da RPC
-- ----------------------------------------------------------------------------
revoke all on function public.criar_caderno_com_questoes(text, uuid, integer, bigint[])
    from public, anon;
grant execute on function public.criar_caderno_com_questoes(text, uuid, integer, bigint[])
    to authenticated;
