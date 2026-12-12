import os
import sys
import unittest
from unittest.mock import MagicMock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from estatisticas_caderno import (
    MAX_TEMPO_RESPOSTA_MS,
    agregar_estatisticas,
    formatar_percentual,
    formatar_tempo,
    normalizar_tempo_resposta_ms,
)

CADERNO = '00000000-0000-4000-8000-000000000010'


def _meta(id_questao, id_topico=None, nome_topico=None, id_subtopico=None):
    return {
        "id_questao": id_questao,
        "id_topico": id_topico,
        "nome_topico": nome_topico,
        "id_subtopico": id_subtopico,
        "id_materia": 1,
        "nome_materia": "Matéria",
    }


def _tentativa(id_questao, correta, tempo=None, criado_em="2026-01-01T10:00:00+00:00"):
    item = {
        "id_historico": f"h-{id_questao}-{criado_em}-{correta}",
        "id_questao": id_questao,
        "is_correct": correta,
        "criado_em": criado_em,
    }
    if tempo is not None:
        item["tempo_resposta_ms"] = tempo
    return item


class TestAgregarEstatisticas(unittest.TestCase):
    def test_caderno_vazio(self):
        resultado = agregar_estatisticas([], {}, {}, [])

        self.assertEqual(resultado["total_questoes"], 0)
        self.assertEqual(resultado["respondidas"], 0)
        self.assertEqual(resultado["nao_respondidas"], 0)
        self.assertIsNone(resultado["percentual_acerto_respondidas"])
        self.assertEqual(resultado["percentual_acerto_respondidas_label"], "—")
        self.assertEqual(resultado["questoes"], [])
        self.assertEqual(resultado["topicos"], [])

    def test_ultima_tentativa_define_situacao(self):
        ids = [10, 11]
        tentativas = [
            _tentativa(10, False, criado_em="2026-01-01T10:00:00+00:00"),
            _tentativa(10, True, criado_em="2026-01-02T10:00:00+00:00"),
            _tentativa(11, True, criado_em="2026-01-01T10:00:00+00:00"),
            _tentativa(11, False, criado_em="2026-01-03T10:00:00+00:00"),
        ]

        resultado = agregar_estatisticas(ids, {}, {}, tentativas)

        self.assertEqual(resultado["respondidas"], 2)
        self.assertEqual(resultado["acertos"], 1)
        self.assertEqual(resultado["erros"], 1)
        self.assertEqual(resultado["percentual_acerto_respondidas"], 50.0)
        self.assertEqual(resultado["percentual_acerto_total"], 50.0)
        self.assertTrue(resultado["questoes"][0]["correta"])
        self.assertFalse(resultado["questoes"][1]["correta"])
        self.assertEqual(resultado["questoes"][0]["tentativas"], 2)

    def test_percentual_no_total_considera_nao_respondidas(self):
        ids = [10, 11, 12]
        tentativas = [
            _tentativa(10, True, criado_em="2026-01-01T10:00:00+00:00"),
            _tentativa(11, False, criado_em="2026-01-01T10:00:00+00:00"),
        ]

        resultado = agregar_estatisticas(ids, {}, {}, tentativas)

        self.assertEqual(resultado["respondidas"], 2)
        self.assertEqual(resultado["nao_respondidas"], 1)
        self.assertEqual(resultado["percentual_acerto_respondidas"], 50.0)
        self.assertEqual(resultado["percentual_acerto_total"], 33.3)
        self.assertEqual(resultado["percentual_concluido"], 66.7)

    def test_relevancia_de_topicos_e_subtopicos(self):
        ids = [10, 11, 12, 13, 14]
        metadados = {
            10: _meta(10, 1, "Tópico A", 101),
            11: _meta(11, 1, "Tópico A", 101),
            12: _meta(12, 1, "Tópico A", 102),
            13: _meta(13, 2, "Tópico B", 201),
            14: _meta(14, 2, "Tópico B", 201),
        }
        nomes_subtopicos = {101: "Sub A1", 102: "Sub A2", 201: "Sub B1"}

        resultado = agregar_estatisticas(ids, metadados, nomes_subtopicos, [])
        topicos = {topico["nome"]: topico for topico in resultado["topicos"]}

        self.assertEqual(topicos["Tópico A"]["total"], 3)
        self.assertEqual(topicos["Tópico A"]["relevancia"], 60.0)
        self.assertEqual(topicos["Tópico B"]["relevancia"], 40.0)
        self.assertEqual(
            sum(topico["relevancia"] for topico in resultado["topicos"]),
            100.0,
        )

        subtopicos_a = {sub["nome"]: sub for sub in topicos["Tópico A"]["subtopicos"]}
        self.assertEqual(subtopicos_a["Sub A1"]["relevancia"], 40.0)
        self.assertEqual(subtopicos_a["Sub A2"]["relevancia"], 20.0)
        self.assertEqual(subtopicos_a["Sub A1"]["nome_topico"], "Tópico A")

    def test_questao_sem_metadados_entra_em_sem_topico(self):
        resultado = agregar_estatisticas([10], {}, {}, [])

        self.assertEqual(resultado["topicos"][0]["nome"], "Sem tópico")
        self.assertEqual(resultado["topicos"][0]["relevancia"], 100.0)
        self.assertEqual(
            resultado["topicos"][0]["subtopicos"][0]["nome"],
            "Sem subtópico",
        )

    def test_tempo_medio_por_questao_e_por_grupo(self):
        ids = [10, 11, 12]
        metadados = {
            10: _meta(10, 1, "Tópico A", 101),
            11: _meta(11, 1, "Tópico A", 101),
            12: _meta(12, 2, "Tópico B", 201),
        }
        tentativas = [
            _tentativa(10, True, 10_000, "2026-01-01T10:00:00+00:00"),
            _tentativa(10, False, 20_000, "2026-01-02T10:00:00+00:00"),
            _tentativa(11, True, 30_000, "2026-01-01T10:00:00+00:00"),
            _tentativa(12, True, 0, "2026-01-01T10:00:00+00:00"),
            _tentativa(12, True, MAX_TEMPO_RESPOSTA_MS + 1, "2026-01-02T10:00:00+00:00"),
            _tentativa(12, True, "inválido", "2026-01-03T10:00:00+00:00"),
        ]

        resultado = agregar_estatisticas(ids, metadados, {}, tentativas)
        topicos = {topico["nome"]: topico for topico in resultado["topicos"]}

        self.assertEqual(resultado["questoes"][0]["tempo_medio_ms"], 15_000)
        self.assertEqual(resultado["questoes"][2]["tempo_medio_ms"], None)
        self.assertEqual(resultado["tempo_medio_ms"], 22_500)
        self.assertEqual(resultado["amostras_tempo"], 2)
        self.assertEqual(topicos["Tópico A"]["tempo_medio_ms"], 22_500)
        self.assertEqual(topicos["Tópico A"]["amostras_tempo"], 2)
        self.assertEqual(topicos["Tópico B"]["tempo_medio_ms"], None)
        self.assertEqual(topicos["Tópico B"]["amostras_tempo"], 0)

    def test_horario_invalido_ou_sem_data_perde_para_tentativa_datada(self):
        ids = [10]
        tentativas = [
            _tentativa(10, True, criado_em="2026-01-01T10:00:00+00:00"),
            {
                "id_historico": "sem-data",
                "id_questao": 10,
                "is_correct": False,
                "criado_em": None,
            },
        ]

        resultado = agregar_estatisticas(ids, {}, {}, tentativas)

        self.assertTrue(resultado["questoes"][0]["correta"])


class TestFormatadoresELoader(unittest.TestCase):
    def test_normalizar_tempo_resposta(self):
        self.assertEqual(normalizar_tempo_resposta_ms(12345), 12345)
        self.assertEqual(normalizar_tempo_resposta_ms("12345.4"), 12345)
        self.assertIsNone(normalizar_tempo_resposta_ms(None))
        self.assertIsNone(normalizar_tempo_resposta_ms(True))
        self.assertIsNone(normalizar_tempo_resposta_ms(0))
        self.assertIsNone(normalizar_tempo_resposta_ms(-1))
        self.assertIsNone(normalizar_tempo_resposta_ms(MAX_TEMPO_RESPOSTA_MS + 1))
        self.assertIsNone(normalizar_tempo_resposta_ms("nan"))
        self.assertIsNone(normalizar_tempo_resposta_ms("abc"))

    def test_formatar_percentual(self):
        self.assertEqual(formatar_percentual(20.0), "20%")
        self.assertEqual(formatar_percentual(20.5), "20,5%")
        self.assertEqual(formatar_percentual(None), "—")

    def test_formatar_tempo(self):
        self.assertEqual(formatar_tempo(45_000), "45 s")
        self.assertEqual(formatar_tempo(125_000), "2 min 05 s")
        self.assertEqual(formatar_tempo(3_725_000), "1 h 02 min")
        self.assertEqual(formatar_tempo(None), "—")

    def test_carregar_estatisticas_tolera_coluna_de_tempo_ausente(self):
        from estatisticas_caderno import carregar_estatisticas_caderno

        cliente = MagicMock()
        tabelas = {
            nome: MagicMock()
            for nome in ('view_questoes_completa', 'subtopicos', 'historico_respostas')
        }
        cliente.table.side_effect = lambda nome: tabelas[nome]

        res_meta = MagicMock()
        res_meta.data = [_meta(10, 1, "Tópico A", 101)]
        tabelas['view_questoes_completa'].select.return_value.in_.return_value.execute.return_value = res_meta

        res_sub = MagicMock()
        res_sub.data = [{"id_subtopico": 101, "nome_subtopico": "Sub A1"}]
        tabelas['subtopicos'].select.return_value.in_.return_value.execute.return_value = res_sub

        consulta_com_tempo = MagicMock()
        consulta_sem_tempo = MagicMock()
        consulta_com_tempo.eq.return_value.eq.return_value.in_.return_value.execute.side_effect = Exception(
            "column tempo_resposta_ms does not exist"
        )
        res_hist = MagicMock()
        # Sem a coluna no banco, o fallback também não devolve o campo.
        tentativa_sem_tempo = _tentativa(10, True)
        tentativa_sem_tempo.pop("tempo_resposta_ms", None)
        res_hist.data = [tentativa_sem_tempo]
        consulta_sem_tempo.eq.return_value.eq.return_value.in_.return_value.execute.return_value = res_hist

        def selecionar(colunas):
            if "tempo_resposta_ms" in colunas:
                return consulta_com_tempo
            return consulta_sem_tempo

        tabelas['historico_respostas'].select.side_effect = selecionar

        resultado = carregar_estatisticas_caderno(
            cliente=cliente,
            executar=lambda consulta: consulta.execute(),
            id_usuario=99,
            id_caderno=CADERNO,
            ids_questoes=[10],
        )

        self.assertEqual(resultado["total_questoes"], 1)
        self.assertEqual(resultado["respondidas"], 1)
        self.assertEqual(resultado["acertos"], 1)
        self.assertIsNone(resultado["tempo_medio_ms"])
        self.assertEqual(tabelas['historico_respostas'].select.call_count, 2)
        consulta_com_tempo.eq.assert_called_once_with('id_usuario', '99')
        consulta_com_tempo.eq.return_value.eq.assert_called_once_with(
            'id_caderno', CADERNO
        )
        consulta_sem_tempo.eq.return_value.eq.assert_called_once_with(
            'id_caderno', CADERNO
        )

    def test_carregar_estatisticas_tolera_coluna_id_caderno_ausente(self):
        """Sem a coluna de origem, o caderno aparece zerado em vez de falhar."""
        from estatisticas_caderno import carregar_estatisticas_caderno

        cliente = MagicMock()
        tabelas = {
            nome: MagicMock()
            for nome in ('view_questoes_completa', 'subtopicos', 'historico_respostas')
        }
        cliente.table.side_effect = lambda nome: tabelas[nome]

        res_meta = MagicMock()
        res_meta.data = [_meta(10, 1, "Tópico A", 101)]
        tabelas['view_questoes_completa'].select.return_value.in_.return_value.execute.return_value = res_meta

        res_sub = MagicMock()
        res_sub.data = [{"id_subtopico": 101, "nome_subtopico": "Sub A1"}]
        tabelas['subtopicos'].select.return_value.in_.return_value.execute.return_value = res_sub

        tabelas['historico_respostas'].select.return_value.eq.return_value.eq.return_value.in_.return_value.execute.side_effect = Exception(
            "column historico_respostas.id_caderno does not exist"
        )

        resultado = carregar_estatisticas_caderno(
            cliente=cliente,
            executar=lambda consulta: consulta.execute(),
            id_usuario=99,
            id_caderno=CADERNO,
            ids_questoes=[10],
        )

        self.assertEqual(resultado["total_questoes"], 1)
        self.assertEqual(resultado["respondidas"], 0)
        self.assertEqual(resultado["acertos"], 0)
        self.assertIsNone(resultado["tempo_medio_ms"])
        self.assertEqual(tabelas['historico_respostas'].select.call_count, 1)


if __name__ == '__main__':
    unittest.main()
