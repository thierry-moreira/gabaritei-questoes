/* Gráficos e ações do dashboard do Edital v2. */
document.addEventListener('DOMContentLoaded', () => {
  const raiz = document.getElementById('dashboard-edital');
  const configEl = document.getElementById('dados-dashboard-edital');
  if (!raiz || !configEl || typeof Chart === 'undefined') return;
  const dados = JSON.parse(configEl.textContent);
  const matriz = document.getElementById('matriz-edital');
  if (matriz) {
    const chart = new Chart(matriz, { type: 'scatter', data: { datasets: [{ label: 'Tópicos',
      data: dados.matriz.map(t => ({ x: t.importancia, y: t.dominio, nome: t.nome_topico, id: t.id_topico })),
      backgroundColor: dados.matriz.map(t => t.importancia >= 50 && t.dominio < 60 ? '#ef4444' : '#6366f1') }] },
      options: { responsive: true, maintainAspectRatio: false,
        scales: { x: { min: 0, title: { display: true, text: 'Importância (%)' } }, y: { min: 0, max: 100, title: { display: true, text: 'Domínio (%)' } } },
        plugins: { legend: { display: false }, tooltip: { callbacks: { label: c => `${c.raw.nome}: ${c.raw.x.toFixed(2)}% / ${c.raw.y.toFixed(1)}%` } } },
        onClick: (event, elements) => { if (elements.length) { const p = chart.data.datasets[0].data[elements[0].index]; window.location.href = `${dados.url_estudo}?modo=foco&foco=${p.id}`; } } } });
  }
  const evolucao = document.getElementById('evolucao-edital');
  if (evolucao) {
    const semanas = dados.evolucao || [];
    new Chart(evolucao, { data: { labels: semanas.map(s => String(s.semana).slice(0, 10)), datasets: [
      { type: 'bar', label: 'Questões', data: semanas.map(s => s.volume), backgroundColor: '#6366f1', yAxisID: 'volume' },
      { type: 'line', label: 'Aproveitamento (%)', data: semanas.map(s => s.volume ? 100 * s.acertos / s.volume : 0), borderColor: '#10b981', yAxisID: 'taxa' }] },
      options: { responsive: true, maintainAspectRatio: false, scales: { volume: { beginAtZero: true }, taxa: { min: 0, max: 100, position: 'right' } } } });
  }
  raiz.querySelector('[data-reiniciar-ciclo]')?.addEventListener('click', async e => {
    const botao = e.currentTarget; botao.disabled = true;
    try {
      const r = await fetch(`/aluno/editais/${raiz.dataset.idEdital}/reiniciar-ciclo`, { method: 'POST', headers: { 'X-CSRFToken': raiz.dataset.csrf } });
      const res = await r.json(); if (!r.ok || !res.sucesso) throw new Error(res.erro || 'Não foi possível reiniciar.');
      window.location.reload();
    } catch (erro) { alert(erro.message); botao.disabled = false; }
  });
});
