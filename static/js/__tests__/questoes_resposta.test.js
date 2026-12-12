/**
 * Payload de resposta: a página do caderno envia `id_caderno` para o backend
 * recalcular a retomada; a página de questões continua enviando só a questão.
 */

global.fetch = jest.fn();

function montarFormularios() {
    document.body.innerHTML = `
        <form class="form-resposta" id="form-caderno">
            <input type="hidden" name="questao_id" value="42">
            <input type="hidden" name="id_caderno" value="00000000-0000-4000-8000-000000000012">
            <div class="alternative-container">
                <input type="radio" name="res" value="A" checked>
            </div>
            <button type="submit">Responder</button>
        </form>
        <form class="form-resposta" id="form-questao">
            <input type="hidden" name="questao_id" value="43">
            <div class="alternative-container">
                <input type="radio" name="res" value="B" checked>
            </div>
            <button type="submit">Responder</button>
        </form>
    `;
}

function carregarModulo() {
    jest.resetModules();
    require('../questoes_common.js');
    document.dispatchEvent(new Event('DOMContentLoaded'));
}

function responder(form) {
    form.dispatchEvent(new Event('submit', {
        bubbles: true,
        cancelable: true,
    }));
}

describe('payload de /aluno/responder', () => {
    beforeEach(() => {
        jest.clearAllMocks();
        delete window.CadernoTimer;
        global.fetch.mockResolvedValue({
            json: async () => ({
                sucesso: true,
                correta: true,
                letra_correta: 'A',
            }),
        });
        montarFormularios();
        carregarModulo();
    });

    test('inclui id_caderno apenas quando o formulário está no caderno', async () => {
        responder(document.getElementById('form-caderno'));
        responder(document.getElementById('form-questao'));
        await new Promise(resolve => setTimeout(resolve, 0));

        expect(global.fetch).toHaveBeenCalledTimes(2);

        const payloadCaderno = JSON.parse(global.fetch.mock.calls[0][1].body);
        expect(payloadCaderno).toEqual({
            questao_id: '42',
            alternativa: 'A',
            id_caderno: '00000000-0000-4000-8000-000000000012',
        });

        const payloadQuestao = JSON.parse(global.fetch.mock.calls[1][1].body);
        expect(payloadQuestao).toEqual({
            questao_id: '43',
            alternativa: 'B',
        });
    });

    test('envia o tempo medido e encerra o cronômetro da questão do caderno', async () => {
        window.CadernoTimer = {
            getQuestionElapsedMs: jest.fn(() => 4321.6),
            stopQuestion: jest.fn(),
        };

        responder(document.getElementById('form-caderno'));
        await new Promise(resolve => setTimeout(resolve, 0));

        const payload = JSON.parse(global.fetch.mock.calls[0][1].body);
        expect(payload.tempo_resposta_ms).toBe(4322);
        expect(window.CadernoTimer.getQuestionElapsedMs).toHaveBeenCalledWith('42');
        expect(window.CadernoTimer.stopQuestion).toHaveBeenCalledWith('42');
    });

    test('não envia tempo na página de questões fora do caderno', async () => {
        window.CadernoTimer = {
            getQuestionElapsedMs: jest.fn(() => 9000),
            stopQuestion: jest.fn(),
        };

        responder(document.getElementById('form-questao'));
        await new Promise(resolve => setTimeout(resolve, 0));

        const payload = JSON.parse(global.fetch.mock.calls[0][1].body);
        expect(payload.tempo_resposta_ms).toBeUndefined();
        expect(window.CadernoTimer.getQuestionElapsedMs).not.toHaveBeenCalled();
        expect(window.CadernoTimer.stopQuestion).not.toHaveBeenCalled();
    });

    test('ignora tempo inválido sem impedir a resposta', async () => {
        window.CadernoTimer = {
            getQuestionElapsedMs: jest.fn(() => NaN),
            stopQuestion: jest.fn(),
        };

        responder(document.getElementById('form-caderno'));
        await new Promise(resolve => setTimeout(resolve, 0));

        const payload = JSON.parse(global.fetch.mock.calls[0][1].body);
        expect(payload.tempo_resposta_ms).toBeUndefined();
        expect(global.fetch).toHaveBeenCalled();
    });
});
