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

function renderizarComConfiguracao(latex, output = 'htmlAndMathml') {
    const opcoes = criarOpcoesKatex();
    return katex.renderToString(opcoes.preProcess(latex), {
        macros: opcoes.macros,
        strict: opcoes.strict,
        trust: opcoes.trust,
        throwOnError: true,
        output,
    });
}

function extrairNomesMathML(html) {
    return Array.from(html.matchAll(/<mi(?:\s[^>]*)?>(.*?)<\/mi>/g), (match) => match[1]);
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
        expect(katex.version).toBe('0.19.1');
    });

    test('reproduz a causa original: KaTeX não reconhece \\sen sem macro', () => {
        expect(() => katex.renderToString('\\sen x', { throwOnError: true }))
            .toThrow(/Undefined control sequence: \\sen/);
    });

    test.each(FORMULAS_LEGADAS)('renderiza com KaTeX real a fórmula legada %s', (formula) => {
        const html = renderizarComConfiguracao(formula);

        expect(html).toContain('class="katex"');
        expect(html).not.toContain('katex-error');
    });

    test.each([
        ['\\sen^{2}x+\\sin x', 'sen', 2],
        ['\\sen² x', 'sen', 1],
        ['\\tg x+\\tan x', 'tan', 2],
        ['\\cos x', 'cos', 1],
        ['\\cotg x+\\cot x', 'cotg', 2],
        ['\\cosec x+\\csc x', 'cosec', 2],
        ['\\sec x', 'sec', 1],
    ])('exibe a nomenclatura brasileira em %s', (formula, nomeEsperado, quantidade) => {
        const mathml = renderizarComConfiguracao(formula, 'mathml');
        const nomes = extrairNomesMathML(mathml);

        expect(nomes.filter((nome) => nome === nomeEsperado)).toHaveLength(quantidade);
        expect(nomes).not.toContain('sin');
        expect(nomes).not.toContain('cot');
        expect(nomes).not.toContain('csc');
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
            '\\sen': '\\operatorname{sen}',
            '\\sin': '\\operatorname{sen}',
            '\\tg': '\\operatorname{tan}',
            '\\tan': '\\operatorname{tan}',
            '\\cotg': '\\operatorname{cotg}',
            '\\cot': '\\operatorname{cotg}',
            '\\cosec': '\\operatorname{cosec}',
            '\\csc': '\\operatorname{cosec}',
        });
        expect(opcoes.delimiters).toEqual([
            { left: '$$', right: '$$', display: true },
            { left: '\\(', right: '\\)', display: false },
            { left: '\\[', right: '\\]', display: true },
        ]);
        expect(opcoes.delimiters.some((item) => item.left === '$')).toBe(false);
        expect(opcoes.trust).toBe(false);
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

    test('mantém fórmula inválida visível e renderiza o restante da página', () => {
        const container = document.createElement('div');
        const barra = String.fromCharCode(92);
        container.textContent = `Antes ${barra}(${barra}comandoInvalido x${barra}), depois ${barra}(${barra}sen x${barra}) e fim.`;
        document.body.appendChild(container);

        expect(() => renderizarMatematica(container)).not.toThrow();
        expect(container.querySelectorAll('.katex')).toHaveLength(2);
        expect(container.querySelectorAll('.katex-html')).toHaveLength(2);
        expect(container.textContent).toContain('\\comandoInvalido');
        expect(container.textContent).toContain('depois');
        expect(container.textContent).toContain('fim.');
        expect(container.innerHTML).toContain('<mi mathvariant="normal">sen</mi>');
    });

    test('informa indisponibilidade sem quebrar quando o auto-render não carregou', () => {
        delete window.renderMathInElement;
        expect(renderizarMatematica(document.body)).toBe(false);
        expect(renderizarMatematica(null)).toBe(false);
    });
});
