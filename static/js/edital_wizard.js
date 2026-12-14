/**
 * edital_wizard.js — assistente de cadastro do Edital em Questões v2.
 *
 * Etapas:
 *   1. dados do concurso (com modelo opcional);
 *   2. matérias;
 *   3. assuntos (manual ou importação por IA) e revisão.
 *
 * O catálogo é renderizado no servidor; o JS só controla seleção, pesos,
 * navegação e as chamadas JSON (modelo, importação e criação).
 */
(() => {
    'use strict';

    const raiz = document.getElementById('edital-wizard');
    if (!raiz) return;

    const form = document.getElementById('form-wizard');
    const csrf = form.querySelector('input[name="csrf_token"]').value;

    let catalogo = { materias: [] };
    try {
        catalogo = JSON.parse(document.getElementById('wizard-catalogo').textContent);
    } catch (erro) {
        console.error('Catálogo do edital inválido:', erro);
    }

    const materiasPorId = new Map(
        (catalogo.materias || []).map((materia) => [String(materia.id_materia), materia])
    );
    const materiaDoTopico = new Map();
    for (const materia of catalogo.materias || []) {
        for (const topico of materia.topicos || []) {
            materiaDoTopico.set(String(topico.id_topico), String(materia.id_materia));
        }
    }

    const config = {
        criarUrl: raiz.dataset.criarUrl,
        importarUrl: raiz.dataset.importarUrl,
        modeloBase: raiz.dataset.modeloBase,
        redirect: raiz.dataset.redirect,
    };

    const estado = {
        passo: 1,
        materias: new Map(), // idMatéria -> { peso: '', topicos: Map(idTopico -> peso) }
    };

    const $ = (seletor, contexto = document) => contexto.querySelector(seletor);
    const $$ = (seletor, contexto = document) => Array.from(contexto.querySelectorAll(seletor));

    // ---------------------------------------------------------------------
    // Utilidades de tela
    // ---------------------------------------------------------------------
    function normalizarBusca(texto) {
        return String(texto || '')
            .normalize('NFD')
            .replace(/[\u0300-\u036f]/g, '')
            .toLowerCase()
            .trim();
    }

    function pluralizar(quantidade, singular, plural) {
        return `${quantidade} ${quantidade === 1 ? singular : plural}`;
    }

    function mostrarErro(mensagem) {
        const caixa = $('#erro-wizard');
        caixa.textContent = mensagem || '';
        caixa.hidden = !mensagem;
        if (mensagem) caixa.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }

    function limparErro() {
        mostrarErro('');
    }

    function passoDoElemento(elemento) {
        const secao = elemento.closest('.wizard-step');
        return secao ? Number(secao.dataset.step) : 1;
    }

    function irParaPasso(passo) {
        estado.passo = passo;
        $$('.wizard-step').forEach((secao) => {
            secao.hidden = Number(secao.dataset.step) !== passo;
        });
        $$('.wizard-passo').forEach((item) => {
            const numero = Number(item.dataset.indicador);
            item.classList.toggle('is-ativo', numero === passo);
            item.classList.toggle('is-concluido', numero < passo);
            item.setAttribute('aria-current', numero === passo ? 'step' : 'false');
        });
        $('#btn-voltar').hidden = passo === 1;
        $('#btn-proximo').hidden = passo === 3;
        $('#btn-criar').hidden = passo !== 3;

        if (passo === 3) {
            atualizarPaineis();
            atualizarResumo();
        }
        window.scrollTo({ top: 0, behavior: 'smooth' });
    }

    // ---------------------------------------------------------------------
    // Estado de seleção
    // ---------------------------------------------------------------------
    function garantirMateria(idMateria) {
        let entrada = estado.materias.get(idMateria);
        if (!entrada) {
            entrada = { peso: '', topicos: new Map() };
            estado.materias.set(idMateria, entrada);
        }
        return entrada;
    }

    function selecionarTodosOsTopicos(idMateria) {
        const materia = materiasPorId.get(idMateria);
        const entrada = garantirMateria(idMateria);
        for (const topico of materia?.topicos || []) {
            if (Number(topico.total_questoes) > 0) {
                entrada.topicos.set(String(topico.id_topico), entrada.topicos.get(String(topico.id_topico)) || '');
            }
        }
    }

    function limparSelecao(manterPesos = false) {
        estado.materias.clear();
        $$('.check-materia').forEach((caixa) => { caixa.checked = false; });
        $$('.check-topico').forEach((caixa) => { caixa.checked = false; });
        $$('.wizard-peso').forEach((campo) => {
            if (!manterPesos) campo.value = '';
        });
        $$('.wizard-peso-topico').forEach((campo) => { campo.value = ''; });
        $$('.wizard-topico').forEach((item) => item.classList.remove('is-selecionado'));
        atualizarPaineis();
        atualizarContadores();
    }

    function sincronizarMateriaUI(idMateria) {
        const secao = document.querySelector(`.wizard-painel-materia[data-materia="${idMateria}"]`);
        if (!secao) return;

        const entrada = estado.materias.get(idMateria);
        secao.hidden = !entrada;
        if (!entrada) {
            $$('.check-topico', secao).forEach((caixa) => { caixa.checked = false; });
            return;
        }

        $$('.wizard-topico', secao).forEach((item) => {
            const caixa = $('.check-topico', item);
            if (!caixa) return;
            const idTopico = String(caixa.value);
            const marcado = entrada.topicos.has(idTopico);
            caixa.checked = marcado;
            item.classList.toggle('is-selecionado', marcado);
        });

        const pesoMateria = $('[data-peso-materia]', secao);
        if (pesoMateria) pesoMateria.value = entrada.peso ?? '';
    }

    function atualizarPaineis() {
        $$('.check-materia').forEach((caixa) => {
            const idMateria = String(caixa.value);
            const marcado = estado.materias.has(idMateria);
            caixa.checked = marcado;
            sincronizarMateriaUI(idMateria);
        });
        const aviso = $('#aviso-sem-materias');
        if (aviso) aviso.hidden = estado.materias.size > 0;
    }

    function atualizarContadores() {
        const contadorMaterias = $('#contador-materias');
        if (contadorMaterias) {
            contadorMaterias.textContent = pluralizar(estado.materias.size, 'matéria selecionada', 'matérias selecionadas');
        }

        let totalTopicos = 0;
        for (const entrada of estado.materias.values()) {
            totalTopicos += entrada.topicos.size;
        }
        const contadorTopicos = $('#contador-topicos');
        if (contadorTopicos) {
            contadorTopicos.textContent = pluralizar(totalTopicos, 'assunto selecionado', 'assuntos selecionados');
        }
    }

    function atualizarResumo() {
        const resumo = $('#resumo-final');
        if (!resumo) return;

        const titulo = $('#titulo-edital').value.trim();
        let totalTopicos = 0;
        const materias = [];
        for (const [idMateria, entrada] of estado.materias.entries()) {
            const materia = materiasPorId.get(idMateria);
            if (!materia) continue;
            totalTopicos += entrada.topicos.size;
            materias.push(`${materia.nome_materia} (${entrada.topicos.size})`);
        }

        resumo.replaceChildren();
        const linhaTitulo = document.createElement('div');
        linhaTitulo.className = 'wizard-resumo-titulo';
        linhaTitulo.textContent = titulo || 'Edital sem nome';
        resumo.appendChild(linhaTitulo);

        const linhaNumeros = document.createElement('div');
        linhaNumeros.className = 'wizard-resumo-meta';
        linhaNumeros.textContent = `${pluralizar(estado.materias.size, 'matéria', 'matérias')} · ${pluralizar(totalTopicos, 'assunto', 'assuntos')}`;
        resumo.appendChild(linhaNumeros);

        if (materias.length) {
            const lista = document.createElement('div');
            lista.className = 'wizard-resumo-lista';
            lista.textContent = materias.join(' · ');
            resumo.appendChild(lista);
        }
    }

    // ---------------------------------------------------------------------
    // Validação
    // ---------------------------------------------------------------------
    function validarPasso1() {
        const titulo = $('#titulo-edital').value.trim();
        if (titulo.length < 3) {
            mostrarErro('Dê um nome ao edital (pelo menos 3 caracteres).');
            $('#titulo-edital').focus();
            return false;
        }
        if (titulo.length > 160) {
            mostrarErro('O nome do edital deve ter no máximo 160 caracteres.');
            $('#titulo-edital').focus();
            return false;
        }
        limparErro();
        return true;
    }

    function validarPasso2() {
        if (estado.materias.size === 0) {
            mostrarErro('Selecione ao menos uma matéria para o edital.');
            return false;
        }
        limparErro();
        return true;
    }

    function validarPasso3() {
        for (const [idMateria, entrada] of estado.materias.entries()) {
            if (entrada.topicos.size === 0) {
                const materia = materiasPorId.get(idMateria);
                mostrarErro(`Selecione ao menos um assunto em ${materia?.nome_materia || 'cada matéria'}.`);
                const secao = document.querySelector(`.wizard-painel-materia[data-materia="${idMateria}"]`);
                secao?.scrollIntoView({ block: 'center', behavior: 'smooth' });
                return false;
            }
        }
        limparErro();
        return true;
    }

    // ---------------------------------------------------------------------
    // Eventos de seleção
    // ---------------------------------------------------------------------
    $$('.check-materia').forEach((caixa) => {
        caixa.addEventListener('change', () => {
            const idMateria = String(caixa.value);
            if (caixa.checked) {
                if (!estado.materias.has(idMateria)) {
                    garantirMateria(idMateria);
                    selecionarTodosOsTopicos(idMateria);
                }
            } else {
                estado.materias.delete(idMateria);
            }
            sincronizarMateriaUI(idMateria);
            atualizarContadores();
            limparErro();
        });
    });

    $$('.check-topico').forEach((caixa) => {
        caixa.addEventListener('change', () => {
            const idMateria = String(caixa.dataset.materia);
            const idTopico = String(caixa.value);
            const entrada = garantirMateria(idMateria);

            if (caixa.checked) {
                entrada.topicos.set(idTopico, entrada.topicos.get(idTopico) || '');
            } else {
                entrada.topicos.delete(idTopico);
            }

            const item = caixa.closest('.wizard-topico');
            item?.classList.toggle('is-selecionado', caixa.checked);
            sincronizarMateriaUI(idMateria);
            atualizarContadores();
            limparErro();
        });
    });

    $$('[data-acao="marcar-todos"]').forEach((botao) => {
        botao.addEventListener('click', () => {
            const idMateria = String(botao.dataset.materia);
            const entrada = garantirMateria(idMateria);
            const materia = materiasPorId.get(idMateria);
            for (const topico of materia?.topicos || []) {
                if (Number(topico.total_questoes) > 0) {
                    entrada.topicos.set(String(topico.id_topico), entrada.topicos.get(String(topico.id_topico)) || '');
                }
            }
            sincronizarMateriaUI(idMateria);
            atualizarContadores();
        });
    });

    $$('[data-acao="limpar"]').forEach((botao) => {
        botao.addEventListener('click', () => {
            const idMateria = String(botao.dataset.materia);
            const entrada = garantirMateria(idMateria);
            entrada.topicos.clear();
            sincronizarMateriaUI(idMateria);
            atualizarContadores();
        });
    });

    $$('.wizard-peso').forEach((campo) => {
        campo.addEventListener('input', () => {
            const idMateria = String(campo.dataset.pesoMateria);
            const entrada = garantirMateria(idMateria);
            entrada.peso = campo.value;
        });
    });

    $$('.wizard-peso-topico').forEach((campo) => {
        campo.addEventListener('input', () => {
            const idTopico = String(campo.dataset.pesoTopico);
            const idMateria = materiaDoTopico.get(idTopico);
            if (!idMateria) return;
            const entrada = garantirMateria(idMateria);
            if (entrada.topicos.has(idTopico)) {
                entrada.topicos.set(idTopico, campo.value);
            }
        });
    });

    // Busca de matérias
    const busca = $('#busca-materias');
    if (busca) {
        busca.addEventListener('input', () => {
            const termo = normalizarBusca(busca.value);
            $$('.wizard-materia').forEach((item) => {
                item.hidden = termo && !normalizarBusca(item.dataset.nome).includes(termo);
            });
        });
    }

    const marcarVisiveis = $('#btn-marcar-visiveis');
    if (marcarVisiveis) {
        marcarVisiveis.addEventListener('click', () => {
            $$('.wizard-materia').forEach((item) => {
                if (item.hidden) return;
                const caixa = $('.check-materia', item);
                if (!caixa || caixa.disabled || caixa.checked) return;
                caixa.checked = true;
                caixa.dispatchEvent(new Event('change'));
            });
        });
    }

    // ---------------------------------------------------------------------
    // Navegação
    // ---------------------------------------------------------------------
    $('#btn-proximo').addEventListener('click', () => {
        if (estado.passo === 1 && !validarPasso1()) return;
        if (estado.passo === 2 && !validarPasso2()) return;
        if (estado.passo < 3) irParaPasso(estado.passo + 1);
    });

    $('#btn-voltar').addEventListener('click', () => {
        if (estado.passo > 1) irParaPasso(estado.passo - 1);
    });

    $('#titulo-edital').addEventListener('input', limparErro);

    // ---------------------------------------------------------------------
    // Modelo (duplicar edital existente)
    // ---------------------------------------------------------------------
    const seletorModelo = $('#modelo-edital');
    const statusModelo = $('#status-modelo');

    function quemSouEu(id) {
        return String(id);
    }

    async function carregarModelo(idEdital) {
        if (!idEdital) {
            limparSelecao();
            if (statusModelo) statusModelo.textContent = 'Começando em branco.';
            return;
        }

        if (statusModelo) statusModelo.textContent = 'Carregando modelo...';
        try {
            const resposta = await fetch(`${config.modeloBase}/${idEdital}/modelo`, {
                headers: { Accept: 'application/json' },
            });
            const dados = await resposta.json().catch(() => ({}));
            if (!resposta.ok || !dados.sucesso || !dados.modelo) {
                throw new Error(dados.erro || 'Não foi possível carregar o modelo.');
            }
            aplicarModelo(dados.modelo);
            if (statusModelo) statusModelo.textContent = 'Modelo carregado. Revise as etapas 2 e 3.';
        } catch (erro) {
            if (statusModelo) statusModelo.textContent = '';
            mostrarErro(erro.message);
        }
    }

    function aplicarModelo(modelo) {
        limparSelecao();
        if (modelo.titulo) $('#titulo-edital').value = modelo.titulo;
        if (modelo.banca_alvo_id) $('#banca-alvo').value = String(modelo.banca_alvo_id);
        else $('#banca-alvo').value = '';
        if (modelo.data_prova) $('#data-prova').value = String(modelo.data_prova).slice(0, 10);
        else $('#data-prova').value = '';

        for (const materia of modelo.materias || []) {
            const idMateria = quemSouEu(materia.id_materia);
            if (!materiasPorId.has(idMateria)) continue;

            const entrada = garantirMateria(idMateria);
            entrada.peso = materia.peso_manual ?? '';
            for (const topico of materia.topicos || []) {
                const idTopico = String(topico.id_topico);
                if (!materiaDoTopico.has(idTopico)) continue;
                entrada.topicos.set(idTopico, topico.peso_manual ?? '');
            }
        }

        atualizarPaineis();
        atualizarContadores();
    }

    seletorModelo?.addEventListener('change', () => {
        carregarModelo(seletorModelo.value);
    });

    // ---------------------------------------------------------------------
    // Importação por IA (etapa 3b)
    // ---------------------------------------------------------------------
    const textoEdital = $('#texto-edital');
    const contadorTexto = $('#contador-texto-ia');
    const resultadoIa = $('#resultado-ia');
    const botaoImportar = $('#btn-importar-ia');

    textoEdital?.addEventListener('input', () => {
        if (contadorTexto) {
            contadorTexto.textContent = `${textoEdital.value.length.toLocaleString('pt-BR')} / 20.000 caracteres`;
        }
    });

    function mostrarResultadoIa(mensagem, { erro = false, detalhes = [] } = {}) {
        if (!resultadoIa) return;
        resultadoIa.replaceChildren();
        resultadoIa.hidden = false;
        resultadoIa.classList.toggle('is-erro', erro);

        const titulo = document.createElement('strong');
        titulo.textContent = mensagem;
        resultadoIa.appendChild(titulo);

        for (const detalhe of detalhes) {
            const linha = document.createElement('p');
            linha.className = 'small mb-1';
            linha.textContent = detalhe;
            resultadoIa.appendChild(linha);
        }
    }

    function aplicarImportacao(dados) {
        const selecao = dados.selecao || {};
        const materias = selecao.materias || [];
        const topicos = selecao.topicos || [];

        for (const id of materias) {
            const idMateria = String(id);
            if (materiasPorId.has(idMateria)) garantirMateria(idMateria);
        }
        for (const id of topicos) {
            const idTopico = String(id);
            const idMateria = materiaDoTopico.get(idTopico);
            if (!idMateria) continue;
            const entrada = garantirMateria(idMateria);
            if (!entrada.topicos.has(idTopico)) entrada.topicos.set(idTopico, '');
        }

        atualizarPaineis();
        atualizarContadores();
        atualizarResumo();
    }

    async function importarTexto() {
        if (!textoEdital || !botaoImportar) return;

        const texto = textoEdital.value.trim();
        if (texto.length < 40) {
            mostrarResultadoIa('Cole um trecho maior do edital para a IA analisar.', { erro: true });
            textoEdital.focus();
            return;
        }

        const rotuloOriginal = botaoImportar.innerHTML;
        botaoImportar.disabled = true;
        botaoImportar.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Analisando...';
        mostrarResultadoIa('Analisando o texto com a IA da sua conta...');

        try {
            const resposta = await fetch(config.importarUrl, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrf,
                    Accept: 'application/json',
                },
                body: JSON.stringify({ texto }),
            });
            const dados = await resposta.json().catch(() => ({}));
            if (!resposta.ok || !dados.sucesso) {
                const mensagem = dados.erro || 'Não foi possível analisar o texto agora.';
                const detalhes = dados.codigo === 'sem_config'
                    ? ['Configure sua chave de IA em Configurações da conta e tente novamente.']
                    : [];
                mostrarResultadoIa(mensagem, { erro: true, detalhes });
                return;
            }

            aplicarImportacao(dados);
            const totalMaterias = (dados.selecao?.materias || []).length;
            const totalTopicos = (dados.selecao?.topicos || []).length;
            const detalhes = [
                `${pluralizar(totalMaterias, 'matéria marcada', 'matérias marcadas')} e ` +
                `${pluralizar(totalTopicos, 'assunto marcado', 'assuntos marcados')}.`,
                'Confira na aba “Selecionar manualmente” e ajuste o que precisar.',
            ];

            const naoEncontrados = dados.nao_encontrados || [];
            if (naoEncontrados.length) {
                detalhes.push(
                    `Não encontrados no catálogo: ${naoEncontrados.map((item) => item.nome).join(', ')}.`
                );
            }
            mostrarResultadoIa('Importação concluída.', { detalhes });
        } catch (erro) {
            mostrarResultadoIa(erro.message || 'Falha de conexão ao analisar o texto.', { erro: true });
        } finally {
            botaoImportar.disabled = false;
            botaoImportar.innerHTML = rotuloOriginal;
        }
    }

    botaoImportar?.addEventListener('click', importarTexto);

    // ---------------------------------------------------------------------
    // Criação
    // ---------------------------------------------------------------------
    function pesoDoCampo(valor) {
        const texto = String(valor ?? '').trim();
        if (!texto) return null;
        const numero = Number(texto.replace(',', '.'));
        if (!Number.isFinite(numero) || numero < 0 || numero > 100) return null;
        return numero;
    }

    function montarPayload() {
        const materias = [];
        for (const [idMateria, entrada] of estado.materias.entries()) {
            const topicos = [];
            for (const [idTopico, peso] of entrada.topicos.entries()) {
                topicos.push({ id_topico: Number(idTopico), peso_manual: pesoDoCampo(peso) });
            }
            materias.push({
                id_materia: Number(idMateria),
                peso_manual: pesoDoCampo(entrada.peso),
                topicos,
            });
        }

        const banca = $('#banca-alvo').value;
        const data = $('#data-prova').value;
        return {
            titulo: $('#titulo-edital').value.trim(),
            banca_alvo_id: banca ? Number(banca) : null,
            data_prova: data || null,
            materias,
        };
    }

    form.addEventListener('submit', async (evento) => {
        evento.preventDefault();

        if (!validarPasso1()) {
            irParaPasso(1);
            validarPasso1();
            return;
        }
        if (!validarPasso2()) {
            irParaPasso(2);
            validarPasso2();
            return;
        }
        if (!validarPasso3()) return;

        const botao = $('#btn-criar');
        const rotuloOriginal = botao.innerHTML;
        botao.disabled = true;
        botao.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Criando...';
        limparErro();

        try {
            const resposta = await fetch(config.criarUrl, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrf,
                    Accept: 'application/json',
                },
                body: JSON.stringify(montarPayload()),
            });
            const dados = await resposta.json().catch(() => ({}));
            if (!resposta.ok || !dados.sucesso) {
                throw new Error(dados.erro || 'Não foi possível criar o edital.');
            }
            window.location.href = dados.redirect || config.redirect;
        } catch (erro) {
            mostrarErro(erro.message || 'Falha de conexão ao criar o edital.');
        } finally {
            botao.disabled = false;
            botao.innerHTML = rotuloOriginal;
        }
    });

    // Estado inicial
    irParaPasso(1);
    atualizarContadores();
})();
