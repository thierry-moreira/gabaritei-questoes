-- Correção incremental: evita id_edital ambíguo após adicionar a coluna ao histórico.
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
    from escopo e join public.subtopicos s on s.id_topico=e.id_topico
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
