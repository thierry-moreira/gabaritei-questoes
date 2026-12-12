/**
 * Seleção em cascata de assuntos e de órgão/cargo.
 *
 * Um tópico marcado representa todos os seus subtópicos e um órgão marcado
 * representa todos os seus cargos, mas só o pai deve aparecer marcado. O
 * filtro enviado ao backend é `id_topico`/`id_orgao`; a view deriva o tópico
 * do subtópico de cada questão, então os filhos seguem incluídos.
 */

global.fetch = jest.fn();

const TOPICOS = [{
    id: 412,
    nome: 'Segurança da Informação',
    subtopicos: [
        { id: 2001, nome: 'Conceitos' },
        { id: 2002, nome: 'Políticas' },
    ],
}];

function carregarModulo() {
    jest.resetModules();
    delete window.FiltrosQuestoes;
    require('../filtros_questoes.js');
}

function montarDom() {
    document.body.innerHTML = `
        <div class="filtros-campos" data-filtros-campos>
            <input class="check-materia" type="checkbox" name="id_materia" value="1" checked>
            <select name="tag">
                <option value="">Todas as tags</option>
                <option value="Miscelânea">Miscelânea</option>
                <option value="Jurisprudência/Súmula">Jurisprudência/Súmula</option>
                <option value="Doutrina">Doutrina</option>
            </select>
            <div id="list-assuntos"></div>
            <div id="list-orgaos">
                <div class="item-filtro">
                    <div class="form-check">
                        <input class="form-check-input check-orgao-pai" type="checkbox" name="id_orgao" value="28" id="o28">
                        <label class="form-check-label fw-bold small" for="o28">(SEFA - PR) Secretaria de Estado da Fazenda do Paraná</label>
                    </div>
                    <div class="form-check">
                        <input class="form-check-input check-cargo-filho" type="checkbox" name="id_cargo" value="101" id="c101" data-pai="28">
                        <label class="form-check-label small text-muted" for="c101">Auditor Fiscal</label>
                    </div>
                    <div class="form-check">
                        <input class="form-check-input check-cargo-filho" type="checkbox" name="id_cargo" value="102" id="c102" data-pai="28">
                        <label class="form-check-label small text-muted" for="c102">Analista Fiscal</label>
                    </div>
                </div>
            </div>
        </div>
    `;
}

async function iniciarCascata() {
    global.fetch.mockResolvedValue({ json: async () => TOPICOS });
    window.FiltrosQuestoes.initCascatas(document);
    await new Promise(resolve => setTimeout(resolve, 0));
}

function opcoes() {
    return {
        topico: document.querySelector('.check-pai'),
        filhos: Array.from(document.querySelectorAll('.check-filho')),
    };
}

describe('filtros de assuntos — tópico implica subtópicos', () => {
    beforeEach(() => {
        jest.clearAllMocks();
        window.history.replaceState({}, '', '/');
        montarDom();
        carregarModulo();
    });

    test('marcar o tópico não marca os subtópicos e envia só id_topico', async () => {
        await iniciarCascata();
        const { topico, filhos } = opcoes();

        topico.click();

        expect(topico.checked).toBe(true);
        expect(filhos.every(filho => filho.checked === false)).toBe(true);

        const filtros = window.FiltrosQuestoes.ler(document);
        expect(filtros.id_topico).toEqual(['412']);
        expect(filtros.id_subtopico).toEqual([]);
    });

    test('marcar um subtópico desmarca o tópico e envia só id_subtopico', async () => {
        await iniciarCascata();
        const { topico, filhos } = opcoes();

        topico.click();
        filhos[0].click();

        expect(topico.checked).toBe(false);
        expect(filhos[0].checked).toBe(true);

        const filtros = window.FiltrosQuestoes.ler(document);
        expect(filtros.id_topico).toEqual([]);
        expect(filtros.id_subtopico).toEqual(['2001']);
    });

    test('tópico marcado mostra apenas um chip, sem os filhos', async () => {
        await iniciarCascata();
        const { topico } = opcoes();

        topico.click();

        const chips = window.FiltrosQuestoes.descrever(document);
        expect(chips.filter(chip => chip.campo === 'id_subtopico')).toHaveLength(0);
        expect(chips.filter(chip => chip.campo === 'id_topico')).toEqual([
            expect.objectContaining({
                campo: 'id_topico',
                valor: '412',
                texto: 'Segurança da Informação',
            }),
        ]);
    });

    test('seleção da URL restaura o tópico sem marcar os filhos', async () => {
        window.history.replaceState({}, '', '/?id_topico=412');

        await iniciarCascata();
        const { topico, filhos } = opcoes();

        expect(topico.checked).toBe(true);
        expect(filhos.every(filho => filho.checked === false)).toBe(true);
        expect(window.FiltrosQuestoes.ler(document).id_topico).toEqual(['412']);
    });

    test('URL antiga com tópico e filhos mantém só o tópico marcado', async () => {
        window.history.replaceState({}, '', '/?id_topico=412&id_subtopico=2001&id_subtopico=2002');

        await iniciarCascata();
        const { topico, filhos } = opcoes();

        expect(topico.checked).toBe(true);
        expect(filhos.every(filho => filho.checked === false)).toBe(true);

        const filtros = window.FiltrosQuestoes.ler(document);
        expect(filtros.id_topico).toEqual(['412']);
        expect(filtros.id_subtopico).toEqual([]);
    });

    test('marcar o tópico limpa subtópicos escolhidos antes', async () => {
        await iniciarCascata();
        const { topico, filhos } = opcoes();

        filhos[1].click();
        expect(filhos[1].checked).toBe(true);

        topico.click();

        expect(topico.checked).toBe(true);
        expect(filhos.every(filho => filho.checked === false)).toBe(true);

        const filtros = window.FiltrosQuestoes.ler(document);
        expect(filtros.id_topico).toEqual(['412']);
        expect(filtros.id_subtopico).toEqual([]);
    });
});

describe('filtros de órgão e cargo — órgão implica cargos', () => {
    beforeEach(() => {
        jest.clearAllMocks();
        window.history.replaceState({}, '', '/');
        montarDom();
        carregarModulo();
    });

    function opcoesOrgao() {
        return {
            orgao: document.querySelector('.check-orgao-pai'),
            cargos: Array.from(document.querySelectorAll('.check-cargo-filho')),
        };
    }

    test('marcar o órgão não marca os cargos e envia só id_orgao', async () => {
        await iniciarCascata();
        const { orgao, cargos } = opcoesOrgao();

        orgao.click();

        expect(orgao.checked).toBe(true);
        expect(cargos.every(cargo => cargo.checked === false)).toBe(true);

        const filtros = window.FiltrosQuestoes.ler(document);
        expect(filtros.id_orgao).toEqual(['28']);
        expect(filtros.id_cargo).toEqual([]);
    });

    test('marcar um cargo desmarca o órgão e envia só id_cargo', async () => {
        await iniciarCascata();
        const { orgao, cargos } = opcoesOrgao();

        orgao.click();
        cargos[0].click();

        expect(orgao.checked).toBe(false);
        expect(cargos[0].checked).toBe(true);
        expect(cargos[1].checked).toBe(false);

        const filtros = window.FiltrosQuestoes.ler(document);
        expect(filtros.id_orgao).toEqual([]);
        expect(filtros.id_cargo).toEqual(['101']);
    });

    test('órgão marcado mostra apenas um chip, sem os cargos', async () => {
        await iniciarCascata();
        const { orgao } = opcoesOrgao();

        orgao.click();

        const chips = window.FiltrosQuestoes.descrever(document);
        expect(chips.filter(chip => chip.campo === 'id_cargo')).toHaveLength(0);
        expect(chips.filter(chip => chip.campo === 'id_orgao')).toEqual([
            expect.objectContaining({
                campo: 'id_orgao',
                valor: '28',
                texto: '(SEFA - PR) Secretaria de Estado da Fazenda do Paraná',
            }),
        ]);
    });

    test('estado inicial com órgão e cargos marcados mantém só o órgão', async () => {
        const { orgao, cargos } = opcoesOrgao();
        orgao.checked = true;
        cargos.forEach(cargo => { cargo.checked = true; });

        await iniciarCascata();

        expect(orgao.checked).toBe(true);
        expect(cargos.every(cargo => cargo.checked === false)).toBe(true);

        const filtros = window.FiltrosQuestoes.ler(document);
        expect(filtros.id_orgao).toEqual(['28']);
        expect(filtros.id_cargo).toEqual([]);
    });

    test('marcar o órgão limpa cargos escolhidos antes', async () => {
        await iniciarCascata();
        const { orgao, cargos } = opcoesOrgao();

        cargos[1].click();
        expect(cargos[1].checked).toBe(true);

        orgao.click();

        expect(orgao.checked).toBe(true);
        expect(cargos.every(cargo => cargo.checked === false)).toBe(true);

        const filtros = window.FiltrosQuestoes.ler(document);
        expect(filtros.id_orgao).toEqual(['28']);
        expect(filtros.id_cargo).toEqual([]);
    });
});

describe('filtro de tag da questão', () => {
    beforeEach(() => {
        jest.clearAllMocks();
        window.history.replaceState({}, '', '/');
        montarDom();
        carregarModulo();
    });

    test('lê e descreve a tag como um chip independente', () => {
        const campoTag = document.querySelector('select[name="tag"]');
        campoTag.value = 'Jurisprudência/Súmula';

        expect(window.FiltrosQuestoes.ler(document).tag).toBe('Jurisprudência/Súmula');
        expect(window.FiltrosQuestoes.descrever(document)).toContainEqual(
            expect.objectContaining({
                campo: 'tag',
                valor: 'Jurisprudência/Súmula',
                texto: 'Jurisprudência/Súmula',
            })
        );
    });

    test('remove e limpa o filtro de tag', () => {
        const campoTag = document.querySelector('select[name="tag"]');
        campoTag.value = 'Doutrina';

        const chipTag = window.FiltrosQuestoes
            .descrever(document)
            .find(chip => chip.campo === 'tag');
        window.FiltrosQuestoes.remover(document, chipTag);
        expect(campoTag.value).toBe('');

        campoTag.value = 'Miscelânea';
        window.FiltrosQuestoes.limpar(document);
        expect(campoTag.value).toBe('');
        expect(window.FiltrosQuestoes.ler(document).tag).toBe('');
    });
});
