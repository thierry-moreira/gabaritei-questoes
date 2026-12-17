/* Delegação de eventos sem handlers JavaScript inline (CSP script-src sem unsafe-inline). */
(function (root) {
    'use strict';

    const ACOES_PERMITIDAS = new Set([
        'toggleCalendarCollapse', 'changeMonth', 'adjustMeta', 'saveMeta',
        'reportarRespostaIA', 'chamarIA', 'removerDoCaderno', 'prepararCaderno',
        'gerarEstudoIA', 'prepararFeedback', 'criarNovoCaderno',
        'carregarTopicosSimulado', 'removerMateria', 'adicionarMateria',
        'mostrarCarregando', 'deletarFiltro', 'toggleFlip', 'revisar',
        'excluirCard', 'wrapHighlight', 'salvarCard', 'excluirCategoria',
        'criarCategoria', 'excluirPasta', 'moverCaderno', 'excluirCaderno',
        'salvarNovaPasta', 'gerarCadernoPorFiltros', 'confirmarMoverCaderno',
        'excluirResumo', 'finalizarSimulado', 'verificarExclusaoSimulado',
        'imprimirOuPDF', 'reportarFeedbackCardAtual',
    ]);
    const ACOES_INTERNAS = new Set(['navegar', 'fecharElemento', 'alternarTextoBase']);

    function lerArgumentos(elemento) {
        try {
            const args = JSON.parse(elemento.dataset.args || '[]');
            if (!Array.isArray(args) || args.length > 4 ||
                args.some(valor => !['string', 'number', 'boolean'].includes(typeof valor) && valor !== null)) {
                return null;
            }
            return args;
        } catch (_) {
            return null;
        }
    }

    function alternarTextoBase(elemento) {
        const botao = root.document.getElementById(elemento.dataset.target || '');
        if (!botao) return;
        const expandir = botao.textContent.includes('Expandir');
        botao.innerHTML = expandir
            ? 'Minimizar <i class="bi bi-chevron-up ms-1"></i>'
            : 'Expandir <i class="bi bi-chevron-down ms-1"></i>';
    }

    function executarAcao(elemento, nomeInformado) {
        const nome = nomeInformado || elemento.dataset.acao;
        if (ACOES_INTERNAS.has(nome)) {
            if (nome === 'navegar') {
                const destino = elemento.dataset.href || '';
                if (destino.startsWith('/') && !destino.startsWith('//')) root.location.assign(destino);
            } else if (nome === 'fecharElemento') {
                root.document.getElementById(elemento.dataset.target || '')?.classList.add('d-none');
            } else {
                alternarTextoBase(elemento);
            }
            return;
        }
        if (!ACOES_PERMITIDAS.has(nome) || typeof root[nome] !== 'function') return;
        const args = lerArgumentos(elemento);
        if (!args) return;
        if (elemento.dataset.passElement === 'true') args.unshift(elemento);
        root[nome](...args);
    }

    root.document.addEventListener('click', evento => {
        const elemento = evento.target.closest('[data-acao], [data-stop-propagation="true"]');
        if (!elemento) return;
        if (elemento.dataset.stopPropagation === 'true') evento.stopPropagation();
        if (!elemento.dataset.acao) return;
        if (elemento.dataset.preventDefault === 'true' ||
            (elemento.tagName === 'A' && /^(#|javascript:)/i.test(elemento.getAttribute('href') || ''))) {
            evento.preventDefault();
        }
        executarAcao(elemento);
    });

    root.document.addEventListener('change', evento => {
        const elemento = evento.target.closest('[data-acao-change]');
        if (!elemento) return;
        executarAcao(elemento, elemento.dataset.acaoChange);
    });

    root.document.addEventListener('submit', evento => {
        const formulario = evento.target.closest('form[data-prevent-submit], form[data-confirm-submit]');
        if (!formulario) return;
        if (formulario.dataset.preventSubmit === 'true') evento.preventDefault();
        const confirmacao = formulario.dataset.confirmSubmit;
        if (confirmacao && !root.confirm(confirmacao)) evento.preventDefault();
    });

    root.GabariteiEventos = Object.freeze({ executarAcao });
    if (typeof module !== 'undefined' && module.exports) module.exports = root.GabariteiEventos;
})(typeof window !== 'undefined' ? window : globalThis);
