/**
 * caderno_timer.js
 * Cronômetro da sessão de estudo dentro de um caderno.
 *
 * O contador começa em 00:00:00 ao abrir o caderno e mede o tempo real
 * decorrido (não apenas os ticks do intervalo), então continua preciso mesmo
 * com a aba em segundo plano. O botão alterna entre pausar e retomar.
 *
 * O estado é guardado em `sessionStorage` por caderno para sobreviver à
 * paginação e a recarregamentos na mesma aba; fechar a aba encerra a sessão.
 *
 * API (window.CadernoTimer), usada futuramente para registrar o tempo das
 * respostas:
 *   pause()                    -> pausa o cronômetro
 *   resume()                   -> retoma do ponto em que parou
 *   toggle()                   -> alterna pausado/em andamento
 *   isRunning()                -> true quando está contando
 *   getElapsedSeconds()        -> segundos decorridos (número decimal)
 *   getQuestionElapsedMs(id)   -> ms em que a questão esteve visível
 *   stopQuestion(id)           -> congela o tempo da questão respondida
 */
(function (global) {
    'use strict';

    var raiz = document.getElementById('cadernoTimer');
    if (!raiz) return;

    var display = document.getElementById('cadernoTimerDisplay');
    var botao = document.getElementById('cadernoTimerToggle');
    if (!display || !botao) return;

    var TICK_MS = 250;
    var TTL_MS = 6 * 60 * 60 * 1000;
    var idCaderno = raiz.getAttribute('data-caderno-id') || 'sem-id';
    var chaveEstado = 'gabaritei.cadernoTimer.' + idCaderno;
    var rodando = true;
    var acumuladoMs = 0;
    var iniciadoEm = Date.now();
    var intervalo = null;
    var temposQuestoes = {};
    var observerQuestoes = null;
    var PREFIXO_QUESTAO = 'questao-';

    function lerEstado() {
        try {
            if (!global.sessionStorage) return null;
            var bruto = global.sessionStorage.getItem(chaveEstado);
            if (!bruto) return null;

            var estado = JSON.parse(bruto);
            if (!estado || typeof estado.acumuladoMs !== 'number' || estado.acumuladoMs < 0) {
                return null;
            }
            if (typeof estado.salvoEm !== 'number' || Date.now() - estado.salvoEm > TTL_MS) {
                global.sessionStorage.removeItem(chaveEstado);
                return null;
            }
            return estado;
        } catch (e) {
            return null;
        }
    }

    function salvarEstado() {
        try {
            if (!global.sessionStorage) return;
            global.sessionStorage.setItem(chaveEstado, JSON.stringify({
                acumuladoMs: decorridoMs(),
                rodando: rodando,
                salvoEm: Date.now()
            }));
        } catch (e) {
            // Storage bloqueado/cheio: mantém apenas a sessão em memória.
        }
    }

    function doisDigitos(valor) {
        return String(valor).padStart(2, '0');
    }

    function formatar(ms) {
        var totalSegundos = Math.max(0, Math.floor(ms / 1000));
        var horas = Math.floor(totalSegundos / 3600);
        var minutos = Math.floor((totalSegundos % 3600) / 60);
        var segundos = totalSegundos % 60;
        return doisDigitos(horas) + ':' + doisDigitos(minutos) + ':' + doisDigitos(segundos);
    }

    function decorridoMs() {
        return acumuladoMs + (rodando ? Date.now() - iniciadoEm : 0);
    }

    function idDaQuestao(elemento) {
        if (!elemento || typeof elemento.id !== 'string') return null;
        if (elemento.id.indexOf(PREFIXO_QUESTAO) !== 0) return null;
        var id = elemento.id.slice(PREFIXO_QUESTAO.length);
        return id || null;
    }

    function iniciarTempoQuestao(id) {
        if (!id) return;
        var registro = temposQuestoes[id];
        if (!registro) {
            registro = { acumuladoMs: 0, visivelDesde: null, parado: false };
            temposQuestoes[id] = registro;
        }
        // Depois de responder, o tempo da questão está encerrado. Voltar a
        // vê-la na tela (ou a resposta re-renderizada) não pode reabrir a
        // medição.
        if (registro.parado) return;
        if (registro.visivelDesde === null) {
            registro.visivelDesde = decorridoMs();
        }
    }

    function pausarTempoQuestao(id) {
        var registro = temposQuestoes[id];
        if (!registro || registro.visivelDesde === null) return;
        registro.acumuladoMs += Math.max(0, decorridoMs() - registro.visivelDesde);
        registro.visivelDesde = null;
    }

    function encerrarTempoQuestao(id) {
        var registro = temposQuestoes[id];
        if (!registro) {
            temposQuestoes[id] = { acumuladoMs: 0, visivelDesde: null, parado: true };
            return;
        }
        pausarTempoQuestao(id);
        registro.parado = true;
    }

    function tempoQuestaoMs(id) {
        var registro = temposQuestoes[id];
        if (!registro) return 0;
        var total = registro.acumuladoMs;
        if (registro.visivelDesde !== null) {
            total += Math.max(0, decorridoMs() - registro.visivelDesde);
        }
        return Math.max(0, Math.round(total));
    }

    function registrarTempoQuestoes() {
        var cartoes = document.querySelectorAll('[id^="' + PREFIXO_QUESTAO + '"]');
        if (!cartoes.length) return;

        if (typeof global.IntersectionObserver !== 'function') {
            // Fallback (navegadores antigos/testes): considera as questões da
            // página visíveis desde a abertura. O tempo ainda respeita pausas
            // do cronômetro porque usa decorridoMs() como relógio.
            Array.prototype.forEach.call(cartoes, function (cartao) {
                var id = idDaQuestao(cartao);
                if (id) iniciarTempoQuestao(id);
            });
            return;
        }

        observerQuestoes = new global.IntersectionObserver(function (entradas) {
            entradas.forEach(function (entrada) {
                var id = idDaQuestao(entrada.target);
                if (!id) return;
                if (entrada.isIntersecting) {
                    iniciarTempoQuestao(id);
                } else {
                    pausarTempoQuestao(id);
                }
            });
        }, { threshold: 0 });

        Array.prototype.forEach.call(cartoes, function (cartao) {
            var id = idDaQuestao(cartao);
            if (!id) return;
            if (!temposQuestoes[id]) {
                temposQuestoes[id] = { acumuladoMs: 0, visivelDesde: null, parado: false };
            }
            observerQuestoes.observe(cartao);
        });
    }

    function renderizar() {
        display.textContent = formatar(decorridoMs());
    }

    function iniciarIntervalo() {
        if (intervalo !== null) return;
        intervalo = global.setInterval(renderizar, TICK_MS);
    }

    function pararIntervalo() {
        if (intervalo === null) return;
        global.clearInterval(intervalo);
        intervalo = null;
    }

    function atualizarBotoes() {
        raiz.classList.toggle('is-paused', !rodando);
        botao.setAttribute('aria-pressed', rodando ? 'false' : 'true');
        botao.setAttribute('aria-label', rodando ? 'Pausar cronômetro' : 'Retomar cronômetro');
        botao.setAttribute('title', rodando ? 'Pausar cronômetro' : 'Retomar cronômetro');
        botao.innerHTML = '<i class="bi ' + (rodando ? 'bi-pause-fill' : 'bi-play-fill') + '" aria-hidden="true"></i>';
    }

    function pausar() {
        if (!rodando) return;
        acumuladoMs += Date.now() - iniciadoEm;
        rodando = false;
        pararIntervalo();
        atualizarBotoes();
        renderizar();
        salvarEstado();
    }

    function retomar() {
        if (rodando) return;
        iniciadoEm = Date.now();
        rodando = true;
        iniciarIntervalo();
        atualizarBotoes();
        renderizar();
        salvarEstado();
    }

    function alternar() {
        if (rodando) {
            pausar();
        } else {
            retomar();
        }
    }

    botao.addEventListener('click', alternar);

    // Ao voltar para a aba (ou restaurar do bfcache), o próximo tick corrige
    // o mostrador imediatamente em vez de esperar o intervalo.
    document.addEventListener('visibilitychange', function () {
        if (document.hidden) {
            salvarEstado();
        } else {
            renderizar();
        }
    });
    global.addEventListener('pagehide', salvarEstado);
    global.addEventListener('pageshow', renderizar);

    var estadoSalvo = lerEstado();
    if (estadoSalvo) {
        acumuladoMs = estadoSalvo.acumuladoMs;
        rodando = estadoSalvo.rodando !== false;
    }
    iniciadoEm = Date.now();

    atualizarBotoes();
    renderizar();
    registrarTempoQuestoes();
    if (rodando) iniciarIntervalo();

    global.CadernoTimer = {
        pause: pausar,
        resume: retomar,
        toggle: alternar,
        isRunning: function () { return rodando; },
        getElapsedSeconds: function () { return decorridoMs() / 1000; },
        getQuestionElapsedMs: function (id) {
            return tempoQuestaoMs(String(id));
        },
        stopQuestion: function (id) {
            encerrarTempoQuestao(String(id));
        }
    };
})(window);
