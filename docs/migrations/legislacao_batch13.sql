-- =============================================================================
-- RAG leve de legislação — lacunas prioritárias (Batch 13)
-- Reaproveita dispositivos já curados no corpus nos tópicos jurídicos aos quais
-- também pertencem e inclui as disposições preliminares do ECA.
-- Fontes originais: Planalto (CF/88, CP e ECA), já identificadas nos lotes 1-12
-- e em https://www.planalto.gov.br/ccivil_03/leis/l8069.htm.
-- Idempotente: ON CONFLICT (referencia) atualiza a mesma referência.
-- Não usa IDs gerados da tabela como chave de ingestão.
-- =============================================================================

with mapa (contexto, id_materia_destino, id_topico_destino, referencia_origem) as (
    values
    -- Teoria da Constituição: reforma e poder constituinte.
    ('Teoria da Constituição', 15, 162, 'CF/88 — art. 59'),
    ('Teoria da Constituição', 15, 162, 'CF/88 — art. 60 (caput)'),
    ('Teoria da Constituição', 15, 162, 'CF/88 — art. 60, § 1º'),
    ('Teoria da Constituição', 15, 162, 'CF/88 — art. 60, § 2º'),
    ('Teoria da Constituição', 15, 162, 'CF/88 — art. 60, § 4º'),
    -- Direitos humanos na Constituição e hierarquia dos tratados.
    ('Direitos Humanos na CF/88', 16, 42, 'CF/88 — art. 4º'),
    ('Direitos Humanos na CF/88', 16, 42, 'CF/88 — art. 5º (caput)'),
    ('Direitos Humanos na CF/88', 16, 42, 'CF/88 — art. 5º, § 2º'),
    ('Direitos Humanos na CF/88', 16, 42, 'CF/88 — art. 5º, § 3º'),
    -- Legalidade, anterioridade, retroatividade e aplicação da lei penal.
    ('Princípios Fundamentais do Direito Penal', 12, 68, 'CP — art. 1º'),
    ('Princípios Fundamentais do Direito Penal', 12, 68, 'CP — art. 2º (caput)'),
    ('Princípios Fundamentais do Direito Penal', 12, 68, 'CP — art. 2º, parágrafo único'),
    ('Princípios Fundamentais do Direito Penal', 12, 68, 'CP — art. 3º'),
    ('Princípios Fundamentais do Direito Penal', 12, 68, 'CP — art. 4º'),
    ('Princípios Fundamentais do Direito Penal', 12, 68, 'CP — art. 5º (caput)'),
    ('Princípios Fundamentais do Direito Penal', 12, 68, 'CP — art. 5º, § 1º'),
    ('Princípios Fundamentais do Direito Penal', 12, 68, 'CP — art. 5º, § 2º'),
    ('Princípios Fundamentais do Direito Penal', 12, 68, 'CP — art. 6º'),
    ('Princípios Fundamentais do Direito Penal', 12, 68, 'CP — art. 7º, I'),
    ('Princípios Fundamentais do Direito Penal', 12, 68, 'CP — art. 7º, II')
)
insert into public.legislacao_artigos
    (referencia, texto, vigencia_de, vigencia_ate, id_materia, id_topico)
select
    la.referencia || ' — ' || mapa.contexto,
    la.texto,
    la.vigencia_de,
    la.vigencia_ate,
    mapa.id_materia_destino,
    mapa.id_topico_destino
from mapa
join public.legislacao_artigos la on la.referencia = mapa.referencia_origem
on conflict (referencia) do update set
    texto = excluded.texto,
    vigencia_de = excluded.vigencia_de,
    vigencia_ate = excluded.vigencia_ate,
    id_materia = excluded.id_materia,
    id_topico = excluded.id_topico;

-- Administração Pública na CF/88: reaproveita os 44 dispositivos do art. 37
-- já curados no tópico de princípios da Administração Pública.
insert into public.legislacao_artigos
    (referencia, texto, vigencia_de, vigencia_ate, id_materia, id_topico)
select
    la.referencia || ' — Administração Pública na CF/88',
    la.texto,
    la.vigencia_de,
    la.vigencia_ate,
    15,
    152
from public.legislacao_artigos la
where la.id_materia = 14
  and la.id_topico = 64
  and la.referencia like 'CF/88 — art. 37%'
on conflict (referencia) do update set
    texto = excluded.texto,
    vigencia_de = excluded.vigencia_de,
    vigencia_ate = excluded.vigencia_ate,
    id_materia = excluded.id_materia,
    id_topico = excluded.id_topico;

-- ECA: definições e princípios das disposições preliminares.
insert into public.legislacao_artigos
    (referencia, texto, vigencia_de, vigencia_ate, id_materia, id_topico)
values
('ECA — art. 1º — Disposições Preliminares',
 'Esta Lei dispõe sobre a proteção integral à criança e ao adolescente.',
 '1990-07-13', null, 60, 469),
('ECA — art. 2º — Disposições Preliminares',
 'Considera-se criança, para os efeitos desta Lei, a pessoa até doze anos de idade incompletos, e adolescente aquela entre doze e dezoito anos de idade. Parágrafo único. Nos casos expressos em lei, aplica-se excepcionalmente este Estatuto às pessoas entre dezoito e vinte e um anos de idade.',
 '1990-07-13', null, 60, 469),
('ECA — art. 3º — Disposições Preliminares',
 'A criança e o adolescente gozam de todos os direitos fundamentais inerentes à pessoa humana, sem prejuízo da proteção integral de que trata esta Lei, assegurando-se-lhes, por lei ou por outros meios, todas as oportunidades e facilidades, a fim de lhes facultar o desenvolvimento físico, mental, moral, espiritual e social, em condições de liberdade e de dignidade. Parágrafo único. Os direitos enunciados nesta Lei aplicam-se a todas as crianças e adolescentes, sem discriminação de nascimento, situação familiar, idade, sexo, raça, etnia ou cor, religião ou crença, deficiência, condição pessoal de desenvolvimento e aprendizagem, condição econômica, ambiente social, região e local de moradia ou outra condição que diferencie as pessoas, as famílias ou a comunidade em que vivem.',
 '1990-07-13', null, 60, 469),
('ECA — art. 4º (caput) — Disposições Preliminares',
 'É dever da família, da comunidade, da sociedade em geral e do poder público assegurar, com absoluta prioridade, a efetivação dos direitos referentes à vida, à saúde, à alimentação, à educação, ao esporte, ao lazer, à profissionalização, à cultura, à dignidade, ao respeito, à liberdade, à natureza e à convivência familiar e comunitária.',
 null, null, 60, 469),
('ECA — art. 5º — Disposições Preliminares',
 'Nenhuma criança ou adolescente será objeto de qualquer forma de negligência, discriminação, exploração, violência, crueldade e opressão, punido na forma da lei qualquer atentado, por ação ou omissão, aos seus direitos fundamentais.',
 '1990-07-13', null, 60, 469),
('ECA — art. 6º — Disposições Preliminares',
 'Na interpretação desta Lei levar-se-á em conta os fins sociais e as exigências do bem comum, os direitos e deveres individuais e coletivos, e a condição peculiar da criança e do adolescente como pessoas em desenvolvimento.',
 '1990-07-13', null, 60, 469)
on conflict (referencia) do update set
    texto = excluded.texto,
    vigencia_de = excluded.vigencia_de,
    vigencia_ate = excluded.vigencia_ate,
    id_materia = excluded.id_materia,
    id_topico = excluded.id_topico;
