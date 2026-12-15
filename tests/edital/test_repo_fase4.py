import unittest
from unittest.mock import MagicMock
from repositories import edital_repo


def deps(data):
    cliente = MagicMock(); executar = MagicMock(return_value=MagicMock(data=data)); return cliente, executar


class RepoEstudoDashboardTest(unittest.TestCase):
    def test_alternativas_nao_selecionam_gabarito(self):
        cliente, executar = deps([])
        edital_repo.listar_alternativas(10, cliente=cliente, executar=executar)
        colunas = cliente.table.return_value.select.call_args.args[0]
        self.assertNotIn("is_correct", colunas)
        self.assertIn("texto_alternativa", colunas)

    def test_cards_uma_rpc(self):
        cliente, executar = deps({"editais": []})
        edital_repo.obter_cards(20, cliente=cliente, executar=executar)
        cliente.rpc.assert_called_once_with("fn_edital_cards", {"p_id_usuario": 20})
        self.assertEqual(executar.call_count, 1)

    def test_evolucao_e_subtopicos(self):
        cliente, executar = deps({"semanas": [], "hoje": 2})
        edital_repo.obter_evolucao(10, 20, cliente=cliente, executar=executar)
        self.assertEqual(cliente.rpc.call_args.args[0], "fn_edital_evolucao")
        cliente, executar = deps({"subtopicos": []})
        edital_repo.obter_desempenho_subtopicos(10, 20, cliente=cliente, executar=executar)
        self.assertEqual(cliente.rpc.call_args.args[0], "fn_edital_desempenho_subtopicos")

    def test_status_valido(self):
        cliente, executar = deps([{"id_edital": 10}])
        self.assertTrue(edital_repo.atualizar_status(10, 20, "pausado", cliente=cliente, executar=executar))
        self.assertEqual(cliente.table.call_args.args[0], "editais_ciclo")

    def test_status_invalido(self):
        with self.assertRaises(edital_repo.DadosEditalInvalidos): edital_repo.atualizar_status(1, 2, "inexistente")

    def test_edital_alheio_nao_carrega_questao(self):
        cliente, executar = deps([])
        self.assertIsNone(edital_repo.obter_questao_do_edital(1, 2, 3, cliente=cliente, executar=executar))
        self.assertEqual(cliente.table.call_count, 1)


if __name__ == "__main__": unittest.main()
