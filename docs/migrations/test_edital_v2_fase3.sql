-- Testes estruturais do cadastro do Edital v2. Termina em rollback.
begin;
do $$ begin
  assert exists(select 1 from pg_proc where oid='public.fn_edital_catalogo()'::regprocedure
    and prosecdef is false and proconfig @> array['search_path=""']);
  assert exists(select 1 from pg_proc where oid='public.fn_edital_salvar(integer,integer,text,jsonb,jsonb)'::regprocedure
    and prosecdef is false and proconfig @> array['search_path=""']);
  assert position('eh_dono_do_aluno' in pg_get_functiondef('public.fn_edital_salvar(integer,integer,text,jsonb,jsonb)'::regprocedure))>0;
  assert not has_function_privilege('anon','public.fn_edital_salvar(integer,integer,text,jsonb,jsonb)','EXECUTE');
  assert has_function_privilege('authenticated','public.fn_edital_salvar(integer,integer,text,jsonb,jsonb)','EXECUTE');
  assert exists(select 1 from pg_policies where schemaname='public' and tablename='editais_blocos'
    and policyname='editais_blocos_owner' and qual like '%eh_dono_do_aluno%');
  assert exists(select 1 from pg_policies where schemaname='public' and tablename='editais_modelos'
    and policyname='editais_modelos_publicados' and qual like '%publicado%');
end $$;
do $$ declare v jsonb; begin
  v:=public.fn_edital_catalogo();
  assert jsonb_typeof(v->'materias')='array';
  assert jsonb_typeof(v->'topicos')='array';
  assert jsonb_typeof(v->'subtopicos')='array';
end $$;
rollback;
select 'Testes estruturais da Fase 3 aprovados' as resultado;
