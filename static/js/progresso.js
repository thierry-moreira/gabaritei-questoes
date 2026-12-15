/* Inicializa barras declaradas com data-bar-width, sem CSS/Jinja inline. */
(function () {
    'use strict';
    function aplicar(raiz) {
        (raiz || document).querySelectorAll('[data-bar-width]').forEach(function (elemento) {
            var valor = Number(elemento.getAttribute('data-bar-width'));
            if (!Number.isFinite(valor)) valor = 0;
            valor = Math.max(0, Math.min(100, valor));
            elemento.style.setProperty('--bar-width', valor + '%');
            elemento.style.width = valor + '%';
        });
    }
    window.ProgressoGabaritei = { aplicar: aplicar };
    document.addEventListener('DOMContentLoaded', function () { aplicar(document); });
}());
