"""Testes puros da importação de texto por IA (Fase 3, etapa 3b)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

os.environ.setdefault('FLASK_SECRET_KEY', '9f4c2a7e61b83d0f5c9a2e74d18f6b3c0a95e7d2416fb8c3a70d5e29164f8b6a2c')

from services import edital_importacao as importacao


def _catalogo():
    return {
        'materias': [
            {
                'id_materia': 1,
                'nome_materia': 'Língua Portuguesa',
                'topicos': [
                    {'id_topico': 10, 'nome_topico': 'Crase'},
                    {'id_topico': 11, 'nome_topico': 'Concordância Verbal'},
                ],
            },
            {
                'id_materia': 2,
                'nome_materia': 'Direito Constitucional',
                'topicos': [
                    {
                        'id_topico': 20,
                        'nome_topico': 'Controle de Constitucionalidade',
                    },
                    {'id_topico': 21, 'nome_topico': 'Direitos Fundamentais'},
                ],
            },
        ]
    }


class TestNormalizacao(unittest.TestCase):
    def test_remove_acentos_caixa_e_pontuacao(self):
        self.assertEqual(
            importacao.normalizar_nome('  Língua   PORTUGUESA! '),
            'lingua portuguesa',
        )
        self.assertEqual(
            importacao.normalizar_nome('Direito/Constitucional'),
            'direito constitucional',
        )

    def test_valores_vazios(self):
        self.assertEqual(importacao.normalizar_nome(None), '')
        self.assertEqual(importacao.normalizar_nome('   '), '')
        self.assertEqual(importacao.normalizar_nome('!!!'), '')


class TestSelecaoPorNomes(unittest.TestCase):
    def test_casa_materia_e_topicos_exatos(self):
        resultado = importacao.selecionar_por_nomes(
            _catalogo(),
            [
                {
                    'materia': 'Língua Portuguesa',
                    'topicos': ['Crase', 'Concordância Verbal'],
                }
            ],
        )

        self.assertEqual(resultado['selecao']['materias'], [1])
        self.assertEqual(resultado['selecao']['topicos'], [10, 11])
        self.assertEqual(resultado['nao_encontrados'], [])
        self.assertEqual(
            resultado['reconhecidos']['materias'][0]['nome_original'],
            'Língua Portuguesa',
        )

    def test_casa_sem_acento_e_com_caixa_diferente(self):
        resultado = importacao.selecionar_por_nomes(
            _catalogo(),
            [
                {
                    'materia': 'lingua portuguesa',
                    'topicos': ['crase'],
                }
            ],
        )

        self.assertEqual(resultado['selecao']['materias'], [1])
        self.assertEqual(resultado['selecao']['topicos'], [10])

    def test_casa_por_similaridade_com_erro_de_digitacao(self):
        resultado = importacao.selecionar_por_nomes(
            _catalogo(),
            [
                {
                    'materia': 'Direito Constitucional',
                    'topicos': ['Controle da Constitucionalidade'],
                }
            ],
        )

        self.assertEqual(resultado['selecao']['topicos'], [20])

    def test_topico_de_outra_materia_usa_fallback_global(self):
        resultado = importacao.selecionar_por_nomes(
            _catalogo(),
            [
                {
                    'materia': 'Língua Portuguesa',
                    'topicos': ['Direitos Fundamentais'],
                }
            ],
        )

        self.assertEqual(resultado['selecao']['topicos'], [21])
        self.assertIn(2, resultado['selecao']['materias'])

    def test_nomes_desconhecidos_voltam_para_revisao(self):
        resultado = importacao.selecionar_por_nomes(
            _catalogo(),
            [
                {
                    'materia': 'Matéria Inexistente',
                    'topicos': ['Assunto Inventado'],
                }
            ],
        )

        self.assertEqual(resultado['selecao']['materias'], [])
        self.assertEqual(resultado['selecao']['topicos'], [])
        tipos = {(item['tipo'], item['nome']) for item in resultado['nao_encontrados']}
        self.assertIn(('materia', 'Matéria Inexistente'), tipos)
        self.assertIn(('topico', 'Assunto Inventado'), tipos)

    def test_grupo_sem_materia_busca_topicos_no_catalogo_inteiro(self):
        resultado = importacao.selecionar_por_nomes(
            _catalogo(),
            [{'materia': None, 'topicos': ['Crase']}],
        )

        self.assertEqual(resultado['selecao']['topicos'], [10])
        self.assertEqual(resultado['selecao']['materias'], [1])


class TestLeituraDaResposta(unittest.TestCase):
    def test_extrai_json_com_cerca_markdown_e_texto_ao_redor(self):
        resposta = (
            'Claro, aqui está:\n```json\n'
            '{"materias": [{"nome": "Português", "topicos": ["Crase"]}]}\n'
            '```\nQualquer coisa.'
        )

        dados = importacao.extrair_json(resposta)

        self.assertEqual(dados['materias'][0]['nome'], 'Português')

    def test_extrai_json_sem_cerca(self):
        dados = importacao.extrair_json('{"materias": []}')

        self.assertEqual(dados, {'materias': []})

    def test_resposta_invalida_levanta_erro(self):
        for resposta in ('', 'sem json aqui', '[1, 2, 3]', '{quebrado'):
            with self.subTest(resposta=resposta):
                with self.assertRaises(importacao.ErroImportacaoEdital) as ctx:
                    importacao.extrair_json(resposta)
                self.assertEqual(ctx.exception.codigo, 'ia_invalida')

    def test_grupos_aceitam_formato_agrupado_e_lista_plana(self):
        grupos = importacao.extrair_grupos(
            {
                'materias': [
                    {'nome': 'Português', 'topicos': ['Crase', '  ', 3]},
                    'Matemática',
                ],
                'topicos': ['Raciocínio Lógico'],
            }
        )

        self.assertEqual(grupos[0]['materia'], 'Português')
        self.assertEqual(grupos[0]['topicos'], ['Crase'])
        self.assertEqual(grupos[1]['materia'], 'Matemática')
        self.assertEqual(grupos[2]['topicos'], ['Raciocínio Lógico'])

    def test_campo_topicos_invalido_levanta_erro(self):
        with self.assertRaises(importacao.ErroImportacaoEdital):
            importacao.extrair_grupos({'materias': [{'nome': 'X', 'topicos': 'Crase'}]})


class TestInterpretacao(unittest.TestCase):
    def _chamar(self, resposta):
        chamadas = []

        def chamar(id_usuario, **kwargs):
            chamadas.append((id_usuario, kwargs))
            return resposta

        return chamar, chamadas

    def _interpretar(self, texto, resposta, *, configurada=True):
        chamar, chamadas = self._chamar(resposta)
        resultado = importacao.interpretar_edital(
            7,
            texto,
            catalogo=_catalogo(),
            chamar=chamar,
            configurada=lambda _usuario: configurada,
        )
        return resultado, chamadas

    def test_interpreta_texto_e_devolve_selecao(self):
        texto = 'CONTEÚDO PROGRAMÁTICO\nLíngua Portuguesa: Crase, Concordância Verbal.'
        resposta = (
            '{"materias":[{"nome":"Língua Portuguesa",'
            '"topicos":["Crase","Concordância Verbal"]}]}'
        )

        resultado, chamadas = self._interpretar(texto, resposta)

        self.assertEqual(resultado['selecao']['materias'], [1])
        self.assertEqual(resultado['selecao']['topicos'], [10, 11])
        self.assertEqual(resultado['caracteres'], len(texto))
        self.assertEqual(len(chamadas), 1)
        self.assertEqual(chamadas[0][0], 7)
        self.assertEqual(chamadas[0][1]['temperature'], 0.0)

    def test_sem_chave_configurada_nao_chama_ia(self):
        chamar, chamadas = self._chamar('{}')

        with self.assertRaises(importacao.ErroImportacaoEdital) as ctx:
            importacao.interpretar_edital(
                7,
                'texto suficientemente longo para passar da validação mínima',
                catalogo=_catalogo(),
                chamar=chamar,
                configurada=lambda _usuario: False,
            )

        self.assertEqual(ctx.exception.codigo, 'sem_config')
        self.assertEqual(chamadas, [])

    def test_texto_curto_nao_chama_ia(self):
        chamar, chamadas = self._chamar('{}')

        with self.assertRaises(importacao.ErroImportacaoEdital) as ctx:
            importacao.interpretar_edital(
                7,
                'curto',
                catalogo=_catalogo(),
                chamar=chamar,
                configurada=lambda _usuario: True,
            )

        self.assertEqual(ctx.exception.codigo, 'texto_curto')
        self.assertEqual(chamadas, [])

    def test_catalogo_vazio_nao_chama_ia(self):
        chamar, chamadas = self._chamar('{}')

        with self.assertRaises(importacao.ErroImportacaoEdital) as ctx:
            importacao.interpretar_edital(
                7,
                'texto suficientemente longo para passar da validação mínima',
                catalogo={'materias': []},
                chamar=chamar,
                configurada=lambda _usuario: True,
            )

        self.assertEqual(ctx.exception.codigo, 'catalogo_vazio')
        self.assertEqual(chamadas, [])

    def test_falha_do_provedor_vira_erro_controlado(self):
        def chamar(*_args, **_kwargs):
            raise RuntimeError('timeout')

        with self.assertRaises(importacao.ErroImportacaoEdital) as ctx:
            importacao.interpretar_edital(
                7,
                'texto suficientemente longo para passar da validação mínima',
                catalogo=_catalogo(),
                chamar=chamar,
                configurada=lambda _usuario: True,
            )

        self.assertEqual(ctx.exception.codigo, 'ia_falhou')

    def test_resposta_sem_nada_casado_vira_sem_resultado(self):
        texto = 'Texto do edital com matérias que não existem no catálogo local.'
        resposta = (
            '{"materias":[{"nome":"Astronomia Avançada","topicos":["Buracos Negros"]}]}'
        )

        with self.assertRaises(importacao.ErroImportacaoEdital) as ctx:
            self._interpretar(texto, resposta)

        self.assertEqual(ctx.exception.codigo, 'sem_resultado')


if __name__ == '__main__':
    unittest.main()
