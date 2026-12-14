"""Testes da Fase 4: casos de uso da sessão de estudo e do dashboard."""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

os.environ.setdefault('FLASK_SECRET_KEY', 'teste-edital-fase-4-service')

from services import edital_service


def _alternativas():
    return [
        {'id_alternativa': 11, 'letra': 'A', 'texto_alternativa': 'Um'},
        {'id_alternativa': 22, 'letra': 'B', 'texto_alternativa': 'Dois'},
    ]


class TestQuestaoEstudo(unittest.TestCase):
    def test_validar_posse_devolve_edital_do_aluno(self):
        repo = MagicMock()
        repo.obter_edital.return_value = {
            'id_edital': 1,
            'id_usuario': 7,
            'titulo': 'Edital teste',
        }

        edital = edital_service.validar_posse_edital(1, 7, repo=repo)

        self.assertEqual(edital['titulo'], 'Edital teste')
        repo.obter_edital.assert_called_once_with(1, 7)

    def test_validar_posse_rejeita_edital_de_outro_aluno(self):
        repo = MagicMock()
        repo.obter_edital.return_value = None

        with self.assertRaises(edital_service.EditalNaoEncontrado):
            edital_service.validar_posse_edital(1, 7, repo=repo)

    def test_obter_questao_anexa_alternativas(self):
        repo = MagicMock()
        repo.obter_questao_do_edital.return_value = {
            'questao': {'id_questao': 99, 'enunciado': 'Pergunta?'},
            'alternativas': _alternativas(),
        }

        dados = edital_service.obter_questao_estudo(1, 7, 99, repo=repo)

        self.assertEqual(dados['questao']['id_questao'], 99)
        self.assertEqual(
            dados['questao']['alternativas_questao'],
            _alternativas(),
        )
        repo.obter_questao_do_edital.assert_called_once_with(1, 7, 99)

    def test_obter_questao_sem_alternativas_levanta_erro(self):
        repo = MagicMock()
        repo.obter_questao_do_edital.return_value = {
            'questao': {'id_questao': 99},
            'alternativas': [],
        }

        with self.assertRaises(edital_service.QuestaoNaoEncontrada):
            edital_service.obter_questao_estudo(1, 7, 99, repo=repo)

    def test_obter_questao_fora_do_edital_levanta_erro(self):
        repo = MagicMock()
        repo.obter_questao_do_edital.return_value = None

        with self.assertRaises(edital_service.QuestaoNaoEncontrada):
            edital_service.obter_questao_estudo(1, 7, 99, repo=repo)


class TestResponderQuestao(unittest.TestCase):
    def setUp(self):
        self.questao = {
            'questao': {'id_questao': 99},
            'alternativas': _alternativas(),
        }

    def test_resolve_letra_para_id_sem_confiar_no_payload(self):
        with patch.object(
            edital_service, 'obter_questao_estudo', return_value=self.questao
        ), patch.object(
            edital_service,
            'registrar_resposta',
            return_value={'sucesso': True, 'correta': True},
        ) as registrar:
            resultado = edital_service.responder_questao(
                1,
                7,
                99,
                letra=' b ',
                request_id='550e8400-e29b-41d4-a716-446655440000',
                tempo_resposta_ms=1200,
            )

        self.assertTrue(resultado['sucesso'])
        argumentos, opcoes = registrar.call_args
        self.assertEqual(argumentos, (1, 7, 99, 22))
        self.assertEqual(
            opcoes['request_id'], '550e8400-e29b-41d4-a716-446655440000'
        )
        self.assertEqual(opcoes['tempo_resposta_ms'], 1200)
        self.assertIsNotNone(opcoes['repo'])

    def test_resolve_id_de_alternativa_do_edital(self):
        with patch.object(
            edital_service, 'obter_questao_estudo', return_value=self.questao
        ), patch.object(
            edital_service,
            'registrar_resposta',
            return_value={'sucesso': True},
        ) as registrar:
            edital_service.responder_questao(
                1, 7, 99, id_alternativa=11
            )

        self.assertEqual(registrar.call_args.args[3], 11)

    def test_letra_inexistente_nao_registra(self):
        with patch.object(
            edital_service, 'obter_questao_estudo', return_value=self.questao
        ), patch.object(
            edital_service, 'registrar_resposta'
        ) as registrar:
            with self.assertRaises(edital_service.DadosEditalInvalidos):
                edital_service.responder_questao(1, 7, 99, letra='Z')

        registrar.assert_not_called()

    def test_sem_alternativa_nao_registra(self):
        with patch.object(
            edital_service, 'obter_questao_estudo', return_value=self.questao
        ), patch.object(
            edital_service, 'registrar_resposta'
        ) as registrar:
            with self.assertRaises(edital_service.DadosEditalInvalidos):
                edital_service.responder_questao(1, 7, 99)

        registrar.assert_not_called()

    def test_id_de_alternativa_de_outra_questao_nao_registra(self):
        with patch.object(
            edital_service, 'obter_questao_estudo', return_value=self.questao
        ), patch.object(
            edital_service, 'registrar_resposta'
        ) as registrar:
            with self.assertRaises(edital_service.DadosEditalInvalidos):
                edital_service.responder_questao(
                    1, 7, 99, id_alternativa=999
                )

        registrar.assert_not_called()

    def test_letra_invalida_nao_registra(self):
        with patch.object(
            edital_service, 'obter_questao_estudo', return_value=self.questao
        ), patch.object(
            edital_service, 'registrar_resposta'
        ) as registrar:
            with self.assertRaises(edital_service.DadosEditalInvalidos):
                edital_service.responder_questao(1, 7, 99, letra='AB')

        registrar.assert_not_called()


class TestDashboard(unittest.TestCase):
    def _painel(self):
        return {
            'edital': {'id_edital': 1, 'titulo': 'Edital teste'},
            'geral': {'estado': 'em_andamento'},
            'materias': [],
            'topicos': [
                {
                    'id_topico': 1,
                    'nome_topico': 'Crase',
                    'nome_materia': 'Português',
                    'resolvidas': 4,
                    'taxa': 25,
                    'prioridade': 80,
                },
                {
                    'id_topico': 2,
                    'nome_topico': 'Pontuação',
                    'nome_materia': 'Português',
                    'resolvidas': 10,
                    'taxa': 70,
                    'prioridade': 90,
                },
                {
                    'id_topico': 3,
                    'nome_topico': 'Concordância',
                    'nome_materia': 'Português',
                    'resolvidas': 2,
                    'taxa': 10,
                    'prioridade': 99,
                },
                {
                    'id_topico': 4,
                    'nome_topico': 'Regência',
                    'nome_materia': 'Português',
                    'resolvidas': 5,
                    'taxa': 40,
                    'prioridade': 70,
                },
            ],
            'ranking': [{'id_topico': 1}],
            'banca_alvo_id': 2,
            'banca_nome': 'FGV',
        }

    def test_dashboard_reune_plano_e_pontos_de_atencao(self):
        plano = {
            'total_vagas': 40,
            'total_cotas': 35,
            'materias': [{'id_edital_materia': 1}],
        }
        with patch.object(
            edital_service, 'obter_painel', return_value=self._painel()
        ) as painel, patch.object(
            edital_service, 'calcular_plano_ciclo', return_value=plano
        ) as ciclo:
            dados = edital_service.obter_dashboard(
                1, 7, total_vagas=40, agora='2026-01-01'
            )

        self.assertEqual(dados['plano'], plano)
        self.assertEqual(dados['banca_nome'], 'FGV')
        self.assertEqual(
            [item['id_topico'] for item in dados['pontos_atencao']],
            [1, 4],
        )
        painel.assert_called_once()
        ciclo.assert_called_once()

    def test_dashboard_sem_pontos_de_atencao(self):
        painel = self._painel()
        painel['topicos'] = []
        with patch.object(
            edital_service, 'obter_painel', return_value=painel
        ), patch.object(
            edital_service,
            'calcular_plano_ciclo',
            return_value={'materias': []},
        ):
            dados = edital_service.obter_dashboard(1, 7)

        self.assertEqual(dados['pontos_atencao'], [])


if __name__ == '__main__':
    unittest.main()
