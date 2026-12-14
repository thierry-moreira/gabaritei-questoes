-- ============================================================================
-- Edital em Questões v2 — Fase 1: fundação de dados
--
-- Pré-requisitos reais do catálogo (verificados em 14/12/2026):
--   * editais_ciclo.id_edital é integer e id_usuario é integer;
--   * historico_respostas.id_usuario é text e id_questao é integer;
--   * questões, tópicos e subtópicos usam bigint.
--
-- O que esta migration faz:
--   1. liga cada tentativa do histórico a um edital (opcional, preservando o
--      histórico global e o histórico de cadernos);
--   2. adiciona idempotência por `request_id` e a origem da tentativa;
--   3. adiciona pesos manuais opcionais em matérias e tópicos;
--   4. adiciona estado e banca-alvo ao edital;
--   5. adiciona unicidade e índices que faltavam;
--   6. marca colunas legadas como obsoletas via COMMENT (nada é removido).
--
-- NADA É DESTRUTIVO: não há DROP de coluna, tabela, dado ou policy. As FKs
-- novas usam NOT VALID antes de VALIDATE para não bloquear a aplicação em
-- bancos com dados antigos.
--
-- IDEMPOTENTE: pode ser reaplicada. Aplicar somente em ambiente de
-- desenvolvimento/teste via apply_migration, psql ou SQL Editor. Não inclui
-- BEGIN/COMMIT quando aplicada pelo apply_migration.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Histórico de respostas: vínculo com o edital, origem e idempotência
-- ----------------------------------------------------------------------------
alter table public.historico_respostas
    add column if not exists id_edital integer;

alter table public.historico_respostas
    add column if not exists origem text;

alter table public.historico_respostas
    add column if not exists request_id uuid;

comment on column public.historico_respostas.id_edital is
    'Edital de origem da tentativa; NULL = resposta global, de caderno ou anterior à v2.';
comment on column public.historico_respostas.origem is
    'Origem lógica da tentativa (questoes, caderno, simulado, edital). NULL em dados legados.';
comment on column public.historico_respostas.request_id is
    'Chave de idempotência do cliente para impedir dupla gravação da mesma resposta.';

-- FK não destrutiva: ao excluir o edital, a tentativa continua no histórico
-- global do aluno, apenas perde o vínculo com o edital.
do $$
begin
    if not exists (
        select 1
        from pg_constraint
        where conname = 'historico_respostas_id_edital_fkey'
          and conrelid = 'public.historico_respostas'::regclass
    ) then
        alter table public.historico_respostas
            add constraint historico_respostas_id_edital_fkey
            foreign key (id_edital)
            references public.editais_ciclo (id_edital)
            on update cascade
            on delete set null
            not valid;
    end if;
end $$;

alter table public.historico_respostas
    validate constraint historico_respostas_id_edital_fkey;

-- Uma requisição idempotente por aluno. A chave é opcional para não quebrar
-- os fluxos antigos que ainda não enviam request_id.
create unique index if not exists historico_respostas_request_id_unico
    on public.historico_respostas (id_usuario, request_id)
    where request_id is not null;

-- Cobre o filtro por edital e a busca da última tentativa por questão.
create index if not exists historico_respostas_edital_idx
    on public.historico_respostas (id_usuario, id_edital, id_questao, criado_em desc)
    where id_edital is not null;

-- A tabela já tem grants de tabela para anon/authenticated; ainda assim,
-- registramos grants por coluna das colunas novas para manter o padrão de
-- privilégios explícitos usado nas migrations deste projeto.
grant select (id_edital, origem, request_id)
    on public.historico_respostas to anon, authenticated, service_role;

grant insert (id_edital, origem, request_id)
    on public.historico_respostas to authenticated, service_role;

-- ----------------------------------------------------------------------------
-- 2. Edital: estado, banca-alvo e data da prova
-- ----------------------------------------------------------------------------
alter table public.editais_ciclo
    add column if not exists status text not null default 'ativo';

alter table public.editais_ciclo
    add column if not exists banca_alvo_id bigint;

alter table public.editais_ciclo
    add column if not exists data_prova date;

alter table public.editais_ciclo
    add column if not exists atualizado_em timestamptz not null default now();

comment on column public.editais_ciclo.status is
    'Estado do edital: ativo, pausado, concluido ou arquivado.';
comment on column public.editais_ciclo.banca_alvo_id is
    'Banca-alvo opcional; usada como preferência suave (peso 2x), nunca como filtro rígido.';
comment on column public.editais_ciclo.data_prova is
    'Data da prova, quando informada; usada no planejamento de estudo.';
comment on column public.editais_ciclo.atualizado_em is
    'Última atualização do edital; mantida pelas RPCs de escrita.';

do $$
begin
    if not exists (
        select 1
        from pg_constraint
        where conname = 'editais_ciclo_status_check'
          and conrelid = 'public.editais_ciclo'::regclass
    ) then
        alter table public.editais_ciclo
            add constraint editais_ciclo_status_check
            check (status in ('ativo', 'pausado', 'concluido', 'arquivado'))
            not valid;
    end if;
end $$;

alter table public.editais_ciclo
    validate constraint editais_ciclo_status_check;

do $$
begin
    if not exists (
        select 1
        from pg_constraint
        where conname = 'editais_ciclo_banca_alvo_fkey'
          and conrelid = 'public.editais_ciclo'::regclass
    ) then
        alter table public.editais_ciclo
            add constraint editais_ciclo_banca_alvo_fkey
            foreign key (banca_alvo_id)
            references public.bancas (id_banca)
            on update cascade
            on delete set null
            not valid;
    end if;
end $$;

alter table public.editais_ciclo
    validate constraint editais_ciclo_banca_alvo_fkey;

create index if not exists editais_ciclo_usuario_status_idx
    on public.editais_ciclo (id_usuario, status);

-- ----------------------------------------------------------------------------
-- 3. Pesos manuais opcionais (a ausência significa "inferir da incidência")
-- ----------------------------------------------------------------------------
alter table public.editais_materias
    add column if not exists peso numeric(6, 3);

alter table public.editais_topicos
    add column if not exists peso numeric(6, 3);

comment on column public.editais_materias.peso is
    'Peso manual opcional da matéria; NULL = inferir da incidência histórica.';
comment on column public.editais_topicos.peso is
    'Peso manual opcional do tópico; NULL = inferir da incidência histórica.';

do $$
begin
    if not exists (
        select 1
        from pg_constraint
        where conname = 'editais_materias_peso_check'
          and conrelid = 'public.editais_materias'::regclass
    ) then
        alter table public.editais_materias
            add constraint editais_materias_peso_check
            check (peso is null or peso >= 0)
            not valid;
    end if;

    if not exists (
        select 1
        from pg_constraint
        where conname = 'editais_topicos_peso_check'
          and conrelid = 'public.editais_topicos'::regclass
    ) then
        alter table public.editais_topicos
            add constraint editais_topicos_peso_check
            check (peso is null or peso >= 0)
            not valid;
    end if;
end $$;

alter table public.editais_materias
    validate constraint editais_materias_peso_check;

alter table public.editais_topicos
    validate constraint editais_topicos_peso_check;

-- ----------------------------------------------------------------------------
-- 4. Unicidade da taxonomia do edital
--
-- A aplicação sempre evitou duplicatas, mas o banco não as impedia. As
-- verificações abaixo falham cedo (com mensagem clara) se um banco de teste já
-- tiver duplicatas; nada é apagado automaticamente.
-- ----------------------------------------------------------------------------
do $$
begin
    if not exists (
        select 1
        from pg_constraint
        where conname = 'editais_materias_edital_materia_unica'
          and conrelid = 'public.editais_materias'::regclass
    ) then
        if exists (
            select 1
            from public.editais_materias
            group by id_edital, id_materia
            having count(*) > 1
        ) then
            raise exception
                'Existem matérias duplicadas no mesmo edital; corrija antes de aplicar a constraint.';
        end if;

        alter table public.editais_materias
            add constraint editais_materias_edital_materia_unica
            unique (id_edital, id_materia);
    end if;
end $$;

do $$
begin
    if not exists (
        select 1
        from pg_constraint
        where conname = 'editais_topicos_materia_topico_unico'
          and conrelid = 'public.editais_topicos'::regclass
    ) then
        if exists (
            select 1
            from public.editais_topicos
            group by id_edital_materia, id_topico
            having count(*) > 1
        ) then
            raise exception
                'Existem tópicos duplicados na mesma matéria do edital; corrija antes de aplicar a constraint.';
        end if;

        alter table public.editais_topicos
            add constraint editais_topicos_materia_topico_unico
            unique (id_edital_materia, id_topico);
    end if;
end $$;

create index if not exists editais_materias_edital_ordem_idx
    on public.editais_materias (id_edital, ordem);

create index if not exists editais_topicos_materia_concluido_idx
    on public.editais_topicos (id_edital_materia, concluido);

-- ----------------------------------------------------------------------------
-- 5. Integridade dos ponteiros de progresso
--
-- Antes existiam apenas índices, sem FK. O ON DELETE SET NULL evita que um
-- ponteiro aponte para uma linha removida; a aplicação continua validando se
-- matéria e tópico pertencem ao mesmo edital.
-- ----------------------------------------------------------------------------
do $$
begin
    if not exists (
        select 1
        from pg_constraint
        where conname = 'editais_progresso_materia_atual_fkey'
          and conrelid = 'public.editais_progresso'::regclass
    ) then
        alter table public.editais_progresso
            add constraint editais_progresso_materia_atual_fkey
            foreign key (materia_atual_id)
            references public.editais_materias (id_edital_materia)
            on update cascade
            on delete set null
            not valid;
    end if;

    if not exists (
        select 1
        from pg_constraint
        where conname = 'editais_progresso_topico_atual_fkey'
          and conrelid = 'public.editais_progresso'::regclass
    ) then
        alter table public.editais_progresso
            add constraint editais_progresso_topico_atual_fkey
            foreign key (topico_atual_id)
            references public.editais_topicos (id_edital_topico)
            on update cascade
            on delete set null
            not valid;
    end if;
end $$;

alter table public.editais_progresso
    validate constraint editais_progresso_materia_atual_fkey;

alter table public.editais_progresso
    validate constraint editais_progresso_topico_atual_fkey;

-- ----------------------------------------------------------------------------
-- 6. Colunas legadas marcadas como obsoletas (sem remoção)
--
-- A fonte de verdade do desempenho passa a ser historico_respostas. Os
-- contadores abaixo continuam existindo para não quebrar versões antigas do
-- app, mas não devem ser usados pelo motor v2.
-- ----------------------------------------------------------------------------
comment on column public.editais_materias.qtd_questoes_por_topico is
    'OBSOLETO na v2: use a meta dinâmica e o pool de questões. Mantido por compatibilidade.';
comment on column public.editais_materias.qtd_topicos_por_vez is
    'OBSOLETO na v2: o ciclo usa cotas por matéria. Mantido por compatibilidade.';
comment on column public.editais_materias.questoes_resolvidas is
    'OBSOLETO na v2: derive de historico_respostas. Mantido por compatibilidade.';
comment on column public.editais_materias.questoes_acertadas is
    'OBSOLETO na v2: derive de historico_respostas. Mantido por compatibilidade.';
comment on column public.editais_topicos.questoes_resolvidas is
    'OBSOLETO na v2: derive de historico_respostas. Mantido por compatibilidade.';
comment on column public.editais_topicos.questoes_acertadas is
    'OBSOLETO na v2: derive de historico_respostas. Mantido por compatibilidade.';
comment on column public.editais_progresso.topicos_resolvidos_nesta_materia is
    'OBSOLETO na v2: derive de historico_respostas. Mantido por compatibilidade.';

-- ----------------------------------------------------------------------------
-- 7. Verificação final
-- ----------------------------------------------------------------------------
do $$
begin
    if not exists (
        select 1 from information_schema.columns
        where table_schema = 'public'
          and table_name = 'historico_respostas'
          and column_name = 'id_edital'
          and data_type = 'integer'
    ) then
        raise exception 'historico_respostas.id_edital não foi criada como integer';
    end if;

    if not exists (
        select 1 from information_schema.columns
        where table_schema = 'public'
          and table_name = 'historico_respostas'
          and column_name = 'request_id'
          and data_type = 'uuid'
    ) then
        raise exception 'historico_respostas.request_id não foi criada como uuid';
    end if;

    if not exists (
        select 1 from pg_indexes
        where schemaname = 'public'
          and tablename = 'historico_respostas'
          and indexname = 'historico_respostas_request_id_unico'
    ) then
        raise exception 'Índice único de idempotência ausente';
    end if;

    if not exists (
        select 1 from information_schema.columns
        where table_schema = 'public'
          and table_name = 'editais_materias'
          and column_name = 'peso'
          and data_type = 'numeric'
    ) then
        raise exception 'editais_materias.peso não foi criada como numeric';
    end if;
end $$;
