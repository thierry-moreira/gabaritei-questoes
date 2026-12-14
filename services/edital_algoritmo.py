"""Funções puras do motor adaptativo do Edital em Questões v2.

Este módulo não importa Flask, Supabase nem o repositório. Ele recebe números
e dicionários já carregados e devolve decisões explicáveis. Os efeitos de
aleatoriedade e de tempo são injetáveis (`rng` e `agora`) para que os testes
sejam determinísticos.

Convenções:
* percentuais são devolvidos em 0..100, como no dashboard atual;
* pesos manuais usam a mesma escala da incidência (0..100);
* listas de questões usam `id_questao` como chave;
* listas de matérias/tópicos aceitam a chave indicada em `chave=`.
"""

from __future__ import annotations

import math
import random
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping, Sequence

from services import edital_config as cfg


# ---------------------------------------------------------------------------
# Utilitários numéricos e de data
# ---------------------------------------------------------------------------
def _numero(valor: Any, padrao: float = 0.0) -> float:
    if isinstance(valor, bool) or valor is None:
        return padrao
    try:
        numero = float(valor)
    except (TypeError, ValueError, OverflowError):
        return padrao
    if not math.isfinite(numero):
        return padrao
    return numero


def _inteiro(valor: Any, padrao: int = 0) -> int:
    if isinstance(valor, bool) or valor is None:
        return padrao
    try:
        numero = int(valor)
    except (TypeError, ValueError, OverflowError):
        return padrao
    return numero


def _limitar(valor: float, minimo: float, maximo: float) -> float:
    return max(minimo, min(maximo, valor))


def _copiar_itens(itens: Iterable[Mapping[str, Any]] | None) -> list[dict]:
    return [dict(item) for item in (itens or []) if isinstance(item, Mapping)]


def percentual(parte: Any, total: Any) -> float:
    """Percentual de 0 a 100; zero quando o total é desconhecido ou inválido."""
    total_num = _numero(total)
    if total_num <= 0:
        return 0.0
    parte_num = _limitar(_numero(parte), 0.0, total_num)
    return round(100.0 * parte_num / total_num, 2)


def normalizar_datetime(valor: Any) -> datetime | None:
    """Converte ISO-8601/datetime em UTC; devolve None quando inválido.

    Datas sem fuso são tratadas como UTC, que é o padrão do banco.
    """
    if valor is None:
        return None
    if isinstance(valor, datetime):
        data = valor
    else:
        texto = str(valor).strip()
        if not texto:
            return None
        if texto.endswith("Z"):
            texto = texto[:-1] + "+00:00"
        try:
            data = datetime.fromisoformat(texto)
        except (TypeError, ValueError):
            return None
    if data.tzinfo is None:
        data = data.replace(tzinfo=timezone.utc)
    return data.astimezone(timezone.utc)


def _agora_utc(agora: Any = None) -> datetime:
    return normalizar_datetime(agora) or datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Incidência histórica e importância
# ---------------------------------------------------------------------------
def share_laplace(
    contagens: Sequence[Any], alfa: float = cfg.LAPLACE_ALFA
) -> list[float]:
    """Participação percentual com suavização de Laplace.

    Fórmula: ``(n_i + alfa) / (soma + alfa * quantidade) * 100``. A suavização
    evita que tópicos sem questões no banco fiquem com peso zero e permite que
    um tópico novo ainda seja estudado.
    """
    contagens = [max(0.0, _numero(valor)) for valor in (contagens or [])]
    if not contagens:
        return []

    alfa = max(0.0, _numero(alfa, cfg.LAPLACE_ALFA))
    denominador = sum(contagens) + alfa * len(contagens)
    if denominador <= 0:
        return [0.0 for _ in contagens]
    return [round(100.0 * (valor + alfa) / denominador, 2) for valor in contagens]


def _peso_manual(valor: Any) -> float:
    if isinstance(valor, bool) or valor is None:
        raise ValueError("peso manual inválido")
    try:
        numero = float(valor)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("peso manual inválido") from exc
    if not math.isfinite(numero) or numero < 0:
        raise ValueError("peso manual inválido")
    return numero


def normalizar_importancias(
    itens: Sequence[Mapping[str, Any]],
    *,
    chave: str = "id",
    alfa: float = cfg.LAPLACE_ALFA,
) -> list[dict]:
    """Normaliza pesos manuais e incidência em um único grau de 0 a 100.

    Cada item pode trazer `peso_manual` (opcional) e `incidencia` (contagem).
    Quando o peso manual existe, ele sobrescreve a incidência daquele item.
    Depois, todos os valores brutos são normalizados para somar 100.
    """
    itens = _copiar_itens(itens)
    if not itens:
        return []

    contagens = [item.get("incidencia", 0) for item in itens]
    shares = share_laplace(contagens, alfa)
    todos_sem_incidencia = all(_numero(valor) <= 0 for valor in contagens)

    brutos: list[float] = []
    origens: list[str] = []
    for item, share in zip(itens, shares):
        manual = item.get("peso_manual")
        if manual is not None:
            brutos.append(_peso_manual(manual))
            origens.append("manual")
        else:
            brutos.append(share)
            origens.append("uniforme" if todos_sem_incidencia else "incidencia")

    total = sum(brutos)
    if total <= 0:
        tem_manual = any(item.get("peso_manual") is not None for item in itens)
        if tem_manual:
            importancias = [0.0 for _ in itens]
        else:
            importancias = [round(100.0 / len(itens), 2) for _ in itens]
    else:
        importancias = [round(100.0 * bruto / total, 2) for bruto in brutos]
        diferenca = round(100.0 - sum(importancias), 2)
        if abs(diferenca) >= 0.01:
            maior = max(range(len(importancias)), key=lambda i: importancias[i])
            importancias[maior] = round(importancias[maior] + diferenca, 2)

    resultado = []
    for item, share, bruto, origem, importancia in zip(
        itens, shares, brutos, origens, importancias
    ):
        novo = dict(item)
        novo["incidencia_share"] = share
        novo["origem_peso"] = origem
        novo["importancia"] = importancia
        novo["_bruto_importancia"] = bruto
        resultado.append(novo)
    return resultado


# ---------------------------------------------------------------------------
# Revisão espaçada
# ---------------------------------------------------------------------------
def situacao_revisao(
    ultima_tentativa_em: Any,
    ultima_correta: bool | None,
    *,
    agora: Any = None,
    intervalo_erro_dias: int = cfg.INTERVALO_REVISAO_ERRO_DIAS,
    intervalo_retencao_dias: int = cfg.INTERVALO_RETENCAO_ACERTO_DIAS,
) -> dict:
    """Classifica a última tentativa em `inedita`, `em_dia` ou `revisao`."""
    data = normalizar_datetime(ultima_tentativa_em)
    if data is None:
        return {"estado": "inedita", "dias": None, "vencida": False}

    agora_data = _agora_utc(agora)
    segundos = max(0.0, (agora_data - data).total_seconds())
    dias = int(segundos // 86400)

    intervalo = (
        _inteiro(intervalo_retencao_dias, cfg.INTERVALO_RETENCAO_ACERTO_DIAS)
        if ultima_correta is True
        else _inteiro(intervalo_erro_dias, cfg.INTERVALO_REVISAO_ERRO_DIAS)
    )
    intervalo = max(0, intervalo)
    vencida = dias >= intervalo
    return {
        "estado": "revisao" if vencida else "em_dia",
        "dias": dias,
        "vencida": vencida,
    }


# ---------------------------------------------------------------------------
# Meta dinâmica e estados do tópico
# ---------------------------------------------------------------------------
def calcular_meta_topico(
    resolvidas: Any,
    acertadas: Any,
    total_questoes: Any = None,
    *,
    meta_base: int = cfg.META_BASE,
    fator_desempenho: float = cfg.META_FATOR_DESEMPENHO,
    meta_minima: int = cfg.META_MINIMA,
    meta_maxima: int = cfg.META_MAXIMA,
    meta_topico_novo: int = cfg.META_TOPICO_NOVO,
) -> int:
    """Meta de questões do tópico, limitada pelo banco ainda não respondido.

    Mantém a fórmula legada ``10 + (100 - taxa) * 0,25`` quando há tentativas,
    mas nunca pede mais questões do que restam no banco do tópico. Tópico sem
    questões publicadas devolve meta zero.
    """
    resolvidas = max(0, _inteiro(resolvidas))
    acertadas = min(resolvidas, max(0, _inteiro(acertadas)))
    total = None if total_questoes is None else max(0, _inteiro(total_questoes))

    if total is not None and total <= 0:
        return 0

    if resolvidas <= 0:
        meta = max(0, _inteiro(meta_topico_novo))
    else:
        taxa = 100.0 * acertadas / resolvidas
        meta = int(round(meta_base + (100.0 - taxa) * fator_desempenho))
        meta = max(_inteiro(meta_minima), min(_inteiro(meta_maxima), meta))

    if total is not None:
        restantes = max(0, total - resolvidas)
        meta = min(meta, restantes)
    return max(0, meta)


def estado_topico(
    resolvidas: Any,
    acertadas: Any,
    total_questoes: Any,
    *,
    limiar_dominio: float = cfg.LIMIAR_DOMINIO,
    minimo_resolvidas_dominio: int = cfg.MINIMO_RESOLVIDAS_DOMINIO,
    cobertura_minima_dominio: float = cfg.COBERTURA_MINIMA_DOMINIO,
) -> dict:
    """Estado pedagógico do tópico, separando domínio de banco esgotado.

    `dominado` exige acurácia, um mínimo de questões respondidas e cobertura
    mínima do banco. `banco_esgotado` apenas indica que todas as questões
    publicadas do tópico já foram vistas ao menos uma vez.
    """
    total = max(0, _inteiro(total_questoes))
    resolvidas = max(0, _inteiro(resolvidas))
    if total > 0:
        resolvidas = min(resolvidas, total)
    acertadas = min(resolvidas, max(0, _inteiro(acertadas)))

    taxa = round(100.0 * acertadas / resolvidas, 2) if resolvidas else 0.0
    cobertura = percentual(resolvidas, total)
    limiar = _limitar(_numero(limiar_dominio, cfg.LIMIAR_DOMINIO), 0.0, 1.0)

    minimo = max(0, _inteiro(minimo_resolvidas_dominio))
    if total > 0:
        minimo = min(minimo, total)

    cobertura_minima = _limitar(
        _numero(cobertura_minima_dominio, cfg.COBERTURA_MINIMA_DOMINIO),
        0.0,
        100.0,
    )
    dominado = (
        resolvidas >= minimo
        and taxa >= limiar * 100.0
        and (total <= 0 or cobertura >= cobertura_minima)
    )
    banco_esgotado = total > 0 and resolvidas >= total

    if total <= 0:
        estado = "sem_questoes"
    elif dominado:
        estado = "dominado"
    elif banco_esgotado:
        estado = "banco_esgotado"
    elif resolvidas <= 0:
        estado = "sem_tentativas"
    else:
        estado = "em_estudo"

    return {
        "resolvidas": resolvidas,
        "acertadas": acertadas,
        "total_questoes": total,
        "taxa": taxa,
        "cobertura": cobertura,
        "dominado": dominado,
        "banco_esgotado": banco_esgotado,
        "estado": estado,
        "meta": calcular_meta_topico(resolvidas, acertadas, total),
    }


def percentual_conclusao(resolvidas: Any, total_questoes: Any) -> float:
    """Percentual real de conclusão do banco (questões vistas / total)."""
    return percentual(resolvidas, total_questoes)


def rotulo_prioridade(importancia: Any) -> str:
    """Faixa visual da importância normalizada."""
    valor = _numero(importancia)
    if valor >= cfg.LIMIAR_PRIORIDADE_ALTA:
        return "alta"
    if valor >= cfg.LIMIAR_PRIORIDADE_MEDIA:
        return "media"
    return "baixa"


# ---------------------------------------------------------------------------
# Distribuição de unidades com cotas e capacidades
# ---------------------------------------------------------------------------
def _distribuir_unidades(
    pesos: Sequence[Any], vagas: Any, capacidades: Sequence[Any]
) -> list[int]:
    """Distribui `vagas` unidades de forma proporcional, respeitando tetos.

    Usa smooth weighted round-robin: a cada rodada soma o peso de cada
    candidato ativo, escolhe o maior acumulado e subtrai o total. O resultado
    é determinístico e intercalado, sem blocos. Pesos não positivos valem 1.
    """
    pesos = list(pesos or [])
    capacidades = [max(0, _inteiro(valor)) for valor in (capacidades or [])]
    quantidade = len(capacidades)
    if quantidade == 0:
        return []

    quotas = [0] * quantidade
    acumulado = [0.0] * quantidade
    total = min(max(0, _inteiro(vagas)), sum(capacidades))

    for _ in range(total):
        ativos = [
            indice
            for indice in range(quantidade)
            if quotas[indice] < capacidades[indice]
        ]
        if not ativos:
            break

        efetivos = []
        for indice in ativos:
            peso = _numero(pesos[indice]) if indice < len(pesos) else 0.0
            if peso <= 0:
                peso = 1.0
            acumulado[indice] += peso
            efetivos.append((indice, peso))

        soma = sum(peso for _, peso in efetivos)
        escolhido = max(
            efetivos, key=lambda par: (acumulado[par[0]], par[1], -par[0])
        )[0]
        quotas[escolhido] += 1
        acumulado[escolhido] -= soma

    return quotas


def distribuir_cotas(
    itens: Sequence[Mapping[str, Any]],
    total_vagas: Any,
    *,
    chave: str = "id",
    minimo_por_materia: int = cfg.COTA_MINIMA_POR_MATERIA,
    fator_desempenho: float = cfg.FATOR_DESEMPENHO_COTA,
    fator_cobertura: float = cfg.FATOR_COBERTURA_COTA,
) -> list[dict]:
    """Cotas inteiras por matéria para um ciclo de estudo.

    O score combina importância normalizada, fragilidade (menor taxa) e
    cobertura (menor percentual visto). Matérias concluídas ou sem questões
    ficam elegíveis a zero. Uma cota mínima garante presença das matérias com
    banco disponível; o restante é proporcional ao score.
    """
    itens = _copiar_itens(itens)
    if not itens:
        return []

    fator_desempenho = _limitar(_numero(fator_desempenho), 0.0, 1.0)
    fator_cobertura = _limitar(_numero(fator_cobertura), 0.0, 1.0)

    preparados = []
    for indice, item in enumerate(itens):
        capacidade = max(0, _inteiro(item.get("capacidade")))
        taxa = _limitar(_numero(item.get("taxa")), 0.0, 100.0)
        cobertura = _limitar(_numero(item.get("cobertura")), 0.0, 100.0)
        importancia = max(0.0, _numero(item.get("importancia")))
        elegivel = bool(item.get("elegivel", True)) and capacidade > 0

        peso_desempenho = (1.0 - fator_desempenho) + fator_desempenho * (
            1.0 - taxa / 100.0
        )
        peso_cobertura = (1.0 - fator_cobertura) + fator_cobertura * (
            1.0 - cobertura / 100.0
        )
        score = (
            round(importancia * peso_desempenho * peso_cobertura, 6)
            if elegivel
            else 0.0
        )

        novo = dict(item)
        novo.update(
            {
                "cota": 0,
                "score_cota": score,
                "capacidade": capacidade,
                "elegivel": elegivel,
                f"_{chave}": item.get(chave),
            }
        )
        preparados.append((indice, novo))

    alvo = min(
        max(0, _inteiro(total_vagas)),
        sum(item["capacidade"] for _, item in preparados if item["elegivel"]),
    )
    if alvo <= 0:
        return [item for _, item in preparados]

    minimo = max(0, _inteiro(minimo_por_materia))
    if minimo > 0:
        ordem = sorted(
            [par for par in preparados if par[1]["elegivel"]],
            key=lambda par: (
                -par[1]["score_cota"],
                -_numero(par[1].get("importancia")),
                str(par[1].get(chave)),
                par[0],
            ),
        )
        restante = alvo
        for _, item in ordem:
            if restante <= 0:
                break
            cota = min(minimo, item["capacidade"])
            item["cota"] = cota
            restante -= cota

    restante = alvo - sum(item["cota"] for _, item in preparados)
    extras = _distribuir_unidades(
        [item["score_cota"] for _, item in preparados],
        restante,
        [item["capacidade"] - item["cota"] for _, item in preparados],
    )
    for (_, item), extra in zip(preparados, extras):
        item["cota"] += extra

    for _, item in preparados:
        item.pop(f"_{chave}", None)
    return [item for _, item in preparados]


# ---------------------------------------------------------------------------
# Sessão mista questão a questão
# ---------------------------------------------------------------------------
def _combina_foco(item: Mapping[str, Any], foco: Mapping[str, Any] | None) -> bool:
    if not foco:
        return True
    for campo in ("id_materia", "id_topico"):
        esperado = foco.get(campo)
        if esperado is None:
            continue
        if _inteiro(item.get(campo), -1) != _inteiro(esperado, -1):
            return False
    return True


def _ordenar_candidatos(
    itens: list[dict], papel: str, rng: random.Random
) -> list[dict]:
    """Ordena por urgência e usa `rng` apenas para desempatar."""
    ordenados = []
    for item in itens:
        prioridade = _numero(item.get("prioridade_base"))
        aleatorio = rng.random()
        if papel == "revisao":
            ultima = normalizar_datetime(item.get("ultima_tentativa_em"))
            chave_data = ultima.timestamp() if ultima is not None else 0.0
            chave = (chave_data, -prioridade, aleatorio)
        else:
            chave = (-prioridade, aleatorio)
        ordenados.append((chave, item))
    ordenados.sort(key=lambda par: par[0])
    return [item for _, item in ordenados]


def montar_sessao_mista(
    prioridade: Sequence[Mapping[str, Any]] | None,
    revisao: Sequence[Mapping[str, Any]] | None,
    cobertura: Sequence[Mapping[str, Any]] | None,
    tamanho: Any,
    *,
    proporcoes: Sequence[Any] = (
        cfg.PROPORCAO_PRIORIDADE,
        cfg.PROPORCAO_REVISAO,
        cfg.PROPORCAO_COBERTURA,
    ),
    foco: Mapping[str, Any] | None = None,
    rng: random.Random | None = None,
) -> list[dict]:
    """Monta a sessão 60/20/20, intercalando os papéis questão a questão.

    As listas de entrada vêm da RPC `fn_edital_pool` e já trazem os sinais de
    prioridade. Papéis são exclusivos no banco; se um item repetir, ele fica no
    primeiro papel (prioridade > revisão > cobertura). Quando um papel não tem
    candidatos suficientes, os demais absorvem as vagas proporcionalmente.
    """
    tamanho = max(0, _inteiro(tamanho))
    if tamanho <= 0:
        return []

    rng = rng or random.Random()
    papeis = ("prioridade", "revisao", "cobertura")

    proporcoes = list(proporcoes or ())
    if len(proporcoes) != len(papeis):
        proporcoes = [
            cfg.PROPORCAO_PRIORIDADE,
            cfg.PROPORCAO_REVISAO,
            cfg.PROPORCAO_COBERTURA,
        ]
    proporcoes = [max(0.0, _numero(valor)) for valor in proporcoes]
    soma_proporcoes = sum(proporcoes)
    if soma_proporcoes <= 0:
        proporcoes = [
            cfg.PROPORCAO_PRIORIDADE,
            cfg.PROPORCAO_REVISAO,
            cfg.PROPORCAO_COBERTURA,
        ]
        soma_proporcoes = sum(proporcoes)
    proporcoes = [valor / soma_proporcoes for valor in proporcoes]

    brutos = {
        "prioridade": _copiar_itens(prioridade),
        "revisao": _copiar_itens(revisao),
        "cobertura": _copiar_itens(cobertura),
    }

    # Filtro de foco e remoção de repetidos entre papéis.
    vistos: set[int] = set()
    buckets: dict[str, list[dict]] = {}
    for papel in papeis:
        filtrados = [
            item for item in brutos[papel] if _combina_foco(item, foco)
        ]
        unicos = []
        for item in filtrados:
            id_questao = _inteiro(item.get("id_questao"), 0)
            if id_questao <= 0 or id_questao in vistos:
                continue
            vistos.add(id_questao)
            novo = dict(item)
            novo["id_questao"] = id_questao
            unicos.append(novo)
        buckets[papel] = _ordenar_candidatos(unicos, papel, rng)

    capacidades = [len(buckets[papel]) for papel in papeis]
    total = min(tamanho, sum(capacidades))
    if total <= 0:
        return []

    cotas = _distribuir_unidades(proporcoes, total, capacidades)
    restantes = dict(zip(papeis, cotas))
    pesos_intercalacao = {
        papel: (cotas[indice] if cotas[indice] > 0 else 1.0)
        for indice, papel in enumerate(papeis)
    }
    acumulado = {papel: 0.0 for papel in papeis}
    indices = {papel: 0 for papel in papeis}

    sessao: list[dict] = []
    for _ in range(sum(cotas)):
        ativos = [papel for papel in papeis if restantes[papel] > 0]
        if not ativos:
            break

        efetivos = [(papel, pesos_intercalacao[papel]) for papel in ativos]
        soma = sum(peso for _, peso in efetivos)
        for papel, peso in efetivos:
            acumulado[papel] += peso

        escolhido = max(
            efetivos,
            key=lambda par: (
                acumulado[par[0]],
                par[1],
                -papeis.index(par[0]),
            ),
        )[0]
        acumulado[escolhido] -= soma

        item = dict(buckets[escolhido][indices[escolhido]])
        item["papel"] = escolhido
        sessao.append(item)
        indices[escolhido] += 1
        restantes[escolhido] -= 1

    return sessao

