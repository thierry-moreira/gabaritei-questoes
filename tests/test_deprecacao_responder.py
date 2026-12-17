import json
import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

os.environ['FLASK_ENV'] = 'development'
os.environ.setdefault('FLASK_SECRET_KEY', '9f4c2a7e61b83d0f5c9a2e74d18f6b3c0a95e7d2416fb8c3a70d5e29164f8b6a2c')

import app as app_module


class TestDeprecacaoResponder(unittest.TestCase):
    def setUp(self):
        app_module.app.config['TESTING'] = True
        app_module.app.config['WTF_CSRF_ENABLED'] = False
        app_module.app.config['LOG_LEGACY_REQUESTS'] = True
        self.addCleanup(app_module.app.config.pop, 'LOG_LEGACY_REQUESTS', None)
        self.client = app_module.app.test_client()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self._limpar_logger()
        self.addCleanup(self._limpar_logger)
        self.env = patch.dict(os.environ, {'GABARITEI_LOCAL_DIR': self.temp_dir.name})
        self.env.start()
        self.addCleanup(self.env.stop)

    def _limpar_logger(self):
        logger = app_module._legacy_logger
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()
        logger.propagate = True

    def test_registra_somente_timestamp_rota_e_status(self):
        response = self.client.post('/api/responder', json={})

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers.get('Deprecation'), 'true')
        arquivo = Path(self.temp_dir.name) / 'endpoints_legados.log'
        self.assertTrue(arquivo.exists())
        conteudo = arquivo.read_text(encoding='utf-8').strip()
        registro = json.loads(conteudo)
        self.assertEqual(set(registro), {'timestamp', 'rota', 'status'})
        self.assertEqual(registro['rota'], '/api/responder')
        self.assertEqual(registro['status'], 302)
        self.assertIsNotNone(datetime.fromisoformat(registro['timestamp']).tzinfo)
        self.assertNotIn('id_usuario', conteudo)
        self.assertNotIn('id_alternativa', conteudo)
        self.assertNotIn('payload', conteudo)

    def test_outras_rotas_nao_recebem_deprecation_nem_geram_log(self):
        response = self.client.get('/aluno/login')

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.headers.get('Deprecation'))
        arquivo = Path(self.temp_dir.name) / 'endpoints_legados.log'
        self.assertFalse(arquivo.exists())

    def test_configuracao_nao_duplica_handler(self):
        app_module._configurar_log_endpoint_legado()
        app_module._configurar_log_endpoint_legado()
        esperado = str(Path(self.temp_dir.name) / 'endpoints_legados.log')
        handlers = [h for h in app_module._legacy_logger.handlers
                    if os.path.realpath(getattr(h, 'baseFilename', '')) == os.path.realpath(esperado)]
        self.assertEqual(len(handlers), 1)


if __name__ == '__main__':
    unittest.main()
