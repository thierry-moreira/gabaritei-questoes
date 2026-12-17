import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("FLASK_SECRET_KEY", "9f4c2a7e61b83d0f5c9a2e74d18f6b3c0a95e7d2416fb8c3a70d5e29164f8b6a2c")
from app import app
from services import edital_service
from repositories.edital_repo import MigracaoEditalPendente


def usuario():
    u = MagicMock(); u.is_authenticated = True; u.role = "aluno"; u.id = 123; u.tema = "dark"; u.nome = "Aluno"; u.is_premium = False
    return u


class RotasBase(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True, WTF_CSRF_ENABLED=False, RATELIMIT_ENABLED=False, LOGIN_DISABLED=False)
        self.client = app.test_client()
        p1 = patch("app.supabase"); supabase = p1.start(); self.addCleanup(p1.stop)
        (supabase.table.return_value.select.return_value.eq.return_value.lte.return_value.execute.return_value).count = 0
        p2 = patch("app.calcular_ofensiva_usuario", return_value=0); p2.start(); self.addCleanup(p2.stop)

    def get(self, url):
        with patch("flask_login.utils._get_user", return_value=usuario()): return self.client.get(url)

    def post(self, url, **kw):
        with patch("flask_login.utils._get_user", return_value=usuario()): return self.client.post(url, **kw)


class EstudoRoutesTest(RotasBase):
    def test_proxima_devolve_parcial_sem_gabarito(self):
        resultado = {"sucesso": True, "estado_vazio": False, "questao": {"id_questao": 1, "id_materia": 1, "id_topico": 2,
            "enunciado": "P?", "nome_materia": "M", "nome_topico": "T", "texto_base": None, "titulo_referencia": None,
            "url_imagem": None}, "alternativas": [{"id_alternativa": 3, "letra": "A", "texto_alternativa": "A"}],
            "categoria": "prioridade", "motivo": {"importancia": .2, "dominio": .5, "dias_sem_estudar": None, "erros_pendentes": 0},
            "progresso_ciclo": 10, "progresso_sessao": 0, "numero_ciclo": 1}
        with patch("rotas.edital.edital_service.proxima_questao", return_value=resultado):
            r = self.post("/aluno/editais/10/proxima", json={"tamanho_sessao": 20, "ultimos_topicos": []})
        self.assertEqual(r.status_code, 200); corpo = r.get_json()
        self.assertIn("Por que esta questão?", corpo["html"]); self.assertNotIn("data-correta", corpo["html"])
        self.assertNotIn("resposta_correta", corpo["questao"])

    def test_proxima_estado_vazio(self):
        with patch("rotas.edital.edital_service.proxima_questao", return_value={"sucesso": True, "estado_vazio": True, "mensagem": "Sem pool"}):
            r = self.post("/aluno/editais/10/proxima", json={})
        self.assertTrue(r.get_json()["estado_vazio"])

    def test_proxima_valida_historico(self):
        r = self.post("/aluno/editais/10/proxima", json={"ultimos_topicos": list(range(31))})
        self.assertEqual(r.status_code, 400)

    def test_responder_contrato_completo(self):
        retorno = {"sucesso": True, "correta": True, "letra_correta": "A", "comentario": "Sem comentário.",
            "progresso_sessao": 25, "progresso_ciclo": 50, "ciclo_avancou": False}
        with patch("rotas.edital.edital_service.responder_questao", return_value=retorno) as responder:
            r = self.post("/aluno/editais/responder", json={"id_edital": 10, "id_questao": 1, "alternativa": "A",
                "request_id": "550e8400-e29b-41d4-a716-446655440000", "tempo_ms": 1000})
        self.assertEqual(r.status_code, 200); self.assertEqual(r.get_json()["progresso_ciclo"], 50)
        self.assertEqual(responder.call_args.kwargs["tempo_resposta_ms"], 1000)

    def test_sem_autenticacao_redireciona(self):
        r = self.client.get("/aluno/editais/estudar/10")
        self.assertEqual(r.status_code, 302)

    def test_edital_alheio_api_devolve_404(self):
        with patch("rotas.edital.edital_service.proxima_questao", side_effect=edital_service.EditalNaoEncontrado("sem posse")):
            r = self.post("/aluno/editais/10/proxima", json={})
        self.assertEqual(r.status_code, 404); self.assertFalse(r.get_json()["sucesso"])

    def test_csrf_ausente_e_rejeitado(self):
        app.config["WTF_CSRF_ENABLED"] = True
        with patch("flask_login.utils._get_user", return_value=usuario()), patch("rotas.edital.edital_service.responder_questao") as responder:
            r = self.client.post("/aluno/editais/responder", json={"id_edital": 10, "id_questao": 1})
        self.assertEqual(r.status_code, 400); responder.assert_not_called()


class RotasCatalogoTest(RotasBase):
    def test_criar_retorna_201(self):
        with patch("rotas.edital.edital_service.criar_edital", return_value={"id_edital": 9, "titulo": "Novo"}):
            r = self.post("/aluno/editais/criar", json={"titulo": "Novo", "materias": []})
        self.assertEqual(r.status_code, 201); self.assertEqual(r.get_json()["id_edital"], 9)

    def test_editar_sem_recriar(self):
        with patch("rotas.edital.edital_service.editar_edital", return_value={"id_edital": 9}) as editar:
            r = self.post("/aluno/editais/9/editar", json={"titulo": "Editado"})
        self.assertEqual(r.status_code, 200); self.assertEqual(editar.call_args.args[0], 9)

    def test_status_e_duplicar(self):
        with patch("rotas.edital.edital_service.atualizar_status", return_value={"sucesso": True, "status": "pausado"}):
            r = self.post("/aluno/editais/9/status", json={"status": "pausado"})
        self.assertEqual(r.status_code, 200)
        with patch("rotas.edital.edital_service.duplicar_edital", return_value={"id_edital": 10}):
            r = self.post("/aluno/editais/9/duplicar", json={})
        self.assertEqual(r.status_code, 201)

    def test_modelos_publicados(self):
        with patch("rotas.edital.edital_service.listar_modelos", return_value=[{"id_modelo": 1, "titulo": "Fictício"}]):
            r = self.get("/api/editais/modelos")
        self.assertEqual(r.get_json()["modelos"][0]["titulo"], "Fictício")

    def test_preview_usa_endpoint(self):
        with patch("rotas.edital.edital_service.previsualizar_importancia", return_value={"materias": {"1": 100.0}, "topicos": {}}):
            r = self.post("/aluno/editais/previsualizar-importancia", json={"materias": [{"id_materia": 1, "topicos": [1]}]})
        self.assertEqual(r.status_code, 200)


class MapaRoutesTest(unittest.TestCase):
    def test_rotas_obrigatorias_existem(self):
        regras = {str(r) for r in app.url_map.iter_rules()}
        esperadas = {"/aluno/editais/<int:id_edital>/editar", "/aluno/editais/<int:id_edital>/proxima",
            "/aluno/editais/<int:id_edital>/api/estatisticas", "/aluno/editais/<int:id_edital>/status",
            "/aluno/editais/<int:id_edital>/reiniciar-ciclo", "/aluno/editais/<int:id_edital>/duplicar",
            "/api/editais/modelos", "/aluno/editais/novo-de-modelo/<int:id_modelo>", "/aluno/editais/importar-texto"}
        self.assertTrue(esperadas.issubset(regras))


class CompatibilidadeRoutesTest(RotasBase):
    def test_listagem_abre_com_fallback_e_aviso(self):
        edital = {"id_edital": 1, "titulo": "Legado", "status": "ativo", "numero_ciclo": 1,
            "criado_em": "2026-01-01", "compatibilidade": True, "nota_projetada": None,
            "progresso_ciclo": None, "riscos_eliminacao": []}
        editais = edital_service.ListaEditais([edital], compatibilidade=True)
        with patch("rotas.edital.edital_service.listar_editais", return_value=editais):
            r = self.get("/aluno/editais")
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        self.assertIn("Modo de compatibilidade", html)
        self.assertNotIn("migracao_pendente", html)

    def test_listagem_vazia_tambem_exibe_modo_compatibilidade(self):
        editais = edital_service.ListaEditais(compatibilidade=True)
        with patch("rotas.edital.edital_service.listar_editais", return_value=editais):
            r = self.get("/aluno/editais")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Modo de compatibilidade", r.get_data(as_text=True))

    def test_get_html_sem_rpc_redireciona_em_vez_de_json(self):
        with patch("rotas.edital.edital_service.obter_dados_wizard", side_effect=MigracaoEditalPendente("RPC ausente")):
            r = self.get("/aluno/editais/novo")
        self.assertEqual(r.status_code, 302)
        self.assertNotIn(b"migracao_pendente", r.data)


if __name__ == "__main__": unittest.main()
