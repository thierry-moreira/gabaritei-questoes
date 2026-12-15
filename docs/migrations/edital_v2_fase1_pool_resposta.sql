-- Edital v2 — pools e escrita transacional. Aplicar após fundação e consultas.

create or replace function public.fn_edital_pool(
  p_id_usuario integer,p_id_edital integer,p_id_topico bigint,p_nivel text,p_limite integer,
  p_excluir bigint[] default '{}'::bigint[]
) returns table(id_questao bigint,id_subtopico bigint,resolvidas_subtopico integer,peso_alvo numeric)
language plpgsql stable security invoker set search_path='' as $$
begin
  if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then raise exception 'Não autorizado' using errcode='42501'; end if;
  if p_nivel not in ('inedita','errada','acertada_antiga') then raise exception 'Nível inválido' using errcode='22023'; end if;
  if not exists(select 1 from public.editais_ciclo e where e.id_edital=p_id_edital and e.id_usuario=p_id_usuario) then raise exception 'Edital não encontrado' using errcode='P0002'; end if;
  if not exists(select 1 from public.editais_topicos et join public.editais_materias em on em.id_edital_materia=et.id_edital_materia
    where em.id_edital=p_id_edital and et.id_topico=p_id_topico) then raise exception 'Tópico fora do edital' using errcode='22023'; end if;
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
  if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then raise exception 'Não autorizado' using errcode='42501'; end if;
  if p_request_id is null then raise exception 'request_id é obrigatório' using errcode='22023'; end if;
  if p_tempo_resposta_ms is not null and (p_tempo_resposta_ms<=0 or p_tempo_resposta_ms>86400000) then raise exception 'Tempo inválido' using errcode='22023'; end if;
  if not exists(select 1 from public.editais_ciclo e where e.id_edital=p_id_edital and e.id_usuario=p_id_usuario) then raise exception 'Edital não encontrado' using errcode='P0002'; end if;
  select s.id_topico,s.id_materia,a.is_correct into v_topico,v_materia,v_correta
  from public.questoes q join public.subtopicos s on s.id_subtopico=q.id_subtopico
  join public.alternativas_questao a on a.id_questao=q.id_questao and a.id_alternativa=p_id_alternativa
  where q.id_questao=p_id_questao and q.status='publicada' and exists(
    select 1 from public.editais_topicos et join public.editais_materias em on em.id_edital_materia=et.id_edital_materia
    where em.id_edital=p_id_edital and et.id_topico=s.id_topico);
  if not found or v_correta is null then raise exception 'Questão ou alternativa inválida' using errcode='22023'; end if;
  select a.letra into v_letra from public.alternativas_questao a where a.id_questao=p_id_questao and a.is_correct is true order by a.letra limit 1;
  if v_letra is null then raise exception 'Questão sem gabarito' using errcode='22023'; end if;
  select coalesce(q.comentario_gabarito,'Sem comentário.') into v_comentario from public.questoes q where q.id_questao=p_id_questao;

  select h.id_historico,h.is_correct,h.id_questao,h.id_edital into v_historico,v_correta_existente,v_questao,v_edital
  from public.historico_respostas h where h.id_usuario=p_id_usuario::text and h.request_id=p_request_id limit 1;
  if found then
    if v_questao is distinct from p_id_questao or v_edital is distinct from p_id_edital then
      raise exception 'request_id já utilizado em outro contexto' using errcode='22023';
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
  if auth.uid() is null or not public.eh_dono_do_aluno(p_id_usuario) then raise exception 'Não autorizado' using errcode='42501'; end if;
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
