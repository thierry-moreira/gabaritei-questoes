/**
 * Cronômetro do caderno: inicia ao abrir, pausa/retoma e mede tempo real.
 */

function montarDom() {
    document.body.innerHTML = `
        <div class="caderno-timer" id="cadernoTimer" data-caderno-id="teste">
            <div class="caderno-timer-info">
                <span class="caderno-timer-caption">Tempo no caderno</span>
                <span class="caderno-timer-display" id="cadernoTimerDisplay" role="timer">00:00:00</span>
            </div>
            <button type="button" class="caderno-timer-toggle" id="cadernoTimerToggle"
                aria-label="Pausar cronômetro" aria-pressed="false">
                <i class="bi bi-pause-fill" aria-hidden="true"></i>
            </button>
        </div>
    `;
}

const CHAVE_ESTADO = 'gabaritei.cadernoTimer.teste';

function carregarModulo() {
    jest.resetModules();
    delete window.CadernoTimer;
    require('../caderno_timer.js');
}

function display() {
    return document.getElementById('cadernoTimerDisplay');
}

function botao() {
    return document.getElementById('cadernoTimerToggle');
}

describe('cronômetro do caderno', () => {
    beforeEach(() => {
        jest.useFakeTimers();
        jest.setSystemTime(new Date('2026-01-01T12:00:00Z'));
        window.sessionStorage.clear();
        montarDom();
        carregarModulo();
    });
    afterEach(() => {
        jest.clearAllTimers();
        jest.useRealTimers();
    });

    test('inicia zerado e conta o tempo decorrido', () => {
        expect(display().textContent).toBe('00:00:00');

        jest.advanceTimersByTime(65000);

        expect(display().textContent).toBe('00:01:05');
        expect(window.CadernoTimer.isRunning()).toBe(true);
    });

    test('pausar congela o mostrador e retomar continua de onde parou', () => {
        jest.advanceTimersByTime(2000);
        expect(display().textContent).toBe('00:00:02');

        botao().click();
        expect(window.CadernoTimer.isRunning()).toBe(false);
        expect(botao().getAttribute('aria-label')).toBe('Retomar cronômetro');
        expect(botao().getAttribute('aria-pressed')).toBe('true');
        expect(document.getElementById('cadernoTimer').classList.contains('is-paused')).toBe(true);

        jest.advanceTimersByTime(10000);
        expect(display().textContent).toBe('00:00:02');
        expect(window.CadernoTimer.getElapsedSeconds()).toBeCloseTo(2, 3);

        botao().click();
        expect(window.CadernoTimer.isRunning()).toBe(true);
        expect(botao().getAttribute('aria-label')).toBe('Pausar cronômetro');
        expect(botao().getAttribute('aria-pressed')).toBe('false');
        expect(document.getElementById('cadernoTimer').classList.contains('is-paused')).toBe(false);

        jest.advanceTimersByTime(3000);
        expect(display().textContent).toBe('00:00:05');
    });

    test('expõe a API de pausa e retomada para o registro futuro das respostas', () => {
        jest.advanceTimersByTime(4000);

        window.CadernoTimer.pause();
        expect(window.CadernoTimer.isRunning()).toBe(false);
        expect(window.CadernoTimer.getElapsedSeconds()).toBeCloseTo(4, 3);

        jest.advanceTimersByTime(2000);
        window.CadernoTimer.resume();

        jest.advanceTimersByTime(1000);
        expect(window.CadernoTimer.isRunning()).toBe(true);
        expect(display().textContent).toBe('00:00:05');
    });

    test('restaura o tempo salvo ao trocar de página/recarregar na mesma aba', () => {
        window.sessionStorage.setItem(CHAVE_ESTADO, JSON.stringify({
            acumuladoMs: 5000,
            rodando: true,
            salvoEm: Date.now(),
        }));

        montarDom();
        carregarModulo();

        expect(display().textContent).toBe('00:00:05');
        expect(window.CadernoTimer.isRunning()).toBe(true);

        jest.advanceTimersByTime(2000);
        expect(display().textContent).toBe('00:00:07');
    });

    test('restaura também o estado pausado', () => {
        window.sessionStorage.setItem(CHAVE_ESTADO, JSON.stringify({
            acumuladoMs: 5000,
            rodando: false,
            salvoEm: Date.now(),
        }));

        montarDom();
        carregarModulo();

        expect(display().textContent).toBe('00:00:05');
        expect(window.CadernoTimer.isRunning()).toBe(false);
        expect(botao().getAttribute('aria-label')).toBe('Retomar cronômetro');
    });

    test('salva o estado ao sair da página', () => {
        jest.advanceTimersByTime(7000);
        window.dispatchEvent(new Event('pagehide'));

        const estado = JSON.parse(window.sessionStorage.getItem(CHAVE_ESTADO));
        expect(estado.acumuladoMs).toBeGreaterThanOrEqual(7000);
        expect(estado.rodando).toBe(true);
        expect(typeof estado.salvoEm).toBe('number');
    });

    test('mede o tempo por questão apenas enquanto ela está visível', () => {
        document.body.insertAdjacentHTML('beforeend', '<div id="questao-42"></div>');
        carregarModulo();

        jest.advanceTimersByTime(5000);
        expect(window.CadernoTimer.getQuestionElapsedMs('42')).toBe(5000);

        // Pausa do cronômetro não conta para a questão.
        window.CadernoTimer.pause();
        jest.advanceTimersByTime(4000);
        expect(window.CadernoTimer.getQuestionElapsedMs('42')).toBe(5000);

        window.CadernoTimer.resume();
        jest.advanceTimersByTime(2000);
        expect(window.CadernoTimer.getQuestionElapsedMs('42')).toBe(7000);
    });

    test('stopQuestion congela o tempo e impede reabertura da medição', () => {
        document.body.insertAdjacentHTML('beforeend', '<div id="questao-42"></div>');
        carregarModulo();

        jest.advanceTimersByTime(6000);
        window.CadernoTimer.stopQuestion('42');
        expect(window.CadernoTimer.getQuestionElapsedMs('42')).toBe(6000);

        jest.advanceTimersByTime(5000);
        expect(window.CadernoTimer.getQuestionElapsedMs('42')).toBe(6000);
    });
});
