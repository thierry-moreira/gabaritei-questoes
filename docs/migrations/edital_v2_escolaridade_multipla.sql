-- Permite várias escolaridades no filtro rígido do Edital v2.
-- Mantém compatibilidade com registros antigos que guardam uma string JSONB.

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
      and (
        case jsonb_typeof(e.filtros->'escolaridade')
          when 'array' then (
            e.filtros->'escolaridade'='[]'::jsonb
            or exists(
              select 1 from jsonb_array_elements_text(e.filtros->'escolaridade') as nivel(descritivo)
              where nivel.descritivo=v.descritivo_nivel
            )
          )
          when 'string' then (
            e.filtros->>'escolaridade'=''
            or v.descritivo_nivel=e.filtros->>'escolaridade'
          )
          else true
        end
      )
      and (coalesce(nullif(e.filtros->>'ano_minimo','')::int,0)=0 or v.ano>=nullif(e.filtros->>'ano_minimo','')::int)
  ) select c.id_questao,c.id_subtopico,c.resolvidas_subtopico,c.peso_alvo from candidatos c
    where (p_nivel='inedita' and c.criado_em is null)
      or (p_nivel='errada' and c.is_correct is not true and c.criado_em<=now()-interval '2 days')
      or (p_nivel='acertada_antiga' and c.is_correct is true and c.criado_em<=now()-interval '30 days')
    order by c.resolvidas_subtopico asc,-ln(1-random())/c.peso_alvo limit least(greatest(coalesce(p_limite,200),1),500);
end $$;
