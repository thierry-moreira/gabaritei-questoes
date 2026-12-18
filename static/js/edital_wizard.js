/* Wizard do Edital v2: Conteúdo → Pesos → Preferências. */
(() => {
  'use strict';
  const raiz = document.getElementById('edital-wizard');
  if (!raiz) return;
  const $ = (s, c = document) => c.querySelector(s);
  const $$ = (s, c = document) => Array.from(c.querySelectorAll(s));
  const form = $('#form-wizard');
  const csrf = $('input[name="csrf_token"]', form).value;
  const seletor = $('#seletor-edital');
  const catalogo = JSON.parse($('#wizard-catalogo').textContent);
  const modelos = JSON.parse($('#wizard-modelos').textContent || '[]');
  const inicial = JSON.parse($('#wizard-inicial').textContent || '{}');
  const estado = { passo: 1, materias: new Map(), blocos: [], desejados: new Set() };
  const materias = new Map((catalogo.materias || []).map(m => [String(m.id_materia), m]));
  const paiTopico = new Map(), paiSubtopico = new Map();
  for (const m of catalogo.materias || []) for (const t of m.topicos || []) {
    paiTopico.set(String(t.id_topico), String(m.id_materia));
    for (const s of t.subtopicos || []) paiSubtopico.set(String(s.id_subtopico), String(t.id_topico));
  }

  function erro(texto) { const e = $('#erro-wizard'); e.textContent = texto || ''; e.hidden = !texto; }
  function entrada(id) { if (!estado.materias.has(id)) estado.materias.set(id, { qtd: '', pontos: 1, bloco: '', peso: '', topicos: new Map() }); return estado.materias.get(id); }
  function numero(v) { return v === '' || v == null ? null : Number(v); }
  function campo(id, rotulo, valor, attrs = '') {
    const label = document.createElement('label'); label.className = 'form-label small'; label.textContent = rotulo;
    const input = document.createElement('input'); input.id = id; input.className = 'form-control form-control-sm'; input.value = valor ?? '';
    if (attrs) input.setAttribute('data-atributos', attrs); return { label, input };
  }
  function ir(passo) {
    estado.passo = passo;
    $$('.wizard-step').forEach(s => { s.hidden = Number(s.dataset.step) !== passo; });
    $$('.wizard-passo').forEach(s => { const n = Number(s.dataset.indicador); s.classList.toggle('is-ativo', n === passo); s.classList.toggle('is-concluido', n < passo); });
    $('#btn-voltar').hidden = passo === 1; $('#btn-proximo').hidden = passo === 3; $('#btn-criar').hidden = passo !== 3;
    if (passo === 2) { renderBlocos(); renderPesos(); previsualizar(); }
    if (passo === 3) resumo(); window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function sincronizarSelecao() {
    for (const input of $$('.check-pai[name="id_topico"]', seletor)) {
      if (estado.desejados.has(String(input.value))) input.checked = true;
    }
    const filtros = window.FiltrosQuestoes.ler(seletor);
    const selecionadas = new Set((filtros.id_materia || []).map(String));
    const topicos = new Set((filtros.id_topico || []).map(String));
    for (const sub of filtros.id_subtopico || []) { const t = paiSubtopico.get(String(sub)); if (t) topicos.add(t); }
    for (const id of Array.from(estado.materias.keys())) if (!selecionadas.has(id)) estado.materias.delete(id);
    for (const id of selecionadas) {
      const item = entrada(id), validos = new Set();
      for (const tid of topicos) if (paiTopico.get(tid) === id) { validos.add(tid); if (!item.topicos.has(tid)) item.topicos.set(tid, ''); }
      for (const tid of Array.from(item.topicos.keys())) if (!validos.has(tid)) item.topicos.delete(tid);
    }
    resumo();
  }

  function renderBlocos() {
    const container = $('#blocos-container'); container.replaceChildren();
    estado.blocos.forEach((bloco, i) => {
      const linha = document.createElement('div'); linha.className = 'row g-2 mb-2 align-items-end';
      const dados = [['Nome', 'nome', 'text'], ['Peso', 'peso', 'number'], ['Nota mínima (%)', 'nota', 'number']];
      dados.forEach(([rotulo, chave, tipo]) => {
        const col = document.createElement('div'); col.className = 'col-md-4';
        const c = campo(`bloco-${chave}-${i}`, rotulo, bloco[chave]); c.input.type = tipo; if (tipo === 'number') c.input.step = '0.01';
        c.input.addEventListener('input', () => { bloco[chave] = c.input.value; renderPesos(); previsualizar(); });
        col.append(c.label, c.input); linha.append(col);
      });
      const col = document.createElement('div'); col.className = 'col-auto'; const remover = document.createElement('button');
      remover.type = 'button'; remover.className = 'btn btn-sm btn-outline-danger'; remover.textContent = 'Remover';
      remover.addEventListener('click', () => { estado.blocos.splice(i, 1); for (const m of estado.materias.values()) m.bloco = ''; renderBlocos(); renderPesos(); }); col.append(remover); linha.append(col);
      container.append(linha);
    });
  }

  function celulaInput(valor, oninput, step = '1') {
    const input = document.createElement('input'); input.type = 'number'; input.min = '0'; input.step = step; input.className = 'form-control form-control-sm'; input.value = valor ?? '';
    input.addEventListener('input', () => { oninput(input.value); previsualizar(); }); return input;
  }

  function renderPesos() {
    const corpo = $('#pesos-materias'); corpo.replaceChildren();
    for (const [id, item] of estado.materias) {
      const m = materias.get(id); if (!m) continue;
      const tr = document.createElement('tr'); tr.dataset.materia = id;
      const nome = document.createElement('td'); nome.textContent = m.nome_materia; tr.append(nome);
      const qtd = document.createElement('td'); qtd.append(celulaInput(item.qtd, v => item.qtd = v)); tr.append(qtd);
      const pontos = document.createElement('td'); pontos.append(celulaInput(item.pontos, v => item.pontos = v, '0.01')); tr.append(pontos);
      const tdBloco = document.createElement('td'), select = document.createElement('select'); select.className = 'form-select form-select-sm';
      select.append(new Option('Sem bloco', '')); estado.blocos.forEach((b, i) => select.append(new Option(b.nome || `Bloco ${i + 1}`, String(i))));
      select.value = item.bloco; select.addEventListener('change', () => { item.bloco = select.value; previsualizar(); }); tdBloco.append(select); tr.append(tdBloco);
      const previa = document.createElement('td'); previa.dataset.previaMateria = id; previa.textContent = '—'; tr.append(previa);
      const manual = document.createElement('td'); manual.append(celulaInput(item.peso, v => item.peso = v, '0.001')); tr.append(manual); corpo.append(tr);
    }
    const avancado = $('#pesos-topicos'); avancado.replaceChildren();
    for (const [id, item] of estado.materias) for (const [tid, peso] of item.topicos) {
      const m = materias.get(id), t = (m?.topicos || []).find(x => String(x.id_topico) === tid); if (!t) continue;
      const linha = document.createElement('div'); linha.className = 'd-flex gap-2 align-items-center mb-2';
      const rotulo = document.createElement('span'); rotulo.className = 'flex-grow-1 small'; rotulo.textContent = `${m.nome_materia} · ${t.nome_topico}`;
      const input = celulaInput(peso, v => item.topicos.set(tid, v), '0.001'); input.setAttribute('aria-label', `Peso de ${t.nome_topico}`);
      linha.append(rotulo, input); avancado.append(linha);
    }
  }

  function payload() {
    return {
      titulo: $('#titulo-edital').value.trim(), banca_alvo: $('#banca-alvo').value || null,
      orgao_alvo: $('#orgao-alvo').value.trim() || null, cargo_alvo: $('#cargo-alvo').value.trim() || null,
      data_prova: $('#data-prova').value || null, tamanho_sessao: Number($('#tamanho-sessao').value || 20), meta_diaria: $('#meta-diaria').value ? Number($('#meta-diaria').value) : null,
      filtros: { modalidade: $('#modalidade').value || null, escolaridade: $$('input[name="escolaridade[]"]:checked').map(input => input.value), ano_minimo: $('#ano-minimo').value ? Number($('#ano-minimo').value) : null },
      blocos: estado.blocos.map(b => ({ nome: b.nome, peso: numero(b.peso) || 1, nota_minima_pct: numero(b.nota) })),
      materias: Array.from(estado.materias, ([id, m]) => ({ id_materia: Number(id), qtd_questoes: numero(m.qtd), pontos_por_questao: numero(m.pontos) || 1,
        bloco_indice: m.bloco === '' ? null : Number(m.bloco), peso_manual: numero(m.peso), topicos: Array.from(m.topicos, ([tid, peso]) => ({ id_topico: Number(tid), peso_manual: numero(peso) })) }))
    };
  }

  let previewTimer;
  async function previsualizar() {
    clearTimeout(previewTimer);
    previewTimer = setTimeout(async () => {
      if (!estado.materias.size) return;
      const dados = payload(); dados.incidencias = [];
      for (const m of catalogo.materias || []) for (const t of m.topicos || []) dados.incidencias.push({ id_topico: t.id_topico, id_materia: m.id_materia, n_total_topico: t.total_questoes, n_total_materia_alvo: 0 });
      try {
        const r = await fetch(raiz.dataset.previewUrl, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf }, body: JSON.stringify(dados) });
        const res = await r.json(); if (!r.ok || !res.sucesso) return;
        $$('[data-previa-materia]').forEach(td => { td.textContent = `${Number(res.materias[td.dataset.previaMateria] || 0).toFixed(2)}%`; });
      } catch (_) { /* validação completa no envio */ }
    }, 250);
  }


  function resumo() {
    const total = Array.from(estado.materias.values()).reduce((n, m) => n + m.topicos.size, 0);
    $('#resumo-final').textContent = `${estado.materias.size} matéria(s), ${total} tópico(s), ${estado.blocos.length} bloco(s).`;
  }

  function aplicar(dados) {
    if (!dados || !dados.materias) return;
    estado.materias.clear(); estado.blocos = (dados.blocos || []).map(b => ({ nome: b.nome || '', peso: b.peso ?? 1, nota: b.nota_minima_pct ?? '' }));
    const prefs = dados.preferencias || dados;
    $('#titulo-edital').value = dados.titulo || '';
    $('#banca-alvo').value = prefs.banca_alvo || ''; $('#orgao-alvo').value = prefs.orgao_alvo || ''; $('#cargo-alvo').value = prefs.cargo_alvo || '';
    $('#data-prova').value = String(prefs.data_prova || '').slice(0, 10); $('#tamanho-sessao').value = prefs.tamanho_sessao || 20;
    $('#modalidade').value = prefs.filtros?.modalidade || '';
    const escolaridadeInicial = prefs.filtros?.escolaridade;
    const escolaridadesSelecionadas = new Set(
      (Array.isArray(escolaridadeInicial) ? escolaridadeInicial : [escolaridadeInicial])
        .filter(Boolean)
        .map(String)
    );
    $$('input[name="escolaridade[]"]').forEach(input => {
      input.checked = escolaridadesSelecionadas.has(input.value);
    });
    $('#ano-minimo').value = prefs.filtros?.ano_minimo || ''; $('#meta-diaria').value = prefs.filtros?.meta_diaria || prefs.meta_diaria || '';
    const mats = new Set(), tops = new Set();
    for (const m of dados.materias) {
      const id = String(m.id_materia); mats.add(id); const item = entrada(id);
      item.qtd = m.qtd_questoes ?? ''; item.pontos = m.pontos_por_questao ?? 1; item.peso = m.peso_manual ?? ''; item.bloco = m.bloco_indice ?? '';
      for (const t of m.topicos || []) { const tid = String(t.id_topico); tops.add(tid); item.topicos.set(tid, t.peso_manual ?? ''); }
    }
    estado.desejados = tops;
    $$('.check-materia', seletor).forEach(c => { c.checked = mats.has(c.value); });
    const primeira = $('.check-materia:checked', seletor); if (primeira) primeira.dispatchEvent(new Event('change', { bubbles: true }));
    resumo();
  }

  async function importar() {
    const botao = $('#btn-importar-ia'), texto = $('#texto-edital').value.trim(); botao.disabled = true;
    try {
      const r = await fetch(raiz.dataset.importarUrl, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf }, body: JSON.stringify({ texto }) });
      const res = await r.json(); if (!r.ok || !res.sucesso) throw new Error(res.erro || 'Não foi possível mapear o texto.');
      const mats = new Set((res.selecao?.materias || []).map(String)); estado.desejados = new Set((res.selecao?.topicos || []).map(String));
      $$('.check-materia', seletor).forEach(c => { if (mats.has(c.value)) c.checked = true; });
      const primeira = $('.check-materia:checked', seletor); if (primeira) primeira.dispatchEvent(new Event('change', { bubbles: true }));
      $('#resultado-ia').textContent = 'Sugestão aplicada. Revise a seleção antes de salvar.';
    } catch (e) { $('#resultado-ia').textContent = e.message; } finally { botao.disabled = false; }
  }

  $('#btn-add-bloco').addEventListener('click', () => { estado.blocos.push({ nome: '', peso: 1, nota: '' }); renderBlocos(); renderPesos(); });
  $('#btn-pesos-iguais').addEventListener('click', () => { estado.blocos = []; for (const m of estado.materias.values()) { m.qtd = ''; m.pontos = 1; m.peso = ''; m.bloco = ''; for (const [tid] of m.topicos) m.topicos.set(tid, ''); } renderBlocos(); renderPesos(); previsualizar(); });
  $('#modelo-publicado')?.addEventListener('change', e => { const m = modelos.find(x => String(x.id_modelo) === e.target.value); if (m) aplicar({ ...m.conteudo, titulo: m.titulo, banca_alvo: m.banca, orgao_alvo: m.orgao, cargo_alvo: m.cargo }); });
  $('#btn-importar-ia').addEventListener('click', importar);
  seletor.addEventListener('filtros:alterados', sincronizarSelecao);
  seletor.addEventListener('assuntos:carregados', () => {
    for (const input of $$('.check-pai[name="id_topico"]', seletor)) if (estado.desejados.has(String(input.value))) input.checked = true;
    estado.desejados.clear(); sincronizarSelecao();
  });
  $('#btn-proximo').addEventListener('click', () => {
    if (estado.passo === 1 && !estado.materias.size) { erro('Selecione ao menos uma matéria e um tópico.'); return; }
    if (estado.passo === 1 && Array.from(estado.materias.values()).some(m => !m.topicos.size)) { erro('Cada matéria precisa de ao menos um tópico.'); return; }
    erro(''); ir(Math.min(3, estado.passo + 1));
  });
  $('#btn-voltar').addEventListener('click', () => ir(Math.max(1, estado.passo - 1)));

  form.addEventListener('submit', async e => {
    e.preventDefault(); const dados = payload();
    if (dados.titulo.length < 3 || !dados.materias.length || dados.materias.some(m => !m.topicos.length)) { erro('Revise título, matérias e tópicos.'); return; }
    const botao = $('#btn-criar'); botao.disabled = true; erro('');
    try {
      const r = await fetch(raiz.dataset.saveUrl, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf }, body: JSON.stringify(dados) });
      const res = await r.json(); if (!r.ok || !res.sucesso) throw new Error(res.erro || 'Não foi possível salvar.');
      window.location.href = res.redirect || raiz.dataset.redirect;
    } catch (e2) { erro(e2.message); botao.disabled = false; }
  });

  window.FiltrosQuestoes.init(seletor);
  if (inicial.materias) aplicar(inicial);
  ir(1);
})();
