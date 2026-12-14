"""Casos de uso do Edital em Questões v2.

As rotas devem falar com este módulo, não com as RPCs. Aqui ficam a
orquestração entre repositório e motor puro, a validação de entrada e os
formatos estáveis para os templates.

A dependência do repositório é injetável (`repo=`), o que permite testar os
casos de uso sem banco. Nenhuma função importa Flask.
"""

from __future__ import annotations

import math
import uuid as uuidlib
from datetime import date, datetime, timezone
from typing import Any, Mapping, Sequence

from repositories import edital_repo
from services import edital_algoritmo as algo
from services import edital_config as cfg


class EditalNaoEncontrado(RuntimeError):
    """O edital não existe ou não pertence ao aluno."""


class QuestaoNaoEncontrada(RuntimeError):
    """A questão não existe, não está publicada ou não pertence ao edital."""


class DadosEditalInvalidos(ValueError):
    """Parâmetro inválido para uma operação do edital."""


def _repo(repo=None):
    return repo or edital_repo


def _inteiro_positivo(valor: Any, campo: str) -> int:
    if isinstance(valor, bool) or valor is None:
        raise DadosEditalInvalidos(f"{campo} inválido")
    try:
        numero = int(valor)
    except (TypeError, ValueError, OverflowError) as exc:
        raise DadosEditalInvalidos(f"{campo} inválido") from exc
    if numero <= 0:
        raise DadosEditalInvalidos(f"{campo} inválido")
    return numero


def _lista(valor: Any) -> list:
    return list(valor) if isinstance(valor, (list, tuple)) else []


def _dicionario(valor: Any) -> dict:
    return dict(valor) if isinstance(valor, Mapping) else {}


def _agora(agora: Any = None) -> datetime:
    return algo.normalizar_datetime(agora) or datetime.now(timezone.utc)


def _normalizar_tamanho(valor: Any, campo: str = "tamanho") -> int:
    if isinstance(valor, bool) or valor is None:
        numero = cfg.TAMANHO_SESSAO_PADRAO
    else:
        try:
            numero = int(valor)
        except (TypeError, ValueError, OverflowError) as exc:
            raise DadosEditalInvalidos(f"{campo} inválido") from exc
    return max(
        cfg.TAMANHO_SESSAO_MINIMO,
        min(cfg.TAMANHO_SESSAO_MAXIMO, numero),
    )


def _normalizar_foco(foco: Any) -> dict | None:
    if not isinstance(foco, Mapping):
        return None
    saida = {}
    for campo in ("id_materia", "id_topico"):
        valor = foco.get(campo)
        if valor is None or valor == "":
            continue
        try:
            numero = int(valor)
        except (TypeError, ValueError, OverflowError):
            continue
        if numero > 0:
            saida[campo] = numero
    return saida or None


def _normalizar_uuid(valor: Any) -> str | None:
    if valor is None:
        return None
    if isinstance(valor, uuidlib.UUID):
        return str(valor)
    try:
        return str(uuidlib.UUID(str(valor)))
    except (TypeError, ValueError, AttributeError) as exc:
        raise DadosEditalInvalidos("request_id inválido") from exc


def _peso_manual(valor: Any, campo: str) -> float | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, bool):
        raise DadosEditalInvalidos(f"{campo} inválido")
    try:
        numero = float(valor)
    except (TypeError, ValueError, OverflowError) as exc:
        raise DadosEditalInvalidos(f"{campo} inválido") from exc
    if not math.isfinite(numero) or numero < 0 or numero > 100:
        raise DadosEditalInvalidos(f"{campo} deve estar entre 0 e 100")
    return round(numero, 3)


def _normalizar_data_prova(valor: Any) -> str | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, datetime):
        data = valor.date()
    elif isinstance(valor, date):
        data = valor
    else:
        texto = str(valor).strip()
        if not texto:
            return None
        try:
            data = date.fromisoformat(texto)
        except ValueError as exc:
            raise DadosEditalInvalidos("data da prova inválida") from exc
    if data.year < 2000 or data.year > 2100:
        raise DadosEditalInvalidos("data da prova fora do intervalo aceito")
    return data.isoformat()


def _normalizar_letra(valor: Any) -> str:
    if valor is None:
        raise DadosEditalInvalidos("alternativa inválida")
    texto = str(valor).strip().upper()
    if len(texto) != 1 or not texto.isalpha():
        raise DadosEditalInvalidos("alternativa inválida")
    return texto


def _carregar_edital(repo, id_edital: int, id_usuario: int) -> dict:
    edital = repo.obter_edital(id_edital, id_usuario)
    if not edital:
        raise EditalNaoEncontrado("Edital não encontrado ou sem permissão.")
    return dict(edital)


def validar_posse_edital(
    id_edital: Any, id_usuario: Any, *, repo=None
) -> dict:
    """Valida o acesso ao edital mesmo quando a sessão está concluída/vazia."""
    id_edital = _inteiro_positivo(id_edital, "id do edital")
    id_usuario = _inteiro_positivo(id_usuario, "id do usuário")
    return _carregar_edital(_repo(repo), id_edital, id_usuario)


def _nome_banca_alvo(repo, id_banca: Any) -> str | None:
    identificador = _inteiro(id_banca)
    if identificador <= 0:
        return None
    for banca in _lista(repo.listar_bancas()):
        if not isinstance(banca, Mapping):
            continue
        if _inteiro(banca.get("id_banca")) != identificador:
            continue
        nome = str(banca.get("nome_banca") or "").strip()
        if nome:
            return nome
    return None


def _indexar(itens: Any, chave: str) -> dict:
    saida = {}
    for item in _lista(itens):
        if not isinstance(item, Mapping):
            continue
        try:
            identificador = int(item.get(chave))
        except (TypeError, ValueError, OverflowError):
            continue
        if identificador > 0 and identificador not in saida:
            saida[identificador] = dict(item)
    return saida


def _combinar_desempenho_incidencia(
    desempenho: Any, incidencia: Any, chave: str
) -> list[dict]:
    """Une as duas RPCs preservando a ordem de exibição do desempenho."""
    base = _indexar(desempenho, chave)
    extras = _indexar(incidencia, chave)

    itens = []
    for identificador in list(base.keys()) + [
        identificador for identificador in extras if identificador not in base
    ]:
        item = dict(base.get(identificador) or extras.get(identificador) or {})
        extra = extras.get(identificador) or {}
        item["incidencia_total"] = extra.get(
            "total_questoes", item.get("total_questoes", 0)
        )
        item["incidencia_banca_alvo"] = extra.get("total_banca_alvo", 0)
        item["incidencia_share"] = extra.get("share", 0)
        itens.append(item)
    return itens


def _aplicar_importancias(itens: list[dict], chave: str) -> list[dict]:
    entradas = [
        {
            "id": item.get(chave),
            "peso_manual": item.get("peso_manual"),
            "incidencia": item.get("incidencia_total", item.get("total_questoes", 0)),
        }
        for item in itens
    ]
    normalizados = algo.normalizar_importancias(entradas, chave="id")
    mapa = {
        item.get("id"): item
        for item in normalizados
        if item.get("id") is not None
    }

    for item in itens:
        dados = mapa.get(item.get(chave), {})
        item["importancia"] = dados.get("importancia", 0.0)
        item["origem_peso"] = dados.get("origem_peso", "uniforme")
        item["incidencia_share"] = dados.get(
            "incidencia_share", item.get("incidencia_share", 0)
        )
    return itens


def _numero(valor: Any, padrao: float = 0.0) -> float:
    if isinstance(valor, bool) or valor is None:
        return padrao
    try:
        numero = float(valor)
    except (TypeError, ValueError, OverflowError):
        return padrao
    if numero != numero or numero in (float("inf"), float("-inf")):
        return padrao
    return numero


def _inteiro(valor: Any, padrao: int = 0) -> int:
    if isinstance(valor, bool) or valor is None:
        return padrao
    try:
        return int(valor)
    except (TypeError, ValueError, OverflowError):
        return padrao


def _enriquecer_topicos(topicos: list[dict]) -> list[dict]:
    for topico in topicos:
        estado = algo.estado_topico(
            topico.get("resolvidas"),
            topico.get("acertadas"),
            topico.get("total_questoes"),
        )
        topico.update(estado)

        taxa = _numero(topico.get("taxa"))
        importancia = _numero(topico.get("importancia"))
        topico["prioridade"] = round(
            importancia * (1.0 + (1.0 - taxa / 100.0)), 2
        )
        topico["rotulo_prioridade"] = algo.rotulo_prioridade(importancia)
    return topicos


def _enriquecer_materias(materias: list[dict], topicos: list[dict]) -> list[dict]:
    por_materia: dict[int, list[dict]] = {}
    for topico in topicos:
        identificador = _inteiro(topico.get("id_edital_materia"))
        por_materia.setdefault(identificador, []).append(topico)

    for materia in materias:
        identificador = _inteiro(materia.get("id_edital_materia"))
        filhos = por_materia.get(identificador, [])
        total = max(0, _inteiro(materia.get("total_questoes")))
        resolvidas = max(0, _inteiro(materia.get("resolvidas")))
        if total > 0:
            resolvidas = min(resolvidas, total)

        materia["resolvidas"] = resolvidas
        materia["total_questoes"] = total
        materia["cobertura"] = algo.percentual_conclusao(resolvidas, total)
        materia["topicos_dominados"] = sum(
            1 for topico in filhos if topico.get("dominado") is True
        )
        materia["topicos_banco_esgotado"] = sum(
            1 for topico in filhos if topico.get("banco_esgotado") is True
        )
        materia["banco_esgotado"] = total > 0 and resolvidas >= total

        if total <= 0:
            estado = "sem_questoes"
        elif materia["banco_esgotado"]:
            estado = "banco_esgotado"
        elif filhos and all(topico.get("dominado") is True for topico in filhos):
            estado = "dominado"
        elif resolvidas <= 0:
            estado = "sem_tentativas"
        else:
            estado = "em_estudo"
        materia["estado"] = estado

        taxa = _numero(materia.get("taxa"))
        importancia = _numero(materia.get("importancia"))
        materia["prioridade"] = round(
            importancia * (1.0 + (1.0 - taxa / 100.0)), 2
        )
        materia["rotulo_prioridade"] = algo.rotulo_prioridade(importancia)
    return materias


def _ultima_tentativa(itens: Sequence[Mapping[str, Any]]) -> datetime | None:
    datas = []
    for item in itens:
        data = algo.normalizar_datetime(item.get("ultima_tentativa_em"))
        if data is not None:
            datas.append(data)
    return max(datas) if datas else None


def _estado_geral(geral: Mapping[str, Any], topicos: list[dict], status: Any) -> str:
    if str(status or "").strip().lower() == "concluido":
        return "concluido"
    total = max(0, _inteiro(geral.get("total_questoes")))
    resolvidas = max(0, _inteiro(geral.get("resolvidas")))
    if total <= 0:
        return "sem_questoes"
    if resolvidas >= total:
        return "banco_esgotado"
    if topicos and all(topico.get("dominado") is True for topico in topicos):
        return "dominado"
    return "em_andamento"


def _ranking_topicos(topicos: list[dict], limite: int = 10) -> list[dict]:
    ordenados = sorted(
        topicos,
        key=lambda topico: (
            -_numero(topico.get("prioridade")),
            _numero(topico.get("taxa")),
            str(topico.get("nome_topico") or ""),
            _inteiro(topico.get("id_edital_topico")),
        ),
    )
    return ordenados[: max(0, limite)]


def obter_painel(
    id_edital: Any,
    id_usuario: Any,
    *,
    repo=None,
    agora: Any = None,
) -> dict:
    """Monta o painel do edital a partir de desempenho + incidência.

    Devolve tudo o que o dashboard precisa: totais, matérias e tópicos já com
    importância normalizada, estado pedagógico, meta e ranking. A posse é
    checada antes das RPCs, com erro explícito.
    """
    id_edital = _inteiro_positivo(id_edital, "id do edital")
    id_usuario = _inteiro_positivo(id_usuario, "id do usuário")
    repo = _repo(repo)

    edital = _carregar_edital(repo, id_edital, id_usuario)
    desempenho = _dicionario(repo.obter_desempenho(id_edital, id_usuario))
    incidencia = _dicionario(repo.obter_incidencia(id_edital, id_usuario))

    materias = _combinar_desempenho_incidencia(
        desempenho.get("materias"), incidencia.get("materias"), "id_edital_materia"
    )
    topicos = _combinar_desempenho_incidencia(
        desempenho.get("topicos"), incidencia.get("topicos"), "id_edital_topico"
    )

    _aplicar_importancias(materias, "id_edital_materia")
    _aplicar_importancias(topicos, "id_edital_topico")
    _enriquecer_topicos(topicos)
    _enriquecer_materias(materias, topicos)

    geral = dict(_dicionario(desempenho.get("geral")))
    geral["resolvidas"] = max(0, _inteiro(geral.get("resolvidas")))
    geral["acertadas"] = max(0, _inteiro(geral.get("acertadas")))
    geral["total_questoes"] = max(0, _inteiro(geral.get("total_questoes")))
    geral["tentativas"] = max(0, _inteiro(geral.get("tentativas")))
    geral["taxa"] = round(_numero(geral.get("taxa")), 2)
    geral["percentual_concluido"] = algo.percentual_conclusao(
        geral["resolvidas"], geral["total_questoes"]
    )
    geral["estado"] = _estado_geral(geral, topicos, edital.get("status"))
    geral["topicos_total"] = len(topicos)
    geral["topicos_dominados"] = sum(
        1 for topico in topicos if topico.get("dominado") is True
    )
    geral["topicos_banco_esgotado"] = sum(
        1 for topico in topicos if topico.get("banco_esgotado") is True
    )

    ultima = _ultima_tentativa(list(materias) + list(topicos))
    geral["ultima_tentativa_em"] = ultima.isoformat() if ultima else None
    if ultima is None:
        geral["dias_sem_estudar"] = None
    else:
        geral["dias_sem_estudar"] = max(0, (_agora(agora) - ultima).days)

    banca_alvo_id = incidencia.get("banca_alvo_id") or edital.get(
        "banca_alvo_id"
    )
    return {
        "edital": edital,
        "geral": geral,
        "materias": materias,
        "topicos": topicos,
        "ranking": _ranking_topicos(topicos),
        "banca_alvo_id": banca_alvo_id,
        "banca_nome": _nome_banca_alvo(repo, banca_alvo_id),
    }


def calcular_plano_ciclo(
    id_edital: Any,
    id_usuario: Any,
    *,
    total_vagas: Any = cfg.TAMANHO_CICLO_PADRAO,
    repo=None,
) -> dict:
    """Calcula cotas por matéria para um ciclo, sem gravar nada.

    Usa a RPC `fn_edital_cotas_ciclo` como fonte dos números reais e aplica a
    normalização de importância e a distribuição inteira no motor puro.
    Matérias com todos os tópicos concluídos ficam fora do ciclo.
    """
    id_edital = _inteiro_positivo(id_edital, "id do edital")
    id_usuario = _inteiro_positivo(id_usuario, "id do usuário")
    if total_vagas is None:
        total_vagas = cfg.TAMANHO_CICLO_PADRAO
    total_vagas = _normalizar_tamanho(total_vagas, "total de vagas")
    repo = _repo(repo)

    _carregar_edital(repo, id_edital, id_usuario)
    cotas = _dicionario(repo.obter_cotas_ciclo(id_edital, id_usuario))

    materias = [
        dict(item)
        for item in _lista(cotas.get("materias"))
        if isinstance(item, Mapping)
    ]

    entradas = [
        {
            "id": _inteiro(materia.get("id_edital_materia")),
            "peso_manual": materia.get("peso_manual"),
            "incidencia": materia.get("total_questoes", 0),
        }
        for materia in materias
    ]
    normalizados = algo.normalizar_importancias(entradas, chave="id")
    mapa = {
        _inteiro(item.get("id")): item
        for item in normalizados
        if _inteiro(item.get("id")) > 0
    }

    itens = []
    for materia in materias:
        identificador = _inteiro(materia.get("id_edital_materia"))
        if identificador <= 0:
            continue
        dados = mapa.get(identificador, {})
        total = max(0, _inteiro(materia.get("total_questoes")))
        resolvidas = max(0, _inteiro(materia.get("resolvidas")))
        if total > 0:
            resolvidas = min(resolvidas, total)
        topicos_total = max(0, _inteiro(materia.get("topicos_total")))
        topicos_concluidos = max(
            0, _inteiro(materia.get("topicos_concluidos"))
        )
        concluida = topicos_total > 0 and topicos_concluidos >= topicos_total

        materia["importancia"] = _numero(dados.get("importancia"))
        materia["origem_peso"] = dados.get("origem_peso", "uniforme")
        materia["cobertura"] = algo.percentual_conclusao(resolvidas, total)
        materia["concluida"] = concluida
        materia["resolvidas"] = resolvidas
        materia["total_questoes"] = total

        itens.append(
            {
                "id_edital_materia": identificador,
                "importancia": materia["importancia"],
                "taxa": _numero(materia.get("taxa")),
                "cobertura": materia["cobertura"],
                "capacidade": total,
                "elegivel": not concluida and total > 0,
            }
        )

    quotas = algo.distribuir_cotas(
        itens, total_vagas, chave="id_edital_materia"
    )
    por_materia = {
        quota.get("id_edital_materia"): quota for quota in quotas
    }
    for materia in materias:
        quota = por_materia.get(
            _inteiro(materia.get("id_edital_materia")), {}
        )
        materia["cota"] = _inteiro(quota.get("cota"))
        materia["score_cota"] = _numero(quota.get("score_cota"))

    return {
        "id_edital": id_edital,
        "total_vagas": total_vagas,
        "total_cotas": sum(
            _inteiro(materia.get("cota")) for materia in materias
        ),
        "materias": materias,
        "geral": dict(_dicionario(cotas.get("geral"))),
    }


def montar_sessao(
    id_edital: Any,
    id_usuario: Any,
    *,
    tamanho: Any = cfg.TAMANHO_SESSAO_PADRAO,
    foco: Any = None,
    excluir: Any = None,
    repo=None,
    rng=None,
) -> dict:
    """Seleciona a próxima sessão mista do edital.

    Consulta os três papéis separadamente para não perder questões de revisão
    ou cobertura quando o pool global é grande. Se o foco não tiver questões,
    tenta o edital inteiro e sinaliza `foco_vazio`. Se nada estiver vencido,
    força uma revisão para o aluno não ficar sem estudar.
    """
    id_edital = _inteiro_positivo(id_edital, "id do edital")
    id_usuario = _inteiro_positivo(id_usuario, "id do usuário")
    tamanho = _normalizar_tamanho(tamanho)
    foco = _normalizar_foco(foco)
    repo = _repo(repo)

    edital = _carregar_edital(repo, id_edital, id_usuario)

    excluir = _lista(excluir)
    limite = (
        cfg.LIMITE_POOL_POR_PAPEL
        if foco
        else min(cfg.LIMITE_POOL_POR_PAPEL, max(60, tamanho * 2))
    )

    def buscar(papel: str, **sobrescrever) -> list[dict]:
        parametros = {
            "limite": limite,
            "papel": papel,
            "excluir": excluir,
            "intervalo_revisao_dias": cfg.INTERVALO_REVISAO_ERRO_DIAS,
            "intervalo_retencao_dias": cfg.INTERVALO_RETENCAO_ACERTO_DIAS,
        }
        parametros.update(sobrescrever)
        return _lista(
            repo.buscar_pool(id_edital, id_usuario, **parametros)
        )

    prioridade = buscar("prioridade")
    revisao = buscar("revisao")
    cobertura = buscar("cobertura")

    itens = algo.montar_sessao_mista(
        prioridade, revisao, cobertura, tamanho, foco=foco, rng=rng
    )
    foco_vazio = bool(foco and not itens)
    if foco_vazio:
        itens = algo.montar_sessao_mista(
            prioridade, revisao, cobertura, tamanho, foco=None, rng=rng
        )

    revisao_forcada = False
    if not itens:
        revisao_zero = buscar(
            "revisao",
            intervalo_revisao_dias=0,
            intervalo_retencao_dias=0,
        )
        itens = algo.montar_sessao_mista(
            [], revisao_zero, [], tamanho, rng=rng
        )
        revisao_forcada = bool(itens)

    papeis = ("prioridade", "revisao", "cobertura")
    return {
        "edital": edital,
        "itens": itens,
        "tamanho_solicitado": tamanho,
        "tamanho": len(itens),
        "foco": foco,
        "foco_vazio": foco_vazio,
        "revisao_forcada": revisao_forcada,
        "papeis": {
            papel: sum(
                1 for item in itens if item.get("papel") == papel
            )
            for papel in papeis
        },
    }


def registrar_resposta(
    id_edital: Any,
    id_usuario: Any,
    id_questao: Any,
    id_alternativa: Any,
    *,
    request_id: Any = None,
    tempo_resposta_ms: Any = None,
    repo=None,
) -> dict:
    """Valida os IDs e delega a gravação transacional/idempotente à RPC."""
    id_edital = _inteiro_positivo(id_edital, "id do edital")
    id_usuario = _inteiro_positivo(id_usuario, "id do usuário")
    id_questao = _inteiro_positivo(id_questao, "id da questão")
    id_alternativa = _inteiro_positivo(
        id_alternativa, "id da alternativa"
    )
    request_id = _normalizar_uuid(request_id)
    repo = _repo(repo)

    dados = repo.registrar_resposta(
        id_edital,
        id_usuario,
        id_questao,
        id_alternativa,
        request_id=request_id,
        tempo_resposta_ms=tempo_resposta_ms,
    )
    if not isinstance(dados, Mapping):
        raise RuntimeError("A RPC de resposta devolveu um formato inválido.")
    return dict(dados)


def obter_questao_estudo(
    id_edital: Any,
    id_usuario: Any,
    id_questao: Any,
    *,
    repo=None,
) -> dict:
    """Carrega a questão da sessão já validada contra o escopo do edital.

    O retorno tem apenas dados exibíveis: o gabarito nunca é incluído. Se a
    questão foi removida, despublicada ou não pertence ao edital, levanta
    `QuestaoNaoEncontrada` para a rota pular o item com segurança.
    """
    id_edital = _inteiro_positivo(id_edital, "id do edital")
    id_usuario = _inteiro_positivo(id_usuario, "id do usuário")
    id_questao = _inteiro_positivo(id_questao, "id da questão")
    repo = _repo(repo)

    dados = repo.obter_questao_do_edital(id_edital, id_usuario, id_questao)
    if not isinstance(dados, Mapping):
        raise QuestaoNaoEncontrada(
            "Questão indisponível para este edital."
        )

    questao = _dicionario(dados.get("questao"))
    alternativas = [
        dict(item)
        for item in _lista(dados.get("alternativas"))
        if isinstance(item, Mapping)
    ]
    if not questao or not alternativas:
        raise QuestaoNaoEncontrada(
            "Questão indisponível para este edital."
        )

    questao["alternativas_questao"] = alternativas
    return {"questao": questao, "alternativas": alternativas}


def responder_questao(
    id_edital: Any,
    id_usuario: Any,
    id_questao: Any,
    *,
    letra: Any = None,
    id_alternativa: Any = None,
    request_id: Any = None,
    tempo_resposta_ms: Any = None,
    repo=None,
) -> dict:
    """Resolve a alternativa marcada e grava a resposta de forma idempotente.

    A UI envia a letra (contrato do componente compartilhado de alternativas),
    mas a RPC exige o id da alternativa. O servidor resolve a letra no mesmo
    escopo do edital, sem confiar no payload para escolher a questão.
    """
    id_edital = _inteiro_positivo(id_edital, "id do edital")
    id_usuario = _inteiro_positivo(id_usuario, "id do usuário")
    id_questao = _inteiro_positivo(id_questao, "id da questão")
    repo = _repo(repo)

    dados = obter_questao_estudo(
        id_edital, id_usuario, id_questao, repo=repo
    )
    alternativas = _lista(dados.get("alternativas"))

    alvo = None
    if id_alternativa not in (None, ""):
        escolhido = _inteiro_positivo(
            id_alternativa, "id da alternativa"
        )
        alvo = next(
            (
                alternativa
                for alternativa in alternativas
                if _inteiro(alternativa.get("id_alternativa")) == escolhido
            ),
            None,
        )
    elif letra not in (None, ""):
        normalizada = _normalizar_letra(letra)
        alvo = next(
            (
                alternativa
                for alternativa in alternativas
                if str(alternativa.get("letra") or "").strip().upper()
                == normalizada
            ),
            None,
        )
    else:
        raise DadosEditalInvalidos("selecione uma alternativa")

    if alvo is None:
        raise DadosEditalInvalidos("alternativa inválida para esta questão")

    return registrar_resposta(
        id_edital,
        id_usuario,
        id_questao,
        alvo.get("id_alternativa"),
        request_id=request_id,
        tempo_resposta_ms=tempo_resposta_ms,
        repo=repo,
    )


def obter_dashboard(
    id_edital: Any,
    id_usuario: Any,
    *,
    repo=None,
    agora: Any = None,
    total_vagas: Any = cfg.TAMANHO_CICLO_PADRAO,
) -> dict:
    """Reúne painel, plano do ciclo e pontos de atenção do dashboard.

    O painel já traz a leitura pedagógica (cobertura, domínio e banco
    esgotado); o plano usa a RPC de cotas e o mesmo motor da Fase 2. Nada é
    gravado: o dashboard é somente leitura.
    """
    id_edital = _inteiro_positivo(id_edital, "id do edital")
    id_usuario = _inteiro_positivo(id_usuario, "id do usuário")
    repo = _repo(repo)

    painel = obter_painel(
        id_edital, id_usuario, repo=repo, agora=agora
    )
    plano = calcular_plano_ciclo(
        id_edital,
        id_usuario,
        total_vagas=total_vagas,
        repo=repo,
    )

    pontos_atencao = []
    for topico in painel.get("topicos") or []:
        if not isinstance(topico, Mapping):
            continue
        resolvidas = _inteiro(topico.get("resolvidas"))
        taxa = _numero(topico.get("taxa"))
        if resolvidas < 3 or taxa >= 60:
            continue
        pontos_atencao.append(dict(topico))

    pontos_atencao.sort(
        key=lambda topico: (
            _numero(topico.get("taxa")),
            -_numero(topico.get("prioridade")),
            str(topico.get("nome_topico") or ""),
        )
    )

    return {
        "edital": painel.get("edital") or {},
        "geral": painel.get("geral") or {},
        "materias": painel.get("materias") or [],
        "topicos": painel.get("topicos") or [],
        "ranking": painel.get("ranking") or [],
        "banca_alvo_id": painel.get("banca_alvo_id"),
        "banca_nome": painel.get("banca_nome"),
        "plano": plano,
        "pontos_atencao": pontos_atencao[:8],
    }


def listar_editais(id_usuario: Any, *, repo=None) -> list[dict]:
    """Lista os editais do aluno, garantindo o campo `status`."""
    id_usuario = _inteiro_positivo(id_usuario, "id do usuário")
    repo = _repo(repo)
    editais = []
    for item in _lista(repo.listar_editais(id_usuario)):
        if not isinstance(item, Mapping):
            continue
        edital = dict(item)
        edital["status"] = edital.get("status") or "ativo"
        editais.append(edital)
    return editais


def _peso_lido(valor: Any) -> float | None:
    """Leitura tolerante de pesos antigos (nunca bloqueia a duplicação)."""
    if isinstance(valor, bool) or valor is None:
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(numero) or numero < 0:
        return None
    return min(100.0, round(numero, 3))


def obter_catalogo(id_usuario: Any, *, repo=None) -> dict:
    """Agrupa o catálogo plano devolvido pela RPC por matéria.

    O assistente usa `total_questoes` para mostrar o tamanho real de cada
    matéria/tópico e impedir que uma matéria sem questões seja selecionada.
    """
    _inteiro_positivo(id_usuario, "id do usuário")
    dados = _dicionario(_repo(repo).obter_catalogo())

    materias = []
    por_id: dict[int, dict] = {}
    for item in _lista(dados.get("materias")):
        if not isinstance(item, Mapping):
            continue
        identificador = _inteiro(item.get("id_materia"))
        if identificador <= 0 or identificador in por_id:
            continue
        materia = {
            "id_materia": identificador,
            "nome_materia": str(item.get("nome_materia") or "").strip()
            or f"Matéria {identificador}",
            "total_questoes": max(0, _inteiro(item.get("total_questoes"))),
            "topicos_com_questoes": max(
                0, _inteiro(item.get("topicos_com_questoes"))
            ),
            "topicos": [],
        }
        por_id[identificador] = materia
        materias.append(materia)

    for item in _lista(dados.get("topicos")):
        if not isinstance(item, Mapping):
            continue
        identificador = _inteiro(item.get("id_topico"))
        id_materia = _inteiro(item.get("id_materia"))
        materia = por_id.get(id_materia)
        if identificador <= 0 or materia is None:
            continue
        materia["topicos"].append(
            {
                "id_topico": identificador,
                "nome_topico": str(item.get("nome_topico") or "").strip()
                or f"Tópico {identificador}",
                "total_questoes": max(
                    0, _inteiro(item.get("total_questoes"))
                ),
            }
        )

    return {
        "materias": materias,
        "total_materias": len(materias),
        "total_topicos": sum(
            len(materia["topicos"]) for materia in materias
        ),
    }


def listar_bancas(*, repo=None) -> list[dict]:
    """Bancas para o campo opcional de banca-alvo do assistente."""
    bancas = []
    for item in _lista(_repo(repo).listar_bancas()):
        if not isinstance(item, Mapping):
            continue
        identificador = _inteiro(item.get("id_banca"))
        nome = str(item.get("nome_banca") or "").strip()
        if identificador > 0 and nome:
            bancas.append(
                {"id_banca": identificador, "nome_banca": nome}
            )
    return bancas


def obter_dados_wizard(id_usuario: Any, *, repo=None) -> dict:
    """Tudo o que a tela de cadastro precisa em uma única chamada.

    A rota não conhece repositório nem RPC: recebe catálogo, bancas e os
    editais que podem servir de modelo para duplicação.
    """
    usuario = _inteiro_positivo(id_usuario, "id do usuário")
    repo = _repo(repo)
    return {
        "catalogo": obter_catalogo(usuario, repo=repo),
        "bancas": listar_bancas(repo=repo),
        "editais": listar_editais(usuario, repo=repo),
    }


def obter_modelo_edital(
    id_edital: Any, id_usuario: Any, *, repo=None
) -> dict:
    """Estrutura de um edital existente para usar como modelo no wizard."""
    id_edital = _inteiro_positivo(id_edital, "id do edital")
    id_usuario = _inteiro_positivo(id_usuario, "id do usuário")
    dados = _repo(repo).obter_estrutura_edital(id_edital, id_usuario)
    if not dados:
        raise EditalNaoEncontrado("Edital não encontrado ou sem permissão.")

    estrutura = _dicionario(dados)
    materias = []
    for materia in _lista(estrutura.get("materias")):
        if not isinstance(materia, Mapping):
            continue
        identificador = _inteiro(materia.get("id_materia"))
        if identificador <= 0:
            continue
        topicos = []
        for topico in _lista(materia.get("topicos")):
            if not isinstance(topico, Mapping):
                continue
            id_topico = _inteiro(topico.get("id_topico"))
            if id_topico <= 0:
                continue
            topicos.append(
                {
                    "id_topico": id_topico,
                    "peso_manual": _peso_lido(topico.get("peso_manual")),
                }
            )
        if not topicos:
            continue
        materias.append(
            {
                "id_materia": identificador,
                "peso_manual": _peso_lido(materia.get("peso_manual")),
                "topicos": topicos,
            }
        )

    if not materias:
        raise EditalNaoEncontrado("O edital modelo não tem matérias.")

    banca = _inteiro(estrutura.get("banca_alvo_id"))
    data_prova = estrutura.get("data_prova")
    return {
        "id_edital": id_edital,
        "titulo": estrutura.get("titulo") or "",
        "banca_alvo_id": banca if banca > 0 else None,
        "data_prova": str(data_prova)[:10] if data_prova else None,
        "materias": materias,
    }


def criar_edital(id_usuario: Any, dados: Any, *, repo=None) -> dict:
    """Valida a estrutura do assistente e cria o edital de forma transacional."""
    id_usuario = _inteiro_positivo(id_usuario, "id do usuário")
    if not isinstance(dados, Mapping):
        raise DadosEditalInvalidos("dados do edital inválidos")

    titulo = str(dados.get("titulo") or "").strip()
    if len(titulo) < 3:
        raise DadosEditalInvalidos("O título deve ter ao menos 3 caracteres.")
    if len(titulo) > 160:
        raise DadosEditalInvalidos("O título deve ter no máximo 160 caracteres.")

    if dados.get("banca_alvo_id") in (None, ""):
        banca = None
    else:
        banca = _inteiro_positivo(dados.get("banca_alvo_id"), "id da banca")
    data_prova = _normalizar_data_prova(dados.get("data_prova"))

    materias_raw = dados.get("materias")
    if not isinstance(materias_raw, (list, tuple)) or not materias_raw:
        raise DadosEditalInvalidos("Selecione ao menos uma matéria.")
    if len(materias_raw) > 60:
        raise DadosEditalInvalidos("Selecione no máximo 60 matérias.")

    estrutura = []
    materias_vistas: set[int] = set()
    total_topicos = 0
    for materia in materias_raw:
        if not isinstance(materia, Mapping):
            raise DadosEditalInvalidos("Matéria inválida na seleção.")
        id_materia = _inteiro_positivo(
            materia.get("id_materia"), "id da matéria"
        )
        if id_materia in materias_vistas:
            raise DadosEditalInvalidos("Matéria repetida na seleção.")
        materias_vistas.add(id_materia)

        peso_materia = _peso_manual(
            materia.get("peso_manual"), "peso da matéria"
        )
        topicos_raw = materia.get("topicos")
        if not isinstance(topicos_raw, (list, tuple)) or not topicos_raw:
            raise DadosEditalInvalidos(
                "Cada matéria precisa de ao menos um tópico."
            )

        topicos = []
        topicos_vistos: set[int] = set()
        for topico in topicos_raw:
            if isinstance(topico, Mapping):
                id_topico = _inteiro_positivo(
                    topico.get("id_topico"), "id do tópico"
                )
                peso_topico = _peso_manual(
                    topico.get("peso_manual"), "peso do tópico"
                )
            else:
                id_topico = _inteiro_positivo(topico, "id do tópico")
                peso_topico = None
            if id_topico in topicos_vistos:
                raise DadosEditalInvalidos("Tópico repetido na mesma matéria.")
            topicos_vistos.add(id_topico)
            topicos.append(
                {
                    "id_topico": id_topico,
                    "peso_manual": peso_topico,
                }
            )

        total_topicos += len(topicos)
        estrutura.append(
            {
                "id_materia": id_materia,
                "peso_manual": peso_materia,
                "topicos": topicos,
            }
        )

    if total_topicos > 400:
        raise DadosEditalInvalidos("Selecione no máximo 400 tópicos.")

    id_edital = _repo(repo).criar_edital(
        id_usuario,
        titulo,
        estrutura,
        banca_alvo_id=banca,
        data_prova=data_prova,
    )
    return {
        "id_edital": id_edital,
        "titulo": titulo,
        "materias": len(estrutura),
        "topicos": total_topicos,
        "banca_alvo_id": banca,
        "data_prova": data_prova,
    }

