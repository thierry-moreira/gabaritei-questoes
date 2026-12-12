-- ============================================================================
-- Histórico por caderno — índice da FK e RLS do vínculo
--
-- Corrige dois pontos da migration historico_respostas_id_caderno:
--
--   1. O índice parcial usava (id_usuario, id_caderno, id_questao). Ele é
--      ótimo para a leitura do painel, mas não cobre a FK
--      historico_respostas_id_caderno_fkey (alvo do ON DELETE CASCADE),
--      porque id_caderno não é a primeira coluna. Reordenar para
--      (id_caderno, id_usuario, id_questao) mantém a leitura do painel
--      (as duas primeiras colunas são igualdade) e cobre a FK.
--
--   2. A policy de INSERT só checava o dono de id_usuario. Um aluno
--      autenticado podia gravar uma linha apontando para o caderno de outro
--      aluno (se soubesse o UUID), mesmo que o app já validasse o vínculo.
--      A policy passa a exigir, quando id_caderno não é NULL, que o caderno
--      pertença ao mesmo id_usuario. Respostas globais (NULL) continuam
--      permitidas.
--
-- IDEMPOTENTE: pode ser reaplicada. Aplicar via MCP (apply_migration) ou SQL
-- Editor. Não inclui begin/commit (o apply_migration controla a transação).
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Índice: FK primeiro, leitura do painel em seguida
-- ----------------------------------------------------------------------------
-- DROP + CREATE é necessário porque CREATE INDEX IF NOT EXISTS não altera a
-- definição de um índice existente. Na tabela atual (centenas de linhas) o
-- rebuild é imediato; em tabela grande, usar CREATE INDEX CONCURRENTLY fora
-- da transação do apply_migration.
drop index if exists public.historico_respostas_caderno_idx;

create index if not exists historico_respostas_caderno_idx
    on public.historico_respostas (id_caderno, id_usuario, id_questao)
    where id_caderno is not null;

-- ----------------------------------------------------------------------------
-- 2. RLS: o caderno referenciado precisa ser do mesmo aluno
-- ----------------------------------------------------------------------------
-- A subquery em cadernos respeita o RLS da própria tabela (o aluno só vê os
-- cadernos dele); a comparação explícita de id_usuario mantém a regra clara
-- mesmo se a policy de cadernos mudar.
drop policy if exists anon_escreve_dados_aluno
    on public.historico_respostas;

create policy anon_escreve_dados_aluno
    on public.historico_respostas
    as permissive
    for insert
    to anon, authenticated
    with check (
        public.eh_dono_do_aluno(id_usuario)
        and (
            id_caderno is null
            or exists (
                select 1
                from public.cadernos c
                where c.id_caderno = historico_respostas.id_caderno
                  and c.id_usuario::text = historico_respostas.id_usuario
            )
        )
    );

-- ----------------------------------------------------------------------------
-- 3. Verificação final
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

    if v_leading is distinct from 'id_caderno' then
        raise exception
            'índice historico_respostas_caderno_idx não começa por id_caderno (atual: %)',
            coalesce(v_leading, 'ausente');
    end if;

    if v_pred is null then
        raise exception 'índice historico_respostas_caderno_idx deveria ser parcial';
    end if;

    if not exists (
        select 1
        from pg_policies
        where schemaname = 'public'
          and tablename = 'historico_respostas'
          and policyname = 'anon_escreve_dados_aluno'
          and cmd = 'INSERT'
          and with_check like '%cadernos%'
    ) then
        raise exception 'policy de INSERT sem checagem de caderno';
    end if;
end $$;
