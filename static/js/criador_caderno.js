/**
 * criador_caderno.js
 * Criação de cadernos a partir dos filtros de questões (Meus Cadernos).
 *
 * O frontend envia apenas os filtros + nome/pasta/quantidade/ordem. A
 * contagem e a seleção das questões acontecem no backend, sempre reexecutando
 * a mesma consulta usada pela tela de Questões.
 */
(function () {
    'use strict';

    var modal = document.getElementById('modalGerarCaderno');
    if (!modal) return;

    var raizFiltros = modal.querySelector('[data-filtros-campos]');
    if (!raizFiltros || !window.FiltrosQuestoes) return;

    var LIMITE_PADRAO = 500;

    var estado = {
        total: null,
        limite: LIMITE_PADRAO,
        contando: false,
        gerando: false,
        criados: 0,
        seq: 0,
        timer: null
    };

    var el = {
        form: document.getElementById('formGerarCaderno'),
        nome: document.getElementById('gerar-nome-caderno'),
        pasta: document.getElementById('gerar-pasta-caderno'),
        quantidade: document.getElementById('gerar-quantidade'),
        ordem: document.getElementById('gerar-ordem'),
        botao: document.getElementById('btn-gerar-caderno'),
        chips: document.getElementById('caderno-chips'),
        chipsVazio: document.getElementById('caderno-chips-vazio'),
        filtrosCount: document.getElementById('caderno-filtros-count'),
        limpar: document.getElementById('caderno-limpar-filtros'),
        contador: document.getElementById('caderno-contador'),
        loading: document.getElementById('caderno-contador-loading'),
        resultado: document.getElementById('caderno-contador-resultado'),
        vazio: document.getElementById('caderno-contador-vazio'),
        total: document.getElementById('caderno-total'),
        qtdEfetiva: document.getElementById('caderno-qtd-efetiva')
    };

    var textoVazioOriginal = el.vazio ? el.vazio.innerHTML : '';
    var textoBotaoOriginal = el.botao ? el.botao.innerHTML : 'Gerar caderno';

    // ------------------------------------------------------------------
    // Workspace de filtros em abas (somente no modal de Meus Cadernos)
    //
    // O macro compartilhado continua sendo a fonte única da marcação. Aqui
    // apenas reorganizamos os grupos em uma navegação lateral larga, como na
    // tela de filtros de referência, para os textos não ficarem espremidos.
    // ------------------------------------------------------------------
    var ABAS_FILTROS = [
        {
            id: 'materias',
            titulo: 'Matéria e assunto',
            icone: 'bi-book',
            descricao: 'Marque as matérias e refine pelos assuntos disponíveis.',
            grupos: ['materias', 'assuntos']
        },
        {
            id: 'banca',
            titulo: 'Banca',
            icone: 'bi-building',
            descricao: 'Filtre pelas bancas organizadoras.',
            grupos: ['banca']
        },
        {
            id: 'orgao',
            titulo: 'Órgão e cargo',
            icone: 'bi-briefcase',
            descricao: 'Selecione órgãos e cargos específicos.',
            grupos: ['orgao']
        },
        {
            id: 'ano',
            titulo: 'Ano',
            icone: 'bi-calendar3',
            descricao: 'Escolha os anos das provas.',
            grupos: ['ano']
        },
        {
            id: 'id',
            titulo: 'ID da questão',
            icone: 'bi-hash',
            descricao: 'Busque uma questão específica pelo número.',
            grupos: ['id']
        },
        {
            id: 'tag',
            titulo: 'Tag da questão',
            icone: 'bi-tag',
            descricao: 'Filtre pela etiqueta cadastrada no painel administrativo.',
            grupos: ['tag']
        },
        {
            id: 'modalidade',
            titulo: 'Modalidade',
            icone: 'bi-ui-checks',
            descricao: 'Múltipla escolha, certo ou errado, ou ambos.',
            grupos: ['modalidade']
        },
        {
            id: 'status',
            titulo: 'Status',
            icone: 'bi-clock-history',
            descricao: 'Filtre pelo seu histórico de respostas.',
            grupos: ['status']
        },
        {
            id: 'escolaridade',
            titulo: 'Escolaridade',
            icone: 'bi-mortarboard',
            descricao: 'Filtre pelo nível de escolaridade.',
            grupos: ['escolaridade']
        }
    ];

    var CAMPO_ABA = {
        id_materia: 'materias',
        id_topico: 'materias',
        id_subtopico: 'materias',
        id_banca: 'banca',
        id_orgao: 'orgao',
        id_cargo: 'orgao',
        ano: 'ano',
        id_questao: 'id',
        tag: 'tag',
        tipo_questao: 'modalidade',
        status: 'status',
        id_nivel: 'escolaridade'
    };

    var navFiltros = null;
    var abasFiltros = {};
    var abaAtiva = ABAS_FILTROS[0].id;

    function ativarAbaFiltros(id, focar) {
        if (!abasFiltros[id]) return;
        abaAtiva = id;
        Object.keys(abasFiltros).forEach(function (chave) {
            var aba = abasFiltros[chave];
            var ativa = chave === id;
            aba.botao.classList.toggle('is-active', ativa);
            aba.botao.setAttribute('aria-selected', ativa ? 'true' : 'false');
            aba.botao.tabIndex = ativa ? 0 : -1;
            aba.painel.classList.toggle('is-active', ativa);
        });
        if (focar) abasFiltros[id].botao.focus();
    }

    function criarAbasFiltros() {
        var base = raizFiltros;
        var workspace = document.createElement('div');
        workspace.className = 'caderno-filtros-workspace';

        var nav = document.createElement('nav');
        nav.className = 'caderno-filtros-nav';
        nav.setAttribute('role', 'tablist');
        nav.setAttribute('aria-label', 'Categorias de filtros');

        var paineis = document.createElement('div');
        paineis.className = 'caderno-filtros-paineis';

        ABAS_FILTROS.forEach(function (aba) {
            var botao = document.createElement('button');
            botao.type = 'button';
            botao.id = 'aba-botao-' + aba.id;
            botao.className = 'caderno-filtros-tab';
            botao.setAttribute('role', 'tab');
            botao.setAttribute('aria-selected', aba.id === abaAtiva ? 'true' : 'false');
            botao.setAttribute('aria-controls', 'aba-painel-' + aba.id);
            botao.tabIndex = aba.id === abaAtiva ? 0 : -1;

            var icone = document.createElement('i');
            icone.className = 'bi ' + aba.icone;
            icone.setAttribute('aria-hidden', 'true');

            var rotulo = document.createElement('span');
            rotulo.className = 'caderno-filtros-tab-label';
            rotulo.textContent = aba.titulo;

            var badge = document.createElement('span');
            badge.className = 'caderno-filtros-tab-badge d-none';
            badge.textContent = '0';

            botao.appendChild(icone);
            botao.appendChild(rotulo);
            botao.appendChild(badge);
            botao.addEventListener('click', function () { ativarAbaFiltros(aba.id); });

            var painel = document.createElement('section');
            painel.className = 'caderno-filtros-painel' + (aba.id === abaAtiva ? ' is-active' : '');
            painel.id = 'aba-painel-' + aba.id;
            painel.setAttribute('role', 'tabpanel');
            painel.setAttribute('data-painel', aba.id);
            painel.setAttribute('aria-labelledby', 'aba-botao-' + aba.id);

            var cabecalho = document.createElement('div');
            cabecalho.className = 'caderno-filtros-painel-head';

            var titulo = document.createElement('h6');
            titulo.textContent = aba.titulo;
            var descricao = document.createElement('p');
            descricao.textContent = aba.descricao;
            cabecalho.appendChild(titulo);
            cabecalho.appendChild(descricao);
            painel.appendChild(cabecalho);

            var corpo = document.createElement('div');
            corpo.className = 'caderno-filtros-painel-corpo' +
                (aba.grupos.length > 1 ? ' caderno-filtros-painel-corpo--duplo' : '');

            aba.grupos.forEach(function (chaveGrupo) {
                var tituloGrupo = base.querySelector('h6[data-filtro-grupo="' + chaveGrupo + '"]');
                if (!tituloGrupo) return;
                var cardGrupo = tituloGrupo.nextElementSibling;

                var grupo = document.createElement('div');
                grupo.className = 'caderno-filtro-grupo';
                grupo.setAttribute('data-grupo', chaveGrupo);
                grupo.appendChild(tituloGrupo);
                if (cardGrupo) grupo.appendChild(cardGrupo);
                corpo.appendChild(grupo);
            });

            painel.appendChild(corpo);
            paineis.appendChild(painel);
            nav.appendChild(botao);

            abasFiltros[aba.id] = { botao: botao, painel: painel };
        });

        nav.addEventListener('keydown', function (evento) {
            var teclas = ['ArrowDown', 'ArrowRight', 'ArrowUp', 'ArrowLeft'];
            if (teclas.indexOf(evento.key) === -1) return;
            evento.preventDefault();
            var ordem = ABAS_FILTROS.map(function (aba) { return aba.id; });
            var indiceAtual = ordem.indexOf(abaAtiva);
            var passo = (evento.key === 'ArrowDown' || evento.key === 'ArrowRight') ? 1 : -1;
            var proximo = (indiceAtual + passo + ordem.length) % ordem.length;
            ativarAbaFiltros(ordem[proximo], true);
        });

        base.textContent = '';
        workspace.appendChild(nav);
        workspace.appendChild(paineis);
        base.appendChild(workspace);

        navFiltros = nav;
        ativarAbaFiltros(abaAtiva);
    }

    function atualizarBadgesFiltros(chips) {
        if (!navFiltros) return;
        var contagem = {};
        (chips || window.FiltrosQuestoes.descrever(raizFiltros)).forEach(function (chip) {
            var aba = CAMPO_ABA[chip.campo];
            if (!aba) return;
            contagem[aba] = (contagem[aba] || 0) + 1;
        });

        Object.keys(abasFiltros).forEach(function (id) {
            var badge = abasFiltros[id].botao.querySelector('.caderno-filtros-tab-badge');
            if (!badge) return;
            var total = contagem[id] || 0;
            badge.textContent = String(total);
            badge.classList.toggle('d-none', total === 0);
        });
    }

    function formatarNumero(valor) {
        try {
            return Number(valor).toLocaleString('pt-BR');
        } catch (e) {
            return String(valor);
        }
    }

    function filtrosAtuais() {
        return window.FiltrosQuestoes.ler(raizFiltros);
    }

    function nomeValido() {
        return Boolean(el.nome && String(el.nome.value || '').trim());
    }

    function quantidadeInformada() {
        if (!el.quantidade) return null;
        var bruto = String(el.quantidade.value || '').trim();
        if (bruto === '') return null;
        if (!/^\d+$/.test(bruto)) return NaN;
        return parseInt(bruto, 10);
    }

    function quantidadeValida() {
        var qtd = quantidadeInformada();
        if (qtd === null) return true;
        if (isNaN(qtd)) return false;
        return qtd >= 1 && qtd <= LIMITE_PADRAO;
    }

    function quantidadeEfetiva() {
        if (estado.total === null) return 0;
        var qtd = quantidadeInformada();
        var limite = estado.limite || LIMITE_PADRAO;
        if (qtd !== null && !isNaN(qtd)) {
            limite = Math.min(qtd, LIMITE_PADRAO);
        }
        return Math.min(estado.total, limite);
    }

    function mostrarContador(tipo) {
        if (!el.contador) return;
        el.contador.dataset.estado = tipo;
        [el.loading, el.resultado, el.vazio].forEach(function (bloco) {
            if (bloco) bloco.classList.add('d-none');
        });
        if (tipo === 'loading' && el.loading) el.loading.classList.remove('d-none');
        if (tipo === 'resultado' && el.resultado) el.resultado.classList.remove('d-none');
        if (tipo === 'vazio' && el.vazio) el.vazio.classList.remove('d-none');
    }

    function atualizarBotao() {
        if (!el.botao) return;
        var bloqueado = estado.gerando
            || estado.contando
            || estado.total === null
            || estado.total <= 0
            || !nomeValido()
            || !quantidadeValida();
        el.botao.disabled = bloqueado;
    }

    function renderizarResultado() {
        if (estado.total === null) return;

        if (estado.total <= 0) {
            if (el.vazio) el.vazio.innerHTML = textoVazioOriginal;
            mostrarContador('vazio');
        } else {
            if (el.total) el.total.textContent = formatarNumero(estado.total);
            if (el.qtdEfetiva) el.qtdEfetiva.textContent = formatarNumero(quantidadeEfetiva());
            mostrarContador('resultado');
        }
        atualizarBotao();
    }

    function criarChip(chip) {
        var botao = document.createElement('button');
        botao.type = 'button';
        botao.className = 'caderno-chip';
        botao.title = 'Remover filtro';

        var rotulo = document.createElement('span');
        var prefixo = window.FiltrosQuestoes.ROTULOS[chip.campo] || chip.campo;
        rotulo.textContent = prefixo + ': ' + chip.texto;

        var icone = document.createElement('i');
        icone.className = 'bi bi-x-lg';
        icone.setAttribute('aria-hidden', 'true');

        botao.appendChild(rotulo);
        botao.appendChild(icone);
        botao.addEventListener('click', function () {
            window.FiltrosQuestoes.remover(raizFiltros, chip);
        });
        return botao;
    }

    function atualizarChips() {
        if (!el.chips) return;
        var chips = window.FiltrosQuestoes.descrever(raizFiltros);

        el.chips.textContent = '';
        chips.forEach(function (chip) {
            el.chips.appendChild(criarChip(chip));
        });

        if (el.filtrosCount) el.filtrosCount.textContent = String(chips.length);
        if (el.chipsVazio) el.chipsVazio.classList.toggle('d-none', chips.length > 0);
        if (el.limpar) el.limpar.disabled = chips.length === 0;
        atualizarBadgesFiltros(chips);
    }

    function agendarContagem() {
        clearTimeout(estado.timer);
        estado.seq += 1;
        var seq = estado.seq;
        estado.total = null;
        estado.contando = true;
        mostrarContador('loading');
        atualizarBotao();

        estado.timer = setTimeout(function () {
            contar(seq);
        }, 400);
    }

    function contar(seq) {
        if (seq !== estado.seq) return;

        fetch('/api/cadernos/contar', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ filtros: filtrosAtuais() })
        })
            .then(function (res) {
                return res.json().catch(function () { return {}; }).then(function (data) {
                    if (!res.ok || !data.success) {
                        throw new Error(data.error || 'Não foi possível contar as questões agora.');
                    }
                    return data;
                });
            })
            .then(function (data) {
                if (seq !== estado.seq) return;
                estado.total = Number(data.total) || 0;
                estado.limite = Number(data.limite) || LIMITE_PADRAO;
                renderizarResultado();
            })
            .catch(function (erro) {
                if (seq !== estado.seq) return;
                estado.total = null;
                if (el.vazio) {
                    el.vazio.innerHTML =
                        '<i class="bi bi-exclamation-triangle me-1"></i> ' +
                        'Não foi possível contar as questões agora. Tente novamente.';
                }
                mostrarContador('vazio');
                if (window.console && console.error) console.error(erro);
            })
            .then(function () {
                if (seq !== estado.seq) return;
                estado.contando = false;
                atualizarBotao();
            });
    }

    function mensagemErro(titulo, texto) {
        if (window.Swal) {
            return Swal.fire({
                icon: 'warning',
                title: titulo,
                text: texto,
                confirmButtonText: 'Entendido'
            });
        }
        window.alert(texto);
        return Promise.resolve();
    }

    function finalizarGeracao() {
        estado.gerando = false;
        if (el.botao) {
            el.botao.innerHTML = textoBotaoOriginal;
        }
        atualizarBotao();
    }

    window.gerarCadernoPorFiltros = function (botao) {
        if (estado.gerando) return;

        var nome = el.nome ? String(el.nome.value || '').trim() : '';
        if (!nome) {
            mensagemErro('Nome obrigatório', 'Dê um nome ao caderno antes de gerar.');
            if (el.nome) el.nome.focus();
            return;
        }

        if (!quantidadeValida()) {
            mensagemErro(
                'Quantidade inválida',
                'Informe uma quantidade entre 1 e ' + LIMITE_PADRAO + ', ou deixe em branco para todas.'
            );
            if (el.quantidade) el.quantidade.focus();
            return;
        }

        if (estado.total === null || estado.total <= 0) {
            mensagemErro(
                'Nenhuma questão',
                'Nenhuma questão foi encontrada com os filtros atuais.'
            );
            return;
        }

        var quantidade = quantidadeInformada();
        var corpo = {
            nome: nome,
            id_pasta: el.pasta && el.pasta.value ? el.pasta.value : null,
            quantidade: quantidade === null ? null : quantidade,
            ordem: el.ordem ? el.ordem.value : 'padrao',
            filtros: filtrosAtuais()
        };

        estado.gerando = true;
        if (botao) {
            botao.disabled = true;
            botao.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Gerando...';
        }

        fetch('/api/cadernos/gerar', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(corpo)
        })
            .then(function (res) {
                return res.json().catch(function () { return {}; }).then(function (data) {
                    if (!res.ok || !data.success) {
                        throw new Error(data.error || 'Não foi possível gerar o caderno agora.');
                    }
                    return data;
                });
            })
            .then(function (data) {
                estado.criados += 1;
                var total = Number(data.total_questoes) || 0;
                var nomeCriado = (data.caderno && data.caderno.nome_caderno) || nome;
                var mensagem = 'O caderno "' + nomeCriado + '" recebeu ' +
                    formatarNumero(total) + ' questões.';

                if (!window.Swal) {
                    window.alert(mensagem);
                    return;
                }

                // Toast não bloqueante: o modal permanece aberto com os
                // filtros, a pasta e a quantidade para o próximo caderno.
                var escuro = document.documentElement.getAttribute('data-bs-theme') === 'dark';
                Swal.fire({
                    toast: true,
                    position: 'top-end',
                    icon: 'success',
                    title: mensagem,
                    timer: 2600,
                    timerProgressBar: true,
                    showConfirmButton: false,
                    background: escuro ? '#1e1e2d' : '#fff',
                    color: escuro ? '#f8f9fa' : '#212529'
                });
            })
            .catch(function (erro) {
                if (window.console && console.error) console.error(erro);
                mensagemErro('Não foi possível gerar', erro.message || 'Erro de conexão. Tente novamente.');
            })
            .then(finalizarGeracao);
    };

    // Eventos de filtros (chips + contagem em tempo real)
    raizFiltros.addEventListener('filtros:alterados', function () {
        atualizarChips();
        agendarContagem();
    });

    if (el.limpar) {
        el.limpar.addEventListener('click', function () {
            window.FiltrosQuestoes.limpar(raizFiltros);
        });
    }

    if (el.quantidade) {
        el.quantidade.addEventListener('input', function () {
            if (estado.total !== null && estado.total > 0) {
                if (el.qtdEfetiva) {
                    el.qtdEfetiva.textContent = formatarNumero(quantidadeEfetiva());
                }
            }
            atualizarBotao();
        });
    }

    if (el.nome) {
        el.nome.addEventListener('input', atualizarBotao);
    }

    if (el.form) {
        el.form.addEventListener('submit', function (evento) {
            evento.preventDefault();
            if (el.botao && !el.botao.disabled) {
                window.gerarCadernoPorFiltros(el.botao);
            }
        });
    }

    modal.addEventListener('show.bs.modal', function () {
        atualizarChips();
        agendarContagem();
    });

    // A lista de cadernos só é atualizada quando o usuário fecha o modal;
    // durante a sessão, os filtros permanecem intactos para criar em série.
    modal.addEventListener('hidden.bs.modal', function () {
        if (estado.criados > 0) {
            window.location.reload();
        }
    });

    // Estado inicial (modal fechado): chips coerentes e botão bloqueado.
    criarAbasFiltros();
    window.FiltrosQuestoes.init(raizFiltros);
    atualizarChips();
    atualizarBotao();
})();
