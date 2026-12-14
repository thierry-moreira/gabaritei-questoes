"""Testes das funções puras do motor do Edital em Questões v2."""

import os
import random
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

os.environ.setdefault('FLASK_SECRET_KEY', 'teste-edital-fase-2')

from services import edital_algoritmo as algo


def _itens_pool(
    papel,
    quantidade,
    *,
    id_inicial,
    id_materia=1,
    id_topico=1,
    base=100.0,
    ultima='2026-01-01T12:00:00Z',
):
    return [
        {
            'id_questao': id_inicial + indice,
            'id_materia': id_materia,
            'id_topico': id_topico,
            'prioridade_base': base - indice,
            'ultima_tentativa_em': ultima,
            'papel_original': papel,
        }
        for indice in range(quantidade)
    ]


class TestPesosIncidencia(unittest.TestCase):
    def test_share_laplace_suaviza_e_soma_cem(self):
        self.assertEqual(algo.share_laplace([8, 2]), [75.0, 25.0])
        shares = algo.share_laplace([0, 0, 0])
        self.assertEqual(len(shares), 3)
        self.assertAlmostEqual(sum(shares), 100.0, places=1)
        self.assertEqual(algo.share_laplace([]), [])

    def test_importancia_manual_normaliza_e_marca_origem(self):
        itens = algo.normalizar_importancias(
            [
                {'id': 1, 'peso_manual': 3, 'incidencia': 0},
                {'id': 2, 'peso_manual': 1, 'incidencia': 0},
            ]
        )

        self.assertEqual([item['importancia'] for item in itens], [75.0, 25.0])
        self.assertEqual([item['origem_peso'] for item in itens], ['manual', 'manual'])

    def test_importancia_sem_manual_usa_incidencia_com_laplace(self):
        itens = algo.normalizar_importancias(
            [
                {'id': 1, 'incidencia': 9},
                {'id': 2, 'incidencia': 1},
            ]
        )

        self.assertEqual([item['importancia'] for item in itens], [83.33, 16.67])
        self.assertEqual([item['origem_peso'] for item in itens], ['incidencia', 'incidencia'])

    def test_importancia_manual_sobrescreve_incidencia_do_item(self):
        itens = algo.normalizar_importancias(
            [
                {'id': 1, 'peso_manual': 90, 'incidencia': 0},
                {'id': 2, 'peso_manual': 10, 'incidencia': 1000},
            ]
        )

        self.assertEqual([item['importancia'] for item in itens], [90.0, 10.0])
        self.assertEqual([item['origem_peso'] for item in itens], ['manual', 'manual'])

    def test_importancia_uniforme_quando_nao_ha_incidencia_nem_manual(self):
        itens = algo.normalizar_importancias(
            [{'id': 1, 'incidencia': 0}, {'id': 2, 'incidencia': 0}]
        )

        self.assertEqual([item['importancia'] for item in itens], [50.0, 50.0])
        self.assertEqual(itens[0]['origem_peso'], 'uniforme')

    def test_importancia_zero_manual_zera_todos_os_itens(self):
        itens = algo.normalizar_importancias(
            [
                {'id': 1, 'peso_manual': 0, 'incidencia': 10},
                {'id': 2, 'peso_manual': 0, 'incidencia': 10},
            ]
        )

        self.assertEqual([item['importancia'] for item in itens], [0.0, 0.0])

    def test_importancia_rejeita_peso_manual_negativo(self):
        with self.assertRaises(ValueError):
            algo.normalizar_importancias(
                [{'id': 1, 'peso_manual': -1, 'incidencia': 0}]
            )

    def test_percentual_limita_e_trata_total_zero(self):
        self.assertEqual(algo.percentual(5, 10), 50.0)
        self.assertEqual(algo.percentual(20, 10), 100.0)
        self.assertEqual(algo.percentual(-5, 10), 0.0)
        self.assertEqual(algo.percentual(5, 0), 0.0)
        self.assertEqual(algo.percentual_conclusao(2, 8), 25.0)

    def test_rotulo_prioridade_usa_as_faixas_do_dashboard(self):
        self.assertEqual(algo.rotulo_prioridade(80), 'alta')
        self.assertEqual(algo.rotulo_prioridade(79.99), 'media')
        self.assertEqual(algo.rotulo_prioridade(50), 'media')
        self.assertEqual(algo.rotulo_prioridade(49.99), 'baixa')


class TestRevisao(unittest.TestCase):
    AGORA = datetime(2026, 1, 10, 12, 0, tzinfo=timezone.utc)

    def test_erro_vence_no_intervalo_curto(self):
        situacao = algo.situacao_revisao(
            '2026-01-06T12:00:00Z',
            False,
            agora=self.AGORA,
        )
        self.assertEqual(situacao['estado'], 'revisao')
        self.assertEqual(situacao['dias'], 4)
        self.assertTrue(situacao['vencida'])

    def test_acerto_recente_fica_em_dia(self):
        situacao = algo.situacao_revisao(
            '2026-01-05T12:00:00Z',
            True,
            agora=self.AGORA,
        )
        self.assertEqual(situacao['estado'], 'em_dia')
        self.assertFalse(situacao['vencida'])

    def test_acerto_antigo_vence_no_intervalo_longo(self):
        situacao = algo.situacao_revisao(
            '2026-01-01T12:00:00Z',
            True,
            agora=self.AGORA,
        )
        self.assertEqual(situacao['estado'], 'revisao')
        self.assertEqual(situacao['dias'], 9)

    def test_sem_tentativa_e_inedita(self):
        situacao = algo.situacao_revisao(None, None, agora=self.AGORA)
        self.assertEqual(situacao, {'estado': 'inedita', 'dias': None, 'vencida': False})

    def test_data_futura_nao_gera_dias_negativos(self):
        situacao = algo.situacao_revisao(
            '2026-01-12T12:00:00Z',
            True,
            agora=self.AGORA,
        )
        self.assertEqual(situacao['dias'], 0)
        self.assertEqual(situacao['estado'], 'em_dia')

    def test_aceita_datetime_aware_e_normaliza_para_utc(self):
        data = datetime(2026, 1, 6, 9, 0, tzinfo=timezone.utc)
        situacao = algo.situacao_revisao(data, False, agora=self.AGORA)
        self.assertEqual(situacao['dias'], 4)


class TestMetaEEstados(unittest.TestCase):
    def test_meta_de_topico_novo_e_limitada_pelo_banco(self):
        self.assertEqual(algo.calcular_meta_topico(0, 0, None), 20)
        self.assertEqual(algo.calcular_meta_topico(0, 0, 3), 3)
        self.assertEqual(algo.calcular_meta_topico(0, 0, 0), 0)

    def test_meta_mantem_formula_legada(self):
        self.assertEqual(algo.calcular_meta_topico(10, 10, None), 10)
        self.assertEqual(algo.calcular_meta_topico(10, 0, None), 30)
        self.assertEqual(algo.calcular_meta_topico(10, 4, None), 25)
        self.assertEqual(algo.calcular_meta_topico(10, 6, None), 20)
        self.assertEqual(algo.calcular_meta_topico(10, 8, None), 15)

    def test_meta_nunca_pede_mais_que_o_banco_restante(self):
        self.assertEqual(algo.calcular_meta_topico(10, 10, 10), 0)
        self.assertEqual(algo.calcular_meta_topico(9, 9, 10), 1)
        self.assertEqual(algo.calcular_meta_topico(2, 0, 10), 8)

    def test_dominio_exige_cobertura_alem_de_acerto(self):
        estado = algo.estado_topico(10, 10, 100)
        self.assertFalse(estado['dominado'])
        self.assertFalse(estado['banco_esgotado'])
        self.assertEqual(estado['estado'], 'em_estudo')
        self.assertEqual(estado['cobertura'], 10.0)

    def test_dominado_e_banco_esgotado_sao_flags_distintas(self):
        estado = algo.estado_topico(10, 9, 10)
        self.assertTrue(estado['dominado'])
        self.assertTrue(estado['banco_esgotado'])
        self.assertEqual(estado['estado'], 'dominado')

        estado = algo.estado_topico(10, 5, 10)
        self.assertFalse(estado['dominado'])
        self.assertTrue(estado['banco_esgotado'])
        self.assertEqual(estado['estado'], 'banco_esgotado')

    def test_banco_pequeno_ajusta_minimo_de_tentativas(self):
        estado = algo.estado_topico(5, 4, 5)
        self.assertTrue(estado['dominado'])
        self.assertTrue(estado['banco_esgotado'])

    def test_topicos_sem_questoes_ou_sem_tentativas(self):
        estado = algo.estado_topico(0, 0, 0)
        self.assertEqual(estado['estado'], 'sem_questoes')
        self.assertEqual(estado['meta'], 0)

        estado = algo.estado_topico(0, 0, 10)
        self.assertEqual(estado['estado'], 'sem_tentativas')
        self.assertEqual(estado['meta'], 10)

    def test_estado_em_estudo_calcula_meta_com_banco_restante(self):
        estado = algo.estado_topico(3, 1, 10)
        self.assertEqual(estado['estado'], 'em_estudo')
        self.assertEqual(estado['meta'], 7)


class TestCotas(unittest.TestCase):
    def _materias(self):
        return [
            {
                'id_edital_materia': 1,
                'importancia': 50,
                'taxa': 0,
                'cobertura': 0,
                'capacidade': 100,
            },
            {
                'id_edital_materia': 2,
                'importancia': 30,
                'taxa': 0,
                'cobertura': 0,
                'capacidade': 100,
            },
            {
                'id_edital_materia': 3,
                'importancia': 20,
                'taxa': 0,
                'cobertura': 0,
                'capacidade': 100,
            },
        ]

    def test_cotas_proporcionais_com_minimo_por_materia(self):
        cotas = algo.distribuir_cotas(self._materias(), 10)

        self.assertEqual([item['cota'] for item in cotas], [5, 3, 2])
        self.assertEqual(sum(item['cota'] for item in cotas), 10)
        self.assertTrue(all(item['cota'] >= 1 for item in cotas))

    def test_cotas_respeitam_capacidade_e_redistribuem(self):
        itens = [
            {
                'id_edital_materia': 1,
                'importancia': 90,
                'taxa': 0,
                'cobertura': 0,
                'capacidade': 2,
            },
            {
                'id_edital_materia': 2,
                'importancia': 10,
                'taxa': 0,
                'cobertura': 0,
                'capacidade': 100,
            },
        ]

        cotas = algo.distribuir_cotas(itens, 10)

        self.assertEqual([item['cota'] for item in cotas], [2, 8])
        self.assertEqual(cotas[0]['capacidade'], 2)

    def test_cotas_quando_vagas_sao_menores_que_materias(self):
        itens = [
            {'id_edital_materia': 1, 'importancia': 90, 'capacidade': 100},
            {'id_edital_materia': 2, 'importancia': 10, 'capacidade': 100},
            {'id_edital_materia': 3, 'importancia': 5, 'capacidade': 100},
        ]

        cotas = algo.distribuir_cotas(itens, 2)

        self.assertEqual([item['cota'] for item in cotas], [1, 1, 0])
        self.assertEqual(sum(item['cota'] for item in cotas), 2)

    def test_cotas_ignoram_materia_sem_capacidade_ou_inelegivel(self):
        itens = [
            {
                'id_edital_materia': 1,
                'importancia': 50,
                'capacidade': 0,
            },
            {
                'id_edital_materia': 2,
                'importancia': 50,
                'capacidade': 10,
                'elegivel': False,
            },
        ]

        cotas = algo.distribuir_cotas(itens, 5)

        self.assertEqual([item['cota'] for item in cotas], [0, 0])
        self.assertEqual(sum(item['cota'] for item in cotas), 0)

    def test_cotas_com_pesos_zero_dividem_igualmente(self):
        itens = [
            {'id_edital_materia': 1, 'importancia': 0, 'capacidade': 100},
            {'id_edital_materia': 2, 'importancia': 0, 'capacidade': 100},
        ]

        cotas = algo.distribuir_cotas(itens, 6, minimo_por_materia=0)

        self.assertEqual([item['cota'] for item in cotas], [3, 3])

    def test_cotas_nunca_passam_do_total_de_vagas(self):
        itens = self._materias()
        for vagas in (0, 1, 2, 7, 250):
            cotas = algo.distribuir_cotas(itens, vagas)
            self.assertLessEqual(sum(item['cota'] for item in cotas), vagas)


class TestSessaoMista(unittest.TestCase):
    def test_sessao_60_20_20_intercala_papeis(self):
        prioridade = _itens_pool('prioridade', 100, id_inicial=1)
        revisao = _itens_pool('revisao', 100, id_inicial=1001)
        cobertura = _itens_pool('cobertura', 100, id_inicial=2001)

        sessao = algo.montar_sessao_mista(
            prioridade,
            revisao,
            cobertura,
            10,
            rng=random.Random(7),
        )

        papeis = [item['papel'] for item in sessao]
        self.assertEqual(
            papeis,
            [
                'prioridade',
                'revisao',
                'prioridade',
                'cobertura',
                'prioridade',
                'prioridade',
                'revisao',
                'prioridade',
                'cobertura',
                'prioridade',
            ],
        )
        self.assertEqual(len({item['id_questao'] for item in sessao}), 10)
        self.assertEqual(papeis.count('prioridade'), 6)
        self.assertEqual(papeis.count('revisao'), 2)
        self.assertEqual(papeis.count('cobertura'), 2)

    def test_sessao_redistribui_quando_um_papel_esta_vazio(self):
        revisao = _itens_pool('revisao', 100, id_inicial=1001)
        cobertura = _itens_pool('cobertura', 100, id_inicial=2001)

        sessao = algo.montar_sessao_mista(
            [], revisao, cobertura, 10, rng=random.Random(3)
        )

        papeis = [item['papel'] for item in sessao]
        self.assertEqual(len(sessao), 10)
        self.assertNotIn('prioridade', papeis)
        self.assertEqual(papeis.count('revisao'), 5)
        self.assertEqual(papeis.count('cobertura'), 5)

    def test_sessao_respeita_capacidade_do_papel(self):
        prioridade = _itens_pool('prioridade', 2, id_inicial=1)
        revisao = _itens_pool('revisao', 100, id_inicial=1001)
        cobertura = _itens_pool('cobertura', 100, id_inicial=2001)

        sessao = algo.montar_sessao_mista(
            prioridade,
            revisao,
            cobertura,
            10,
            rng=random.Random(5),
        )

        papeis = [item['papel'] for item in sessao]
        self.assertEqual(len(sessao), 10)
        self.assertEqual(papeis.count('prioridade'), 2)
        self.assertEqual(papeis.count('revisao') + papeis.count('cobertura'), 8)
        self.assertEqual(len({item['id_questao'] for item in sessao}), 10)

    def test_sessao_deduplica_questao_entre_papeis(self):
        prioridade = [{'id_questao': 1, 'prioridade_base': 10}]
        revisao = [{'id_questao': 1, 'prioridade_base': 5}]
        cobertura = [{'id_questao': 1, 'prioridade_base': 1}]

        sessao = algo.montar_sessao_mista(prioridade, revisao, cobertura, 1)

        self.assertEqual(len(sessao), 1)
        self.assertEqual(sessao[0]['id_questao'], 1)
        self.assertEqual(sessao[0]['papel'], 'prioridade')

    def test_sessao_com_foco_filtra_materia_e_topico(self):
        def pool(materia, topico, inicial):
            itens = _itens_pool(
                'prioridade',
                5,
                id_inicial=inicial,
                id_materia=materia,
                id_topico=topico,
            )
            return itens

        prioridade = pool(1, 1, 1) + pool(2, 2, 100)
        revisao = pool(1, 1, 200) + pool(2, 2, 300)
        cobertura = pool(1, 1, 400) + pool(2, 2, 500)

        sessao = algo.montar_sessao_mista(
            prioridade,
            revisao,
            cobertura,
            10,
            foco={'id_materia': 2, 'id_topico': 2},
            rng=random.Random(1),
        )

        self.assertTrue(sessao)
        self.assertTrue(all(item['id_materia'] == 2 for item in sessao))
        self.assertTrue(all(item['id_topico'] == 2 for item in sessao))

    def test_sessao_maior_que_o_pool_devolve_tudo_sem_repetir(self):
        prioridade = _itens_pool('prioridade', 2, id_inicial=1)
        revisao = _itens_pool('revisao', 1, id_inicial=1001)
        cobertura = _itens_pool('cobertura', 1, id_inicial=2001)

        sessao = algo.montar_sessao_mista(
            prioridade, revisao, cobertura, 10, rng=random.Random(1)
        )

        self.assertEqual(len(sessao), 4)
        self.assertEqual(
            len({item['id_questao'] for item in sessao}),
            4,
        )

    def test_sessao_sem_candidatos_ou_tamanho_invalido_e_vazia(self):
        itens = _itens_pool('prioridade', 3, id_inicial=1)
        self.assertEqual(algo.montar_sessao_mista(itens, [], [], 0), [])
        self.assertEqual(algo.montar_sessao_mista(itens, [], [], -1), [])
        self.assertEqual(algo.montar_sessao_mista([], [], [], 10), [])

    def test_sessao_ordena_revisao_pela_tentativa_mais_antiga(self):
        revisao = [
            {
                'id_questao': 2,
                'prioridade_base': 100,
                'ultima_tentativa_em': '2026-01-05T12:00:00Z',
            },
            {
                'id_questao': 1,
                'prioridade_base': 1,
                'ultima_tentativa_em': '2026-01-01T12:00:00Z',
            },
        ]

        sessao = algo.montar_sessao_mista(
            [], revisao, [], 1, rng=random.Random(1)
        )

        self.assertEqual(sessao[0]['id_questao'], 1)

    def test_sessao_nao_forma_blocos_de_um_unico_papel(self):
        prioridade = _itens_pool('prioridade', 100, id_inicial=1)
        revisao = _itens_pool('revisao', 100, id_inicial=1001)
        cobertura = _itens_pool('cobertura', 100, id_inicial=2001)

        sessao = algo.montar_sessao_mista(
            prioridade, revisao, cobertura, 10, rng=random.Random(9)
        )
        papeis = [item['papel'] for item in sessao]

        maior_sequencia = 1
        sequencia = 1
        for anterior, atual in zip(papeis, papeis[1:]):
            if atual == anterior:
                sequencia += 1
                maior_sequencia = max(maior_sequencia, sequencia)
            else:
                sequencia = 1
        self.assertLessEqual(maior_sequencia, 2)


if __name__ == '__main__':
    unittest.main()


