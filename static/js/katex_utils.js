/**
 * Configuração única do KaTeX no ambiente do aluno.
 *
 * A normalização recebe somente o conteúdo de cada fórmula por meio do
 * preProcess do auto-render; textos comuns e valores monetários não são
 * alterados. Nenhum dado persistido é modificado.
 */
(function (root, factory) {
    const api = factory(root);

    if (typeof module !== 'undefined' && module.exports) {
        module.exports = api;
    }
    if (root) {
        root.GabariteiMath = api;
    }
})(typeof window !== 'undefined' ? window : globalThis, function (root) {
    'use strict';

    const EXPOENTES_UNICODE = Object.freeze({
        '⁰': '0',
        '¹': '1',
        '²': '2',
        '³': '3',
        '⁴': '4',
        '⁵': '5',
        '⁶': '6',
        '⁷': '7',
        '⁸': '8',
        '⁹': '9',
    });

    // Aliases legados e comandos nativos convergem para a nomenclatura usada
    // no Brasil. \cos e \sec permanecem nativos: já exibem cos e sec.
    const MACROS_TRIGONOMETRICAS = Object.freeze({
        '\\sen': '\\operatorname{sen}',
        '\\sin': '\\operatorname{sen}',
        '\\tg': '\\operatorname{tan}',
        '\\tan': '\\operatorname{tan}',
        '\\cotg': '\\operatorname{cotg}',
        '\\cot': '\\operatorname{cotg}',
        '\\cosec': '\\operatorname{cosec}',
        '\\csc': '\\operatorname{cosec}',
    });

    function normalizarLatex(latex) {
        if (typeof latex !== 'string') return latex;

        return latex.replace(/[⁰¹²³⁴⁵⁶⁷⁸⁹]+/g, (expoente) => {
            const digitos = Array.from(expoente, (caractere) => EXPOENTES_UNICODE[caractere]).join('');
            return `^{${digitos}}`;
        });
    }

    function criarOpcoesKatex() {
        return {
            delimiters: [
                { left: '$$', right: '$$', display: true },
                { left: '\\(', right: '\\)', display: false },
                { left: '\\[', right: '\\]', display: true },
            ],
            throwOnError: false,
            strict: 'ignore',
            trust: false,
            // O KaTeX pode modificar o objeto de macros; uma cópia por chamada
            // evita que uma fórmula altere a renderização das seguintes.
            macros: { ...MACROS_TRIGONOMETRICAS },
            preProcess: normalizarLatex,
        };
    }

    function renderizarMatematica(elemento) {
        if (!elemento || typeof root.renderMathInElement !== 'function') {
            return false;
        }

        root.renderMathInElement(elemento, criarOpcoesKatex());
        return true;
    }

    return {
        normalizarLatex,
        criarOpcoesKatex,
        renderizarMatematica,
    };
});
