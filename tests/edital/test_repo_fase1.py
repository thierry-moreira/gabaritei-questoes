import unittest
import uuid
from pathlib import Path
from unittest.mock import MagicMock

from repositories import edital_repo

RAIZ = Path(__file__).resolve().parents[2]
MIGRATIONS = [RAIZ / "docs/migrations/edital_v2_fase1_fundacao.sql",
    RAIZ / "docs/migrations/edital_v2_fase1_consultas.sql", RAIZ / "docs/migrations/edital_v2_fase1_pool_resposta.sql"]


def chamada(data):
    cliente = MagicMock(); executar = MagicMock(return_value=MagicMock(data=data)); return cliente, executar


class RepoFundacaoTest(unittest.TestCase):
    def test_desempenho_contrato(self):
        cliente, executar = chamada({"topicos": []})
        self.assertEqual(edital_repo.obter_desempenho(10, 20, cliente=cliente, executar=executar), {"topicos": []})
        cliente.rpc.assert_called_once_with("fn_edital_desempenho", {"p_id_usuario": 20, "p_id_edital": 10})

    def test_pool_preserva_lista_e_contrato(self):
        cliente, executar = chamada([{"id_questao": 1}, {"id_questao": 2}])
        itens = edital_repo.buscar_pool(10, 20, 30, "inedita", excluir=[4, 5], cliente=cliente, executar=executar)
        self.assertEqual(len(itens), 2)
        parametros = cliente.rpc.call_args.args[1]
        self.assertEqual(parametros["p_id_topico"], 30); self.assertEqual(parametros["p_excluir"], [4, 5])

    def test_pool_rejeita_nivel(self):
        with self.assertRaises(edital_repo.DadosEditalInvalidos): edital_repo.buscar_pool(1, 2, 3, "qualquer")
    def test_resposta_exige_request_id_valido(self):
        with self.assertRaises(edital_repo.DadosEditalInvalidos): edital_repo.registrar_resposta(1, 2, 3, 4, request_id="x")

    def test_resposta_contrato(self):
        cliente, executar = chamada({"sucesso": True, "correta": True})
        request_id = uuid.uuid4()
        res = edital_repo.registrar_resposta(10, 20, 30, 40, request_id=request_id, tempo_resposta_ms=500, cliente=cliente, executar=executar)
        self.assertTrue(res["sucesso"])
        self.assertEqual(cliente.rpc.call_args.args[1]["p_request_id"], str(request_id))

    def test_tempo_invalido(self):
        with self.assertRaises(edital_repo.DadosEditalInvalidos): edital_repo.registrar_resposta(1, 2, 3, 4, request_id=uuid.uuid4(), tempo_resposta_ms=0)

    def test_rpc_ausente(self):
        cliente = MagicMock(); executar = MagicMock(side_effect=RuntimeError("PGRST202 Could not find the function"))
        with self.assertRaises(edital_repo.MigracaoEditalPendente): edital_repo.obter_desempenho(1, 2, cliente=cliente, executar=executar)

    def test_avancar_ciclo_com_guarda(self):
        cliente, executar = chamada({"sucesso": True, "numero_ciclo": 3})
        res = edital_repo.avancar_ciclo(10, 20, 2, cliente=cliente, executar=executar)
        self.assertEqual(res["numero_ciclo"], 3)
        self.assertEqual(cliente.rpc.call_args.args[1]["p_numero_esperado"], 2)


class MigrationContratoTest(unittest.TestCase):
    def setUp(self): self.sql = "\n".join(p.read_text(encoding="utf-8") for p in MIGRATIONS).lower()

    def test_sem_operacoes_destrutivas(self):
        for proibido in ("drop table", "drop column", "truncate ", "delete from"):
            self.assertNotIn(proibido, self.sql)

    def test_rls_blocos_e_modelos(self):
        self.assertIn("editais_blocos enable row level security", self.sql)
        self.assertIn("editais_modelos enable row level security", self.sql)
        self.assertIn("eh_dono_do_aluno(id_usuario)", self.sql)

    def test_rpcs_invoker_e_search_path(self):
        self.assertNotIn("security definer", self.sql)
        self.assertIn("security invoker", self.sql)
        self.assertIn("set search_path=''", self.sql)

    def test_indices_e_idempotencia(self):
        self.assertIn("create unique index if not exists ux_historico_request", self.sql)
        self.assertIn("create index if not exists ix_historico_usuario_data", self.sql)
        self.assertIn("p_request_id uuid", self.sql)

    def test_campos_centrais(self):
        for campo in ("numero_ciclo", "ciclo_iniciado_em", "pontos_por_questao", "nota_minima_pct", "peso_manual"):
            self.assertIn(campo, self.sql)


if __name__ == "__main__": unittest.main()
