/* Fronteira única para HTML/Markdown dinâmico no ambiente do aluno. */
(function (root, factory) {
    const api = factory(root);
    if (typeof module !== 'undefined' && module.exports) module.exports = api;
    if (root) root.GabariteiSanitizacao = api;
})(typeof window !== 'undefined' ? window : globalThis, function (root) {
    'use strict';

    const TAGS = [
        'a', 'b', 'blockquote', 'br', 'code', 'col', 'colgroup', 'div',
        'em', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'hr', 'i', 'img',
        'li', 'mark', 'ol', 'p', 'pre', 'span', 'strong', 'table',
        'tbody', 'td', 'tfoot', 'th', 'thead', 'tr', 'u', 'ul',
    ];
    const ATTRS = [
        'href', 'title', 'rel', 'src', 'alt', 'width', 'height',
        'loading', 'colspan', 'rowspan', 'span',
    ];
    const URI_SEGURA = /^(?:(?:https?|mailto):|[^a-z]|[a-z+.\-]+(?:[^a-z+.\-:]|$))/i;

    function escaparHtml(valor) {
        const elemento = root.document.createElement('div');
        elemento.textContent = valor == null ? '' : String(valor);
        return elemento.innerHTML;
    }

    function sanitizarHtml(html) {
        if (!root.DOMPurify || typeof root.DOMPurify.sanitize !== 'function') {
            return escaparHtml(html);
        }
        return root.DOMPurify.sanitize(html == null ? '' : String(html), {
            ALLOWED_TAGS: TAGS,
            ALLOWED_ATTR: ATTRS,
            ALLOW_DATA_ATTR: false,
            ALLOW_ARIA_ATTR: false,
            ALLOW_UNKNOWN_PROTOCOLS: false,
            ALLOWED_URI_REGEXP: URI_SEGURA,
            FORBID_TAGS: ['script', 'style', 'iframe', 'object', 'embed', 'form', 'svg', 'math'],
            FORBID_ATTR: ['style'],
        });
    }

    function textoParaHtml(texto) {
        return escaparHtml(texto).replace(/\r\n?|\n/g, '<br>');
    }

    function markdownParaHtml(texto) {
        const bruto = texto == null ? '' : String(texto);
        if (!root.marked || typeof root.marked.parse !== 'function' ||
            !root.DOMPurify || typeof root.DOMPurify.sanitize !== 'function') {
            return textoParaHtml(bruto);
        }
        return sanitizarHtml(root.marked.parse(bruto, { breaks: true, gfm: true }));
    }

    function atribuirHtmlSeguro(elemento, html) {
        if (!elemento) return false;
        elemento.innerHTML = sanitizarHtml(html);
        return true;
    }

    function atribuirTextoComQuebras(elemento, texto) {
        if (!elemento) return false;
        elemento.innerHTML = textoParaHtml(texto);
        return true;
    }

    return Object.freeze({
        sanitizarHtml,
        markdownParaHtml,
        textoParaHtml,
        atribuirHtmlSeguro,
        atribuirTextoComQuebras,
    });
});
