-- ============================================================================
-- Edital em Questões v2 — Fase 1: pool de questões e resposta transacional
--
-- Aplicar depois de edital_v2_fase1_fundacao.sql e
-- edital_v2_fase1_consultas.sql.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Pool de questões do edital
--
-- Devolve candidatos com os sinais que o motor Python usa para montar a sessão
-- mista (prioridade, revisão e cobertura). O motor decide a proporção 60/20/20;
-- o banco não fixa a regra.
--
-- `p_papel` opcional filtra um dos grupos. A classificação é:
--   * cobertura  -> nunca respondida no edital;
--   * revisao    -> respondida e já vencida (erro há N dias ou acerto há M dias);
--   * prioridade -> respondida e ainda não vencida.
--
-- Os três papéis são mutuamente exclusivos e, juntos, cobrem todo o pool. Isso
-- permite ao motor Python montar a sessão 60/20/20 consultando cada papel
-- separadamente, sem sobreposição.
--
-- A banca-alvo, quando existir, multiplica a prioridade por 2. Nunca exclui
-- questões de outras bancas.
-- ----------------------------------------------------------------------------
create or replace function public.fn_edital_pool(
    p_id_usuario integer,
    p_id_edital integer,
    p_limite integer default 60,
    p_papel text default null,
    p_excluir bigint[] default '{}'::bigint[],
    p_intervalo_revisao_dias integer default 3,
    p_intervalo_retencao_dias integer default 7
)
returns table (
    id_questao bigint,
    id_subtopico bigint,
    id_topico bigint,
    id_materia bigint,
    id_banca bigint,
    nome_materia text,
    nome_topico text,
    nome_subtopico text,
    tentativas integer,
    ultima_correta boolean,
    ultima_tentativa_em timestamptz,
    taxa_topico numeric,
    peso_topico numeric,
    prioridade_base numeric,
    e_cobertura boolean,
    e_revisao boolean,
    e_prioridade boolean
)
language plpgsql
stable
security invoker
set search_path = ''
as $$
declare
    v_limite integer;
    v_revisao integer;
    v_retencao integer;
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

    if p_papel is not null and p_papel not in ('cobertura', 'revisao', 'prioridade') then
        raise exception 'Papel inválido: use cobertura, revisao ou prioridade'
            using errcode = '22023';
    end if;

    v_limite := least(greatest(coalesce(p_limite, 60), 1), 200);
    v_revisao := least(greatest(coalesce(p_intervalo_revisao_dias, 3), 0), 3650);
    v_retencao := least(greatest(coalesce(p_intervalo_retencao_dias, 7), 0), 3650);

    return query
    with escopo as (
        select
            et.id_topico,
            et.id_edital_materia,
            em.id_materia,
            et.id_edital_topico,
            et.peso as peso_topico
        from public.editais_topicos et
        join public.editais_materias em
          on em.id_edital_materia = et.id_edital_materia
        where em.id_edital = p_id_edital
    ),
    edital as (
        select e.banca_alvo_id
        from public.editais_ciclo e
        where e.id_edital = p_id_edital
          and e.id_usuario = p_id_usuario
    ),
    incidencia as (
        select
            e.id_topico,
            count(v.id_questao) as total
        from escopo e
        join public.view_questoes_completa v
          on v.id_topico = e.id_topico
         and v.status = 'publicada'
        group by e.id_topico
    ),
    total_incidencia as (
        select coalesce(sum(total), 0) as total
        from incidencia
    ),
    ultimas as (
        select distinct on (h.id_questao)
            h.id_questao,
            h.is_correct,
            h.criado_em
        from public.historico_respostas h
        where h.id_usuario = p_id_usuario::text
          and h.id_edital = p_id_edital
        order by h.id_questao, h.criado_em desc, h.id_historico desc
    ),
    tentativas as (
        select
            h.id_questao,
            count(*)::integer as tentativas
        from public.historico_respostas h
        where h.id_usuario = p_id_usuario::text
          and h.id_edital = p_id_edital
        group by h.id_questao
    ),
    desempenho_topico as (
        select
            s.id_topico,
            count(*) as resolvidas,
            count(*) filter (where u.is_correct is true) as acertadas
        from ultimas u
        join public.questoes q
          on q.id_questao = u.id_questao
        join public.subtopicos s
          on s.id_subtopico = q.id_subtopico
        group by s.id_topico
    ),
    candidatos as (
        select
            v.id_questao,
            v.id_subtopico,
            v.id_topico,
            v.id_materia,
            v.id_banca,
            v.nome_materia,
            v.nome_topico,
            v.ordem_aleatoria,
            s.nome_subtopico,
            coalesce(t.tentativas, 0) as tentativas,
            u.is_correct as ultima_correta,
            u.criado_em as ultima_tentativa_em,
            case
                when coalesce(dt.resolvidas, 0) > 0
                then round(100.0 * dt.acertadas / dt.resolvidas, 2)
                else 0
            end as taxa_topico,
            coalesce(
                e.peso_topico,
                round(100.0 * coalesce(i.total, 0)
                      / nullif((select total from total_incidencia), 0), 2),
                50
            ) as peso_topico,
            (u.criado_em is null) as e_cobertura,
            (
                u.criado_em is not null
                and (
                    (u.is_correct is not true
                     and u.criado_em <= now() - make_interval(days => v_revisao))
                    or
                    (u.is_correct is true
                     and u.criado_em <= now() - make_interval(days => v_retencao))
                )
            ) as e_revisao
        from public.view_questoes_completa v
        join escopo e
          on e.id_topico = v.id_topico
        join public.subtopicos s
          on s.id_subtopico = v.id_subtopico
        left join incidencia i
          on i.id_topico = v.id_topico
        left join ultimas u
          on u.id_questao = v.id_questao
        left join tentativas t
          on t.id_questao = v.id_questao
        left join desempenho_topico dt
          on dt.id_topico = v.id_topico
        where v.status = 'publicada'
          and not (v.id_questao = any (coalesce(p_excluir, '{}'::bigint[])))
    ),
    com_prioridade as (
        select
            c.*,
            (c.tentativas > 0 and not c.e_revisao) as e_prioridade,
            round(
                (
                    c.peso_topico
                    * (1.0 + (1.0 - c.taxa_topico / 100.0))
                    * case
                        when b.banca_alvo_id is not null
                         and c.id_banca = b.banca_alvo_id
                        then 2.0
                        else 1.0
                      end
                )::numeric,
                4
            ) as prioridade_base
        from candidatos c
        cross join edital b
    )
    select
        cp.id_questao,
        cp.id_subtopico,
        cp.id_topico,
        cp.id_materia,
        cp.id_banca,
        cp.nome_materia,
        cp.nome_topico,
        cp.nome_subtopico,
        cp.tentativas,
        cp.ultima_correta,
        cp.ultima_tentativa_em,
        cp.taxa_topico,
        cp.peso_topico,
        cp.prioridade_base,
        cp.e_cobertura,
        cp.e_revisao,
        cp.e_prioridade
    from com_prioridade cp
    where p_papel is null
       or (p_papel = 'cobertura' and cp.e_cobertura)
       or (p_papel = 'revisao' and cp.e_revisao)
       or (p_papel = 'prioridade' and cp.e_prioridade)
    order by
        cp.prioridade_base desc,
        cp.ultima_tentativa_em asc nulls first,
        cp.ordem_aleatoria asc
    limit v_limite;
end $$;

comment on function public.fn_edital_pool(integer, integer, integer, text, bigint[], integer, integer) is
    'Candidatos do edital com papéis exclusivos de prioridade, revisão e cobertura; a mistura 60/20/20 fica no motor Python.';

-- ----------------------------------------------------------------------------
-- 2. Registro transacional de resposta
--
-- Grava a tentativa, valida edital/questão/alternativa e devolve o gabarito
-- comentado e o desempenho atualizado do tópico e da matéria. O request_id é
-- opcional, mas quando enviado garante idempotência mesmo com duplo clique ou
-- retry de rede.
--
-- Não atualiza os contadores legados: a leitura v2 deriva tudo do histórico.
-- Atualiza apenas `editais_ciclo.atualizado_em` na mesma transação.
-- ----------------------------------------------------------------------------
create or replace function public.fn_edital_registrar_resposta(
    p_id_usuario integer,
    p_id_edital integer,
    p_id_questao integer,
    p_id_alternativa integer,
    p_request_id uuid default null,
    p_tempo_resposta_ms integer default null
)
returns jsonb
language plpgsql
security invoker
set search_path = ''
as $$
declare
    v_correta boolean;
    v_letra_correta character(1);
    v_comentario text;
    v_id_historico uuid;
    v_duplicada boolean := false;
    v_questao_existente integer;
    v_topico bigint;
    v_materia bigint;
    v_topico_resolvidas integer := 0;
    v_topico_acertadas integer := 0;
    v_materia_resolvidas integer := 0;
    v_materia_acertadas integer := 0;
    v_taxa_topico numeric := 0;
    v_taxa_materia numeric := 0;
begin
    if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then
        raise exception 'Usuário não autorizado a responder o edital'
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

    if p_tempo_resposta_ms is not null
       and (p_tempo_resposta_ms <= 0 or p_tempo_resposta_ms > 86400000) then
        raise exception 'Tempo de resposta inválido'
            using errcode = '22023';
    end if;

    -- A questão precisa estar publicada e pertencer a algum tópico do edital.
    -- Diferente do hotfix antigo, não exigimos que seja o "tópico atual":
    -- a sessão mista v2 pode entregar qualquer tópico do edital.
    select
        s.id_topico,
        s.id_materia,
        a.is_correct
    into
        v_topico,
        v_materia,
        v_correta
    from public.questoes q
    join public.subtopicos s
      on s.id_subtopico = q.id_subtopico
    join public.alternativas_questao a
      on a.id_questao = q.id_questao
     and a.id_alternativa = p_id_alternativa
    where q.id_questao = p_id_questao
      and q.status = 'publicada'
      and exists (
          select 1
          from public.editais_topicos et
          join public.editais_materias em
            on em.id_edital_materia = et.id_edital_materia
          where em.id_edital = p_id_edital
            and et.id_topico = s.id_topico
      );

    if not found then
        raise exception 'Questão ou alternativa inválida para este edital'
            using errcode = '22023';
    end if;

    if v_correta is null then
        raise exception 'Alternativa sem gabarito cadastrado'
            using errcode = '22023';
    end if;

    select a.letra
    into v_letra_correta
    from public.alternativas_questao a
    where a.id_questao = p_id_questao
      and a.is_correct is true
    order by a.letra
    limit 1;

    if v_letra_correta is null then
        raise exception 'Questão sem gabarito cadastrado'
            using errcode = '22023';
    end if;

    select coalesce(q.comentario_gabarito, 'Sem comentário.')
    into v_comentario
    from public.questoes q
    where q.id_questao = p_id_questao;

    -- Idempotência: mesma requisição, mesmo resultado. Um request_id não pode
    -- ser reaproveitado para outra questão.
    if p_request_id is not null then
        select
            h.id_historico,
            h.is_correct,
            h.id_questao
        into
            v_id_historico,
            v_correta,
            v_questao_existente
        from public.historico_respostas h
        where h.id_usuario = p_id_usuario::text
          and h.request_id = p_request_id
        limit 1;

        if found then
            if v_questao_existente is distinct from p_id_questao then
                raise exception 'request_id já utilizado para outra questão'
                    using errcode = '22023';
            end if;
            v_duplicada := true;
        end if;
    end if;

    if not v_duplicada then
        begin
            insert into public.historico_respostas (
                id_usuario,
                id_questao,
                id_alternativa_marcada,
                is_correct,
                id_edital,
                origem,
                request_id,
                tempo_resposta_ms
            ) values (
                p_id_usuario::text,
                p_id_questao,
                p_id_alternativa,
                v_correta,
                p_id_edital,
                'edital',
                p_request_id,
                p_tempo_resposta_ms
            )
            returning id_historico into v_id_historico;
        exception
            when unique_violation then
                -- Corrida entre dois POSTs iguais: o índice único de
                -- request_id venceu; recupera a linha já gravada.
                select
                    h.id_historico,
                    h.is_correct,
                    h.id_questao
                into
                    v_id_historico,
                    v_correta,
                    v_questao_existente
                from public.historico_respostas h
                where h.id_usuario = p_id_usuario::text
                  and h.request_id = p_request_id
                limit 1;

                if not found then
                    raise;
                end if;

                if v_questao_existente is distinct from p_id_questao then
                    raise exception 'request_id já utilizado para outra questão'
                        using errcode = '22023';
                end if;

                v_duplicada := true;
        end;
    end if;

    update public.editais_ciclo
       set atualizado_em = now()
     where id_edital = p_id_edital
       and id_usuario = p_id_usuario;

    -- Estatísticas sempre a partir da última tentativa de cada questão.
    with ultimas as (
        select distinct on (h.id_questao)
            h.id_questao,
            h.is_correct
        from public.historico_respostas h
        where h.id_usuario = p_id_usuario::text
          and h.id_edital = p_id_edital
        order by h.id_questao, h.criado_em desc, h.id_historico desc
    ),
    classificadas as (
        select
            u.is_correct,
            s.id_topico,
            s.id_materia
        from ultimas u
        join public.questoes q
          on q.id_questao = u.id_questao
        join public.subtopicos s
          on s.id_subtopico = q.id_subtopico
    )
    select
        count(*) filter (where id_topico = v_topico),
        count(*) filter (where id_topico = v_topico and is_correct is true),
        count(*) filter (where id_materia = v_materia),
        count(*) filter (where id_materia = v_materia and is_correct is true)
    into
        v_topico_resolvidas,
        v_topico_acertadas,
        v_materia_resolvidas,
        v_materia_acertadas
    from classificadas;

    if v_topico_resolvidas > 0 then
        v_taxa_topico := round(100.0 * v_topico_acertadas / v_topico_resolvidas, 2);
    end if;

    if v_materia_resolvidas > 0 then
        v_taxa_materia := round(100.0 * v_materia_acertadas / v_materia_resolvidas, 2);
    end if;

    return jsonb_build_object(
        'sucesso', true,
        'duplicada', v_duplicada,
        'correta', v_correta,
        'letra_correta', v_letra_correta,
        'comentario', v_comentario,
        'id_historico', v_id_historico,
        'id_questao', p_id_questao,
        'id_topico', v_topico,
        'id_materia', v_materia,
        'desempenho_topico', jsonb_build_object(
            'resolvidas', v_topico_resolvidas,
            'acertadas', v_topico_acertadas,
            'taxa', v_taxa_topico
        ),
        'desempenho_materia', jsonb_build_object(
            'resolvidas', v_materia_resolvidas,
            'acertadas', v_materia_acertadas,
            'taxa', v_taxa_materia
        )
    );
end $$;

comment on function public.fn_edital_registrar_resposta(integer, integer, integer, integer, uuid, integer) is
    'Resposta transacional do edital com idempotência por request_id e estatísticas derivadas do histórico.';

revoke all on function public.fn_edital_pool(integer, integer, integer, text, bigint[], integer, integer)
    from public, anon;
grant execute on function public.fn_edital_pool(integer, integer, integer, text, bigint[], integer, integer)
    to authenticated, service_role;

revoke all on function public.fn_edital_registrar_resposta(integer, integer, integer, integer, uuid, integer)
    from public, anon;
grant execute on function public.fn_edital_registrar_resposta(integer, integer, integer, integer, uuid, integer)
    to authenticated, service_role;
