-- ============================================================================
-- Edital em Questões v2 — Fase 3: catálogo e criação transacional
--
-- Aplicar depois de edital_v2_fase1_fundacao.sql e
-- edital_v2_fase1_consultas.sql.
--
-- O que esta migration faz:
--   1. expõe o catálogo de matérias/tópicos com a contagem de questões
--      publicadas, usado pelo assistente de cadastro;
--   2. cria o edital, as matérias, os tópicos e o progresso inicial em uma
--      única transação, validando a taxonomia e os pesos opcionais.
--
-- NADA É DESTRUTIVO: são apenas funções novas (create or replace). Nenhuma
-- tabela, coluna, dado ou policy é removida.
--
-- IDEMPOTENTE: pode ser reaplicada. Aplicar somente em ambiente de
-- desenvolvimento/teste via apply_migration, psql ou SQL Editor.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Catálogo para o assistente de cadastro
--
-- Devolve matérias e tópicos em listas planas (o serviço agrupa). A contagem
-- considera apenas questões com status 'publicada', pela hierarquia real
-- questão -> subtópico -> tópico -> matéria.
-- ----------------------------------------------------------------------------
create or replace function public.fn_edital_catalogo()
returns jsonb
language sql
stable
security invoker
set search_path = ''
as $$
    with questoes_publicadas as (
        select
            s.id_topico,
            count(*)::integer as total_questoes
        from public.questoes q
        join public.subtopicos s
          on s.id_subtopico = q.id_subtopico
        where q.status = 'publicada'
        group by s.id_topico
    ),
    topicos as (
        select
            t.id_topico,
            t.id_materia,
            t.nome_topico,
            coalesce(qp.total_questoes, 0) as total_questoes
        from public.topicos t
        left join questoes_publicadas qp
          on qp.id_topico = t.id_topico
    ),
    materias as (
        select
            m.id_materia,
            m.nome_materia,
            coalesce(sum(t.total_questoes), 0)::integer as total_questoes,
            count(t.id_topico) filter (where t.total_questoes > 0)::integer
                as topicos_com_questoes
        from public.materias m
        left join topicos t
          on t.id_materia = m.id_materia
        group by m.id_materia, m.nome_materia
    )
    select jsonb_build_object(
        'materias', coalesce((
            select jsonb_agg(
                jsonb_build_object(
                    'id_materia', m.id_materia,
                    'nome_materia', m.nome_materia,
                    'total_questoes', m.total_questoes,
                    'topicos_com_questoes', m.topicos_com_questoes
                )
                order by m.nome_materia, m.id_materia
            )
            from materias m
        ), '[]'::jsonb),
        'topicos', coalesce((
            select jsonb_agg(
                jsonb_build_object(
                    'id_topico', t.id_topico,
                    'id_materia', t.id_materia,
                    'nome_topico', t.nome_topico,
                    'total_questoes', t.total_questoes
                )
                order by t.nome_topico, t.id_topico
            )
            from topicos t
        ), '[]'::jsonb)
    );
$$;

comment on function public.fn_edital_catalogo() is
    'Catálogo de matérias/tópicos com a contagem de questões publicadas para o assistente de cadastro.';

revoke all on function public.fn_edital_catalogo() from public, anon;
grant execute on function public.fn_edital_catalogo() to authenticated, service_role;

-- ----------------------------------------------------------------------------
-- 2. Criação transacional do edital
--
-- `p_estrutura` é uma lista JSON:
--   [
--     {
--       "id_materia": 1,
--       "peso_manual": 80,            -- opcional, 0..100
--       "topicos": [
--         {"id_topico": 10, "peso_manual": 50}  -- peso opcional, 0..100
--       ]
--     }
--   ]
--
-- A função valida posse, título, banca, taxonomia, duplicatas, limites e
-- pesos antes de gravar. Qualquer erro desfaz tudo (a função roda em uma
-- transação). O progresso legado é criado apontando para o primeiro tópico
-- para que a rota de estudo antiga continue funcionando até a Fase 4.
-- ----------------------------------------------------------------------------
create or replace function public.fn_edital_criar(
    p_id_usuario integer,
    p_titulo text,
    p_estrutura jsonb,
    p_banca_alvo_id bigint default null,
    p_data_prova date default null
)
returns jsonb
language plpgsql
security invoker
set search_path = ''
as $$
declare
    v_titulo text;
    v_materia jsonb;
    v_topico jsonb;
    v_id_materia integer;
    v_id_topico integer;
    v_id_edital integer;
    v_id_edital_materia integer;
    v_ordem integer := 0;
    v_total_materias integer;
    v_total_topicos integer := 0;
    v_peso numeric;
    v_primeira_materia integer;
    v_primeiro_topico integer;
begin
    if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then
        raise exception 'Usuário não autorizado a criar o edital'
            using errcode = '42501';
    end if;

    v_titulo := btrim(coalesce(p_titulo, ''));
    if char_length(v_titulo) < 3 or char_length(v_titulo) > 160 then
        raise exception 'O título do edital deve ter entre 3 e 160 caracteres'
            using errcode = '22023';
    end if;

    if p_estrutura is null or jsonb_typeof(p_estrutura) <> 'array' then
        raise exception 'A estrutura do edital deve ser uma lista'
            using errcode = '22023';
    end if;

    v_total_materias := jsonb_array_length(p_estrutura);
    if v_total_materias < 1 or v_total_materias > 60 then
        raise exception 'O edital deve ter entre 1 e 60 matérias'
            using errcode = '22023';
    end if;

    if p_banca_alvo_id is not null and not exists (
        select 1
        from public.bancas b
        where b.id_banca = p_banca_alvo_id
    ) then
        raise exception 'Banca-alvo inexistente'
            using errcode = '22023';
    end if;

    if p_data_prova is not null
       and (p_data_prova < date '2000-01-01' or p_data_prova > date '2100-12-31') then
        raise exception 'Data da prova fora do intervalo aceito'
            using errcode = '22023';
    end if;

    -- Primeira passada: valida cada matéria, cada tópico e os pesos.
    for v_materia in
        select value from jsonb_array_elements(p_estrutura)
    loop
        if jsonb_typeof(v_materia) <> 'object'
           or coalesce(v_materia ->> 'id_materia', '') !~ '^[0-9]+$' then
            raise exception 'Matéria inválida na estrutura do edital'
                using errcode = '22023';
        end if;

        v_id_materia := (v_materia ->> 'id_materia')::integer;
        if not exists (
            select 1
            from public.materias m
            where m.id_materia = v_id_materia
        ) then
            raise exception 'Matéria % inexistente', v_id_materia
                using errcode = '22023';
        end if;

        if coalesce(v_materia ->> 'peso_manual', '') <> '' then
            if (v_materia ->> 'peso_manual') !~ '^[0-9]+([.][0-9]+)?$' then
                raise exception 'Peso manual inválido na matéria %', v_id_materia
                    using errcode = '22023';
            end if;
            v_peso := (v_materia ->> 'peso_manual')::numeric;
            if v_peso < 0 or v_peso > 100 then
                raise exception 'O peso manual deve estar entre 0 e 100'
                    using errcode = '22023';
            end if;
        end if;

        if coalesce(jsonb_typeof(v_materia -> 'topicos'), '') <> 'array'
           or coalesce(jsonb_array_length(v_materia -> 'topicos'), 0) = 0 then
            raise exception 'Cada matéria precisa de ao menos um tópico'
                using errcode = '22023';
        end if;

        for v_topico in
            select value from jsonb_array_elements(v_materia -> 'topicos')
        loop
            if jsonb_typeof(v_topico) <> 'object'
               or coalesce(v_topico ->> 'id_topico', '') !~ '^[0-9]+$' then
                raise exception 'Tópico inválido na matéria %', v_id_materia
                    using errcode = '22023';
            end if;

            v_id_topico := (v_topico ->> 'id_topico')::integer;
            if not exists (
                select 1
                from public.topicos t
                where t.id_topico = v_id_topico
                  and t.id_materia = v_id_materia
            ) then
                raise exception 'Tópico % não pertence à matéria %',
                    v_id_topico, v_id_materia
                    using errcode = '22023';
            end if;

            if coalesce(v_topico ->> 'peso_manual', '') <> '' then
                if (v_topico ->> 'peso_manual') !~ '^[0-9]+([.][0-9]+)?$' then
                    raise exception 'Peso manual inválido no tópico %', v_id_topico
                        using errcode = '22023';
                end if;
                v_peso := (v_topico ->> 'peso_manual')::numeric;
                if v_peso < 0 or v_peso > 100 then
                    raise exception 'O peso manual deve estar entre 0 e 100'
                        using errcode = '22023';
                end if;
            end if;

            v_total_topicos := v_total_topicos + 1;
        end loop;
    end loop;

    if v_total_topicos > 400 then
        raise exception 'O edital deve ter no máximo 400 tópicos'
            using errcode = '22023';
    end if;

    if exists (
        select 1
        from (
            select (e ->> 'id_materia')::integer as id_materia
            from jsonb_array_elements(p_estrutura) e
            group by 1
            having count(*) > 1
        ) duplicadas
    ) then
        raise exception 'Matéria repetida no edital'
            using errcode = '22023';
    end if;

    if exists (
        select 1
        from jsonb_array_elements(p_estrutura) e
        cross join lateral jsonb_array_elements(e -> 'topicos') t
        group by (e ->> 'id_materia'), (t ->> 'id_topico')
        having count(*) > 1
    ) then
        raise exception 'Tópico repetido na mesma matéria'
            using errcode = '22023';
    end if;

    insert into public.editais_ciclo (id_usuario, titulo, banca_alvo_id, data_prova)
    values (p_id_usuario, v_titulo, p_banca_alvo_id, p_data_prova)
    returning id_edital into v_id_edital;

    for v_materia in
        select value from jsonb_array_elements(p_estrutura)
    loop
        v_ordem := v_ordem + 1;

        insert into public.editais_materias (
            id_edital, id_materia, id_usuario, ordem, peso
        )
        values (
            v_id_edital,
            (v_materia ->> 'id_materia')::integer,
            p_id_usuario,
            v_ordem,
            case
                when coalesce(v_materia ->> 'peso_manual', '') = '' then null
                else (v_materia ->> 'peso_manual')::numeric
            end
        )
        returning id_edital_materia into v_id_edital_materia;

        insert into public.editais_topicos (
            id_edital_materia, id_topico, id_usuario, peso
        )
        select
            v_id_edital_materia,
            (t ->> 'id_topico')::integer,
            p_id_usuario,
            case
                when coalesce(t ->> 'peso_manual', '') = '' then null
                else (t ->> 'peso_manual')::numeric
            end
        from jsonb_array_elements(v_materia -> 'topicos') t;
    end loop;

    select
        em.id_edital_materia,
        et.id_edital_topico
    into v_primeira_materia, v_primeiro_topico
    from public.editais_materias em
    join public.editais_topicos et
      on et.id_edital_materia = em.id_edital_materia
    where em.id_edital = v_id_edital
    order by em.ordem, et.id_edital_topico
    limit 1;

    insert into public.editais_progresso (
        id_edital,
        id_usuario,
        materia_atual_id,
        topico_atual_id,
        meta_dinamica,
        historico_topicos
    )
    values (
        v_id_edital,
        p_id_usuario,
        v_primeira_materia,
        v_primeiro_topico,
        20,
        '[]'::jsonb
    );

    return jsonb_build_object(
        'sucesso', true,
        'id_edital', v_id_edital
    );
end $$;

comment on function public.fn_edital_criar(integer, text, jsonb, bigint, date) is
    'Cria edital, matérias, tópicos e progresso inicial em uma única transação, validando taxonomia e pesos manuais.';

revoke all on function public.fn_edital_criar(integer, text, jsonb, bigint, date)
    from public, anon;
grant execute on function public.fn_edital_criar(integer, text, jsonb, bigint, date)
    to authenticated, service_role;
