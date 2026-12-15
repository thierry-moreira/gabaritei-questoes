-- Testes estruturais do Edital v2. Executar somente após as migrations da Fase 1.
begin;
do $$ begin
  assert (select count(*) from information_schema.columns where table_schema='public'
    and table_name='historico_respostas' and column_name in ('id_edital','origem','request_id','tempo_resposta_ms'))=4;
  assert (select count(*) from information_schema.columns where table_schema='public'
    and table_name='editais_ciclo' and column_name in ('status','banca_alvo','orgao_alvo','cargo_alvo','data_prova',
      'filtros','numero_ciclo','ciclo_iniciado_em','atualizado_em','tamanho_sessao'))=10;
  assert (select count(*) from information_schema.columns where table_schema='public'
    and table_name='editais_materias' and column_name in ('id_edital_bloco','qtd_questoes','pontos_por_questao','peso_manual'))=4;
  assert exists(select 1 from information_schema.columns where table_schema='public'
    and table_name='editais_topicos' and column_name='peso_manual');
  assert exists(select 1 from pg_tables where schemaname='public' and tablename='editais_blocos' and rowsecurity);
  assert exists(select 1 from pg_tables where schemaname='public' and tablename='editais_modelos' and rowsecurity);
  assert exists(select 1 from pg_indexes where schemaname='public' and tablename='historico_respostas'
    and indexname='ux_historico_request' and indexdef like '%UNIQUE%');
  assert exists(select 1 from pg_policies where schemaname='public' and tablename='historico_respostas'
    and policyname='anon_escreve_dados_aluno' and with_check like '%id_edital%');
end $$;

do $$ begin
  assert exists(select 1 from pg_proc where oid='public.fn_edital_desempenho(integer,integer)'::regprocedure
    and prosecdef is false and proconfig @> array['search_path=""']);
  assert exists(select 1 from pg_proc where oid='public.fn_edital_desempenho_subtopicos(integer,integer,boolean)'::regprocedure
    and prosecdef is false);
  assert exists(select 1 from pg_proc where oid='public.fn_edital_incidencia(integer,integer)'::regprocedure and prosecdef is false);
  assert exists(select 1 from pg_proc where oid='public.fn_edital_cotas_ciclo(integer,integer)'::regprocedure and prosecdef is false);
  assert exists(select 1 from pg_proc where oid='public.fn_edital_evolucao(integer,integer)'::regprocedure and prosecdef is false);
  assert exists(select 1 from pg_proc where oid='public.fn_edital_cards(integer)'::regprocedure and prosecdef is false);
  assert exists(select 1 from pg_proc where oid='public.fn_edital_pool(integer,integer,bigint,text,integer,bigint[])'::regprocedure
    and prosecdef is false);
  assert exists(select 1 from pg_proc where oid='public.fn_edital_registrar_resposta(integer,integer,integer,integer,uuid,integer)'::regprocedure
    and prosecdef is false);
  assert exists(select 1 from pg_proc where oid='public.fn_edital_avancar_ciclo(integer,integer,integer)'::regprocedure and prosecdef is false);
  assert not has_function_privilege('anon','public.fn_edital_registrar_resposta(integer,integer,integer,integer,uuid,integer)','EXECUTE');
  assert has_function_privilege('authenticated','public.fn_edital_registrar_resposta(integer,integer,integer,integer,uuid,integer)','EXECUTE');
end $$;
rollback;
select 'Testes estruturais da Fase 1 aprovados' as resultado;
