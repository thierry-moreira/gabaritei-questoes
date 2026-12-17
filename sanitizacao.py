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
_CLEANER = nh3.Cleaner(
    tags=_TAGS_RICOS,
    clean_content_tags={"script", "style", "iframe", "object", "embed", "form", "svg", "math"},
    attributes=_ATRIBUTOS_RICOS,
    strip_comments=True,
    link_rel="noopener noreferrer",
    url_schemes={"http", "https", "mailto"},
)


def sanitizar_html_rico(valor: object) -> str:
    """Remove conteúdo ativo e preserva apenas a formatação usada pelo produto."""
    if valor is None:
        return ""
    if not isinstance(valor, str):
        raise TypeError("Conteúdo HTML rico deve ser texto.")
    return _CLEANER.clean(valor)
