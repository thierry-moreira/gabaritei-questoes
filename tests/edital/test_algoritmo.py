import random
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from services import edital_algoritmo as algo
from services import edital_config as cfg

AGORA = datetime(2026, 12, 14, 12, tzinfo=timezone.utc)


def topico(i=1, materia=1, **kw):
    base = dict(id_topico=i, id_materia=materia, id_edital_materia=materia,
        nome_topico=f"T{i}", resolvidas=0, acertadas_pond=0, resolvidas_pond=0,
        erros_pendentes=0, importancia=1/3, ultimo_estudo=AGORA)
    base.update(kw)
    return base


class ImportanciaTest(unittest.TestCase):
    def test_sem_dados_usa_pesos_iguais(self):
        imp = algo.calcular_importancia_materias([{"id_materia": 1}, {"id_materia": 2}], [])
        self.assertEqual(imp, {1: .5, 2: .5})

    def test_quantidade_bloco_e_pontos(self):
        materias = [{"id_materia": 1, "qtd_questoes": 20, "pontos_por_questao": 2, "id_edital_bloco": 9}, {"id_materia": 2, "qtd_questoes": 20}]
        imp = algo.calcular_importancia_materias(materias, [{"id_edital_bloco": 9, "peso": 2}])
        self.assertAlmostEqual(imp[1], .8)
        self.assertAlmostEqual(imp[2], .2)
        self.assertAlmostEqual(sum(imp.values()), 1)

    def test_preenchimento_parcial_pela_media(self):
        imp = algo.calcular_importancia_materias([{"id_materia": 1, "qtd_questoes": 10}, {"id_materia": 2, "qtd_questoes": 30}, {"id_materia": 3}], [])
        self.assertAlmostEqual(imp[1], 1/6)
        self.assertAlmostEqual(imp[2], .5)
        self.assertAlmostEqual(imp[3], 1/3)

    def test_manual_substitui_calculado(self):
        imp = algo.calcular_importancia_materias([{"id_materia": 1, "qtd_questoes": 100, "peso_manual": 1}, {"id_materia": 2, "qtd_questoes": 1, "peso_manual": 3}], [])
        self.assertEqual(imp, {1: .25, 2: .75})

    def test_incidencia_laplace_e_importancia_da_materia(self):
        materias = [{"id_materia": 1, "qtd_questoes": 1}, {"id_materia": 2, "qtd_questoes": 1}]
        im = algo.calcular_importancia_materias(materias, [])
        topicos = [{"id_topico": 10, "id_materia": 1}, {"id_topico": 11, "id_materia": 1}, {"id_topico": 20, "id_materia": 2}]
        inc = [{"id_topico": 10, "n_total_topico": 9}, {"id_topico": 11, "n_total_topico": 1}, {"id_topico": 20, "n_total_topico": 0}]
        it = algo.calcular_importancia_topicos(topicos, inc, im)
        self.assertAlmostEqual(it[10], .5 * 10/12)
        self.assertAlmostEqual(it[11], .5 * 2/12)
        self.assertAlmostEqual(it[20], .5)
        self.assertAlmostEqual(sum(it.values()), 1)

    def test_incidencia_alvo_e_fallback_abaixo_de_vinte(self):
        topicos = [{"id_topico": 10, "id_materia": 1}, {"id_topico": 11, "id_materia": 1}]
        im = {1: 1.0}
        alvo = [{"id_topico": 10, "n_banca_alvo": 15, "n_total_topico": 90, "n_total_materia_alvo": 20}, {"id_topico": 11, "n_banca_alvo": 5, "n_total_topico": 10, "n_total_materia_alvo": 20}]
        it = algo.calcular_importancia_topicos(topicos, alvo, im)
        self.assertAlmostEqual(it[10], 16/22)
        baixo = [dict(x, n_total_materia_alvo=19) for x in alvo]
        it = algo.calcular_importancia_topicos(topicos, baixo, im)
        self.assertAlmostEqual(it[10], 91/102)

    def test_peso_manual_do_topico(self):
        it = algo.calcular_importancia_topicos([{"id_topico": 10, "id_materia": 1, "peso_manual": 3}, {"id_topico": 11, "id_materia": 1, "peso_manual": 1}], [], {1: 1})
        self.assertEqual(it, {10: .75, 11: .25})


class NecessidadeTest(unittest.TestCase):
    def test_dominio_prior_e_amostras(self):
        self.assertEqual(algo.calcular_dominio(0, 0), .5)
        self.assertEqual(algo.calcular_dominio(1, 1), .6)
        self.assertEqual(algo.calcular_dominio(0, 1), .4)
        self.assertAlmostEqual(algo.calcular_dominio(98, 100), .9615384615)

    def test_decaimento_trinta_dias(self):
        self.assertEqual(algo.peso_resposta_temporal(0), 1)
        self.assertEqual(algo.peso_resposta_temporal(30), .5)
        self.assertEqual(algo.peso_resposta_temporal(60), .25)

    def test_topico_novo_soma_sinais_de_cobertura_e_recencia(self):
        self.assertAlmostEqual(algo.calcular_necessidade(topico(ultimo_estudo=None), AGORA), .65)

    def test_quatro_sinais_e_teto(self):
        d = topico(resolvidas=0, acertadas_pond=0, resolvidas_pond=0, erros_pendentes=20, ultimo_estudo=None)
        self.assertAlmostEqual(algo.calcular_necessidade(d, AGORA), .75)
        d.update(resolvidas_pond=0, acertadas_pond=0, erros_pendentes=20)
        self.assertLessEqual(algo.calcular_necessidade(d, AGORA), 1)

    def test_prioridade_tem_piso(self):
        self.assertAlmostEqual(algo.calcular_prioridade(.2, 0), .02)
        self.assertAlmostEqual(algo.calcular_prioridade(.2, .5), .12)


class CicloTest(unittest.TestCase):
    def test_tamanho_e_minimo_das_cotas(self):
        materias = [{"id_materia": 1, "importancia": .7}, {"id_materia": 2, "importancia": .3}]
        cotas = algo.calcular_cotas_ciclo(materias, {1: .2, 2: .8}, 6)
        self.assertEqual(sum(cotas.values()), 60)
        self.assertTrue(all(v >= 3 for v in cotas.values()))
        self.assertEqual(algo.tamanho_ciclo(1), 60)
        self.assertEqual(algo.tamanho_ciclo(100), 600)

    def test_percentual_limita_feitas_a_cota(self):
        self.assertAlmostEqual(algo.percentual_ciclo({1: 3, 2: 3}, {1: 9, 2: 1}), 2/3*100)
        self.assertEqual(algo.percentual_ciclo({}, {}), 0)


class SelecaoTest(unittest.TestCase):
    def setUp(self):
        self.config = algo.ConfigEdital()
        self.desempenhos = [topico(i, importancia=1/3, erros_pendentes=1) for i in (1, 2, 3)]

    def escolher(self, dados=None, estado=None, cotas=None, seed=7, config=None):
        return algo.escolher_proxima(estado or {}, self.desempenhos if dados is None else dados,
            cotas if cotas is not None else {1: 100}, config or self.config, random.Random(seed), AGORA)

    def test_proporcao_em_amostra_grande_com_seed(self):
        contagens = {"prioridade": 0, "revisao": 0, "cobertura": 0}
        rng = random.Random(20261214)
        for _ in range(12000):
            escolha = algo.escolher_proxima({}, self.desempenhos, {1: 100}, self.config, rng, AGORA)
            contagens[escolha.categoria] += 1
        # Tolerância explícita: ± 1,5 ponto percentual nesta seed/amostra.
        self.assertAlmostEqual(contagens["prioridade"] / 12000, .60, delta=.015)
        self.assertAlmostEqual(contagens["revisao"] / 12000, .20, delta=.015)
        self.assertAlmostEqual(contagens["cobertura"] / 12000, .20, delta=.015)

    def test_nunca_mais_de_tres_seguidas_do_mesmo_topico(self):
        dados = [topico(1, importancia=.5, erros_pendentes=1), topico(2, importancia=.5, erros_pendentes=1)]
        rng = random.Random(9); ultimos = []; sequencia = []
        for _ in range(100):
            escolha = algo.escolher_proxima({"ultimos_topicos": ultimos}, dados, {1: 100}, self.config, rng, AGORA)
            self.assertIsNotNone(escolha)
            sequencia.append(escolha.id_topico); ultimos = (ultimos + [escolha.id_topico])[-3:]
        maior = atual = 1
        for a, b in zip(sequencia, sequencia[1:]):
            atual = atual + 1 if a == b else 1; maior = max(maior, atual)
        self.assertLessEqual(maior, 3)

    def test_topico_parado_mais_de_21_dias_e_forcado(self):
        dados = [topico(1, ultimo_estudo=AGORA - timedelta(days=22)), topico(2)]
        for seed in range(20):
            escolha = self.escolher(dados, seed=seed)
            self.assertEqual(escolha.id_topico, 1)
            self.assertEqual(escolha.categoria, "cobertura")
            self.assertTrue(escolha.motivo["forcado_por_recencia"])

    def test_materia_sem_cota_nao_e_sorteada_como_prioridade(self):
        dados = [topico(resolvidas=5, erros_pendentes=0)]
        config = algo.ConfigEdital(fatia_prioridade=1, fatia_revisao=0, fatia_cobertura=0)
        self.assertIsNone(self.escolher(dados, cotas={1: 0}, config=config))

    def test_foco_e_estado_vazio(self):
        estado = {"foco": {"id_topico": 2}}
        self.assertEqual(self.escolher(estado=estado).id_topico, 2)
        self.assertIsNone(self.escolher(dados=[]))

    def test_motivo_estruturado(self):
        escolha = self.escolher()
        self.assertIn("importancia", escolha.motivo)
        self.assertIn("dominio", escolha.motivo)
        self.assertIn("dias_sem_estudar", escolha.motivo)
        self.assertIn("erros_pendentes", escolha.motivo)
        self.assertEqual(escolha.para_dict()["id_topico"], escolha.id_topico)


class ProvaTest(unittest.TestCase):
    def test_sem_data_mantem_padrao(self):
        fase = algo.fase_planejamento(None, AGORA)
        self.assertEqual(fase["mix"], (.6, .2, .2))

    def test_fases_previsiveis(self):
        self.assertEqual(algo.fase_planejamento("2027-03-01", AGORA)["fase"], "cobertura")
        self.assertEqual(algo.fase_planejamento("2027-01-01", AGORA)["fase"], "reforco")
        self.assertEqual(algo.fase_planejamento("2026-12-20", AGORA)["fase"], "revisao_final")


if __name__ == "__main__": unittest.main()

