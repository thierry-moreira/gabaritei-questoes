/**
 * Gerenciamento de Cadernos e Pastas do Aluno
 */

function getIsDark() {
    return document.documentElement.getAttribute('data-bs-theme') === 'dark';
}

function showSwal(options) {
    const isDark = getIsDark();
    return Swal.fire({
        ...options,
        background: isDark ? '#1e1e2d' : '#fff',
        color: isDark ? '#f8f9fa' : '#212529',
        confirmButtonColor: options.confirmButtonColor || 'var(--premium-accent)',
        customClass: { popup: 'premium-popup-radius' }
    });
}

function setButtonLoading(btn, loadingText) {
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>' + loadingText;
}

function resetButton(btn, originalHTML) {
    btn.disabled = false;
    btn.innerHTML = originalHTML;
}

// ===== PASTAS =====

function salvarNovaPasta(btn) {
    const input = document.getElementById('input-nome-pasta');
    const nome = input.value.trim();
    if (!nome) return alert("Por favor, digite um nome para a pasta.");

    const originalHTML = btn.innerHTML;
    setButtonLoading(btn, 'Criando...');

    fetch('/api/pastas/nova', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ nome: nome })
    })
    .then(res => res.json())
    .then(data => {
        if (data.success) {
            const modal = bootstrap.Modal.getInstance(document.getElementById('modalNovaPasta'));
            if (modal) modal.hide();
            input.value = '';
            showSwal({ title: 'Pasta criada!', text: 'A pasta "' + data.pasta.nome_pasta + '" foi criada.', icon: 'success', timer: 1500, showConfirmButton: false })
                .then(() => location.reload());
        } else {
            showSwal({ title: 'Limite Atingido', text: data.error || "Erro ao criar pasta.", icon: 'warning', confirmButtonText: 'Entendido' });
            resetButton(btn, originalHTML);
        }
    })
    .catch(err => {
        showSwal({ title: 'Erro', text: "Ocorreu um erro na conexão. Tente novamente.", icon: 'error' });
        resetButton(btn, originalHTML);
    });
}

function excluirPasta(button) {
    const group = button.closest('.premium-tool-group');
    const id = group.dataset.id;
    const nome = group.dataset.nome;
    const card = button.closest('.premium-card');

    showSwal({
        title: 'Excluir pasta e todos os cadernos?',
        html: 'Tem certeza que deseja excluir a pasta <strong>"' + nome + '"</strong>?<br><br><span class="text-danger"><i class="bi bi-exclamation-triangle me-1"></i>Todos os cadernos dentro dela e suas questões salvas serão excluídos permanentemente.</span>',
        icon: 'warning',
        showCancelButton: true,
        confirmButtonColor: '#d33',
        cancelButtonColor: '#6c757d',
        confirmButtonText: 'Sim, excluir pasta e cadernos!',
        cancelButtonText: 'Cancelar'
    }).then((result) => {
        if (result.isConfirmed) {
            button.disabled = true;
            button.innerHTML = '<i class="bi bi-hourglass-split spinner-border-sm"></i>';

            fetch('/api/pastas/excluir/' + id, { method: 'POST', headers: { 'Content-Type': 'application/json' } })
            .then(res => res.json())
            .then(data => {
                if (data.success) {
                    showSwal({ title: 'Excluído!', text: 'A pasta e seus cadernos foram removidos.', icon: 'success', timer: 1500, showConfirmButton: false });
                    if (card) { card.style.opacity = '0'; card.style.transform = 'scale(0.9)'; }
                    setTimeout(() => location.reload(), 1500);
                } else {
                    showSwal({ title: 'Erro', text: data.error || 'Erro ao excluir', icon: 'error' });
                    button.disabled = false;
                    button.innerHTML = '<i class="bi bi-trash3"></i>';
                }
            })
            .catch(err => showSwal({ title: 'Erro', text: 'Erro de conexão!', icon: 'error' }));
        }
    });
}

// ===== CADERNOS =====

function excluirCaderno(button) {
    const group = button.closest('.premium-tool-group');
    const id = group.dataset.id;
    const nome = group.dataset.nome;
    const card = button.closest('.premium-card');

    showSwal({
        title: 'Excluir Caderno?',
        text: 'Tem certeza que deseja excluir o caderno "' + nome + '"? Esta ação não pode ser desfeita.',
        icon: 'warning',
        showCancelButton: true,
        confirmButtonColor: '#d33',
        cancelButtonColor: '#6c757d',
        confirmButtonText: 'Sim, excluir!',
        cancelButtonText: 'Cancelar'
    }).then((result) => {
        if (result.isConfirmed) {
            button.disabled = true;
            button.innerHTML = '<i class="bi bi-hourglass-split spinner-border-sm"></i>';

            fetch('/api/cadernos/excluir/' + id, { method: 'POST', headers: { 'Content-Type': 'application/json' } })
            .then(res => res.json())
            .then(data => {
                if (data.success) {
                    showSwal({ title: 'Excluído!', text: 'O caderno foi removido.', icon: 'success', timer: 1500, showConfirmButton: false });
                    if (card) { card.style.opacity = '0'; card.style.transform = 'scale(0.9)'; }
                    setTimeout(() => location.reload(), 1500);
                } else {
                    showSwal({ title: 'Erro', text: data.error || 'Erro ao excluir', icon: 'error' });
                    button.disabled = false;
                    button.innerHTML = '<i class="bi bi-trash3"></i>';
                }
            })
            .catch(err => showSwal({ title: 'Erro', text: 'Erro de conexão!', icon: 'error' }));
        }
    });
}

// ===== MOVER CADERNO =====

function moverCaderno(idCaderno, nomeCaderno) {
    document.getElementById('mover-caderno-id').value = idCaderno;
    document.getElementById('mover-caderno-nome').textContent = nomeCaderno;

    const modal = new bootstrap.Modal(document.getElementById('modalMoverCaderno'));
    modal.show();
}

function confirmarMoverCaderno(btn) {
    const id_caderno = document.getElementById('mover-caderno-id').value;
    const select = document.getElementById('select-pasta-destino');
    const id_pasta = select.value || null;

    const originalHTML = btn.innerHTML;
    setButtonLoading(btn, 'Movendo...');

    fetch('/api/cadernos/mover', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id_caderno: id_caderno, id_pasta: id_pasta })
    })
    .then(res => res.json())
    .then(data => {
        if (data.success) {
            const modal = bootstrap.Modal.getInstance(document.getElementById('modalMoverCaderno'));
            if (modal) modal.hide();
            showSwal({ title: 'Movido!', text: 'O caderno foi movido.', icon: 'success', timer: 1500, showConfirmButton: false })
                .then(() => location.reload());
        } else {
            showSwal({ title: 'Limite Atingido', text: data.error || "Erro ao mover caderno.", icon: 'warning', confirmButtonText: 'Entendido' });
            resetButton(btn, originalHTML);
        }
    })
    .catch(err => {
        showSwal({ title: 'Erro', text: "Ocorreu um erro na conexão. Tente novamente.", icon: 'error' });
        resetButton(btn, originalHTML);
    });
}
