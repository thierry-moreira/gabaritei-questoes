"""Testes da Fase 1: repositório do edital (sem banco real).

As RPCs e consultas são mockadas. O objetivo é fixar o contrato usado pelo
motor v2: nomes das RPCs, parâmetros, normalização e erros de migration.
"""

import os
import sys
import unittest
import uuid
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

os.environ.setdefault('FLASK_SECRET_KEY', 'teste-edital-fase-1')

from repositories import edital_repo

RAIZ = Path(__file__).resolve().parents[2]
MIGRATIONS_FASE1 = (
    RAIZ / 'docs' / 'migrations' / 'edital_v2_fase1_fundacao.sql',
    RAIZ / 'docs' / 'migrations' / 'edital_v2_fase1_consultas.sql',
    RAIZ / 'docs' / 'migrations' / 'edital_v2_fase1_pool_resposta.sql',
)


class TestRepositorioEdital(unittest.TestCase):
    def _chamada(self, data):
        cliente = MagicMock()
        executar = MagicMock(return_value=MagicMock(data=data))
        return cliente, executar

    def test_obter_desempenho_chama_rpc_com_ordem_do_banco(self):
        cliente, executar = self._chamada({"geral": {"resolvidas": 3}})

        resultado = edital_repo.obter_desempenho(
            10, 20, cliente=cliente, executar=executar
        )

        cliente.rpc.assert_called_once_with(
            'fn_edital_desempenho',
            {'p_id_usuario': 20, 'p_id_edital': 10},
        )
        self.assertEqual(resultado['geral']['resolvidas'], 3)

    def test_buscar_pool_normaliza_limite_papel_e_exclusoes(self):
        cliente, executar = self._chamada([])

        resultado = edital_repo.buscar_pool(
            10,
            20,
            limite=999,
            papel=' Revisao ',
            excluir=[7, 7, 8],
            intervalo_revisao_dias=2,
            intervalo_retencao_dias=10,
            cliente=cliente,
            executar=executar,
        )

        self.assertEqual(resultado, [])
        cliente.rpc.assert_called_once_with(
            'fn_edital_pool',
            {
                'p_id_usuario': 20,
                'p_id_edital': 10,
                'p_limite': 200,
                'p_papel': 'revisao',
                'p_excluir': [7, 8],
                'p_intervalo_revisao_dias': 2,
                'p_intervalo_retencao_dias': 10,
            },
        )

    def test_buscar_pool_rejeita_papel_invalido_sem_chamar_banco(self):
        cliente, executar = self._chamada([])

        with self.assertRaises(edital_repo.DadosEditalInvalidos):
            edital_repo.buscar_pool(
                10, 20, papel='aleatorio', cliente=cliente, executar=executar
            )

        cliente.rpc.assert_not_called()
        executar.assert_not_called()

    def test_registrar_resposta_normaliza_uuid_e_tempo(self):
        cliente, executar = self._chamada({
            'sucesso': True,
            'correta': True,
            'letra_correta': 'A',
            'duplicada': False,
        })
        request_id = uuid.uuid4()

        resultado = edital_repo.registrar_resposta(
            10,
            20,
            30,
            40,
            request_id=request_id,
            tempo_resposta_ms=1500,
            cliente=cliente,
            executar=executar,
        )

        self.assertTrue(resultado['correta'])
        cliente.rpc.assert_called_once_with(
            'fn_edital_registrar_resposta',
            {
                'p_id_usuario': 20,
                'p_id_edital': 10,
                'p_id_questao': 30,
                'p_id_alternativa': 40,
                'p_request_id': str(request_id),
                'p_tempo_resposta_ms': 1500,
            },
        )

    def test_registrar_resposta_rejeita_tempo_invalido(self):
        cliente, executar = self._chamada({'sucesso': True})

        with self.assertRaises(edital_repo.DadosEditalInvalidos):
            edital_repo.registrar_resposta(
                10, 20, 30, 40, tempo_resposta_ms=0,
                cliente=cliente, executar=executar,
            )

        cliente.rpc.assert_not_called()

    def test_registrar_resposta_rejeita_request_id_invalido(self):
        cliente, executar = self._chamada({'sucesso': True})

        with self.assertRaises(edital_repo.DadosEditalInvalidos):
            edital_repo.registrar_resposta(
                10, 20, 30, 40, request_id='nao-e-uuid',
                cliente=cliente, executar=executar,
            )

        cliente.rpc.assert_not_called()

    def test_registrar_resposta_exige_contrato_de_sucesso(self):
        cliente, executar = self._chamada({'sucesso': False})

        with self.assertRaises(edital_repo.ErroRespostaEdital):
            edital_repo.registrar_resposta(
                10, 20, 30, 40, cliente=cliente, executar=executar
            )

    def test_rpc_ausente_vira_migracao_pendente(self):
        cliente = MagicMock()
        executar = MagicMock(
            side_effect=RuntimeError(
                'PGRST202 Could not find the function public.fn_edital_pool'
            )
        )

        with self.assertRaises(edital_repo.MigracaoEditalPendente):
            edital_repo.buscar_pool(10, 20, cliente=cliente, executar=executar)

    def test_obter_edital_devolve_none_quando_nao_ha_linha(self):
        cliente, executar = self._chamada([])

        resultado = edital_repo.obter_edital(
            10, 20, cliente=cliente, executar=executar
        )

        self.assertIsNone(resultado)
        executar.assert_called_once()

    def test_listar_materias_nao_consulta_sem_edital_do_aluno(self):
        cliente, executar = self._chamada([])

        resultado = edital_repo.listar_materias_topicos(
            10, 20, cliente=cliente, executar=executar
        )

        self.assertEqual(resultado, [])
        self.assertEqual(cliente.table.call_count, 1)
        self.assertEqual(executar.call_count, 1)


class TestMigrationsFase1(unittest.TestCase):
    def test_migrations_existem_e_sao_versionadas(self):
        for caminho in MIGRATIONS_FASE1:
            self.assertTrue(caminho.is_file(), f'Migration ausente: {caminho}')

    def test_migrations_nao_sao_destrutivas(self):
        proibidos = (
            'drop table',
            'drop column',
            'truncate ',
            'delete from',
        )
        for caminho in MIGRATIONS_FASE1:
            sql = caminho.read_text(encoding='utf-8').lower()
            for trecho in proibidos:
                self.assertNotIn(trecho, sql, f'{trecho!r} encontrado em {caminho.name}')

    def test_rpcs_da_fase1_estao_nas_migrations_e_no_repositorio(self):
        sql = '\n'.join(caminho.read_text(encoding='utf-8') for caminho in MIGRATIONS_FASE1)
        constantes = (
            'RPC_DESEMPENHO',
            'RPC_DESEMPENHO_SUBTOPICOS',
            'RPC_INCIDENCIA',
            'RPC_COTAS_CICLO',
            'RPC_POOL',
            'RPC_REGISTRAR_RESPOSTA',
        )
        for constante in constantes:
            self.assertTrue(hasattr(edital_repo, constante))
            nome = getattr(edital_repo, constante)
            self.assertIn(nome, sql)


if __name__ == '__main__':
    unittest.main()
