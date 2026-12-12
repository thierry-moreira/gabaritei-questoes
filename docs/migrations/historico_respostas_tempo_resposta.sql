-- ============================================================================
-- Tempo de resposta por tentativa em cadernos
--
-- `historico_respostas` passa a guardar o tempo (em milissegundos) entre a
-- questão ficar visível na página do caderno e o envio da resposta. A coluna é
-- nullable porque:
--   * respostas antigas não têm medição;
--   * a página geral de questões não mede tempo (só o caderno tem sessão de
--     estudo cronometrada);
--   * o backend ignora tempos inválidos em vez de rejeitar a resposta.
--
-- A CHECK limita a 24 h por tentativa, teto de sanidade para relógios
-- corrompidos/aba aberta por muito tempo. O backend usa o mesmo limite.
--
-- A tabela usa grants por coluna; por isso a migration concede SELECT/INSERT
-- para `authenticated` (caminho do app), SELECT para `anon` (mesma leitura já
-- liberada nas demais colunas) e SELECT/INSERT/UPDATE para `service_role`.
--
-- IDEMPOTENTE: pode ser reaplicada. Aplicar via MCP (apply_migration) ou SQL
-- Editor. Não inclui begin/commit (o apply_migration controla a transação).
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Coluna nullable (metadata-only, sem reescrita da tabela)
-- ----------------------------------------------------------------------------
alter table public.historico_respostas
    add column if not exists tempo_resposta_ms integer;

comment on column public.historico_respostas.tempo_resposta_ms is
    'Tempo medido entre a questão visível no caderno e o envio da resposta, '
    'em milissegundos. NULL = tentativa sem medição (respostas antigas ou '
    'fora do caderno).';

-- ----------------------------------------------------------------------------
-- 2. CHECK de sanidade (24 horas por tentativa)
-- ----------------------------------------------------------------------------
do $$
begin
    if not exists (
        select 1
        from pg_constraint
        where conrelid = 'public.historico_respostas'::regclass
          and conname = 'historico_respostas_tempo_resposta_check'
    ) then
        alter table public.historico_respostas
            add constraint historico_respostas_tempo_resposta_check
            check (
                tempo_resposta_ms is null
                or (tempo_resposta_ms > 0 and tempo_resposta_ms <= 86400000)
            );
    end if;
end $$;

-- ----------------------------------------------------------------------------
-- 3. Grants por coluna (a tabela não usa GRANT de tabela inteira)
-- ----------------------------------------------------------------------------
grant select (tempo_resposta_ms)
    on public.historico_respostas to anon, authenticated, service_role;

grant insert (tempo_resposta_ms)
    on public.historico_respostas to authenticated, service_role;

grant update (tempo_resposta_ms)
    on public.historico_respostas to authenticated, service_role;

-- ----------------------------------------------------------------------------
-- 4. Verificação final
-- ----------------------------------------------------------------------------
do $$
begin
    if not exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'historico_respostas'
          and column_name = 'tempo_resposta_ms'
          and data_type = 'integer'
    ) then
        raise exception 'historico_respostas.tempo_resposta_ms não foi criada como integer';
    end if;

    if not exists (
        select 1
        from pg_constraint
        where conrelid = 'public.historico_respostas'::regclass
          and conname = 'historico_respostas_tempo_resposta_check'
    ) then
        raise exception 'CHECK de tempo_resposta_ms ausente';
    end if;

    if not exists (
        select 1
        from information_schema.column_privileges
        where table_schema = 'public'
          and table_name = 'historico_respostas'
          and column_name = 'tempo_resposta_ms'
          and grantee = 'authenticated'
          and privilege_type = 'INSERT'
    ) then
        raise exception 'authenticated sem INSERT em tempo_resposta_ms';
    end if;
end $$;
