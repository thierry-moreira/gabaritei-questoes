-- Teste somente leitura da RPC buscar_legislacao.
-- Usa questões reais já existentes e não persiste nenhum dado.

do $$
declare
    v_total integer;
    v_fora_do_escopo integer;
begin
    -- Questão 68: Lei de Tortura, tópico 48. Deve recuperar somente esse tópico.
    select count(*), count(*) filter (where la.id_topico <> 48)
      into v_total, v_fora_do_escopo
      from public.buscar_legislacao(
          (select q.enunciado from public.questoes q where q.id_questao = 68),
          (select q.id_subtopico from public.questoes q where q.id_questao = 68),
          null, null, 5
      ) r
      join public.legislacao_artigos la on la.id = r.id;
    if v_total = 0 or v_fora_do_escopo <> 0 then
        raise exception 'Falha no escopo do tópico 48: total=%, fora=%', v_total, v_fora_do_escopo;
    end if;

    -- Questão 3026: Redes de Computadores, tópico 414 sem corpus.
    -- Não pode receber legislação global ou de outra matéria.
    select count(*) into v_total
      from public.buscar_legislacao(
          (select q.enunciado from public.questoes q where q.id_questao = 3026),
          (select q.id_subtopico from public.questoes q where q.id_questao = 3026),
          null, null, 5
      );
    if v_total <> 0 then
        raise exception 'Tópico sem corpus recebeu % referências indevidas', v_total;
    end if;

    -- Questão 116: tópico 72 com corpus, mas sem garantia de acerto lexical.
    -- Pode retornar vazio; jamais pode misturar outro tópico ou matéria.
    select count(*) filter (where la.id_topico <> 72)
      into v_fora_do_escopo
      from public.buscar_legislacao(
          (select q.enunciado from public.questoes q where q.id_questao = 116),
          (select q.id_subtopico from public.questoes q where q.id_questao = 116),
          null, null, 5
      ) r
      join public.legislacao_artigos la on la.id = r.id;
    if v_fora_do_escopo <> 0 then
        raise exception 'Tópico 72 recebeu % referências de outro escopo', v_fora_do_escopo;
    end if;

    -- Chamada somente por matéria: todos os resultados devem ser da matéria 19.
    select count(*), count(*) filter (where la.id_materia <> 19)
      into v_total, v_fora_do_escopo
      from public.buscar_legislacao('tortura', null, 19, null, 5) r
      join public.legislacao_artigos la on la.id = r.id;
    if v_total = 0 or v_fora_do_escopo <> 0 then
        raise exception 'Falha no escopo da matéria 19: total=%, fora=%', v_total, v_fora_do_escopo;
    end if;

    raise notice 'Todos os testes do escopo taxonômico passaram';
end
$$;
