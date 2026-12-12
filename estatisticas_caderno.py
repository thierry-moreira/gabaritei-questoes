"""Estatísticas agregadas de um caderno de questões.

A fonte de verdade é ``historico_respostas`` filtrado por ``id_caderno``. Cada
tentativa feita dentro do caderno recebe esse vínculo; respostas da página geral
ficam com ``id_caderno`` nulo e não contaminam as estatísticas do caderno. Uma
questão pode ter várias tentativas; a situação atual (acerto/erro) usa sempre a
**tentativa mais recente** (``criado_em``; ``id_historico`` desempata).
"Respondidas" são IDs distintos com pelo menos uma tentativa no caderno.

Regras de cálculo:
* percentual de acerto nas respondidas = acertos / respondidas;
* percentual de acerto no total = acertos / total de questões do caderno;
* relevância de um tópico/subtópico = questões do grupo / total do caderno;
* tempo médio por questão = média das tentativas com tempo medido;
* tempo médio do grupo = média dos tempos médios das questões do grupo, para
  não dar peso excessivo a questões com muitas tentativas.

Este módulo não importa Flask: recebe o cliente Supabase e a função de execução
por parâmetro, no mesmo padrão de ``progresso_caderno.py``.
"""

from collections import OrderedDict

from progresso_caderno import (
    QUESTOES_POR_PAGINA,
    normalizar_id_caderno,
    normalizar_ids,
)

MAX_TEMPO_RESPOSTA_MS = 86_400_000  # 24 h: mesmo teto da CHECK do banco.
LOTE_CONSULTA = 100

_COLUNAS_HISTORICO = "id_historico, id_questao, is_correct, criado_em"
_COLUNAS_METADADOS = (
    "id_questao, id_topico, nome_topico, id_subtopico, id_materia, nome_materia"
)


def _dados(resultado):
    """Lista de linhas de uma resposta PostgREST, tolerando formatos vazios."""
    dados = getattr(resultado, "data", None)
    return dados if isinstance(dados, list) else []


def _id_positivo(valor):
    if isinstance(valor, bool) or valor is None:
        return None
    try:
        numero = int(valor)
    except (TypeError, ValueError, OverflowError):
        return None
    return numero if numero > 0 else None


def _texto(valor):
    return str(valor).strip() if valor is not None else ""


def normalizar_tempo_resposta_ms(valor):
    """Normaliza o tempo recebido do frontend; ``None`` quando inválido."""
    if isinstance(valor, bool) or valor is None:
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError, OverflowError):
        return None
    if numero != numero or numero <= 0 or numero > MAX_TEMPO_RESPOSTA_MS:
        return None
    return int(round(numero))


def _normalizar_tempo_gravado(valor):
    """Aceita apenas inteiros positivos já persistidos, sem arredondar lixo."""
    if isinstance(valor, bool) or valor is None:
        return None
    try:
        numero = int(valor)
    except (TypeError, ValueError, OverflowError):
        return None
    return numero if 0 < numero <= MAX_TEMPO_RESPOSTA_MS else None


def _percentual(parte, total):
    if not total or total <= 0:
        return None
    return round(100.0 * parte / total, 1)


def _media(valores):
    valores = [valor for valor in valores if valor is not None]
    if not valores:
        return None
    return int(round(sum(valores) / len(valores)))


def formatar_percentual(valor):
    """Formata 75.0 como ``75%`` e 75.5 como ``75,5%`` (pt-BR)."""
    if valor is None:
        return "—"
    if abs(valor - round(valor)) < 0.05:
        return f"{int(round(valor))}%"
    return f"{valor:.1f}".replace(".", ",") + "%"


def formatar_tempo(ms):
    """Formata milissegundos em uma duração curta e legível."""
    ms = _normalizar_tempo_gravado(ms)
    if ms is None:
        return "—"

    segundos = max(1, int(round(ms / 1000)))
    if segundos < 60:
        return f"{segundos} s"

    minutos, segundos = divmod(segundos, 60)
    if minutos < 60:
        return f"{minutos} min {segundos:02d} s"

    horas, minutos = divmod(minutos, 60)
    return f"{horas} h {minutos:02d} min"


def _lotes(valores, tamanho=LOTE_CONSULTA):
    for inicio in range(0, len(valores), tamanho):
        yield valores[inicio:inicio + tamanho]


def _erro_coluna_id_caderno(erro):
    texto = str(erro).lower()
    return (
        "id_caderno" in texto
        or "42703" in texto
        or "pgrst204" in texto
    )


def carregar_metadados_questoes(*, cliente, executar, ids_questoes):
    """Tópico/subtópico/matéria de cada questão; falha degrada para "Sem tópico"."""
    metadados = {}
    for lote in _lotes(ids_questoes):
        try:
            resultado = executar(
                cliente.table("view_questoes_completa")
                .select(_COLUNAS_METADADOS)
                .in_("id_questao", lote)
            )
        except Exception as e:
            print(f"⚠️ Erro ao carregar metadados das questões do caderno: {e}")
            continue

        for item in _dados(resultado):
            if not isinstance(item, dict):
                continue
            id_questao = _id_positivo(item.get("id_questao"))
            if id_questao is not None:
                metadados[id_questao] = item
    return metadados


def carregar_nomes_subtopicos(*, cliente, executar, metadados):
    """Nomes de subtópicos a partir da tabela `subtopicos`.

    A view não expõe `nome_subtopico`; buscamos apenas os IDs presentes nas
    questões do caderno, em lotes. Falha de leitura não derruba a página.
    """
    ids = []
    vistos = set()
    for item in (metadados or {}).values():
        id_subtopico = _id_positivo(item.get("id_subtopico"))
        if id_subtopico is not None and id_subtopico not in vistos:
            vistos.add(id_subtopico)
            ids.append(id_subtopico)

    nomes = {}
    for lote in _lotes(ids):
        try:
            resultado = executar(
                cliente.table("subtopicos")
                .select("id_subtopico, nome_subtopico")
                .in_("id_subtopico", lote)
            )
        except Exception as e:
            print(f"⚠️ Erro ao carregar nomes de subtópicos: {e}")
            continue

        for item in _dados(resultado):
            if not isinstance(item, dict):
                continue
            id_subtopico = _id_positivo(item.get("id_subtopico"))
            nome = _texto(item.get("nome_subtopico"))
            if id_subtopico is not None and nome:
                nomes[id_subtopico] = nome
    return nomes


def carregar_tentativas(
    *, cliente, executar, id_usuario, id_caderno, ids_questoes
):
    """Tentativas feitas **dentro do caderno**, incluindo tempo se existir.

    O filtro por ``id_caderno`` é essencial: sem ele, respostas antigas da
    página geral marcariam questões do caderno que o aluno nunca respondeu ali.
    """
    caderno = normalizar_id_caderno(id_caderno)
    if caderno is None:
        return []

    tentativas = []
    tempo_disponivel = True

    for lote in _lotes(ids_questoes):
        while True:
            colunas = _COLUNAS_HISTORICO
            if tempo_disponivel:
                colunas = f"{colunas}, tempo_resposta_ms"

            try:
                resultado = executar(
                    cliente.table("historico_respostas")
                    .select(colunas)
                    .eq("id_usuario", str(id_usuario))
                    .eq("id_caderno", caderno)
                    .in_("id_questao", lote)
                )
                break
            except Exception as e:
                texto = str(e).lower()
                if "id_caderno" in texto and "tempo_resposta_ms" not in texto:
                    print(
                        "⚠️ Coluna id_caderno ausente; o caderno será tratado "
                        "como sem respostas. Aplique "
                        "docs/migrations/historico_respostas_id_caderno.sql."
                    )
                    return []
                if tempo_disponivel and (
                    "tempo_resposta_ms" in texto
                    or "42703" in texto
                    or "pgrst204" in texto
                ):
                    print(
                        "⚠️ Coluna tempo_resposta_ms ausente; aplique "
                        "docs/migrations/historico_respostas_tempo_resposta.sql."
                    )
                    tempo_disponivel = False
                    continue
                if _erro_coluna_id_caderno(e):
                    print(
                        "⚠️ Coluna id_caderno ausente; o caderno será tratado "
                        "como sem respostas. Aplique "
                        "docs/migrations/historico_respostas_id_caderno.sql."
                    )
                    return []
                raise

        tentativas.extend(
            item for item in _dados(resultado) if isinstance(item, dict)
        )
    return tentativas


def _chave_ordem_tentativa(item):
    criado_em = item.get("criado_em")
    return (
        criado_em is not None,
        str(criado_em) if criado_em is not None else "",
        str(item.get("id_historico") or ""),
    )


def _novo_grupo(id_grupo, nome, *, nome_topico=None):
    return {
        "id": id_grupo,
        "nome": nome,
        "nome_topico": nome_topico,
        "total": 0,
        "respondidas": 0,
        "acertos": 0,
        "tempos": [],
        "subtopicos": OrderedDict(),
    }


def _finalizar_grupo(grupo, total_caderno):
    acertos = grupo["acertos"]
    respondidas = grupo["respondidas"]
    percentual_respondidas = _percentual(acertos, respondidas)
    percentual_total = _percentual(acertos, total_caderno)
    relevancia = _percentual(grupo["total"], total_caderno)
    tempo_medio = _media(grupo["tempos"])

    finalizado = {
        "id": grupo["id"],
        "nome": grupo["nome"],
        "nome_topico": grupo.get("nome_topico"),
        "total": grupo["total"],
        "respondidas": respondidas,
        "acertos": acertos,
        "percentual_respondidas": percentual_respondidas,
        "percentual_respondidas_label": formatar_percentual(percentual_respondidas),
        "percentual_total": percentual_total,
        "percentual_total_label": formatar_percentual(percentual_total),
        "relevancia": relevancia,
        "relevancia_label": formatar_percentual(relevancia),
        "tempo_medio_ms": tempo_medio,
        "tempo_medio_label": formatar_tempo(tempo_medio),
        "amostras_tempo": len(grupo["tempos"]),
    }
    if grupo["subtopicos"]:
        finalizado["subtopicos"] = [
            _finalizar_grupo(subtopico, total_caderno)
            for subtopico in grupo["subtopicos"].values()
        ]
    return finalizado


def agregar_estatisticas(
    ids_questoes,
    metadados=None,
    nomes_subtopicos=None,
    tentativas=None,
):
    """Agrega estatísticas a partir de dados já carregados (função pura)."""
    ids = normalizar_ids(ids_questoes)
    metadados = metadados or {}
    nomes_subtopicos = nomes_subtopicos or {}
    tentativas = tentativas or []

    total = len(ids)
    if total == 0:
        return {
            "total_questoes": 0,
            "respondidas": 0,
            "nao_respondidas": 0,
            "acertos": 0,
            "erros": 0,
            "percentual_acerto_respondidas": None,
            "percentual_acerto_respondidas_label": "—",
            "percentual_acerto_total": None,
            "percentual_acerto_total_label": "—",
            "percentual_concluido": None,
            "percentual_concluido_label": "—",
            "tempo_medio_ms": None,
            "tempo_medio_label": "—",
            "amostras_tempo": 0,
            "questoes": [],
            "topicos": [],
        }

    ids_validos = set(ids)

    tentativas_por_questao = {}
    for item in tentativas:
        if not isinstance(item, dict):
            continue
        id_questao = _id_positivo(item.get("id_questao"))
        if id_questao is None or id_questao not in ids_validos:
            continue
        tentativas_por_questao.setdefault(id_questao, []).append(item)

    topicos = OrderedDict()
    questoes = []
    tempo_geral = []
    acertos = 0
    respondidas = 0

    for posicao, id_questao in enumerate(ids, start=1):
        meta = metadados.get(id_questao) or {}
        id_topico = _id_positivo(meta.get("id_topico"))
        nome_topico = _texto(meta.get("nome_topico")) or "Sem tópico"
        chave_topico = id_topico if id_topico is not None else "sem-topico"

        id_subtopico = _id_positivo(meta.get("id_subtopico"))
        nome_subtopico = (
            nomes_subtopicos.get(id_subtopico)
            or _texto(meta.get("nome_subtopico"))
            or "Sem subtópico"
        )
        chave_subtopico = (
            id_subtopico if id_subtopico is not None else "sem-subtopico"
        )

        topico = topicos.get(chave_topico)
        if topico is None:
            topico = _novo_grupo(chave_topico, nome_topico)
            topicos[chave_topico] = topico

        subtopico = topico["subtopicos"].get(chave_subtopico)
        if subtopico is None:
            subtopico = _novo_grupo(
                chave_subtopico,
                nome_subtopico,
                nome_topico=nome_topico,
            )
            topico["subtopicos"][chave_subtopico] = subtopico

        tentativas_questao = tentativas_por_questao.get(id_questao, [])
        ultima = (
            max(tentativas_questao, key=_chave_ordem_tentativa)
            if tentativas_questao
            else None
        )
        correta = ultima.get("is_correct") if ultima else None
        if not isinstance(correta, bool):
            correta = None
        respondida = ultima is not None

        tempos = [
            _normalizar_tempo_gravado(tentativa.get("tempo_resposta_ms"))
            for tentativa in tentativas_questao
        ]
        tempos = [tempo for tempo in tempos if tempo is not None]
        tempo_medio_questao = _media(tempos)
        if tempo_medio_questao is not None:
            tempo_geral.append(tempo_medio_questao)

        if respondida:
            respondidas += 1
        if correta is True:
            acertos += 1
            topico["acertos"] += 1
            subtopico["acertos"] += 1

        topico["total"] += 1
        subtopico["total"] += 1
        if respondida:
            topico["respondidas"] += 1
            subtopico["respondidas"] += 1
        if tempo_medio_questao is not None:
            topico["tempos"].append(tempo_medio_questao)
            subtopico["tempos"].append(tempo_medio_questao)

        questoes.append({
            "id_questao": id_questao,
            "posicao": posicao,
            "pagina": (posicao - 1) // QUESTOES_POR_PAGINA + 1,
            "respondida": respondida,
            "correta": correta,
            "tentativas": len(tentativas_questao),
            "tempo_medio_ms": tempo_medio_questao,
            "tempo_medio_label": formatar_tempo(tempo_medio_questao),
            "ultimo_tempo_ms": (
                _normalizar_tempo_gravado(ultima.get("tempo_resposta_ms"))
                if ultima
                else None
            ),
            "nome_topico": nome_topico,
            "nome_subtopico": nome_subtopico,
            "id_topico": id_topico,
            "id_subtopico": id_subtopico,
        })

    percentual_respondidas = _percentual(acertos, respondidas)
    percentual_total = _percentual(acertos, total)
    percentual_concluido = _percentual(respondidas, total)
    tempo_medio = _media(tempo_geral)

    return {
        "total_questoes": total,
        "respondidas": respondidas,
        "nao_respondidas": total - respondidas,
        "acertos": acertos,
        "erros": respondidas - acertos,
        "percentual_acerto_respondidas": percentual_respondidas,
        "percentual_acerto_respondidas_label": formatar_percentual(
            percentual_respondidas
        ),
        "percentual_acerto_total": percentual_total,
        "percentual_acerto_total_label": formatar_percentual(percentual_total),
        "percentual_concluido": percentual_concluido,
        "percentual_concluido_label": formatar_percentual(percentual_concluido),
        "tempo_medio_ms": tempo_medio,
        "tempo_medio_label": formatar_tempo(tempo_medio),
        "amostras_tempo": len(tempo_geral),
        "questoes": questoes,
        "topicos": [
            _finalizar_grupo(topico, total) for topico in topicos.values()
        ],
    }


def carregar_estatisticas_caderno(
    *, cliente, executar, id_usuario, id_caderno, ids_questoes
):
    """Carrega metadados/histórico do caderno e devolve as estatísticas."""
    ids = normalizar_ids(ids_questoes)
    if not ids:
        return agregar_estatisticas([], {}, {}, [])

    caderno = normalizar_id_caderno(id_caderno)
    if caderno is None:
        return agregar_estatisticas(ids, {}, {}, [])

    metadados = carregar_metadados_questoes(
        cliente=cliente, executar=executar, ids_questoes=ids
    )
    nomes_subtopicos = carregar_nomes_subtopicos(
        cliente=cliente, executar=executar, metadados=metadados
    )
    tentativas = carregar_tentativas(
        cliente=cliente,
        executar=executar,
        id_usuario=id_usuario,
        id_caderno=caderno,
        ids_questoes=ids,
    )
    return agregar_estatisticas(ids, metadados, nomes_subtopicos, tentativas)
