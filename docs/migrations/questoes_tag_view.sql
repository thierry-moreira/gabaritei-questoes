-- ============================================================================
-- Projeta a tag das questões na view usada pelo app do aluno.
--
-- A coluna `questoes.tag` já existe, mas `view_questoes_completa` não a
-- projetava, impedindo o filtro do aluno de consultar a coluna diretamente.
-- A nova coluna fica ao final para manter a ordem e os tipos das colunas
-- existentes. A view continua security_invoker e mantém os grants atuais.
--
-- IDempotente: CREATE OR REPLACE VIEW adiciona `tag` ao final da projeção.
-- Não altera linhas, políticas RLS nem permissões.
-- ============================================================================

create or replace view public.view_questoes_completa
with (security_invoker = true)
as
select
    q.id_questao,
    q.enunciado,
    q.url_imagem,
    q.ordem_aleatoria,
    q.status,
    q.sugestao_novo_topico,
    tx.conteudo_texto as texto_base,
    tx.titulo_referencia,
    q.comentario_gabarito,
    q.id_subtopico,
    (
        select a.letra
        from public.alternativas_questao a
        where a.id_questao = q.id_questao
          and a.is_correct = true
        limit 1
    ) as resposta_correta,
    q.tipo_questao,
    c.nome_cargo,
    c.id_cargo,
    o.nome_orgao,
    o.id_orgao,
    m.nome_materia,
    m.id_materia,
    n.descritivo_nivel,
    n.id_nivel,
    p.ano,
    b.nome_banca,
    b.id_banca,
    t.nome_topico,
    t.id_topico,
    q.tag
from public.questoes q
left join public.textos_base tx on tx.id_texto = q.id_texto
left join public.subtopicos s on s.id_subtopico = q.id_subtopico
left join public.topicos t on t.id_topico = s.id_topico
left join public.materias m on m.id_materia = coalesce(s.id_materia, t.id_materia)
left join public.provas_origem p on p.id_prova = q.id_prova
left join public.cargos c on c.id_cargo = p.id_cargo
left join public.orgaos o on o.id_orgao = p.id_orgao
left join public.bancas b on b.id_banca = p.id_banca
left join public.niveis_escolaridade n on n.id_nivel = p.id_nivel;
