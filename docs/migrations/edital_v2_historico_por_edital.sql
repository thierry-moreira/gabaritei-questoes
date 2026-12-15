-- Isola o histórico do Edital v2 por id_edital, sem backfill do histórico global.
-- Edital v2 â€” consultas agregadas. Aplicar apÃ³s edital_v2_fase1_fundacao.sql.

create or replace function public.fn_edital_desempenho(p_id_usuario integer,p_id_edital integer)
returns jsonb language plpgsql stable security invoker set search_path='' as $$
declare v jsonb;
begin
  if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then
    raise exception 'NÃ£o autorizado' using errcode='42501';
  end if;
  if not exists(select 1 from public.editais_ciclo e where e.id_edital=p_id_edital and e.id_usuario=p_id_usuario) then
    raise exception 'Edital nÃ£o encontrado' using errcode='P0002';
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
  if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then raise exception 'NÃ£o autorizado' using errcode='42501'; end if;
  if not exists(select 1 from public.editais_ciclo e where e.id_edital=p_id_edital and e.id_usuario=p_id_usuario) then raise exception 'Edital nÃ£o encontrado' using errcode='P0002'; end if;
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
  if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then raise exception 'NÃ£o autorizado' using errcode='42501'; end if;
  if not exists(select 1 from public.editais_ciclo e where e.id_edital=p_id_edital and e.id_usuario=p_id_usuario) then raise exception 'Edital nÃ£o encontrado' using errcode='P0002'; end if;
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
  if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then raise exception 'NÃ£o autorizado' using errcode='42501'; end if;
  if not exists(select 1 from public.editais_ciclo e where e.id_edital=p_id_edital and e.id_usuario=p_id_usuario) then raise exception 'Edital nÃ£o encontrado' using errcode='P0002'; end if;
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
  if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then raise exception 'NÃ£o autorizado' using errcode='42501'; end if;
  if not exists(select 1 from public.editais_ciclo e where e.id_edital=p_id_edital and e.id_usuario=p_id_usuario) then raise exception 'Edital nÃ£o encontrado' using errcode='P0002'; end if;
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
  if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then raise exception 'NÃ£o autorizado' using errcode='42501'; end if;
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

-- Edital v2 â€” pools e escrita transacional. Aplicar apÃ³s fundaÃ§Ã£o e consultas.

create or replace function public.fn_edital_pool(
  p_id_usuario integer,p_id_edital integer,p_id_topico bigint,p_nivel text,p_limite integer,
  p_excluir bigint[] default '{}'::bigint[]
) returns table(id_questao bigint,id_subtopico bigint,resolvidas_subtopico integer,peso_alvo numeric)
language plpgsql stable security invoker set search_path='' as $$
begin
  if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then raise exception 'NÃ£o autorizado' using errcode='42501'; end if;
  if p_nivel not in ('inedita','errada','acertada_antiga') then raise exception 'NÃ­vel invÃ¡lido' using errcode='22023'; end if;
  if not exists(select 1 from public.editais_ciclo e where e.id_edital=p_id_edital and e.id_usuario=p_id_usuario) then raise exception 'Edital nÃ£o encontrado' using errcode='P0002'; end if;
  if not exists(select 1 from public.editais_topicos et join public.editais_materias em on em.id_edital_materia=et.id_edital_materia
    where em.id_edital=p_id_edital and et.id_topico=p_id_topico) then raise exception 'TÃ³pico fora do edital' using errcode='22023'; end if;
  return query
  with ultimas as (
    select distinct on(h.id_questao) h.id_questao,h.is_correct,h.criado_em from public.historico_respostas h
    where h.id_usuario=p_id_usuario::text and h.id_edital=p_id_edital order by h.id_questao,h.criado_em desc,h.id_historico desc
  ), subs as (
    select q.id_subtopico,count(*)::int total from public.historico_respostas h
    join public.questoes q on q.id_questao=h.id_questao where h.id_usuario=p_id_usuario::text and h.id_edital=p_id_edital group by q.id_subtopico
  ), candidatos as (
    select v.id_questao,v.id_subtopico,coalesce(s.total,0) resolvidas_subtopico,
      case when (e.banca_alvo is null or v.nome_banca=e.banca_alvo)
        and (e.orgao_alvo is null or v.nome_orgao=e.orgao_alvo)
        and (e.cargo_alvo is null or v.nome_cargo=e.cargo_alvo)
        and (e.banca_alvo is not null or e.orgao_alvo is not null or e.cargo_alvo is not null)
        then 2.0::numeric else 1.0::numeric end peso_alvo,u.is_correct,u.criado_em
    from public.editais_ciclo e join public.view_questoes_completa v on v.status='publicada'
    join public.editais_topicos et on et.id_topico=v.id_topico and et.id_topico=p_id_topico
    join public.editais_materias em on em.id_edital_materia=et.id_edital_materia and em.id_edital=p_id_edital
    left join ultimas u on u.id_questao=v.id_questao left join subs s on s.id_subtopico=v.id_subtopico
    where e.id_edital=p_id_edital and not(v.id_questao=any(coalesce(p_excluir,'{}'::bigint[])))
      and (e.filtros->>'modalidade' is null or e.filtros->>'modalidade'='' or v.tipo_questao=e.filtros->>'modalidade')
      and (e.filtros->>'escolaridade' is null or e.filtros->>'escolaridade'='' or v.descritivo_nivel=e.filtros->>'escolaridade')
      and (coalesce(nullif(e.filtros->>'ano_minimo','')::int,0)=0 or v.ano>=nullif(e.filtros->>'ano_minimo','')::int)
  ) select c.id_questao,c.id_subtopico,c.resolvidas_subtopico,c.peso_alvo from candidatos c
    where (p_nivel='inedita' and c.criado_em is null)
      or (p_nivel='errada' and c.is_correct is not true and c.criado_em<=now()-interval '2 days')
      or (p_nivel='acertada_antiga' and c.is_correct is true and c.criado_em<=now()-interval '30 days')
    order by c.resolvidas_subtopico asc,-ln(1-random())/c.peso_alvo limit least(greatest(coalesce(p_limite,200),1),500);
end $$;

create or replace function public.fn_edital_registrar_resposta(
  p_id_usuario integer,p_id_edital integer,p_id_questao integer,p_id_alternativa integer,
  p_request_id uuid,p_tempo_resposta_ms integer default null
) returns jsonb language plpgsql security invoker set search_path='' as $$
declare v_correta boolean;v_letra char(1);v_comentario text;v_topico bigint;v_materia bigint;
  v_historico uuid;v_duplicada boolean:=false;v_questao integer;v_edital integer;v_correta_existente boolean;
begin
  if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then raise exception 'NÃ£o autorizado' using errcode='42501'; end if;
  if p_request_id is null then raise exception 'request_id Ã© obrigatÃ³rio' using errcode='22023'; end if;
  if p_tempo_resposta_ms is not null and (p_tempo_resposta_ms<=0 or p_tempo_resposta_ms>86400000) then raise exception 'Tempo invÃ¡lido' using errcode='22023'; end if;
  if not exists(select 1 from public.editais_ciclo e where e.id_edital=p_id_edital and e.id_usuario=p_id_usuario) then raise exception 'Edital nÃ£o encontrado' using errcode='P0002'; end if;
  select s.id_topico,s.id_materia,a.is_correct into v_topico,v_materia,v_correta
  from public.questoes q join public.subtopicos s on s.id_subtopico=q.id_subtopico
  join public.alternativas_questao a on a.id_questao=q.id_questao and a.id_alternativa=p_id_alternativa
  where q.id_questao=p_id_questao and q.status='publicada' and exists(
    select 1 from public.editais_topicos et join public.editais_materias em on em.id_edital_materia=et.id_edital_materia
    where em.id_edital=p_id_edital and et.id_topico=s.id_topico);
  if not found or v_correta is null then raise exception 'QuestÃ£o ou alternativa invÃ¡lida' using errcode='22023'; end if;
  select a.letra into v_letra from public.alternativas_questao a where a.id_questao=p_id_questao and a.is_correct is true order by a.letra limit 1;
  if v_letra is null then raise exception 'QuestÃ£o sem gabarito' using errcode='22023'; end if;
  select coalesce(q.comentario_gabarito,'Sem comentÃ¡rio.') into v_comentario from public.questoes q where q.id_questao=p_id_questao;

  select h.id_historico,h.is_correct,h.id_questao,h.id_edital into v_historico,v_correta_existente,v_questao,v_edital
  from public.historico_respostas h where h.id_usuario=p_id_usuario::text and h.request_id=p_request_id limit 1;
  if found then
    if v_questao is distinct from p_id_questao or v_edital is distinct from p_id_edital then
      raise exception 'request_id jÃ¡ utilizado em outro contexto' using errcode='22023';
    end if;
    v_duplicada:=true;v_correta:=v_correta_existente;
  end if;
  if not v_duplicada then
    begin
      insert into public.historico_respostas(id_usuario,id_questao,id_alternativa_marcada,is_correct,
        id_edital,origem,request_id,tempo_resposta_ms)
      values(p_id_usuario::text,p_id_questao,p_id_alternativa,v_correta,p_id_edital,'edital',p_request_id,p_tempo_resposta_ms)
      returning id_historico into v_historico;
    exception when unique_violation then
      select h.id_historico,h.is_correct,h.id_questao,h.id_edital into v_historico,v_correta_existente,v_questao,v_edital
      from public.historico_respostas h where h.id_usuario=p_id_usuario::text and h.request_id=p_request_id;
      if not found or v_questao is distinct from p_id_questao or v_edital is distinct from p_id_edital then raise; end if;
      v_duplicada:=true;v_correta:=v_correta_existente;
    end;
    update public.editais_ciclo set atualizado_em=now() where id_edital=p_id_edital and id_usuario=p_id_usuario;
  end if;
  return jsonb_build_object('sucesso',true,'duplicada',v_duplicada,'correta',v_correta,
    'letra_correta',v_letra,'comentario',v_comentario,'id_historico',v_historico,
    'id_questao',p_id_questao,'id_topico',v_topico,'id_materia',v_materia);
end $$;

create or replace function public.fn_edital_avancar_ciclo(p_id_usuario integer,p_id_edital integer,p_numero_esperado integer)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare v_numero integer;
begin
  if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then raise exception 'NÃ£o autorizado' using errcode='42501'; end if;
  update public.editais_ciclo set numero_ciclo=numero_ciclo+1,ciclo_iniciado_em=now(),atualizado_em=now()
  where id_edital=p_id_edital and id_usuario=p_id_usuario and numero_ciclo=p_numero_esperado
  returning numero_ciclo into v_numero;
  return jsonb_build_object('sucesso',v_numero is not null,'numero_ciclo',coalesce(v_numero,p_numero_esperado));
end $$;

revoke all on function public.fn_edital_pool(integer,integer,bigint,text,integer,bigint[]) from public,anon;
revoke all on function public.fn_edital_registrar_resposta(integer,integer,integer,integer,uuid,integer) from public,anon;
revoke all on function public.fn_edital_avancar_ciclo(integer,integer,integer) from public,anon;
grant execute on function public.fn_edital_pool(integer,integer,bigint,text,integer,bigint[]) to authenticated,service_role;
grant execute on function public.fn_edital_registrar_resposta(integer,integer,integer,integer,uuid,integer) to authenticated,service_role;
grant execute on function public.fn_edital_avancar_ciclo(integer,integer,integer) to authenticated,service_role;
