import unittest
from unittest.mock import MagicMock
from repositories import edital_repo


def deps(data):
    cliente = MagicMock(); executar = MagicMock(return_value=MagicMock(data=data)); return cliente, executar


class RepoCadastroTest(unittest.TestCase):
    def test_catalogo(self):
        cliente, executar = deps({"materias": [], "topicos": [], "subtopicos": []})
        res = edital_repo.obter_catalogo(cliente=cliente, executar=executar)
        self.assertIn("subtopicos", res); cliente.rpc.assert_called_once_with("fn_edital_catalogo", {})

    def test_salvar_envia_json_completo(self):
        cliente, executar = deps({"sucesso": True, "id_edital": 42})
        estrutura = {"blocos": [], "materias": [{"id_materia": 1, "topicos": [{"id_topico": 2}]}]}
        preferencias = {"banca_alvo": "FGV", "filtros": {}, "tamanho_sessao": 20}
        res = edital_repo.salvar_edital(7, None, "Edital", estrutura, preferencias, cliente=cliente, executar=executar)
        self.assertEqual(res, 42)
        cliente.rpc.assert_called_once_with("fn_edital_salvar", {"p_id_usuario": 7, "p_id_edital": None,
            "p_titulo": "Edital", "p_estrutura": estrutura, "p_preferencias": preferencias})

    def test_salvar_rejeita_resposta_invalida(self):
        cliente, executar = deps({"sucesso": False})
        with self.assertRaises(edital_repo.ErroCriacaoEdital): edital_repo.salvar_edital(1, None, "X", {}, {}, cliente=cliente, executar=executar)

    def test_modelos_so_publicados(self):
        cliente, executar = deps([])
        edital_repo.listar_modelos(cliente=cliente, executar=executar)
        self.assertEqual(cliente.table.call_args.args[0], "editais_modelos")
        self.assertEqual(cliente.table.return_value.select.return_value.eq.call_args.args, ("publicado", True))

    def test_estrutura_valida_posse_antes_das_tabelas_filhas(self):
        cliente, executar = deps([])
        self.assertIsNone(edital_repo.obter_estrutura_edital(1, 2, cliente=cliente, executar=executar))
        self.assertEqual(cliente.table.call_count, 1)


if __name__ == "__main__": unittest.main()
