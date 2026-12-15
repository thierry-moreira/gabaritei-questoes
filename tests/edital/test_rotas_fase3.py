import unittest
from unittest.mock import patch

from repositories.edital_repo import MigracaoEditalPendente
from services import edital_service
from tests.edital.test_rotas_fase4 import RotasBase


class CadastroRoutesTest(RotasBase):
    def wizard(self):
        return {"catalogo": {"materias": []}, "bancas": [], "orgaos": [], "cargos": [],
            "escolaridades": [], "modalidades": [], "modelos": [], "editais": []}

    def test_novo_wizard(self):
        with patch("rotas.edital.edital_service.obter_dados_wizard", return_value=self.wizard()), patch("rotas.edital.render_template", return_value="wizard") as render:
            r = self.get("/aluno/editais/novo")
        self.assertEqual(r.status_code, 200); self.assertIsNone(render.call_args.kwargs["edital"])

    def test_editar_wizard_carrega_estrutura(self):
        with patch("rotas.edital.edital_service.obter_dados_wizard", return_value=self.wizard()), patch("rotas.edital.edital_service.obter_estrutura_edital", return_value={"id_edital": 9, "materias": []}), patch("rotas.edital.render_template", return_value="wizard") as render:
            r = self.get("/aluno/editais/9/editar")
        self.assertEqual(r.status_code, 200); self.assertEqual(render.call_args.kwargs["edital"]["id_edital"], 9)

    def test_novo_de_modelo(self):
        with patch("rotas.edital.edital_service.novo_de_modelo", return_value={"id_edital": 10}):
            r = self.post("/aluno/editais/novo-de-modelo/3", json={})
        self.assertEqual(r.status_code, 201)

    def test_validacao_retorna_400(self):
        with patch("rotas.edital.edital_service.criar_edital", side_effect=edital_service.DadosEditalInvalidos("inválido")):
            r = self.post("/aluno/editais/criar", json={})
        self.assertEqual(r.status_code, 400); self.assertFalse(r.get_json()["sucesso"])

    def test_migration_retorna_503(self):
        with patch("rotas.edital.edital_service.criar_edital", side_effect=MigracaoEditalPendente("migration")):
            r = self.post("/aluno/editais/criar", json={})
        self.assertEqual(r.status_code, 503); self.assertEqual(r.get_json()["codigo"], "migracao_pendente")

    def test_importar_retorna_sugestao_sem_salvar(self):
        with patch("rotas.edital.edital_service.obter_catalogo", return_value={}), patch("rotas.edital.edital_importacao.interpretar_edital", return_value={"selecao": {"materias": [1], "topicos": [2]}}) as interpretar, patch("rotas.edital.edital_service.criar_edital") as criar:
            r = self.post("/aluno/editais/importar-texto", json={"texto": "conteúdo"})
        self.assertEqual(r.status_code, 200); self.assertEqual(r.get_json()["selecao"]["topicos"], [2]); criar.assert_not_called()


if __name__ == "__main__": unittest.main()
