import unittest

from sanitizacao import sanitizar_html_rico


class TestSanitizacaoHtmlRico(unittest.TestCase):
    def test_remove_conteudo_ativo_handlers_e_urls_perigosas(self):
        bruto = (
            '<script>window.__xss=1</script><img src="x" onerror="window.__xss=1">'
            '<a href="javascript:alert(1)" onclick="alert(1)">link</a>'
            '<svg onload="alert(1)"></svg>'
        )
        limpo = sanitizar_html_rico(bruto)
        self.assertNotIn('script', limpo.lower())
        self.assertNotIn('onerror', limpo.lower())
        self.assertNotIn('onclick', limpo.lower())
        self.assertNotIn('onload', limpo.lower())
        self.assertNotIn('javascript:', limpo.lower())
        self.assertNotIn('<svg', limpo.lower())

    def test_preserva_formatacao_links_imagens_e_latex_permitidos(self):
        bruto = (
            '<b>negrito</b> <mark>destaque</mark> '
            '<a href="https://example.com">seguro</a> '
            '<img src="/imagem.png" alt="figura"> \\(x^{2}\\)'
        )
        limpo = sanitizar_html_rico(bruto)
        self.assertIn('<b>negrito</b>', limpo)
        self.assertIn('<mark>destaque</mark>', limpo)
        self.assertIn('href="https://example.com"', limpo)
        self.assertIn('rel="noopener noreferrer"', limpo)
        self.assertIn('src="/imagem.png"', limpo)
        self.assertIn('\\(x^{2}\\)', limpo)

    def test_preserva_imagem_base64_sem_liberar_data_em_links(self):
        imagem = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAAB'
        bruto = (
            f'<figure class="image"><img src="{imagem}" alt="figura"></figure>'
            '<a href="data:text/html;base64,PGI+aGVhZDwvYj4=">link</a>'
            '<img src="data:image/svg+xml;base64,PHN2Zz48L3N2Zz4=">'
        )

        limpo = sanitizar_html_rico(bruto)

        self.assertIn(f'src="{imagem}"', limpo)
        self.assertIn('<figure class="image">', limpo)
        self.assertIn('alt="figura"', limpo)
        self.assertNotIn('href="data:', limpo)
        self.assertNotIn('data:image/svg+xml', limpo)

    def test_preserva_alinhamento_e_largura_das_imagens_do_editor(self):
        bruto = (
            '<figure class="image image_resized image-style-align-right classe-invalida" '
            'style="width:44.28%; position:fixed; background-image:url(javascript:alert(1))" '
            'onclick="alert(1)"><img src="/imagem.png"></figure>'
        )

        limpo = sanitizar_html_rico(bruto)

        self.assertIn('<figure', limpo)
        self.assertIn('image', limpo)
        self.assertIn('image_resized', limpo)
        self.assertIn('image-style-align-right', limpo)
        self.assertIn('width:44.28%', limpo)
        self.assertNotIn('classe-invalida', limpo)
        self.assertNotIn('position', limpo)
        self.assertNotIn('background-image', limpo)
        self.assertNotIn('onclick', limpo)

    def test_none_vira_texto_vazio_e_tipos_compostos_sao_rejeitados(self):
        self.assertEqual(sanitizar_html_rico(None), '')
        with self.assertRaises(TypeError):
            sanitizar_html_rico(['<b>inválido</b>'])


if __name__ == '__main__':
    unittest.main()
