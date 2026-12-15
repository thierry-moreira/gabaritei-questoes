-- Edital v2 — catálogo e salvamento transacional. Aplicar após a Fase 1.

create or replace function public.fn_edital_catalogo()
returns jsonb language sql stable security invoker set search_path='' as $$
  with qs as (
    select q.id_subtopico,q.id_questao from public.questoes q where q.status='publicada'
  ), subs as (
    select s.id_subtopico,s.nome_subtopico,s.id_topico,count(q.id_questao)::int total_questoes
    from public.subtopicos s left join qs q on q.id_subtopico=s.id_subtopico
    group by s.id_subtopico,s.nome_subtopico,s.id_topico
  ), tops as (
    select t.id_topico,t.id_materia,t.nome_topico,coalesce(sum(s.total_questoes),0)::int total_questoes
    from public.topicos t left join subs s on s.id_topico=t.id_topico
    group by t.id_topico,t.id_materia,t.nome_topico
  ) select jsonb_build_object(
    'materias',(select coalesce(jsonb_agg(jsonb_build_object('id_materia',m.id_materia,
      'nome_materia',m.nome_materia,'total_questoes',coalesce(x.total,0)) order by m.nome_materia),'[]'::jsonb)
      from public.materias m left join (select id_materia,sum(total_questoes) total from tops group by id_materia) x using(id_materia)),
    'topicos',(select coalesce(jsonb_agg(to_jsonb(t) order by t.nome_topico),'[]'::jsonb) from tops t),
    'subtopicos',(select coalesce(jsonb_agg(to_jsonb(s) order by s.nome_subtopico),'[]'::jsonb) from subs s)
  );
$$;

create or replace function public.fn_edital_salvar(
  p_id_usuario integer,p_id_edital integer,p_titulo text,p_estrutura jsonb,p_preferencias jsonb
) returns jsonb language plpgsql security invoker set search_path='' as $$
declare v_edital integer;v_bloco jsonb;v_materia jsonb;v_topico jsonb;
  v_id_bloco integer;v_id_materia integer;v_ordem integer:=0;v_total integer;
begin
  if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then raise exception 'Não autorizado' using errcode='42501'; end if;
  if char_length(btrim(coalesce(p_titulo,'')))<3 or char_length(btrim(p_titulo))>160 then raise exception 'Título inválido' using errcode='22023'; end if;
  if jsonb_typeof(p_estrutura->'materias')<>'array' or jsonb_array_length(p_estrutura->'materias')<1
    or jsonb_array_length(p_estrutura->'materias')>60 then raise exception 'Matérias inválidas' using errcode='22023'; end if;
  if coalesce(jsonb_array_length(p_estrutura->'blocos'),0)>30 then raise exception 'Excesso de blocos' using errcode='22023'; end if;
  select coalesce(sum(jsonb_array_length(m->'topicos')),0) into v_total from jsonb_array_elements(p_estrutura->'materias') m;
  if v_total<1 or v_total>400 then raise exception 'Quantidade de tópicos inválida' using errcode='22023'; end if;
  if p_id_edital is not null and not exists(select 1 from public.editais_ciclo e where e.id_edital=p_id_edital and e.id_usuario=p_id_usuario) then
    raise exception 'Edital não encontrado' using errcode='P0002';
  end if;
  for v_materia in select value from jsonb_array_elements(p_estrutura->'materias') loop
    if not exists(select 1 from public.materias m where m.id_materia=(v_materia->>'id_materia')::int) then raise exception 'Matéria inexistente' using errcode='22023'; end if;
    if jsonb_typeof(v_materia->'topicos')<>'array' or jsonb_array_length(v_materia->'topicos')<1 then raise exception 'Tópicos ausentes' using errcode='22023'; end if;
    if (v_materia->>'qtd_questoes') is not null and (v_materia->>'qtd_questoes')::numeric<=0 then raise exception 'Quantidade inválida' using errcode='22023'; end if;
    if (v_materia->>'pontos_por_questao') is not null and (v_materia->>'pontos_por_questao')::numeric<=0 then raise exception 'Pontos inválidos' using errcode='22023'; end if;
    if (v_materia->>'peso_manual') is not null and (v_materia->>'peso_manual')::numeric<=0 then raise exception 'Peso inválido' using errcode='22023'; end if;
    for v_topico in select value from jsonb_array_elements(v_materia->'topicos') loop
      if not exists(select 1 from public.topicos t where t.id_topico=(v_topico->>'id_topico')::int
        and t.id_materia=(v_materia->>'id_materia')::int) then raise exception 'Tópico fora da matéria' using errcode='22023'; end if;
      if (v_topico->>'peso_manual') is not null and (v_topico->>'peso_manual')::numeric<=0 then raise exception 'Peso inválido' using errcode='22023'; end if;
    end loop;
  end loop;
  if exists(select 1 from (select (m->>'id_materia') id from jsonb_array_elements(p_estrutura->'materias') m group by 1 having count(*)>1) d) then
    raise exception 'Matéria duplicada' using errcode='22023';
  end if;

  if exists(select 1 from jsonb_array_elements(p_estrutura->'materias') m
    cross join lateral jsonb_array_elements(m->'topicos') t
    group by m->>'id_materia',t->>'id_topico' having count(*)>1) then raise exception 'Tópico duplicado' using errcode='22023'; end if;
  for v_bloco in select value from jsonb_array_elements(coalesce(p_estrutura->'blocos','[]'::jsonb)) loop
    if char_length(btrim(coalesce(v_bloco->>'nome','')))<1 or coalesce((v_bloco->>'peso')::numeric,1)<=0
      or (v_bloco->>'nota_minima_pct') is not null and (v_bloco->>'nota_minima_pct')::numeric not between 0 and 100 then
      raise exception 'Bloco inválido' using errcode='22023';
    end if;
  end loop;
  if p_id_edital is null then
    insert into public.editais_ciclo(id_usuario,titulo,banca_alvo,orgao_alvo,cargo_alvo,data_prova,filtros,tamanho_sessao)
    values(p_id_usuario,btrim(p_titulo),nullif(p_preferencias->>'banca_alvo',''),nullif(p_preferencias->>'orgao_alvo',''),
      nullif(p_preferencias->>'cargo_alvo',''),nullif(p_preferencias->>'data_prova','')::date,
      coalesce(p_preferencias->'filtros','{}'::jsonb),coalesce((p_preferencias->>'tamanho_sessao')::int,20))
    returning id_edital into v_edital;
  else
    v_edital:=p_id_edital;
    update public.editais_ciclo set titulo=btrim(p_titulo),banca_alvo=nullif(p_preferencias->>'banca_alvo',''),
      orgao_alvo=nullif(p_preferencias->>'orgao_alvo',''),cargo_alvo=nullif(p_preferencias->>'cargo_alvo',''),
      data_prova=nullif(p_preferencias->>'data_prova','')::date,filtros=coalesce(p_preferencias->'filtros','{}'::jsonb),
      tamanho_sessao=coalesce((p_preferencias->>'tamanho_sessao')::int,20),atualizado_em=now()
    where id_edital=v_edital and id_usuario=p_id_usuario;
    delete from public.editais_topicos et using public.editais_materias em
      where et.id_edital_materia=em.id_edital_materia and em.id_edital=v_edital;
    delete from public.editais_materias where id_edital=v_edital;
    delete from public.editais_blocos where id_edital=v_edital;
  end if;
  for v_bloco in select value from jsonb_array_elements(coalesce(p_estrutura->'blocos','[]'::jsonb)) loop
    v_ordem:=v_ordem+1;
    insert into public.editais_blocos(id_edital,nome,peso,nota_minima_pct,ordem,id_usuario)
    values(v_edital,btrim(v_bloco->>'nome'),coalesce((v_bloco->>'peso')::numeric,1),
      nullif(v_bloco->>'nota_minima_pct','')::numeric,v_ordem,p_id_usuario);
  end loop;
  v_ordem:=0;
  for v_materia in select value from jsonb_array_elements(p_estrutura->'materias') loop
    v_ordem:=v_ordem+1;v_id_bloco:=null;
    if (v_materia->>'bloco_indice') is not null then
      select b.id_edital_bloco into v_id_bloco from public.editais_blocos b
      where b.id_edital=v_edital and b.ordem=(v_materia->>'bloco_indice')::int+1;
      if v_id_bloco is null then raise exception 'Bloco da matéria inexistente' using errcode='22023'; end if;
    end if;
    insert into public.editais_materias(id_edital,id_materia,id_usuario,ordem,id_edital_bloco,
      qtd_questoes,pontos_por_questao,peso_manual)
    values(v_edital,(v_materia->>'id_materia')::int,p_id_usuario,v_ordem,v_id_bloco,
      nullif(v_materia->>'qtd_questoes','')::int,coalesce((v_materia->>'pontos_por_questao')::numeric,1),
      nullif(v_materia->>'peso_manual','')::numeric) returning id_edital_materia into v_id_materia;
    insert into public.editais_topicos(id_edital_materia,id_topico,id_usuario,peso_manual)
    select v_id_materia,(t->>'id_topico')::int,p_id_usuario,nullif(t->>'peso_manual','')::numeric
    from jsonb_array_elements(v_materia->'topicos') t;
  end loop;
  return jsonb_build_object('sucesso',true,'id_edital',v_edital);
end $$;

revoke all on function public.fn_edital_catalogo() from public,anon;
revoke all on function public.fn_edital_salvar(integer,integer,text,jsonb,jsonb) from public,anon;
grant execute on function public.fn_edital_catalogo() to authenticated,service_role;
grant execute on function public.fn_edital_salvar(integer,integer,text,jsonb,jsonb) to authenticated,service_role;
