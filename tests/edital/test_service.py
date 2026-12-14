"""Testes dos casos de uso do Edital em Questões v2 (sem banco)."""

import os
import random
import sys
import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

os.environ.setdefault('FLASK_SECRET_KEY', 'teste-edital-fase-2-servico')

from services import edital_service as servico


def _repo_fake():
    repo = MagicMock()
    repo.obter_edital.return_value = {
        'id_edital': 10,
        'id_usuario': 1,
        'titulo': 'Edital teste',
        'status': 'ativo',
        'banca_alvo_id': None,
    }
    repo.obter_desempenho.return_value = {}
    repo.obter_incidencia.return_value = {}
    repo.obter_cotas_ciclo.return_value = {}
    repo.buscar_pool.return_value = []
    repo.registrar_resposta.return_value = {'sucesso': True}
    repo.listar_editais.return_value = []
    return repo


def _desempenho_fixture():
    return {
        'geral': {
            'resolvidas': 2,
            'acertadas': 1,
            'total_questoes': 10,
            'tentativas': 4,
            'taxa': 50,
            'percentual_concluido': 20,
            'tempo_medio_ms': 1000,
        },
        'materias': [
            {
                'id_edital_materia': 1,
                'id_materia': 1,
                'nome_materia': 'Português',
                'ordem': 1,
                'peso_manual': 80,
                'total_questoes': 10,
                'resolvidas': 2,
                'acertadas': 1,
                'taxa': 50,
                'topicos_total': 1,
                'topicos_concluidos': 0,
                'ultima_tentativa_em': '2026-01-08T12:00:00Z',
            }
        ],
        'topicos': [
            {
                'id_edital_topico': 1,
                'id_topico': 1,
                'id_edital_materia': 1,
                'id_materia': 1,
                'nome_topico': 'Crase',
                'nome_materia': 'Português',
                'peso_manual': None,
                'total_questoes': 10,
                'resolvidas': 2,
                'acertadas': 1,
                'tentativas': 4,
                'taxa': 50,
                'ultima_tentativa_em': '2026-01-08T12:00:00Z',
            }
        ],
    }


def _incidencia_fixture():
    return {
        'banca_alvo_id': None,
        'materias': [
            {
                'id_edital_materia': 1,
                'total_questoes': 10,
                'share': 100,
                'peso_manual': 80,
            }
        ],
        'topicos': [
            {
                'id_edital_topico': 1,
                'total_questoes': 10,
                'share': 100,
                'peso_manual': None,
            }
        ],
    }


class TestPainel(unittest.TestCase):
    AGORA = datetime(2026, 1, 10, 12, 0, tzinfo=timezone.utc)

    def test_painel_combina_desempenho_incidencia_e_estados(self):
        repo = _repo_fake()
        repo.obter_desempenho.return_value = _desempenho_fixture()
        repo.obter_incidencia.return_value = _incidencia_fixture()

        painel = servico.obter_painel(10, 1, repo=repo, agora=self.AGORA)

        repo.obter_desempenho.assert_called_once_with(10, 1)
        repo.obter_incidencia.assert_called_once_with(10, 1)

        materia = painel['materias'][0]
        self.assertEqual(materia['importancia'], 100.0)
        self.assertEqual(materia['origem_peso'], 'manual')
        self.assertEqual(materia['cobertura'], 20.0)
        self.assertEqual(materia['estado'], 'em_estudo')
        self.assertEqual(materia['rotulo_prioridade'], 'alta')

        topico = painel['topicos'][0]
        self.assertEqual(topico['importancia'], 100.0)
        self.assertEqual(topico['origem_peso'], 'incidencia')
        self.assertEqual(topico['estado'], 'em_estudo')
        self.assertEqual(topico['meta'], 8)

        self.assertEqual(painel['geral']['estado'], 'em_andamento')
        self.assertEqual(painel['geral']['percentual_concluido'], 20.0)
        self.assertEqual(painel['geral']['topicos_total'], 1)
        self.assertEqual(painel['geral']['topicos_dominados'], 0)
        self.assertEqual(painel['geral']['dias_sem_estudar'], 2)
        self.assertEqual(len(painel['ranking']), 1)
        self.assertEqual(painel['ranking'][0]['nome_topico'], 'Crase')

    def test_painel_marca_banco_esgotado_e_dominio(self):
        repo = _repo_fake()
        desempenho = _desempenho_fixture()
        desempenho['geral'].update(
            {'resolvidas': 10, 'acertadas': 9, 'total_questoes': 10, 'taxa': 90}
        )
        desempenho['materias'][0].update(
            {'resolvidas': 10, 'acertadas': 9, 'taxa': 90}
        )
        desempenho['topicos'][0].update(
            {'resolvidas': 10, 'acertadas': 9, 'taxa': 90}
        )
        repo.obter_desempenho.return_value = desempenho
        repo.obter_incidencia.return_value = _incidencia_fixture()

        painel = servico.obter_painel(10, 1, repo=repo, agora=self.AGORA)

        self.assertEqual(painel['geral']['estado'], 'banco_esgotado')
        self.assertEqual(painel['geral']['percentual_concluido'], 100.0)
        self.assertEqual(painel['topicos'][0]['estado'], 'dominado')
        self.assertTrue(painel['topicos'][0]['dominado'])
        self.assertTrue(painel['topicos'][0]['banco_esgotado'])

    def test_painel_de_edital_ausente_falha_antes_das_rpcs(self):
        repo = _repo_fake()
        repo.obter_edital.return_value = None

        with self.assertRaises(servico.EditalNaoEncontrado):
            servico.obter_painel(10, 1, repo=repo)

        repo.obter_desempenho.assert_not_called()
        repo.obter_incidencia.assert_not_called()

    def test_painel_rejeita_ids_invalidos(self):
        with self.assertRaises(servico.DadosEditalInvalidos):
            servico.obter_painel(0, 1, repo=_repo_fake())


def _cotas_fixture():
    return {
        'geral': {
            'total_questoes': 20,
            'resolvidas': 10,
            'acertadas': 5,
            'taxa': 50,
            'percentual_concluido': 50,
        },
        'materias': [
            {
                'id_edital_materia': 1,
                'id_materia': 1,
                'nome_materia': 'Concluída',
                'ordem': 1,
                'peso_manual': None,
                'topicos_total': 2,
                'topicos_concluidos': 2,
                'total_questoes': 10,
                'resolvidas': 10,
                'acertadas': 10,
                'taxa': 100,
            },
            {
                'id_edital_materia': 2,
                'id_materia': 2,
                'nome_materia': 'Pendente',
                'ordem': 2,
                'peso_manual': None,
                'topicos_total': 2,
                'topicos_concluidos': 0,
                'total_questoes': 10,
                'resolvidas': 0,
                'acertadas': 0,
                'taxa': 0,
            },
        ],
    }


class TestPlanoCiclo(unittest.TestCase):
    def test_plano_exclui_materia_concluida_e_respeita_capacidade(self):
        repo = _repo_fake()
        repo.obter_cotas_ciclo.return_value = _cotas_fixture()

        plano = servico.calcular_plano_ciclo(
            10, 1, total_vagas=40, repo=repo
        )

        por_nome = {
            materia['nome_materia']: materia for materia in plano['materias']
        }
        self.assertTrue(por_nome['Concluída']['concluida'])
        self.assertEqual(por_nome['Concluída']['cota'], 0)
        self.assertFalse(por_nome['Pendente']['concluida'])
        self.assertEqual(por_nome['Pendente']['cota'], 10)
        self.assertEqual(plano['total_cotas'], 10)
        self.assertEqual(plano['total_vagas'], 40)

    def test_plano_da_mais_cotas_para_materia_mais_fragil(self):
        repo = _repo_fake()
        cotas = _cotas_fixture()
        cotas['materias'][0].update(
            {
                'topicos_concluidos': 0,
                'resolvidas': 5,
                'acertadas': 5,
                'taxa': 100,
            }
        )
        cotas['materias'][1].update(
            {'resolvidas': 5, 'acertadas': 0, 'taxa': 0}
        )
        repo.obter_cotas_ciclo.return_value = cotas

        plano = servico.calcular_plano_ciclo(
            10, 1, total_vagas=10, repo=repo
        )

        primeira, segunda = plano['materias']
        self.assertEqual(plano['total_cotas'], 10)
        self.assertGreater(segunda['cota'], primeira['cota'])
        self.assertTrue(all(materia['cota'] >= 1 for materia in plano['materias']))

    def test_plano_com_todas_as_materias_concluidas_nao_gera_cotas(self):
        repo = _repo_fake()
        cotas = _cotas_fixture()
        for materia in cotas['materias']:
            materia['topicos_concluidos'] = materia['topicos_total']
        repo.obter_cotas_ciclo.return_value = cotas

        plano = servico.calcular_plano_ciclo(10, 1, repo=repo)

        self.assertEqual(plano['total_cotas'], 0)
        self.assertTrue(all(materia['cota'] == 0 for materia in plano['materias']))

    def test_plano_de_edital_ausente_nao_consulta_cotas(self):
        repo = _repo_fake()
        repo.obter_edital.return_value = None

        with self.assertRaises(servico.EditalNaoEncontrado):
            servico.calcular_plano_ciclo(10, 1, repo=repo)

        repo.obter_cotas_ciclo.assert_not_called()

    def test_plano_usa_ciclo_padrao_quando_vagas_nao_sao_informadas(self):
        repo = _repo_fake()
        repo.obter_cotas_ciclo.return_value = _cotas_fixture()

        plano = servico.calcular_plano_ciclo(
            10, 1, total_vagas=None, repo=repo
        )

        self.assertEqual(plano['total_vagas'], 40)


def _pools():
    return {
        'prioridade': [
            {
                'id_questao': indice + 1,
                'id_materia': 1,
                'id_topico': 1,
                'prioridade_base': 100 - indice,
                'ultima_tentativa_em': None,
            }
            for indice in range(20)
        ],
        'revisao': [
            {
                'id_questao': indice + 101,
                'id_materia': 1,
                'id_topico': 1,
                'prioridade_base': 50,
                'ultima_tentativa_em': '2026-01-01T12:00:00Z',
            }
            for indice in range(20)
        ],
        'cobertura': [
            {
                'id_questao': indice + 201,
                'id_materia': 1,
                'id_topico': 1,
                'prioridade_base': 30,
                'ultima_tentativa_em': None,
            }
            for indice in range(20)
        ],
    }


class TestMontarSessao(unittest.TestCase):
    def test_sessao_consulta_os_tres_papeis_e_intercala(self):
        repo = _repo_fake()
        pools = _pools()
        chamadas = []

        def buscar(id_edital, id_usuario, **kwargs):
            chamadas.append(kwargs)
            return pools[kwargs['papel']]

        repo.buscar_pool.side_effect = buscar

        resultado = servico.montar_sessao(
            10, 1, tamanho=10, repo=repo, rng=random.Random(2)
        )

        self.assertEqual(
            [chamada['papel'] for chamada in chamadas],
            ['prioridade', 'revisao', 'cobertura'],
        )
        self.assertEqual(
            {chamada['limite'] for chamada in chamadas}, {60}
        )
        self.assertEqual(resultado['tamanho'], 10)
        self.assertEqual(resultado['papeis'], {
            'prioridade': 6,
            'revisao': 2,
            'cobertura': 2,
        })
        self.assertFalse(resultado['foco_vazio'])
        self.assertFalse(resultado['revisao_forcada'])
        self.assertEqual(
            len({item['id_questao'] for item in resultado['itens']}), 10
        )

    def test_sessao_forca_revisao_quando_nada_esta_vencido(self):
        repo = _repo_fake()
        forcadas = _pools()['revisao'][:5]
        chamadas = []

        def buscar(id_edital, id_usuario, **kwargs):
            chamadas.append(kwargs)
            if (
                kwargs['papel'] == 'revisao'
                and kwargs['intervalo_revisao_dias'] == 0
            ):
                return forcadas
            return []

        repo.buscar_pool.side_effect = buscar

        resultado = servico.montar_sessao(10, 1, tamanho=10, repo=repo)

        self.assertEqual(len(chamadas), 4)
        self.assertEqual(chamadas[-1]['papel'], 'revisao')
        self.assertEqual(chamadas[-1]['intervalo_revisao_dias'], 0)
        self.assertEqual(chamadas[-1]['intervalo_retencao_dias'], 0)
        self.assertEqual(resultado['tamanho'], 5)
        self.assertTrue(resultado['revisao_forcada'])

    def test_sessao_com_foco_vazio_cai_para_o_edital_inteiro(self):
        repo = _repo_fake()
        pools = _pools()

        def buscar(id_edital, id_usuario, **kwargs):
            return pools[kwargs['papel']]

        repo.buscar_pool.side_effect = buscar

        resultado = servico.montar_sessao(
            10,
            1,
            tamanho=5,
            foco={'id_materia': 99},
            repo=repo,
            rng=random.Random(4),
        )

        self.assertTrue(resultado['foco_vazio'])
        self.assertEqual(resultado['foco'], {'id_materia': 99})
        self.assertEqual(len(resultado['itens']), 5)
        self.assertTrue(
            all(item['id_materia'] == 1 for item in resultado['itens'])
        )

    def test_sessao_sem_questoes_devolve_estrutura_vazia(self):
        repo = _repo_fake()

        resultado = servico.montar_sessao(10, 1, tamanho=10, repo=repo)

        self.assertEqual(resultado['itens'], [])
        self.assertEqual(resultado['tamanho'], 0)
        self.assertFalse(resultado['revisao_forcada'])
        self.assertEqual(repo.buscar_pool.call_count, 4)

    def test_sessao_de_edital_ausente_falha_antes_do_pool(self):
        repo = _repo_fake()
        repo.obter_edital.return_value = None

        with self.assertRaises(servico.EditalNaoEncontrado):
            servico.montar_sessao(10, 1, repo=repo)

        repo.buscar_pool.assert_not_called()


class TestRegistrarResposta(unittest.TestCase):
    def test_resposta_delega_ids_e_metadados_ao_repositorio(self):
        repo = _repo_fake()
        repo.registrar_resposta.return_value = {
            'sucesso': True,
            'correta': True,
            'letra_correta': 'B',
            'duplicada': False,
        }

        dados = servico.registrar_resposta(
            10,
            1,
            555,
            2222,
            request_id='00000000-0000-0000-0000-000000000001',
            tempo_resposta_ms=1500,
            repo=repo,
        )

        repo.registrar_resposta.assert_called_once_with(
            10,
            1,
            555,
            2222,
            request_id='00000000-0000-0000-0000-000000000001',
            tempo_resposta_ms=1500,
        )
        self.assertTrue(dados['correta'])

    def test_resposta_rejeita_id_invalido_antes_do_repositorio(self):
        repo = _repo_fake()

        with self.assertRaises(servico.DadosEditalInvalidos):
            servico.registrar_resposta(10, 1, 0, 2222, repo=repo)
        with self.assertRaises(servico.DadosEditalInvalidos):
            servico.registrar_resposta(10, 1, 555, 'abc', repo=repo)
        with self.assertRaises(servico.DadosEditalInvalidos):
            servico.registrar_resposta('x', 1, 555, 2222, repo=repo)

        repo.registrar_resposta.assert_not_called()

    def test_resposta_com_retorno_invalido_levanta_erro(self):
        repo = _repo_fake()
        repo.registrar_resposta.return_value = None

        with self.assertRaises(RuntimeError):
            servico.registrar_resposta(10, 1, 555, 2222, repo=repo)

    def test_resposta_duplicada_e_repassada_ao_chamador(self):
        repo = _repo_fake()
        repo.registrar_resposta.return_value = {
            'sucesso': True,
            'correta': False,
            'duplicada': True,
        }

        dados = servico.registrar_resposta(10, 1, 555, 2222, repo=repo)

        self.assertTrue(dados['duplicada'])

    def test_resposta_rejeita_request_id_invalido_sem_chamar_repositorio(self):
        repo = _repo_fake()

        with self.assertRaises(servico.DadosEditalInvalidos):
            servico.registrar_resposta(
                10, 1, 555, 2222, request_id='nao-e-uuid', repo=repo
            )

        repo.registrar_resposta.assert_not_called()

    def test_resposta_normaliza_uuid_para_texto_canonico(self):
        import uuid

        repo = _repo_fake()
        repo.registrar_resposta.return_value = {'sucesso': True}
        identificador = uuid.UUID('00000000-0000-4000-8000-0000000000AB')

        servico.registrar_resposta(
            10, 1, 555, 2222, request_id=identificador, repo=repo
        )

        self.assertEqual(
            repo.registrar_resposta.call_args.kwargs['request_id'],
            '00000000-0000-4000-8000-0000000000ab',
        )


class TestListarEditais(unittest.TestCase):
    def test_lista_garante_status_e_ignora_itens_invalidos(self):
        repo = _repo_fake()
        repo.listar_editais.return_value = [
            {'id_edital': 1, 'titulo': 'Sem status'},
            {'id_edital': 2, 'titulo': 'Concluído', 'status': 'concluido'},
            'lixo',
            None,
        ]

        editais = servico.listar_editais(1, repo=repo)

        self.assertEqual(len(editais), 2)
        self.assertEqual(editais[0]['status'], 'ativo')
        self.assertEqual(editais[1]['status'], 'concluido')

    def test_lista_rejeita_usuario_invalido(self):
        repo = _repo_fake()

        with self.assertRaises(servico.DadosEditalInvalidos):
            servico.listar_editais(0, repo=repo)

        repo.listar_editais.assert_not_called()


class TestLimitesDeEntrada(unittest.TestCase):
    def test_tamanho_da_sessao_e_limitado_ao_intervalo_configurado(self):
        repo = _repo_fake()
        repo.buscar_pool.return_value = _pools()['prioridade']

        pequena = servico.montar_sessao(10, 1, tamanho=0, repo=repo)
        self.assertEqual(pequena['tamanho_solicitado'], 1)

        grande = servico.montar_sessao(10, 1, tamanho=10_000, repo=repo)
        self.assertEqual(grande['tamanho_solicitado'], 100)

    def test_tamanho_invalido_levanta_erro_de_dados(self):
        with self.assertRaises(servico.DadosEditalInvalidos):
            servico.montar_sessao(10, 1, tamanho='muitas', repo=_repo_fake())

    def test_foco_invalido_e_ignorado(self):
        repo = _repo_fake()
        capturado = {}

        def buscar(id_edital, id_usuario, **kwargs):
            capturado.update(kwargs)
            return []

        repo.buscar_pool.side_effect = buscar

        resultado = servico.montar_sessao(
            10, 1, foco={'id_materia': 'abc', 'id_topico': -2}, repo=repo
        )

        self.assertIsNone(resultado['foco'])
        self.assertFalse(resultado['foco_vazio'])
        self.assertEqual(capturado['limite'], 60)

    def test_foco_aumenta_limite_do_pool_por_papel(self):
        repo = _repo_fake()
        chamadas = []

        def buscar(id_edital, id_usuario, **kwargs):
            chamadas.append(kwargs)
            return []

        repo.buscar_pool.side_effect = buscar

        servico.montar_sessao(
            10, 1, tamanho=10, foco={'id_topico': 3}, repo=repo
        )

        self.assertEqual([chamada['limite'] for chamada in chamadas], [200] * 4)
        self.assertEqual(
            chamadas[-1]['intervalo_revisao_dias'], 0
        )


if __name__ == '__main__':
    unittest.main()


