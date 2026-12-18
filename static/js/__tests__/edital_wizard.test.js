function montarDom(escolaridadeInicial) {
    const inicial = {
        titulo: 'Edital teste',
        materias: [{
            id_materia: 1,
            qtd_questoes: 1,
            pontos_por_questao: 1,
            topicos: [{ id_topico: 10 }],
        }],
        preferencias: {
            tamanho_sessao: 20,
            filtros: { escolaridade: escolaridadeInicial },
        },
    };

    document.body.innerHTML = `
        <div id="edital-wizard" data-save-url="/salvar" data-preview-url="/preview"
            data-importar-url="/importar" data-redirect="/editais">
            <form id="form-wizard">
                <input name="csrf_token" value="token">
                <div id="erro-wizard" hidden></div>
                <div class="wizard-step" data-step="1"></div>
                <div class="wizard-step" data-step="2" hidden></div>
                <div class="wizard-step" data-step="3" hidden></div>
                <div class="wizard-passo" data-indicador="1"></div>
                <div class="wizard-passo" data-indicador="2"></div>
                <div class="wizard-passo" data-indicador="3"></div>
                <div id="seletor-edital">
                    <input class="check-materia" type="checkbox" name="id_materia" value="1">
                </div>
                <input id="titulo-edital">
                <select id="banca-alvo"></select>
                <input id="orgao-alvo">
                <input id="cargo-alvo">
                <input id="data-prova">
                <input id="tamanho-sessao" value="20">
                <input id="meta-diaria">
                <select id="modalidade"></select>
                <input id="ano-minimo">
                <input type="checkbox" name="escolaridade[]" value="Fundamental">
                <input type="checkbox" name="escolaridade[]" value="Superior">
                <div id="resumo-final"></div>
                <div id="blocos-container"></div>
                <div id="pesos-materias"></div>
                <div id="pesos-topicos"></div>
                <input id="texto-edital">
                <div id="resultado-ia"></div>
                <button type="button" id="btn-add-bloco"></button>
                <button type="button" id="btn-pesos-iguais"></button>
                <button type="button" id="btn-importar-ia"></button>
                <button type="button" id="btn-voltar"></button>
                <button type="button" id="btn-proximo"></button>
                <button type="submit" id="btn-criar"></button>
            </form>
        </div>
        <script type="application/json" id="wizard-catalogo">${JSON.stringify({ materias: [] })}</script>
        <script type="application/json" id="wizard-modelos">[]</script>
        <script type="application/json" id="wizard-inicial">${JSON.stringify(inicial)}</script>
    `;
}

function carregarWizard(escolaridadeInicial) {
    jest.resetModules();
    montarDom(escolaridadeInicial);
    window.scrollTo = jest.fn();
    window.FiltrosQuestoes = {
        init: jest.fn(),
        ler: jest.fn(() => ({ id_materia: ['1'], id_topico: ['10'], id_subtopico: [] })),
    };
    global.fetch = jest.fn(() => new Promise(() => {}));
    require('../edital_wizard.js');
}

function enviarWizard() {
    document.querySelector('#form-wizard').dispatchEvent(
        new Event('submit', { bubbles: true, cancelable: true })
    );
    return JSON.parse(global.fetch.mock.calls[0][1].body);
}

describe('wizard do edital — escolaridade múltipla', () => {
    test('restaura o valor legado e envia todas as opções marcadas', () => {
        carregarWizard('Superior');
        const campos = Array.from(document.querySelectorAll('input[name="escolaridade[]"]'));

        expect(campos[0].checked).toBe(false);
        expect(campos[1].checked).toBe(true);

        campos[0].checked = true;
        const payload = enviarWizard();

        expect(payload.filtros.escolaridade).toEqual(['Fundamental', 'Superior']);
        expect(global.fetch.mock.calls[0][0]).toBe('/salvar');
    });

    test('restaura arrays existentes e permite reduzir a seleção', () => {
        carregarWizard(['Fundamental', 'Superior']);
        const campos = Array.from(document.querySelectorAll('input[name="escolaridade[]"]'));

        expect(campos.every(campo => campo.checked)).toBe(true);
        campos[1].checked = false;

        expect(enviarWizard().filtros.escolaridade).toEqual(['Fundamental']);
    });
});
