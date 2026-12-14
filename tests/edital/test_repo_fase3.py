"""Testes da Fase 3: catálogo, criação e modelo no repositório (sem banco)."""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

os.environ.setdefault('FLASK_SECRET_KEY', 'teste-edital-fase-3-repo')

from repositories import edital_repo

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
MIGRATION = os.path.join(
    RAIZ, 'docs', 'migrations', 'edital_v2_fase3_cadastro.sql'
)


class TestRepositorioCadastro(unittest.TestCase):
    def _chamada(self, data):
        cliente = MagicMock()
        executar = MagicMock(return_value=MagicMock(data=data))
        return cliente, executar

    def test_obter_catalogo_chama_rpc_e_normaliza_lista(self):
        cliente, executar = self._chamada([
            {
                'materias': [{'id_materia': 1}],
                'topicos': [{'id_topico': 2}],
            }
        ])

        resultado = edital_repo.obter_catalogo(
            cliente=cliente, executar=executar
        )

        cliente.rpc.assert_called_once_with('fn_edital_catalogo', {})
        self.assertEqual(resultado['materias'], [{'id_materia': 1}])
        self.assertEqual(resultado['topicos'], [{'id_topico': 2}])

    def test_obter_catalogo_tolera_resposta_vazia(self):
        cliente, executar = self._chamada(None)

        resultado = edital_repo.obter_catalogo(
            cliente=cliente, executar=executar
        )

        self.assertEqual(resultado, {'materias': [], 'topicos': []})

    def test_listar_bancas_consulta_tabela(self):
        cliente, executar = self._chamada(
            [{'id_banca': 1, 'nome_banca': 'FGV'}]
        )

        resultado = edital_repo.listar_bancas(
            cliente=cliente, executar=executar
        )

        self.assertEqual(resultado[0]['nome_banca'], 'FGV')
        cliente.table.assert_called_once_with('bancas')
        executar.assert_called_once()

    def test_criar_edital_envia_estrutura_e_devolve_id(self):
        cliente, executar = self._chamada(
            {'sucesso': True, 'id_edital': 42}
        )
        estrutura = [
            {
                'id_materia': 1,
                'peso_manual': 80.0,
                'topicos': [{'id_topico': 10, 'peso_manual': None}],
            }
        ]

        identificador = edital_repo.criar_edital(
            7,
            '  Meu edital  ',
            estrutura,
            banca_alvo_id=3,
            data_prova='2026-06-01',
            cliente=cliente,
            executar=executar,
        )

        self.assertEqual(identificador, 42)
        cliente.rpc.assert_called_once_with(
            'fn_edital_criar',
            {
                'p_id_usuario': 7,
                'p_titulo': 'Meu edital',
                'p_estrutura': estrutura,
                'p_banca_alvo_id': 3,
                'p_data_prova': '2026-06-01',
            },
        )

    def test_criar_edital_aceita_data_nula(self):
        cliente, executar = self._chamada(
            {'sucesso': True, 'id_edital': 42}
        )

        edital_repo.criar_edital(
            7,
            'Meu edital',
            [{'id_materia': 1, 'topicos': [1]}],
            data_prova=None,
            cliente=cliente,
            executar=executar,
        )

        parametros = cliente.rpc.call_args.args[1]
        self.assertIsNone(parametros['p_data_prova'])
        self.assertIsNone(parametros['p_banca_alvo_id'])

    def test_criar_edital_rejeita_titulo_vazio_sem_chamar_rpc(self):
        cliente, executar = self._chamada({})

        with self.assertRaises(edital_repo.DadosEditalInvalidos):
            edital_repo.criar_edital(
                7, '   ', [{'id_materia': 1}],
                cliente=cliente, executar=executar,
            )

        cliente.rpc.assert_not_called()

    def test_criar_edital_rejeita_estrutura_vazia(self):
        cliente, executar = self._chamada({})

        with self.assertRaises(edital_repo.DadosEditalInvalidos):
            edital_repo.criar_edital(
                7, 'Edital', [], cliente=cliente, executar=executar
            )

        cliente.rpc.assert_not_called()

    def test_criar_edital_rejeita_data_invalida(self):
        cliente, executar = self._chamada({})

        with self.assertRaises(edital_repo.DadosEditalInvalidos):
            edital_repo.criar_edital(
                7, 'Edital', [{'id_materia': 1}],
                data_prova='31/02/2026',
                cliente=cliente, executar=executar,
            )

        cliente.rpc.assert_not_called()

    def test_criar_edital_exige_contrato_de_sucesso(self):
        cliente, executar = self._chamada({'sucesso': False})

        with self.assertRaises(edital_repo.ErroCriacaoEdital):
            edital_repo.criar_edital(
                7, 'Edital', [{'id_materia': 1}],
                cliente=cliente, executar=executar,
            )

    def test_criar_edital_rejeita_id_devolvido_invalido(self):
        cliente, executar = self._chamada(
            {'sucesso': True, 'id_edital': 'abc'}
        )

        with self.assertRaises(edital_repo.ErroCriacaoEdital):
            edital_repo.criar_edital(
                7, 'Edital', [{'id_materia': 1}],
                cliente=cliente, executar=executar,
            )

    def test_criar_edital_rpc_ausente_vira_migracao_pendente(self):
        cliente = MagicMock()
        executar = MagicMock(
            side_effect=RuntimeError(
                'PGRST202 Could not find the function public.fn_edital_criar'
            )
        )

        with self.assertRaises(edital_repo.MigracaoEditalPendente):
            edital_repo.criar_edital(
                7, 'Edital', [{'id_materia': 1}],
                cliente=cliente, executar=executar,
            )

    def test_obter_estrutura_devolve_none_sem_edital(self):
        with patch.object(edital_repo, 'obter_edital', return_value=None):
            resultado = edital_repo.obter_estrutura_edital(1, 7)

        self.assertIsNone(resultado)

    def test_obter_estrutura_monta_arvore_do_edital(self):
        edital = {
            'id_edital': 1,
            'titulo': 'Modelo',
            'banca_alvo_id': 2,
            'data_prova': '2026-06-01',
        }
        linhas = [
            {
                'id_materia': 10,
                'peso': 80,
                'editais_topicos': [
                    {'id_topico': 100, 'peso': 55},
                    {'id_topico': 101, 'peso': None},
                ],
            },
            {
                'id_materia': 11,
                'peso': None,
                'editais_topicos': [],
            },
        ]

        with patch.object(edital_repo, 'obter_edital', return_value=edital), \
                patch.object(
                    edital_repo, 'listar_materias_topicos', return_value=linhas
                ):
            resultado = edital_repo.obter_estrutura_edital(1, 7)

        self.assertEqual(resultado['titulo'], 'Modelo')
        self.assertEqual(len(resultado['materias']), 1)
        materia = resultado['materias'][0]
        self.assertEqual(materia['id_materia'], 10)
        self.assertEqual(materia['peso_manual'], 80)
        self.assertEqual(len(materia['topicos']), 2)
        self.assertEqual(materia['topicos'][0]['id_topico'], 100)


class TestMigrationFase3(unittest.TestCase):
    def _conteudo(self):
        with open(MIGRATION, encoding='utf-8') as arquivo:
            return arquivo.read().lower()

    def test_migration_existe(self):
        self.assertTrue(os.path.isfile(MIGRATION))

    def test_migration_nao_e_destrutiva(self):
        sql = self._conteudo()
        for proibido in ('drop table', 'drop column', 'delete from', 'truncate'):
            self.assertNotIn(proibido, sql, f'Operação destrutiva: {proibido}')

    def test_migration_cria_funcoes_com_seguranca(self):
        sql = self._conteudo()
        self.assertIn('fn_edital_catalogo', sql)
        self.assertIn('fn_edital_criar', sql)
        self.assertIn('security invoker', sql)
        self.assertIn("set search_path = ''", sql)
        self.assertIn('eh_dono_do_aluno', sql)

    def test_grants_nao_incluem_anon(self):
        sql = self._conteudo()
        self.assertIn('from public, anon', sql)
        self.assertIn('to authenticated, service_role', sql)


if __name__ == '__main__':
    unittest.main()
