import os
import sys
import unittest
from unittest.mock import MagicMock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from progresso_caderno import (
    QUESTOES_POR_PAGINA,
    atualizar_progresso_apos_resposta,
    calcular_retomada,
    carregar_historico_caderno,
    normalizar_id_caderno,
    normalizar_ids,
    pagina_da_questao,
    questao_pertence_ao_caderno,
    total_paginas,
)

CADERNO = '00000000-0000-4000-8000-000000000001'


class TestRetomadaCaderno(unittest.TestCase):
    def test_primeira_nao_respondida(self):
        indice, questao = calcular_retomada([10, 11, 12, 13], [10, 11])
        self.assertEqual((indice, questao), (2, 12))

    def test_lacuna_mais_antiga_vence_resposta_nao_sequencial(self):
        indice, questao = calcular_retomada([10, 11, 12, 13], [10, 12, 13])
        self.assertEqual((indice, questao), (1, 11))

    def test_sem_respostas_retoma_primeira(self):
        self.assertEqual(calcular_retomada([10, 11], []), (0, 10))

    def test_todas_respondidas_retoma_ultima(self):
        self.assertEqual(calcular_retomada([10, 11, 12], [10, 11, 12]), (2, 12))

    def test_caderno_vazio(self):
        self.assertEqual(calcular_retomada([], []), (None, None))

    def test_ids_com_strings_e_duplicatas(self):
        self.assertEqual(normalizar_ids(['10', 10, '11', None, True, 'x']), [10, 11])

    def test_pagina_da_questao(self):
        self.assertEqual(QUESTOES_POR_PAGINA, 10)
        self.assertEqual(pagina_da_questao(0), 1)
        self.assertEqual(pagina_da_questao(9), 1)
        self.assertEqual(pagina_da_questao(10), 2)
        self.assertEqual(pagina_da_questao(20), 3)
        self.assertEqual(pagina_da_questao(None), 1)

    def test_total_paginas(self):
        self.assertEqual(total_paginas(0), 1)
        self.assertEqual(total_paginas(1), 1)
        self.assertEqual(total_paginas(10), 1)
        self.assertEqual(total_paginas(11), 2)
        self.assertEqual(total_paginas(50), 5)

    def test_normalizar_id_caderno(self):
        self.assertEqual(normalizar_id_caderno(CADERNO), CADERNO)
        self.assertEqual(
            normalizar_id_caderno('  ' + CADERNO.upper() + '  '),
            CADERNO,
        )
        self.assertIsNone(normalizar_id_caderno('caderno-1'))
        self.assertIsNone(normalizar_id_caderno(''))
        self.assertIsNone(normalizar_id_caderno(None))


class TestHistoricoIsoladoDoCaderno(unittest.TestCase):
    def test_carregar_historico_filtra_pelo_caderno(self):
        cliente = MagicMock()
        tabela = cliente.table.return_value
        res = MagicMock()
        res.data = [{"id_questao": 10, "is_correct": True}]
        tabela.select.return_value.eq.return_value.eq.return_value.in_.return_value.execute.return_value = res

        respondidas, acertos, erros = carregar_historico_caderno(
            cliente=cliente,
            executar=lambda consulta: consulta.execute(),
            id_caderno=CADERNO,
            id_usuario=99,
            ids_questoes=[10, 11],
        )

        self.assertEqual(respondidas, {10})
        self.assertEqual(acertos, [10])
        self.assertEqual(erros, [])
        tabela.select.assert_called_once_with("id_questao, is_correct")
        tabela.select.return_value.eq.assert_called_once_with('id_usuario', '99')
        tabela.select.return_value.eq.return_value.eq.assert_called_once_with(
            'id_caderno', CADERNO
        )

    def test_carregar_historico_sem_coluna_nao_quebra(self):
        cliente = MagicMock()
        cliente.table.return_value.select.return_value.eq.return_value.eq.return_value.in_.return_value.execute.side_effect = Exception(
            "column id_caderno does not exist"
        )

        respondidas, acertos, erros = carregar_historico_caderno(
            cliente=cliente,
            executar=lambda consulta: consulta.execute(),
            id_caderno=CADERNO,
            id_usuario=99,
            ids_questoes=[10],
        )

        self.assertEqual((respondidas, acertos, erros), (set(), [], []))

    def test_questao_pertence_ao_caderno_consulta_dono_e_questao(self):
        cliente = MagicMock()
        res = MagicMock()
        res.data = [{"id_questao": 10}]
        cliente.table.return_value.select.return_value.eq.return_value.eq.return_value.eq.return_value.limit.return_value.execute.return_value = res

        self.assertTrue(
            questao_pertence_ao_caderno(
                cliente=cliente,
                executar=lambda consulta: consulta.execute(),
                id_caderno=CADERNO,
                id_usuario=99,
                id_questao='10',
            )
        )
        cliente.table.assert_called_once_with("caderno_questoes")
        cliente.table.return_value.select.assert_called_once_with("id_questao")
        cliente.table.return_value.select.return_value.eq.assert_called_once_with(
            'id_caderno', CADERNO
        )
        cliente.table.return_value.select.return_value.eq.return_value.eq.assert_called_once_with(
            'id_usuario', 99
        )

    def test_questao_fora_do_caderno_nao_autoriza(self):
        cliente = MagicMock()
        res = MagicMock()
        res.data = []
        cliente.table.return_value.select.return_value.eq.return_value.eq.return_value.eq.return_value.limit.return_value.execute.return_value = res

        self.assertFalse(
            questao_pertence_ao_caderno(
                cliente=cliente,
                executar=lambda consulta: consulta.execute(),
                id_caderno=CADERNO,
                id_usuario=99,
                id_questao=10,
            )
        )

    def test_id_caderno_invalido_nao_consulta(self):
        cliente = MagicMock()
        self.assertFalse(
            questao_pertence_ao_caderno(
                cliente=cliente,
                executar=lambda consulta: consulta.execute(),
                id_caderno='caderno-1',
                id_usuario=99,
                id_questao=10,
            )
        )
        cliente.table.assert_not_called()


class TestAtualizarProgressoAposResposta(unittest.TestCase):
    def _montar_cliente(self, ids, historico):
        cliente = MagicMock()
        tabelas = {
            nome: MagicMock()
            for nome in ('caderno_questoes', 'historico_respostas', 'cadernos')
        }
        cliente.table.side_effect = lambda nome: tabelas[nome]

        res_ids = MagicMock()
        res_ids.data = [
            {"id_questao": id_questao, "ordem": indice + 1}
            for indice, id_questao in enumerate(ids)
        ]
        res_historico = MagicMock()
        res_historico.data = historico

        tabelas['caderno_questoes'].select.return_value.eq.return_value.eq.return_value.execute.return_value = res_ids
        tabelas['historico_respostas'].select.return_value.eq.return_value.eq.return_value.in_.return_value.execute.return_value = res_historico
        tabelas['cadernos'].update.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock()
        return cliente, tabelas

    def _atualizar(self, cliente, id_caderno=CADERNO, questao=1):
        return atualizar_progresso_apos_resposta(
            cliente=cliente,
            executar=lambda query: query.execute(),
            id_caderno=id_caderno,
            id_usuario=99,
            questao_respondida=questao,
        )

    def test_resposta_avanca_para_proxima_nao_respondida(self):
        cliente, tabelas = self._montar_cliente(
            [10, 11, 12],
            [{"id_questao": 10, "is_correct": True}],
        )

        self.assertTrue(self._atualizar(cliente, questao=10))

        tabelas['cadernos'].update.assert_called_once_with(
            {"progresso_questao_id": 11}
        )

    def test_lacuna_anterior_vence_resposta_nao_sequencial(self):
        cliente, tabelas = self._montar_cliente(
            [10, 11, 12],
            [
                {"id_questao": 11, "is_correct": True},
                {"id_questao": 12, "is_correct": False},
            ],
        )

        self.assertTrue(self._atualizar(cliente, questao=12))

        tabelas['cadernos'].update.assert_called_once_with(
            {"progresso_questao_id": 10}
        )

    def test_todas_respondidas_mantem_ultima(self):
        cliente, tabelas = self._montar_cliente(
            [10, 11, 12],
            [
                {"id_questao": 10, "is_correct": True},
                {"id_questao": 11, "is_correct": False},
                {"id_questao": 12, "is_correct": True},
            ],
        )

        self.assertTrue(self._atualizar(cliente, questao=12))

        tabelas['cadernos'].update.assert_called_once_with(
            {"progresso_questao_id": 12}
        )

    def test_questao_fora_do_caderno_nao_altera_progresso(self):
        cliente, tabelas = self._montar_cliente([10, 11], [])

        self.assertFalse(self._atualizar(cliente, questao=99))

        tabelas['cadernos'].update.assert_not_called()

    def test_falha_ao_salvar_nao_propaga_excecao(self):
        cliente, tabelas = self._montar_cliente(
            [10, 11],
            [{"id_questao": 10, "is_correct": True}],
        )
        tabelas['cadernos'].update.return_value.eq.return_value.eq.return_value.execute.side_effect = Exception('boom')

        self.assertFalse(self._atualizar(cliente, questao=10))

    def test_sem_id_caderno_nao_consulta_nada(self):
        cliente, tabelas = self._montar_cliente([10], [])

        self.assertFalse(self._atualizar(cliente, id_caderno=None, questao=10))

        cliente.table.assert_not_called()


if __name__ == '__main__':
    unittest.main()
