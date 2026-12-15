global.fetch = jest.fn();

function htmlResposta() {
    return `<form id="formQuestao"><input type="hidden" name="id_questao" value="55">
      <label class="item-alternativa"><input type="radio" name="res" value="A" checked></label>
      <button id="btnResponder" type="button">Responder</button>
      <div id="feedback-resposta" class="d-none"><h5 id="feedback-titulo"></h5><p id="feedback-comentario"></p>
      <button id="btnProximaQuestao" type="button">Próxima</button></div></form>`;
}
function montar() {
    document.body.innerHTML = `<div id="edital-estudo" data-id-edital="10" data-csrf-token="token"
      data-proxima-url="/proxima" data-responder-url="/responder" data-tamanho-padrao="20">
      <select id="foco-estudo"><option value="">Misto</option></select><input id="tamanho-estudo" value="20">
      <button id="btn-nova-sessao"></button><div id="estudo-mensagem" class="d-none"></div>
      <span id="progresso-sessao-texto"></span><span id="progresso-ciclo-texto"></span>
      <div id="progresso-sessao-barra"></div><div id="progresso-ciclo-barra"></div><div id="questao-wrapper"></div></div>`;
    Object.defineProperty(window, 'crypto', { configurable: true, value: { randomUUID: () => '550e8400-e29b-41d4-a716-446655440000' } });
}
function proximaOk() {
    return { ok: true, json: async () => ({ sucesso: true, estado_vazio: false, html: htmlResposta(),
        questao: { id_questao: 55, id_topico: 2 }, topicos_esgotados: [], progresso_ciclo: 10, progresso_sessao: 0, numero_ciclo: 1 }) };
}
function respostaOk() {
    return { ok: true, json: async () => ({ sucesso: true, correta: true, letra_correta: 'A', comentario: 'Sem comentário.',
        progresso_ciclo: 20, progresso_sessao: 5, numero_ciclo: 1, ciclo_avancou: false }) };
}
function carregar() {
    jest.resetModules();
    const original = document.addEventListener.bind(document);
    document.addEventListener = (tipo, callback, ...args) => {
        if (tipo === 'DOMContentLoaded') callback();
        else original(tipo, callback, ...args);
    };
    require('../aluno_estudar_edital.js');
    document.addEventListener = original;
}
function flush() { return new Promise(resolve => setTimeout(resolve, 0)); }

describe('sessão do edital sem reload', () => {
    beforeEach(() => { jest.clearAllMocks(); montar(); });

    test('carrega questão e responde sem navegação', async () => {
        global.fetch.mockResolvedValueOnce(proximaOk()).mockResolvedValueOnce(respostaOk()); carregar(); await flush();
        expect(document.querySelector('#btnResponder')).not.toBeNull();
        document.querySelector('#btnResponder').click(); await flush();
        expect(global.fetch).toHaveBeenCalledTimes(2);
        const payload = JSON.parse(global.fetch.mock.calls[1][1].body);
        expect(payload.request_id).toBe('550e8400-e29b-41d4-a716-446655440000');
        expect(document.querySelector('#feedback-titulo').textContent).toContain('acertou');
        expect(document.querySelector('#progresso-ciclo-texto').textContent).toContain('20.0%');
    });

    test('sucesso false reabilita controles e mostra erro', async () => {
        global.fetch.mockResolvedValueOnce(proximaOk()).mockResolvedValueOnce({ ok: true, json: async () => ({ sucesso: false, erro: 'Falha controlada' }) });
        carregar(); await flush(); const botao = document.querySelector('#btnResponder'); botao.click(); await flush();
        expect(botao.disabled).toBe(false); expect(botao.textContent).toBe('Responder');
        expect(document.querySelector('#estudo-mensagem').textContent).toBe('Falha controlada');
    });

    test('estado vazio é alcançável', async () => {
        global.fetch.mockResolvedValueOnce({ ok: true, json: async () => ({ sucesso: true, estado_vazio: true, mensagem: 'Banco esgotado' }) });
        carregar(); await flush();
        expect(document.querySelector('#questao-wrapper').textContent).toContain('Banco esgotado');
    });

    test('desconta período em aba oculta do tempo enviado', async () => {
        let hidden = false, agora = 1000;
        Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden });
        jest.spyOn(performance, 'now').mockImplementation(() => agora);
        global.fetch.mockResolvedValueOnce(proximaOk()).mockResolvedValueOnce(respostaOk()); carregar(); await flush();
        agora = 2000; hidden = true; document.dispatchEvent(new Event('visibilitychange'));
        agora = 3500; hidden = false; document.dispatchEvent(new Event('visibilitychange'));
        agora = 5000; document.querySelector('#btnResponder').click(); await flush();
        expect(JSON.parse(global.fetch.mock.calls[1][1].body).tempo_ms).toBe(2500);
        performance.now.mockRestore();
    });
});
