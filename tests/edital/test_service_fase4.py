import random
import unittest
from datetime import timedelta

from services import edital_service as servico
from tests.edital.test_service import AGORA, RepoFake, UUID


class DashboardV2Test(unittest.TestCase):
    def setUp(self): self.repo = RepoFake()

    def test_risco_vermelho_e_baixa_confianca(self):
        self.repo.blocos[0]["nota_minima_pct"] = 90
        self.repo.topicos = [self.repo.topicos[0]]
        dados = servico.obter_dashboard(10, 1, repo=self.repo, agora=AGORA)
        self.assertEqual(dados["blocos"][0]["risco"], "vermelho")
        self.assertEqual(dados["geral"]["confianca"], "baixa")

    def test_matriz_um_topico_e_prioridades(self):
        self.repo.topicos = [self.repo.topicos[0]]
        dados = servico.obter_dashboard(10, 1, repo=self.repo, agora=AGORA)
        self.assertEqual(len(dados["matriz"]), 1)
        self.assertEqual(len(dados["ranking"]), 1)
        self.assertIn("motivo", dados["ranking"][0])

    def test_adaptacao_compartilhada(self):
        dados = servico.obter_dashboard(10, 1, repo=self.repo, agora=AGORA)
        comum = dados["estatisticas"]
        for chave in ("total_questoes", "respondidas", "nao_respondidas", "tempo_medio_label", "topicos"):
            self.assertIn(chave, comum)

    def test_atencao_exige_cinco_respostas_ou_erro(self):
        self.repo.topicos[0].update(resolvidas=4, acertadas_pond=0, resolvidas_pond=4)
        self.repo.topicos[1].update(resolvidas=0, erros_pendentes=1)
        dados = servico.obter_dashboard(10, 1, repo=self.repo, agora=AGORA)
        self.assertEqual({t["id_topico"] for t in dados["pontos_atencao"]}, {2})


class EstudoV2Test(unittest.TestCase):
    def setUp(self): self.repo = RepoFake()

    def test_pausado_nao_consulta_pool(self):
        self.repo.edital["status"] = "pausado"
        res = servico.proxima_questao(10, 1, repo=self.repo, agora=AGORA)
        self.assertTrue(res["estado_vazio"]); self.assertEqual(self.repo.chamadas_pool, [])

    def test_modo_foco_topico(self):
        self.repo.topicos[0]["ultimo_estudo"] = (AGORA - timedelta(days=30)).isoformat()
        self.repo.pools["inedita"] = [{"id_questao": 55, "resolvidas_subtopico": 0, "peso_alvo": 1}]
        res = servico.proxima_questao(10, 1, modo="foco", foco={"id_topico": 2}, repo=self.repo, rng=random.Random(2), agora=AGORA)
        self.assertEqual(res["motivo"]["id_topico"], 2)

    def test_comentario_nulo_e_letra_devolvidos(self):
        self.repo.registrar_retorno["comentario"] = "Sem comentário."
        res = servico.responder_questao(10, 1, 55, letra="A", request_id=UUID, repo=self.repo)
        self.assertEqual(res["comentario"], "Sem comentário.")
        self.assertEqual(res["letra_correta"], "A")

    def test_duplicar_preserva_estrutura(self):
        self.repo.salvar_edital = lambda *args: 11
        res = servico.duplicar_edital(10, 1, repo=self.repo)
        self.assertEqual(res["id_edital"], 11)


if __name__ == "__main__": unittest.main()
