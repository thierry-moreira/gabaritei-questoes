function montarDom() {
    document.body.innerHTML = `
        <div id="modalGerarCaderno">
            <form id="formGerarCaderno">
                <div data-filtros-campos>
                    <h6 data-filtro-grupo="tag">TAG DA QUESTÃO</h6>
                    <div class="filter-card">
                        <select name="tag">
                            <option value="">Todas as tags</option>
                            <option value="Miscelânea">Miscelânea</option>
                        </select>
                    </div>
                </div>
                <div id="caderno-chips"></div>
                <span id="caderno-filtros-count">0</span>
                <p id="caderno-chips-vazio"></p>
                <div id="caderno-contador-vazio"></div>
                <button id="btn-gerar-caderno" type="button"></button>
            </form>
        </div>
    `;
}

describe('criador de caderno — aba da tag', () => {
    beforeEach(() => {
        jest.resetModules();
        montarDom();
        window.FiltrosQuestoes = {
            ROTULOS: { tag: 'Tag da questão' },
            init: jest.fn(),
            ler: jest.fn(() => ({ tag: '' })),
            descrever: jest.fn(() => []),
            limpar: jest.fn(),
            remover: jest.fn(),
        };
    });

    test('mantém o campo de tag visível em uma aba própria do modal', () => {
        window.FiltrosQuestoes.descrever.mockReturnValue([{
            campo: 'tag',
            valor: 'Miscelânea',
            tipo: 'input',
            texto: 'Miscelânea',
        }]);
        require('../criador_caderno.js');

        const painelTag = document.querySelector('[data-painel="tag"]');
        const badgeTag = document.querySelector('#aba-botao-tag .caderno-filtros-tab-badge');
        expect(painelTag).not.toBeNull();
        expect(painelTag.querySelector('select[name="tag"]')).not.toBeNull();
        expect(badgeTag.textContent).toBe('1');
        expect(badgeTag.classList.contains('d-none')).toBe(false);
        expect(window.FiltrosQuestoes.init).toHaveBeenCalled();
    });
});
