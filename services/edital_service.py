"""Casos de uso do Edital v2; sem Flask e sem acesso direto ao Supabase."""
from __future__ import annotations

import math
import random
import uuid as uuidlib
from datetime import date, datetime, timezone
from typing import Any, Mapping

from repositories import edital_repo
from services import edital_algoritmo as algo
from services import edital_config as cfg


class EditalNaoEncontrado(RuntimeError): pass
class QuestaoNaoEncontrada(RuntimeError): pass
class DadosEditalInvalidos(ValueError): pass


class ListaEditais(list):
    """Lista comum com metadado de compatibilidade, inclusive quando vazia."""
    def __init__(self, iterable=(), *, compatibilidade=False):
        super().__init__(iterable)
        self.compatibilidade = compatibilidade


def _repo(repo=None): return repo or edital_repo


def _int(valor: Any, campo="id", *, positivo=True) -> int:
    if isinstance(valor, bool) or valor is None:
        raise DadosEditalInvalidos(f"{campo} inválido")
    try: numero = int(valor)
    except (TypeError, ValueError, OverflowError) as exc:
        raise DadosEditalInvalidos(f"{campo} inválido") from exc
    if (positivo and numero <= 0) or (not positivo and numero < 0):
        raise DadosEditalInvalidos(f"{campo} inválido")
    return numero


def _num(valor: Any, padrao=0.0) -> float:
    if isinstance(valor, bool) or valor is None: return padrao
    try: numero = float(valor)
    except (TypeError, ValueError, OverflowError): return padrao
    return numero if math.isfinite(numero) else padrao


def _lista(valor): return list(valor) if isinstance(valor, (list, tuple)) else []
def _dict(valor): return dict(valor) if isinstance(valor, Mapping) else {}
def _agora(valor=None): return algo.normalizar_datetime(valor) or datetime.now(timezone.utc)


def _uuid(valor) -> str:
    if valor in (None, ""):
        raise DadosEditalInvalidos("request_id é obrigatório")
    try: return str(uuidlib.UUID(str(valor)))
    except (TypeError, ValueError, AttributeError) as exc:
        raise DadosEditalInvalidos("request_id inválido") from exc


def _carregar(repo, id_edital, id_usuario):
    edital = repo.obter_edital(_int(id_edital, "edital"), _int(id_usuario, "usuário"))
    if not edital: raise EditalNaoEncontrado("Edital não encontrado ou sem permissão.")
    return edital


def validar_posse_edital(id_edital, id_usuario, *, repo=None):
    return _carregar(_repo(repo), id_edital, id_usuario)


def _foco(foco):
    if not isinstance(foco, Mapping): return None
    saida = {}
    for campo in ("id_materia", "id_topico"):
        if foco.get(campo) not in (None, ""):
            saida[campo] = _int(foco[campo], campo)
    return saida or None


def _contexto(id_edital, id_usuario, *, repo=None, agora=None) -> dict:
    repo = _repo(repo)
    edital = _carregar(repo, id_edital, id_usuario)
    dados = _dict(repo.obter_desempenho(int(id_edital), int(id_usuario)))
    incidencia = _dict(repo.obter_incidencia(int(id_edital), int(id_usuario)))
    ciclo = _dict(repo.obter_cotas_ciclo(int(id_edital), int(id_usuario)))
    materias = [_dict(m) for m in _lista(dados.get("materias"))]
    blocos = [_dict(b) for b in _lista(dados.get("blocos"))]
    topicos = [_dict(t) for t in _lista(dados.get("topicos"))]
    imp_materias = algo.calcular_importancia_materias(materias, blocos)
    imp_topicos = algo.calcular_importancia_topicos(topicos, incidencia.get("topicos"), imp_materias)
    momento = _agora(agora)
    necessidades_materia: dict[int, list[float]] = {}
    for topico in topicos:
        id_materia = int(topico["id_materia"])
        topico["importancia"] = imp_topicos.get(int(topico["id_topico"]), 0.0)
        topico["necessidade"] = algo.calcular_necessidade(topico, momento)
        topico["dominio"] = algo.calcular_dominio(topico.get("acertadas_pond"), topico.get("resolvidas_pond"))
        topico["prioridade"] = algo.calcular_prioridade(topico["importancia"], topico["necessidade"])
        topico["dias_sem_estudar"] = algo.dias_desde(topico.get("ultimo_estudo"), momento)
        topico["banco_esgotado"] = (_num(topico.get("total_disponiveis")) > 0
            and _num(topico.get("inedidas_disponiveis")) <= 0
            and _num(topico.get("erradas_disponiveis")) <= 0
            and _num(topico.get("acertadas_antigas_disponiveis")) <= 0)
        necessidades_materia.setdefault(id_materia, []).append(topico["necessidade"])

    for materia in materias:
        identificador = int(materia["id_materia"])
        filhos = [t for t in topicos if int(t["id_materia"]) == identificador]
        materia["importancia"] = imp_materias.get(identificador, 0.0)
        materia["necessidade_media"] = (sum(necessidades_materia.get(identificador, [])) / len(filhos)) if filhos else 0.0
        materia["resolvidas_pond"] = sum(_num(t.get("resolvidas_pond")) for t in filhos)
        materia["acertadas_pond"] = sum(_num(t.get("acertadas_pond")) for t in filhos)
        materia["resolvidas"] = sum(_num(t.get("resolvidas")) for t in filhos)
        materia["acertadas"] = sum(_num(t.get("acertadas")) for t in filhos)
        materia["dominio"] = algo.calcular_dominio(materia["acertadas_pond"], materia["resolvidas_pond"])
    cotas = algo.calcular_cotas_ciclo(materias,
        {int(m["id_materia"]): m["necessidade_media"] for m in materias}, len(topicos))
    feitas = {int(f["id_materia"]): int(f.get("quantidade", 0)) for f in _lista(ciclo.get("feitas"))}
    restantes = {chave: max(0, cota - feitas.get(chave, 0)) for chave, cota in cotas.items()}
    for materia in materias:
        chave = int(materia["id_materia"])
        materia.update({"cota": cotas.get(chave, 0), "feitas": feitas.get(chave, 0), "restante": restantes.get(chave, 0)})
    plano = {"numero_ciclo": int(ciclo.get("numero_ciclo") or edital.get("numero_ciclo") or 1),
        "ciclo_iniciado_em": ciclo.get("ciclo_iniciado_em") or edital.get("ciclo_iniciado_em"),
        "cotas": cotas, "feitas": feitas, "restantes": restantes,
        "percentual": algo.percentual_ciclo(cotas, feitas), "materias": materias,
        "tamanho": sum(cotas.values()), "concluido": bool(cotas) and all(v <= 0 for v in restantes.values())}
    return {"edital": edital, "dados": dados, "blocos": blocos, "materias": materias,
        "topicos": topicos, "plano": plano, "agora": momento}


def _motivo(topico):
    return {"importancia": round(topico["importancia"] * 100, 2),
        "dominio": round(topico["dominio"] * 100, 2), "necessidade": round(topico["necessidade"], 4),
        "dias_sem_estudar": topico.get("dias_sem_estudar"), "erros_pendentes": topico.get("erros_pendentes", 0)}


def _projetoes_blocos(contexto):
    materias = contexto["materias"]
    saida = []
    for bloco in contexto["blocos"]:
        filhas = [m for m in materias if m.get("id_edital_bloco") == bloco.get("id_edital_bloco")]
        peso_total = sum(m["importancia"] for m in filhas)
        nota = (sum(m["importancia"] * m["dominio"] for m in filhas) / peso_total * 100) if peso_total else 0.0
        minimo = bloco.get("nota_minima_pct")
        risco = None
        if minimo is not None:
            minimo = _num(minimo)
            risco = "vermelho" if nota < minimo else ("amarelo" if nota < minimo + cfg.ALERTA_NOTA_MINIMA_MARGEM_PP else "verde")
        saida.append({**bloco, "nota_projetada": round(nota, 2), "risco": risco})
    return saida


def _pct(parte, total):
    if not total: return None
    return round(100 * _num(parte) / _num(total), 1)


def _pct_label(valor): return "—" if valor is None else f"{valor:g}%"


def _tempo_label(ms):
    if not ms: return "—"
    segundos = max(1, int(round(_num(ms) / 1000)))
    return f"{segundos} s" if segundos < 60 else f"{segundos // 60} min {segundos % 60:02d} s"


def _grupo_stats(nome, total, respondidas, acertos, tempo, total_geral):
    pr = _pct(acertos, respondidas); pt = _pct(acertos, total); relevancia = _pct(total, total_geral) or 0.0
    return {"nome": nome, "total": int(total), "respondidas": int(respondidas), "acertos": int(acertos),
        "tempo_medio_label": _tempo_label(tempo), "percentual_respondidas": pr,
        "percentual_respondidas_label": _pct_label(pr), "percentual_total": pt,
        "percentual_total_label": _pct_label(pt), "relevancia": relevancia,
        "relevancia_label": _pct_label(relevancia), "subtopicos": []}


def _estatisticas_comuns(geral, topicos, subtopicos):
    total = geral["total_questoes"]
    respondidas = int(sum(_num(t.get("total_disponiveis")) - _num(t.get("inedidas_disponiveis")) for t in topicos))
    concluido = _pct(respondidas, total) or 0.0
    acerto = _pct(geral["acertadas"], geral["resolvidas"])
    acerto_total = _pct(geral["acertadas"], total)
    grupos = []
    for t in topicos:
        grupo = _grupo_stats(t["nome_topico"], _num(t.get("total_disponiveis")),
            _num(t.get("total_disponiveis")) - _num(t.get("inedidas_disponiveis")),
            _num(t.get("acertadas")), t.get("tempo_medio_ms"), total)
        for s in subtopicos:
            if int(s.get("id_topico", 0)) != int(t["id_topico"]): continue
            grupo["subtopicos"].append(_grupo_stats(s.get("nome_subtopico", "Subtópico"), _num(s.get("total_disponiveis")),
                _num(s.get("questoes_respondidas")), _num(s.get("acertadas")), s.get("tempo_medio_ms"), total))
        grupos.append(grupo)
    return {"total_questoes": total, "respondidas": respondidas, "nao_respondidas": max(0, total - respondidas),
        "acertos": geral["acertadas"], "erros": max(0, geral["resolvidas"] - geral["acertadas"]),
        "percentual_concluido": concluido, "percentual_concluido_label": _pct_label(concluido),
        "percentual_acerto_respondidas": acerto, "percentual_acerto_respondidas_label": _pct_label(acerto),
        "percentual_acerto_total": acerto_total, "percentual_acerto_total_label": _pct_label(acerto_total),
        "tempo_medio_label": _tempo_label(geral.get("tempo_medio_ms")),
        "amostras_tempo": sum(1 for t in topicos if t.get("tempo_medio_ms")), "topicos": grupos, "questoes": []}


def obter_dashboard(id_edital, id_usuario, *, repo=None, agora=None) -> dict:
    repo = _repo(repo)
    contexto = _contexto(id_edital, id_usuario, repo=repo, agora=agora)
    topicos = contexto["topicos"]
    materias = contexto["materias"]
    subtopicos = _dict(repo.obter_desempenho_subtopicos(id_edital, id_usuario)).get("subtopicos", [])
    evolucao_dados = _dict(repo.obter_evolucao(id_edital, id_usuario))
    evolucao = evolucao_dados.get("semanas", [])
    total_respostas = sum(_num(t.get("resolvidas")) for t in topicos)
    nota = sum(m["importancia"] * m["dominio"] for m in materias) * 100
    ranking = sorted(topicos, key=lambda t: (-t["prioridade"], t["nome_topico"]))[:10]
    for topico in ranking: topico["motivo"] = _motivo(topico)
    atencao = [t for t in topicos if ((_num(t.get("resolvidas")) >= cfg.PONTOS_ATENCAO_MIN_RESPOSTAS
        and t["dominio"] < cfg.PONTOS_ATENCAO_LIMITE_DOMINIO) or _num(t.get("erros_pendentes")) > 0)]
    cobertura_ponderada = sum(t["importancia"] * min(1.0, _num(t.get("resolvidas")) / cfg.N_COBERTURA_MINIMA) for t in topicos) * 100
    tempos = [_num(t.get("tempo_medio_ms")) for t in topicos if t.get("tempo_medio_ms")]
    geral = {"resolvidas": int(total_respostas), "acertadas": int(sum(_num(t.get("acertadas")) for t in topicos)),
        "total_questoes": int(sum(_num(t.get("total_disponiveis")) for t in topicos)),
        "tempo_medio_ms": int(sum(tempos) / len(tempos)) if tempos else None,
        "nota_projetada": round(nota, 2), "confianca": "baixa" if total_respostas < cfg.BAIXA_CONFIANCA_RESPOSTAS else "adequada",
        "cobertura_ponderada": round(cobertura_ponderada, 2)}
    comum = _estatisticas_comuns(geral, topicos, subtopicos)
    filtros = _dict(contexto["edital"].get("filtros"))
    meta = int(_num(filtros.get("meta_diaria"), 0))
    hoje = int(_num(evolucao_dados.get("hoje"), 0))
    lembrete = {"meta": meta or None, "feitas": hoje, "faltam": max(0, meta - hoje) if meta else None}
    return {"edital": contexto["edital"], "geral": geral, "materias": materias, "topicos": topicos,
        "estatisticas": comum, "lembrete_hoje": lembrete, "fase_planejamento": algo.fase_planejamento(contexto["edital"].get("data_prova"), contexto["agora"]),
        "subtopicos": subtopicos, "plano": contexto["plano"], "blocos": _projetoes_blocos(contexto),
        "ranking": ranking, "pontos_atencao": atencao, "evolucao": evolucao,
        "matriz": [{"id_topico": t["id_topico"], "nome_topico": t["nome_topico"],
            "importancia": t["importancia"] * 100, "dominio": t["dominio"] * 100} for t in topicos],
        "pouco_banco": [t for t in topicos if _num(t.get("inedidas_disponiveis")) < cfg.N_COBERTURA_MINIMA]}


def obter_painel(id_edital, id_usuario, *, repo=None, agora=None):
    return obter_dashboard(id_edital, id_usuario, repo=repo, agora=agora)


def calcular_plano_ciclo(id_edital, id_usuario, *, repo=None, agora=None, total_vagas=None):
    return _contexto(id_edital, id_usuario, repo=repo, agora=agora)["plano"]



def _questao_publica(questao):
    dados = dict(questao)
    dados.pop("resposta_correta", None)
    dados.pop("comentario_gabarito", None)
    return dados


def obter_questao_estudo(id_edital, id_usuario, id_questao, *, repo=None):
    dados = _repo(repo).obter_questao_do_edital(id_edital, id_usuario, _int(id_questao, "questão"))
    if not dados or not dados.get("questao") or not dados.get("alternativas"):
        raise QuestaoNaoEncontrada("Questão indisponível para este edital.")
    return {"questao": _questao_publica(dados["questao"]), "alternativas": dados["alternativas"]}


def _escolher_questao_pool(itens, rng):
    menor = min(_num(item.get("resolvidas_subtopico")) for item in itens)
    candidatos = [item for item in itens if _num(item.get("resolvidas_subtopico")) == menor]
    pesos = [max(1.0, _num(item.get("peso_alvo"), 1.0)) for item in candidatos]
    sorteio = rng.random() * sum(pesos)
    for item, peso in zip(candidatos, pesos):
        sorteio -= peso
        if sorteio <= 0: return item
    return candidatos[-1]


def proxima_questao(id_edital, id_usuario, *, tamanho_sessao=20, ultimos_topicos=None,
    modo="misto", foco=None, excluir=None, indice=0, topicos_esgotados=None, repo=None, rng=None, agora=None):
    repo = _repo(repo); rng = rng or random.Random()
    contexto = _contexto(id_edital, id_usuario, repo=repo, agora=agora)
    edital = contexto["edital"]
    if edital.get("status", "ativo") not in ("ativo", "concluido"):
        return {"sucesso": True, "estado_vazio": True, "mensagem": "O edital está pausado ou arquivado."}
    tamanho = max(cfg.TAMANHO_SESSAO_MINIMO, min(cfg.TAMANHO_SESSAO_MAXIMO,
        _int(tamanho_sessao or edital.get("tamanho_sessao") or cfg.TAMANHO_SESSAO_PADRAO, "tamanho da sessão")))
    fase = algo.fase_planejamento(edital.get("data_prova"), contexto["agora"])
    configuracao = algo.ConfigEdital(fatia_prioridade=fase["mix"][0], fatia_revisao=fase["mix"][1], fatia_cobertura=fase["mix"][2])
    indice_normalizado = _int(indice or 0, "posição", positivo=False)
    ultimos_validos = [_int(v, "tópico") for v in _lista(ultimos_topicos)[-3:]]
    estado = {"ultimos_topicos": ultimos_validos, "foco": _foco(foco) if modo == "foco" else None,
        "topicos_esgotados": _lista(topicos_esgotados)}
    esgotados = list(estado["topicos_esgotados"])
    for _ in range(len(contexto["topicos"]) + 1):
        estado["topicos_esgotados"] = esgotados
        escolha = algo.escolher_proxima(estado, contexto["topicos"], contexto["plano"]["restantes"],
            configuracao, rng, contexto["agora"])
        if escolha is None: break
        nivel = None; item = None
        for candidato in ("inedita", "errada", "acertada_antiga"):
            pool = repo.buscar_pool(id_edital, id_usuario, escolha.id_topico, candidato,
                limite=cfg.LIMITE_POOL, excluir=excluir)
            if pool:
                nivel = candidato; item = _escolher_questao_pool(pool, rng); break
        if item is None:
            if escolha.id_topico not in esgotados: esgotados.append(escolha.id_topico)
            continue
        dados = obter_questao_estudo(id_edital, id_usuario, item["id_questao"], repo=repo)
        return {"sucesso": True, "estado_vazio": False, "questao": dados["questao"],
            "alternativas": dados["alternativas"], "categoria": escolha.categoria,
            "motivo": escolha.para_dict(), "nivel_pool": nivel, "topicos_esgotados": esgotados,
            "tamanho_sessao": tamanho, "progresso_sessao": min(100.0, 100.0 * indice_normalizado / tamanho),
            "progresso_ciclo": contexto["plano"]["percentual"], "numero_ciclo": contexto["plano"]["numero_ciclo"],
            "fase_planejamento": fase}
    return {"sucesso": True, "estado_vazio": True, "topicos_esgotados": esgotados,
        "mensagem": "Nenhum tópico elegível tem questões disponíveis. Revise o foco ou aguarde a revisão espaçada.",
        "progresso_ciclo": contexto["plano"]["percentual"]}


def _progresso_resposta(contexto, posicao, tamanho):
    posicao = _int(posicao or 0, "posição", positivo=False)
    tamanho = _int(tamanho or cfg.TAMANHO_SESSAO_PADRAO, "tamanho da sessão")
    return {"progresso_ciclo": contexto["plano"]["percentual"],
        "progresso_sessao": min(100.0, 100.0 * posicao / tamanho),
        "numero_ciclo": contexto["plano"]["numero_ciclo"]}



def responder_questao(id_edital, id_usuario, id_questao, *, letra=None, id_alternativa=None,
    request_id=None, tempo_resposta_ms=None, posicao=0, tamanho_sessao=20, repo=None, agora=None):
    repo = _repo(repo); chave = _uuid(request_id)
    dados = obter_questao_estudo(id_edital, id_usuario, id_questao, repo=repo)
    alvo = None
    if id_alternativa not in (None, ""):
        alvo = next((a for a in dados["alternativas"] if int(a["id_alternativa"]) == _int(id_alternativa, "alternativa")), None)
    elif letra not in (None, ""):
        normalizada = str(letra).strip().upper()
        if len(normalizada) != 1 or not normalizada.isalpha(): raise DadosEditalInvalidos("alternativa inválida")
        alvo = next((a for a in dados["alternativas"] if str(a.get("letra", "")).upper() == normalizada), None)
    if alvo is None: raise DadosEditalInvalidos("alternativa inválida para esta questão")
    resultado = repo.registrar_resposta(id_edital, id_usuario, id_questao, alvo["id_alternativa"],
        request_id=chave, tempo_resposta_ms=tempo_resposta_ms)
    contexto = _contexto(id_edital, id_usuario, repo=repo, agora=agora)
    avancou = False
    if not resultado.get("duplicada") and contexto["plano"]["concluido"]:
        avanco = repo.avancar_ciclo(id_edital, id_usuario, contexto["plano"]["numero_ciclo"])
        avancou = bool(avanco.get("sucesso"))
        if avancou: contexto = _contexto(id_edital, id_usuario, repo=repo, agora=agora)
    posicao_final = _int(posicao or 0, "posição", positivo=False) + 1
    tamanho_final = _int(tamanho_sessao or cfg.TAMANHO_SESSAO_PADRAO, "tamanho da sessão")
    return {"sucesso": True, **resultado, **_progresso_resposta(contexto, posicao_final, tamanho_final),
        "ciclo_avancou": avancou, "sessao_concluida": posicao_final >= tamanho_final}


def registrar_resposta(id_edital, id_usuario, id_questao, id_alternativa, **kwargs):
    return responder_questao(id_edital, id_usuario, id_questao, id_alternativa=id_alternativa, **kwargs)


def reiniciar_ciclo(id_edital, id_usuario, *, repo=None):
    repo = _repo(repo)
    edital = _carregar(repo, id_edital, id_usuario)
    return repo.avancar_ciclo(id_edital, id_usuario, int(edital.get("numero_ciclo") or 1))



def obter_catalogo(id_usuario=None, *, repo=None):
    dados = _dict(_repo(repo).obter_catalogo())
    materias = {}
    for bruto in _lista(dados.get("materias")):
        m = dict(bruto); m["topicos"] = []; materias[int(m["id_materia"])] = m
    for bruto in _lista(dados.get("topicos")):
        t = dict(bruto); t["subtopicos"] = []
        m = materias.get(int(t.get("id_materia", 0)))
        if m is not None: m["topicos"].append(t)
    por_topico = {(int(m["id_materia"]), int(t["id_topico"])): t for m in materias.values() for t in m["topicos"]}
    for bruto in _lista(dados.get("subtopicos")):
        s = dict(bruto)
        for t in por_topico.values():
            if int(t["id_topico"]) == int(s.get("id_topico", 0)):
                t["subtopicos"].append(s); break
    return {"materias": list(materias.values()), "total_materias": len(materias),
        "total_topicos": sum(len(m["topicos"]) for m in materias.values())}


def listar_bancas(*, repo=None):
    return [{"id_banca": b.get("id_banca"), "nome_banca": str(b.get("nome_banca") or "").strip()}
        for b in _repo(repo).listar_bancas()
        if b.get("id_banca") and str(b.get("nome_banca") or "").strip()]


def obter_dados_wizard(id_usuario, *, repo=None):
    repo = _repo(repo)
    return {"catalogo": obter_catalogo(id_usuario, repo=repo), "bancas": repo.listar_bancas(),
        "orgaos": repo.listar_orgaos(), "cargos": repo.listar_cargos(),
        "escolaridades": repo.listar_escolaridades(), "modalidades": repo.listar_modalidades(),
        "modelos": repo.listar_modelos(), "editais": repo.listar_editais(id_usuario)}


def _texto_opcional(valor, campo):
    texto = str(valor or "").strip()
    if len(texto) > 160: raise DadosEditalInvalidos(f"{campo} muito longo")
    return texto or None


def _preferencias(dados) -> dict[str, Any]:
    data = dados.get("data_prova")
    if data:
        try: data = date.fromisoformat(str(data)[:10]).isoformat()
        except ValueError as exc: raise DadosEditalInvalidos("data da prova inválida") from exc
    filtros = _dict(dados.get("filtros"))
    limpos: dict[str, Any] = {
        "modalidade": _texto_opcional(filtros.get("modalidade"), "modalidade")
    }
    escolaridade_bruta = filtros.get("escolaridade")
    valores = (
        list(escolaridade_bruta)
        if isinstance(escolaridade_bruta, (list, tuple))
        else [escolaridade_bruta]
    )
    escolaridades = []
    for valor in valores:
        texto = _texto_opcional(valor, "escolaridade")
        if texto and texto not in escolaridades:
            escolaridades.append(texto)
    limpos["escolaridade"] = escolaridades
    ano = filtros.get("ano_minimo")
    limpos["ano_minimo"] = _int(ano, "ano mínimo") if ano not in (None, "") else None
    tamanho = _int(dados.get("tamanho_sessao") or cfg.TAMANHO_SESSAO_PADRAO, "tamanho da sessão")
    if tamanho > cfg.TAMANHO_SESSAO_MAXIMO: raise DadosEditalInvalidos("tamanho da sessão inválido")
    saida: dict[str, Any] = {campo: _texto_opcional(dados.get(campo), campo) for campo in ("banca_alvo", "orgao_alvo", "cargo_alvo")}
    saida.update({"data_prova": data, "filtros": limpos, "tamanho_sessao": tamanho})
    meta = dados.get("meta_diaria")
    if meta not in (None, ""):
        meta = _int(meta, "meta diária")
        if meta > 500: raise DadosEditalInvalidos("meta diária inválida")
        saida["filtros"]["meta_diaria"] = meta
    return saida


def _peso(valor, campo, opcional=True):
    if valor in (None, "") and opcional: return None
    numero = _num(valor, -1)
    if numero <= 0: raise DadosEditalInvalidos(f"{campo} deve ser positivo")
    return numero


def _estrutura(dados):
    blocos = []
    for i, b in enumerate(_lista(dados.get("blocos"))[:cfg.MAX_BLOCOS]):
        nome = str(b.get("nome") or "").strip()
        if not nome: raise DadosEditalInvalidos("nome do bloco é obrigatório")
        nota = b.get("nota_minima_pct")
        if nota not in (None, "") and not 0 <= _num(nota, -1) <= 100: raise DadosEditalInvalidos("nota mínima inválida")
        blocos.append({"nome": nome, "peso": _peso(b.get("peso", 1), "peso do bloco", False),
            "nota_minima_pct": _num(nota) if nota not in (None, "") else None})
    materias = []; vistas = set(); total = 0
    brutas = _lista(dados.get("materias"))
    if not brutas or len(brutas) > cfg.MAX_MATERIAS: raise DadosEditalInvalidos("seleção de matérias inválida")
    for m in brutas:
        id_materia = _int(m.get("id_materia"), "matéria")
        if id_materia in vistas: raise DadosEditalInvalidos("matéria duplicada")
        vistas.add(id_materia)
        bloco = m.get("bloco_indice")
        if bloco not in (None, ""):
            bloco = _int(bloco, "bloco", positivo=False)
            if bloco >= len(blocos): raise DadosEditalInvalidos("bloco inexistente")
        topicos = []; ids = set()
        for t in _lista(m.get("topicos")):
            id_topico = _int(t.get("id_topico") if isinstance(t, Mapping) else t, "tópico")
            if id_topico in ids: raise DadosEditalInvalidos("tópico duplicado")
            ids.add(id_topico)
            topicos.append({"id_topico": id_topico, "peso_manual": _peso(t.get("peso_manual"), "peso do tópico") if isinstance(t, Mapping) else None})
        if not topicos: raise DadosEditalInvalidos("cada matéria precisa de tópicos")
        total += len(topicos)
        materias.append({"id_materia": id_materia, "bloco_indice": bloco,
            "qtd_questoes": _int(m["qtd_questoes"], "quantidade") if m.get("qtd_questoes") not in (None, "") else None,
            "pontos_por_questao": _peso(m.get("pontos_por_questao", 1), "pontos", False),
            "peso_manual": _peso(m.get("peso_manual"), "peso da matéria"), "topicos": topicos})
    if total > cfg.MAX_TOPICOS: raise DadosEditalInvalidos("excesso de tópicos")
    return {"blocos": blocos, "materias": materias}



def salvar_edital(id_usuario, dados, *, id_edital=None, repo=None):
    if not isinstance(dados, Mapping): raise DadosEditalInvalidos("dados inválidos")
    titulo = str(dados.get("titulo") or "").strip()
    if not 3 <= len(titulo) <= cfg.MAX_TITULO: raise DadosEditalInvalidos("título deve ter 3 a 160 caracteres")
    repo = _repo(repo)
    if id_edital is not None: _carregar(repo, id_edital, id_usuario)
    identificador = repo.salvar_edital(_int(id_usuario, "usuário"), id_edital, titulo,
        _estrutura(dados), _preferencias(dados))
    return {"id_edital": identificador, "titulo": titulo}


def criar_edital(id_usuario, dados, *, repo=None):
    return salvar_edital(id_usuario, dados, repo=repo)


def editar_edital(id_edital, id_usuario, dados, *, repo=None):
    return salvar_edital(id_usuario, dados, id_edital=id_edital, repo=repo)


def obter_estrutura_edital(id_edital, id_usuario, *, repo=None):
    dados = _repo(repo).obter_estrutura_edital(id_edital, id_usuario)
    if not dados: raise EditalNaoEncontrado("Edital não encontrado ou sem permissão.")
    return dados


def obter_modelo_edital(id_edital, id_usuario, *, repo=None):
    return obter_estrutura_edital(id_edital, id_usuario, repo=repo)


def duplicar_edital(id_edital, id_usuario, *, repo=None):
    dados = obter_estrutura_edital(id_edital, id_usuario, repo=repo)
    dados = {**dados, **dados.get("preferencias", {}), "titulo": f"Cópia de {dados['titulo']}"[:cfg.MAX_TITULO]}
    return criar_edital(id_usuario, dados, repo=repo)


def listar_modelos(*, repo=None): return _repo(repo).listar_modelos()


def novo_de_modelo(id_modelo, id_usuario, *, repo=None):
    repo = _repo(repo); modelo = repo.obter_modelo(_int(id_modelo, "modelo"))
    if not modelo: raise EditalNaoEncontrado("Modelo não encontrado.")
    conteudo = _dict(modelo.get("conteudo"))
    dados = {**conteudo, "titulo": modelo["titulo"], "banca_alvo": modelo.get("banca"),
        "orgao_alvo": modelo.get("orgao"), "cargo_alvo": modelo.get("cargo")}
    return criar_edital(id_usuario, dados, repo=repo)


def previsualizar_importancia(dados, incidencias=None):
    estrutura = _estrutura(dados)
    materias = algo.calcular_importancia_materias(estrutura["materias"], estrutura["blocos"])
    topicos = [dict(t, id_materia=m["id_materia"]) for m in estrutura["materias"] for t in m["topicos"]]
    importancias = algo.calcular_importancia_topicos(topicos, incidencias or [], materias)
    return {"materias": {str(k): round(v * 100, 4) for k, v in materias.items()},
        "topicos": {str(k): round(v * 100, 4) for k, v in importancias.items()}}


def listar_editais(id_usuario, *, repo=None, agora=None):
    repo = _repo(repo); momento = _agora(agora)
    try:
        dados = _dict(repo.obter_cards(_int(id_usuario, "usuário"))).get("editais", [])
        compatibilidade = False
    except edital_repo.MigracaoEditalPendente:
        compatibilidade = True
        # Compatibilidade de leitura: não fabrica métricas nem impede o acesso
        # aos editais antigos enquanto a migration v2 não estiver aplicada.
        dados = [{"edital": edital, "_compatibilidade": True}
            for edital in repo.listar_editais(_int(id_usuario, "usuário"))]
    saida = []
    for bruto in _lista(dados):
        edital = dict(bruto.get("edital") or {}); edital.setdefault("status", "ativo")
        edital.setdefault("numero_ciclo", 1)
        if bruto.get("_compatibilidade"):
            edital.update({"nota_projetada": None, "progresso_ciclo": None,
                "riscos_eliminacao": [], "compatibilidade": True})
            saida.append(edital)
            continue
        materias = _lista(bruto.get("materias")); blocos = _lista(bruto.get("blocos")); topicos = _lista(bruto.get("topicos"))
        importancias = algo.calcular_importancia_materias(materias, blocos)
        necessidades = {}
        nota = 0.0
        for m in materias:
            mid = int(m["id_materia"]); filhos = [t for t in topicos if int(t["id_materia"]) == mid]
            ns = [algo.calcular_necessidade(t, momento) for t in filhos]
            necessidades[mid] = sum(ns) / len(ns) if ns else 0.0
            rp = sum(_num(t.get("resolvidas_pond")) for t in filhos); ap = sum(_num(t.get("acertadas_pond")) for t in filhos)
            m["importancia"] = importancias.get(mid, 0.0)
            m["dominio"] = algo.calcular_dominio(ap, rp)
            nota += m["importancia"] * m["dominio"] * 100
        cotas = algo.calcular_cotas_ciclo(materias, necessidades, len(topicos))
        feitas = {int(f["id_materia"]): int(f.get("quantidade", 0)) for f in _lista(bruto.get("feitas"))}
        riscos = [b for b in _projetoes_blocos({"blocos": blocos, "materias": materias}) if b.get("risco") in ("amarelo", "vermelho")]
        edital.update({"nota_projetada": round(nota, 1), "progresso_ciclo": round(algo.percentual_ciclo(cotas, feitas), 1),
            "cotas": cotas, "feitas": feitas, "riscos_eliminacao": riscos})
        saida.append(edital)
    return ListaEditais(saida, compatibilidade=compatibilidade)


def atualizar_status(id_edital, id_usuario, status, *, repo=None):
    _carregar(_repo(repo), id_edital, id_usuario)
    if not _repo(repo).atualizar_status(id_edital, id_usuario, status):
        raise EditalNaoEncontrado("Edital não encontrado ou sem permissão.")
    return {"sucesso": True, "status": status}


def excluir_edital(id_edital, id_usuario, *, repo=None):
    _carregar(_repo(repo), id_edital, id_usuario)
    return _repo(repo).excluir_edital(id_edital, id_usuario)

