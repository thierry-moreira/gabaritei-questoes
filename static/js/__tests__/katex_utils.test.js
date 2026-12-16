const katex = require('katex');
const renderMathInElement = require('katex/contrib/auto-render');
const {
    normalizarLatex,
    criarOpcoesKatex,
    renderizarMatematica,
} = require('../katex_utils.js');

const FORMULAS_LEGADAS = [
    '\\sen^{2}x+\\sen x=\\frac{1}{2}',
    '\\sen² x',
    '\\tg³ x',
    '\\cotg x',
    '\\cosec x',
];

function renderizarComConfiguracao(latex) {
    const opcoes = criarOpcoesKatex();
    return katex.renderToString(opcoes.preProcess(latex), {
        macros: opcoes.macros,
        strict: opcoes.strict,
        throwOnError: true,
    });
}

describe('compatibilidade matemática do ambiente do aluno', () => {
    beforeEach(() => {
        document.body.innerHTML = '';
        window.renderMathInElement = renderMathInElement;
    });

    afterEach(() => {
        delete window.renderMathInElement;
    });

    test('usa no teste a mesma versão de KaTeX carregada pelo aluno', () => {
        expect(katex.version).toBe('0.16.8');
    });

    test('reproduz a causa original: KaTeX 0.16.8 não reconhece \\sen sem macro', () => {
        expect(() => katex.renderToString('\\sen x', { throwOnError: true }))
            .toThrow(/Undefined control sequence: \\sen/);
    });

    test.each(FORMULAS_LEGADAS)('renderiza com KaTeX real a fórmula legada %s', (formula) => {
        const html = renderizarComConfiguracao(formula);

        expect(html).toContain('class="katex"');
        expect(html).not.toContain('katex-error');
    });

    test.each([
        '\\frac{1}{2}',
        '\\sqrt{x}',
        '2 \\times 3',
        'x^{2}',
        'x_{i}^{2}',
        '\\sin x + \\cos x + \\tan x + \\sec x + \\csc x + \\cot x',
    ])('preserva comandos KaTeX já compatíveis: %s', (formula) => {
        expect(renderizarComConfiguracao(formula)).toContain('class="katex"');
    });

    test('normaliza expoentes Unicode, inclusive sequências, sem tocar nos comandos', () => {
        expect(normalizarLatex('\\sen² x + \\tg³ x + x¹² + x⁰'))
            .toBe('\\sen^{2} x + \\tg^{3} x + x^{12} + x^{0}');
        expect(normalizarLatex('x^{2} + x_{i}')).toBe('x^{2} + x_{i}');
    });

    test('configura os aliases e não habilita cifrão simples como delimitador', () => {
        const opcoes = criarOpcoesKatex();

        expect(opcoes.macros).toEqual({
            '\\sen': '\\sin',
            '\\tg': '\\tan',
            '\\cotg': '\\cot',
            '\\cosec': '\\csc',
        });
        expect(opcoes.delimiters).toEqual([
            { left: '$$', right: '$$', display: true },
            { left: '\\(', right: '\\)', display: false },
            { left: '\\[', right: '\\]', display: true },
        ]);
        expect(opcoes.delimiters.some((item) => item.left === '$')).toBe(false);
    });

    test('auto-render processa a questão 4241 e mantém dinheiro e $x$ intactos', () => {
        const container = document.createElement('div');
        container.textContent = [
            'Questão 4241: \\(\\sen^{2}x+\\sen x=\\frac{1}{2}\\)',
            '\\(\\sen² x\\), \\(\\tg³ x\\), \\(\\cotg x\\) e \\(\\cosec x\\).',
            'Preço: R$ 1.250,00; outro valor: US$ 20,00; texto $x$ preservado.',
        ].join(' ');
        document.body.appendChild(container);

        expect(renderizarMatematica(container)).toBe(true);
        expect(container.querySelectorAll('.katex')).toHaveLength(5);
        expect(container.querySelectorAll('.katex-error')).toHaveLength(0);
        expect(container.textContent).toContain('R$ 1.250,00');
        expect(container.textContent).toContain('US$ 20,00');
        expect(container.textContent).toContain('$x$');
    });

    test('auto-render mantém fórmulas corretas e delimitadores de bloco', () => {
        const container = document.createElement('div');
        container.textContent = '\\[\\sqrt{x} + \\frac{1}{2}\\] e \\(2 \\times 3\\).';
        document.body.appendChild(container);

        expect(renderizarMatematica(container)).toBe(true);
        expect(container.querySelectorAll('.katex')).toHaveLength(2);
        expect(container.querySelectorAll('.katex-display')).toHaveLength(1);
        expect(container.querySelectorAll('.katex-error')).toHaveLength(0);
    });

    test('informa indisponibilidade sem quebrar quando o auto-render não carregou', () => {
        delete window.renderMathInElement;
        expect(renderizarMatematica(document.body)).toBe(false);
        expect(renderizarMatematica(null)).toBe(false);
    });
});
