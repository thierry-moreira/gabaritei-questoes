-- Edital em Questões v2 — fundação completa e não destrutiva.
-- Não inclui BEGIN/COMMIT; a ferramenta de migration controla a transação.

alter table public.historico_respostas
  add column if not exists id_edital integer references public.editais_ciclo(id_edital) on delete set null,
  add column if not exists origem text,
  add column if not exists tempo_resposta_ms integer,
  add column if not exists request_id uuid;

create unique index if not exists ux_historico_request
  on public.historico_respostas(id_usuario, request_id) where request_id is not null;
create index if not exists ix_historico_usuario_questao
  on public.historico_respostas(id_usuario, id_questao, criado_em desc, id_historico desc);
create index if not exists ix_historico_usuario_data
  on public.historico_respostas(id_usuario, criado_em desc);
create index if not exists ix_historico_edital_ciclo
  on public.historico_respostas(id_edital, id_usuario, criado_em)
  where id_edital is not null;

drop policy if exists anon_escreve_dados_aluno on public.historico_respostas;
create policy anon_escreve_dados_aluno on public.historico_respostas for insert to authenticated
  with check (
    public.eh_dono_do_aluno(id_usuario)
    and (id_caderno is null or exists(select 1 from public.cadernos c
      where c.id_caderno=historico_respostas.id_caderno and c.id_usuario::text=historico_respostas.id_usuario))
    and (id_edital is null or exists(select 1 from public.editais_ciclo e
      where e.id_edital=historico_respostas.id_edital and e.id_usuario::text=historico_respostas.id_usuario))
  );

alter table public.editais_ciclo
  add column if not exists status text not null default 'ativo',
  add column if not exists banca_alvo text,
  add column if not exists orgao_alvo text,
  add column if not exists cargo_alvo text,
  add column if not exists data_prova date,
  add column if not exists filtros jsonb not null default '{}'::jsonb,
  add column if not exists numero_ciclo integer not null default 1,
  add column if not exists ciclo_iniciado_em timestamptz not null default now(),
  add column if not exists atualizado_em timestamptz not null default now(),
  add column if not exists tamanho_sessao integer not null default 20;

do $$ begin
  if not exists (select 1 from pg_constraint where conname='editais_ciclo_status_check') then
    alter table public.editais_ciclo add constraint editais_ciclo_status_check
      check (status in ('ativo','pausado','concluido','arquivado')) not valid;
  end if;
  if not exists (select 1 from pg_constraint where conname='editais_ciclo_numero_check') then
    alter table public.editais_ciclo add constraint editais_ciclo_numero_check
      check (numero_ciclo > 0 and tamanho_sessao between 1 and 100) not valid;
  end if;
end $$;
alter table public.editais_ciclo validate constraint editais_ciclo_status_check;
alter table public.editais_ciclo validate constraint editais_ciclo_numero_check;
create index if not exists ix_editais_usuario_status on public.editais_ciclo(id_usuario,status);

create table if not exists public.editais_blocos (
  id_edital_bloco serial primary key,
  id_edital integer not null references public.editais_ciclo(id_edital) on delete cascade,
  nome text not null,
  peso numeric not null default 1 check (peso > 0),
  nota_minima_pct numeric check (nota_minima_pct between 0 and 100),
  ordem integer not null default 0,
  id_usuario integer not null references public.usuarios(id) on delete cascade
);
create index if not exists ix_editais_blocos_edital on public.editais_blocos(id_edital,ordem);
create index if not exists ix_editais_blocos_usuario on public.editais_blocos(id_usuario);
alter table public.editais_blocos enable row level security;
do $$ begin
  if not exists (select 1 from pg_policies where schemaname='public' and tablename='editais_blocos' and policyname='editais_blocos_owner') then
    create policy editais_blocos_owner on public.editais_blocos for all to authenticated
      using (public.eh_dono_do_aluno(id_usuario)) with check (public.eh_dono_do_aluno(id_usuario));
  end if;
end $$;
grant select,insert,update,delete on public.editais_blocos to authenticated,service_role;
grant usage,select on sequence public.editais_blocos_id_edital_bloco_seq to authenticated,service_role;

alter table public.editais_materias
  add column if not exists id_edital_bloco integer references public.editais_blocos(id_edital_bloco) on delete set null,
  add column if not exists qtd_questoes integer check (qtd_questoes > 0),
  add column if not exists pontos_por_questao numeric not null default 1 check (pontos_por_questao > 0),
  add column if not exists peso_manual numeric check (peso_manual > 0);
alter table public.editais_topicos
  add column if not exists peso_manual numeric check (peso_manual > 0);
create index if not exists ix_editais_materias_bloco on public.editais_materias(id_edital_bloco);
create unique index if not exists ux_edital_materia on public.editais_materias(id_edital,id_materia);
create unique index if not exists ux_edital_topico on public.editais_topicos(id_edital_materia,id_topico);
create index if not exists ix_editais_topicos_topico_materia on public.editais_topicos(id_topico,id_edital_materia);
create index if not exists ix_subtopicos_topico_questao on public.subtopicos(id_topico,id_subtopico);
create index if not exists ix_questoes_subtopico_publicada on public.questoes(id_subtopico,status,id_questao);


create table if not exists public.editais_modelos (
  id_modelo serial primary key,
  titulo text not null,
  banca text,
  orgao text,
  cargo text,
  ano integer,
  conteudo jsonb not null,
  publicado boolean not null default false,
  criado_em timestamptz not null default now()
);
alter table public.editais_modelos enable row level security;
do $$ begin
  if not exists (select 1 from pg_policies where schemaname='public' and tablename='editais_modelos' and policyname='editais_modelos_publicados') then
    create policy editais_modelos_publicados on public.editais_modelos for select to authenticated
      using (publicado is true);
  end if;
end $$;
grant select on public.editais_modelos to authenticated,service_role;
grant all on public.editais_modelos to service_role;
grant usage,select on sequence public.editais_modelos_id_modelo_seq to authenticated,service_role;

comment on column public.editais_materias.questoes_resolvidas is 'OBSOLETA: derive do histórico global de respostas.';
comment on column public.editais_materias.questoes_acertadas is 'OBSOLETA: derive do histórico global de respostas.';
comment on column public.editais_topicos.questoes_resolvidas is 'OBSOLETA: derive do histórico global de respostas.';
comment on column public.editais_topicos.questoes_acertadas is 'OBSOLETA: derive do histórico global de respostas.';
comment on column public.editais_topicos.concluido is 'OBSOLETA: banco esgotado e domínio são estados derivados distintos.';
comment on column public.editais_materias.qtd_questoes_por_topico is 'OBSOLETA: substituída pelo ciclo com cotas.';
comment on column public.editais_materias.qtd_topicos_por_vez is 'OBSOLETA: substituída pelo ciclo com cotas.';
comment on column public.editais_progresso.topicos_resolvidos_nesta_materia is 'OBSOLETA: ponteiro legado, não gravar na v2.';
