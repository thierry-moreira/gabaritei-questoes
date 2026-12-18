-- Integração transacional controlada do Edital v2. Nenhum dado persiste.
-- Requer dois usuários com auth_id e uma questão publicada com gabarito.
begin;
do $$
declare v_a record;v_b record;v_q record;
begin
  select id,auth_id into v_a from public.usuarios where auth_id is not null order by id limit 1;
  select id,auth_id into v_b from public.usuarios where auth_id is not null and id<>v_a.id order by id limit 1;
  if v_a.id is null or v_b.id is null then raise exception 'São necessários dois usuários com auth_id'; end if;
  select q.id_questao,s.id_topico,s.id_materia,a.id_alternativa,v.descritivo_nivel into v_q
  from public.questoes q join public.subtopicos s on s.id_subtopico=q.id_subtopico
  join public.alternativas_questao a on a.id_questao=q.id_questao and a.is_correct is not null
  join public.view_questoes_completa v on v.id_questao=q.id_questao
  where q.status='publicada' and v.descritivo_nivel is not null and exists(select 1 from public.alternativas_questao c where c.id_questao=q.id_questao and c.is_correct is true)
  order by q.id_questao,a.id_alternativa limit 1;
  if v_q.id_questao is null then raise exception 'Questão publicada com gabarito necessária'; end if;
  perform set_config('teste.user_a',v_a.id::text,false);perform set_config('teste.auth_a',v_a.auth_id::text,false);
  perform set_config('teste.auth_b',v_b.auth_id::text,false);perform set_config('teste.questao',v_q.id_questao::text,false);
  perform set_config('teste.alternativa',v_q.id_alternativa::text,false);perform set_config('teste.topico',v_q.id_topico::text,false);
  perform set_config('teste.materia',v_q.id_materia::text,false);
  perform set_config('teste.escolaridade',v_q.descritivo_nivel,false);
end $$;
set local role authenticated;
do $$
declare v_edital integer;v_res jsonb;v_count integer;v_excluir bigint[];
begin
  perform set_config('request.jwt.claims',json_build_object('sub',current_setting('teste.auth_a'))::text,true);
  v_res:=public.fn_edital_salvar(current_setting('teste.user_a')::int,null,'TESTE V2 — rollback',
    jsonb_build_object('blocos',jsonb_build_array(jsonb_build_object('nome','Bloco teste','peso',2,'nota_minima_pct',50)),
      'materias',jsonb_build_array(jsonb_build_object('id_materia',current_setting('teste.materia')::int,
        'bloco_indice',0,'qtd_questoes',10,'pontos_por_questao',1,
        'topicos',jsonb_build_array(jsonb_build_object('id_topico',current_setting('teste.topico')::int))))),
    '{"tamanho_sessao":20,"filtros":{}}'::jsonb);
  v_edital:=(v_res->>'id_edital')::int;
  assert v_edital is not null,'Criação transacional falhou';
  -- O pool tem corte aleatório; isola a questão escolhida para o teste ser determinístico.
  select array_agg(v.id_questao) into v_excluir from public.view_questoes_completa v
    where v.id_topico=current_setting('teste.topico')::bigint
      and v.id_questao<>current_setting('teste.questao')::bigint;
  -- Resposta global anterior ao edital não pode contaminar suas métricas/pool.
  insert into public.historico_respostas(id_usuario,id_questao,id_alternativa_marcada,is_correct)
  select current_setting('teste.user_a'),current_setting('teste.questao')::int,
    current_setting('teste.alternativa')::int,a.is_correct from public.alternativas_questao a
    where a.id_alternativa=current_setting('teste.alternativa')::int;
  v_res:=public.fn_edital_desempenho(current_setting('teste.user_a')::int,v_edital);
  select coalesce(sum((t->>'resolvidas')::int),0) into v_count from jsonb_array_elements(v_res->'topicos') t;
  assert v_count=0,'Histórico global contaminou edital recém-criado';
  select count(*) into v_count from public.fn_edital_pool(current_setting('teste.user_a')::int,v_edital,
    current_setting('teste.topico')::bigint,'inedita',10,v_excluir) where id_questao=current_setting('teste.questao')::int;
  assert v_count=1,'Resposta global tirou questão do pool inédita do edital';
  -- Escolaridade múltipla usa OR e o formato antigo continua válido.
  update public.editais_ciclo set filtros=jsonb_build_object('escolaridade',
    jsonb_build_array('__ESCOLARIDADE_SEM_CORRESPONDENCIA__',current_setting('teste.escolaridade'))) where id_edital=v_edital;
  select count(*) into v_count from public.fn_edital_pool(current_setting('teste.user_a')::int,v_edital,
    current_setting('teste.topico')::bigint,'inedita',10,v_excluir) where id_questao=current_setting('teste.questao')::int;
  assert v_count=1,'Lista com a escolaridade da questão não manteve o pool';
  update public.editais_ciclo set filtros=jsonb_build_object('escolaridade',
    jsonb_build_array('__ESCOLARIDADE_SEM_CORRESPONDENCIA__')) where id_edital=v_edital;
  select count(*) into v_count from public.fn_edital_pool(current_setting('teste.user_a')::int,v_edital,
    current_setting('teste.topico')::bigint,'inedita',10,v_excluir) where id_questao=current_setting('teste.questao')::int;
  assert v_count=0,'Lista sem a escolaridade da questão não excluiu o pool';
  update public.editais_ciclo set filtros=jsonb_build_object('escolaridade',current_setting('teste.escolaridade')) where id_edital=v_edital;
  select count(*) into v_count from public.fn_edital_pool(current_setting('teste.user_a')::int,v_edital,
    current_setting('teste.topico')::bigint,'inedita',10,v_excluir) where id_questao=current_setting('teste.questao')::int;
  assert v_count=1,'Escolaridade legada em string deixou de funcionar';
  update public.editais_ciclo set filtros='{"escolaridade":[]}'::jsonb where id_edital=v_edital;
  select count(*) into v_count from public.fn_edital_pool(current_setting('teste.user_a')::int,v_edital,
    current_setting('teste.topico')::bigint,'inedita',10,v_excluir) where id_questao=current_setting('teste.questao')::int;
  assert v_count=1,'Lista vazia deveria aceitar qualquer escolaridade';
  update public.editais_ciclo set filtros='{}'::jsonb where id_edital=v_edital;
  v_res:=public.fn_edital_registrar_resposta(current_setting('teste.user_a')::int,v_edital,
    current_setting('teste.questao')::int,current_setting('teste.alternativa')::int,
    '11111111-1111-4111-8111-111111111111',1234);
  assert v_res->>'sucesso'='true' and v_res->>'duplicada'='false','Primeira resposta falhou';
  v_res:=public.fn_edital_registrar_resposta(current_setting('teste.user_a')::int,v_edital,
    current_setting('teste.questao')::int,current_setting('teste.alternativa')::int,
    '11111111-1111-4111-8111-111111111111',1234);
  assert v_res->>'duplicada'='true','Segundo POST não foi idempotente';
  select count(*) into v_count from public.historico_respostas where id_edital=v_edital;
  assert v_count=1,'Resposta foi duplicada';
  v_res:=public.fn_edital_desempenho(current_setting('teste.user_a')::int,v_edital);
  assert jsonb_typeof(v_res->'topicos')='array','Desempenho não respondeu';
  v_res:=public.fn_edital_cards(current_setting('teste.user_a')::int);
  assert jsonb_typeof(v_res)='object' and jsonb_typeof(v_res->'editais')='array','Cards não responderam';
  perform set_config('request.jwt.claims',json_build_object('sub',current_setting('teste.auth_b'))::text,true);
  begin
    perform public.fn_edital_desempenho(current_setting('teste.user_a')::int,v_edital);
    assert false,'Outro usuário acessou o edital';
  exception when sqlstate '42501' or sqlstate 'P0002' then null;
  end;
  select count(*) into v_count from public.editais_ciclo where id_edital=v_edital;
  assert v_count=0,'RLS expôs edital a outro usuário';
end $$;
rollback;
select 'Integração do Edital v2 aprovada (rollback)' as resultado;
