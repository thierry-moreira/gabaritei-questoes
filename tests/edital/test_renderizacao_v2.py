import unittest
from unittest.mock import patch

from services import edital_service
from tests.edital.test_rotas_fase4 import RotasBase
from tests.edital.test_service import AGORA, RepoFake


class RenderizacaoV2Test(RotasBase):
    def test_dashboard_com_um_topico_baixa_confianca_e_risco(self):
        repo = RepoFake(); repo.topicos = [repo.topicos[0]]; repo.blocos[0]["nota_minima_pct"] = 90
        dados = edital_service.obter_dashboard(10, 1, repo=repo, agora=AGORA)
        with patch("rotas.edital.edital_service.obter_dashboard", return_value=dados):
            r = self.get("/aluno/editais/dashboard/10")
        self.assertEqual(r.status_code, 200); html = r.get_data(as_text=True)
        self.assertIn("Estimativa de baixa confiança", html)
        self.assertIn("Matriz importância", html); self.assertIn("Risco vermelho", html)
        self.assertIn("cadernoStatsConfig", html)

    def test_wizard_tres_passos_e_partial_compartilhado(self):
        wizard = {"catalogo": {"materias": [{"id_materia": 1, "nome_materia": "Português", "topicos": []}]},
            "bancas": [], "orgaos": [], "cargos": [], "escolaridades": ["Fundamental", "Superior"], "modalidades": [], "modelos": [], "editais": []}
        with patch("rotas.edital.edital_service.obter_dados_wizard", return_value=wizard):
            r = self.get("/aluno/editais/novo")
        self.assertEqual(r.status_code, 200); html = r.get_data(as_text=True)
        self.assertIn("Conteúdo", html); self.assertIn("Pesos", html); self.assertIn("Preferências", html)
        self.assertIn("list-materias", html); self.assertIn("list-assuntos", html)
        self.assertEqual(html.count('name="escolaridade[]"'), 2)
        self.assertNotIn('id="escolaridade"', html)

    def test_tela_estudo_e_shell_sem_reload(self):
        repo = RepoFake(); dados = edital_service.obter_dashboard(10, 1, repo=repo, agora=AGORA)
        with patch("rotas.edital.edital_service.validar_posse_edital", return_value=repo.edital), patch("rotas.edital.edital_service.obter_dashboard", return_value=dados):
            r = self.get("/aluno/editais/estudar/10")
        self.assertEqual(r.status_code, 200); html = r.get_data(as_text=True)
        self.assertIn("edital-estudo", html); self.assertIn("data-proxima-url", html)
        self.assertNotIn("data-correta", html)

    def test_dashboard_sem_dados(self):
        repo = RepoFake(); repo.topicos = []; repo.materias = []; repo.blocos = []
        dados = edital_service.obter_dashboard(10, 1, repo=repo, agora=AGORA)
        with patch("rotas.edital.edital_service.obter_dashboard", return_value=dados):
            r = self.get("/aluno/editais/dashboard/10")
        self.assertEqual(r.status_code, 200)


if __name__ == "__main__": unittest.main()
