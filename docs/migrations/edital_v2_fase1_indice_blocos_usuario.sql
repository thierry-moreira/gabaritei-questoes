-- Cobertura da FK editais_blocos.id_usuario (incremento após advisor em produção).
create index if not exists ix_editais_blocos_usuario on public.editais_blocos(id_usuario);
