/**
 * caderno_estatisticas.js
 * Gráficos e alternâncias da página de estatísticas de um caderno.
 *
 * Estado de UI:
 *   baseAcerto: "respondidas" | "total"
 *   granularidade: "topico" | "subtopico"
 *
 * Os números vêm agregados do backend (estatisticas_caderno.py); este arquivo
 * só escolhe a base/granularidade, desenha os gráficos Chart.js e mantém os
 * textos/ARIA sincronizados.
 */
(function () {
    'use strict';

    function iniciar() {
        var container = document.getElementById('cadernoStatsConfig');
        if (!container) return;

        var estatisticas;
        try {
            estatisticas = JSON.parse(container.dataset.estatisticas || '{}');
        } catch (erro) {
            return;
        }

        if (!estatisticas || !estatisticas.total_questoes) return;

        var estado = {
            baseAcerto: 'respondidas',
            granularidade: 'topico',
            graficos: {}
        };

        var reduzirMovimento = typeof window.matchMedia === 'function'
            && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

        function cssVar(nome, fallback) {
            var valor = getComputedStyle(document.documentElement)
                .getPropertyValue(nome)
                .trim();
            return valor || fallback;
        }

        function temaAtual() {
            var escuro = document.documentElement.getAttribute('data-bs-theme') === 'dark';
            return {
                escuro: escuro,
                texto: cssVar('--texto-secundario', escuro ? '#94a3b8' : '#5f6661'),
                titulo: cssVar('--texto-principal', escuro ? '#e2e8f0' : '#262b27'),
                grade: escuro ? 'rgba(255, 255, 255, 0.08)' : 'rgba(38, 43, 39, 0.08)',
                fundo: cssVar('--card-bg', escuro ? '#10131b' : '#ffffff'),
                fundoElevado: cssVar('--card-bg-elevated', escuro ? '#141822' : '#faf8f5'),
                trilha: cssVar('--ring-track', escuro ? 'rgba(255,255,255,.1)' : '#efece4'),
                primaria: cssVar('--primary-color', escuro ? '#5e6ad2' : '#3d5a80'),
                sucesso: cssVar('--success-color', escuro ? '#34d399' : '#2d6a4f'),
                alerta: cssVar('--warning-color', escuro ? '#fbbf24' : '#b45309'),
                perigo: escuro ? '#f87171' : '#b02a37',
                tooltipFundo: escuro ? '#161b22' : '#ffffff',
                tooltipTitulo: escuro ? '#ffffff' : '#1f2937',
                tooltipTexto: escuro ? '#8b949e' : '#6b7280',
                tooltipBorda: escuro ? 'rgba(255,255,255,0.12)' : 'rgba(0,0,0,0.1)'
            };
        }

        function paleta(tema) {
            return tema.escuro
                ? ['#818cf8', '#38bdf8', '#34d399', '#fbbf24', '#f87171',
                    '#c084fc', '#60a5fa', '#fb923c', '#4ade80', '#facc15']
                : ['#3d5a80', '#5a7ba6', '#2d6a4f', '#b45309', '#9b2226',
                    '#6d597a', '#457b9d', '#8a5a44', '#4a7c59', '#7c6a0a'];
        }

        function formatarPercentual(valor) {
            if (valor === null || valor === undefined || Number.isNaN(Number(valor))) {
                return '—';
            }
            var numero = Number(valor);
            if (Number.isInteger(numero)) return numero + '%';
            return numero.toFixed(1).replace('.', ',') + '%';
        }

        function formatarTempo(ms) {
            if (ms === null || ms === undefined || Number.isNaN(Number(ms)) || Number(ms) <= 0) {
                return '—';
            }
            var segundos = Math.max(1, Math.round(Number(ms) / 1000));
            if (segundos < 60) return segundos + ' s';
            var minutos = Math.floor(segundos / 60);
            var resto = segundos % 60;
            if (minutos < 60) {
                return minutos + ' min ' + String(resto).padStart(2, '0') + ' s';
            }
            var horas = Math.floor(minutos / 60);
            minutos = minutos % 60;
            return horas + ' h ' + String(minutos).padStart(2, '0') + ' min';
        }

        function truncar(texto, limite) {
            var valor = String(texto || '');
            return valor.length > limite ? valor.slice(0, limite - 1) + '…' : valor;
        }

        function corPorPercentual(valor, tema) {
            if (valor === null || valor === undefined || Number.isNaN(Number(valor))) {
                return tema.trilha;
            }
            var numero = Number(valor);
            if (numero < 60) return tema.perigo;
            if (numero < 80) return tema.alerta;
            return tema.sucesso;
        }

        function destruir(nome) {
            if (estado.graficos[nome]) {
                estado.graficos[nome].destroy();
                delete estado.graficos[nome];
            }
        }

        function opcoesTooltip(tema) {
            return {
                backgroundColor: tema.tooltipFundo,
                titleColor: tema.tooltipTitulo,
                bodyColor: tema.tooltipTexto,
                borderColor: tema.tooltipBorda,
                borderWidth: 1,
                padding: 10,
                displayColors: false
            };
        }

        function opcoesAnimacao() {
            return reduzirMovimento ? false : { duration: 450 };
        }

        function atualizarCopyAcerto(tema) {
            var acertos = Number(estatisticas.acertos) || 0;
            var respondidas = Number(estatisticas.respondidas) || 0;
            var total = Number(estatisticas.total_questoes) || 0;
            var baseTotal = estado.baseAcerto === 'total';
            var denominador = baseTotal ? total : respondidas;
            var percentual = denominador ? (acertos / denominador) * 100 : null;

            var valor = document.getElementById('acertoValor');
            var base = document.getElementById('acertoBase');
            var resumo = document.getElementById('acertoResumo');
            var barraLabel = document.getElementById('acertoBarraLabel');
            var barraValor = document.getElementById('acertoBarraValor');
            var barra = document.getElementById('acertoBarra');
            var dica = document.getElementById('acertoDica');
            var progresso = barra ? barra.parentElement : null;

            if (valor) valor.textContent = formatarPercentual(percentual);
            if (base) base.textContent = baseTotal ? 'no total do caderno' : 'nas respondidas';
            if (barraLabel) {
                barraLabel.textContent = baseTotal
                    ? 'Acerto no total do caderno'
                    : 'Acerto nas respondidas';
            }
            if (barraValor) barraValor.textContent = formatarPercentual(percentual);

            if (resumo) {
                if (baseTotal) {
                    resumo.textContent = acertos + ' acertos em ' + total
                        + ' questões do caderno (' + (total - respondidas)
                        + ' ainda não respondidas).';
                } else if (respondidas) {
                    resumo.textContent = acertos + ' acertos em ' + respondidas
                        + ' questões respondidas (' + (respondidas - acertos)
                        + ' erros).';
                } else {
                    resumo.textContent = 'Nenhuma questão respondida ainda.';
                }
            }

            if (dica) {
                dica.textContent = baseTotal
                    ? 'O acerto no total divide os acertos por todas as questões do caderno, inclusive as não respondidas.'
                    : 'O acerto nas respondidas considera apenas as questões já respondidas.';
            }

            if (barra) {
                barra.style.setProperty('--bar-width', (percentual || 0) + '%');
                barra.classList.remove('is-low', 'is-mid', 'is-high');
                if (percentual !== null) {
                    if (percentual < 60) barra.classList.add('is-low');
                    else if (percentual < 80) barra.classList.add('is-mid');
                    else barra.classList.add('is-high');
                }
            }

            if (progresso) {
                progresso.setAttribute('aria-valuenow', String(Math.round(percentual || 0)));
            }

            var baseLabels = document.querySelectorAll('.js-base-acerto-label');
            Array.prototype.forEach.call(baseLabels, function (elemento) {
                elemento.textContent = baseTotal ? 'total do caderno' : 'respondidas';
            });

            return {
                acertos: acertos,
                denominador: denominador,
                percentual: percentual
            };
        }

        function renderizarAcerto() {
            var tema = temaAtual();
            var resumo = atualizarCopyAcerto(tema);
            var canvas = document.getElementById('graficoAcerto');
            if (!canvas || typeof window.Chart === 'undefined') return;

            destruir('acerto');

            var baseTotal = estado.baseAcerto === 'total';
            var restante = Math.max(0, resumo.denominador - resumo.acertos);
            var cor = corPorPercentual(resumo.percentual, tema);
            var corRestante = baseTotal ? tema.trilha : tema.perigo;
            var semAmostra = !resumo.denominador;

            estado.graficos.acerto = new window.Chart(canvas.getContext('2d'), {
                type: 'doughnut',
                data: {
                    labels: semAmostra
                        ? ['Sem questões respondidas']
                        : ['Acertos', baseTotal ? 'Não acertadas' : 'Erros'],
                    datasets: [{
                        data: semAmostra
                            ? [1]
                            : [resumo.acertos, restante],
                        backgroundColor: semAmostra
                            ? [tema.trilha]
                            : [cor, corRestante],
                        borderWidth: 0,
                        hoverOffset: semAmostra ? 0 : 4
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    cutout: '76%',
                    animation: opcoesAnimacao(),
                    plugins: {
                        legend: { display: false },
                        tooltip: Object.assign(opcoesTooltip(tema), {
                            callbacks: {
                                label: function (contexto) {
                                    if (semAmostra) return ' Nenhuma questão respondida ainda';
                                    return ' ' + contexto.label + ': ' + contexto.raw
                                        + (contexto.raw === 1 ? ' questão' : ' questões');
                                }
                            }
                        })
                    }
                }
            });
        }

        function renderizarCobertura() {
            var canvas = document.getElementById('graficoCobertura');
            if (!canvas || typeof window.Chart === 'undefined') return;

            var tema = temaAtual();
            destruir('cobertura');

            var respondidas = Number(estatisticas.respondidas) || 0;
            var naoRespondidas = Number(estatisticas.nao_respondidas) || 0;

            estado.graficos.cobertura = new window.Chart(canvas.getContext('2d'), {
                type: 'doughnut',
                data: {
                    labels: ['Respondidas', 'Não respondidas'],
                    datasets: [{
                        data: [respondidas, naoRespondidas],
                        backgroundColor: [tema.primaria, tema.trilha],
                        borderWidth: 0,
                        hoverOffset: 4
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    cutout: '78%',
                    animation: opcoesAnimacao(),
                    plugins: {
                        legend: { display: false },
                        tooltip: Object.assign(opcoesTooltip(tema), {
                            callbacks: {
                                label: function (contexto) {
                                    return ' ' + contexto.label + ': ' + contexto.raw
                                        + (contexto.raw === 1 ? ' questão' : ' questões');
                                }
                            }
                        })
                    }
                }
            });
        }

        function subtopicosPlanos() {
            var lista = [];
            (estatisticas.topicos || []).forEach(function (topico) {
                (topico.subtopicos || []).forEach(function (subtopico) {
                    lista.push(Object.assign({}, subtopico, {
                        contexto: topico.nome,
                        nomeTopico: topico.nome
                    }));
                });
            });
            return lista;
        }

        function gruposAtuais() {
            return estado.granularidade === 'subtopico'
                ? subtopicosPlanos()
                : (estatisticas.topicos || []);
        }

        function valorAcerto(grupo) {
            return estado.baseAcerto === 'total'
                ? grupo.percentual_total
                : grupo.percentual_respondidas;
        }

        function renderizarGrupoAcerto() {
            var canvas = document.getElementById('graficoGrupoAcerto');
            var wrap = document.getElementById('grupoAcertoWrap');
            if (!canvas || typeof window.Chart === 'undefined') return;

            var tema = temaAtual();
            var grupos = gruposAtuais();
            destruir('grupoAcerto');

            if (wrap) {
                wrap.style.height = Math.max(260, grupos.length * 38 + 44) + 'px';
            }

            var rotulos = grupos.map(function (grupo) {
                return truncar(grupo.nome, estado.granularidade === 'subtopico' ? 26 : 32);
            });
            var valores = grupos.map(function (grupo) {
                var valor = valorAcerto(grupo);
                return valor === null || valor === undefined ? 0 : Number(valor);
            });
            var cores = grupos.map(function (grupo, indice) {
                var valor = valorAcerto(grupo);
                if (valor === null || valor === undefined) {
                    return tema.trilha;
                }
                return corPorPercentual(valor, tema);
            });

            estado.graficos.grupoAcerto = new window.Chart(canvas.getContext('2d'), {
                type: 'bar',
                data: {
                    labels: rotulos,
                    datasets: [{
                        label: 'Acerto',
                        data: valores,
                        backgroundColor: cores,
                        borderRadius: 4,
                        borderSkipped: false
                    }]
                },
                options: {
                    indexAxis: 'y',
                    responsive: true,
                    maintainAspectRatio: false,
                    animation: opcoesAnimacao(),
                    layout: { padding: { left: 8 } },
                    plugins: {
                        legend: { display: false },
                        tooltip: Object.assign(opcoesTooltip(tema), {
                            callbacks: {
                                title: function (itens) {
                                    if (!itens.length) return '';
                                    var grupo = grupos[itens[0].dataIndex];
                                    return grupo.contexto
                                        ? grupo.contexto + ' › ' + grupo.nome
                                        : grupo.nome;
                                },
                                label: function (contexto) {
                                    var grupo = grupos[contexto.dataIndex];
                                    var denominador = estado.baseAcerto === 'total'
                                        ? grupo.total
                                        : grupo.respondidas;
                                    var valor = valorAcerto(grupo);
                                    if (!denominador || valor === null || valor === undefined) {
                                        return ' Sem questões respondidas';
                                    }
                                    return ' ' + grupo.acertos + ' de ' + denominador
                                        + ' (' + formatarPercentual(valor) + ')';
                                },
                                afterLabel: function (contexto) {
                                    var grupo = grupos[contexto.dataIndex];
                                    return ' Tempo médio: ' + formatarTempo(grupo.tempo_medio_ms);
                                }
                            }
                        })
                    },
                    scales: {
                        x: {
                            beginAtZero: true,
                            max: 100,
                            grid: { color: tema.grade },
                            ticks: {
                                color: tema.texto,
                                font: { family: 'Inter, sans-serif', size: 10 },
                                callback: function (valor) { return valor + '%'; }
                            }
                        },
                        y: {
                            grid: { display: false },
                            ticks: {
                                color: tema.texto,
                                font: { family: 'Inter, sans-serif', size: 10 },
                                autoSkip: false
                            }
                        }
                    }
                }
            });
        }

        function renderizarGrupoRelevancia() {
            var canvas = document.getElementById('graficoGrupoRelevancia');
            var wrap = document.getElementById('grupoRelevanciaWrap');
            if (!canvas || typeof window.Chart === 'undefined') return;

            var tema = temaAtual();
            var grupos = gruposAtuais();
            var cores = paleta(tema);
            destruir('grupoRelevancia');

            if (wrap) {
                wrap.style.height = Math.max(260, grupos.length * 38 + 44) + 'px';
            }

            var rotulos = grupos.map(function (grupo) {
                return truncar(grupo.nome, estado.granularidade === 'subtopico' ? 26 : 32);
            });
            var valores = grupos.map(function (grupo) {
                return grupo.relevancia === null || grupo.relevancia === undefined
                    ? 0
                    : Number(grupo.relevancia);
            });

            estado.graficos.grupoRelevancia = new window.Chart(canvas.getContext('2d'), {
                type: 'bar',
                data: {
                    labels: rotulos,
                    datasets: [{
                        label: 'Relevância',
                        data: valores,
                        backgroundColor: grupos.map(function (grupo, indice) {
                            return cores[indice % cores.length];
                        }),
                        borderRadius: 4,
                        borderSkipped: false
                    }]
                },
                options: {
                    indexAxis: 'y',
                    responsive: true,
                    maintainAspectRatio: false,
                    animation: opcoesAnimacao(),
                    layout: { padding: { left: 8 } },
                    plugins: {
                        legend: { display: false },
                        tooltip: Object.assign(opcoesTooltip(tema), {
                            callbacks: {
                                title: function (itens) {
                                    if (!itens.length) return '';
                                    var grupo = grupos[itens[0].dataIndex];
                                    return grupo.contexto
                                        ? grupo.contexto + ' › ' + grupo.nome
                                        : grupo.nome;
                                },
                                label: function (contexto) {
                                    var grupo = grupos[contexto.dataIndex];
                                    return ' ' + grupo.total + ' de '
                                        + estatisticas.total_questoes + ' questões ('
                                        + formatarPercentual(grupo.relevancia) + ')';
                                },
                                afterLabel: function (contexto) {
                                    var grupo = grupos[contexto.dataIndex];
                                    return ' Acerto nas respondidas: '
                                        + grupo.percentual_respondidas_label
                                        + ' | no total: ' + grupo.percentual_total_label;
                                }
                            }
                        })
                    },
                    scales: {
                        x: {
                            beginAtZero: true,
                            max: 100,
                            grid: { color: tema.grade },
                            ticks: {
                                color: tema.texto,
                                font: { family: 'Inter, sans-serif', size: 10 },
                                callback: function (valor) { return valor + '%'; }
                            }
                        },
                        y: {
                            grid: { display: false },
                            ticks: {
                                color: tema.texto,
                                font: { family: 'Inter, sans-serif', size: 10 },
                                autoSkip: false
                            }
                        }
                    }
                }
            });
        }

        function renderizarGrupos() {
            renderizarGrupoAcerto();
            renderizarGrupoRelevancia();
        }

        function renderizarTudo() {
            renderizarAcerto();
            renderizarCobertura();
            renderizarGrupos();
        }

        function configurarSegmentos(seletor, atributo, aoSelecionar) {
            var botoes = document.querySelectorAll(seletor);
            Array.prototype.forEach.call(botoes, function (botao) {
                botao.addEventListener('click', function () {
                    var valor = botao.getAttribute(atributo);
                    if (!valor) return;

                    Array.prototype.forEach.call(botoes, function (outro) {
                        var ativo = outro === botao;
                        outro.classList.toggle('is-active', ativo);
                        outro.setAttribute('aria-pressed', ativo ? 'true' : 'false');
                    });

                    aoSelecionar(valor);
                });
            });
        }

        configurarSegmentos('[data-base-acerto]', 'data-base-acerto', function (valor) {
            estado.baseAcerto = valor === 'total' ? 'total' : 'respondidas';
            renderizarAcerto();
            renderizarGrupoAcerto();
        });

        configurarSegmentos('[data-granularidade]', 'data-granularidade', function (valor) {
            estado.granularidade = valor === 'subtopico' ? 'subtopico' : 'topico';
            var listaTopicos = document.getElementById('statsListaTopicos');
            var listaSubtopicos = document.getElementById('statsListaSubtopicos');
            if (listaTopicos) listaTopicos.classList.toggle('d-none', estado.granularidade !== 'topico');
            if (listaSubtopicos) listaSubtopicos.classList.toggle('d-none', estado.granularidade !== 'subtopico');
            renderizarGrupos();
        });

        window.addEventListener('themeChanged', renderizarTudo);

        renderizarTudo();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', iniciar);
    } else {
        iniciar();
    }
})();
