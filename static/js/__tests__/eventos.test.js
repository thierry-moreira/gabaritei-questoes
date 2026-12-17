function carregarEventos() {
    jest.resetModules();
    require('../eventos.js');
}

describe('delegação de eventos compatível com CSP', () => {
    beforeEach(() => {
        document.body.innerHTML = '';
        window.toggleFlip = jest.fn();
        window.verificarExclusaoSimulado = jest.fn();
        window.carregarTopicosSimulado = jest.fn();
        carregarEventos();
    });

    afterEach(() => {
        delete window.toggleFlip;
        delete window.verificarExclusaoSimulado;
        delete window.carregarTopicosSimulado;
        delete window.GabariteiEventos;
    });

    test('executa somente função permitida', () => {
        document.body.innerHTML = '<button id="ok" data-acao="toggleFlip"></button>' +
            '<button id="desconhecida" data-acao="eval"></button>';
        window.eval = jest.fn();
        document.getElementById('ok').click();
        document.getElementById('desconhecida').click();
        expect(window.toggleFlip).toHaveBeenCalledTimes(1);
        expect(window.eval).not.toHaveBeenCalled();
    });

    test('passa elemento e argumentos JSON simples', () => {
        document.body.innerHTML = '<button id="acao" data-acao="verificarExclusaoSimulado" ' +
            'data-pass-element="true" data-args=\'["este simulado"]\'></button>';
        const botao = document.getElementById('acao');
        botao.click();
        expect(window.verificarExclusaoSimulado).toHaveBeenCalledWith(botao, 'este simulado');
    });

    test('rejeita argumentos inválidos ou compostos', () => {
        document.body.innerHTML = '<button id="invalido" data-acao="toggleFlip" data-args=\'[{"admin":true}]\'></button>';
        document.getElementById('invalido').click();
        expect(window.toggleFlip).not.toHaveBeenCalled();
    });

    test('fecha elemento sem handler inline', () => {
        document.body.innerHTML = '<div id="alvo"></div><button id="fechar" data-acao="fecharElemento" data-target="alvo"></button>';
        document.getElementById('fechar').click();
        expect(document.getElementById('alvo').classList.contains('d-none')).toBe(true);
    });

    test('change usa ação permitida sem criar gatilho de clique', () => {
        document.body.innerHTML = '<select id="materia" data-acao-change="carregarTopicosSimulado" data-pass-element="true"></select>';
        const select = document.getElementById('materia');
        select.dispatchEvent(new Event('change', { bubbles: true }));
        expect(window.carregarTopicosSimulado).toHaveBeenCalledWith(select);
        expect(select.dataset.acao).toBeUndefined();
    });

    test('submit respeita confirmação e bloqueio explícito', () => {
        document.body.innerHTML = '<form id="form" data-prevent-submit="true"></form>';
        const form = document.getElementById('form');
        const evento = new Event('submit', { bubbles: true, cancelable: true });
        form.dispatchEvent(evento);
        expect(evento.defaultPrevented).toBe(true);
    });
});
