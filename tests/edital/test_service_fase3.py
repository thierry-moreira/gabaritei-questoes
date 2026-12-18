import unittest
from unittest.mock import MagicMock
from services import edital_service as servico


class CatalogoServiceTest(unittest.TestCase):
    def test_agrupa_topicos_e_subtopicos(self):
        repo = MagicMock(); repo.obter_catalogo.return_value = {
            "materias": [{"id_materia": 1, "nome_materia": "Português", "total_questoes": 5}],
            "topicos": [{"id_topico": 10, "id_materia": 1, "nome_topico": "Crase", "total_questoes": 5}],
            "subtopicos": [{"id_subtopico": 100, "id_topico": 10, "nome_subtopico": "Regras", "total_questoes": 5}]}
        catalogo = servico.obter_catalogo(1, repo=repo)
        self.assertEqual(catalogo["materias"][0]["topicos"][0]["subtopicos"][0]["nome_subtopico"], "Regras")

    def test_bancas_invalidas_sao_ignoradas(self):
        repo = MagicMock(); repo.listar_bancas.return_value = [{"id_banca": 1, "nome_banca": "FGV"}, {"id_banca": 2, "nome_banca": "  "}]
        self.assertEqual(servico.listar_bancas(repo=repo), [{"id_banca": 1, "nome_banca": "FGV"}])

    def test_wizard_carrega_todas_as_preferencias(self):
        repo = MagicMock(); repo.obter_catalogo.return_value = {}; repo.listar_bancas.return_value = []
        repo.listar_orgaos.return_value = []; repo.listar_cargos.return_value = []; repo.listar_escolaridades.return_value = []
        repo.listar_modalidades.return_value = []; repo.listar_modelos.return_value = []; repo.listar_editais.return_value = []
        dados = servico.obter_dados_wizard(1, repo=repo)
        for chave in ("catalogo", "bancas", "orgaos", "cargos", "escolaridades", "modalidades", "modelos"):
            self.assertIn(chave, dados)


class PreferenciasTest(unittest.TestCase):
    def base(self):
        return {"titulo": "Edital", "banca_alvo": "FGV", "orgao_alvo": "PF", "cargo_alvo": "Agente",
            "data_prova": "2027-01-10", "tamanho_sessao": 25, "meta_diaria": 40,
            "filtros": {"modalidade": "multipla_escolha", "escolaridade": "Superior", "ano_minimo": 2020},
            "materias": [{"id_materia": 1, "topicos": [{"id_topico": 10}]}]}

    def test_preferencias_e_estrutura_chegam_a_rpc(self):
        repo = MagicMock(); repo.salvar_edital.return_value = 8
        servico.criar_edital(1, self.base(), repo=repo)
        preferencias = repo.salvar_edital.call_args.args[4]
        self.assertEqual(preferencias["banca_alvo"], "FGV")
        self.assertEqual(preferencias["filtros"]["ano_minimo"], 2020)
        self.assertEqual(preferencias["filtros"]["meta_diaria"], 40)
        self.assertEqual(preferencias["filtros"]["escolaridade"], ["Superior"])

    def test_escolaridades_multiplas_sao_limpas_e_deduplicadas(self):
        repo = MagicMock(); repo.salvar_edital.return_value = 8
        dados = self.base()
        dados["filtros"]["escolaridade"] = [" Superior ", "Fundamental", "Superior", ""]
        servico.criar_edital(1, dados, repo=repo)
        preferencias = repo.salvar_edital.call_args.args[4]
        self.assertEqual(preferencias["filtros"]["escolaridade"], ["Superior", "Fundamental"])

    def test_data_invalida(self):
        dados = self.base(); dados["data_prova"] = "errada"
        with self.assertRaises(servico.DadosEditalInvalidos): servico.criar_edital(1, dados, repo=MagicMock())

    def test_topico_duplicado(self):
        dados = self.base(); dados["materias"][0]["topicos"].append({"id_topico": 10})
        with self.assertRaises(servico.DadosEditalInvalidos): servico.criar_edital(1, dados, repo=MagicMock())

    def test_modelo_vazio_nao_grava_direto(self):
        repo = MagicMock(); repo.obter_modelo.return_value = {"titulo": "Vazio", "conteudo": {"materias": []}}
        with self.assertRaises(servico.DadosEditalInvalidos): servico.novo_de_modelo(1, 1, repo=repo)
        repo.salvar_edital.assert_not_called()


if __name__ == "__main__": unittest.main()
