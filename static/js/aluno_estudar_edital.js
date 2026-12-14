/**
 * Sessão de estudo do Edital em Questões v2.
 *
 * A fila da sessão é montada no servidor. Este arquivo só cuida do contrato de
 * resposta: envia a letra marcada, recebe o gabarito da RPC transacional,
 * pinta as alternativas e aponta para a próxima questão.
 */

document.addEventListener("DOMContentLoaded", function () {
    const formQuestao = document.getElementById('formQuestao');
    if (!formQuestao) return;

    const idEdital = formQuestao.dataset.idEdital;
    const csrfToken = formQuestao.dataset.csrfToken;
    const posicao = formQuestao.dataset.posicao;
    const proximaUrlInicial = formQuestao.dataset.proximaUrl || '';
    const btnResponder = document.getElementById('btnResponder');
    const btnProxima = document.getElementById('btnProximaQuestao');
    const rotuloOriginal = btnResponder ? btnResponder.innerHTML : '';
    const inicio = (window.performance && performance.now) ? performance.now() : Date.now();
    let requestId = null;
    let respondendo = false;

    function novoRequestId() {
        if (window.crypto && typeof crypto.randomUUID === 'function') {
            return crypto.randomUUID();
        }
        return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function (c) {
            const r = Math.random() * 16 | 0;
            const v = c === 'x' ? r : (r & 0x3 | 0x8);
            return v.toString(16);
        });
    }

    function restaurarBotao(mensagem) {
        if (!btnResponder) return;
        btnResponder.disabled = false;
        btnResponder.innerHTML = rotuloOriginal;
        respondendo = false;
        if (mensagem) alert(mensagem);
    }

    function mostrarFeedback(res, radio) {
        document.querySelectorAll('.item-alternativa').forEach(function (container) {
            const input = container.querySelector('input');
            if (!input) return;
            input.disabled = true;
            if (input.value === res.letra_correta) {
                container.classList.add('alternative-correct');
            }
            if (input.value === radio.value && !res.correta) {
                container.classList.add('alternative-wrong');
            }
        });

        const feed = document.getElementById('feedback-resposta');
        const titulo = document.getElementById('feedback-titulo');
        if (!feed || !titulo) return;

        feed.classList.remove('d-none');
        titulo.replaceChildren();
        const icone = document.createElement('i');
        if (res.correta) {
            icone.className = 'bi bi-check-circle-fill text-success';
            titulo.append(icone, document.createTextNode(' Excelente! Você acertou.'));
            feed.className = 'mt-4 p-4 rounded-4 border border-success bg-success bg-opacity-10';
        } else {
            icone.className = 'bi bi-x-circle-fill text-danger';
            titulo.append(
                icone,
                document.createTextNode(' Você errou. A correta era a ' + (res.letra_correta || '—') + '.')
            );
            feed.className = 'mt-4 p-4 rounded-4 border border-danger bg-danger bg-opacity-10';
        }

        const comentario = document.getElementById('feedback-comentario');
        if (comentario) {
            if (res.comentario) {
                comentario.textContent = res.comentario;
                comentario.classList.remove('d-none');
            }
        }

        const desempenho = document.getElementById('feedback-desempenho');
        if (desempenho) {
            const partes = [];
            if (res.desempenho_topico) {
                const d = res.desempenho_topico;
                partes.push('Tópico: ' + (d.acertadas || 0) + '/' + (d.resolvidas || 0) + ' (' + (d.taxa || 0) + '%)');
            }
            if (res.desempenho_materia) {
                const d = res.desempenho_materia;
                partes.push('Matéria: ' + (d.acertadas || 0) + '/' + (d.resolvidas || 0) + ' (' + (d.taxa || 0) + '%)');
            }
            if (res.duplicada) {
                partes.push('Resposta já registrada anteriormente; nada foi contado duas vezes.');
            }
            if (partes.length) {
                desempenho.textContent = partes.join(' · ');
                desempenho.classList.remove('d-none');
            }
        }

        if (btnProxima) {
            if (res.proxima_url) btnProxima.href = res.proxima_url;
            if (res.sessao_concluida) {
                btnProxima.innerHTML = '<i class="bi bi-flag-fill me-1"></i> Ver resumo da sessão';
            }
        }
    }

    if (btnResponder) {
        btnResponder.addEventListener('click', async function () {
            if (respondendo) return;

            const radio = document.querySelector('input[name="res"]:checked');
            if (!radio) {
                alert("⚠️ Selecione uma alternativa!");
                return;
            }

            respondendo = true;
            this.disabled = true;
            this.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span> Analisando...';

            if (!requestId) requestId = novoRequestId();
            const agora = (window.performance && performance.now) ? performance.now() : Date.now();
            const dados = {
                id_edital: parseInt(idEdital, 10),
                id_questao: parseInt(formQuestao.querySelector('input[name="id_questao"]').value, 10),
                posicao: parseInt(posicao, 10),
                alternativa: radio.value,
                request_id: requestId,
                tempo_resposta_ms: Math.max(1, Math.round(agora - inicio))
            };

            try {
                const response = await fetch('/aluno/editais/responder', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfToken
                    },
                    body: JSON.stringify(dados)
                });

                let res = null;
                try {
                    res = await response.json();
                } catch (erroJson) {
                    res = null;
                }

                if (!response.ok || !res || res.sucesso !== true) {
                    const mensagem = (res && (res.erro || res.mensagem))
                        || 'Não foi possível registrar sua resposta. Tente novamente.';
                    restaurarBotao(mensagem);
                    return;
                }

                this.classList.add('d-none');
                mostrarFeedback(res, radio);
            } catch (e) {
                console.error("Erro ao responder:", e);
                restaurarBotao("Erro de conexão. Sua resposta não foi registrada.");
            }
        });
    }

    if (btnProxima && proximaUrlInicial) {
        btnProxima.href = proximaUrlInicial;
    }
});
