import os
import sys
import unittest
from unittest.mock import patch, MagicMock

# Adiciona o diretório raiz ao sys.path para garantir que as importações funcionem
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Configura o ambiente de testes
os.environ['FLASK_ENV'] = 'development'
os.environ['FLASK_SECRET_KEY'] = os.environ.get('FLASK_SECRET_KEY', '9f4c2a7e61b83d0f5c9a2e74d18f6b3c0a95e7d2416fb8c3a70d5e29164f8b6a2c')

from app import app

class TestAPIBlueprint(unittest.TestCase):

    def setUp(self):
        """Inicializa o cliente de testes do Flask antes de cada teste."""
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        self.client = app.test_client()

    def test_endpoints_legados_de_taxonomia_removidos(self):
        for caminho in ('/api/cargos/10', '/api/subtopicos/1'):
            with self.subTest(caminho=caminho):
                response = self.client.get(caminho)
                self.assertEqual(response.status_code, 404)

    # -------------------------------------------------------------------------
    # Testes de Tópicos e Subtópicos em Cascata (/api/get_assuntos_cascata)
    # -------------------------------------------------------------------------

    @patch('flask_login.utils._get_user')
    def test_api_get_assuntos_cascata_vazia(self, mock_get_user):
        """Retorna uma lista vazia se nenhuma matéria for informada."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_get_user.return_value = mock_user

        response = self.client.post('/api/get_assuntos_cascata', json={"ids_materias": []})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), [])

    @patch('rotas.api.safe_execute')
    @patch('flask_login.utils._get_user')
    def test_api_get_assuntos_cascata_sucesso(self, mock_get_user, mock_safe_execute):
        """Valida que monte a estrutura em árvore correlacionando tópicos a seus subtópicos."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_get_user.return_value = mock_user

        # 1. Mock dos tópicos retornados
        mock_res_topicos = MagicMock()
        mock_res_topicos.data = [
            {"id_topico": 100, "nome_topico": "Direito Constitucional"},
            {"id_topico": 101, "nome_topico": "Direito Administrativo"}
        ]

        # 2. Mock dos subtópicos retornados
        mock_res_sub = MagicMock()
        mock_res_sub.data = [
            {"id_subtopico": 200, "nome_subtopico": "Princípios", "id_topico": 100},
            {"id_subtopico": 201, "nome_subtopico": "Atos", "id_topico": 101}
        ]

        mock_safe_execute.side_effect = [mock_res_topicos, mock_res_sub]

        response = self.client.post('/api/get_assuntos_cascata', json={"ids_materias": [1, 2]})
        self.assertEqual(response.status_code, 200)

        dados = response.get_json()
        self.assertEqual(len(dados), 2)
        
        # Valida que o Direito Constitucional contém os Princípios
        self.assertEqual(dados[0]["nome"], "Direito Constitucional")
        self.assertEqual(len(dados[0]["subtopicos"]), 1)
        self.assertEqual(dados[0]["subtopicos"][0]["nome"], "Princípios")

    @patch('utils.current_user')
    @patch('rotas.api.safe_execute')
    def test_api_get_assuntos_cascata_publica_sem_sessao(self, mock_safe_execute, mock_current_user):
        """A cascata de taxonomia pública funciona sem login ou perfil Flask válido."""
        mock_current_user.is_authenticated = False

        mock_res_topicos = MagicMock()
        mock_res_topicos.data = [{"id_topico": 100, "nome_topico": "Direito Constitucional"}]
        mock_res_sub = MagicMock()
        mock_res_sub.data = [{
            "id_subtopico": 200,
            "nome_subtopico": "Princípios",
            "id_topico": 100,
        }]
        mock_safe_execute.side_effect = [mock_res_topicos, mock_res_sub]

        response = self.client.post('/api/get_assuntos_cascata', json={"ids_materias": [1]})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()[0]["subtopicos"][0]["id"], 200)

    # -------------------------------------------------------------------------
    # Testes de Endpoints de Listagem Auxiliares
    # -------------------------------------------------------------------------

    @patch('rotas.api.safe_execute')
    def test_api_topicos_por_materia(self, mock_safe_execute):
        """Valida a listagem de tópicos filtrados por matéria."""
        mock_res = MagicMock()
        mock_res.data = [{"id_topico": 1, "nome_topico": "Princípio da Legalidade"}]
        mock_safe_execute.return_value = mock_res

        response = self.client.get('/api/topicos/1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()[0]["nome_topico"], "Princípio da Legalidade")

    # -------------------------------------------------------------------------
    # Testes de Salvamento de Preferências (/api/usuario/preferencias)
    # -------------------------------------------------------------------------

    @patch('flask_login.utils._get_user')
    def test_salvar_preferencias_tema_invalido(self, mock_get_user):
        """Retorna 400 se o usuário tentar salvar um tema não cadastrado."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_get_user.return_value = mock_user

        response = self.client.post('/api/usuario/preferencias', json={"tema": "blue"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("Tema inválido", response.get_json().get('error', ''))

    @patch('rotas.api.supabase')
    @patch('flask_login.utils._get_user')
    def test_salvar_preferencias_tema_sucesso(self, mock_get_user, mock_supabase):
        """Grava no banco a preferência do aluno (dark/light) com sucesso."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        mock_res = MagicMock()
        mock_supabase.table.return_value.update.return_value.eq.return_value.execute.return_value = mock_res

        response = self.client.post('/api/usuario/preferencias', json={"tema": "dark"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json().get('success'))
        
        mock_supabase.table.return_value.update.assert_called_once_with({"tema": "dark"})

if __name__ == '__main__':
    unittest.main()
