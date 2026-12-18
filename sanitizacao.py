"""Sanitização de fragmentos HTML ricos persistidos ou renderidos pelo app."""

from __future__ import annotations

import nh3


_TAGS_RICOS = {
    "a", "b", "blockquote", "br", "code", "col", "colgroup", "div",
    "em", "h1", "h2", "h3", "h4", "h5", "h6", "hr", "i", "img",
    "li", "mark", "ol", "p", "pre", "span", "strong", "table",
    "tbody", "td", "tfoot", "th", "thead", "tr", "u", "ul",
}
_ATRIBUTOS_RICOS = {
    "a": {"href", "title", "target"},
    "img": {"src", "alt", "title", "width", "height", "loading"},
    "th": {"colspan", "rowspan"},
    "td": {"colspan", "rowspan"},
    "col": {"span"},
    "colgroup": {"span"},
}
_PREFIXOS_IMAGEM_BASE64 = tuple(
    f"data:image/{mime};base64,"
    for mime in ("png", "jpeg", "webp", "gif")
)


def _filtrar_atributo_rico(tag: str, atributo: str, valor: str) -> str | None:
    """Restringe URLs data: a imagens rasterizadas embutidas no enunciado."""
    valor_normalizado = valor.casefold()
    if not valor_normalizado.startswith("data:"):
        return valor
    if (
        tag == "img"
        and atributo == "src"
        and valor_normalizado.startswith(_PREFIXOS_IMAGEM_BASE64)
    ):
        return valor
    return None


_CLEANER = nh3.Cleaner(
    tags=_TAGS_RICOS,
    clean_content_tags={"script", "style", "iframe", "object", "embed", "form", "svg", "math"},
    attributes=_ATRIBUTOS_RICOS,
    attribute_filter=_filtrar_atributo_rico,
    strip_comments=True,
    link_rel="noopener noreferrer",
    url_schemes={"http", "https", "mailto", "data"},
)


def sanitizar_html_rico(valor: object) -> str:
    """Remove conteúdo ativo e preserva apenas a formatação usada pelo produto."""
    if valor is None:
        return ""
    if not isinstance(valor, str):
        raise TypeError("Conteúdo HTML rico deve ser texto.")
    return _CLEANER.clean(valor)
