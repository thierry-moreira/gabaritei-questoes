/**
 * Gerenciador de Simulados do Aluno
 * Lógica para filtros avançados e geração dinâmica de blocos de matéria/assunto
 */

document.addEventListener('DOMContentLoaded', function() {
    // Lógica para selecionar todos os cargos de um órgão pai (Filtros Avançados)
    document.body.addEventListener('change', function(e) {
        if (e.target.classList.contains('check-orgao-pai-sim')) {
            const paiValue = e.target.value;
            const isChecked = e.target.checked;
            e.target.indeterminate = false;
            document.querySelectorAll(`.check-cargo-filho-sim[data-pai="${paiValue}"]`).forEach(filho => {
                filho.checked = isChecked;
            });
        }

        if (e.target.classList.contains('check-cargo-filho-sim')) {
            const paiValue = e.target.dataset.pai;
            const pai = document.querySelector(`.check-orgao-pai-sim[value="${paiValue}"]`);
            if (!pai) return;
            const filhos = [...document.querySelectorAll(`.check-cargo-filho-sim[data-pai="${paiValue}"]`)];
            const marcados = filhos.filter(filho => filho.checked).length;
            pai.checked = marcados === filhos.length;
            pai.indeterminate = marcados > 0 && marcados < filhos.length;
        }
    });

    // Toda a linha do filtro alterna o checkbox, inclusive as opções
    // dinâmicas de assunto/subassunto, que são criadas depois do load.
    // A fase de captura garante o clique mesmo com o stopPropagation do dropdown.
    document.addEventListener('click', function(event) {
        const item = event.target.closest('#modalCriarSimulado .item-filtro');
        if (!item || event.target.closest('input, label, a, button')) return;
        const input = item.querySelector('input[type="checkbox"]');
        if (!input) return;
        input.checked = !input.checked;
        input.dispatchEvent(new Event('change', { bubbles: true }));
    }, true);
});

let sequenciaArvoreAssuntos = 0;

/**
 * Cria uma linha de checkbox da árvore de assuntos.
 */
function criarItemArvoreAssunto({ valor, id, texto, inputClass, labelClass, dataPai }) {
    const item = document.createElement('div');
    item.className = 'form-check item-filtro';

    const input = document.createElement('input');
    input.type = 'checkbox';
    input.className = `form-check-input ${inputClass}`;
    input.value = String(valor);
    input.id = id;
    if (dataPai !== undefined) input.dataset.pai = String(dataPai);

    const label = document.createElement('label');
    label.className = `form-check-label ${labelClass}`;
    label.htmlFor = id;
    label.textContent = texto;

    item.append(input, label);
    return item;
}

/**
 * Sincroniza os campos ocultos e o resumo do botão com a árvore marcada.
 * O tópico marcado representa o grupo inteiro; nesse caso os subtópicos
 * ficam visivelmente marcados, mas viajam apenas como `id_topico`.
 */
function atualizarArvoreAssuntos(menuTopicos, btnTopicos, hiddenTopicos, hiddenSubtopicos) {
    const topicos = [...menuTopicos.querySelectorAll('.check-topico-sim')];
    const subtopicos = [...menuTopicos.querySelectorAll('.check-subtopico-sim')];
    const master = menuTopicos.querySelector('.check-todos-sim');

    const topicosMarcados = topicos.filter((topico) => topico.checked);
    const subtopicosMarcados = subtopicos.filter((subtopico) => {
        if (!subtopico.checked) return false;
        return !topicosMarcados.some((topico) => topico.value === subtopico.dataset.pai);
    });

    hiddenTopicos.value = topicosMarcados.map((topico) => topico.value).join(',');
    hiddenSubtopicos.value = subtopicosMarcados.map((subtopico) => subtopico.value).join(',');

    if (master) {
        const total = topicos.length + subtopicos.length;
        const marcados = topicos.filter((topico) => topico.checked).length
            + subtopicos.filter((subtopico) => subtopico.checked).length;
        master.checked = total > 0 && marcados === total;
        master.indeterminate = marcados > 0 && marcados < total;
    }

    const selecionados = topicosMarcados.length + subtopicosMarcados.length;
    if (selecionados === 0) {
        btnTopicos.textContent = 'Selecionar Todos';
    } else if (topicosMarcados.length === topicos.length && subtopicosMarcados.length === 0) {
        btnTopicos.textContent = 'Todo o Edital';
    } else {
        btnTopicos.textContent = `${selecionados} selecionado${selecionados > 1 ? 's' : ''}`;
    }
}

/**
 * Busca tópicos e subtópicos via API quando uma matéria é selecionada no modal.
 */
async function carregarTopicosSimulado(selectElement) {
    const row = selectElement.closest('.bloco-materia');
    const btnTopicos = row.querySelector('.btn-topicos');
    const menuTopicos = row.querySelector('.menu-topicos');
    const hiddenTopicos = row.querySelector('.hidden-topicos');
    const hiddenSubtopicos = row.querySelector('.hidden-subtopicos');
    const idMateria = selectElement.value;

    hiddenTopicos.value = '';
    hiddenSubtopicos.value = '';
    btnTopicos.textContent = 'Carregando...';
    btnTopicos.disabled = true;
    menuTopicos.innerHTML = '<li><span class="text-muted small px-2"><i class="bi bi-hourglass-split"></i> Buscando...</span></li>';

    if (!idMateria) {
        btnTopicos.textContent = 'Todos os assuntos';
        menuTopicos.innerHTML = '<li><span class="text-muted small px-2">Selecione uma matéria para filtrar assuntos.</span></li>';
        btnTopicos.disabled = true;
        return;
    }

    try {
        const response = await fetch('/api/get_assuntos_cascata', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ ids_materias: [idMateria] })
        });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);

        const topicos = await response.json();
        topicos.sort((a, b) => String(a.nome || '').localeCompare(String(b.nome || '')));

        menuTopicos.innerHTML = '';

        if (topicos.length === 0) {
            btnTopicos.textContent = 'Todos os Assuntos';
            menuTopicos.innerHTML = '<li><span class="text-muted small px-2">Nenhum assunto específico cadastrado.</span></li>';
            btnTopicos.disabled = false;
            return;
        }

        btnTopicos.textContent = 'Selecionar Todos';
        btnTopicos.disabled = false;

        const sufixo = `sim_${++sequenciaArvoreAssuntos}`;
        const liMaster = document.createElement('li');
        liMaster.className = 'px-2 py-1 border-bottom';
        liMaster.appendChild(criarItemArvoreAssunto({
            valor: '',
            id: `master_${sufixo}`,
            texto: 'Marcar Todo o Edital',
            inputClass: 'check-todos-sim',
            labelClass: 'small fw-bold text-primary'
        }));
        menuTopicos.appendChild(liMaster);

        topicos.forEach((topico) => {
            const li = document.createElement('li');
            li.className = 'px-2 py-1 border-bottom';

            li.appendChild(criarItemArvoreAssunto({
                valor: topico.id,
                id: `topico_${topico.id}_${sufixo}`,
                texto: String(topico.nome || ''),
                inputClass: 'check-topico-sim',
                labelClass: 'small fw-bold'
            }));

            const subtopicos = Array.isArray(topico.subtopicos) ? topico.subtopicos.slice() : [];
            subtopicos.sort((a, b) => String(a.nome || '').localeCompare(String(b.nome || '')));

            if (subtopicos.length > 0) {
                const filhos = document.createElement('div');
                filhos.className = 'assunto-subtopicos';
                subtopicos.forEach((subtopico) => {
                    filhos.appendChild(criarItemArvoreAssunto({
                        valor: subtopico.id,
                        id: `subtopico_${subtopico.id}_${sufixo}`,
                        texto: String(subtopico.nome || ''),
                        inputClass: 'check-subtopico-sim',
                        labelClass: 'small text-muted',
                        dataPai: topico.id
                    }));
                });
                li.appendChild(filhos);
            }

            menuTopicos.appendChild(li);
        });

        const checkboxesTopicos = [...menuTopicos.querySelectorAll('.check-topico-sim')];
        const checkboxesSubtopicos = [...menuTopicos.querySelectorAll('.check-subtopico-sim')];
        const masterCheckbox = liMaster.querySelector('.check-todos-sim');

        masterCheckbox.addEventListener('change', function() {
            [...checkboxesTopicos, ...checkboxesSubtopicos].forEach((checkbox) => {
                checkbox.checked = this.checked;
                checkbox.indeterminate = false;
            });
            atualizarArvoreAssuntos(menuTopicos, btnTopicos, hiddenTopicos, hiddenSubtopicos);
        });

        checkboxesTopicos.forEach((pai) => {
            pai.addEventListener('change', function() {
                menuTopicos.querySelectorAll(`.check-subtopico-sim[data-pai="${this.value}"]`).forEach((filho) => {
                    filho.checked = this.checked;
                });
                pai.indeterminate = false;
                atualizarArvoreAssuntos(menuTopicos, btnTopicos, hiddenTopicos, hiddenSubtopicos);
            });
        });

        checkboxesSubtopicos.forEach((filho) => {
            filho.addEventListener('change', function() {
                const pai = menuTopicos.querySelector(`.check-topico-sim[value="${this.dataset.pai}"]`);
                if (pai) {
                    const irmaos = [...menuTopicos.querySelectorAll(`.check-subtopico-sim[data-pai="${this.dataset.pai}"]`)];
                    const marcados = irmaos.filter((irmao) => irmao.checked).length;
                    pai.checked = marcados === irmaos.length;
                    pai.indeterminate = marcados > 0 && marcados < irmaos.length;
                }
                atualizarArvoreAssuntos(menuTopicos, btnTopicos, hiddenTopicos, hiddenSubtopicos);
            });
        });

        atualizarArvoreAssuntos(menuTopicos, btnTopicos, hiddenTopicos, hiddenSubtopicos);
    } catch (error) {
        console.error('Erro ao carregar assuntos:', error);
        btnTopicos.textContent = 'Erro ao carregar';
    }
}

/**
 * Adiciona um novo bloco de seleção de matéria no modal
 */
window.adicionarMateria = function() {
    const container = document.getElementById('container-materias');
    const blocos = container.querySelectorAll('.bloco-materia');
    const novoBloco = blocos[0].cloneNode(true);
    
    // Limpa os valores do novo bloco
    novoBloco.querySelector('input[type="number"]').value = '5';
    novoBloco.querySelector('.select-materia').value = '';
    novoBloco.querySelector('.hidden-topicos').value = '';
    novoBloco.querySelector('.hidden-subtopicos').value = '';
    
    const btnTopicos = novoBloco.querySelector('.btn-topicos');
    btnTopicos.innerHTML = 'Todos os assuntos';
    btnTopicos.disabled = true;
    
    novoBloco.querySelector('.menu-topicos').innerHTML = '<li><span class="text-muted small px-2">Selecione uma matéria para filtrar assuntos.</span></li>';
    novoBloco.querySelector('.btn-remover').disabled = false;
    
    container.appendChild(novoBloco);
    atualizarBotoesRemover();
};

/**
 * Remove um bloco de matéria
 */
window.removerMateria = function(botao) {
    botao.closest('.bloco-materia').remove();
    atualizarBotoesRemover();
};

function atualizarBotoesRemover() {
    const blocos = document.querySelectorAll('.bloco-materia');
    blocos.forEach(bloco => {
        const btnRemover = bloco.querySelector('.btn-remover');
        if (btnRemover) {
            btnRemover.disabled = (blocos.length === 1);
        }
    });
}
