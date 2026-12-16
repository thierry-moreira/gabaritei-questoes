/* Sessão sem reload do Edital v2. */
document.addEventListener('DOMContentLoaded', () => {
  const raiz = document.getElementById('edital-estudo'); if (!raiz) return;
  const wrapper = document.getElementById('questao-wrapper'), mensagem = document.getElementById('estudo-mensagem');
  const estado = { indice: 0, tamanho: Number(raiz.dataset.tamanhoPadrao || 20), ultimos: [], excluir: [],
    esgotados: [], questao: null, requestId: null, carregando: false, inicio: 0, ocultoDesde: null, tempoOculto: 0 };
  const $ = s => document.querySelector(s);
  const uuid = () => crypto.randomUUID ? crypto.randomUUID() : 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, c => {
    const r = Math.random() * 16 | 0; return (c === 'x' ? r : (r & 3 | 8)).toString(16);
  });
  function aviso(texto, tipo = 'info') { mensagem.textContent = texto; mensagem.className = `alert alert-${tipo}`; mensagem.classList.remove('d-none'); }
  function limparAviso() { mensagem.classList.add('d-none'); mensagem.textContent = ''; }
  function progresso(sessao, ciclo, numero) {
    const s = Math.max(0, Math.min(100, Number(sessao || 0))), c = Math.max(0, Math.min(100, Number(ciclo || 0)));
    $('#progresso-sessao-barra').style.width = `${s}%`; $('#progresso-ciclo-barra').style.width = `${c}%`;
    $('#progresso-sessao-texto').textContent = `Questão ${Math.min(estado.indice + 1, estado.tamanho)}/${estado.tamanho}`;
    $('#progresso-ciclo-texto').textContent = `Ciclo ${numero || '—'} · ${c.toFixed(1)}%`;
  }
  function foco() {
    const valor = $('#foco-estudo').value; if (!valor) return { modo: 'misto', foco: null };
    const [tipo, id] = valor.split(':'); return { modo: 'foco', foco: tipo === 'materia' ? { id_materia: Number(id) } : { id_topico: Number(id) } };
  }
  function reiniciarCronometro() { estado.inicio = performance.now(); estado.tempoOculto = 0; estado.ocultoDesde = document.hidden ? performance.now() : null; }
  function tempoVisivel() {
    const agora = performance.now(), oculto = estado.ocultoDesde === null ? 0 : agora - estado.ocultoDesde;
    return Math.max(1, Math.round(agora - estado.inicio - estado.tempoOculto - oculto));
  }
  document.addEventListener('visibilitychange', () => {
    const agora = performance.now();
    if (document.hidden && estado.ocultoDesde === null) estado.ocultoDesde = agora;
    else if (!document.hidden && estado.ocultoDesde !== null) { estado.tempoOculto += agora - estado.ocultoDesde; estado.ocultoDesde = null; }
  });

  async function proxima() {
    if (estado.carregando) return;
    if (estado.indice >= estado.tamanho) {
      wrapper.innerHTML = '<div class="card p-5 text-center"><h3>Sessão concluída</h3><p>Você concluiu todas as questões planejadas.</p></div>'; return;
    }
    estado.carregando = true; limparAviso();
    wrapper.innerHTML = '<div class="text-center py-5"><span class="spinner-border"></span><p class="text-muted mt-2">Escolhendo a próxima questão…</p></div>';
    const focoAtual = foco();
    try {
      const r = await fetch(raiz.dataset.proximaUrl, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': raiz.dataset.csrfToken },
        body: JSON.stringify({ tamanho_sessao: estado.tamanho, ultimos_topicos: estado.ultimos, excluir: estado.excluir,
          topicos_esgotados: estado.esgotados, indice: estado.indice, ...focoAtual }) });
      const res = await r.json().catch(() => null);
      if (!r.ok || !res || res.sucesso !== true) throw new Error(res?.erro || 'Não foi possível escolher a questão.');
      progresso(res.progresso_sessao, res.progresso_ciclo, res.numero_ciclo);
      if (res.estado_vazio) { wrapper.innerHTML = '<div class="card p-5 text-center"><h3>Nenhuma questão disponível</h3><p></p></div>'; wrapper.querySelector('p').textContent = res.mensagem; return; }
      estado.questao = res.questao; estado.requestId = null; estado.esgotados = res.topicos_esgotados || [];
      wrapper.innerHTML = res.html;
      if (window.GabariteiMath) window.GabariteiMath.renderizarMatematica(wrapper);
      if (!estado.excluir.includes(res.questao.id_questao)) estado.excluir.push(res.questao.id_questao);
      reiniciarCronometro();
    } catch (e) {
      wrapper.innerHTML = '<div class="card p-4"><p class="text-danger"></p><button class="btn btn-outline-primary" id="btnTentarNovamente">Tentar novamente</button></div>';
      wrapper.querySelector('p').textContent = e.message; document.getElementById('btnTentarNovamente').addEventListener('click', proxima);
    } finally { estado.carregando = false; }
  }

  wrapper.addEventListener('click', async e => {
    if (e.target.closest('#btnProximaQuestao')) { estado.indice += 1; await proxima(); return; }
    const botao = e.target.closest('#btnResponder'); if (!botao || estado.carregando) return;
    const radio = wrapper.querySelector('input[name="res"]:checked');
    if (!radio) { aviso('Selecione uma alternativa.', 'warning'); return; }
    estado.carregando = true; estado.requestId ||= uuid(); botao.disabled = true; botao.textContent = 'Registrando…';
    try {
      const r = await fetch(raiz.dataset.responderUrl, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': raiz.dataset.csrfToken },
        body: JSON.stringify({ id_edital: Number(raiz.dataset.idEdital), id_questao: estado.questao.id_questao,
          alternativa: radio.value, request_id: estado.requestId, tempo_ms: tempoVisivel(), posicao: estado.indice, tamanho_sessao: estado.tamanho }) });
      const res = await r.json().catch(() => null);
      if (!r.ok || !res || res.sucesso !== true) throw new Error(res?.erro || 'Não foi possível registrar a resposta.');
      wrapper.querySelectorAll('input[name="res"]').forEach(input => { input.disabled = true;
        const item = input.closest('.item-alternativa'); if (input.value === res.letra_correta) item?.classList.add('alternative-correct');
        if (input === radio && !res.correta) item?.classList.add('alternative-wrong'); });
      const feed = $('#feedback-resposta'); feed.classList.remove('d-none'); feed.classList.add(res.correta ? 'border-success' : 'border-danger');
      $('#feedback-titulo').textContent = res.correta ? 'Você acertou!' : `Você errou. A correta era ${res.letra_correta}.`;
      $('#feedback-comentario').textContent = res.comentario || 'Sem comentário.'; botao.classList.add('d-none');
      if (window.GabariteiMath) window.GabariteiMath.renderizarMatematica(feed);
      progresso(res.progresso_sessao, res.progresso_ciclo, res.numero_ciclo);
      const topico = estado.questao.id_topico; estado.ultimos = estado.ultimos.concat([topico]).slice(-3);
      if (res.ciclo_avancou) aviso(`Ciclo ${res.numero_ciclo} iniciado com novas cotas.`, 'success');
    } catch (e2) {
      botao.disabled = false; botao.textContent = 'Responder'; aviso(e2.message, 'danger');
    } finally { estado.carregando = false; }
  });
  $('#btn-nova-sessao').addEventListener('click', () => {
    estado.indice = 0; estado.tamanho = Math.max(1, Math.min(100, Number($('#tamanho-estudo').value || 20)));
    estado.ultimos = []; estado.excluir = []; estado.esgotados = []; estado.questao = null; proxima();
  });
  const parametros = new URLSearchParams(window.location.search);
  if (parametros.get('foco')) $('#foco-estudo').value = `topico:${parametros.get('foco')}`;
  if (parametros.get('materia')) $('#foco-estudo').value = `materia:${parametros.get('materia')}`;
  proxima();
});
