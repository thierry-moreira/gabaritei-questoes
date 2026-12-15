-- Edital v2 — consultas agregadas. Aplicar após edital_v2_fase1_fundacao.sql.

create or replace function public.fn_edital_desempenho(p_id_usuario integer,p_id_edital integer)
returns jsonb language plpgsql stable security invoker set search_path='' as $$
declare v jsonb;
begin
  if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then
    raise exception 'Não autorizado' using errcode='42501';
  end if;
  if not exists(select 1 from public.editais_ciclo e where e.id_edital=p_id_edital and e.id_usuario=p_id_usuario) then
    raise exception 'Edital não encontrado' using errcode='P0002';
  end if;
  with escopo as (
    select et.id_edital_topico,et.id_topico,et.peso_manual,
      em.id_edital_materia,em.id_materia,em.qtd_questoes,em.pontos_por_questao,
      em.peso_manual as peso_manual_materia,em.id_edital_bloco,em.ordem,
      t.nome_topico,m.nome_materia
    from public.editais_topicos et
    join public.editais_materias em on em.id_edital_materia=et.id_edital_materia
    join public.topicos t on t.id_topico=et.id_topico
    join public.materias m on m.id_materia=em.id_materia
    where em.id_edital=p_id_edital
  ), historico as (
    select e.id_edital_topico,e.id_edital_materia,h.*
    from escopo e
    join public.subtopicos s on s.id_topico=e.id_topico
    join public.questoes q on q.id_subtopico=s.id_subtopico
    join public.historico_respostas h on h.id_questao=q.id_questao and h.id_usuario=p_id_usuario::text and h.id_edital=p_id_edital
  ), metricas as (
    select id_edital_topico,count(*)::int resolvidas,
      count(*) filter(where is_correct)::int acertadas,
      coalesce(sum(power(0.5,greatest(0,extract(epoch from now()-criado_em))/86400.0/30.0)),0) resolvidas_pond,
      coalesce(sum(power(0.5,greatest(0,extract(epoch from now()-criado_em))/86400.0/30.0)) filter(where is_correct),0) acertadas_pond,
      max(criado_em) ultimo_estudo,round(avg(tempo_resposta_ms))::int tempo_medio_ms
    from historico group by id_edital_topico
  ), ultimas as (
    select distinct on(h.id_questao) h.id_questao,h.is_correct,h.criado_em,q.id_subtopico
    from public.historico_respostas h join public.questoes q on q.id_questao=h.id_questao
    where h.id_usuario=p_id_usuario::text and h.id_edital=p_id_edital order by h.id_questao,h.criado_em desc,h.id_historico desc
  ), erros as (
    select e.id_edital_topico,count(*) filter(where u.is_correct is not true)::int erros_pendentes,
      count(*) filter(where u.is_correct is not true and u.criado_em<=now()-interval '2 days')::int erradas_disponiveis,
      count(*) filter(where u.is_correct is true and u.criado_em<=now()-interval '30 days')::int acertadas_antigas_disponiveis
    from escopo e join public.subtopicos s on s.id_topico=e.id_topico
    join ultimas u on u.id_subtopico=s.id_subtopico
    group by e.id_edital_topico
  ), banco as (
    select e.id_edital_topico,count(q.id_questao)::int total_disponiveis,
      count(q.id_questao) filter(where not exists(
        select 1 from public.historico_respostas h
        where h.id_usuario=p_id_usuario::text and h.id_questao=q.id_questao and h.id_edital=p_id_edital))::int inedidas_disponiveis
    from escopo e left join public.subtopicos s on s.id_topico=e.id_topico
    left join public.questoes q on q.id_subtopico=s.id_subtopico and q.status='publicada'
    group by e.id_edital_topico
  ), topicos as (
    select e.*,coalesce(m.resolvidas,0) resolvidas,coalesce(m.acertadas,0) acertadas,
      coalesce(m.resolvidas_pond,0) resolvidas_pond,coalesce(m.acertadas_pond,0) acertadas_pond,
      m.ultimo_estudo,m.tempo_medio_ms,coalesce(x.erros_pendentes,0) erros_pendentes,
      coalesce(x.erradas_disponiveis,0) erradas_disponiveis,coalesce(x.acertadas_antigas_disponiveis,0) acertadas_antigas_disponiveis,
      coalesce(b.inedidas_disponiveis,0) inedidas_disponiveis,coalesce(b.total_disponiveis,0) total_disponiveis
    from escopo e left join metricas m using(id_edital_topico)
    left join erros x using(id_edital_topico) left join banco b using(id_edital_topico)
  )
  select jsonb_build_object(
    'edital',(select to_jsonb(e) from public.editais_ciclo e where e.id_edital=p_id_edital),
    'blocos',coalesce((select jsonb_agg(to_jsonb(b) order by b.ordem,b.id_edital_bloco)
      from public.editais_blocos b where b.id_edital=p_id_edital),'[]'::jsonb),
    'materias',coalesce((select jsonb_agg(jsonb_build_object(
      'id_edital_materia',em.id_edital_materia,'id_materia',em.id_materia,'ordem',em.ordem,
      'qtd_questoes',em.qtd_questoes,'pontos_por_questao',em.pontos_por_questao,
      'peso_manual',em.peso_manual,'id_edital_bloco',em.id_edital_bloco,'nome_materia',m.nome_materia) order by em.ordem)
      from public.editais_materias em join public.materias m on m.id_materia=em.id_materia where em.id_edital=p_id_edital),'[]'::jsonb),
    'topicos',coalesce((select jsonb_agg(to_jsonb(t) order by t.ordem,t.id_edital_topico) from topicos t),'[]'::jsonb)
  ) into v;
  return v;
end $$;

create or replace function public.fn_edital_desempenho_subtopicos(p_id_usuario integer,p_id_edital integer,p_somente_com_tentativas boolean default false)
returns jsonb language plpgsql stable security invoker set search_path='' as $$
declare v jsonb;
begin
  if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then raise exception 'Não autorizado' using errcode='42501'; end if;
  if not exists(select 1 from public.editais_ciclo e where e.id_edital=p_id_edital and e.id_usuario=p_id_usuario) then raise exception 'Edital não encontrado' using errcode='P0002'; end if;
  with escopo as (
    select distinct s.id_subtopico,s.nome_subtopico,s.id_topico,em.id_materia
    from public.editais_topicos et join public.editais_materias em on em.id_edital_materia=et.id_edital_materia
    join public.subtopicos s on s.id_topico=et.id_topico where em.id_edital=p_id_edital
  ), metricas as (
    select e.id_subtopico,e.nome_subtopico,e.id_topico,e.id_materia,count(h.id_historico)::int resolvidas,
      count(distinct q.id_questao)::int total_disponiveis,count(distinct q.id_questao) filter(where h.id_historico is not null)::int questoes_respondidas,
      count(h.id_historico) filter(where h.is_correct)::int acertadas,
      coalesce(sum(power(0.5,greatest(0,extract(epoch from now()-h.criado_em))/86400.0/30.0)),0) resolvidas_pond,
      coalesce(sum(power(0.5,greatest(0,extract(epoch from now()-h.criado_em))/86400.0/30.0)) filter(where h.is_correct),0) acertadas_pond,
      max(h.criado_em) ultimo_estudo,round(avg(h.tempo_resposta_ms))::int tempo_medio_ms
    from escopo e left join public.questoes q on q.id_subtopico=e.id_subtopico and q.status='publicada'
    left join public.historico_respostas h on h.id_questao=q.id_questao and h.id_usuario=p_id_usuario::text and h.id_edital=p_id_edital
    group by e.id_subtopico,e.nome_subtopico,e.id_topico,e.id_materia
  ) select jsonb_build_object('subtopicos',coalesce(jsonb_agg(to_jsonb(m) order by m.id_topico,m.nome_subtopico)
      filter(where not p_somente_com_tentativas or m.resolvidas>0),'[]'::jsonb)) into v from metricas m;
  return v;
end $$;

create or replace function public.fn_edital_incidencia(p_id_usuario integer,p_id_edital integer)
returns jsonb language plpgsql stable security invoker set search_path='' as $$
declare v jsonb;
begin
  if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then raise exception 'Não autorizado' using errcode='42501'; end if;
  if not exists(select 1 from public.editais_ciclo e where e.id_edital=p_id_edital and e.id_usuario=p_id_usuario) then raise exception 'Edital não encontrado' using errcode='P0002'; end if;
  with cfg as (select * from public.editais_ciclo where id_edital=p_id_edital), escopo as (
    select et.id_topico,em.id_materia from public.editais_topicos et
    join public.editais_materias em on em.id_edital_materia=et.id_edital_materia where em.id_edital=p_id_edital
  ), contagens as (
    select e.id_topico,e.id_materia,count(v.id_questao)::int n_total_topico,
      count(v.id_questao) filter(where (c.banca_alvo is null or v.nome_banca=c.banca_alvo)
        and (c.orgao_alvo is null or v.nome_orgao=c.orgao_alvo)
        and (c.cargo_alvo is null or v.nome_cargo=c.cargo_alvo))::int n_banca_alvo
    from escopo e cross join cfg c left join public.view_questoes_completa v
      on v.id_topico=e.id_topico and v.status='publicada' group by e.id_topico,e.id_materia
  ), totais as (
    select m.id_materia,count(v.id_questao) filter(where (c.banca_alvo is null or v.nome_banca=c.banca_alvo)
      and (c.orgao_alvo is null or v.nome_orgao=c.orgao_alvo) and (c.cargo_alvo is null or v.nome_cargo=c.cargo_alvo)) total_alvo,
      count(v.id_questao) total
    from (select distinct id_materia from contagens) m cross join cfg c
    left join public.view_questoes_completa v on v.id_materia=m.id_materia and v.status='publicada'
    group by m.id_materia,c.banca_alvo,c.orgao_alvo,c.cargo_alvo
  ) select jsonb_build_object('topicos',coalesce((select jsonb_agg(jsonb_build_object(
      'id_topico',c.id_topico,'id_materia',c.id_materia,'n_total_topico',c.n_total_topico,
      'n_banca_alvo',c.n_banca_alvo,'n_total_materia_alvo',coalesce(t.total_alvo,0),
      'n_total_materia',coalesce(t.total,0)) order by c.id_materia,c.id_topico)
      from contagens c left join totais t using(id_materia)),'[]'::jsonb)) into v;
  return v;
end $$;


create or replace function public.fn_edital_cotas_ciclo(p_id_usuario integer,p_id_edital integer)
returns jsonb language plpgsql stable security invoker set search_path='' as $$
declare v jsonb;
begin
  if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then raise exception 'Não autorizado' using errcode='42501'; end if;
  if not exists(select 1 from public.editais_ciclo e where e.id_edital=p_id_edital and e.id_usuario=p_id_usuario) then raise exception 'Edital não encontrado' using errcode='P0002'; end if;
  with feitas as (
    select em.id_materia,count(*)::int quantidade from public.historico_respostas h
    join public.questoes q on q.id_questao=h.id_questao join public.subtopicos s on s.id_subtopico=q.id_subtopico
    join public.editais_topicos et on et.id_topico=s.id_topico
    join public.editais_materias em on em.id_edital_materia=et.id_edital_materia and em.id_edital=p_id_edital
    join public.editais_ciclo e on e.id_edital=p_id_edital
    where h.id_usuario=p_id_usuario::text and h.id_edital=p_id_edital and h.criado_em>=e.ciclo_iniciado_em
    group by em.id_materia
  ) select jsonb_build_object('numero_ciclo',e.numero_ciclo,'ciclo_iniciado_em',e.ciclo_iniciado_em,
    'feitas',coalesce((select jsonb_agg(to_jsonb(f)) from feitas f),'[]'::jsonb)) into v
    from public.editais_ciclo e where e.id_edital=p_id_edital;
  return v;
end $$;

create or replace function public.fn_edital_evolucao(p_id_usuario integer,p_id_edital integer)
returns jsonb language plpgsql stable security invoker set search_path='' as $$
declare v jsonb;
begin
  if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then raise exception 'Não autorizado' using errcode='42501'; end if;
  if not exists(select 1 from public.editais_ciclo e where e.id_edital=p_id_edital and e.id_usuario=p_id_usuario) then raise exception 'Edital não encontrado' using errcode='P0002'; end if;
  with semanas as (
    select date_trunc('week',h.criado_em) semana,count(*)::int volume,count(*) filter(where h.is_correct)::int acertos
    from public.historico_respostas h join public.questoes q on q.id_questao=h.id_questao
    join public.subtopicos s on s.id_subtopico=q.id_subtopico join public.editais_topicos et on et.id_topico=s.id_topico
    join public.editais_materias em on em.id_edital_materia=et.id_edital_materia and em.id_edital=p_id_edital
    where h.id_usuario=p_id_usuario::text and h.id_edital=p_id_edital and h.criado_em>=now()-interval '12 weeks'
    group by date_trunc('week',h.criado_em)
  ) select jsonb_build_object('semanas',coalesce((select jsonb_agg(to_jsonb(s) order by s.semana) from semanas s),'[]'::jsonb),
    'hoje',(select count(*)::int from public.historico_respostas h join public.questoes q on q.id_questao=h.id_questao
      join public.subtopicos s on s.id_subtopico=q.id_subtopico join public.editais_topicos et on et.id_topico=s.id_topico
      join public.editais_materias em on em.id_edital_materia=et.id_edital_materia and em.id_edital=p_id_edital
      where h.id_usuario=p_id_usuario::text and h.id_edital=p_id_edital and h.criado_em>=date_trunc('day',now()))) into v;
  return v;
end $$;

revoke all on function public.fn_edital_desempenho(integer,integer) from public,anon;
revoke all on function public.fn_edital_desempenho_subtopicos(integer,integer,boolean) from public,anon;
revoke all on function public.fn_edital_incidencia(integer,integer) from public,anon;
revoke all on function public.fn_edital_cotas_ciclo(integer,integer) from public,anon;
revoke all on function public.fn_edital_evolucao(integer,integer) from public,anon;
grant execute on function public.fn_edital_desempenho(integer,integer) to authenticated,service_role;
grant execute on function public.fn_edital_desempenho_subtopicos(integer,integer,boolean) to authenticated,service_role;
grant execute on function public.fn_edital_incidencia(integer,integer) to authenticated,service_role;
grant execute on function public.fn_edital_cotas_ciclo(integer,integer) to authenticated,service_role;
grant execute on function public.fn_edital_evolucao(integer,integer) to authenticated,service_role;


create or replace function public.fn_edital_cards(p_id_usuario integer)
returns jsonb language plpgsql stable security invoker set search_path='' as $$
declare v jsonb;
begin
  if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then raise exception 'Não autorizado' using errcode='42501'; end if;
  with escopo as (
    select em.id_edital,et.id_edital_topico,et.id_topico,em.id_edital_materia,em.id_materia,em.ordem,t.nome_topico,m.nome_materia
    from public.editais_materias em join public.editais_topicos et on et.id_edital_materia=em.id_edital_materia
    join public.topicos t on t.id_topico=et.id_topico join public.materias m on m.id_materia=em.id_materia
    join public.editais_ciclo ec on ec.id_edital=em.id_edital where ec.id_usuario=p_id_usuario
  ), historico as (
    select e.id_edital,e.id_edital_topico,h.id_historico,h.id_usuario,h.id_questao,
      h.id_alternativa_marcada,h.is_correct,h.criado_em,h.tempo_resposta_ms
    join public.questoes q on q.id_subtopico=s.id_subtopico join public.historico_respostas h on h.id_questao=q.id_questao and h.id_usuario=p_id_usuario::text and h.id_edital=e.id_edital
  ), metricas as (
    select id_edital,id_edital_topico,count(*)::int resolvidas,count(*) filter(where is_correct)::int acertadas,
      coalesce(sum(power(0.5,greatest(0,extract(epoch from now()-criado_em))/86400.0/30.0)),0) resolvidas_pond,
      coalesce(sum(power(0.5,greatest(0,extract(epoch from now()-criado_em))/86400.0/30.0)) filter(where is_correct),0) acertadas_pond,
      max(criado_em) ultimo_estudo from historico group by id_edital,id_edital_topico
  ), ultimas as (
    select distinct on(h.id_questao,h.id_edital) h.id_questao,h.id_edital,h.is_correct,q.id_subtopico from public.historico_respostas h
    join public.questoes q on q.id_questao=h.id_questao where h.id_usuario=p_id_usuario::text and h.id_edital is not null order by h.id_questao,h.id_edital,h.criado_em desc,h.id_historico desc
  ), erros as (
    select e.id_edital,e.id_edital_topico,count(*)::int erros_pendentes from escopo e join public.subtopicos s on s.id_topico=e.id_topico
    join ultimas u on u.id_subtopico=s.id_subtopico and u.id_edital=e.id_edital and u.is_correct is not true group by e.id_edital,e.id_edital_topico
  ), banco as (
    select e.id_edital,e.id_edital_topico,count(q.id_questao)::int total_disponiveis,
      count(q.id_questao) filter(where not exists(select 1 from public.historico_respostas h where h.id_usuario=p_id_usuario::text and h.id_questao=q.id_questao and h.id_edital=e.id_edital))::int inedidas_disponiveis
    from escopo e left join public.subtopicos s on s.id_topico=e.id_topico left join public.questoes q on q.id_subtopico=s.id_subtopico and q.status='publicada'
    group by e.id_edital,e.id_edital_topico
  ), topicos as (
    select e.*,coalesce(m.resolvidas,0) resolvidas,coalesce(m.acertadas,0) acertadas,coalesce(m.resolvidas_pond,0) resolvidas_pond,
      coalesce(m.acertadas_pond,0) acertadas_pond,m.ultimo_estudo,coalesce(x.erros_pendentes,0) erros_pendentes,
      coalesce(b.total_disponiveis,0) total_disponiveis,coalesce(b.inedidas_disponiveis,0) inedidas_disponiveis
    from escopo e left join metricas m on m.id_edital_topico=e.id_edital_topico left join erros x on x.id_edital_topico=e.id_edital_topico
    left join banco b on b.id_edital_topico=e.id_edital_topico
  ), feitas as (
    select em.id_edital,em.id_materia,count(*)::int quantidade from public.historico_respostas h join public.questoes q on q.id_questao=h.id_questao
    join public.subtopicos s on s.id_subtopico=q.id_subtopico join public.editais_topicos et on et.id_topico=s.id_topico
    join public.editais_materias em on em.id_edital_materia=et.id_edital_materia join public.editais_ciclo ec on ec.id_edital=em.id_edital
    where h.id_usuario=p_id_usuario::text and h.id_edital=em.id_edital and h.criado_em>=ec.ciclo_iniciado_em group by em.id_edital,em.id_materia
  )
  select coalesce(jsonb_agg(jsonb_build_object('edital',to_jsonb(ec),
    'blocos',coalesce((select jsonb_agg(to_jsonb(b)) from public.editais_blocos b where b.id_edital=ec.id_edital),'[]'::jsonb),
    'materias',coalesce((select jsonb_agg(jsonb_build_object('id_edital_materia',em.id_edital_materia,'id_materia',em.id_materia,
      'nome_materia',m.nome_materia,'qtd_questoes',em.qtd_questoes,'pontos_por_questao',em.pontos_por_questao,'peso_manual',em.peso_manual,
      'id_edital_bloco',em.id_edital_bloco)) from public.editais_materias em join public.materias m on m.id_materia=em.id_materia where em.id_edital=ec.id_edital),'[]'::jsonb),
    'topicos',coalesce((select jsonb_agg(to_jsonb(t)) from topicos t where t.id_edital=ec.id_edital),'[]'::jsonb),
    'feitas',coalesce((select jsonb_agg(to_jsonb(f)) from feitas f where f.id_edital=ec.id_edital),'[]'::jsonb))
    order by ec.criado_em desc),'[]'::jsonb) into v from public.editais_ciclo ec where ec.id_usuario=p_id_usuario;
  return jsonb_build_object('editais',v);
end $$;
revoke all on function public.fn_edital_cards(integer) from public,anon;
grant execute on function public.fn_edital_cards(integer) to authenticated,service_role;
