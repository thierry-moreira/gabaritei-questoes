"""Testes da Fase 3: casos de uso de catálogo, modelo e criação (sem banco)."""

import os
import sys
import unittest
from unittest.mock import MagicMock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

os.environ.setdefault('FLASK_SECRET_KEY', 'teste-edital-fase-3-servico')

from services import edital_service as servico


def _repo_fake():
    repo = MagicMock()
    repo.listar_editais.return_value = []
    repo.obter_catalogo.return_value = {'materias': [], 'topicos': []}
    repo.listar_bancas.return_value = []
    return repo


def _catalogo_fixture():
    return {
        'materias': [
            {
                'id_materia': 2,
                'nome_materia': 'Português',
                'total_questoes': 120,
                'topicos_com_questoes': 2,
            },
            {
                'id_materia': 1,
                'nome_materia': 'Direito',
                'total_questoes': 30,
                'topicos_com_questoes': 1,
            },
            {
                'id_materia': 2,
                'nome_materia': 'Português duplicado',
                'total_questoes': 0,
                'topicos_com_questoes': 0,
            },
        ],
        'topicos': [
            {
                'id_topico': 20,
                'id_materia': 2,
                'nome_topico': 'Crase',
                'total_questoes': 70,
            },
            {
                'id_topico': 21,
                'id_materia': 2,
                'nome_topico': 'Concordância',
                'total_questoes': 50,
            },
            {
                'id_topico': 10,
                'id_materia': 1,
                'nome_topico': 'Constituição',
                'total_questoes': 30,
            },
            {
                'id_topico': 99,
                'id_materia': 404,
                'nome_topico': 'Órfão',
                'total_questoes': 5,
            },
        ],
    }


class TestCatalogo(unittest.TestCase):
    def test_agrupa_topicos_por_materia_e_ignora_duplicatas(self):
        repo = _repo_fake()
        repo.obter_catalogo.return_value = _catalogo_fixture()

        catalogo = servico.obter_catalogo(7, repo=repo)

        self.assertEqual(catalogo['total_materias'], 2)
        self.assertEqual(catalogo['total_topicos'], 3)
        portugues = catalogo['materias'][0]
        self.assertEqual(portugues['nome_materia'], 'Português')
        self.assertEqual(
            [topico['id_topico'] for topico in portugues['topicos']],
            [20, 21],
        )

    def test_topicos_de_materia_inexistente_sao_descartados(self):
        repo = _repo_fake()
        repo.obter_catalogo.return_value = _catalogo_fixture()

        catalogo = servico.obter_catalogo(7, repo=repo)

        ids = [
            topico['id_topico']
            for materia in catalogo['materias']
            for topico in materia['topicos']
        ]
        self.assertNotIn(99, ids)

    def test_catalogo_vazio_e_tolerado(self):
        repo = _repo_fake()

        catalogo = servico.obter_catalogo(7, repo=repo)

        self.assertEqual(catalogo['materias'], [])
        self.assertEqual(catalogo['total_topicos'], 0)

    def test_listar_bancas_filtra_nomes_vazios(self):
        repo = _repo_fake()
        repo.listar_bancas.return_value = [
            {'id_banca': 1, 'nome_banca': 'FGV'},
            {'id_banca': 2, 'nome_banca': '   '},
            {'id_banca': None, 'nome_banca': 'CEBRASPE'},
        ]

        bancas = servico.listar_bancas(repo=repo)

        self.assertEqual(bancas, [{'id_banca': 1, 'nome_banca': 'FGV'}])

    def test_dados_do_wizard_incluem_catalogo_bancas_e_editais(self):
        repo = _repo_fake()
        repo.listar_editais.return_value = [
            {'id_edital': 3, 'titulo': 'Modelo', 'status': 'ativo'}
        ]

        dados = servico.obter_dados_wizard(7, repo=repo)

        self.assertIn('catalogo', dados)
        self.assertIn('bancas', dados)
        self.assertEqual(dados['editais'][0]['id_edital'], 3)
        repo.listar_editais.assert_called_once_with(7)


class TestModelo(unittest.TestCase):
    def test_modelo_converte_pesos_e_ignora_materias_sem_topicos(self):
        repo = _repo_fake()
        repo.obter_estrutura_edital.return_value = {
            'titulo': 'Modelo',
            'banca_alvo_id': 5,
            'data_prova': '2026-06-01',
            'materias': [
                {
                    'id_materia': 1,
                    'peso_manual': '80.5',
                    'topicos': [
                        {'id_topico': 10, 'peso_manual': None},
                        {'id_topico': 11, 'peso_manual': 120},
                    ],
                },
                {'id_materia': 2, 'peso_manual': None, 'topicos': []},
            ],
        }

        modelo = servico.obter_modelo_edital(9, 7, repo=repo)

        self.assertEqual(modelo['id_edital'], 9)
        self.assertEqual(modelo['banca_alvo_id'], 5)
        self.assertEqual(modelo['data_prova'], '2026-06-01')
        self.assertEqual(len(modelo['materias']), 1)
        materia = modelo['materias'][0]
        self.assertEqual(materia['peso_manual'], 80.5)
        self.assertIsNone(materia['topicos'][0]['peso_manual'])
        self.assertEqual(materia['topicos'][1]['peso_manual'], 100.0)

    def test_modelo_inexistente_levanta_erro(self):
        repo = _repo_fake()
        repo.obter_estrutura_edital.return_value = None

        with self.assertRaises(servico.EditalNaoEncontrado):
            servico.obter_modelo_edital(9, 7, repo=repo)

    def test_modelo_sem_materias_levanta_erro(self):
        repo = _repo_fake()
        repo.obter_estrutura_edital.return_value = {
            'titulo': 'Vazio',
            'materias': [],
        }

        with self.assertRaises(servico.EditalNaoEncontrado):
            servico.obter_modelo_edital(9, 7, repo=repo)

    def test_modelo_exige_posse_consultando_repo_com_usuario(self):
        repo = _repo_fake()
        repo.obter_estrutura_edital.return_value = None

        with self.assertRaises(servico.EditalNaoEncontrado):
            servico.obter_modelo_edital(9, 7, repo=repo)

        repo.obter_estrutura_edital.assert_called_once_with(9, 7)


class TestCriacao(unittest.TestCase):
    def _dados(self, **alteracoes):
        dados = {
            'titulo': 'Polícia Federal 2026',
            'banca_alvo_id': 4,
            'data_prova': '2026-09-01',
            'materias': [
                {
                    'id_materia': 1,
                    'peso_manual': 80,
                    'topicos': [
                        {'id_topico': 10, 'peso_manual': '55.5'},
                        {'id_topico': 11},
                    ],
                },
                {
                    'id_materia': 2,
                    'topicos': [{'id_topico': 20, 'peso_manual': 0}],
                },
            ],
        }
        dados.update(alteracoes)
        return dados

    def test_criacao_normaliza_pesos_e_chama_repo_uma_vez(self):
        repo = _repo_fake()
        repo.criar_edital.return_value = 123

        resultado = servico.criar_edital(7, self._dados(), repo=repo)

        self.assertEqual(resultado['id_edital'], 123)
        self.assertEqual(resultado['materias'], 2)
        self.assertEqual(resultado['topicos'], 3)
        self.assertEqual(resultado['banca_alvo_id'], 4)
        self.assertEqual(resultado['data_prova'], '2026-09-01')

        argumentos = repo.criar_edital.call_args
        self.assertEqual(argumentos.args[0], 7)
        self.assertEqual(argumentos.args[1], 'Polícia Federal 2026')
        estrutura = argumentos.args[2]
        self.assertEqual(estrutura[0]['peso_manual'], 80.0)
        self.assertEqual(estrutura[0]['topicos'][0]['peso_manual'], 55.5)
        self.assertEqual(estrutura[1]['topicos'][0]['peso_manual'], 0.0)
        self.assertEqual(argumentos.kwargs['banca_alvo_id'], 4)

    def test_titulo_curto_e_rejeitado(self):
        repo = _repo_fake()

        with self.assertRaises(servico.DadosEditalInvalidos):
            servico.criar_edital(7, self._dados(titulo='ab'), repo=repo)

        repo.criar_edital.assert_not_called()

    def test_sem_materias_e_rejeitado(self):
        repo = _repo_fake()

        with self.assertRaises(servico.DadosEditalInvalidos):
            servico.criar_edital(7, self._dados(materias=[]), repo=repo)

        repo.criar_edital.assert_not_called()

    def test_materia_repetida_e_rejeitada(self):
        repo = _repo_fake()
        dados = self._dados()
        dados['materias'].append(
            {'id_materia': 1, 'topicos': [{'id_topico': 12}]}
        )

        with self.assertRaises(servico.DadosEditalInvalidos):
            servico.criar_edital(7, dados, repo=repo)

        repo.criar_edital.assert_not_called()

    def test_topico_repetido_na_mesma_materia_e_rejeitado(self):
        repo = _repo_fake()
        dados = self._dados()
        dados['materias'][0]['topicos'].append({'id_topico': 10})

        with self.assertRaises(servico.DadosEditalInvalidos):
            servico.criar_edital(7, dados, repo=repo)

        repo.criar_edital.assert_not_called()

    def test_peso_fora_da_escala_e_rejeitado(self):
        repo = _repo_fake()
        dados = self._dados()
        dados['materias'][0]['peso_manual'] = 101

        with self.assertRaises(servico.DadosEditalInvalidos):
            servico.criar_edital(7, dados, repo=repo)

        repo.criar_edital.assert_not_called()

    def test_data_invalida_e_rejeitada(self):
        repo = _repo_fake()

        with self.assertRaises(servico.DadosEditalInvalidos):
            servico.criar_edital(
                7, self._dados(data_prova='31/02/2026'), repo=repo
            )

        repo.criar_edital.assert_not_called()

    def test_banca_invalida_e_rejeitada(self):
        repo = _repo_fake()

        with self.assertRaises(servico.DadosEditalInvalidos):
            servico.criar_edital(7, self._dados(banca_alvo_id='x'), repo=repo)

        repo.criar_edital.assert_not_called()

    def test_topicos_sem_formato_de_objeto_sao_aceitos(self):
        repo = _repo_fake()
        repo.criar_edital.return_value = 5
        dados = self._dados()
        dados['materias'] = [{'id_materia': 1, 'topicos': [10, 11]}]

        servico.criar_edital(7, dados, repo=repo)

        estrutura = repo.criar_edital.call_args.args[2]
        self.assertEqual(
            [topico['id_topico'] for topico in estrutura[0]['topicos']],
            [10, 11],
        )


if __name__ == '__main__':
    unittest.main()
