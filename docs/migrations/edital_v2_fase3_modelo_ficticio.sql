-- EXEMPLO FICTÍCIO de estrutura de modelo. Não representa edital real.
-- Mantido não publicado; o admin deve substituir o conteúdo após revisar a taxonomia.
insert into public.editais_modelos(titulo,banca,orgao,cargo,ano,conteudo,publicado)
select 'EXEMPLO FICTÍCIO — revisar antes de publicar',null,null,null,null,
  '{"blocos":[{"nome":"Bloco fictício","peso":1,"nota_minima_pct":50}],"materias":[]}'::jsonb,false
where not exists(select 1 from public.editais_modelos where titulo='EXEMPLO FICTÍCIO — revisar antes de publicar');
