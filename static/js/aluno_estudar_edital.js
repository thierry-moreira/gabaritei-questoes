/**
 * Gerenciamento do Ciclo de Estudos por Edital
 * Lógica para resposta de questões, integração com IA e report de erros.
 *
 * A IA e os comentários são tratados por questoes_common.js; este arquivo
 * cuida apenas do contrato de resposta do edital. A função `chamarIA`
 * duplicada foi removida para não sobrescrever a versão compartilhada.
 */

document.addEventListener("DOMContentLoaded", function () {
    const formQuestao = document.getElementById('formQuestao');
    if (!formQuestao) return;

    const idEdital = formQuestao.dataset.idEdital;
    const csrfToken = formQuestao.dataset.csrfToken;
    const btnResponder = document.getElementById('btnResponder');
    const rotuloOriginal = btnResponder ? btnResponder.innerHTML : '';

    function restaurarBotao(mensagem) {
        if (!btnResponder) return;
        btnResponder.disabled = false;
        btnResponder.innerHTML = rotuloOriginal;
        if (mensagem) alert(mensagem);
    }

    if (btnResponder) {
        btnResponder.addEventListener('click', async function () {
            const radio = document.querySelector('input[name="res"]:checked');
            if (!radio) {
                alert("⚠️ Selecione uma alternativa!");
                return;
            }

            this.disabled = true;
            this.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span> Analisando...';

            const dados = {
                id_edital: parseInt(idEdital, 10),
                id_questao: formQuestao.querySelector('input[name="id_questao"]').value,
                alternativa: radio.value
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

                document.querySelectorAll('.item-alternativa').forEach(container => {
                    const inp = container.querySelector('input');
                    if (inp) {
                        inp.disabled = true;
                        if (inp.value === res.letra_correta) container.classList.add('alternative-correct');
                        if (inp.value === radio.value && !res.correta) container.classList.add('alternative-wrong');
                    }
                });

                const feed = document.getElementById('feedback-resposta');
                const tit = document.getElementById('feedback-titulo');
                if (feed) feed.classList.remove('d-none');

                if (tit) {
                    if (res.correta) {
                        tit.innerHTML = '<i class="bi bi-check-circle-fill text-success"></i> Excelente! Você acertou.';
                        if (feed) feed.className = 'mt-4 p-4 rounded-4 border border-success bg-success bg-opacity-10';
                    } else {
                        tit.innerHTML = `<i class="bi bi-x-circle-fill text-danger"></i> Você errou. A correta era a ${res.letra_correta}.`;
                        if (feed) feed.className = 'mt-4 p-4 rounded-4 border border-danger bg-danger bg-opacity-10';
                    }
                }

                if (res.comentario && feed) {
                    let comentario = document.getElementById('feedback-comentario');
                    if (!comentario) {
                        comentario = document.createElement('p');
                        comentario.id = 'feedback-comentario';
                        comentario.className = 'text-muted small mt-3 mb-0';
                        feed.appendChild(comentario);
                    }
                    comentario.textContent = res.comentario;
                }

                if (res.ciclo_avancou && res.msg_avanco && feed) {
                    const aviso = document.createElement('p');
                    aviso.className = 'small fw-bold text-info mt-2 mb-0';
                    aviso.textContent = res.msg_avanco;
                    feed.appendChild(aviso);
                }
            } catch (e) {
                console.error("Erro ao responder:", e);
                restaurarBotao("Erro de conexão. Sua resposta não foi registrada.");
            }
        });
    }

    const btnProx = document.getElementById('btnProximaQuestao');
    if (btnProx) btnProx.addEventListener('click', () => location.reload());
});
