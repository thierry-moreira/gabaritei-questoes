import os
import sys
import gzip
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

os.environ['FLASK_ENV'] = 'development'
os.environ.setdefault('FLASK_SECRET_KEY', '9f4c2a7e61b83d0f5c9a2e74d18f6b3c0a95e7d2416fb8c3a70d5e29164f8b6a2c')

from app import app


class TestCSP(unittest.TestCase):
    """Regressão das diretivas de CSP endurecidas no F-11."""

    def setUp(self):
        app.config['TESTING'] = True
        self.client = app.test_client()

    def test_diretivas_de_endurecimento_presentes(self):
        resposta = self.client.get('/aluno/login')
        csp = resposta.headers.get('Content-Security-Policy', '')

        self.assertIn("object-src 'none'", csp)
        self.assertIn("base-uri 'self'", csp)
        self.assertIn("frame-ancestors 'self'", csp)
        self.assertIn("form-action 'self'", csp)
        self.assertIn("default-src 'self'", csp)
        script_src = next(trecho for trecho in csp.split(';') if 'script-src' in trecho)
        self.assertNotIn("'unsafe-inline'", script_src)
        self.assertIn("'nonce-", script_src)
        self.assertIn(b'nonce="', resposta.data)

        outra_resposta = self.client.get('/aluno/login')
        self.assertNotEqual(
            resposta.headers.get('Content-Security-Policy'),
            outra_resposta.headers.get('Content-Security-Policy'),
        )

    @patch('flask_login.utils._get_user')
    def test_bloqueio_de_acesso_nao_registra_sessao_ou_tokens(self, mock_get_user):
        usuario = MagicMock()
        usuario.is_authenticated = False
        usuario.role = 'N/A'
        mock_get_user.return_value = usuario
        segredos = ('refresh-token-ficticio', 'access-token-ficticio', 'cookie-ficticio')

        with self.client.session_transaction() as sessao:
            sessao['auth_refresh_token'] = segredos[0]
            sessao['access_token'] = segredos[1]
            sessao['cookie_falso'] = segredos[2]

        with self.assertLogs('utils', level='WARNING') as logs:
            resposta = self.client.get('/aluno/flashcards')

        self.assertEqual(resposta.status_code, 302)
        saida = '\n'.join(logs.output)
        self.assertIn('is_authenticated=False', saida)
        self.assertNotIn('session=', saida)
        self.assertNotIn('auth_refresh_token', saida)
        for segredo in segredos:
            self.assertNotIn(segredo, saida)

    def test_filtro_rich_html_sanitiza_antes_de_marcar_como_seguro(self):
        filtro = app.jinja_env.filters['rich_html']
        saida = str(filtro('<b>válido</b><img src=x onerror=alert(1)><script>alert(1)</script>'))
        self.assertIn('<b>válido</b>', saida)
        self.assertNotIn('onerror', saida)
        self.assertNotIn('script', saida.lower())

    def test_compressao_usa_biblioteca_sem_duplicar_handler_ou_streams(self):
        self.assertFalse(app.config['COMPRESS_STREAMS'])
        resposta = self.client.get('/aluno/login', headers={'Accept-Encoding': 'gzip'})
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.headers.get('Content-Encoding'), 'gzip')
        self.assertIn('Accept-Encoding', resposta.headers.get('Vary', ''))
        conteudo = gzip.decompress(resposta.data).decode('utf-8')
        self.assertIn('<html', conteudo)
        self.assertEqual(resposta.headers.get_all('Content-Encoding'), ['gzip'])

        sem_gzip = self.client.get('/aluno/login')
        self.assertIsNone(sem_gzip.headers.get('Content-Encoding'))


if __name__ == '__main__':
    unittest.main()
