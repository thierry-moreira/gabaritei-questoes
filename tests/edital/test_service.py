import random
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

from repositories.edital_repo import MigracaoEditalPendente

from services import edital_service as servico

AGORA = datetime(2026, 12, 14, 12, tzinfo=timezone.utc)
UUID = "550e8400-e29b-41d4-a716-446655440000"


class RepoFake:
    def __init__(self):
        self.edital = {"id_edital": 10, "id_usuario": 1, "titulo": "Edital", "status": "ativo",
            "numero_ciclo": 1, "tamanho_sessao": 20, "filtros": {"meta_diaria": 30}}
        self.materias = [{"id_edital_materia": 100, "id_materia": 1, "nome_materia": "Português",
            "qtd_questoes": 20, "pontos_por_questao": 1, "peso_manual": None, "id_edital_bloco": 5}]
        self.blocos = [{"id_edital_bloco": 5, "nome": "Bloco I", "peso": 2, "nota_minima_pct": 60}]
        self.topicos = [self.topico(1), self.topico(2)]
        self.feitas = []
        self.pools = {"inedita": [], "errada": [], "acertada_antiga": []}
        self.chamadas_pool = []
        self.registrar_retorno = {"sucesso": True, "correta": True, "letra_correta": "A", "comentario": "Sem comentário.", "duplicada": False}
        self.registrar_chamadas = 0
        self.avancar_chamadas = []
        self.salvar_args = None
        self.cards = []

    @staticmethod
    def topico(i, **kw):
        d = {"id_edital_topico": i, "id_topico": i, "id_materia": 1, "id_edital_materia": 100,
            "nome_topico": f"Tópico {i}", "nome_materia": "Português", "peso_manual": None,
            "resolvidas": 0, "acertadas": 0, "resolvidas_pond": 0, "acertadas_pond": 0,
            "ultimo_estudo": None, "erros_pendentes": 0, "inedidas_disponiveis": 10,
            "total_disponiveis": 10, "tempo_medio_ms": 1000}
        d.update(kw); return d

    def obter_edital(self, id_edital, id_usuario): return dict(self.edital) if id_edital == 10 and id_usuario == 1 else None
    def obter_desempenho(self, *args): return {"materias": self.materias, "blocos": self.blocos, "topicos": self.topicos}
    def obter_incidencia(self, *args): return {"topicos": [{"id_topico": t["id_topico"], "n_total_topico": 10, "n_banca_alvo": 0, "n_total_materia_alvo": 0} for t in self.topicos]}
    def obter_cotas_ciclo(self, *args): return {"numero_ciclo": self.edital["numero_ciclo"], "feitas": self.feitas}
    def obter_desempenho_subtopicos(self, *args): return {"subtopicos": []}
    def obter_evolucao(self, *args): return {"semanas": [], "hoje": 7}
    def buscar_pool(self, id_edital, id_usuario, id_topico, nivel, **kw):
        self.chamadas_pool.append((id_topico, nivel)); return list(self.pools.get(nivel, []))
    def obter_questao_do_edital(self, *args):
        return {"questao": {"id_questao": 55, "id_topico": 1, "id_materia": 1, "enunciado": "P?"},
            "alternativas": [{"id_alternativa": 8, "letra": "A", "texto_alternativa": "A"}, {"id_alternativa": 9, "letra": "B", "texto_alternativa": "B"}]}
    def registrar_resposta(self, *args, **kw):
        self.registrar_chamadas += 1
        if not self.registrar_retorno.get("duplicada"):
            atual = next((f for f in self.feitas if f["id_materia"] == 1), None)
            if atual: atual["quantidade"] += 1
            else: self.feitas.append({"id_materia": 1, "quantidade": 1})
        return dict(self.registrar_retorno)
    def avancar_ciclo(self, id_edital, id_usuario, esperado):
        self.avancar_chamadas.append(esperado); self.edital["numero_ciclo"] += 1; self.feitas = []; return {"sucesso": True, "numero_ciclo": self.edital["numero_ciclo"]}
    def salvar_edital(self, *args): self.salvar_args = args; return 77
    def obter_estrutura_edital(self, *args):
        materias = []
        for m in self.materias:
            materias.append({**m, "bloco_indice": 0, "topicos": [{"id_topico": t["id_topico"], "peso_manual": t.get("peso_manual")} for t in self.topicos]})
        return {"id_edital": 10, "titulo": "Edital", "blocos": self.blocos,
            "materias": materias, "preferencias": {"tamanho_sessao": 20, "filtros": {}}}
    def listar_modelos(self): return []
    def obter_modelo(self, id_modelo): return {"titulo": "Modelo", "conteudo": {"blocos": [], "materias": self.materias}}
    def listar_editais(self, id_usuario): return [dict(self.edital)]
    def obter_cards(self, id_usuario): return {"editais": self.cards}


class ServicoBase(unittest.TestCase):
    def setUp(self): self.repo = RepoFake()


class ProximaTest(ServicoBase):
    def test_fallback_subtopico_menos_visto_e_sem_gabarito(self):
        self.repo.topicos = [self.repo.topicos[0]]
        self.repo.pools["errada"] = [{"id_questao": 55, "resolvidas_subtopico": 1, "peso_alvo": 1}]
        self.repo.pools["acertada_antiga"] = [{"id_questao": 55, "resolvidas_subtopico": 1, "peso_alvo": 1}]
        res = servico.proxima_questao(10, 1, repo=self.repo, rng=random.Random(2), agora=AGORA)
        self.assertEqual([n for _, n in self.repo.chamadas_pool], ["inedita", "errada"])
        self.assertEqual(res["nivel_pool"], "errada")
        self.assertNotIn("resposta_correta", res["questao"])
        self.assertNotIn("comentario_gabarito", res["questao"])

    def test_topico_sem_pool_e_marcado_e_outro_e_usado(self):
        self.repo.topicos[0]["ultimo_estudo"] = "2026-11-20T12:00:00+00:00"
        self.repo.pools["inedita"] = [{"id_questao": 55, "resolvidas_subtopico": 0, "peso_alvo": 1}]
        def pool(id_edital, id_usuario, id_topico, nivel, **kw):
            self.repo.chamadas_pool.append((id_topico, nivel)); return self.repo.pools["inedita"] if id_topico == 2 and nivel == "inedita" else []
        self.repo.buscar_pool = pool
        res = servico.proxima_questao(10, 1, repo=self.repo, rng=random.Random(1), agora=AGORA)
        self.assertFalse(res["estado_vazio"])
        self.assertIn(1, res["topicos_esgotados"])

    def test_estado_vazio_explicativo(self):
        self.repo.topicos = []
        res = servico.proxima_questao(10, 1, repo=self.repo, rng=random.Random(1), agora=AGORA)
        self.assertTrue(res["estado_vazio"]); self.assertIn("mensagem", res)


class RespostaTest(ServicoBase):
    def test_resposta_invalida_nao_grava(self):
        with self.assertRaises(servico.DadosEditalInvalidos):
            servico.responder_questao(10, 1, 55, letra="Z", request_id=UUID, repo=self.repo)
        self.assertEqual(self.repo.registrar_chamadas, 0)

    def test_request_id_obrigatorio(self):
        with self.assertRaises(servico.DadosEditalInvalidos):
            servico.responder_questao(10, 1, 55, letra="A", repo=self.repo)
        self.assertEqual(self.repo.registrar_chamadas, 0)

    def test_ciclo_fecha_incrementa_e_recalcula(self):
        self.repo.topicos = [self.repo.topicos[0]]; self.repo.feitas = [{"id_materia": 1, "quantidade": 59}]
        res = servico.responder_questao(10, 1, 55, letra="A", request_id=UUID, tempo_resposta_ms=1000, repo=self.repo)
        self.assertTrue(res["ciclo_avancou"]); self.assertEqual(res["numero_ciclo"], 2)
        self.assertEqual(self.repo.avancar_chamadas, [1])

    def test_duplicado_nao_avanca_nem_duplica(self):
        self.repo.registrar_retorno["duplicada"] = True; self.repo.topicos = [self.repo.topicos[0]]
        self.repo.feitas = [{"id_materia": 1, "quantidade": 60}]
        res = servico.responder_questao(10, 1, 55, letra="A", request_id=UUID, repo=self.repo)
        self.assertFalse(res["ciclo_avancou"]); self.assertEqual(self.repo.avancar_chamadas, [])


class DashboardTest(ServicoBase):
    def test_dashboard_completo_e_constante_em_chamadas(self):
        repo = MagicMock(wraps=self.repo)
        self.repo.topicos[0].update(resolvidas=5, acertadas_pond=1, resolvidas_pond=4, erros_pendentes=2)
        res = servico.obter_dashboard(10, 1, repo=repo, agora=AGORA)
        self.assertEqual(repo.obter_desempenho.call_count, 1)
        self.assertEqual(repo.obter_incidencia.call_count, 1)
        self.assertEqual(repo.obter_cotas_ciclo.call_count, 1)
        self.assertEqual(repo.obter_desempenho_subtopicos.call_count, 1)
        self.assertEqual(repo.obter_evolucao.call_count, 1)
        self.assertEqual(res["geral"]["confianca"], "baixa")
        self.assertEqual(len(res["ranking"]), 2)
        self.assertEqual(res["lembrete_hoje"]["faltam"], 23)
        self.assertIn(res["blocos"][0]["risco"], {"verde", "amarelo", "vermelho"})
        self.assertIn("estatisticas", res)

    def test_cards_usa_uma_consulta_e_calcula_metricas(self):
        self.repo.cards = [{"edital": self.repo.edital, "blocos": self.repo.blocos, "materias": self.repo.materias,
            "topicos": self.repo.topicos, "feitas": [{"id_materia": 1, "quantidade": 3}]}]
        repo = MagicMock(wraps=self.repo)
        cards = servico.listar_editais(1, repo=repo, agora=AGORA)
        self.assertEqual(repo.obter_cards.call_count, 1)
        self.assertIn("nota_projetada", cards[0]); self.assertIn("progresso_ciclo", cards[0])
    def test_cards_sem_rpc_usa_tabela_legada_sem_metricas_falsas(self):
        repo = MagicMock(wraps=self.repo)
        repo.obter_cards.side_effect = MigracaoEditalPendente("fn_edital_cards ausente")
        repo.listar_editais.return_value = [dict(self.repo.edital)]
        cards = servico.listar_editais(1, repo=repo, agora=AGORA)
        self.assertEqual(len(cards), 1)
        self.assertTrue(cards.compatibilidade)
        self.assertTrue(cards[0]["compatibilidade"])
        self.assertIsNone(cards[0]["nota_projetada"])
        self.assertIsNone(cards[0]["progresso_ciclo"])
        repo.listar_editais.assert_called_once_with(1)
    def test_cards_sem_rpc_e_sem_editais_mantem_indicador_de_compatibilidade(self):
        repo = MagicMock(wraps=self.repo)
        repo.obter_cards.side_effect = MigracaoEditalPendente("fn_edital_cards ausente")
        repo.listar_editais.return_value = []
        cards = servico.listar_editais(1, repo=repo, agora=AGORA)
        self.assertEqual(cards, [])
        self.assertTrue(cards.compatibilidade)


class CadastroTest(ServicoBase):
    def dados(self):
        return {"titulo": "Novo edital", "tamanho_sessao": 20,
            "blocos": [{"nome": "Bloco I", "peso": 2, "nota_minima_pct": 60}],
            "materias": [{"id_materia": 1, "qtd_questoes": 20, "pontos_por_questao": 1, "bloco_indice": 0,
                "topicos": [{"id_topico": 1, "peso_manual": None}]}]}

    def test_criar_transacional(self):
        res = servico.criar_edital(1, self.dados(), repo=self.repo)
        self.assertEqual(res["id_edital"], 77); self.assertIsNotNone(self.repo.salvar_args)

    def test_duplicata_e_peso_invalido(self):
        dados = self.dados(); dados["materias"].append(dados["materias"][0])
        with self.assertRaises(servico.DadosEditalInvalidos): servico.criar_edital(1, dados, repo=self.repo)
        dados = self.dados(); dados["blocos"][0]["peso"] = 0
        with self.assertRaises(servico.DadosEditalInvalidos): servico.criar_edital(1, dados, repo=self.repo)
        self.assertIsNone(self.repo.salvar_args)

    def test_editar_valida_posse_antes_da_rpc(self):
        self.repo.obter_edital = lambda *args: None
        with self.assertRaises(servico.EditalNaoEncontrado): servico.editar_edital(10, 1, self.dados(), repo=self.repo)
        self.assertIsNone(self.repo.salvar_args)

    def test_previsualizacao_normalizada(self):
        res = servico.previsualizar_importancia(self.dados())
        self.assertAlmostEqual(sum(res["materias"].values()), 100)


class SqlContratoTest(unittest.TestCase):
    def test_desempenho_isolado_por_edital_e_pool_tem_tres_niveis(self):
        raiz = Path(__file__).resolve().parents[2]
        consultas = (raiz / "docs/migrations/edital_v2_fase1_consultas.sql").read_text(encoding="utf-8")
        desempenho = consultas.split("create or replace function public.fn_edital_desempenho(", 1)[1].split("create or replace function public.fn_edital_desempenho_subtopicos", 1)[0]
        self.assertIn("h.id_edital=p_id_edital", desempenho)
        self.assertIn("h.id_edital=e.id_edital", consultas)
        self.assertIn("h.id_edital is not null", consultas)
        self.assertIn("resolvidas_pond", desempenho); self.assertIn("erros_pendentes", desempenho)
        pool = (raiz / "docs/migrations/edital_v2_fase1_pool_resposta.sql").read_text(encoding="utf-8")
        self.assertIn("h.id_edital=p_id_edital", pool)
        for nivel in ("inedita", "errada", "acertada_antiga"): self.assertIn(nivel, pool)
        self.assertIn("not exists", pool.lower())


if __name__ == "__main__": unittest.main()

