"""Única camada de acesso ao Supabase do Edital v2."""
from __future__ import annotations

import uuid as uuidlib
from datetime import datetime, timezone
from typing import Any, Iterable

from banco_dados_aluno import supabase
from utils import safe_execute

RPC_DESEMPENHO = "fn_edital_desempenho"
RPC_DESEMPENHO_SUBTOPICOS = "fn_edital_desempenho_subtopicos"
RPC_INCIDENCIA = "fn_edital_incidencia"
RPC_COTAS_CICLO = "fn_edital_cotas_ciclo"
RPC_EVOLUCAO = "fn_edital_evolucao"
RPC_CARDS = "fn_edital_cards"
RPC_POOL = "fn_edital_pool"
RPC_REGISTRAR_RESPOSTA = "fn_edital_registrar_resposta"
RPC_AVANCAR_CICLO = "fn_edital_avancar_ciclo"
RPC_CATALOGO = "fn_edital_catalogo"
RPC_SALVAR = "fn_edital_salvar"


class MigracaoEditalPendente(RuntimeError):
    pass


class DadosEditalInvalidos(ValueError):
    pass


class ErroRespostaEdital(RuntimeError):
    pass


class ErroCriacaoEdital(RuntimeError):
    pass


def _deps(cliente=None, executar=None):
    return cliente or supabase, executar or safe_execute


def _positivo(valor: Any, campo: str) -> int:
    if isinstance(valor, bool) or valor is None:
        raise DadosEditalInvalidos(f"{campo} inválido")
    try:
        numero = int(valor)
    except (TypeError, ValueError, OverflowError) as exc:
        raise DadosEditalInvalidos(f"{campo} inválido") from exc
    if numero <= 0:
        raise DadosEditalInvalidos(f"{campo} inválido")
    return numero


def _uuid(valor: Any) -> str:
    try:
        return str(uuidlib.UUID(str(valor)))
    except (TypeError, ValueError, AttributeError) as exc:
        raise DadosEditalInvalidos("request_id inválido") from exc


def _rpc(nome: str, parametros: dict, *, cliente=None, executar=None, manter_lista=False):
    cliente, executar = _deps(cliente, executar)
    try:
        resposta = executar(cliente.rpc(nome, parametros))
    except Exception as exc:
        texto = str(exc)
        if "PGRST202" in texto or "Could not find the function" in texto:
            raise MigracaoEditalPendente(f"Aplique as migrations do Edital v2: falta {nome}.") from exc
        raise
    dados = getattr(resposta, "data", None)
    if isinstance(dados, list) and not manter_lista:
        return dados[0] if dados else None
    return dados


def _dict(dados: Any) -> dict:
    return dados if isinstance(dados, dict) else {}


def _linhas(resposta: Any) -> list[dict]:
    dados = getattr(resposta, "data", None)
    return dados if isinstance(dados, list) else []


def listar_editais(id_usuario: int, *, cliente=None, executar=None) -> list[dict]:
    cliente, executar = _deps(cliente, executar)
    resposta = executar(cliente.table("editais_ciclo").select("*")
        .eq("id_usuario", _positivo(id_usuario, "usuário")).order("criado_em", desc=True).limit(100))
    return _linhas(resposta)


def obter_edital(id_edital: int, id_usuario: int, *, cliente=None, executar=None) -> dict | None:
    cliente, executar = _deps(cliente, executar)
    resposta = executar(cliente.table("editais_ciclo").select("*")
        .eq("id_edital", _positivo(id_edital, "edital"))
        .eq("id_usuario", _positivo(id_usuario, "usuário")).limit(1))
    linhas = _linhas(resposta)
    return linhas[0] if linhas else None


def _consulta(nome: str, id_edital: int, id_usuario: int, *, cliente=None, executar=None) -> dict:
    return _dict(_rpc(nome, {"p_id_usuario": _positivo(id_usuario, "usuário"),
        "p_id_edital": _positivo(id_edital, "edital")}, cliente=cliente, executar=executar))


def obter_desempenho(id_edital: int, id_usuario: int, **deps) -> dict:
    return _consulta(RPC_DESEMPENHO, id_edital, id_usuario, **deps)


def obter_incidencia(id_edital: int, id_usuario: int, **deps) -> dict:
    return _consulta(RPC_INCIDENCIA, id_edital, id_usuario, **deps)


def obter_cotas_ciclo(id_edital: int, id_usuario: int, **deps) -> dict:
    return _consulta(RPC_COTAS_CICLO, id_edital, id_usuario, **deps)


def obter_evolucao(id_edital: int, id_usuario: int, **deps) -> dict:
    return _consulta(RPC_EVOLUCAO, id_edital, id_usuario, **deps)


def obter_desempenho_subtopicos(id_edital: int, id_usuario: int, *, somente_com_tentativas=False, **deps) -> dict:
    dados = _rpc(RPC_DESEMPENHO_SUBTOPICOS, {"p_id_usuario": id_usuario,
        "p_id_edital": id_edital, "p_somente_com_tentativas": bool(somente_com_tentativas)}, **deps)
    return _dict(dados)


def obter_cards(id_usuario: int, *, cliente=None, executar=None) -> dict:
    return _dict(_rpc(RPC_CARDS, {"p_id_usuario": _positivo(id_usuario, "usuário")}, cliente=cliente, executar=executar))


def obter_catalogo(*, cliente=None, executar=None) -> dict:
    return _dict(_rpc(RPC_CATALOGO, {}, cliente=cliente, executar=executar))


def buscar_pool(id_edital: int, id_usuario: int, id_topico: int, nivel: str, *,
    limite=200, excluir: Iterable[int] | None = None, cliente=None, executar=None) -> list[dict]:
    if nivel not in ("inedita", "errada", "acertada_antiga"):
        raise DadosEditalInvalidos("nível de pool inválido")
    excluidos = [_positivo(v, "questão excluída") for v in (excluir or [])]
    if len(excluidos) > 500:
        raise DadosEditalInvalidos("lista de exclusão muito grande")
    dados = _rpc(RPC_POOL, {"p_id_usuario": id_usuario, "p_id_edital": id_edital,
        "p_id_topico": id_topico, "p_nivel": nivel, "p_limite": min(500, max(1, int(limite))),
        "p_excluir": excluidos}, cliente=cliente, executar=executar, manter_lista=True)
    return dados if isinstance(dados, list) else []


def registrar_resposta(id_edital: int, id_usuario: int, id_questao: int, id_alternativa: int, *,
    request_id: Any, tempo_resposta_ms: Any = None, cliente=None, executar=None) -> dict:
    tempo = None
    if tempo_resposta_ms is not None:
        try:
            tempo = int(tempo_resposta_ms)
        except (TypeError, ValueError, OverflowError) as exc:
            raise DadosEditalInvalidos("tempo de resposta inválido") from exc
        if tempo <= 0 or tempo > 86_400_000:
            raise DadosEditalInvalidos("tempo de resposta inválido")
    dados = _dict(_rpc(RPC_REGISTRAR_RESPOSTA, {"p_id_usuario": _positivo(id_usuario, "usuário"),
        "p_id_edital": _positivo(id_edital, "edital"), "p_id_questao": _positivo(id_questao, "questão"),
        "p_id_alternativa": _positivo(id_alternativa, "alternativa"), "p_request_id": _uuid(request_id),
        "p_tempo_resposta_ms": tempo}, cliente=cliente, executar=executar))
    if dados.get("sucesso") is not True:
        raise ErroRespostaEdital("A RPC não devolveu uma resposta válida")
    return dados


def avancar_ciclo(id_edital: int, id_usuario: int, numero_esperado: int, **deps) -> dict:
    return _dict(_rpc(RPC_AVANCAR_CICLO, {"p_id_usuario": id_usuario,
        "p_id_edital": id_edital, "p_numero_esperado": numero_esperado}, **deps))


def listar_alternativas(id_questao: int, *, cliente=None, executar=None) -> list[dict]:
    cliente, executar = _deps(cliente, executar)
    resposta = executar(cliente.table("alternativas_questao")
        .select("id_alternativa,letra,texto_alternativa").eq("id_questao", id_questao).order("letra"))
    return _linhas(resposta)


def obter_questao_do_edital(id_edital: int, id_usuario: int, id_questao: int, *, cliente=None, executar=None) -> dict | None:
    if obter_edital(id_edital, id_usuario, cliente=cliente, executar=executar) is None:
        return None
    cliente, executar = _deps(cliente, executar)
    colunas = ("id_questao,enunciado,url_imagem,status,texto_base,titulo_referencia,id_subtopico,"
        "tipo_questao,nome_cargo,id_cargo,nome_orgao,id_orgao,nome_materia,id_materia,"
        "descritivo_nivel,id_nivel,ano,nome_banca,id_banca,nome_topico,id_topico")
    resposta = executar(cliente.table("view_questoes_completa").select(colunas)
        .eq("id_questao", _positivo(id_questao, "questão")).eq("status", "publicada").limit(1))
    linhas = _linhas(resposta)
    if not linhas:
        return None
    questao = dict(linhas[0])
    questao.pop("resposta_correta", None)
    questao.pop("comentario_gabarito", None)
    resposta = executar(cliente.table("editais_materias").select("id_edital_materia,editais_topicos!inner(id_edital_topico)")
        .eq("id_edital", id_edital).eq("id_materia", questao.get("id_materia"))
        .eq("editais_topicos.id_topico", questao.get("id_topico")).limit(1))
    if not _linhas(resposta):
        return None
    return {"questao": questao, "alternativas": listar_alternativas(id_questao, cliente=cliente, executar=executar)}


def salvar_edital(id_usuario: int, id_edital: int | None, titulo: str, estrutura: dict,
    preferencias: dict, *, cliente=None, executar=None) -> int:
    dados = _dict(_rpc(RPC_SALVAR, {"p_id_usuario": _positivo(id_usuario, "usuário"),
        "p_id_edital": id_edital, "p_titulo": titulo, "p_estrutura": estrutura,
        "p_preferencias": preferencias}, cliente=cliente, executar=executar))
    if dados.get("sucesso") is not True:
        raise ErroCriacaoEdital("Não foi possível salvar o edital")
    return int(dados["id_edital"])


def obter_estrutura_edital(id_edital: int, id_usuario: int, *, cliente=None, executar=None) -> dict | None:
    edital = obter_edital(id_edital, id_usuario, cliente=cliente, executar=executar)
    if edital is None:
        return None
    cliente, executar = _deps(cliente, executar)
    blocos = _linhas(executar(cliente.table("editais_blocos").select("*").eq("id_edital", id_edital).order("ordem")))
    materias = _linhas(executar(cliente.table("editais_materias")
        .select("*,editais_topicos(*)").eq("id_edital", id_edital).order("ordem")))
    indice_blocos = {b["id_edital_bloco"]: i for i, b in enumerate(blocos)}
    saida_materias = []
    for m in materias:
        saida_materias.append({"id_materia": m.get("id_materia"), "bloco_indice": indice_blocos.get(m.get("id_edital_bloco")),
            "qtd_questoes": m.get("qtd_questoes"), "pontos_por_questao": m.get("pontos_por_questao"),
            "peso_manual": m.get("peso_manual"), "topicos": [{"id_topico": t.get("id_topico"),
            "peso_manual": t.get("peso_manual")} for t in m.get("editais_topicos") or []]})
    preferencias = {campo: edital.get(campo) for campo in ("banca_alvo", "orgao_alvo", "cargo_alvo", "data_prova", "filtros", "tamanho_sessao")}
    return {"id_edital": id_edital, "titulo": edital.get("titulo"), "blocos": blocos,
        "materias": saida_materias, "preferencias": preferencias}


def atualizar_status(id_edital: int, id_usuario: int, status: str, *, cliente=None, executar=None) -> bool:
    if status not in ("ativo", "pausado", "concluido", "arquivado"):
        raise DadosEditalInvalidos("status inválido")
    cliente, executar = _deps(cliente, executar)
    agora = datetime.now(timezone.utc).isoformat()
    resposta = executar(cliente.table("editais_ciclo").update({"status": status, "atualizado_em": agora})
        .eq("id_edital", id_edital).eq("id_usuario", id_usuario))
    return bool(_linhas(resposta))


def excluir_edital(id_edital: int, id_usuario: int, *, cliente=None, executar=None) -> bool:
    cliente, executar = _deps(cliente, executar)
    resposta = executar(cliente.table("editais_ciclo").delete().eq("id_edital", id_edital)
        .eq("id_usuario", id_usuario))
    return bool(_linhas(resposta))


def listar_modelos(*, cliente=None, executar=None) -> list[dict]:
    cliente, executar = _deps(cliente, executar)
    return _linhas(executar(cliente.table("editais_modelos")
        .select("id_modelo,titulo,banca,orgao,cargo,ano,conteudo")
        .eq("publicado", True).order("titulo").limit(100)))


def obter_modelo(id_modelo: int, *, cliente=None, executar=None) -> dict | None:
    cliente, executar = _deps(cliente, executar)
    linhas = _linhas(executar(cliente.table("editais_modelos").select("*")
        .eq("id_modelo", _positivo(id_modelo, "modelo")).eq("publicado", True).limit(1)))
    return linhas[0] if linhas else None


def listar_bancas(*, cliente=None, executar=None) -> list[dict]:
    cliente, executar = _deps(cliente, executar)
    return _linhas(executar(cliente.table("bancas").select("id_banca,nome_banca").order("nome_banca")))


def _valores_view(coluna: str, *, cliente=None, executar=None) -> list[str]:
    cliente, executar = _deps(cliente, executar)
    linhas = _linhas(executar(cliente.table("view_questoes_completa").select(coluna)
        .eq("status", "publicada").not_.is_(coluna, "null").limit(5000)))
    return sorted({str(linha.get(coluna)).strip() for linha in linhas if linha.get(coluna)})


def listar_orgaos(**deps) -> list[str]:
    return _valores_view("nome_orgao", **deps)


def listar_cargos(**deps) -> list[str]:
    return _valores_view("nome_cargo", **deps)


def listar_escolaridades(**deps) -> list[str]:
    return _valores_view("descritivo_nivel", **deps)


def listar_modalidades(**deps) -> list[str]:
    return _valores_view("tipo_questao", **deps)
