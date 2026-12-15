"""Motor puro do Edital em Questões v2 (sem I/O)."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

from services import edital_config as cfg


def _numero(valor: Any, padrao: float = 0.0) -> float:
    if isinstance(valor, bool) or valor is None:
        return padrao
    try:
        numero = float(valor)
    except (TypeError, ValueError, OverflowError):
        return padrao
    return numero if math.isfinite(numero) else padrao


def _inteiro(valor: Any, padrao: int = 0) -> int:
    if isinstance(valor, bool) or valor is None:
        return padrao
    try:
        return int(valor)
    except (TypeError, ValueError, OverflowError):
        return padrao


def _id(item: Mapping[str, Any]) -> int:
    return _inteiro(item.get("id_materia", item.get("id")))


def _normalizar(valores: Mapping[int, float]) -> dict[int, float]:
    total = sum(max(0.0, valor) for valor in valores.values())
    if total <= 0:
        return {chave: 1.0 / len(valores) for chave in valores} if valores else {}
    return {chave: max(0.0, valor) / total for chave, valor in valores.items()}


def normalizar_datetime(valor: Any) -> datetime | None:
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


def _agora(valor: Any) -> datetime:
    data = normalizar_datetime(valor)
    if data is None:
        raise ValueError("agora deve ser informado e válido")
    return data


@dataclass(frozen=True)
class DesempenhoTopico:
    id_topico: int
    id_materia: int
    id_edital_materia: int
    id_edital_topico: int = 0
    nome_topico: str = ""
    nome_materia: str = ""
    resolvidas: float = 0.0
    acertadas: float = 0.0
    resolvidas_pond: float = 0.0
    acertadas_pond: float = 0.0
    ultimo_estudo: Any = None
    erros_pendentes: int = 0
    inedidas_disponiveis: int = 0
    total_disponiveis: int = 0
    tempo_medio_ms: int | None = None
    importancia: float = 0.0

    @classmethod
    def de_dict(cls, dados: Mapping[str, Any]) -> "DesempenhoTopico":
        campos = cls.__dataclass_fields__
        valores = {nome: dados.get(nome) for nome in campos if nome in dados}
        for nome in ("id_topico", "id_materia", "id_edital_materia", "id_edital_topico"):
            valores[nome] = _inteiro(valores.get(nome))
        return cls(**valores)


@dataclass(frozen=True)
class ConfigEdital:
    fatia_prioridade: float = cfg.FATIA_PRIORIDADE
    fatia_revisao: float = cfg.FATIA_REVISAO
    fatia_cobertura: float = cfg.FATIA_COBERTURA
    max_seguidas: int = cfg.MAX_SEGUIDAS_MESMO_TOPICO
    forcar_apos_dias: int = cfg.FORCAR_APOS_DIAS


@dataclass(frozen=True)
class EscolhaProximaQuestao:
    categoria: str
    id_topico: int
    id_materia: int
    importancia: float
    necessidade: float
    dominio: float
    dias_sem_estudar: int | None
    erros_pendentes: int
    motivo: dict[str, Any] = field(default_factory=dict)

    def para_dict(self) -> dict[str, Any]:
        return asdict(self)


def calcular_importancia_materias(
    materias: Sequence[Mapping[str, Any]], blocos: Sequence[Mapping[str, Any]] | None
) -> dict[int, float]:
    """Importância normalizada (soma 1), com preenchimento parcial pela média."""
    if not materias:
        return {}
    pesos_blocos = {
        _inteiro(b.get("id_edital_bloco", b.get("id"))): max(0.0, _numero(b.get("peso"), 1.0))
        for b in (blocos or [])
    }
    informadas = [
        _numero(m.get("qtd_questoes")) for m in materias if _numero(m.get("qtd_questoes")) > 0
    ]
    media = sum(informadas) / len(informadas) if informadas else 1.0
    brutos: dict[int, float] = {}
    for materia in materias:
        identificador = _id(materia)
        if identificador <= 0:
            continue
        if materia.get("peso_manual") is not None:
            peso = _numero(materia.get("peso_manual"), -1.0)
            if peso <= 0:
                raise ValueError("peso_manual deve ser positivo")
            brutos[identificador] = peso
            continue
        quantidade = _numero(materia.get("qtd_questoes"))
        if quantidade <= 0:
            quantidade = media
        pontos = _numero(materia.get("pontos_por_questao"), 1.0)
        pontos = pontos if pontos > 0 else 1.0
        id_bloco = _inteiro(materia.get("id_edital_bloco"))
        peso_bloco = pesos_blocos.get(id_bloco, 1.0)
        brutos[identificador] = quantidade * pontos * peso_bloco
    return _normalizar(brutos)


def _indice_incidencias(incidencias: Any) -> dict[int, Mapping[str, Any]]:
    if isinstance(incidencias, Mapping):
        return {_inteiro(chave): valor for chave, valor in incidencias.items()}
    return {
        _inteiro(item.get("id_topico")): item
        for item in (incidencias or [])
        if isinstance(item, Mapping)
    }


def calcular_importancia_topicos(
    topicos: Sequence[Mapping[str, Any]],
    incidencias: Any,
    importancia_materias: Mapping[int, float],
) -> dict[int, float]:
    """Combina importância da matéria e incidência/Laplace dentro dela."""
    por_materia: dict[int, list[Mapping[str, Any]]] = {}
    for topico in topicos:
        por_materia.setdefault(_inteiro(topico.get("id_materia")), []).append(topico)
    contagens = _indice_incidencias(incidencias)
    resultado: dict[int, float] = {}
    for id_materia, itens in por_materia.items():
        dados = [contagens.get(_inteiro(t.get("id_topico")), {}) for t in itens]
        total_alvo = max(
            [_numero(d.get("n_total_materia_alvo", d.get("total_materia_alvo"))) for d in dados]
            or [0.0]
        )
        usar_alvo = total_alvo >= cfg.MIN_QUESTOES_INCIDENCIA
        contagem = [
            max(0.0, _numero(d.get("n_banca_alvo" if usar_alvo else "n_total_topico",
                                  d.get("total_alvo" if usar_alvo else "total_global"))))
            for d in dados
        ]
        denominador = sum(contagem) + len(itens)
        shares = [(n + 1.0) / denominador for n in contagem]
        brutos = []
        for topico, share in zip(itens, shares):
            manual = topico.get("peso_manual")
            if manual is not None and _numero(manual) > 0:
                brutos.append(_numero(manual))
            else:
                brutos.append(share)
        total = sum(brutos)
        if total <= 0:
            brutos = [1.0] * len(itens)
            total = len(itens)
        importancia_materia = importancia_materias.get(id_materia, 0.0)
        for topico, bruto in zip(itens, brutos):
            resultado[_inteiro(topico.get("id_topico"))] = importancia_materia * bruto / total
    return _normalizar(resultado)


def calcular_dominio(acertos_pond: Any, resolvidas_pond: Any) -> float:
    resolvidas = max(0.0, _numero(resolvidas_pond))
    acertos = min(resolvidas, max(0.0, _numero(acertos_pond)))
    return (acertos + cfg.PRIOR_ACERTOS) / (resolvidas + cfg.PRIOR_TOTAL)


def peso_resposta_temporal(dias: Any) -> float:
    return 0.5 ** (max(0.0, _numero(dias)) / cfg.MEIA_VIDA_DIAS)


def dias_desde(ultimo_estudo: Any, agora: Any) -> int | None:
    data = normalizar_datetime(ultimo_estudo)
    if data is None:
        return None
    return max(0, int((_agora(agora) - data).total_seconds() // 86400))


def calcular_necessidade(desempenho_topico: Any, agora: Any) -> float:
    dados = desempenho_topico if isinstance(desempenho_topico, Mapping) else asdict(desempenho_topico)
    dominio = calcular_dominio(dados.get("acertadas_pond"), dados.get("resolvidas_pond"))
    resolvidas = max(0.0, _numero(dados.get("resolvidas")))
    dias = dias_desde(dados.get("ultimo_estudo", dados.get("ultimo_estudado_em")), agora)
    recencia = 1.0 if dias is None else min(1.0, dias / cfg.RECENCIA_SATURA_DIAS)
    necessidade = (
        cfg.W_FALTA_DOMINIO * (1.0 - dominio)
        + cfg.W_COBERTURA * max(0.0, 1.0 - resolvidas / cfg.N_COBERTURA_MINIMA)
        + cfg.W_RECENCIA * recencia
        + cfg.W_ERROS_PENDENTES * min(1.0, _numero(dados.get("erros_pendentes")) / cfg.ERROS_SATURA)
    )
    return min(1.0, max(0.0, necessidade))


def calcular_prioridade(importancia: Any, necessidade: Any) -> float:
    return max(0.0, _numero(importancia)) * (cfg.PISO_NECESSIDADE + _numero(necessidade))


def tamanho_ciclo(n_topicos: Any) -> int:
    return max(
        cfg.TAMANHO_CICLO_MIN,
        min(cfg.TAMANHO_CICLO_MAX, cfg.TAMANHO_CICLO_POR_TOPICO * max(0, _inteiro(n_topicos))),
    )


def calcular_cotas_ciclo(
    materias: Sequence[Mapping[str, Any]],
    necessidades: Mapping[int, float],
    n_topicos: Any,
) -> dict[int, int]:
    """Cotas com a fórmula do plano; o piso de 3 pode ampliar ciclos fragmentados."""
    if not materias:
        return {}
    shares: dict[int, float] = {}
    for materia in materias:
        identificador = _id(materia)
        importancia = _numero(materia.get("importancia", materia.get("importancia_materia_norm")))
        necessidade = _numero(necessidades.get(identificador, materia.get("necessidade_media", 0.0)))
        shares[identificador] = importancia * (0.5 + necessidade)
    shares = _normalizar(shares)
    total = tamanho_ciclo(n_topicos)
    return {
        identificador: max(cfg.COTA_MINIMA_MATERIA, int(round(total * share)))
        for identificador, share in shares.items()
    }


def percentual_ciclo(cotas: Mapping[int, Any], feitas: Mapping[int, Any]) -> float:
    total = sum(max(0, _inteiro(valor)) for valor in cotas.values())
    if total <= 0:
        return 0.0
    concluido = sum(
        min(max(0, _inteiro(feitas.get(identificador))), max(0, _inteiro(cota)))
        for identificador, cota in cotas.items()
    )
    return 100.0 * concluido / total


def _sortear_ponderado(itens: Sequence[tuple[Any, float]], rng: Any) -> Any:
    total = sum(max(0.0, peso) for _, peso in itens)
    if total <= 0:
        return itens[min(int(rng.random() * len(itens)), len(itens) - 1)][0]
    sorteio = rng.random() * total
    acumulado = 0.0
    for item, peso in itens:
        acumulado += max(0.0, peso)
        if sorteio <= acumulado:
            return item
    return itens[-1][0]


def _preparar_desempenho(item: Any, agora: Any):
    desempenho = item if isinstance(item, DesempenhoTopico) else DesempenhoTopico.de_dict(item)
    necessidade = calcular_necessidade(desempenho, agora)
    dominio = calcular_dominio(desempenho.acertadas_pond, desempenho.resolvidas_pond)
    prioridade = calcular_prioridade(desempenho.importancia, necessidade)
    return desempenho, necessidade, dominio, prioridade


def escolher_proxima(
    estado_sessao: Mapping[str, Any],
    desempenhos: Sequence[Any],
    cotas_restantes: Mapping[int, Any],
    config: ConfigEdital,
    rng: Any,
    agora: Any,
) -> EscolhaProximaQuestao | None:
    """Escolhe categoria e tópico; a questão concreta é buscada pelo serviço."""
    if not desempenhos:
        return None
    ultimos = [_inteiro(v) for v in (estado_sessao.get("ultimos_topicos") or [])]
    foco = estado_sessao.get("foco") or {}
    esgotados = set(_inteiro(v) for v in (estado_sessao.get("topicos_esgotados") or []))
    preparados = []
    for bruto in desempenhos:
        item = _preparar_desempenho(bruto, agora)
        d = item[0]
        if d.id_topico in esgotados:
            continue
        if foco.get("id_materia") and d.id_materia != _inteiro(foco.get("id_materia")):
            continue
        if foco.get("id_topico") and d.id_topico != _inteiro(foco.get("id_topico")):
            continue
        preparados.append(item)
    if len(ultimos) >= config.max_seguidas and len(set(ultimos[-config.max_seguidas:])) == 1:
        preparados = [item for item in preparados if item[0].id_topico != ultimos[-1]]
    if not preparados:
        return None

    def candidatos(categoria: str, somente_forcados: bool = False):
        saida = []
        for item in preparados:
            d, _, _, prioridade = item
            dias = dias_desde(d.ultimo_estudo, agora)
            if categoria == "prioridade":
                elegivel = _inteiro(cotas_restantes.get(d.id_materia)) > 0
                peso = prioridade
            elif categoria == "revisao":
                elegivel = d.erros_pendentes > 0 or (dias is not None and dias >= cfg.RECENCIA_SATURA_DIAS)
                peso = prioridade
            else:
                elegivel = d.resolvidas < cfg.N_COBERTURA_MINIMA
                peso = d.importancia
            if somente_forcados:
                elegivel = elegivel and dias is not None and dias > config.forcar_apos_dias
            if elegivel:
                saida.append((d, peso, item))
        return saida


    esquecidos = candidatos("cobertura", somente_forcados=True)
    if esquecidos:
        categoria = "cobertura"
        opcoes = esquecidos
    else:
        categorias = ["prioridade", "revisao", "cobertura"]
        pesos = [config.fatia_prioridade, config.fatia_revisao, config.fatia_cobertura]
        sorteio = rng.random() * sum(pesos)
        categoria = categorias[-1]
        acumulado = 0.0
        for nome, peso in zip(categorias, pesos):
            acumulado += peso
            if sorteio <= acumulado:
                categoria = nome
                break
        opcoes = candidatos(categoria)
        if not opcoes:
            for alternativa in categorias:
                opcoes = candidatos(alternativa)
                if opcoes:
                    categoria = alternativa
                    break
    if not opcoes:
        return None
    escolhido = _sortear_ponderado([(d, peso) for d, peso, _ in opcoes], rng)
    d, necessidade, dominio, _ = next(
        item for item in preparados if item[0].id_topico == escolhido.id_topico
    )
    dias = dias_desde(d.ultimo_estudo, agora)
    motivo = {
        "categoria": categoria,
        "importancia": round(d.importancia, 6),
        "dominio": round(dominio, 6),
        "necessidade": round(necessidade, 6),
        "dias_sem_estudar": dias,
        "erros_pendentes": d.erros_pendentes,
        "forcado_por_recencia": bool(esquecidos),
    }
    return EscolhaProximaQuestao(
        categoria=categoria,
        id_topico=d.id_topico,
        id_materia=d.id_materia,
        importancia=d.importancia,
        necessidade=necessidade,
        dominio=dominio,
        dias_sem_estudar=dias,
        erros_pendentes=d.erros_pendentes,
        motivo=motivo,
    )



def fase_planejamento(data_prova: Any, agora: Any) -> dict[str, Any]:
    """Fases previsíveis da Fase 5; sem data mantém a mistura padrão."""
    padrao = (cfg.FATIA_PRIORIDADE, cfg.FATIA_REVISAO, cfg.FATIA_COBERTURA)
    if not data_prova:
        return {"fase": "padrao", "mix": padrao, "dias_restantes": None}
    data = normalizar_datetime(data_prova)
    if data is None:
        try:
            data = normalizar_datetime(str(data_prova)[:10] + "T23:59:59+00:00")
        except (TypeError, ValueError):
            data = None
    if data is None:
        return {"fase": "padrao", "mix": padrao, "dias_restantes": None}
    dias = int((data.date() - _agora(agora).date()).days)
    if dias > cfg.PROVA_COBERTURA_DIAS:
        return {"fase": "cobertura", "mix": cfg.PROVA_COBERTURA_MIX, "dias_restantes": dias}
    if dias > cfg.PROVA_REVISAO_FINAL_DIAS:
        return {"fase": "reforco", "mix": cfg.PROVA_REFORCO_MIX, "dias_restantes": dias}
    return {"fase": "revisao_final", "mix": cfg.PROVA_REVISAO_FINAL_MIX, "dias_restantes": dias}

