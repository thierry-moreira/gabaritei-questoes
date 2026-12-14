"""Testes da Fase 0 (hotfix do ciclo de edital).

Cobrem os itens que não dependem da migration v2:
* avanço de ciclo sem a RPC `increment` (que não existe no banco);
* rejeição de questão fora do tópico atual antes de qualquer escrita;
* posse explícita na rota de pular tópico;
* remoção do gabarito do HTML e do rótulo "Gerido por IA".
"""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

os.environ.setdefault('FLASK_SECRET_KEY', 'teste-edital-fase-0')

from app import app


def _resposta(data):
    resultado = MagicMock()
    resultado.data = data
    return resultado


class TestHotfixEdital(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        app.config['LOGIN_DISABLED'] = False
        app.config['RATELIMIT_ENABLED'] = False
        self.client = app.test_client()

    def _usuario_aluno(self):
        usuario = MagicMock()
        usuario.is_authenticated = True
        usuario.role = 'aluno'
        usuario.id = 123
        usuario.tema = 'light'
        return usuario

    @patch('rotas.edital._calcular_meta_dinamica', return_value=20)
    @patch('rotas.edital._calcular_peso_topico', return_value=50)
    @patch('rotas.edital._selecionar_proxima_materia', return_value=7)
    @patch('rotas.edital.supabase')
    @patch('rotas.edital.safe_execute')
    def test_avancar_ciclo_nao_chama_rpc_increment(
        self, mock_execute, mock_supabase, _mock_materia, _mock_peso, _mock_meta
    ):
        from rotas import edital as modulo

        respostas = [
            _resposta({'topico_atual_id': 11, 'historico_topicos': []}),
            _resposta([{'id_edital_materia': 7}]),
            _resposta([{'id_edital_topico': 12}]),
            _resposta([{'id_edital_topico': 12}]),  # update de ultimo_estudado_em
            _resposta({'vezes_estudado': 0}),
            _resposta([]),                      # update de vezes_estudado
            _resposta([]),                      # update do progresso
            _resposta({'materias': {'nome_materia': 'Português'}}),
        ]
        mock_execute.side_effect = respostas

        sucesso, mensagem, meta = modulo._avancar_ciclo_edital(1)

        self.assertTrue(sucesso)
        self.assertIn('Português', mensagem)
        self.assertEqual(meta, 20)
        mock_supabase.rpc.assert_not_called()

    @patch('rotas.edital.safe_execute')
    def test_responder_rejeita_questao_de_outro_topico(self, mock_execute):
        from rotas import edital as modulo

        mock_execute.side_effect = [
            _resposta({'id_edital': 1}),                       # posse
            _resposta({'materia_atual_id': 5, 'topico_atual_id': 10}),
            _resposta({'id_topico': 100}),                     # tópico atual do edital
            _resposta({'id_topico': 999}),                     # tópico da questão enviada
        ]

        with patch('flask_login.utils._get_user', return_value=self._usuario_aluno()):
            resposta = self.client.post(
                '/aluno/editais/responder',
                json={'id_edital': 1, 'id_questao': 123, 'alternativa': 'A'},
            )

        self.assertEqual(resposta.status_code, 422)
        self.assertFalse(resposta.get_json()['sucesso'])
        # Nenhum INSERT em historico_respostas: a validação veio antes das escritas.
        self.assertEqual(mock_execute.call_count, 4)

    @patch('rotas.edital._avancar_ciclo_edital')
    @patch('rotas.edital.safe_execute')
    def test_pular_exige_posse_do_edital(self, mock_execute, mock_avancar):
        mock_execute.return_value = _resposta([])

        with patch('flask_login.utils._get_user', return_value=self._usuario_aluno()):
            resposta = self.client.post('/aluno/editais/pular/999')

        self.assertEqual(resposta.status_code, 302)
        self.assertTrue(resposta.headers['Location'].endswith('/aluno/editais'))
        mock_avancar.assert_not_called()

    def test_html_nao_expoe_gabarito_nem_diz_gerido_por_ia(self):
        raiz = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
        with open(os.path.join(raiz, 'templates', 'editais', 'estudar.html'), encoding='utf-8') as arquivo:
            estudar = arquivo.read()
        with open(os.path.join(raiz, 'templates', 'editais', 'dashboard.html'), encoding='utf-8') as arquivo:
            dashboard = arquivo.read()

        self.assertNotIn('data-correta', estudar)
        self.assertNotIn('Gerido por IA', dashboard)


if __name__ == '__main__':
    unittest.main()
