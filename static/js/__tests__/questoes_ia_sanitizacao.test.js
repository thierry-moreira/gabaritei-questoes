const createDOMPurify = require('dompurify');

function prepararCenario() {
    jest.resetModules();
    document.body.innerHTML = `
        <button id="botao" data-id="50" data-materia="3"></button>
        <div id="container-ia-50" class="d-none">
            <div class="resposta-texto"></div>
        </div>`;
    window.DOMPurify = createDOMPurify(window);
    window.marked = { parse: jest.fn(texto => texto) };
    window.GabariteiMath = { renderizarMatematica: jest.fn() };
    require('../sanitizacao.js');
    require('../questoes_common.js');
}

async function aguardarPromessas() {
    await Promise.resolve();
    await Promise.resolve();
    await Promise.resolve();
}

describe('F-04 — explicações de IA antes de innerHTML', () => {
    beforeEach(() => {
        global.fetch = jest.fn();
        window.__xss = undefined;
        prepararCenario();
    });

    afterEach(() => {
        delete window.DOMPurify;
        delete window.marked;
        delete window.GabariteiMath;
        delete window.GabariteiSanitizacao;
        delete window.__xss;
        document.body.innerHTML = '';
        jest.restoreAllMocks();
    });

    test('cache ou provedor com HTML malicioso não cria handlers nem scripts', async () => {
        global.fetch.mockResolvedValue({
            ok: true,
            json: async () => ({
                explicacao: '<b>Explicação</b><img src=x onerror="window.__xss=1"><script>window.__xss=1</script>\\(x^{2}\\)',
            }),
        });

        window.chamarIA(document.getElementById('botao'));
        await aguardarPromessas();

        const saida = document.querySelector('.resposta-texto');
        expect(saida.querySelector('b').textContent).toBe('Explicação');
        expect(saida.querySelector('script')).toBeNull();
        expect(saida.innerHTML).not.toContain('onerror');
        expect(saida.textContent).toContain('\\(x^{2}\\)');
        expect(window.__xss).toBeUndefined();
    });

    test('mensagem de erro é inserida como texto, não como HTML', async () => {
        global.fetch.mockResolvedValue({
            ok: false,
            json: async () => ({ erro: '<img src=x onerror="window.__xss=1">' }),
        });

        window.chamarIA(document.getElementById('botao'));
        await aguardarPromessas();

        const saida = document.querySelector('.resposta-texto');
        expect(saida.querySelector('img')).toBeNull();
        expect(saida.textContent).toContain('<img src=x onerror="window.__xss=1">');
        expect(window.__xss).toBeUndefined();
    });
});
