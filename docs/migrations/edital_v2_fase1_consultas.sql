-- ============================================================================
-- Edital em Questões v2 — Fase 1: RPCs de leitura analítica
--
-- Todas as funções:
--   * são SECURITY INVOKER (RLS continua valendo);
--   * usam search_path vazio e nomes totalmente qualificados;
--   * validam explicitamente o dono do edital com eh_dono_do_aluno;
--   * derivam o desempenho de historico_respostas, não dos contadores legados;
--   * usam a última tentativa de cada questão (e não a soma de tentativas)
--     para "resolvidas"/"acertadas". O total de tentativas também é exposto.
--
-- Percentuais (`taxa`, `percentual_concluido`) são devolvidos em 0..100 para
-- manter o mesmo contrato visual do dashboard atual.
--
-- Aplicar depois de edital_v2_fase1_fundacao.sql.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Desempenho por edital, matéria e tópico
-- ----------------------------------------------------------------------------
create or replace function public.fn_edital_desempenho(
    p_id_usuario integer,
    p_id_edital integer
)
returns jsonb
language plpgsql
stable
security invoker
set search_path = ''
as $$
declare
    v_resultado jsonb;
begin
    if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then
        raise exception 'Usuário não autorizado a consultar o edital'
            using errcode = '42501';
    end if;

    if not exists (
        select 1
        from public.editais_ciclo e
        where e.id_edital = p_id_edital
          and e.id_usuario = p_id_usuario
    ) then
        raise exception 'Edital não encontrado'
            using errcode = 'P0002';
    end if;

    with escopo_topicos as (
        select
            et.id_edital_topico,
            et.id_topico,
            et.id_edital_materia,
            em.id_materia,
            em.ordem as materia_ordem,
            et.peso as peso_topico,
            em.peso as peso_materia,
            t.nome_topico,
            m.nome_materia
        from public.editais_topicos et
        join public.editais_materias em
          on em.id_edital_materia = et.id_edital_materia
        join public.topicos t
          on t.id_topico = et.id_topico
        join public.materias m
          on m.id_materia = em.id_materia
        where em.id_edital = p_id_edital
    ),
    escopo_materias as (
        select
            em.id_edital_materia,
            em.id_materia,
            em.ordem,
            em.peso,
            m.nome_materia,
            (select count(*) from public.editais_topicos et
              where et.id_edital_materia = em.id_edital_materia) as topicos_total,
            (select count(*) from public.editais_topicos et
              where et.id_edital_materia = em.id_edital_materia
                and et.concluido is true) as topicos_concluidos
        from public.editais_materias em
        join public.materias m
          on m.id_materia = em.id_materia
        where em.id_edital = p_id_edital
    ),
    ultimas as (
        select distinct on (h.id_questao)
            h.id_questao,
            h.is_correct,
            h.criado_em,
            h.tempo_resposta_ms
        from public.historico_respostas h
        where h.id_usuario = p_id_usuario::text
          and h.id_edital = p_id_edital
        order by h.id_questao, h.criado_em desc, h.id_historico desc
    ),
    por_questao as (
        select
            u.id_questao,
            u.is_correct,
            u.criado_em,
            u.tempo_resposta_ms,
            s.id_topico
        from ultimas u
        join public.questoes q
          on q.id_questao = u.id_questao
        join public.subtopicos s
          on s.id_subtopico = q.id_subtopico
    ),
    tentativas_topico as (
        select
            s.id_topico,
            count(*) as tentativas,
            avg(h.tempo_resposta_ms) filter (where h.tempo_resposta_ms is not null) as tempo_medio_ms,
            max(h.criado_em) as ultima_tentativa_em
        from public.historico_respostas h
        join public.questoes q
          on q.id_questao = h.id_questao
        join public.subtopicos s
          on s.id_subtopico = q.id_subtopico
        where h.id_usuario = p_id_usuario::text
          and h.id_edital = p_id_edital
        group by s.id_topico
    ),
    tentativas_materia as (
        select
            s.id_materia,
            count(*) as tentativas,
            avg(h.tempo_resposta_ms) filter (where h.tempo_resposta_ms is not null) as tempo_medio_ms,
            max(h.criado_em) as ultima_tentativa_em
        from public.historico_respostas h
        join public.questoes q
          on q.id_questao = h.id_questao
        join public.subtopicos s
          on s.id_subtopico = q.id_subtopico
        where h.id_usuario = p_id_usuario::text
          and h.id_edital = p_id_edital
        group by s.id_materia
    ),
    resumo_topico as (
        select
            t.id_topico,
            count(pq.id_questao) as resolvidas,
            count(pq.id_questao) filter (where pq.is_correct is true) as acertadas
        from (select distinct id_topico from escopo_topicos) t
        left join por_questao pq
          on pq.id_topico = t.id_topico
        group by t.id_topico
    ),
    banco_topico as (
        select
            t.id_topico,
            count(q.id_questao) as total_questoes
        from (select distinct id_topico from escopo_topicos) t
        left join public.subtopicos s
          on s.id_topico = t.id_topico
        left join public.questoes q
          on q.id_subtopico = s.id_subtopico
         and q.status = 'publicada'
        group by t.id_topico
    ),
    por_topico as (
        select
            et.id_edital_topico,
            et.id_topico,
            et.id_edital_materia,
            et.id_materia,
            et.materia_ordem,
            et.nome_topico,
            et.nome_materia,
            et.peso_topico,
            coalesce(rt.resolvidas, 0) as resolvidas,
            coalesce(rt.acertadas, 0) as acertadas,
            coalesce(bt.total_questoes, 0) as total_questoes,
            coalesce(tt.tentativas, 0) as tentativas,
            tt.tempo_medio_ms,
            tt.ultima_tentativa_em,
            case
                when coalesce(rt.resolvidas, 0) > 0
                then round(100.0 * coalesce(rt.acertadas, 0) / rt.resolvidas, 2)
                else 0
            end as taxa
        from escopo_topicos et
        left join resumo_topico rt
          on rt.id_topico = et.id_topico
        left join banco_topico bt
          on bt.id_topico = et.id_topico
        left join tentativas_topico tt
          on tt.id_topico = et.id_topico
    ),
    por_materia as (
        select
            em.id_edital_materia,
            em.id_materia,
            em.nome_materia,
            em.ordem,
            em.peso,
            em.topicos_total,
            em.topicos_concluidos,
            coalesce(sum(pt.resolvidas), 0) as resolvidas,
            coalesce(sum(pt.acertadas), 0) as acertadas,
            coalesce(sum(pt.total_questoes), 0) as total_questoes,
            coalesce(tm.tentativas, 0) as tentativas,
            tm.tempo_medio_ms,
            tm.ultima_tentativa_em,
            case
                when coalesce(sum(pt.resolvidas), 0) > 0
                then round(100.0 * coalesce(sum(pt.acertadas), 0) / sum(pt.resolvidas), 2)
                else 0
            end as taxa
        from escopo_materias em
        left join por_topico pt
          on pt.id_edital_materia = em.id_edital_materia
        left join tentativas_materia tm
          on tm.id_materia = em.id_materia
        group by
            em.id_edital_materia, em.id_materia, em.nome_materia, em.ordem,
            em.peso, em.topicos_total, em.topicos_concluidos,
            tm.tentativas, tm.tempo_medio_ms, tm.ultima_tentativa_em
    ),
    geral as (
        select
            (select count(*) from por_questao) as resolvidas,
            (select count(*) from por_questao where is_correct is true) as acertadas,
            (select coalesce(sum(total_questoes), 0) from banco_topico) as total_questoes,
            (select count(*)
               from public.historico_respostas h
              where h.id_usuario = p_id_usuario::text
                and h.id_edital = p_id_edital) as tentativas,
            (select avg(h.tempo_resposta_ms) filter (where h.tempo_resposta_ms is not null)
               from public.historico_respostas h
              where h.id_usuario = p_id_usuario::text
                and h.id_edital = p_id_edital) as tempo_medio_ms
    )
    select jsonb_build_object(
        'id_edital', p_id_edital,
        'geral', (
            select jsonb_build_object(
                'resolvidas', g.resolvidas,
                'acertadas', g.acertadas,
                'total_questoes', g.total_questoes,
                'tentativas', g.tentativas,
                'taxa', case
                    when g.resolvidas > 0 then round(100.0 * g.acertadas / g.resolvidas, 2)
                    else 0
                end,
                'percentual_concluido', case
                    when g.total_questoes > 0 then round(100.0 * g.resolvidas / g.total_questoes, 2)
                    else 0
                end,
                'tempo_medio_ms', round(g.tempo_medio_ms)::integer
            )
            from geral g
        ),
        'materias', coalesce((
            select jsonb_agg(
                jsonb_build_object(
                    'id_edital_materia', pm.id_edital_materia,
                    'id_materia', pm.id_materia,
                    'nome_materia', pm.nome_materia,
                    'ordem', pm.ordem,
                    'peso_manual', pm.peso,
                    'topicos_total', pm.topicos_total,
                    'topicos_concluidos', pm.topicos_concluidos,
                    'resolvidas', pm.resolvidas,
                    'acertadas', pm.acertadas,
                    'total_questoes', pm.total_questoes,
                    'tentativas', pm.tentativas,
                    'taxa', pm.taxa,
                    'tempo_medio_ms', round(pm.tempo_medio_ms)::integer,
                    'ultima_tentativa_em', pm.ultima_tentativa_em
                )
                order by pm.ordem, pm.id_edital_materia
            )
            from por_materia pm
        ), '[]'::jsonb),
        'topicos', coalesce((
            select jsonb_agg(
                jsonb_build_object(
                    'id_edital_topico', pt.id_edital_topico,
                    'id_topico', pt.id_topico,
                    'id_edital_materia', pt.id_edital_materia,
                    'id_materia', pt.id_materia,
                    'nome_topico', pt.nome_topico,
                    'nome_materia', pt.nome_materia,
                    'peso_manual', pt.peso_topico,
                    'resolvidas', pt.resolvidas,
                    'acertadas', pt.acertadas,
                    'total_questoes', pt.total_questoes,
                    'tentativas', pt.tentativas,
                    'taxa', pt.taxa,
                    'tempo_medio_ms', round(pt.tempo_medio_ms)::integer,
                    'ultima_tentativa_em', pt.ultima_tentativa_em
                )
                order by pt.taxa asc, pt.materia_ordem, pt.id_edital_topico
            )
            from por_topico pt
        ), '[]'::jsonb)
    )
    into v_resultado;

    return v_resultado;
end $$;

comment on function public.fn_edital_desempenho(integer, integer) is
    'Desempenho do edital derivado do histórico: geral, matérias e tópicos (taxas em 0..100).';

-- ----------------------------------------------------------------------------
-- 2. Desempenho por subtópico
--
-- `p_somente_com_tentativas` evita devolver centenas de subtópicos vazios no
-- dashboard; o planejamento pode pedir a lista completa.
-- ----------------------------------------------------------------------------
create or replace function public.fn_edital_desempenho_subtopicos(
    p_id_usuario integer,
    p_id_edital integer,
    p_somente_com_tentativas boolean default true
)
returns jsonb
language plpgsql
stable
security invoker
set search_path = ''
as $$
declare
    v_resultado jsonb;
begin
    if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then
        raise exception 'Usuário não autorizado a consultar o edital'
            using errcode = '42501';
    end if;

    if not exists (
        select 1
        from public.editais_ciclo e
        where e.id_edital = p_id_edital
          and e.id_usuario = p_id_usuario
    ) then
        raise exception 'Edital não encontrado'
            using errcode = 'P0002';
    end if;

    with escopo as (
        select
            s.id_subtopico,
            s.nome_subtopico,
            s.id_topico,
            t.nome_topico,
            em.id_materia,
            m.nome_materia,
            em.ordem as materia_ordem
        from public.editais_topicos et
        join public.editais_materias em
          on em.id_edital_materia = et.id_edital_materia
        join public.subtopicos s
          on s.id_topico = et.id_topico
        join public.topicos t
          on t.id_topico = et.id_topico
        join public.materias m
          on m.id_materia = em.id_materia
        where em.id_edital = p_id_edital
          and exists (
              select 1
              from public.questoes q
              where q.id_subtopico = s.id_subtopico
                and q.status = 'publicada'
          )
    ),
    ultimas as (
        select distinct on (h.id_questao)
            h.id_questao,
            h.is_correct,
            h.criado_em,
            h.tempo_resposta_ms
        from public.historico_respostas h
        where h.id_usuario = p_id_usuario::text
          and h.id_edital = p_id_edital
        order by h.id_questao, h.criado_em desc, h.id_historico desc
    ),
    questoes_subtopico as (
        select q.id_questao, q.id_subtopico
        from public.questoes q
        where q.status = 'publicada'
          and q.id_subtopico is not null
    ),
    tentativas as (
        select
            q.id_subtopico,
            count(*) as tentativas,
            avg(h.tempo_resposta_ms) filter (where h.tempo_resposta_ms is not null) as tempo_medio_ms,
            max(h.criado_em) as ultima_tentativa_em
        from public.historico_respostas h
        join public.questoes q
          on q.id_questao = h.id_questao
        where h.id_usuario = p_id_usuario::text
          and h.id_edital = p_id_edital
          and q.id_subtopico is not null
        group by q.id_subtopico
    ),
    por_subtopico as (
        select
            e.id_subtopico,
            e.nome_subtopico,
            e.id_topico,
            e.nome_topico,
            e.id_materia,
            e.nome_materia,
            e.materia_ordem,
            count(u.id_questao) as resolvidas,
            count(u.id_questao) filter (where u.is_correct is true) as acertadas,
            coalesce(t.tentativas, 0) as tentativas,
            t.tempo_medio_ms,
            t.ultima_tentativa_em,
            case
                when count(u.id_questao) > 0
                then round(100.0 * count(u.id_questao) filter (where u.is_correct is true)
                           / count(u.id_questao), 2)
                else 0
            end as taxa
        from escopo e
        left join questoes_subtopico qs
          on qs.id_subtopico = e.id_subtopico
        left join ultimas u
          on u.id_questao = qs.id_questao
        left join tentativas t
          on t.id_subtopico = e.id_subtopico
        group by
            e.id_subtopico, e.nome_subtopico, e.id_topico, e.nome_topico,
            e.id_materia, e.nome_materia, e.materia_ordem,
            t.tentativas, t.tempo_medio_ms, t.ultima_tentativa_em
    )
    select jsonb_build_object(
        'total', count(*),
        'subtopicos', coalesce(jsonb_agg(
            jsonb_build_object(
                'id_subtopico', ps.id_subtopico,
                'nome_subtopico', ps.nome_subtopico,
                'id_topico', ps.id_topico,
                'nome_topico', ps.nome_topico,
                'id_materia', ps.id_materia,
                'nome_materia', ps.nome_materia,
                'resolvidas', ps.resolvidas,
                'acertadas', ps.acertadas,
                'tentativas', ps.tentativas,
                'taxa', ps.taxa,
                'tempo_medio_ms', round(ps.tempo_medio_ms)::integer,
                'ultima_tentativa_em', ps.ultima_tentativa_em
            )
            order by ps.taxa asc, ps.materia_ordem, ps.nome_subtopico
        ), '[]'::jsonb)
    )
    into v_resultado
    from por_subtopico ps
    where not coalesce(p_somente_com_tentativas, true)
       or ps.resolvidas > 0;

    return v_resultado;
end $$;

comment on function public.fn_edital_desempenho_subtopicos(integer, integer, boolean) is
    'Desempenho por subtópico no edital, ordenado do pior para o melhor.';

-- ----------------------------------------------------------------------------
-- 3. Incidência histórica no banco para os tópicos do edital
--
-- Serve para inferir pesos quando o aluno não informa um peso manual. A
-- "share" é a participação do tópico/matéria no total de questões publicadas
-- dentro do escopo do edital. Também devolve a contagem pela banca-alvo, que a
-- fase de planejamento usa como preferência suave.
-- ----------------------------------------------------------------------------
create or replace function public.fn_edital_incidencia(
    p_id_usuario integer,
    p_id_edital integer
)
returns jsonb
language plpgsql
stable
security invoker
set search_path = ''
as $$
declare
    v_resultado jsonb;
begin
    if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then
        raise exception 'Usuário não autorizado a consultar o edital'
            using errcode = '42501';
    end if;

    if not exists (
        select 1
        from public.editais_ciclo e
        where e.id_edital = p_id_edital
          and e.id_usuario = p_id_usuario
    ) then
        raise exception 'Edital não encontrado'
            using errcode = 'P0002';
    end if;

    with edital as (
        select e.id_edital, e.banca_alvo_id
        from public.editais_ciclo e
        where e.id_edital = p_id_edital
          and e.id_usuario = p_id_usuario
    ),
    escopo as (
        select
            et.id_edital_topico,
            et.id_topico,
            et.id_edital_materia,
            em.id_materia,
            em.ordem as materia_ordem,
            et.peso as peso_topico,
            em.peso as peso_materia,
            t.nome_topico,
            m.nome_materia
        from public.editais_topicos et
        join public.editais_materias em
          on em.id_edital_materia = et.id_edital_materia
        join public.topicos t
          on t.id_topico = et.id_topico
        join public.materias m
          on m.id_materia = em.id_materia
        where em.id_edital = p_id_edital
    ),
    contagem_topico as (
        select
            e.id_edital_topico,
            e.id_topico,
            e.id_edital_materia,
            e.id_materia,
            e.materia_ordem,
            e.nome_topico,
            e.nome_materia,
            e.peso_topico,
            e.peso_materia,
            count(v.id_questao) as total_questoes,
            count(v.id_questao) filter (
                where ed.banca_alvo_id is not null
                  and v.id_banca = ed.banca_alvo_id
            ) as total_banca_alvo
        from escopo e
        cross join edital ed
        left join public.view_questoes_completa v
          on v.id_topico = e.id_topico
         and v.status = 'publicada'
        group by
            e.id_edital_topico, e.id_topico, e.id_edital_materia, e.id_materia,
            e.materia_ordem, e.nome_topico, e.nome_materia,
            e.peso_topico, e.peso_materia, ed.banca_alvo_id
    ),
    total_geral as (
        select coalesce(sum(total_questoes), 0) as total
        from contagem_topico
    ),
    por_materia as (
        select
            ct.id_edital_materia,
            ct.id_materia,
            ct.nome_materia,
            ct.materia_ordem,
            ct.peso_materia,
            sum(ct.total_questoes) as total_questoes,
            sum(ct.total_banca_alvo) as total_banca_alvo
        from contagem_topico ct
        group by
            ct.id_edital_materia, ct.id_materia, ct.nome_materia,
            ct.materia_ordem, ct.peso_materia
    )
    select jsonb_build_object(
        'id_edital', p_id_edital,
        'banca_alvo_id', ed.banca_alvo_id,
        'total_questoes', tg.total,
        'materias', coalesce((
            select jsonb_agg(
                jsonb_build_object(
                    'id_edital_materia', pm.id_edital_materia,
                    'id_materia', pm.id_materia,
                    'nome_materia', pm.nome_materia,
                    'ordem', pm.materia_ordem,
                    'peso_manual', pm.peso_materia,
                    'total_questoes', pm.total_questoes,
                    'total_banca_alvo', pm.total_banca_alvo,
                    'share', case
                        when tg.total > 0 then round(100.0 * pm.total_questoes / tg.total, 2)
                        else 0
                    end
                )
                order by pm.materia_ordem, pm.id_edital_materia
            )
            from por_materia pm
        ), '[]'::jsonb),
        'topicos', coalesce((
            select jsonb_agg(
                jsonb_build_object(
                    'id_edital_topico', ct.id_edital_topico,
                    'id_topico', ct.id_topico,
                    'id_edital_materia', ct.id_edital_materia,
                    'id_materia', ct.id_materia,
                    'nome_topico', ct.nome_topico,
                    'nome_materia', ct.nome_materia,
                    'peso_manual', ct.peso_topico,
                    'total_questoes', ct.total_questoes,
                    'total_banca_alvo', ct.total_banca_alvo,
                    'share', case
                        when tg.total > 0 then round(100.0 * ct.total_questoes / tg.total, 2)
                        else 0
                    end
                )
                order by ct.materia_ordem, ct.nome_topico
            )
            from contagem_topico ct
        ), '[]'::jsonb)
    )
    into v_resultado
    from edital ed
    cross join total_geral tg;

    return v_resultado;
end $$;

comment on function public.fn_edital_incidencia(integer, integer) is
    'Incidência de questões publicadas por matéria/tópico do edital, incluindo banca-alvo.';

-- ----------------------------------------------------------------------------
-- 4. Capacidade e estado do ciclo por matéria
--
-- Devolve os insumos para o motor Python calcular as cotas. A fórmula de cota
-- (mistura de peso, desempenho e cobertura) fica em Python, onde é testável
-- com rng/agora injetados; aqui ficam apenas os números reais do banco.
-- ----------------------------------------------------------------------------
create or replace function public.fn_edital_cotas_ciclo(
    p_id_usuario integer,
    p_id_edital integer
)
returns jsonb
language plpgsql
stable
security invoker
set search_path = ''
as $$
declare
    v_resultado jsonb;
begin
    if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then
        raise exception 'Usuário não autorizado a consultar o edital'
            using errcode = '42501';
    end if;

    if not exists (
        select 1
        from public.editais_ciclo e
        where e.id_edital = p_id_edital
          and e.id_usuario = p_id_usuario
    ) then
        raise exception 'Edital não encontrado'
            using errcode = 'P0002';
    end if;

    with escopo_materias as (
        select
            em.id_edital_materia,
            em.id_materia,
            em.ordem,
            em.peso,
            m.nome_materia,
            (select count(*) from public.editais_topicos et
              where et.id_edital_materia = em.id_edital_materia) as topicos_total,
            (select count(*) from public.editais_topicos et
              where et.id_edital_materia = em.id_edital_materia
                and et.concluido is true) as topicos_concluidos
        from public.editais_materias em
        join public.materias m
          on m.id_materia = em.id_materia
        where em.id_edital = p_id_edital
    ),
    escopo_topicos as (
        select et.id_topico, et.id_edital_materia
        from public.editais_topicos et
        join public.editais_materias em
          on em.id_edital_materia = et.id_edital_materia
        where em.id_edital = p_id_edital
    ),
    banco_materia as (
        select
            et.id_edital_materia,
            count(q.id_questao) as total_questoes
        from escopo_topicos et
        left join public.subtopicos s
          on s.id_topico = et.id_topico
        left join public.questoes q
          on q.id_subtopico = s.id_subtopico
         and q.status = 'publicada'
        group by et.id_edital_materia
    ),
    ultimas as (
        select distinct on (h.id_questao)
            h.id_questao,
            h.is_correct,
            h.criado_em,
            h.tempo_resposta_ms
        from public.historico_respostas h
        where h.id_usuario = p_id_usuario::text
          and h.id_edital = p_id_edital
        order by h.id_questao, h.criado_em desc, h.id_historico desc
    ),
    por_questao as (
        select
            u.id_questao,
            u.is_correct,
            u.tempo_resposta_ms,
            et.id_edital_materia
        from ultimas u
        join public.questoes q
          on q.id_questao = u.id_questao
        join public.subtopicos s
          on s.id_subtopico = q.id_subtopico
        join escopo_topicos et
          on et.id_topico = s.id_topico
    ),
    tentativas_materia as (
        select
            et.id_edital_materia,
            count(*) as tentativas,
            avg(h.tempo_resposta_ms) filter (where h.tempo_resposta_ms is not null) as tempo_medio_ms,
            max(h.criado_em) as ultima_tentativa_em
        from public.historico_respostas h
        join public.questoes q
          on q.id_questao = h.id_questao
        join public.subtopicos s
          on s.id_subtopico = q.id_subtopico
        join escopo_topicos et
          on et.id_topico = s.id_topico
        where h.id_usuario = p_id_usuario::text
          and h.id_edital = p_id_edital
        group by et.id_edital_materia
    ),
    resumo_materia as (
        select
            em.id_edital_materia,
            em.id_materia,
            em.nome_materia,
            em.ordem,
            em.peso,
            em.topicos_total,
            em.topicos_concluidos,
            coalesce(bm.total_questoes, 0) as total_questoes,
            count(pq.id_questao) as resolvidas,
            count(pq.id_questao) filter (where pq.is_correct is true) as acertadas,
            coalesce(tm.tentativas, 0) as tentativas,
            tm.tempo_medio_ms,
            tm.ultima_tentativa_em,
            case
                when count(pq.id_questao) > 0
                then round(100.0 * count(pq.id_questao) filter (where pq.is_correct is true)
                           / count(pq.id_questao), 2)
                else 0
            end as taxa
        from escopo_materias em
        left join banco_materia bm
          on bm.id_edital_materia = em.id_edital_materia
        left join por_questao pq
          on pq.id_edital_materia = em.id_edital_materia
        left join tentativas_materia tm
          on tm.id_edital_materia = em.id_edital_materia
        group by
            em.id_edital_materia, em.id_materia, em.nome_materia, em.ordem,
            em.peso, em.topicos_total, em.topicos_concluidos,
            bm.total_questoes, tm.tentativas, tm.tempo_medio_ms,
            tm.ultima_tentativa_em
    ),
    geral as (
        select
            coalesce(sum(total_questoes), 0) as total_questoes,
            coalesce(sum(resolvidas), 0) as resolvidas,
            coalesce(sum(acertadas), 0) as acertadas
        from resumo_materia
    )
    select jsonb_build_object(
        'id_edital', p_id_edital,
        'geral', (
            select jsonb_build_object(
                'total_questoes', g.total_questoes,
                'resolvidas', g.resolvidas,
                'acertadas', g.acertadas,
                'taxa', case
                    when g.resolvidas > 0 then round(100.0 * g.acertadas / g.resolvidas, 2)
                    else 0
                end,
                'percentual_concluido', case
                    when g.total_questoes > 0 then round(100.0 * g.resolvidas / g.total_questoes, 2)
                    else 0
                end
            )
            from geral g
        ),
        'materias', coalesce((
            select jsonb_agg(
                jsonb_build_object(
                    'id_edital_materia', rm.id_edital_materia,
                    'id_materia', rm.id_materia,
                    'nome_materia', rm.nome_materia,
                    'ordem', rm.ordem,
                    'peso_manual', rm.peso,
                    'topicos_total', rm.topicos_total,
                    'topicos_concluidos', rm.topicos_concluidos,
                    'total_questoes', rm.total_questoes,
                    'resolvidas', rm.resolvidas,
                    'acertadas', rm.acertadas,
                    'taxa', rm.taxa,
                    'tentativas', rm.tentativas,
                    'tempo_medio_ms', round(rm.tempo_medio_ms)::integer,
                    'ultima_tentativa_em', rm.ultima_tentativa_em
                )
                order by rm.ordem, rm.id_edital_materia
            )
            from resumo_materia rm
        ), '[]'::jsonb)
    )
    into v_resultado;

    return v_resultado;
end $$;

comment on function public.fn_edital_cotas_ciclo(integer, integer) is
    'Insumos reais por matéria para o cálculo de cotas do ciclo no motor Python.';

-- ----------------------------------------------------------------------------
-- 5. Grants: somente usuários autenticados (e service_role) executam
-- ----------------------------------------------------------------------------
revoke all on function public.fn_edital_desempenho(integer, integer)
    from public, anon;
grant execute on function public.fn_edital_desempenho(integer, integer)
    to authenticated, service_role;

revoke all on function public.fn_edital_desempenho_subtopicos(integer, integer, boolean)
    from public, anon;
grant execute on function public.fn_edital_desempenho_subtopicos(integer, integer, boolean)
    to authenticated, service_role;

revoke all on function public.fn_edital_incidencia(integer, integer)
    from public, anon;
grant execute on function public.fn_edital_incidencia(integer, integer)
    to authenticated, service_role;

revoke all on function public.fn_edital_cotas_ciclo(integer, integer)
    from public, anon;
grant execute on function public.fn_edital_cotas_ciclo(integer, integer)
    to authenticated, service_role;
