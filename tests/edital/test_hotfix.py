import unittest
from pathlib import Path

from tests.edital.test_rotas_fase4 import RotasBase

RAIZ = Path(__file__).resolve().parents[2]


class HotfixTest(RotasBase):
    def test_sem_increment_e_sem_gabarito_no_html(self):
        rotas = (RAIZ / "rotas/edital.py").read_text(encoding="utf-8")
        parcial = (RAIZ / "templates/editais/_questao.html").read_text(encoding="utf-8")
        self.assertNotIn(".rpc('increment'", rotas); self.assertNotIn('.rpc("increment"', rotas)
        self.assertNotIn("data-correta", parcial)
        self.assertIn("badge-comentarios-", parcial)

    def test_rotulo_ciclo_adaptativo(self):
        estudar = (RAIZ / "templates/editais/estudar.html").read_text(encoding="utf-8")
        self.assertIn("Ciclo adaptativo", estudar); self.assertNotIn("Gerido por IA", estudar)

    def test_comentario_nulo_tratado_na_rpc(self):
        sql = (RAIZ / "docs/migrations/edital_v2_fase1_pool_resposta.sql").read_text(encoding="utf-8")
        self.assertIn("coalesce(q.comentario_gabarito,'Sem comentário.')", sql)

    def test_frontend_trata_erro_e_medica_visibilidade(self):
        js = (RAIZ / "static/js/aluno_estudar_edital.js").read_text(encoding="utf-8")
        self.assertIn("res.sucesso !== true", js); self.assertIn("catch", js)
        self.assertIn("visibilitychange", js); self.assertIn("requestId", js)
        self.assertNotIn("data-correta", js)


if __name__ == "__main__": unittest.main()
