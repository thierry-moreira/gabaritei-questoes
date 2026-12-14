"""Testes das rotas da Fase 3: assistente de cadastro do edital."""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

os.environ.setdefault('FLASK_SECRET_KEY', 'teste-edital-fase-3-rotas')

from app import app
from repositories.edital_repo import MigracaoEditalPendente
from services.edital_importacao import ErroImportacaoEdital
from services.edital_service import DadosEditalInvalidos


def _usuario_aluno():
    usuario = MagicMock()
    usuario.is_authenticated = True
    usuario.role = 'aluno'
    usuario.id = 123
    usuario.tema = 'dark'
    usuario.is_premium = False
    usuario.nome = 'Aluno Teste'
    return usuario


def _catalogo_minimo():
    return {
        'materias': [
            {
                'id_materia': 1,
                'nome_materia': 'Língua Portuguesa',
                'total_questoes': 120,
                'topicos_com_questoes': 1,
                'topicos': [
                    {
                        'id_topico': 10,
                        'nome_topico': 'Crase',
                        'total_questoes': 120,
                    }
                ],
            }
        ],
        'total_materias': 1,
        'total_topicos': 1,
    }


class TestRotasCadastro(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        app.config['RATELIMIT_ENABLED'] = False
        app.config['LOGIN_DISABLED'] = False
        self.client = app.test_client()

        # O context processor global consulta flashcards e ofensiva em toda
        # renderização; nos testes ele não deve tocar a rede.
        patcher_supabase = patch('app.supabase')
        mock_supabase = patcher_supabase.start()
        self.addCleanup(patcher_supabase.stop)
        (
            mock_supabase.table.return_value
            .select.return_value
            .eq.return_value
            .lte.return_value
            .execute.return_value
        ).count = 0
        patcher_ofensiva = patch('app.calcular_ofensiva_usuario', return_value=0)
        patcher_ofensiva.start()
        self.addCleanup(patcher_ofensiva.stop)

    def _get(self, url):
        with patch(
            'flask_login.utils._get_user', return_value=_usuario_aluno()
        ):
            return self.client.get(url)

    def _post(self, url, **kwargs):
        with patch(
            'flask_login.utils._get_user', return_value=_usuario_aluno()
        ):
            return self.client.post(url, **kwargs)

    def test_novo_edital_renderiza_assistente(self):
        dados = {
            'catalogo': _catalogo_minimo(),
            'bancas': [{'id_banca': 1, 'nome_banca': 'FGV'}],
            'editais': [],
        }

        with patch(
            'rotas.edital.edital_service.obter_dados_wizard',
            return_value=dados,
        ):
            resposta = self._get('/aluno/editais/novo')

        self.assertEqual(resposta.status_code, 200)
        html = resposta.get_data(as_text=True)
        self.assertIn('Montar novo edital', html)
        self.assertIn('Língua Portuguesa', html)
        self.assertIn('edital_wizard.js', html)
        self.assertIn('Importar do texto', html)

    def test_novo_edital_com_migracao_pendente_mostra_aviso(self):
        with patch(
            'rotas.edital.edital_service.obter_dados_wizard',
            side_effect=MigracaoEditalPendente('migration ausente'),
        ), patch(
            'rotas.edital.edital_service.listar_editais', return_value=[]
        ):
            resposta = self._get('/aluno/editais/novo')

        self.assertEqual(resposta.status_code, 200)
        self.assertIn(
            'Cadastro temporariamente indisponível',
            resposta.get_data(as_text=True),
        )

    def test_painel_lista_editais_pelo_servico(self):
        editais = [
            {
                'id_edital': 5,
                'titulo': 'Edital do serviço',
                'status': 'ativo',
                'criado_em': '2026-01-01T00:00:00',
            }
        ]

        with patch(
            'rotas.edital.edital_service.listar_editais',
            return_value=editais,
        ):
            resposta = self._get('/aluno/editais')

        self.assertEqual(resposta.status_code, 200)
        self.assertIn('Edital do serviço', resposta.get_data(as_text=True))

    def test_criar_edital_aceita_json_e_devolve_redirect(self):
        with patch(
            'rotas.edital.edital_service.criar_edital',
            return_value={
                'id_edital': 9,
                'titulo': 'Meu edital',
                'materias': 1,
                'topicos': 2,
                'banca_alvo_id': None,
                'data_prova': None,
            },
        ) as mock_criar:
            resposta = self._post(
                '/aluno/editais/criar',
                json={
                    'titulo': 'Meu edital',
                    'materias': [
                        {'id_materia': 1, 'topicos': [{'id_topico': 10}]}
                    ],
                },
            )

        self.assertEqual(resposta.status_code, 200)
        corpo = resposta.get_json()
        self.assertTrue(corpo['sucesso'])
        self.assertEqual(corpo['id_edital'], 9)
        self.assertEqual(corpo['redirect'], '/aluno/editais')
        self.assertEqual(mock_criar.call_args.args[0], 123)

    def test_criar_edital_rejeita_formulario_sem_json(self):
        resposta = self._post(
            '/aluno/editais/criar', data={'titulo': 'Meu edital'}
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertFalse(resposta.get_json()['sucesso'])

    def test_criar_edital_devolve_validacao_do_servico(self):
        with patch(
            'rotas.edital.edital_service.criar_edital',
            side_effect=DadosEditalInvalidos('título inválido'),
        ):
            resposta = self._post(
                '/aluno/editais/criar', json={'titulo': 'x'}
            )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(resposta.get_json()['erro'], 'título inválido')

    def test_criar_edital_com_migracao_pendente_devolve_503(self):
        with patch(
            'rotas.edital.edital_service.criar_edital',
            side_effect=MigracaoEditalPendente('migration ausente'),
        ):
            resposta = self._post(
                '/aluno/editais/criar', json={'titulo': 'Meu edital'}
            )

        self.assertEqual(resposta.status_code, 503)
        self.assertEqual(
            resposta.get_json()['codigo'], 'migracao_pendente'
        )

    def test_modelo_do_edital_devolve_estrutura(self):
        modelo = {
            'id_edital': 5,
            'titulo': 'Modelo',
            'banca_alvo_id': None,
            'data_prova': None,
            'materias': [],
        }

        with patch(
            'rotas.edital.edital_service.obter_modelo_edital',
            return_value=modelo,
        ) as mock_modelo:
            resposta = self._get('/aluno/editais/5/modelo')

        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(resposta.get_json()['sucesso'])
        self.assertEqual(resposta.get_json()['modelo']['titulo'], 'Modelo')
        self.assertEqual(mock_modelo.call_args.args, (5, 123))

    def test_modelo_inexistente_devolve_404(self):
        from services.edital_service import EditalNaoEncontrado

        with patch(
            'rotas.edital.edital_service.obter_modelo_edital',
            side_effect=EditalNaoEncontrado('não encontrado'),
        ):
            resposta = self._get('/aluno/editais/5/modelo')

        self.assertEqual(resposta.status_code, 404)
        self.assertFalse(resposta.get_json()['sucesso'])

    def test_importar_texto_devolve_selecao(self):
        resultado = {
            'selecao': {'materias': [1], 'topicos': [10]},
            'reconhecidos': {'materias': [], 'topicos': []},
            'nao_encontrados': [],
            'caracteres': 100,
        }

        with patch(
            'rotas.edital.edital_service.obter_catalogo',
            return_value=_catalogo_minimo(),
        ), patch(
            'rotas.edital.edital_importacao.interpretar_edital',
            return_value=resultado,
        ) as mock_importar:
            resposta = self._post(
                '/aluno/editais/importar',
                json={'texto': 'conteúdo programático do edital ' * 3},
            )

        self.assertEqual(resposta.status_code, 200)
        corpo = resposta.get_json()
        self.assertTrue(corpo['sucesso'])
        self.assertEqual(corpo['selecao']['topicos'], [10])
        self.assertEqual(mock_importar.call_args.args[0], 123)

    def test_importar_sem_chave_de_ia_devolve_400(self):
        with patch(
            'rotas.edital.edital_service.obter_catalogo',
            return_value=_catalogo_minimo(),
        ), patch(
            'rotas.edital.edital_importacao.interpretar_edital',
            side_effect=ErroImportacaoEdital(
                'configure sua chave', codigo='sem_config'
            ),
        ):
            resposta = self._post(
                '/aluno/editais/importar', json={'texto': 'x' * 100}
            )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(resposta.get_json()['codigo'], 'sem_config')

    def test_importar_sem_resultado_devolve_422(self):
        with patch(
            'rotas.edital.edital_service.obter_catalogo',
            return_value=_catalogo_minimo(),
        ), patch(
            'rotas.edital.edital_importacao.interpretar_edital',
            side_effect=ErroImportacaoEdital(
                'nada encontrado', codigo='sem_resultado'
            ),
        ):
            resposta = self._post(
                '/aluno/editais/importar', json={'texto': 'x' * 100}
            )

        self.assertEqual(resposta.status_code, 422)
        self.assertEqual(resposta.get_json()['codigo'], 'sem_resultado')

    def test_importar_com_migracao_pendente_devolve_503(self):
        with patch(
            'rotas.edital.edital_service.obter_catalogo',
            side_effect=MigracaoEditalPendente('migration ausente'),
        ):
            resposta = self._post(
                '/aluno/editais/importar', json={'texto': 'x' * 100}
            )

        self.assertEqual(resposta.status_code, 503)
        self.assertEqual(
            resposta.get_json()['codigo'], 'migracao_pendente'
        )


if __name__ == '__main__':
    unittest.main()
