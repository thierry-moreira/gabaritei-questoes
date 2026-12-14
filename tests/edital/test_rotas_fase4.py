"""Testes das rotas da Fase 4: sessão de estudo e dashboard."""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

os.environ.setdefault('FLASK_SECRET_KEY', 'teste-edital-fase-4-rotas')

from app import app
from repositories.edital_repo import MigracaoEditalPendente
from services.edital_service import (
    DadosEditalInvalidos,
    EditalNaoEncontrado,
    QuestaoNaoEncontrada,
)


def _usuario_aluno():
    usuario = MagicMock()
    usuario.is_authenticated = True
    usuario.role = 'aluno'
    usuario.id = 123
    usuario.tema = 'dark'
    usuario.is_premium = False
    usuario.nome = 'Aluno Teste'
    return usuario


def _questao(id_questao=11, enunciado='Pergunta 1?'):
    return {
        'questao': {
            'id_questao': id_questao,
            'id_materia': 1,
            'id_topico': 10,
            'nome_materia': 'Língua Portuguesa',
            'nome_topico': 'Crase',
            'enunciado': enunciado,
            'texto_base': None,
            'titulo_referencia': None,
            'url_imagem': None,
        },
        'alternativas': [
            {'id_alternativa': 1, 'letra': 'A', 'texto_alternativa': 'Certa'},
            {'id_alternativa': 2, 'letra': 'B', 'texto_alternativa': 'Errada'},
        ],
    }


def _sessao(itens=None):
    return {
        'edital': {'id_edital': 1, 'titulo': 'Edital teste'},
        'itens': itens
        if itens is not None
        else [
            {'id_questao': 11, 'papel': 'prioridade'},
            {'id_questao': 12, 'papel': 'revisao'},
        ],
        'tamanho_solicitado': 20,
        'foco': None,
        'foco_vazio': False,
        'revisao_forcada': False,
    }


class TestRotaEstudo(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        app.config['RATELIMIT_ENABLED'] = False
        app.config['LOGIN_DISABLED'] = False
        self.client = app.test_client()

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
        patcher_posse = patch(
            'rotas.edital.edital_service.validar_posse_edital',
            return_value={'id_edital': 1, 'id_usuario': 123, 'titulo': 'Edital teste'},
        )
        patcher_posse.start()
        self.addCleanup(patcher_posse.stop)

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

    def test_estudar_monta_sessao_e_renderiza_questao(self):
        with patch(
            'rotas.edital.edital_service.montar_sessao',
            return_value=_sessao(),
        ) as montar, patch(
            'rotas.edital.edital_service.obter_questao_estudo',
            return_value=_questao(),
        ):
            resposta = self._get('/aluno/editais/estudar/1')

        self.assertEqual(resposta.status_code, 200)
        html = resposta.get_data(as_text=True)
        self.assertIn('Pergunta 1?', html)
        self.assertIn('Questão 1 de 2', html)
        self.assertIn('Prioridade', html)
        montar.assert_called_once()

        with self.client.session_transaction() as sessao_flask:
            dados = sessao_flask['edital_sessao_estudo_1']
            self.assertEqual(
                dados['itens'],
                [[11, 'prioridade'], [12, 'revisao']],
            )
            self.assertNotIn('enunciado', dados)

    def test_estudar_pula_questao_indisponivel(self):
        with patch(
            'rotas.edital.edital_service.montar_sessao',
            return_value=_sessao(),
        ), patch(
            'rotas.edital.edital_service.obter_questao_estudo',
            side_effect=[
                QuestaoNaoEncontrada('sumiu'),
                _questao(12, 'Pergunta 2?'),
            ],
        ):
            resposta = self._get('/aluno/editais/estudar/1')

        self.assertEqual(resposta.status_code, 200)
        self.assertIn('Pergunta 2?', resposta.get_data(as_text=True))

        with self.client.session_transaction() as sessao_flask:
            self.assertEqual(
                sessao_flask['edital_sessao_estudo_1']['posicao'], 1
            )

    def test_estudar_sem_questoes_mostra_estado_vazio(self):
        with patch(
            'rotas.edital.edital_service.montar_sessao',
            return_value=_sessao([]),
        ) as montar:
            resposta = self._get('/aluno/editais/estudar/1')
            segunda = self._get('/aluno/editais/estudar/1')

        self.assertEqual(resposta.status_code, 200)
        self.assertIn(
            'Nenhuma questão disponível',
            resposta.get_data(as_text=True),
        )
        self.assertNotIn('Questão 1 de 0', resposta.get_data(as_text=True))
        self.assertEqual(segunda.status_code, 200)
        montar.assert_called_once()

    def test_estudar_com_migracao_pendente_redireciona(self):
        with patch(
            'rotas.edital.edital_service.montar_sessao',
            side_effect=MigracaoEditalPendente('migration ausente'),
        ):
            resposta = self._get('/aluno/editais/estudar/1')

        self.assertEqual(resposta.status_code, 302)
        self.assertTrue(resposta.headers['Location'].endswith('/aluno/editais'))

    def test_estudar_com_edital_de_outro_aluno_redireciona(self):
        with patch(
            'rotas.edital.edital_service.validar_posse_edital',
            side_effect=EditalNaoEncontrado('sem permissão'),
        ) as validar, patch(
            'rotas.edital.edital_service.montar_sessao'
        ) as montar:
            resposta = self._get('/aluno/editais/estudar/1')

        self.assertEqual(resposta.status_code, 302)
        self.assertTrue(resposta.headers['Location'].endswith('/aluno/editais'))
        validar.assert_called_once_with(1, 123)
        montar.assert_not_called()

    def test_estudar_sessao_concluida_revalida_posse(self):
        with self.client.session_transaction() as sessao_flask:
            sessao_flask['edital_sessao_estudo_1'] = {
                'id_edital': 1,
                'titulo': 'Edital antigo',
                'itens': [[11, 'prioridade']],
                'posicao': 1,
                'foco': None,
                'tamanho_solicitado': 20,
                'revisao_forcada': False,
                'foco_vazio': False,
            }

        with patch(
            'rotas.edital.edital_service.validar_posse_edital',
            side_effect=EditalNaoEncontrado('edital removido'),
        ) as validar:
            resposta = self._get('/aluno/editais/estudar/1')

        self.assertEqual(resposta.status_code, 302)
        validar.assert_called_once_with(1, 123)


class TestRotaResponder(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        app.config['RATELIMIT_ENABLED'] = False
        app.config['LOGIN_DISABLED'] = False
        self.client = app.test_client()

        patcher_supabase = patch('app.supabase')
        patcher_supabase.start()
        self.addCleanup(patcher_supabase.stop)
        patcher_ofensiva = patch('app.calcular_ofensiva_usuario', return_value=0)
        patcher_ofensiva.start()
        self.addCleanup(patcher_ofensiva.stop)
        patcher_posse = patch(
            'rotas.edital.edital_service.validar_posse_edital',
            return_value={'id_edital': 1, 'id_usuario': 123, 'titulo': 'Edital teste'},
        )
        patcher_posse.start()
        self.addCleanup(patcher_posse.stop)

    def _post(self, url, **kwargs):
        with patch(
            'flask_login.utils._get_user', return_value=_usuario_aluno()
        ):
            return self.client.post(url, **kwargs)

    def _preparar_sessao(self):
        with self.client.session_transaction() as sessao_flask:
            sessao_flask['edital_sessao_estudo_1'] = {
                'id_edital': 1,
                'titulo': 'Edital teste',
                'itens': [[11, 'prioridade'], [12, 'revisao']],
                'posicao': 0,
                'foco': None,
                'tamanho_solicitado': 20,
                'revisao_forcada': False,
                'foco_vazio': False,
            }

    def test_responder_devolve_proxima_url_e_avanca_fila(self):
        self._preparar_sessao()
        with patch(
            'rotas.edital.edital_service.responder_questao',
            return_value={
                'sucesso': True,
                'id_questao': 11,
                'correta': True,
                'letra_correta': 'A',
                'comentario': 'Muito bem.',
                'duplicada': False,
            },
        ):
            resposta = self._post(
                '/aluno/editais/responder',
                json={
                    'id_edital': 1,
                    'id_questao': 11,
                    'posicao': 0,
                    'alternativa': 'A',
                    'request_id': '550e8400-e29b-41d4-a716-446655440000',
                    'tempo_resposta_ms': 1200,
                },
            )

        self.assertEqual(resposta.status_code, 200)
        corpo = resposta.get_json()
        self.assertTrue(corpo['sucesso'])
        self.assertTrue(corpo['proxima_url'].endswith('/estudar/1?pos=1'))

        with self.client.session_transaction() as sessao_flask:
            self.assertEqual(
                sessao_flask['edital_sessao_estudo_1']['posicao'], 1
            )

    def test_responder_json_invalido_devolve_400(self):
        resposta = self._post(
            '/aluno/editais/responder',
            data='isto não é json',
            content_type='text/plain',
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertFalse(resposta.get_json()['sucesso'])

    def test_responder_rejeita_posicao_que_nao_corresponde_a_questao(self):
        self._preparar_sessao()
        with patch(
            'rotas.edital.edital_service.responder_questao'
        ) as responder:
            resposta = self._post(
                '/aluno/editais/responder',
                json={
                    'id_edital': 1,
                    'id_questao': 11,
                    'posicao': 1,
                    'alternativa': 'A',
                },
            )

        self.assertEqual(resposta.status_code, 409)
        responder.assert_not_called()

    def test_responder_alternativa_invalida_devolve_400(self):
        with patch(
            'rotas.edital.edital_service.responder_questao',
            side_effect=DadosEditalInvalidos('alternativa inválida'),
        ):
            resposta = self._post(
                '/aluno/editais/responder',
                json={'id_edital': 1, 'id_questao': 11, 'alternativa': 'Z'},
            )

        self.assertEqual(resposta.status_code, 400)

    def test_responder_edital_sem_permissao_devolve_403(self):
        with patch(
            'rotas.edital.edital_service.responder_questao',
            side_effect=EditalNaoEncontrado('sem permissão'),
        ):
            resposta = self._post(
                '/aluno/editais/responder',
                json={'id_edital': 1, 'id_questao': 11, 'alternativa': 'A'},
            )

        self.assertEqual(resposta.status_code, 403)

    def test_responder_questao_indisponivel_devolve_404(self):
        with patch(
            'rotas.edital.edital_service.responder_questao',
            side_effect=QuestaoNaoEncontrada('sumiu'),
        ):
            resposta = self._post(
                '/aluno/editais/responder',
                json={'id_edital': 1, 'id_questao': 11, 'alternativa': 'A'},
            )

        self.assertEqual(resposta.status_code, 404)

    def test_responder_migracao_pendente_devolve_503(self):
        with patch(
            'rotas.edital.edital_service.responder_questao',
            side_effect=MigracaoEditalPendente('migration ausente'),
        ):
            resposta = self._post(
                '/aluno/editais/responder',
                json={'id_edital': 1, 'id_questao': 11, 'alternativa': 'A'},
            )

        self.assertEqual(resposta.status_code, 503)
        self.assertEqual(resposta.get_json()['codigo'], 'migracao_pendente')


class TestRotaDashboard(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        app.config['RATELIMIT_ENABLED'] = False
        app.config['LOGIN_DISABLED'] = False
        self.client = app.test_client()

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

    def _dashboard(self):
        return {
            'edital': {
                'id_edital': 1,
                'titulo': 'Edital teste',
                'data_prova': None,
            },
            'geral': {
                'estado': 'em_andamento',
                'taxa': 50,
                'acertadas': 5,
                'tentativas': 10,
                'percentual_concluido': 25,
                'resolvidas': 10,
                'total_questoes': 40,
                'topicos_dominados': 1,
                'topicos_total': 2,
                'topicos_banco_esgotado': 0,
                'dias_sem_estudar': 0,
            },
            'materias': [],
            'topicos': [],
            'ranking': [],
            'banca_alvo_id': None,
            'banca_nome': None,
            'plano': {
                'total_vagas': 20,
                'total_cotas': 10,
                'materias': [],
            },
            'pontos_atencao': [],
        }

    def test_dashboard_renderiza_painel_e_plano(self):
        with patch(
            'rotas.edital.edital_service.obter_dashboard',
            return_value=self._dashboard(),
        ):
            resposta = self._get('/aluno/editais/dashboard/1')

        self.assertEqual(resposta.status_code, 200)
        html = resposta.get_data(as_text=True)
        self.assertIn('Raio-X do Edital', html)
        self.assertIn('50%', html)
        self.assertIn('10 de 20 vagas preenchidas', html)

    def test_dashboard_renderiza_materia_topico_e_prioridade(self):
        dados = self._dashboard()
        materia = {
            'id_edital_materia': 2,
            'id_materia': 1,
            'nome_materia': 'Português',
            'estado': 'banco_esgotado',
            'taxa': 50,
            'resolvidas': 10,
            'total_questoes': 20,
            'cobertura': 50,
            'topicos_dominados': 1,
            'topicos_banco_esgotado': 0,
            'importancia': 60,
            'concluida': False,
            'cota': 8,
        }
        topico = {
            'id_edital_materia': 2,
            'id_materia': 1,
            'id_topico': 10,
            'nome_materia': 'Português',
            'nome_topico': 'Crase',
            'estado': 'dominado',
            'taxa': 80,
            'resolvidas': 10,
            'total_questoes': 10,
            'cobertura': 100,
            'meta': 20,
            'importancia': 45,
            'origem_peso': 'inferido',
            'rotulo_prioridade': 'media',
        }
        dados['materias'] = [materia]
        dados['topicos'] = [topico]
        dados['ranking'] = [topico]
        dados['plano']['materias'] = [materia]
        dados['pontos_atencao'] = [topico]

        with patch(
            'rotas.edital.edital_service.obter_dashboard',
            return_value=dados,
        ):
            resposta = self._get('/aluno/editais/dashboard/1')

        self.assertEqual(resposta.status_code, 200)
        html = resposta.get_data(as_text=True)
        self.assertIn('Banco esgotado', html)
        self.assertIn('Dominado', html)
        self.assertIn('Português', html)
        self.assertIn('Crase', html)
        self.assertIn('Focar', html)
        self.assertIn('Revisar', html)

    def test_dashboard_com_migracao_pendente_redireciona(self):
        with patch(
            'rotas.edital.edital_service.obter_dashboard',
            side_effect=MigracaoEditalPendente('migration ausente'),
        ):
            resposta = self._get('/aluno/editais/dashboard/1')

        self.assertEqual(resposta.status_code, 302)
        self.assertTrue(resposta.headers['Location'].endswith('/aluno/editais'))


if __name__ == '__main__':
    unittest.main()
