/**
 * Página de estatísticas: alternâncias de base/granularidade e gráficos.
 */

function estatisticasExemplo() {
    return {
        total_questoes: 3,
        respondidas: 2,
        nao_respondidas: 1,
        acertos: 1,
        erros: 1,
        percentual_acerto_respondidas: 50.0,
        percentual_acerto_respondidas_label: '50%',
        percentual_acerto_total: 33.3,
        percentual_acerto_total_label: '33,3%',
        percentual_concluido: 66.7,
        percentual_concluido_label: '66,7%',
        tempo_medio_ms: 15000,
        tempo_medio_label: '15 s',
        amostras_tempo: 2,
        questoes: [],
        topicos: [
            {
                id: 1,
                nome: 'Tópico A',
                total: 2,
                respondidas: 1,
                acertos: 1,
                percentual_respondidas: 100.0,
                percentual_respondidas_label: '100%',
                percentual_total: 66.7,
                percentual_total_label: '66,7%',
                relevancia: 66.7,
                relevancia_label: '66,7%',
                tempo_medio_ms: 12000,
                tempo_medio_label: '12 s',
                amostras_tempo: 1,
                subtopicos: [
                    {
                        id: 101,
                        nome: 'Sub A1',
                        total: 2,
                        respondidas: 1,
                        acertos: 1,
                        percentual_respondidas: 100.0,
                        percentual_respondidas_label: '100%',
                        percentual_total: 66.7,
                        percentual_total_label: '66,7%',
                        relevancia: 66.7,
                        relevancia_label: '66,7%',
                        tempo_medio_ms: 12000,
                        tempo_medio_label: '12 s',
                        amostras_tempo: 1,
                    },
                ],
            },
            {
                id: 2,
                nome: 'Tópico B',
                total: 1,
                respondidas: 1,
                acertos: 0,
                percentual_respondidas: 0.0,
                percentual_respondidas_label: '0%',
                percentual_total: 0.0,
                percentual_total_label: '0%',
                relevancia: 33.3,
                relevancia_label: '33,3%',
                tempo_medio_ms: 18000,
                tempo_medio_label: '18 s',
                amostras_tempo: 1,
                subtopicos: [
                    {
                        id: 201,
                        nome: 'Sub B1',
                        total: 1,
                        respondidas: 1,
                        acertos: 0,
                        percentual_respondidas: 0.0,
                        percentual_respondidas_label: '0%',
                        percentual_total: 0.0,
                        percentual_total_label: '0%',
                        relevancia: 33.3,
                        relevancia_label: '33,3%',
                        tempo_medio_ms: 18000,
                        tempo_medio_label: '18 s',
                        amostras_tempo: 1,
                    },
                ],
            },
        ],
    };
}

function montarDom() {
    document.body.innerHTML = `
        <div id="cadernoStatsConfig" class="d-none"></div>
        <canvas id="graficoAcerto"></canvas>
        <canvas id="graficoCobertura"></canvas>
        <canvas id="graficoGrupoAcerto"></canvas>
        <canvas id="graficoGrupoRelevancia"></canvas>
        <strong id="acertoValor"></strong>
        <span id="acertoBase"></span>
        <p id="acertoResumo"></p>
        <span id="acertoBarraLabel"></span>
        <strong id="acertoBarraValor"></strong>
        <div id="acertoBarra"><span></span></div>
        <p id="acertoDica"></p>
        <span class="js-base-acerto-label"></span>
        <div id="statsListaTopicos" class="stats-groups"></div>
        <div id="statsListaSubtopicos" class="stats-groups d-none"></div>
        <button data-base-acerto="respondidas" aria-pressed="true"></button>
        <button data-base-acerto="total" aria-pressed="false"></button>
        <button data-granularidade="topico" aria-pressed="true"></button>
        <button data-granularidade="subtopico" aria-pressed="false"></button>
    `;
    document.getElementById('cadernoStatsConfig').dataset.estatisticas =
        JSON.stringify(estatisticasExemplo());
}

function carregarModulo() {
    jest.resetModules();
    require('../caderno_estatisticas.js');
    document.dispatchEvent(new Event('DOMContentLoaded'));
}

describe('página de estatísticas do caderno', () => {
    let handlersTema;

    beforeEach(() => {
        handlersTema = [];
        const adicionarOriginal = window.addEventListener.bind(window);
        jest.spyOn(window, 'addEventListener').mockImplementation(function (tipo, handler, opcoes) {
            if (tipo === 'themeChanged') handlersTema.push(handler);
            return adicionarOriginal(tipo, handler, opcoes);
        });

        delete window.Chart;
        HTMLCanvasElement.prototype.getContext = jest.fn(() => ({}));
        window.Chart = jest.fn(function ChartMock() {
            this.destroy = jest.fn();
        });
        montarDom();
        carregarModulo();
    });

    afterEach(() => {
        handlersTema.forEach((handler) => {
            window.removeEventListener('themeChanged', handler);
        });
        jest.restoreAllMocks();
    });

    test('desenha os quatro gráficos e preenche os textos iniciais', () => {
        expect(window.Chart).toHaveBeenCalledTimes(4);
        expect(document.getElementById('acertoValor').textContent).toBe('50%');
        expect(document.getElementById('acertoBase').textContent).toBe('nas respondidas');
        expect(document.getElementById('acertoResumo').textContent)
            .toContain('1 acertos em 2 questões respondidas');
        expect(document.querySelector('.js-base-acerto-label').textContent)
            .toBe('respondidas');
    });

    test('alterna a base do acerto entre respondidas e total', () => {
        document.querySelector('[data-base-acerto="total"]').click();

        expect(document.getElementById('acertoValor').textContent).toBe('33,3%');
        expect(document.getElementById('acertoBase').textContent)
            .toBe('no total do caderno');
        expect(document.getElementById('acertoBarraLabel').textContent)
            .toBe('Acerto no total do caderno');
        expect(document.querySelector('.js-base-acerto-label').textContent)
            .toBe('total do caderno');
        // Recria o gráfico de acerto + o de acerto por grupo.
        expect(window.Chart).toHaveBeenCalledTimes(6);
    });

    test('alterna a lista e os gráficos entre tópicos e subtópicos', () => {
        document.querySelector('[data-granularidade="subtopico"]').click();

        expect(document.getElementById('statsListaTopicos').classList.contains('d-none'))
            .toBe(true);
        expect(document.getElementById('statsListaSubtopicos').classList.contains('d-none'))
            .toBe(false);
        expect(window.Chart).toHaveBeenCalledTimes(6);
    });

    test('redesenha os gráficos quando o tema muda', () => {
        window.dispatchEvent(new Event('themeChanged'));

        expect(window.Chart).toHaveBeenCalledTimes(8);
    });

    test('não quebra se o Chart.js não carregar', () => {
        delete window.Chart;
        jest.resetModules();
        expect(() => require('../caderno_estatisticas.js')).not.toThrow();

        expect(document.getElementById('acertoValor').textContent).toBe('50%');
    });
});
