/**
 * filtros_questoes.js
 * Fonte única de comportamento dos filtros de questões.
 *
 * Usado pela sidebar de Questões (via questoes_common.js) e pelo criador de
 * cadernos em Meus Cadernos. Toda a marcação vem do macro Jinja
 * `render_filtros_campos`, dentro de um contêiner `.filtros-campos`.
 *
 * API (window.FiltrosQuestoes):
 *   init(root)                 -> busca + cascatas no contêiner
 *   initBusca(root)            -> busca textual
 *   initCascatas(root)         -> matéria -> assunto e órgão -> cargo
 *   ler(root)                  -> estado dos filtros (contrato do backend)
 *   descrever(root, filtros?)  -> chips legíveis para o painel de ativos
 *   limpar(root)               -> limpa todos os filtros e emite evento
 *   remover(root, chip)        -> remove um chip específico
 *
 * Ao marcar um tópico, todos os seus subtópicos entram no filtro de forma
 * implícita: só o tópico aparece marcado. O filtro viaja como `id_topico` e
 * a `view_questoes_completa` deriva o tópico do subtópico de cada questão,
 * então a seleção já cobre todos os filhos sem duplicar checkboxes/chips.
 * O mesmo vale para órgão -> cargo: marcar o órgão envia só `id_orgao` e
 * cobre todos os cargos dele; marcar um cargo desmarca o órgão pai.
 *
 * Evento: `filtros:alterados` (bubbles) é disparado no contêiner sempre que
 * o estado dos filtros muda.
 */
(function (global) {
    'use strict';

    var CAMPOS_MULTIPLOS = [
        'id_materia',
        'id_topico',
        'id_subtopico',
        'id_banca',
        'id_orgao',
        'id_cargo',
        'ano',
        'tipo_questao'
    ];

    var ROTULOS = {
        id_materia: 'Matéria',
        id_topico: 'Assunto',
        id_subtopico: 'Subassunto',
        id_banca: 'Banca',
        id_orgao: 'Órgão',
        id_cargo: 'Cargo',
        ano: 'Ano',
        tipo_questao: 'Modalidade',
        tag: 'Tag da questão',
        id_nivel: 'Escolaridade',
        id_questao: 'ID da questão',
        status: 'Status'
    };

    var TEXTO_STATUS = {
        nao_respondidas: 'Não respondidas',
        respondidas: 'Já respondidas',
        acertos: 'Acertos',
        erros: 'Erros'
    };

    function aRaiz(root) {
        return root || document;
    }

    function obterCampos(root) {
        var base = aRaiz(root);
        if (base && base.querySelector) {
            var dentro = base.querySelector('.filtros-campos');
            if (dentro) return dentro;
        }
        return base;
    }

    function esconderItem(item, esconder) {
        item.style.display = esconder ? 'none' : '';
    }

    function emitir(base) {
        var evento;
        try {
            evento = new CustomEvent('filtros:alterados', { bubbles: true });
        } catch (e) {
            evento = document.createEvent('CustomEvent');
            evento.initCustomEvent('filtros:alterados', true, false, null);
        }
        base.dispatchEvent(evento);
    }

    function initBusca(root) {
        var base = obterCampos(root);
        if (!base || !base.querySelectorAll) return;
        if (base.dataset && base.dataset.filtrosBusca === '1') return;
        if (base.dataset) base.dataset.filtrosBusca = '1';

        Array.prototype.forEach.call(base.querySelectorAll('.filter-search'), function (input) {
            input.addEventListener('input', function () {
                var termo = String(this.value || '').toLowerCase();
                var targetId = this.getAttribute('data-target');
                if (!targetId) return;
                var container = base.querySelector('#' + targetId);
                if (!container) return;

                Array.prototype.forEach.call(container.querySelectorAll('.item-filtro'), function (item) {
                    var texto = String(item.textContent || '').toLowerCase();
                    esconderItem(item, texto.indexOf(termo) === -1);
                });
            });
        });
    }

    function encontrarAssunto(base) {
        return base.querySelector('#list-assuntos');
    }

    function mensagemAguardando() {
        var p = document.createElement('p');
        p.className = 'text-muted small text-center my-4';
        p.setAttribute('id', 'msg-aguardando');
        p.textContent = 'Marque uma ou mais matérias para carregar os assuntos...';
        return p;
    }

    function criarCheckbox(opcoes) {
        var wrapper = document.createElement('div');
        wrapper.className = opcoes.wrapperClass || 'form-check';

        var input = document.createElement('input');
        input.className = opcoes.inputClass || 'form-check-input';
        input.type = 'checkbox';
        input.name = opcoes.name;
        input.value = String(opcoes.value);
        input.id = opcoes.id;
        if (opcoes.checked) input.checked = true;
        if (opcoes.dataPai !== undefined) input.setAttribute('data-pai', String(opcoes.dataPai));

        var label = document.createElement('label');
        label.className = opcoes.labelClass || 'form-check-label small';
        label.htmlFor = opcoes.id;
        label.textContent = opcoes.label;

        wrapper.appendChild(input);
        wrapper.appendChild(label);
        return wrapper;
    }

    function criarBlocoTopico(topico, marcados) {
        var wrapper = document.createElement('div');
        wrapper.className = 'item-filtro mb-2 border-bottom pb-1';

        var valorTopico = String(topico.id);
        var topicoMarcado = Boolean(marcados.topicos[valorTopico]);
        wrapper.appendChild(criarCheckbox({
            name: 'id_topico',
            value: valorTopico,
            id: 't' + valorTopico,
            checked: topicoMarcado,
            inputClass: 'form-check-input check-pai',
            labelClass: 'form-check-label fw-bold small',
            label: String(topico.nome || '')
        }));

        var filhos = document.createElement('div');
        filhos.className = 'ms-3 mt-1 border-start ps-2';

        var subtopicos = Array.isArray(topico.subtopicos) ? topico.subtopicos.slice() : [];
        subtopicos.sort(function (a, b) {
            return String(a.nome || '').localeCompare(String(b.nome || ''));
        });

        subtopicos.forEach(function (sub) {
            var valorSub = String(sub.id);
            var item = criarCheckbox({
                wrapperClass: 'form-check',
                name: 'id_subtopico',
                value: valorSub,
                id: 's' + valorSub,
                checked: !topicoMarcado && Boolean(marcados.subtopicos[valorSub]),
                inputClass: 'form-check-input check-filho',
                labelClass: 'form-check-label small text-muted',
                label: String(sub.nome || ''),
                dataPai: valorTopico
            });
            filhos.appendChild(item);
        });

        wrapper.appendChild(filhos);
        return wrapper;
    }

    function initCascatas(root) {
        var base = obterCampos(root);
        if (!base || !base.querySelectorAll) return;
        if (base.dataset && base.dataset.filtrosCascatas === '1') return;
        if (base.dataset) base.dataset.filtrosCascatas = '1';

        var checksMateria = base.querySelectorAll('.check-materia');
        var containerAssuntos = encontrarAssunto(base);

        // O primeiro render vem do servidor sem os assuntos (carregados por
        // fetch), então a seleção da URL precisa alimentar a árvore uma vez.
        var marcadosUrl = { topicos: {}, subtopicos: {} };
        if (global.location && global.location.search) {
            var params = new URLSearchParams(global.location.search);
            params.getAll('id_topico').forEach(function (valor) {
                if (valor) marcadosUrl.topicos[String(valor)] = true;
            });
            params.getAll('id_subtopico').forEach(function (valor) {
                if (valor) marcadosUrl.subtopicos[String(valor)] = true;
            });
        }

        function carregarAssuntos() {
            if (!containerAssuntos) return;

            var marcados = { topicos: {}, subtopicos: {} };
            if (marcadosUrl) {
                Object.keys(marcadosUrl.topicos).forEach(function (valor) {
                    marcados.topicos[valor] = true;
                });
                Object.keys(marcadosUrl.subtopicos).forEach(function (valor) {
                    marcados.subtopicos[valor] = true;
                });
                marcadosUrl = null;
            }
            Array.prototype.forEach.call(
                containerAssuntos.querySelectorAll('.check-pai:checked'),
                function (input) { marcados.topicos[String(input.value)] = true; }
            );
            Array.prototype.forEach.call(
                containerAssuntos.querySelectorAll('.check-filho:checked'),
                function (input) { marcados.subtopicos[String(input.value)] = true; }
            );

            var selecionadas = Array.prototype.filter
                .call(base.querySelectorAll('.check-materia'), function (c) { return c.checked; })
                .map(function (c) { return c.value; });

            if (selecionadas.length === 0) {
                containerAssuntos.textContent = '';
                containerAssuntos.appendChild(mensagemAguardando());
                return;
            }

            containerAssuntos.innerHTML =
                '<div class="text-center my-4 small">' +
                '<div class="spinner-border spinner-border-sm text-primary"></div> ' +
                '<span class="text-muted">Carregando assuntos...</span></div>';

            fetch('/api/get_assuntos_cascata', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ ids_materias: selecionadas })
            })
                .then(function (res) { return res.json(); })
                .then(function (data) {
                    var topicos = Array.isArray(data) ? data.slice() : [];
                    topicos.sort(function (a, b) {
                        return String(a.nome || '').localeCompare(String(b.nome || ''));
                    });

                    containerAssuntos.textContent = '';
                    if (topicos.length === 0) {
                        var vazio = document.createElement('p');
                        vazio.className = 'text-muted small text-center my-4';
                        vazio.textContent = 'Nenhum assunto encontrado.';
                        containerAssuntos.appendChild(vazio);
                        return;
                    }

                    topicos.forEach(function (topico) {
                        containerAssuntos.appendChild(criarBlocoTopico(topico, marcados));
                    });

                    Array.prototype.forEach.call(
                        containerAssuntos.querySelectorAll('.check-pai'),
                        function (pai) {
                            pai.addEventListener('change', function () {
                                // O tópico representa todos os seus subtópicos:
                                // o filtro viaja como id_topico, então os filhos
                                // não precisam (nem devem) aparecer marcados.
                                Array.prototype.forEach.call(
                                    containerAssuntos.querySelectorAll(
                                        '.check-filho[data-pai="' + String(this.value) + '"]'
                                    ),
                                    function (filho) { filho.checked = false; }
                                );
                            });
                        }
                    );
                    base.dispatchEvent(new CustomEvent('assuntos:carregados', { bubbles: true }));
                })
                .catch(function () {
                    containerAssuntos.innerHTML =
                        '<p class="text-danger small text-center my-4">Erro ao carregar assuntos.</p>';
                });
        }

        Array.prototype.forEach.call(checksMateria, function (check) {
            check.addEventListener('change', carregarAssuntos);
        });

        var marcarTodas = base.querySelector('[data-marcar-todas-materias]');
        if (marcarTodas) {
            marcarTodas.addEventListener('click', function () {
                Array.prototype.forEach.call(checksMateria, function (check) {
                    if (!check.disabled && check.closest('.item-filtro').style.display !== 'none') check.checked = true;
                });
                carregarAssuntos();
            });
        }

        if (base.querySelector('.check-materia:checked')) {
            carregarAssuntos();
        }

        // Estado inicial vindo da URL: o órgão marcado já representa todos os
        // seus cargos, então nenhum filho deve aparecer marcado (inclusive em
        // links antigos que traziam órgão + cargo juntos).
        function desmarcarCargosDoOrgao(orgao) {
            Array.prototype.forEach.call(
                base.querySelectorAll(
                    '.check-cargo-filho[data-pai="' + String(orgao.value) + '"]'
                ),
                function (filho) { filho.checked = false; }
            );
        }

        Array.prototype.forEach.call(base.querySelectorAll('.check-orgao-pai:checked'), desmarcarCargosDoOrgao);

        Array.prototype.forEach.call(base.querySelectorAll('.check-orgao-pai'), function (pai) {
            pai.addEventListener('change', function () {
                // O órgão representa todos os seus cargos: o filtro viaja como
                // id_orgao, então os filhos não precisam (nem devem) aparecer
                // marcados.
                desmarcarCargosDoOrgao(this);
            });
        });

        // Selecionar um cargo específico substitui o atalho do órgão (que
        // representa o grupo inteiro), evitando chips redundantes.
        base.addEventListener('change', function (evento) {
            var alvo = evento.target;
            if (!alvo || !alvo.matches || !alvo.matches('.check-cargo-filho') || !alvo.checked) return;
            var bloco = alvo.closest ? alvo.closest('.item-filtro') : null;
            var pai = bloco ? bloco.querySelector('.check-orgao-pai') : null;
            if (pai) pai.checked = false;
        });

        if (containerAssuntos) {
            // Selecionar um subtópico específico substitui o atalho do tópico
            // (que representa o grupo inteiro), evitando chips redundantes.
            containerAssuntos.addEventListener('change', function (evento) {
                var alvo = evento.target;
                if (!alvo || !alvo.matches || !alvo.matches('.check-filho') || !alvo.checked) return;
                var bloco = alvo.closest ? alvo.closest('.item-filtro') : null;
                var pai = bloco ? bloco.querySelector('.check-pai') : null;
                if (pai) pai.checked = false;
            });
        }

        base.addEventListener('change', function (evento) {
            var alvo = evento.target;
            if (!alvo || !alvo.matches || !alvo.matches('input, select, textarea')) return;
            if (alvo.classList && alvo.classList.contains('filter-search')) return;
            emitir(base);
        });
    }

    function init(root) {
        initBusca(root);
        initCascatas(root);
    }

    function checkboxPorValor(base, nome, valor) {
        var inputs = base.querySelectorAll('input[type="checkbox"][name="' + nome + '"]');
        for (var i = 0; i < inputs.length; i += 1) {
            if (String(inputs[i].value) === String(valor)) return inputs[i];
        }
        return null;
    }

    function textoDoRotulo(input) {
        if (input.labels && input.labels.length > 0) {
            return String(input.labels[0].textContent || '').trim();
        }
        var item = input.closest ? input.closest('.form-check') : null;
        return item ? String(item.textContent || '').trim() : String(input.value);
    }

    function ler(root) {
        var base = obterCampos(root);
        var filtros = {};

        CAMPOS_MULTIPLOS.forEach(function (nome) {
            filtros[nome] = Array.prototype.map.call(
                base.querySelectorAll('input[type="checkbox"][name="' + nome + '"]:checked'),
                function (input) { return String(input.value); }
            );
        });

        var campoId = base.querySelector('input[name="id_questao"]');
        var valorId = campoId ? String(campoId.value || '').trim() : '';
        filtros.id_questao = /^\d+$/.test(valorId) ? valorId : '';

        var campoTag = base.querySelector('select[name="tag"]');
        filtros.tag = campoTag ? String(campoTag.value || '').trim() : '';

        var campoTipo = base.querySelector('select[name="id_nivel"]');
        filtros.id_nivel = campoTipo ? String(campoTipo.value || '').trim() : '';

        var campoStatus = base.querySelector('select[name="status"]');
        filtros.status = campoStatus && campoStatus.value ? String(campoStatus.value) : 'todas';
        return filtros;
    }

    function descrever(root, filtros) {
        var base = obterCampos(root);
        var estado = filtros || ler(root);
        var chips = [];

        CAMPOS_MULTIPLOS.forEach(function (nome) {
            (estado[nome] || []).forEach(function (valor) {
                var input = checkboxPorValor(base, nome, valor);
                chips.push({
                    campo: nome,
                    valor: String(valor),
                    tipo: 'checkbox',
                    texto: input ? textoDoRotulo(input) : String(valor)
                });
            });
        });

        if (estado.id_questao) {
            chips.push({
                campo: 'id_questao',
                valor: String(estado.id_questao),
                tipo: 'input',
                texto: String(estado.id_questao)
            });
        }

        if (estado.tag) {
            chips.push({
                campo: 'tag',
                valor: String(estado.tag),
                tipo: 'input',
                texto: String(estado.tag)
            });
        }

        if (estado.status && estado.status !== 'todas') {
            chips.push({
                campo: 'status',
                valor: String(estado.status),
                tipo: 'select',
                texto: TEXTO_STATUS[estado.status] || String(estado.status)
            });
        }

        if (estado.id_nivel) {
            var selectNivel = base.querySelector('select[name="id_nivel"]');
            var opcao = null;
            if (selectNivel) {
                for (var i = 0; i < selectNivel.options.length; i += 1) {
                    if (selectNivel.options[i].value === String(estado.id_nivel)) {
                        opcao = selectNivel.options[i];
                        break;
                    }
                }
            }
            chips.push({
                campo: 'id_nivel',
                valor: String(estado.id_nivel),
                tipo: 'select',
                texto: opcao ? String(opcao.textContent || '').trim() : String(estado.id_nivel)
            });
        }

        return chips;
    }

    function limpar(root) {
        var base = obterCampos(root);
        Array.prototype.forEach.call(
            base.querySelectorAll('input[type="checkbox"]'),
            function (input) { input.checked = false; }
        );

        var campoId = base.querySelector('input[name="id_questao"]');
        if (campoId) campoId.value = '';

        var campoTag = base.querySelector('select[name="tag"]');
        if (campoTag) campoTag.value = '';

        var campoNivel = base.querySelector('select[name="id_nivel"]');
        if (campoNivel) campoNivel.value = '';

        var campoStatus = base.querySelector('select[name="status"]');
        if (campoStatus) campoStatus.value = 'todas';

        var containerAssuntos = encontrarAssunto(base);
        if (containerAssuntos) {
            containerAssuntos.textContent = '';
            containerAssuntos.appendChild(mensagemAguardando());
        }

        emitir(base);
    }

    function remover(root, chip) {
        if (!chip) return;
        var base = obterCampos(root);

        if (chip.tipo === 'checkbox') {
            var input = checkboxPorValor(base, chip.campo, chip.valor);
            if (input) {
                input.checked = false;
                if (chip.campo === 'id_topico') {
                    Array.prototype.forEach.call(
                        base.querySelectorAll(
                            '.check-filho[data-pai="' + String(chip.valor) + '"]'
                        ),
                        function (filho) { filho.checked = false; }
                    );
                }
                if (chip.campo === 'id_orgao') {
                    Array.prototype.forEach.call(
                        base.querySelectorAll(
                            '.check-cargo-filho[data-pai="' + String(chip.valor) + '"]'
                        ),
                        function (filho) { filho.checked = false; }
                    );
                }
            }
        } else if (chip.campo === 'status') {
            var status = base.querySelector('select[name="status"]');
            if (status) status.value = 'todas';
        } else if (chip.campo === 'id_nivel') {
            var nivel = base.querySelector('select[name="id_nivel"]');
            if (nivel) nivel.value = '';
        } else if (chip.campo === 'id_questao') {
            var campoId = base.querySelector('input[name="id_questao"]');
            if (campoId) campoId.value = '';
        } else if (chip.campo === 'tag') {
            var campoTag = base.querySelector('select[name="tag"]');
            if (campoTag) campoTag.value = '';
        }

        emitir(base);
    }

    global.FiltrosQuestoes = {
        init: init,
        initBusca: initBusca,
        initCascatas: initCascatas,
        ler: ler,
        descrever: descrever,
        limpar: limpar,
        remover: remover,
        ROTULOS: ROTULOS
    };
})(window);
