"""Fonte única de verdade dos filtros de questões.

Usado pela tela de Questões (`rotas/questao.py`) e pelo criador de cadernos
por filtros (`rotas/caderno.py`). A mesma normalização e a mesma consulta
alimentam a listagem, a contagem em tempo real e a geração em massa — não há
um segundo conjunto de regras no frontend. O gerador de simulados
(`rotas/simulado.py`) compartilha a regra das árvores órgão/cargo e
tópico/subtópico por meio de `aplicar_filtro_hierarquico`.

Todas as funções aceitam `cliente`/`executar` para injeção de dependência nos
testes (os módulos de rota passam o `supabase` e o `safe_execute` que já
patcham).
"""

from __future__ import annotations

from typing import Any

from postgrest import CountMethod

from banco_dados_aluno import supabase
from utils import safe_execute

# Limite de questões em um caderno gerado por filtros. O banco repete a regra
# na RPC `criar_caderno_com_questoes` (defesa em profundidade).
MAXIMO_QUESTOES_CADERNO = 500

# Mesmo teto usado pela tela de Questões ao carregar o histórico do aluno.
LIMITE_HISTORICO = 50_000

MAX_ID_INT4 = 2_147_483_647
MAX_ID_QUESTAO = 9_007_199_254_740_991

STATUS_VALIDOS = (
    "todas",
    "nao_respondidas",
    "respondidas",
    "acertos",
    "erros",
)
TIPOS_QUESTAO_VALIDOS = ("multipla_escolha", "certo_errado")
TAGS_QUESTOES = (
    "Miscelânea",
    "Jurisprudência/Súmula",
    "Doutrina",
)

_CAMPOS_LISTA_ID = (
    "id_materia",
    "id_topico",
    "id_subtopico",
    "id_banca",
    "id_orgao",
    "id_cargo",
    "id_nivel",
)


def _deps(cliente=None, executar=None):
    return cliente or supabase, executar or safe_execute


def _lista_bruta(fonte, nome):
    """Lê um campo multivalorado de `request.args` ou de um dict JSON."""
    if fonte is None:
        return []

    if hasattr(fonte, "getlist"):
        return fonte.getlist(nome)

    if not hasattr(fonte, "get"):
        return []

    valor = fonte.get(nome)
    if valor is None:
        return []
    if isinstance(valor, (list, tuple, set)):
        return list(valor)
    return [valor]


def _escalar(fonte, nome):
    """Lê um campo de valor único, aceitando lista por engano do cliente."""
    if fonte is None or not hasattr(fonte, "get"):
        return None
    valor = fonte.get(nome)
    if isinstance(valor, (list, tuple, set)):
        return next(iter(valor), None)
    return valor


def _id_positivo(valor, maximo=MAX_ID_INT4):
    if isinstance(valor, bool):
        return None
    texto = str(valor).strip()
    if not texto.isdigit():
        return None
    numero = int(texto)
    if numero <= 0 or numero > maximo:
        return None
    return str(numero)


def _ano_valido(valor):
    texto = str(valor).strip()
    return texto if len(texto) == 4 and texto.isdigit() else None


def normalizar_tags_questao(questao):
    """Devolve as tags atuais, com fallback somente para registros legados.

    Um array vazio representa remoção explícita e, portanto, não reativa o
    valor preservado na coluna legada ``tag``.
    """
    tags = questao.get("tags")
    if isinstance(tags, list):
        return tags

    tag = questao.get("tag")
    return [tag] if tag else []


def _tag_valida(valor):
    if not isinstance(valor, str):
        return ""
    tag = valor.strip()
    return tag if tag in TAGS_QUESTOES else ""


def _lista_normalizada(fonte, nome, normalizador):
    vistos = []
    for bruto in _lista_bruta(fonte, nome):
        normalizado = normalizador(bruto)
        if normalizado and normalizado not in vistos:
            vistos.append(normalizado)
    return vistos


def normalizar_filtros(fonte):
    """Normaliza filtros de query string ou JSON para o contrato do backend.

    Campos inválidos são descartados (nunca vão para o PostgREST e não geram
    500): IDs precisam ser inteiros positivos, anos precisam ter 4 dígitos e
    `status`/`tipo_questao`/`tag` passam por allowlist.
    """
    filtros: dict[str, Any] = {}
    for nome in _CAMPOS_LISTA_ID:
        filtros[nome] = _lista_normalizada(fonte, nome, _id_positivo)
    filtros["ano"] = _lista_normalizada(fonte, "ano", _ano_valido)
    filtros["tipo_questao"] = _lista_normalizada(
        fonte,
        "tipo_questao",
        lambda valor: (
            str(valor).strip() if str(valor).strip() in TIPOS_QUESTAO_VALIDOS else None
        ),
    )

    status = str(_escalar(fonte, "status") or "todas").strip().lower()
    filtros["status"] = status if status in STATUS_VALIDOS else "todas"

    filtros["id_questao"] = (
        _id_positivo(_escalar(fonte, "id_questao"), MAX_ID_QUESTAO) or ""
    )
    filtros["tag"] = _lista_normalizada(fonte, "tag", _tag_valida)
    return filtros


def _ids_para_filtro(valores):
    """Normaliza IDs da árvore para o filtro `or_` do PostgREST.

    O `or_` recebe uma string crua: só entram IDs positivos dentro do int4,
    sem duplicatas. Qualquer outro valor é descartado antes de chegar à query.
    """
    ids = []
    for valor in valores or []:
        normalizado = _id_positivo(valor)
        if normalizado and normalizado not in ids:
            ids.append(normalizado)
    return ids


def aplicar_filtro_hierarquico(
    query, campo_pai, valores_pai, campo_filho, valores_filho
):
    """Aplica pai e filho da mesma árvore com OR, não com AND.

    ÓRGÃO/CARGO e TÓPICO/SUBTÓPICO são uma árvore: o usuário pode marcar um
    nó inteiro e um nó de outro ramo. Com AND, o segundo ramo é descartado:
    `id_orgao IN (A) AND id_cargo IN (B1)` não encontra o cargo B1, e um
    tópico sem questões zera a contagem dos demais. O filtro correto é
    `(id_orgao IN (A) OR id_cargo IN (B1))`.
    """
    pais = _ids_para_filtro(valores_pai)
    filhos = _ids_para_filtro(valores_filho)

    if pais and filhos:
        lista_pais = ",".join(pais)
        lista_filhos = ",".join(filhos)
        return query.or_(
            f"{campo_pai}.in.({lista_pais}),{campo_filho}.in.({lista_filhos})"
        )
    if pais:
        return query.in_(campo_pai, pais)
    if filhos:
        return query.in_(campo_filho, filhos)
    return query


def carregar_catalogos_filtros(*, cliente=None, executar=None):
    """Carrega os catálogos exibidos pelos filtros (Questões e Cadernos)."""
    cliente, executar = _deps(cliente, executar)

    def listar(tabela, campos_obrigatorios):
        res = executar(cliente.table(tabela).select("*"))
        dados = res.data if res and isinstance(res.data, list) else []
        return [
            item
            for item in dados
            if isinstance(item, dict)
            and all(campo in item for campo in campos_obrigatorios)
        ]

    materias = listar("materias", ("id_materia", "nome_materia"))
    bancas = listar("bancas", ("id_banca", "nome_banca"))
    orgaos = listar("orgaos", ("id_orgao", "nome_orgao"))
    escolaridades = listar(
        "niveis_escolaridade", ("id_nivel", "descritivo_nivel")
    )
    cargos = listar("cargos", ("id_cargo", "id_orgao", "nome_cargo"))

    for orgao in orgaos:
        orgao["cargos"] = [
            cargo
            for cargo in cargos
            if cargo.get("id_orgao") is not None
            and cargo.get("id_orgao") == orgao.get("id_orgao")
        ]

    return {
        "materias": materias,
        "bancas": bancas,
        "orgaos": orgaos,
        "escolaridades": escolaridades,
        "anos": [str(ano) for ano in range(2026, 1999, -1)],
        "tags": list(TAGS_QUESTOES),
    }


def carregar_historico_respostas(id_usuario, *, cliente=None, executar=None):
    """Devolve (respondidas, acertos, erros) do aluno, no mesmo teto da tela."""
    cliente, executar = _deps(cliente, executar)
    if id_usuario is None:
        return [], [], []

    res = executar(
        cliente.table("historico_respostas")
        .select("id_questao, is_correct")
        .eq("id_usuario", id_usuario)
        .limit(LIMITE_HISTORICO)
    )
    dados = res.data if res and isinstance(res.data, list) else []

    respondidas = [item["id_questao"] for item in dados]
    acertos = [item["id_questao"] for item in dados if item.get("is_correct") is True]
    erros = [item["id_questao"] for item in dados if item.get("is_correct") is False]
    return respondidas, acertos, erros


def aplicar_filtros_questoes(
    query,
    filtros,
    *,
    historico=None,
    id_usuario=None,
    cliente=None,
    executar=None,
):
    """Aplica os filtros normalizados sobre a view `view_questoes_completa`.

    `historico` pode ser pré-carregado (a tela de Questões já o usa para os
    badges de acerto/erro); quando ausente e necessário, é buscado aqui.
    """
    status = filtros.get("status", "todas")

    if status != "todas" and historico is None:
        historico = carregar_historico_respostas(
            id_usuario, cliente=cliente, executar=executar
        )

    ids_respondidos, ids_acertos, ids_erros = historico or ([], [], [])

    if status == "nao_respondidas" and ids_respondidos:
        query = query.not_.in_("id_questao", ids_respondidos)
    elif status == "respondidas":
        if ids_respondidos:
            query = query.in_("id_questao", ids_respondidos)
        else:
            query = query.eq("id_questao", 0)
    elif status == "acertos":
        if ids_acertos:
            query = query.in_("id_questao", ids_acertos)
        else:
            query = query.eq("id_questao", 0)
    elif status == "erros":
        if ids_erros:
            query = query.in_("id_questao", ids_erros)
        else:
            query = query.eq("id_questao", 0)

    if filtros.get("id_questao"):
        query = query.eq("id_questao", int(filtros["id_questao"]))
    if filtros.get("id_materia"):
        query = query.in_("id_materia", filtros["id_materia"])
    query = aplicar_filtro_hierarquico(
        query,
        "id_topico",
        filtros.get("id_topico"),
        "id_subtopico",
        filtros.get("id_subtopico"),
    )
    if filtros.get("id_banca"):
        query = query.in_("id_banca", filtros["id_banca"])
    query = aplicar_filtro_hierarquico(
        query,
        "id_orgao",
        filtros.get("id_orgao"),
        "id_cargo",
        filtros.get("id_cargo"),
    )
    if filtros.get("ano"):
        query = query.in_("ano", filtros["ano"])
    if filtros.get("id_nivel"):
        query = query.in_("id_nivel", filtros["id_nivel"])
    if filtros.get("tipo_questao"):
        query = query.in_("tipo_questao", filtros["tipo_questao"])
    if filtros.get("tag"):
        condicoes = []
        for tag in filtros["tag"]:
            # Questões antigas só usam o fallback quando ``tags`` é NULL. Um
            # array vazio não contém a tag e não reaproveita a coluna legada.
            condicoes.extend((
                f"tags.cs.{{{tag}}}",
                f"and(tags.is.null,tag.eq.{tag})",
            ))
        query = query.or_(",".join(condicoes))

    return query


def contar_questoes(
    filtros,
    *,
    historico=None,
    id_usuario=None,
    cliente=None,
    executar=None,
):
    """Conta questões publicadas com `HEAD` + count exato (sem baixar linhas)."""
    cliente, executar = _deps(cliente, executar)
    query = (
        cliente.table("view_questoes_completa")
        .select("id_questao", count=CountMethod.exact, head=True)
        .eq("status", "publicada")
    )
    query = aplicar_filtros_questoes(
        query,
        filtros,
        historico=historico,
        id_usuario=id_usuario,
        cliente=cliente,
        executar=executar,
    )
    res = executar(query)
    return int(res.count or 0)


def selecionar_ids_questoes(
    filtros,
    *,
    limite=None,
    ordem="padrao",
    historico=None,
    id_usuario=None,
    cliente=None,
    executar=None,
):
    """Seleciona apenas os IDs necessários para o caderno, já ordenados."""
    cliente, executar = _deps(cliente, executar)
    query = (
        cliente.table("view_questoes_completa")
        .select("id_questao")
        .eq("status", "publicada")
    )
    query = aplicar_filtros_questoes(
        query,
        filtros,
        historico=historico,
        id_usuario=id_usuario,
        cliente=cliente,
        executar=executar,
    )
    query = query.order("ordem_aleatoria" if ordem == "aleatoria" else "id_questao")
    if limite is not None:
        query = query.limit(int(limite))

    res = executar(query)
    linhas = res.data if res and isinstance(res.data, list) else []
    return [
        int(linha["id_questao"])
        for linha in linhas
        if isinstance(linha, dict) and linha.get("id_questao") is not None
    ]
