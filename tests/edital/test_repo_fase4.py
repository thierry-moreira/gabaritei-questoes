"""Testes da Fase 4: leitura de questão e alternativas do edital (sem banco)."""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

os.environ.setdefault('FLASK_SECRET_KEY', 'teste-edital-fase-4-repo')

from repositories import edital_repo


def _resultado(data):
    resposta = MagicMock()
    resposta.data = data
    return resposta


class TestRepositorioQuestao(unittest.TestCase):
    def _cliente(self):
        cliente = MagicMock()
        consulta = MagicMock()
        consulta.select.return_value = consulta
        consulta.eq.return_value = consulta
        consulta.order.return_value = consulta
        consulta.limit.return_value = consulta
        cliente.table.return_value = consulta
        return cliente, consulta

    def test_listar_alternativas_nao_seleciona_gabarito(self):
        cliente, consulta = self._cliente()
        executar = MagicMock(
            return_value=_resultado(
                [
                    {'id_alternativa': 2, 'letra': 'B', 'texto_alternativa': 'Dois'},
                    {'id_alternativa': 1, 'letra': 'A', 'texto_alternativa': 'Um'},
                ]
            )
        )

        alternativas = edital_repo.listar_alternativas(
            10, cliente=cliente, executar=executar
        )

        self.assertEqual([item['letra'] for item in alternativas], ['A', 'B'])
        consulta.select.assert_called_once_with(
            'id_alternativa, letra, texto_alternativa'
        )
        consulta.eq.assert_called_once_with('id_questao', 10)
        consulta.order.assert_called_once_with('letra')

    def test_listar_alternativas_tolera_resposta_vazia(self):
        cliente, _ = self._cliente()
        executar = MagicMock(return_value=_resultado(None))

        self.assertEqual(
            edital_repo.listar_alternativas(10, cliente=cliente, executar=executar),
            [],
        )

    def test_obter_questao_exige_posse_do_edital(self):
        with patch.object(edital_repo, 'obter_edital', return_value=None):
            resultado = edital_repo.obter_questao_do_edital(1, 7, 99)

        self.assertIsNone(resultado)

    def test_obter_questao_rejeita_materia_fora_do_edital(self):
        cliente, _ = self._cliente()
        executar = MagicMock(
            side_effect=[
                _resultado(
                    [
                        {
                            'id_questao': 99,
                            'id_materia': 5,
                            'id_topico': 50,
                            'resposta_correta': 'A',
                        }
                    ]
                ),
                _resultado([]),
            ]
        )

        with patch.object(
            edital_repo,
            'obter_edital',
            return_value={'id_edital': 1, 'id_usuario': 7},
        ):
            resultado = edital_repo.obter_questao_do_edital(
                1, 7, 99, cliente=cliente, executar=executar
            )

        self.assertIsNone(resultado)

    def test_obter_questao_rejeita_topico_fora_do_edital(self):
        cliente, _ = self._cliente()
        executar = MagicMock(
            side_effect=[
                _resultado(
                    [
                        {
                            'id_questao': 99,
                            'id_materia': 5,
                            'id_topico': 50,
                            'resposta_correta': 'A',
                        }
                    ]
                ),
                _resultado([{'id_edital_materia': 3}]),
                _resultado([]),
            ]
        )

        with patch.object(
            edital_repo,
            'obter_edital',
            return_value={'id_edital': 1, 'id_usuario': 7},
        ):
            resultado = edital_repo.obter_questao_do_edital(
                1, 7, 99, cliente=cliente, executar=executar
            )

        self.assertIsNone(resultado)

    def test_obter_questao_devolve_sem_gabarito(self):
        cliente, consulta = self._cliente()
        executar = MagicMock(
            side_effect=[
                _resultado(
                    [
                        {
                            'id_questao': 99,
                            'id_materia': 5,
                            'id_topico': 50,
                            'enunciado': 'Pergunta?',
                            'resposta_correta': 'A',
                            'comentario_gabarito': 'Segredo',
                        }
                    ]
                ),
                _resultado([{'id_edital_materia': 3}]),
                _resultado([{'id_edital_topico': 4}]),
                _resultado(
                    [
                        {
                            'id_alternativa': 1,
                            'letra': 'A',
                            'texto_alternativa': 'Certa',
                        }
                    ]
                ),
            ]
        )

        with patch.object(
            edital_repo,
            'obter_edital',
            return_value={'id_edital': 1, 'id_usuario': 7},
        ):
            dados = edital_repo.obter_questao_do_edital(
                1, 7, 99, cliente=cliente, executar=executar
            )

        self.assertEqual(dados['questao']['enunciado'], 'Pergunta?')
        self.assertNotIn('resposta_correta', dados['questao'])
        self.assertNotIn('comentario_gabarito', dados['questao'])
        self.assertEqual(dados['alternativas'][0]['letra'], 'A')
        colunas = consulta.select.call_args_list[0].args[0]
        self.assertNotIn('resposta_correta', colunas)
        self.assertNotIn('comentario_gabarito', colunas)

    def test_obter_questao_rejeita_questao_despublicada(self):
        cliente, _ = self._cliente()
        executar = MagicMock(return_value=_resultado([]))

        with patch.object(
            edital_repo,
            'obter_edital',
            return_value={'id_edital': 1, 'id_usuario': 7},
        ):
            resultado = edital_repo.obter_questao_do_edital(
                1, 7, 99, cliente=cliente, executar=executar
            )

        self.assertIsNone(resultado)

    def test_obter_questao_rejeita_id_invalido(self):
        with self.assertRaises(edital_repo.DadosEditalInvalidos):
            edital_repo.obter_questao_do_edital(1, 7, 0)


if __name__ == '__main__':
    unittest.main()
