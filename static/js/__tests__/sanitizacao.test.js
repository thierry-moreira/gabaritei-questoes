const createDOMPurify = require('dompurify');

function carregarModulo({ comMarked = true, comPurify = true } = {}) {
    jest.resetModules();
    window.__xss = undefined;
    window.DOMPurify = comPurify ? createDOMPurify(window) : undefined;
    window.marked = comMarked ? {
        parse: jest.fn(texto => `<h3>Título</h3><p>${texto}</p>`),
    } : undefined;
    return require('../sanitizacao.js');
}

describe('sanitização central de HTML e Markdown', () => {
    afterEach(() => {
        delete window.DOMPurify;
        delete window.marked;
        delete window.__xss;
        document.body.innerHTML = '';
    });

    test.each([
        '<img src=x onerror="window.__xss=1">',
        '<script>window.__xss=1</script>',
        '<svg onload="window.__xss=1"></svg>',
        '<a href="javascript:window.__xss=1">clique</a>',
    ])('remove payload perigoso: %s', payload => {
        const api = carregarModulo();
        const container = document.createElement('div');
        api.atribuirHtmlSeguro(container, payload);
        document.body.appendChild(container);

        expect(container.querySelector('script, svg')).toBeNull();
        expect(container.innerHTML).not.toMatch(/onerror|onload|javascript:/i);
        expect(window.__xss).toBeUndefined();
    });

    test('preserva formatação legítima e URLs seguras', () => {
        const api = carregarModulo();
        const limpo = api.sanitizarHtml(
            '<b>negrito</b> <mark>destaque</mark> ' +
            '<a href="https://example.com" target="_blank">seguro</a>'
        );
        expect(limpo).toContain('<b>negrito</b>');
        expect(limpo).toContain('<mark>destaque</mark>');
        expect(limpo).toContain('href="https://example.com"');
    });

    test('Markdown sempre passa pelo DOMPurify antes de innerHTML', () => {
        const api = carregarModulo();
        const limpo = api.markdownParaHtml('**texto**<img src=x onerror=window.__xss=1>');
        expect(window.marked.parse).toHaveBeenCalled();
        expect(limpo).toContain('<h3>Título</h3>');
        expect(limpo).not.toContain('onerror');
    });

    test('sem bibliotecas, degrada para texto e quebras sem criar HTML', () => {
        const api = carregarModulo({ comMarked: false, comPurify: false });
        const container = document.createElement('div');
        api.atribuirTextoComQuebras(container, '<img src=x onerror=alert(1)>\nseguro');
        expect(container.querySelector('img')).toBeNull();
        expect(container.textContent).toContain('<img src=x onerror=alert(1)>');
        expect(container.querySelector('br')).not.toBeNull();
    });
});
