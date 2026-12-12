"""Retomada do estudo em cadernos.

O progresso é a **primeira questão ainda não respondida** na ordem gravada em
`caderno_questoes.ordem`. Quando todas foram respondidas, a retomada aponta
para a última questão (fim do caderno). O ponteiro fica em
`cadernos.progresso_questao_id` e é apenas um cache: a cada abertura o servidor
recalcula a posição a partir do histórico, corrigindo respostas feitas em outra
tela e questões removidas do caderno.

Este módulo não importa rotas/Flask: recebe o cliente Supabase e a função de
execução por parâmetro, o que mantém os testes existentes (que fazem patch em
`rotas.caderno.supabase`) funcionando e permite reutilizar a lógica na rota de
resposta.
"""

from math import ceil
from uuid import UUID


QUESTOES_POR_PAGINA = 10


def _normalizar_id(valor):
    """Converte IDs do PostgREST/formulário em inteiro positivo; senão, None."""
    if isinstance(valor, bool) or valor is None:
        return None
    try:
        numero = int(valor)
    except (TypeError, ValueError, OverflowError):
        return None
    return numero if numero > 0 else None


def normalizar_id_caderno(valor):
    """Aceita apenas UUID canônico; qualquer outro valor vira ``None``."""
    if not isinstance(valor, str):
        return None
    texto = valor.strip()
    if not texto:
        return None
    try:
        return str(UUID(texto))
    except (ValueError, AttributeError, TypeError):
        return None


def _erro_coluna_id_caderno(erro):
    texto = str(erro).lower()
    return (
        "id_caderno" in texto
        or "42703" in texto
        or "pgrst204" in texto
    )


def questao_pertence_ao_caderno(
    *, cliente, executar, id_caderno, id_usuario, id_questao
):
    """Confirma que a questão está vinculada a um caderno do próprio aluno.

    O vínculo em ``caderno_questoes`` carrega ``id_usuario``; consultar os dois
    juntos impede que um UUID de caderno alheio seja gravado no histórico. A
    consulta também é a barreira de ownership do RLS.
    """
    caderno = normalizar_id_caderno(id_caderno)
    questao = _normalizar_id(id_questao)
    if caderno is None or questao is None:
        return False

    try:
        resultado = executar(
            cliente.table("caderno_questoes")
            .select("id_questao")
            .eq("id_caderno", caderno)
            .eq("id_usuario", id_usuario)
            .eq("id_questao", questao)
            .limit(1)
        )
    except Exception as e:
        print(f"⚠️ Erro ao validar questão no caderno: {e}")
        return False

    return bool(resultado and isinstance(resultado.data, list) and resultado.data)


def normalizar_ids(valores):
    """Normaliza e deduplica IDs preservando a ordem recebida."""
    ids = []
    vistos = set()
    for valor in valores or []:
        identificador = _normalizar_id(valor)
        if identificador is not None and identificador not in vistos:
            vistos.add(identificador)
            ids.append(identificador)
    return ids


def calcular_retomada(ids_questoes, ids_respondidos):
    """Devolve ``(indice, id_questao)`` da próxima questão a estudar.

    A primeira não respondida vence qualquer cache: se o aluno respondeu de
    forma não sequencial, ele volta à lacuna mais antiga em vez de pular para
    onde o ponteiro salvo apontava. Quando todas foram respondidas, retoma a
    última questão (fim do caderno).
    """
    ids = normalizar_ids(ids_questoes)
    if not ids:
        return None, None

    respondidos = set(normalizar_ids(ids_respondidos))
    for indice, id_questao in enumerate(ids):
        if id_questao not in respondidos:
            return indice, id_questao

    return len(ids) - 1, ids[-1]


def pagina_da_questao(indice, por_pagina=QUESTOES_POR_PAGINA):
    """Página (1-based) que contém a questão no índice 0-based informado."""
    if indice is None or indice < 0 or por_pagina <= 0:
        return 1
    return indice // por_pagina + 1


def total_paginas(total_questoes, por_pagina=QUESTOES_POR_PAGINA):
    """Total de páginas, com piso de 1 para cadernos vazios."""
    if not total_questoes or total_questoes <= 0 or por_pagina <= 0:
        return 1
    return ceil(total_questoes / por_pagina)


def carregar_caderno_com_progresso(*, cliente, executar, id_caderno, id_usuario):
    """Lê nome + ponteiro do caderno; tolera a migration ainda não aplicada."""
    query = (
        cliente.table("cadernos")
        .select("nome_caderno, progresso_questao_id")
        .eq("id_caderno", id_caderno)
        .eq("id_usuario", id_usuario)
        .limit(1)
    )
    try:
        return executar(query)
    except Exception as e:
        texto = str(e)
        if "42703" not in texto and "progresso_questao_id" not in texto:
            raise
        print(
            "⚠️ Coluna progresso_questao_id ausente; aplique "
            "docs/migrations/caderno_progresso_retomada.sql."
        )
        return executar(
            cliente.table("cadernos")
            .select("nome_caderno")
            .eq("id_caderno", id_caderno)
            .eq("id_usuario", id_usuario)
            .limit(1)
        )


def carregar_ids_questoes_caderno(*, cliente, executar, id_caderno, id_usuario):
    """IDs na ordem de `caderno_questoes.ordem` (fallback sem a coluna)."""
    try:
        res = executar(
            cliente.table("caderno_questoes")
            .select("id_questao, ordem")
            .eq("id_caderno", id_caderno)
            .eq("id_usuario", id_usuario)
        )
        if res and isinstance(res.data, list):
            linhas = [
                item
                for item in res.data
                if isinstance(item, dict) and item.get("id_questao") is not None
            ]
            if any("ordem" in item for item in linhas):
                linhas.sort(
                    key=lambda item: (
                        item.get("ordem") is None,
                        item.get("ordem") or 0,
                    )
                )
            return [int(item["id_questao"]) for item in linhas]
    except Exception as e:
        texto = str(e)
        if "42703" not in texto and "ordem" not in texto.lower():
            raise
        print("⚠️ Coluna ordem ausente; aplique docs/migrations/caderno_filtros_ordem.sql.")

    res = executar(
        cliente.table("caderno_questoes")
        .select("id_questao")
        .eq("id_caderno", id_caderno)
        .eq("id_usuario", id_usuario)
    )
    return [
        int(item["id_questao"])
        for item in (res.data or [])
        if isinstance(item, dict) and item.get("id_questao") is not None
    ]


def carregar_historico_caderno(
    *, cliente, executar, id_caderno, id_usuario, ids_questoes
):
    """Devolve ``(respondidas, acertos, erros)`` do histórico do caderno.

    O filtro por ``id_caderno`` é o que isola a tentativa feita no caderno do
    histórico global usado pela página de questões. Uma questão pode ter sido
    respondida em outro caderno ou na página geral e isso não conta aqui.
    """
    ids = normalizar_ids(ids_questoes)
    caderno = normalizar_id_caderno(id_caderno)
    if not ids or caderno is None:
        return set(), [], []

    try:
        res = executar(
            cliente.table("historico_respostas")
            .select("id_questao, is_correct")
            .eq("id_usuario", str(id_usuario))
            .eq("id_caderno", caderno)
            .in_("id_questao", ids)
        )
    except Exception as e:
        if not _erro_coluna_id_caderno(e):
            raise
        print(
            "⚠️ Coluna id_caderno ausente; o caderno será tratado como sem "
            "respostas. Aplique docs/migrations/historico_respostas_id_caderno.sql."
        )
        return set(), [], []

    dados = res.data if res and isinstance(res.data, list) else []

    respondidas = set()
    acertos = []
    erros = []
    for item in dados:
        if not isinstance(item, dict):
            continue
        id_questao = _normalizar_id(item.get("id_questao"))
        if id_questao is None:
            continue
        respondidas.add(id_questao)
        if item.get("is_correct") is True:
            acertos.append(id_questao)
        elif item.get("is_correct") is False:
            erros.append(id_questao)
    return respondidas, acertos, erros


def atualizar_progresso_caderno(
    *, cliente, executar, id_caderno, id_usuario, progresso_questao_id
):
    """Persiste o ponteiro de retomada; falha de escrita não derruba a página."""
    try:
        executar(
            cliente.table("cadernos")
            .update({"progresso_questao_id": progresso_questao_id})
            .eq("id_caderno", id_caderno)
            .eq("id_usuario", id_usuario)
        )
        return True
    except Exception as e:
        texto = str(e)
        if "42703" in texto or "progresso_questao_id" in texto:
            print(
                "⚠️ Coluna progresso_questao_id ausente; aplique "
                "docs/migrations/caderno_progresso_retomada.sql."
            )
        else:
            print(f"⚠️ Erro ao salvar progresso do caderno: {e}")
        return False


def atualizar_progresso_apos_resposta(
    *, cliente, executar, id_caderno, id_usuario, questao_respondida
):
    """Recalcula e grava a retomada depois de uma resposta no caderno.

    Retorna ``False`` silenciosamente quando o payload não aponta para uma
    questão do próprio caderno — a resposta em si já foi registrada e não pode
    falhar por causa do progresso.
    """
    if not id_caderno:
        return False

    try:
        ids = carregar_ids_questoes_caderno(
            cliente=cliente,
            executar=executar,
            id_caderno=id_caderno,
            id_usuario=id_usuario,
        )
        alvo_respondido = _normalizar_id(questao_respondida)
        if alvo_respondido is None or alvo_respondido not in ids:
            return False

        respondidas, _, _ = carregar_historico_caderno(
            cliente=cliente,
            executar=executar,
            id_caderno=id_caderno,
            id_usuario=id_usuario,
            ids_questoes=ids,
        )
        _, proxima = calcular_retomada(ids, respondidas)
        if proxima is None:
            return False
        return atualizar_progresso_caderno(
            cliente=cliente,
            executar=executar,
            id_caderno=id_caderno,
            id_usuario=id_usuario,
            progresso_questao_id=proxima,
        )
    except Exception as e:
        print(f"⚠️ Erro ao recalcular progresso do caderno: {e}")
        return False
