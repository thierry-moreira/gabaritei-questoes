import os
import sys
import unittest
from unittest.mock import patch, MagicMock, call

# Adiciona o diretório raiz ao sys.path para garantir que as importações funcionem
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Configura o ambiente de testes
os.environ['FLASK_ENV'] = 'development'
os.environ['FLASK_SECRET_KEY'] = os.environ.get('FLASK_SECRET_KEY', '9f4c2a7e61b83d0f5c9a2e74d18f6b3c0a95e7d2416fb8c3a70d5e29164f8b6a2c')

from app import app
from filtros_questoes import (
    aplicar_filtros_questoes,
    contar_questoes,
    normalizar_filtros,
    normalizar_tags_questao,
)

class TestCadernoBlueprint(unittest.TestCase):

    def setUp(self):
        """Inicializa o cliente de testes do Flask antes de cada teste."""
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        app.config['LOGIN_DISABLED'] = True  # Ignora o decorator @login_required do Flask-Login
        self.client = app.test_client()

    def _mocks_caderno(self, mock_supabase, ids, respondidas=(), progresso=None):
        """Monta as consultas de caderno/questões/histórico usadas pela rota."""
        mocks = {
            nome: MagicMock()
            for nome in ('cadernos', 'caderno_questoes', 'view_questoes_completa', 'historico_respostas')
        }
        mock_supabase.table.side_effect = lambda nome: mocks[nome]

        res_caderno = MagicMock()
        res_caderno.data = [{
            "nome_caderno": "Caderno de retomada",
            "progresso_questao_id": progresso,
        }]
        res_ids = MagicMock()
        res_ids.data = [
            {"id_questao": id_questao, "ordem": indice + 1}
            for indice, id_questao in enumerate(ids)
        ]
        res_historico = MagicMock()
        res_historico.data = [
            {"id_questao": id_questao, "is_correct": True}
            for id_questao in respondidas
        ]
        res_detalhes = MagicMock()
        res_detalhes.data = [
            {
                "id_questao": id_questao,
                "enunciado": f"Questao {id_questao}",
                "alternativas_questao": [],
            }
            for id_questao in ids
        ]

        mocks['cadernos'].select.return_value.eq.return_value.eq.return_value.limit.return_value.execute.return_value = res_caderno
        mocks['caderno_questoes'].select.return_value.eq.return_value.eq.return_value.execute.return_value = res_ids
        mocks['historico_respostas'].select.return_value.eq.return_value.eq.return_value.in_.return_value.execute.return_value = res_historico
        mocks['view_questoes_completa'].select.return_value.in_.return_value.execute.return_value = res_detalhes
        return mocks

    # -------------------------------------------------------------------------
    # Testes das Rotas de Visualização (Painel e Detalhes)
    # -------------------------------------------------------------------------

    @patch('rotas.caderno.safe_execute')
    @patch('flask_login.utils._get_user')
    def test_meus_cadernos_sucesso(self, mock_get_user, mock_safe_execute):
        """Garante a renderização bem-sucedida da listagem de cadernos do aluno."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_user.tema = 'light'
        mock_get_user.return_value = mock_user

        mock_res = MagicMock()
        mock_res.data = [
            {"id_caderno": 1, "nome_caderno": "Meus Favoritos", "id_usuario": 12345, "criado_em": "2026-05-21T12:00:00"}
        ]
        mock_safe_execute.return_value = mock_res

        response = self.client.get('/aluno/meus_cadernos')
        self.assertEqual(response.status_code, 200)
        self.assertIn("Meus Favoritos", response.data.decode('utf-8'))

    @patch('rotas.caderno.carregar_catalogos_filtros')
    @patch('rotas.caderno.safe_execute')
    @patch('flask_login.utils._get_user')
    def test_meus_cadernos_conta_cadernos_das_pastas(
        self, mock_get_user, mock_safe_execute, mock_catalogos
    ):
        """O card da pasta mostra a contagem real e dispensa o empty state global."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        res_pastas = MagicMock()
        res_pastas.data = [
            {"id_pasta": 7, "nome_pasta": "Teste", "criado_em": "2026-12-10T10:00:00"},
            {"id_pasta": 8, "nome_pasta": "Direito", "criado_em": "2026-12-09T10:00:00"},
        ]
        res_contagem = MagicMock()
        res_contagem.data = [
            {"id_pasta": 7},
            {"id_pasta": 7},
            {"id_pasta": None},
        ]
        res_cadernos = MagicMock()
        res_cadernos.data = []
        mock_safe_execute.side_effect = [res_pastas, res_contagem, res_cadernos]
        mock_catalogos.return_value = {
            'materias': [],
            'bancas': [],
            'orgaos': [],
            'escolaridades': [],
            'anos': [],
        }

        response = self.client.get('/aluno/meus_cadernos')
        html = response.data.decode('utf-8')

        self.assertEqual(response.status_code, 200)
        self.assertIn('Teste', html)
        self.assertIn('2/25 cadernos', html)
        self.assertIn('0/25 cadernos', html)
        self.assertNotIn('Sua biblioteca está vazia', html)

    @patch('rotas.caderno.carregar_catalogos_filtros')
    @patch('rotas.caderno.safe_execute')
    @patch('flask_login.utils._get_user')
    def test_meus_cadernos_vazio_mantem_empty_state(
        self, mock_get_user, mock_safe_execute, mock_catalogos
    ):
        """Sem cadernos e sem pastas, a mensagem de biblioteca vazia aparece."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        res_pastas = MagicMock()
        res_pastas.data = []
        res_cadernos = MagicMock()
        res_cadernos.data = []
        mock_safe_execute.side_effect = [res_pastas, res_cadernos]
        mock_catalogos.return_value = {
            'materias': [],
            'bancas': [],
            'orgaos': [],
            'escolaridades': [],
            'anos': [],
        }

        response = self.client.get('/aluno/meus_cadernos')
        html = response.data.decode('utf-8')

        self.assertEqual(response.status_code, 200)
        self.assertIn('Sua biblioteca está vazia', html)

    @patch('rotas.caderno.carregar_catalogos_filtros')
    @patch('rotas.caderno.safe_execute')
    @patch('flask_login.utils._get_user')
    def test_visualizar_pasta_conta_cadernos_e_volta_no_topo(
        self, mock_get_user, mock_safe_execute, mock_catalogos
    ):
        """A pasta com cadernos não exibe vazio e o contador reflete o conteúdo."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        res_pasta = MagicMock()
        res_pasta.data = [{"id_pasta": 7, "nome_pasta": "Teste"}]
        res_cadernos = MagicMock()
        res_cadernos.data = [
            {"id_caderno": 1, "nome_caderno": "teste 1", "criado_em": "2026-12-10T10:00:00"},
            {"id_caderno": 2, "nome_caderno": "teste 2", "criado_em": "2026-12-10T11:00:00"},
        ]
        mock_safe_execute.side_effect = [res_pasta, res_cadernos]
        mock_catalogos.return_value = {
            'materias': [],
            'bancas': [],
            'orgaos': [],
            'escolaridades': [],
            'anos': [],
        }

        response = self.client.get('/aluno/pasta/7')
        html = response.data.decode('utf-8')

        self.assertEqual(response.status_code, 200)
        self.assertIn('teste 1', html)
        self.assertIn('2/25', html)
        self.assertIn('caderno-back-btn', html)
        self.assertNotIn('Esta pasta está vazia', html)

    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_visualizar_caderno_com_historico(self, mock_get_user, mock_supabase):
        """Valida que o caderno exiba as questões salvas correlacionando o histórico de acertos e erros."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        id_caderno = '00000000-0000-4000-8000-000000000001'

        # Sessão com id diferente de propósito: a rota deve usar
        # current_user.id, nunca session['id_usuario'] (legado).
        with self.client.session_transaction() as sess:
            sess['id_usuario'] = 99999

        mocks = {
            nome: MagicMock()
            for nome in ('cadernos', 'caderno_questoes', 'view_questoes_completa', 'historico_respostas')
        }
        mock_supabase.table.side_effect = lambda nome: mocks[nome]

        # 1. Nome do caderno
        mock_res_nome = MagicMock()
        mock_res_nome.data = [{"nome_caderno": "Caderno de Constitucional"}]

        # 2. IDs das questões vinculadas ao caderno
        mock_res_ids = MagicMock()
        mock_res_ids.data = [{"id_questao": 10}, {"id_questao": 11}]

        # 3. Detalhes das questões
        mock_res_detalhes = MagicMock()
        mock_res_detalhes.data = [
            {"id_questao": 10, "enunciado": "Questao 10", "alternativas_questao": []},
            {"id_questao": 11, "enunciado": "Questao 11", "alternativas_questao": []}
        ]

        # 4. Histórico de respostas do aluno para as questões (10: acerto, 11: erro)
        mock_res_historico = MagicMock()
        mock_res_historico.data = [
            {"id_questao": 10, "is_correct": True},
            {"id_questao": 11, "is_correct": False}
        ]

        mocks['cadernos'].select.return_value.eq.return_value.eq.return_value.limit.return_value.execute.return_value = mock_res_nome
        mocks['caderno_questoes'].select.return_value.eq.return_value.eq.return_value.execute.return_value = mock_res_ids
        mocks['view_questoes_completa'].select.return_value.in_.return_value.execute.return_value = mock_res_detalhes
        mocks['historico_respostas'].select.return_value.eq.return_value.eq.return_value.in_.return_value.execute.return_value = mock_res_historico

        # `page=1` explícito: com todas respondidas, a abertura sem page
        # redirecionaria para a última questão (retomada).
        response = self.client.get(f'/aluno/caderno/{id_caderno}?page=1')
        self.assertEqual(response.status_code, 200)
        conteudo = response.data.decode('utf-8')
        self.assertIn("Caderno de Constitucional", conteudo)
        self.assertIn("Questao 10", conteudo)
        self.assertIn("Questao 11", conteudo)

        # O dono é filtrado explicitamente nas duas consultas do caderno.
        self.assertEqual(
            mocks['cadernos'].select.return_value.eq.call_args_list,
            [call('id_caderno', id_caderno)],
        )
        self.assertEqual(
            mocks['cadernos'].select.return_value.eq.return_value.eq.call_args_list,
            [call('id_usuario', 12345)],
        )
        self.assertEqual(
            mocks['caderno_questoes'].select.return_value.eq.call_args_list,
            [call('id_caderno', id_caderno)],
        )
        self.assertEqual(
            mocks['caderno_questoes'].select.return_value.eq.return_value.eq.call_args_list,
            [call('id_usuario', 12345)],
        )
        # O histórico usa current_user.id (12345), não o id legado da sessão,
        # e filtra pelo caderno aberto.
        self.assertEqual(
            mocks['historico_respostas'].select.return_value.eq.call_args_list,
            [call('id_usuario', '12345')],
        )
        self.assertEqual(
            mocks['historico_respostas'].select.return_value.eq.return_value.eq.call_args_list,
            [call('id_caderno', id_caderno)],
        )

    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_visualizar_caderno_alheio_retorna_404(self, mock_get_user, mock_supabase):
        """Caderno de outro aluno: 404 e nenhuma consulta às questões."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        id_caderno = '00000000-0000-4000-8000-000000000002'
        mock_res_vazio = MagicMock()
        mock_res_vazio.data = []

        mocks = {'cadernos': MagicMock()}
        mock_supabase.table.side_effect = lambda nome: mocks[nome]
        mocks['cadernos'].select.return_value.eq.return_value.eq.return_value.limit.return_value.execute.return_value = mock_res_vazio

        response = self.client.get(f'/aluno/caderno/{id_caderno}')

        self.assertEqual(response.status_code, 404)
        self.assertEqual(mock_supabase.table.call_count, 1)
        self.assertEqual(
            mocks['cadernos'].select.return_value.eq.call_args_list,
            [call('id_caderno', id_caderno)],
        )
        self.assertEqual(
            mocks['cadernos'].select.return_value.eq.return_value.eq.call_args_list,
            [call('id_usuario', 12345)],
        )

    # -------------------------------------------------------------------------
    # Testes da Página de Estatísticas do Caderno
    # -------------------------------------------------------------------------

    def _mocks_estatisticas(
        self, mock_supabase, ids, metadados=None, subtopicos=None, tentativas=None
    ):
        """Monta as consultas feitas pela página de estatísticas."""
        mocks = {
            nome: MagicMock()
            for nome in (
                'cadernos',
                'caderno_questoes',
                'view_questoes_completa',
                'subtopicos',
                'historico_respostas',
            )
        }
        mock_supabase.table.side_effect = lambda nome: mocks[nome]

        res_caderno = MagicMock()
        res_caderno.data = [{
            "nome_caderno": "Caderno de retomada",
            "progresso_questao_id": None,
        }]
        res_ids = MagicMock()
        res_ids.data = [
            {"id_questao": id_questao, "ordem": indice + 1}
            for indice, id_questao in enumerate(ids)
        ]
        res_metadados = MagicMock()
        res_metadados.data = metadados or []
        res_subtopicos = MagicMock()
        res_subtopicos.data = subtopicos or []
        res_tentativas = MagicMock()
        res_tentativas.data = tentativas or []

        mocks['cadernos'].select.return_value.eq.return_value.eq.return_value.limit.return_value.execute.return_value = res_caderno
        mocks['caderno_questoes'].select.return_value.eq.return_value.eq.return_value.execute.return_value = res_ids
        mocks['view_questoes_completa'].select.return_value.in_.return_value.execute.return_value = res_metadados
        mocks['subtopicos'].select.return_value.in_.return_value.execute.return_value = res_subtopicos
        mocks['historico_respostas'].select.return_value.eq.return_value.eq.return_value.in_.return_value.execute.return_value = res_tentativas
        return mocks

    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_estatisticas_caderno_renderiza_metricas_e_grupos(
        self, mock_get_user, mock_supabase
    ):
        """Agrega cobertura, acerto, relevância e tempo na página do caderno."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        id_caderno = '00000000-0000-4000-8000-000000000003'
        mocks = self._mocks_estatisticas(
            mock_supabase,
            ids=[10, 11, 12],
            metadados=[
                {
                    "id_questao": 10, "id_topico": 1, "nome_topico": "Tópico A",
                    "id_subtopico": 101, "id_materia": 1, "nome_materia": "Matéria",
                },
                {
                    "id_questao": 11, "id_topico": 1, "nome_topico": "Tópico A",
                    "id_subtopico": 101, "id_materia": 1, "nome_materia": "Matéria",
                },
                {
                    "id_questao": 12, "id_topico": 2, "nome_topico": "Tópico B",
                    "id_subtopico": 201, "id_materia": 1, "nome_materia": "Matéria",
                },
            ],
            subtopicos=[
                {"id_subtopico": 101, "nome_subtopico": "Sub A1"},
                {"id_subtopico": 201, "nome_subtopico": "Sub B1"},
            ],
            tentativas=[
                {
                    "id_historico": "h1", "id_questao": 10, "is_correct": True,
                    "criado_em": "2026-01-01T10:00:00+00:00", "tempo_resposta_ms": 12000,
                },
                {
                    "id_historico": "h2", "id_questao": 11, "is_correct": True,
                    "criado_em": "2026-01-01T10:00:00+00:00", "tempo_resposta_ms": 18000,
                },
            ],
        )

        with self.client.session_transaction() as sess:
            sess['id_usuario'] = 99999

        response = self.client.get(f'/aluno/caderno/{id_caderno}/estatisticas')

        self.assertEqual(response.status_code, 200)
        conteudo = response.data.decode('utf-8')
        self.assertIn("Estatísticas do caderno", conteudo)
        self.assertIn("Caderno de retomada", conteudo)
        self.assertIn("Cobertura do caderno", conteudo)
        self.assertIn("Não respondidas", conteudo)
        # O resumo fica nos cards; o cabeçalho não repete os badges.
        self.assertIn("stats-metric-card", conteudo)
        self.assertNotIn("stats-topbar-meta", conteudo)
        self.assertIn("Tópico A", conteudo)
        self.assertIn("Tópico B", conteudo)
        self.assertIn("Sub A1", conteudo)
        self.assertIn("66,7%", conteudo)
        self.assertIn("15 s", conteudo)

        # A página usa o dono autenticado, nunca o id legado da sessão.
        self.assertEqual(
            mocks['cadernos'].select.return_value.eq.return_value.eq.call_args_list,
            [call('id_usuario', 12345)],
        )
        self.assertEqual(
            mocks['historico_respostas'].select.return_value.eq.call_args_list,
            [call('id_usuario', '12345')],
        )
        self.assertEqual(
            mocks['historico_respostas'].select.return_value.eq.return_value.eq.call_args_list,
            [call('id_caderno', id_caderno)],
        )

    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_estatisticas_caderno_alheio_retorna_404(self, mock_get_user, mock_supabase):
        """Caderno de outro aluno: 404 e nenhuma consulta às questões."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        id_caderno = '00000000-0000-4000-8000-000000000004'
        res_vazio = MagicMock()
        res_vazio.data = []

        mocks = {'cadernos': MagicMock()}
        mock_supabase.table.side_effect = lambda nome: mocks[nome]
        mocks['cadernos'].select.return_value.eq.return_value.eq.return_value.limit.return_value.execute.return_value = res_vazio

        response = self.client.get(f'/aluno/caderno/{id_caderno}/estatisticas')

        self.assertEqual(response.status_code, 404)
        self.assertEqual(mock_supabase.table.call_count, 1)

    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_estatisticas_caderno_vazio_renderiza_estado_vazio(
        self, mock_get_user, mock_supabase
    ):
        """Caderno sem questões não consulta metadados e mostra o empty state."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        id_caderno = '00000000-0000-4000-8000-000000000005'
        mocks = self._mocks_estatisticas(mock_supabase, ids=[])

        response = self.client.get(f'/aluno/caderno/{id_caderno}/estatisticas')

        self.assertEqual(response.status_code, 200)
        conteudo = response.data.decode('utf-8')
        self.assertIn("Este caderno ainda não tem questões", conteudo)
        self.assertEqual(mocks['view_questoes_completa'].select.call_count, 0)
        self.assertEqual(mocks['subtopicos'].select.call_count, 0)
        self.assertEqual(mocks['historico_respostas'].select.call_count, 0)

    # -------------------------------------------------------------------------
    # Testes das APIs de Listagem e Criação
    # -------------------------------------------------------------------------

    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_listar_cadernos_api(self, mock_get_user, mock_supabase):
        """Garante que a API de listagem retorne o array JSON correspondente aos cadernos do usuário."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        mock_res = MagicMock()
        mock_res.data = [{"id_caderno": 1, "nome_caderno": "Meus Favoritos"}]
        mock_supabase.table.return_value.select.return_value.eq.return_value.execute.return_value = mock_res

        response = self.client.get('/api/cadernos')
        self.assertEqual(response.status_code, 200)
        dados = response.get_json()
        self.assertEqual(len(dados), 1)
        self.assertEqual(dados[0]["nome_caderno"], "Meus Favoritos")

    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_criar_caderno_sucesso(self, mock_get_user, mock_supabase):
        """Garante a inserção e criação bem-sucedida do caderno."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        mock_res = MagicMock()
        mock_res.data = [{"id_caderno": 2, "nome_caderno": "Direito Civil", "id_usuario": 12345}]
        mock_supabase.table.return_value.insert.return_value.execute.return_value = mock_res

        response = self.client.post('/api/cadernos/novo', json={"nome": "Direito Civil"})
        self.assertEqual(response.status_code, 200)
        dados = response.get_json()
        self.assertTrue(dados["success"])
        self.assertEqual(dados["caderno"]["nome_caderno"], "Direito Civil")

    @patch('flask_login.utils._get_user')
    def test_criar_caderno_sem_nome(self, mock_get_user):
        """Retorna erro 400 se tentar criar caderno com payload vazio."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_get_user.return_value = mock_user

        response = self.client.post('/api/cadernos/novo', json={})
        self.assertEqual(response.status_code, 400)
        dados = response.get_json()
        self.assertEqual(dados["error"], "Nome do caderno é obrigatório")

    # -------------------------------------------------------------------------
    # Testes de Operações Dinâmicas (Adição, Remoção e Exclusão)
    # -------------------------------------------------------------------------

    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_salvar_questao_no_caderno_sucesso(self, mock_get_user, mock_supabase):
        """Valida a posse do caderno e grava o vínculo questão-caderno."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        id_caderno = '00000000-0000-4000-8000-000000000003'
        mocks = {'cadernos': MagicMock(), 'caderno_questoes': MagicMock()}
        mock_supabase.table.side_effect = lambda nome: mocks[nome]

        mock_res_dono = MagicMock()
        mock_res_dono.data = [{"id_caderno": id_caderno}]
        mocks['cadernos'].select.return_value.eq.return_value.eq.return_value.limit.return_value.execute.return_value = mock_res_dono
        mocks['caderno_questoes'].insert.return_value.execute.return_value = MagicMock()

        response = self.client.post('/api/cadernos/salvar', json={
            "id_caderno": id_caderno,
            "id_questao": "10"
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["success"])

        # F-03: o dono do caderno é checado antes do INSERT.
        self.assertEqual(
            mocks['cadernos'].select.return_value.eq.call_args_list,
            [call('id_caderno', id_caderno)],
        )
        self.assertEqual(
            mocks['cadernos'].select.return_value.eq.return_value.eq.call_args_list,
            [call('id_usuario', 12345)],
        )
        mocks['caderno_questoes'].insert.assert_called_once_with({
            "id_caderno": id_caderno,
            "id_questao": 10,
            "id_usuario": 12345,
        })

    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_salvar_questao_em_caderno_alheio_retorna_404(self, mock_get_user, mock_supabase):
        """Caderno de outro aluno: 404 e nenhum INSERT em caderno_questoes."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        id_caderno = '00000000-0000-4000-8000-000000000004'
        mocks = {'cadernos': MagicMock(), 'caderno_questoes': MagicMock()}
        mock_supabase.table.side_effect = lambda nome: mocks[nome]

        mock_res_vazio = MagicMock()
        mock_res_vazio.data = []
        mocks['cadernos'].select.return_value.eq.return_value.eq.return_value.limit.return_value.execute.return_value = mock_res_vazio

        response = self.client.post('/api/cadernos/salvar', json={
            "id_caderno": id_caderno,
            "id_questao": 10
        })

        self.assertEqual(response.status_code, 404)
        self.assertFalse(response.get_json()["success"])
        mocks['caderno_questoes'].insert.assert_not_called()
        self.assertEqual(mock_supabase.table.call_count, 1)

    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_salvar_questao_sem_dados_retorna_400(self, mock_get_user, mock_supabase):
        """Payload incompleto não chega ao banco."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        response = self.client.post('/api/cadernos/salvar', json={})

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.get_json()["success"])
        mock_supabase.table.assert_not_called()

    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_salvar_questao_duplicada(self, mock_get_user, mock_supabase):
        """Retorna erro 400 amigável em caso de violação de restrição única (questão duplicada)."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        id_caderno = '00000000-0000-4000-8000-000000000005'
        mocks = {'cadernos': MagicMock(), 'caderno_questoes': MagicMock()}
        mock_supabase.table.side_effect = lambda nome: mocks[nome]

        mock_res_dono = MagicMock()
        mock_res_dono.data = [{"id_caderno": id_caderno}]
        mocks['cadernos'].select.return_value.eq.return_value.eq.return_value.limit.return_value.execute.return_value = mock_res_dono
        mocks['caderno_questoes'].insert.return_value.execute.side_effect = Exception(
            "duplicate key value violates unique constraint"
        )

        response = self.client.post('/api/cadernos/salvar', json={
            "id_caderno": id_caderno,
            "id_questao": 10
        })
        self.assertEqual(response.status_code, 400)
        dados = response.get_json()
        self.assertFalse(dados["success"])
        self.assertEqual(dados["error"], "Esta questão já está neste caderno")

    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_salvar_questao_vinculo_inconsistente_retorna_404(self, mock_get_user, mock_supabase):
        """Backstop da FK composta: vínculo cross-tenant vira 404, não 500."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        id_caderno = '00000000-0000-4000-8000-000000000006'
        mocks = {'cadernos': MagicMock(), 'caderno_questoes': MagicMock()}
        mock_supabase.table.side_effect = lambda nome: mocks[nome]

        mock_res_dono = MagicMock()
        mock_res_dono.data = [{"id_caderno": id_caderno}]
        mocks['cadernos'].select.return_value.eq.return_value.eq.return_value.limit.return_value.execute.return_value = mock_res_dono
        mocks['caderno_questoes'].insert.return_value.execute.side_effect = Exception(
            'insert or update on table "caderno_questoes" violates foreign key constraint '
            '"caderno_questoes_caderno_dono_fkey"'
        )

        response = self.client.post('/api/cadernos/salvar', json={
            "id_caderno": id_caderno,
            "id_questao": 10
        })
        self.assertEqual(response.status_code, 404)
        self.assertFalse(response.get_json()["success"])

    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_excluir_caderno_sucesso(self, mock_get_user, mock_supabase):
        """Exclui com sucesso o caderno do aluno ativo."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        mock_supabase.table.return_value.delete.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock()

        response = self.client.post('/api/cadernos/excluir/1')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["success"])

    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_remover_questao_caderno_sucesso(self, mock_get_user, mock_supabase):
        """Deleta com sucesso a vinculação de uma questão ao caderno do aluno."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        mock_supabase.table.return_value.delete.return_value.eq.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock()

        response = self.client.post('/api/cadernos/remover_questao', json={
            "id_caderno": "1",
            "id_questao": "10"
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["success"])

    @patch('flask_login.utils._get_user')
    def test_remover_questao_caderno_formato_invalido(self, mock_get_user):
        """Retorna erro 400 se o ID da questão fornecido for uma string não numérica."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        response = self.client.post('/api/cadernos/remover_questao', json={
            "id_caderno": "1",
            "id_questao": "texto_invalido"
        })
        self.assertEqual(response.status_code, 400)
        dados = response.get_json()
        self.assertFalse(dados["success"])
        self.assertEqual(dados["error"], "Formato do ID da questão inválido.")

    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_visualizar_caderno_respeita_ordem(self, mock_get_user, mock_supabase):
        """A ordem gravada em caderno_questoes define a ordem de exibição."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        id_caderno = '00000000-0000-4000-8000-000000000007'
        mocks = {
            nome: MagicMock()
            for nome in ('cadernos', 'caderno_questoes', 'view_questoes_completa', 'historico_respostas')
        }
        mock_supabase.table.side_effect = lambda nome: mocks[nome]

        mock_res_nome = MagicMock()
        mock_res_nome.data = [{"nome_caderno": "Caderno Ordenado"}]
        mock_res_ids = MagicMock()
        mock_res_ids.data = [
            {"id_questao": 11, "ordem": 2},
            {"id_questao": 10, "ordem": 1},
        ]
        mock_res_detalhes = MagicMock()
        mock_res_detalhes.data = [
            {"id_questao": 11, "enunciado": "Questao 11", "alternativas_questao": []},
            {"id_questao": 10, "enunciado": "Questao 10", "alternativas_questao": []},
        ]
        mock_res_historico = MagicMock()
        mock_res_historico.data = []

        mocks['cadernos'].select.return_value.eq.return_value.eq.return_value.limit.return_value.execute.return_value = mock_res_nome
        mocks['caderno_questoes'].select.return_value.eq.return_value.eq.return_value.execute.return_value = mock_res_ids
        mocks['view_questoes_completa'].select.return_value.in_.return_value.execute.return_value = mock_res_detalhes
        mocks['historico_respostas'].select.return_value.eq.return_value.eq.return_value.in_.return_value.execute.return_value = mock_res_historico

        response = self.client.get(f'/aluno/caderno/{id_caderno}')
        self.assertEqual(response.status_code, 200)

        mocks['caderno_questoes'].select.assert_called_with('id_questao, ordem')
        html = response.data.decode('utf-8')
        self.assertLess(html.index('Questao 10'), html.index('Questao 11'))

    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_visualizar_caderno_retoma_primeira_nao_respondida(
        self, mock_get_user, mock_supabase
    ):
        """21 respondidas de 50 → página 3, questão 22, com cache persistido."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        id_caderno = '00000000-0000-4000-8000-000000000008'
        ids = list(range(1, 51))
        mocks = self._mocks_caderno(
            mock_supabase, ids, respondidas=range(1, 22)
        )

        response = self.client.get(f'/aluno/caderno/{id_caderno}')

        self.assertEqual(response.status_code, 302)
        location = response.headers['Location']
        self.assertIn('page=3', location)
        self.assertIn('#questao-22', location)
        mocks['cadernos'].update.assert_called_with(
            {"progresso_questao_id": 22}
        )
        mocks['cadernos'].update.return_value.eq.assert_any_call(
            'id_caderno', id_caderno
        )
        mocks['cadernos'].update.return_value.eq.return_value.eq.assert_any_call(
            'id_usuario', 12345
        )

    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_visualizar_caderno_pagina_explicita_renderiza_dez(
        self, mock_get_user, mock_supabase
    ):
        """?page=2 busca e renderiza só as 10 questões daquela página."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        id_caderno = '00000000-0000-4000-8000-000000000009'
        ids = list(range(101, 126))
        mocks = self._mocks_caderno(mock_supabase, ids)

        response = self.client.get(f'/aluno/caderno/{id_caderno}?page=2')

        self.assertEqual(response.status_code, 200)
        html = response.data.decode('utf-8')
        self.assertIn('Questao 111', html)
        self.assertIn('Questao 120', html)
        self.assertNotIn('Questao 110', html)
        self.assertNotIn('Questao 121', html)
        self.assertIn('Página 2 de 3', html)
        self.assertIn('name="id_caderno"', html)
        self.assertIn(id_caderno, html)
        self.assertEqual(
            mocks['view_questoes_completa'].select.return_value.in_.call_args,
            call('id_questao', ids[10:20]),
        )

    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_visualizar_caderno_todas_respondidas_retoma_ultima(
        self, mock_get_user, mock_supabase
    ):
        """Sem lacunas, a retomada vai para a última questão do caderno."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        id_caderno = '00000000-0000-4000-8000-000000000010'
        ids = list(range(201, 216))
        self._mocks_caderno(mock_supabase, ids, respondidas=ids)

        response = self.client.get(f'/aluno/caderno/{id_caderno}')

        self.assertEqual(response.status_code, 302)
        location = response.headers['Location']
        self.assertIn('page=2', location)
        self.assertIn('#questao-215', location)

    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_visualizar_caderno_pagina_fora_do_intervalo_e_limitada(
        self, mock_get_user, mock_supabase
    ):
        """?page=99 cai na última página em vez de buscar um offset vazio."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        id_caderno = '00000000-0000-4000-8000-000000000011'
        ids = list(range(301, 326))
        self._mocks_caderno(mock_supabase, ids)

        response = self.client.get(f'/aluno/caderno/{id_caderno}?page=99')

        self.assertEqual(response.status_code, 200)
        html = response.data.decode('utf-8')
        self.assertIn('Questao 325', html)
        self.assertNotIn('Questao 301', html)
        self.assertIn('Página 3 de 3', html)

    @patch('rotas.caderno.carregar_catalogos_filtros')
    @patch('rotas.caderno.safe_execute')
    @patch('flask_login.utils._get_user')
    def test_meus_cadernos_renderiza_criador_por_filtros(
        self, mock_get_user, mock_safe_execute, mock_catalogos
    ):
        """O modal de geração carrega o mesmo macro de filtros da tela de Questões."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        mock_res = MagicMock()
        mock_res.data = []
        mock_safe_execute.return_value = mock_res

        mock_catalogos.return_value = {
            'materias': [{'id_materia': 15, 'nome_materia': 'Português'}],
            'bancas': [{'id_banca': 7, 'nome_banca': 'FGV'}],
            'orgaos': [{
                'id_orgao': 1,
                'nome_orgao': 'TRF',
                'cargos': [{'id_cargo': 2, 'id_orgao': 1, 'nome_cargo': 'Analista'}],
            }],
            'escolaridades': [{'id_nivel': 3, 'descritivo_nivel': 'Superior'}],
            'anos': ['2024', '2023'],
            'tags': ['Miscelânea', 'Jurisprudência/Súmula', 'Doutrina'],
        }

        response = self.client.get('/aluno/meus_cadernos')
        self.assertEqual(response.status_code, 200)

        html = response.data.decode('utf-8')
        self.assertIn('data-filtros-campos', html)
        self.assertIn('id="modalGerarCaderno"', html)
        self.assertIn('id="gerar-nome-caderno"', html)
        self.assertIn('id="m15"', html)
        self.assertIn('id="b7"', html)
        self.assertIn('id="o1"', html)
        self.assertIn('id="c2"', html)
        self.assertIn('id="ano2024"', html)
        self.assertIn('name="tag"', html)
        self.assertIn('value="Jurisprudência/Súmula"', html)
        self.assertIn('criador_caderno.js', html)

    # -------------------------------------------------------------------------
    # Testes do criador de cadernos por filtros (contagem + geração)
    # -------------------------------------------------------------------------

    def test_normalizacao_tags_respeita_array_e_fallback_legado(self):
        casos = (
            (
                'array com múltiplas tags tem precedência',
                {'tags': ['Doutrina', 'Miscelânea'], 'tag': 'Jurisprudência/Súmula'},
                ['Doutrina', 'Miscelânea'],
            ),
            (
                'array vazio não reativa a tag legada',
                {'tags': [], 'tag': 'Doutrina'},
                [],
            ),
            (
                'tags nulo usa a tag legada',
                {'tags': None, 'tag': 'Doutrina'},
                ['Doutrina'],
            ),
            (
                'tags ausente usa a tag legada',
                {'tag': 'Miscelânea'},
                ['Miscelânea'],
            ),
            ('tags nulo sem tag legada fica vazio', {'tags': None, 'tag': None}, []),
            ('colunas ausentes ficam vazias', {}, []),
        )
        for descricao, questao, esperado in casos:
            with self.subTest(descricao=descricao):
                self.assertEqual(normalizar_tags_questao(questao), esperado)

    def test_filtro_tag_busca_no_array_e_no_legado_apenas_com_tags_nulo(self):
        """A tag procurada pode estar no array ou somente na coluna legada."""
        query_view = MagicMock()
        query_view.or_.return_value = query_view

        filtros = normalizar_filtros({'tag': '  Jurisprudência/Súmula  '})
        resultado = aplicar_filtros_questoes(query_view, filtros)

        self.assertEqual(filtros['tag'], ['Jurisprudência/Súmula'])
        self.assertEqual(
            normalizar_filtros({'tag': 'Tag fora do catálogo'})['tag'],
            [],
        )
        self.assertIs(resultado, query_view)
        query_view.or_.assert_called_once_with(
            'tags.cs.{Jurisprudência/Súmula},'
            'and(tags.is.null,tag.eq.Jurisprudência/Súmula)'
        )
        query_view.eq.assert_not_called()

    def test_filtros_multiplos_de_tag_e_escolaridade_usam_ou(self):
        query = self._query_filtros_encadeavel()
        filtros = normalizar_filtros({
            'tag': ['Doutrina', 'Jurisprudência/Súmula', 'Doutrina'],
            'id_nivel': ['2', '3', '2'],
        })

        resultado = aplicar_filtros_questoes(query, filtros)

        self.assertIs(resultado, query)
        self.assertEqual(filtros['tag'], ['Doutrina', 'Jurisprudência/Súmula'])
        self.assertEqual(filtros['id_nivel'], ['2', '3'])
        self.assertEqual(normalizar_filtros({'id_nivel': ' 2 '})['id_nivel'], ['2'])
        query.in_.assert_called_once_with('id_nivel', ['2', '3'])
        query.or_.assert_called_once_with(
            'tags.cs.{Doutrina},and(tags.is.null,tag.eq.Doutrina),'
            'tags.cs.{Jurisprudência/Súmula},'
            'and(tags.is.null,tag.eq.Jurisprudência/Súmula)'
        )

    @staticmethod
    def _query_filtros_encadeavel():
        query = MagicMock()
        query.eq.return_value = query
        query.in_.return_value = query
        query.or_.return_value = query
        return query

    def test_topicos_de_ramos_diferentes_se_somam(self):
        """Tópico de um ramo + subtópico de outro não podem se anular."""
        query = self._query_filtros_encadeavel()
        filtros = normalizar_filtros({
            'id_materia': ['15'],
            'id_topico': ['10'],
            'id_subtopico': ['100'],
        })

        resultado = aplicar_filtros_questoes(query, filtros)

        self.assertIs(resultado, query)
        query.or_.assert_called_once_with(
            'id_topico.in.(10),id_subtopico.in.(100)'
        )
        chamadas = [c.args for c in query.in_.call_args_list]
        self.assertIn(('id_materia', ['15']), chamadas)
        self.assertNotIn(('id_topico', ['10']), chamadas)
        self.assertNotIn(('id_subtopico', ['100']), chamadas)

    def test_orgao_e_cargo_de_ramos_diferentes_se_somam(self):
        """Órgão de um ramo + cargo de outro não podem se anular."""
        query = self._query_filtros_encadeavel()
        filtros = normalizar_filtros({
            'id_orgao': ['3'],
            'id_cargo': ['4'],
        })

        resultado = aplicar_filtros_questoes(query, filtros)

        self.assertIs(resultado, query)
        query.or_.assert_called_once_with('id_orgao.in.(3),id_cargo.in.(4)')
        chamadas = [c.args for c in query.in_.call_args_list]
        self.assertNotIn(('id_orgao', ['3']), chamadas)
        self.assertNotIn(('id_cargo', ['4']), chamadas)

    def test_topico_sem_subtopico_continua_com_in(self):
        query = self._query_filtros_encadeavel()
        filtros = normalizar_filtros({'id_topico': ['10']})

        aplicar_filtros_questoes(query, filtros)

        query.in_.assert_called_once_with('id_topico', ['10'])
        query.or_.assert_not_called()

    def test_contagem_com_topicos_de_ramos_diferentes_nao_zera(self):
        """O contador do modal usa o mesmo OR ao somar ramos diferentes."""
        query = self._query_filtros_encadeavel()
        cliente = MagicMock()
        cliente.table.return_value.select.return_value = query
        executar = MagicMock(return_value=MagicMock(count=10))
        filtros = normalizar_filtros({
            'id_topico': ['10'],
            'id_subtopico': ['100'],
        })

        total = contar_questoes(filtros, cliente=cliente, executar=executar)

        self.assertEqual(total, 10)
        query.or_.assert_called_once_with(
            'id_topico.in.(10),id_subtopico.in.(100)'
        )

    def test_ids_invalidos_nao_entram_no_filtro(self):
        query = self._query_filtros_encadeavel()

        aplicar_filtros_questoes(query, {
            'id_topico': ['10; drop'],
            'id_subtopico': ['-1'],
            'status': 'todas',
        })

        query.in_.assert_not_called()
        query.or_.assert_not_called()

    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_contar_questoes_caderno_normaliza_filtros(self, mock_get_user, mock_supabase):
        """A contagem usa a mesma normalização da tela e responde com o limite."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        with patch('rotas.caderno.contar_questoes', return_value=42) as mock_contar:
            response = self.client.post('/api/cadernos/contar', json={
                "filtros": {
                    "id_materia": ["15", "lixo", "15"],
                    "ano": ["2024", "24"],
                    "status": "status_invalido",
                }
            })

        self.assertEqual(response.status_code, 200)
        dados = response.get_json()
        self.assertTrue(dados["success"])
        self.assertEqual(dados["total"], 42)
        self.assertEqual(dados["limite"], 500)
        self.assertEqual(dados["total_limitado"], 42)

        filtros = mock_contar.call_args.args[0]
        self.assertEqual(filtros["id_materia"], ["15"])
        self.assertEqual(filtros["ano"], ["2024"])
        self.assertEqual(filtros["status"], "todas")

    @patch('rotas.caderno.carregar_historico_respostas', return_value=([10, 11], [10], [11]))
    @patch('rotas.caderno.contar_questoes', return_value=11)
    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_contar_questoes_com_status_usa_historico(
        self, mock_get_user, mock_supabase, mock_contar, mock_historico
    ):
        """Status diferente de 'todas' carrega o histórico do aluno atual."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        response = self.client.post('/api/cadernos/contar', json={
            "filtros": {"status": "acertos"}
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["total"], 11)
        args, kwargs = mock_historico.call_args
        self.assertEqual(args[0], 12345)
        self.assertIs(kwargs["cliente"], mock_supabase)
        self.assertEqual(mock_contar.call_args.kwargs["historico"], ([10, 11], [10], [11]))

    @patch('rotas.caderno.safe_execute')
    @patch('rotas.caderno.selecionar_ids_questoes', return_value=[10, 11, 12])
    @patch('rotas.caderno.contar_questoes', return_value=10)
    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_gerar_caderno_por_filtros_sucesso(
        self, mock_get_user, mock_supabase, mock_contar, mock_selecionar, mock_safe_execute
    ):
        """Gera o caderno via RPC única, enviando IDs reexecutados no backend."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        mock_rpc_res = MagicMock()
        mock_rpc_res.data = [{"id_caderno": "00000000-0000-4000-8000-000000000008", "total": 3}]
        mock_safe_execute.return_value = mock_rpc_res

        response = self.client.post('/api/cadernos/gerar', json={
            "nome": "  Direito Administrativo  ",
            "id_pasta": None,
            "quantidade": 3,
            "ordem": "aleatoria",
            "filtros": {"id_materia": ["15"], "ano": ["2024"]},
        })

        self.assertEqual(response.status_code, 200)
        dados = response.get_json()
        self.assertTrue(dados["success"])
        self.assertEqual(dados["total_questoes"], 3)
        self.assertEqual(
            dados["caderno"]["id_caderno"],
            "00000000-0000-4000-8000-000000000008",
        )
        self.assertEqual(dados["caderno"]["nome_caderno"], "Direito Administrativo")

        mock_supabase.rpc.assert_called_once_with('criar_caderno_com_questoes', {
            'p_nome': "Direito Administrativo",
            'p_id_pasta': None,
            'p_id_usuario': 12345,
            'p_ids_questao': [10, 11, 12],
        })
        self.assertEqual(mock_selecionar.call_args.kwargs["limite"], 3)
        self.assertEqual(mock_selecionar.call_args.kwargs["ordem"], "aleatoria")

    @patch('rotas.caderno.selecionar_ids_questoes')
    @patch('rotas.caderno.contar_questoes', return_value=0)
    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_gerar_caderno_sem_resultados_nao_cria_nada(
        self, mock_get_user, mock_supabase, mock_contar, mock_selecionar
    ):
        """Zero resultados: 400 amigável e nenhuma RPC/INSERT."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        response = self.client.post('/api/cadernos/gerar', json={
            "nome": "Caderno Vazio",
            "filtros": {"id_materia": ["999999"]},
        })

        self.assertEqual(response.status_code, 400)
        dados = response.get_json()
        self.assertFalse(dados["success"])
        self.assertIn("Nenhuma questão", dados["error"])
        mock_selecionar.assert_not_called()
        mock_supabase.rpc.assert_not_called()

    @patch('rotas.caderno.selecionar_ids_questoes')
    @patch('rotas.caderno.contar_questoes', return_value=10)
    @patch('rotas.caderno.safe_execute')
    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_gerar_caderno_com_pasta_de_outro_aluno_retorna_404(
        self, mock_get_user, mock_supabase, mock_safe_execute, mock_contar, mock_selecionar
    ):
        """Pasta inexistente/estrangeira é rejeitada antes de contar questões."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        mock_safe_execute.return_value.data = []

        response = self.client.post('/api/cadernos/gerar', json={
            "nome": "Caderno Alheio",
            "id_pasta": "00000000-0000-4000-8000-000000000009",
            "filtros": {},
        })

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json()["error"], "Pasta não encontrada.")
        mock_contar.assert_not_called()
        mock_selecionar.assert_not_called()
        mock_supabase.rpc.assert_not_called()

    @patch('rotas.caderno.safe_execute')
    @patch('rotas.caderno.selecionar_ids_questoes', return_value=[10, 11, 12])
    @patch('rotas.caderno.contar_questoes', return_value=3)
    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_gerar_caderno_sem_migration_retorna_503(
        self, mock_get_user, mock_supabase, mock_contar, mock_selecionar, mock_safe_execute
    ):
        """RPC ausente (migration pendente) vira 503 com instrução clara."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        mock_safe_execute.side_effect = Exception(
            "Could not find the function public.criar_caderno_com_questoes"
        )

        response = self.client.post('/api/cadernos/gerar', json={
            "nome": "Caderno Pendente",
            "filtros": {"id_materia": ["15"]},
        })

        self.assertEqual(response.status_code, 503)
        dados = response.get_json()
        self.assertFalse(dados["success"])
        self.assertIn("caderno_filtros_ordem.sql", dados["error"])

    @patch('rotas.caderno.contar_questoes')
    @patch('rotas.caderno.supabase')
    @patch('flask_login.utils._get_user')
    def test_gerar_caderno_quantidade_acima_do_limite_retorna_400(
        self, mock_get_user, mock_supabase, mock_contar
    ):
        """Quantidade fora de 1..500 é barrada antes de qualquer consulta."""
        mock_user = MagicMock()
        mock_user.is_authenticated = True
        mock_user.role = 'aluno'
        mock_user.id = 12345
        mock_get_user.return_value = mock_user

        response = self.client.post('/api/cadernos/gerar', json={
            "nome": "Caderno Grande",
            "quantidade": 501,
            "filtros": {},
        })

        self.assertEqual(response.status_code, 400)
        dados = response.get_json()
        self.assertFalse(dados["success"])
        self.assertIn("500", dados["error"])
        mock_contar.assert_not_called()
        mock_supabase.table.assert_not_called()

if __name__ == '__main__':
    unittest.main()
