"""Acesso a dados do Edital em Questões v2.

Este módulo é a única porta de entrada para as RPCs novas e para as consultas
do edital que o motor adaptativo consome. As rotas não conhecem nomes de RPC
nem formatos de JSON: recebem dicionários/listas já normalizados.

As funções aceitam `cliente` e `executar` para injeção de dependência nos
testes, seguindo o padrão de `filtros_questoes.py` e das rotas atuais.

As migrations correspondentes vivem em `docs/migrations/edital_v2_fase1_*.sql`
e NÃO são aplicadas automaticamente pelo app. Enquanto não estiverem aplicadas,
as chamadas RPC levantam `MigracaoEditalPendente`, que a rota pode converter em
uma mensagem amigável (HTTP 503).
"""

from __future__ import annotations

import uuid as uuidlib
from datetime import date, datetime
from typing import Any, Iterable

from banco_dados_aluno import supabase
from utils import safe_execute

# Nomes versionados das RPCs. Mantidos aqui para evitar strings espalhadas.
RPC_DESEMPENHO = "fn_edital_desempenho"
RPC_DESEMPENHO_SUBTOPICOS = "fn_edital_desempenho_subtopicos"
RPC_INCIDENCIA = "fn_edital_incidencia"
RPC_COTAS_CICLO = "fn_edital_cotas_ciclo"
RPC_POOL = "fn_edital_pool"
RPC_REGISTRAR_RESPOSTA = "fn_edital_registrar_resposta"
RPC_CATALOGO = "fn_edital_catalogo"
RPC_CRIAR = "fn_edital_criar"

LIMITE_POOL_PADRAO = 60
LIMITE_POOL_MAXIMO = 200
INTERVALO_REVISAO_PADRAO = 3
INTERVALO_RETENCAO_PADRAO = 7
PAPEIS_POOL = ("cobertura", "revisao", "prioridade")
MAXIMO_EXCLUIDOS = 500


class MigracaoEditalPendente(RuntimeError):
    """A migration da Fase 1 ainda não foi aplicada no banco consultado."""


class DadosEditalInvalidos(ValueError):
    """Parâmetro inválido para uma operação do edital."""


class ErroRespostaEdital(RuntimeError):
    """A RPC de resposta não devolveu o contrato esperado."""


class ErroCriacaoEdital(RuntimeError):
    """A RPC de criação não devolveu o contrato esperado."""


def _deps(cliente=None, executar=None):
    return cliente or supabase, executar or safe_execute


def _inteiro_positivo(valor: Any, campo: str) -> int:
    if isinstance(valor, bool):
        raise DadosEditalInvalidos(f"{campo} inválido")
    try:
        numero = int(valor)
    except (TypeError, ValueError) as exc:
        raise DadosEditalInvalidos(f"{campo} inválido") from exc
    if numero <= 0:
        raise DadosEditalInvalidos(f"{campo} inválido")
    return numero


def _normalizar_papel(papel: Any) -> str | None:
    if papel is None:
        return None
    texto = str(papel).strip().lower()
    if not texto:
        return None
    if texto not in PAPEIS_POOL:
        raise DadosEditalInvalidos(
            "papel inválido: use cobertura, revisao ou prioridade"
        )
    return texto


def _normalizar_limite(limite: Any) -> int:
    try:
        numero = int(limite)
    except (TypeError, ValueError) as exc:
        raise DadosEditalInvalidos("limite inválido") from exc
    return max(1, min(LIMITE_POOL_MAXIMO, numero))


def _normalizar_intervalo(valor: Any, padrao: int) -> int:
    if valor is None:
        return padrao
    try:
        numero = int(valor)
    except (TypeError, ValueError) as exc:
        raise DadosEditalInvalidos("intervalo inválido") from exc
    return max(0, min(3650, numero))


def _normalizar_excluir(excluir: Iterable[Any] | None) -> list[int]:
    if not excluir:
        return []
    ids = [_inteiro_positivo(valor, "id de questão excluída") for valor in excluir]
    # Preserva a ordem e remove repetidos sem depender de hash de int.
    vistos: set[int] = set()
    saida = []
    for identificador in ids:
        if identificador not in vistos:
            vistos.add(identificador)
            saida.append(identificador)
    if len(saida) > MAXIMO_EXCLUIDOS:
        raise DadosEditalInvalidos("lista de exclusão muito grande")
    return saida


def _normalizar_uuid(valor: Any, campo: str) -> str | None:
    if valor is None:
        return None
    if isinstance(valor, uuidlib.UUID):
        return str(valor)
    try:
        return str(uuidlib.UUID(str(valor)))
    except (TypeError, ValueError, AttributeError) as exc:
        raise DadosEditalInvalidos(f"{campo} inválido") from exc


def _inteiro_opcional(valor: Any) -> int | None:
    if isinstance(valor, bool) or valor is None:
        return None
    try:
        numero = int(valor)
    except (TypeError, ValueError, OverflowError):
        return None
    return numero if numero > 0 else None


def _normalizar_data(valor: Any) -> str | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, datetime):
        return valor.date().isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    texto = str(valor).strip()
    if not texto:
        return None
    try:
        return date.fromisoformat(texto).isoformat()
    except ValueError as exc:
        raise DadosEditalInvalidos("data da prova inválida") from exc


def _executar(consulta, executar):
    return executar(consulta)


def _dados_json(resposta) -> dict:
    dados = getattr(resposta, "data", None)
    if isinstance(dados, list):
        dados = dados[0] if dados else None
    return dados if isinstance(dados, dict) else {}


def _rpc(nome: str, parametros: dict, *, cliente=None, executar=None):
    cliente, executar = _deps(cliente, executar)
    try:
        resposta = _executar(cliente.rpc(nome, parametros), executar)
    except Exception as exc:
        texto = str(exc)
        if (
            "PGRST202" in texto
            or "Could not find the function" in texto
            or "function public." in texto and "does not exist" in texto
        ):
            raise MigracaoEditalPendente(
                f"A migration da Fase 1 não foi aplicada: falta {nome}."
            ) from exc
        raise
    return getattr(resposta, "data", None)


def listar_editais(id_usuario: int, *, cliente=None, executar=None) -> list[dict]:
    """Lista os editais do aluno, do mais recente para o mais antigo."""
    usuario = _inteiro_positivo(id_usuario, "id do usuário")
    cliente, executar = _deps(cliente, executar)
    resposta = _executar(
        cliente.table("editais_ciclo")
        .select("*")
        .eq("id_usuario", usuario)
        .order("criado_em", desc=True)
        .limit(100),
        executar,
    )
    return getattr(resposta, "data", None) or []


def listar_bancas(*, cliente=None, executar=None) -> list[dict]:
    """Bancas disponíveis para a preferência suave de banca-alvo."""
    cliente, executar = _deps(cliente, executar)
    resposta = _executar(
        cliente.table("bancas")
        .select("id_banca, nome_banca")
        .order("nome_banca"),
        executar,
    )
    return getattr(resposta, "data", None) or []


def obter_catalogo(*, cliente=None, executar=None) -> dict:
    """Catálogo de matérias/tópicos com a contagem de questões publicadas."""
    dados = _rpc(RPC_CATALOGO, {}, cliente=cliente, executar=executar)
    if isinstance(dados, list):
        dados = dados[0] if dados else None
    if not isinstance(dados, dict):
        dados = {}
    return {
        "materias": dados.get("materias") or [],
        "topicos": dados.get("topicos") or [],
    }


def obter_edital(
    id_edital: int, id_usuario: int, *, cliente=None, executar=None
) -> dict | None:
    """Carrega um edital do próprio aluno; devolve None quando não existe."""
    edital = _inteiro_positivo(id_edital, "id do edital")
    usuario = _inteiro_positivo(id_usuario, "id do usuário")
    cliente, executar = _deps(cliente, executar)
    resposta = _executar(
        cliente.table("editais_ciclo")
        .select("*")
        .eq("id_edital", edital)
        .eq("id_usuario", usuario)
        .limit(1),
        executar,
    )
    linhas = getattr(resposta, "data", None) or []
    return linhas[0] if linhas else None


def obter_progresso(
    id_edital: int, id_usuario: int, *, cliente=None, executar=None
) -> dict | None:
    """Carrega o progresso do edital; o ownership é checado pelo edital."""
    edital = _inteiro_positivo(id_edital, "id do edital")
    usuario = _inteiro_positivo(id_usuario, "id do usuário")
    if obter_edital(edital, usuario, cliente=cliente, executar=executar) is None:
        return None

    cliente, executar = _deps(cliente, executar)
    resposta = _executar(
        cliente.table("editais_progresso")
        .select("*")
        .eq("id_edital", edital)
        .limit(1),
        executar,
    )
    linhas = getattr(resposta, "data", None) or []
    return linhas[0] if linhas else None


def listar_materias_topicos(
    id_edital: int, id_usuario: int, *, cliente=None, executar=None
) -> list[dict]:
    """Árvore de matérias e tópicos do edital, na ordem de exibição."""
    edital = _inteiro_positivo(id_edital, "id do edital")
    usuario = _inteiro_positivo(id_usuario, "id do usuário")
    if obter_edital(edital, usuario, cliente=cliente, executar=executar) is None:
        return []

    cliente, executar = _deps(cliente, executar)
    resposta = _executar(
        cliente.table("editais_materias")
        .select("*, materias(nome_materia), editais_topicos(*, topicos(nome_topico))")
        .eq("id_edital", edital)
        .order("ordem"),
        executar,
    )
    return getattr(resposta, "data", None) or []


def listar_alternativas(
    id_questao: int, *, cliente=None, executar=None
) -> list[dict]:
    """Alternativas exibíveis de uma questão, sem o gabarito.

    `is_correct` nunca sai do banco por aqui: a correção é decidida pela RPC
    transacional no momento da resposta. Assim o HTML da sessão de estudo não
    carrega o gabarito nem por acidente.
    """
    questao = _inteiro_positivo(id_questao, "id da questão")
    cliente, executar = _deps(cliente, executar)
    resposta = _executar(
        cliente.table("alternativas_questao")
        .select("id_alternativa, letra, texto_alternativa")
        .eq("id_questao", questao)
        .order("letra"),
        executar,
    )
    linhas = getattr(resposta, "data", None) or []
    alternativas = [
        dict(item) for item in linhas if isinstance(item, dict)
    ]
    alternativas.sort(key=lambda item: str(item.get("letra") or ""))
    return alternativas


def obter_questao_do_edital(
    id_edital: int, id_usuario: int, id_questao: int, *, cliente=None, executar=None
) -> dict | None:
    """Questão publicada que realmente pertence ao escopo do edital.

    A posse do edital é checada antes da questão e, além disso, a matéria e o
    tópico da questão precisam estar vinculados a esse edital. Devolve `None`
    quando qualquer elo não existe. O gabarito é removido do retorno; ele só
    aparece na resposta da RPC após o aluno responder.
    """
    edital = _inteiro_positivo(id_edital, "id do edital")
    usuario = _inteiro_positivo(id_usuario, "id do usuário")
    questao_id = _inteiro_positivo(id_questao, "id da questão")

    if obter_edital(edital, usuario, cliente=cliente, executar=executar) is None:
        return None

    cliente, executar = _deps(cliente, executar)
    resposta = _executar(
        cliente.table("view_questoes_completa")
        .select(
            "id_questao, enunciado, url_imagem, status, texto_base, "
            "titulo_referencia, id_subtopico, tipo_questao, nome_cargo, "
            "id_cargo, nome_orgao, id_orgao, nome_materia, id_materia, "
            "descritivo_nivel, id_nivel, ano, nome_banca, id_banca, "
            "nome_topico, id_topico"
        )
        .eq("id_questao", questao_id)
        .eq("status", "publicada")
        .limit(1),
        executar,
    )
    linhas = getattr(resposta, "data", None) or []
    if not linhas or not isinstance(linhas[0], dict):
        return None

    questao = dict(linhas[0])
    # Defense in depth if the view/query layer later starts adding columns.
    questao.pop("resposta_correta", None)
    questao.pop("comentario_gabarito", None)
    id_materia = _inteiro_opcional(questao.get("id_materia"))
    id_topico = _inteiro_opcional(questao.get("id_topico"))
    if id_materia is None or id_topico is None:
        return None

    resposta = _executar(
        cliente.table("editais_materias")
        .select("id_edital_materia")
        .eq("id_edital", edital)
        .eq("id_materia", id_materia)
        .limit(1),
        executar,
    )
    linhas = getattr(resposta, "data", None) or []
    if not linhas or not isinstance(linhas[0], dict):
        return None
    id_edital_materia = _inteiro_opcional(linhas[0].get("id_edital_materia"))
    if id_edital_materia is None:
        return None

    resposta = _executar(
        cliente.table("editais_topicos")
        .select("id_edital_topico")
        .eq("id_edital_materia", id_edital_materia)
        .eq("id_topico", id_topico)
        .limit(1),
        executar,
    )
    linhas = getattr(resposta, "data", None) or []
    if not linhas or not isinstance(linhas[0], dict):
        return None

    return {
        "questao": questao,
        "alternativas": listar_alternativas(
            questao_id, cliente=cliente, executar=executar
        ),
    }


def obter_estrutura_edital(
    id_edital: int, id_usuario: int, *, cliente=None, executar=None
) -> dict | None:
    """Estrutura normalizada do edital para usar como modelo no assistente.

    Devolve `None` quando o edital não existe ou não pertence ao aluno. A
    checagem de posse acontece antes de carregar a árvore de matérias/tópicos.
    """
    edital = obter_edital(
        id_edital, id_usuario, cliente=cliente, executar=executar
    )
    if edital is None:
        return None

    linhas = listar_materias_topicos(
        id_edital, id_usuario, cliente=cliente, executar=executar
    )

    materias = []
    for linha in linhas:
        if not isinstance(linha, dict):
            continue
        identificador = _inteiro_opcional(linha.get("id_materia"))
        if identificador is None:
            continue

        topicos = []
        for item in linha.get("editais_topicos") or []:
            if not isinstance(item, dict):
                continue
            id_topico = _inteiro_opcional(item.get("id_topico"))
            if id_topico is None:
                continue
            topicos.append(
                {
                    "id_topico": id_topico,
                    "peso_manual": item.get("peso"),
                }
            )
        if not topicos:
            continue

        materias.append(
            {
                "id_materia": identificador,
                "peso_manual": linha.get("peso"),
                "topicos": topicos,
            }
        )

    return {
        "id_edital": edital.get("id_edital"),
        "titulo": edital.get("titulo"),
        "banca_alvo_id": edital.get("banca_alvo_id"),
        "data_prova": edital.get("data_prova"),
        "materias": materias,
    }


def obter_desempenho(
    id_edital: int, id_usuario: int, *, cliente=None, executar=None
) -> dict:
    """Desempenho geral/matérias/tópicos derivado de historico_respostas."""
    edital = _inteiro_positivo(id_edital, "id do edital")
    usuario = _inteiro_positivo(id_usuario, "id do usuário")
    dados = _rpc(
        RPC_DESEMPENHO,
        {"p_id_usuario": usuario, "p_id_edital": edital},
        cliente=cliente,
        executar=executar,
    )
    if isinstance(dados, list):
        dados = dados[0] if dados else None
    return dados if isinstance(dados, dict) else {}


def obter_desempenho_subtopicos(
    id_edital: int,
    id_usuario: int,
    *,
    somente_com_tentativas: bool = True,
    cliente=None,
    executar=None,
) -> dict:
    """Desempenho por subtópico, ordenado do pior para o melhor."""
    edital = _inteiro_positivo(id_edital, "id do edital")
    usuario = _inteiro_positivo(id_usuario, "id do usuário")
    dados = _rpc(
        RPC_DESEMPENHO_SUBTOPICOS,
        {
            "p_id_usuario": usuario,
            "p_id_edital": edital,
            "p_somente_com_tentativas": bool(somente_com_tentativas),
        },
        cliente=cliente,
        executar=executar,
    )
    if isinstance(dados, list):
        dados = dados[0] if dados else None
    return dados if isinstance(dados, dict) else {}


def obter_incidencia(
    id_edital: int, id_usuario: int, *, cliente=None, executar=None
) -> dict:
    """Incidência histórica por matéria/tópico para inferir pesos."""
    edital = _inteiro_positivo(id_edital, "id do edital")
    usuario = _inteiro_positivo(id_usuario, "id do usuário")
    dados = _rpc(
        RPC_INCIDENCIA,
        {"p_id_usuario": usuario, "p_id_edital": edital},
        cliente=cliente,
        executar=executar,
    )
    if isinstance(dados, list):
        dados = dados[0] if dados else None
    return dados if isinstance(dados, dict) else {}


def obter_cotas_ciclo(
    id_edital: int, id_usuario: int, *, cliente=None, executar=None
) -> dict:
    """Capacidade e estado reais por matéria para o motor de cotas."""
    edital = _inteiro_positivo(id_edital, "id do edital")
    usuario = _inteiro_positivo(id_usuario, "id do usuário")
    dados = _rpc(
        RPC_COTAS_CICLO,
        {"p_id_usuario": usuario, "p_id_edital": edital},
        cliente=cliente,
        executar=executar,
    )
    if isinstance(dados, list):
        dados = dados[0] if dados else None
    return dados if isinstance(dados, dict) else {}


def buscar_pool(
    id_edital: int,
    id_usuario: int,
    *,
    limite: int = LIMITE_POOL_PADRAO,
    papel: str | None = None,
    excluir: Iterable[int] | None = None,
    intervalo_revisao_dias: int = INTERVALO_REVISAO_PADRAO,
    intervalo_retencao_dias: int = INTERVALO_RETENCAO_PADRAO,
    cliente=None,
    executar=None,
) -> list[dict]:
    """Candidatos do pool com prioridade, revisão e cobertura.

    O banco devolve os sinais; a proporção 60/20/20 é decidida pelo motor
    Python (`services/edital_algoritmo.py`) na Fase 2.
    """
    edital = _inteiro_positivo(id_edital, "id do edital")
    usuario = _inteiro_positivo(id_usuario, "id do usuário")
    dados = _rpc(
        RPC_POOL,
        {
            "p_id_usuario": usuario,
            "p_id_edital": edital,
            "p_limite": _normalizar_limite(limite),
            "p_papel": _normalizar_papel(papel),
            "p_excluir": _normalizar_excluir(excluir),
            "p_intervalo_revisao_dias": _normalizar_intervalo(
                intervalo_revisao_dias, INTERVALO_REVISAO_PADRAO
            ),
            "p_intervalo_retencao_dias": _normalizar_intervalo(
                intervalo_retencao_dias, INTERVALO_RETENCAO_PADRAO
            ),
        },
        cliente=cliente,
        executar=executar,
    )
    if isinstance(dados, dict):
        return dados.get("itens") or []
    return dados or []


def registrar_resposta(
    id_edital: int,
    id_usuario: int,
    id_questao: int,
    id_alternativa: int,
    *,
    request_id: str | uuidlib.UUID | None = None,
    tempo_resposta_ms: int | None = None,
    cliente=None,
    executar=None,
) -> dict:
    """Registra a resposta de forma transacional e idempotente.

    Retorna o contrato da RPC: `sucesso`, `correta`, `letra_correta`,
    `comentario`, `duplicada` e o desempenho atualizado de tópico/matéria.
    """
    edital = _inteiro_positivo(id_edital, "id do edital")
    usuario = _inteiro_positivo(id_usuario, "id do usuário")
    questao = _inteiro_positivo(id_questao, "id da questão")
    alternativa = _inteiro_positivo(id_alternativa, "id da alternativa")

    tempo = None
    if tempo_resposta_ms is not None:
        try:
            tempo = int(tempo_resposta_ms)
        except (TypeError, ValueError) as exc:
            raise DadosEditalInvalidos("tempo de resposta inválido") from exc
        if tempo <= 0 or tempo > 86_400_000:
            raise DadosEditalInvalidos("tempo de resposta inválido")

    dados = _rpc(
        RPC_REGISTRAR_RESPOSTA,
        {
            "p_id_usuario": usuario,
            "p_id_edital": edital,
            "p_id_questao": questao,
            "p_id_alternativa": alternativa,
            "p_request_id": _normalizar_uuid(request_id, "request_id"),
            "p_tempo_resposta_ms": tempo,
        },
        cliente=cliente,
        executar=executar,
    )
    if isinstance(dados, list):
        dados = dados[0] if dados else None
    if not isinstance(dados, dict) or dados.get("sucesso") is not True:
        raise ErroRespostaEdital("A RPC não devolveu uma resposta válida.")
    return dados


def criar_edital(
    id_usuario: int,
    titulo: str,
    estrutura: list[dict],
    *,
    banca_alvo_id: int | None = None,
    data_prova: str | None = None,
    cliente=None,
    executar=None,
) -> int:
    """Cria o edital de forma transacional e devolve o `id_edital`.

    A validação profunda (taxonomia, limites e pesos) é feita pela RPC. Aqui
    ficam apenas a normalização e a checagem de forma, para que erros óbvios
    não cheguem ao banco.
    """
    usuario = _inteiro_positivo(id_usuario, "id do usuário")
    texto = str(titulo or "").strip()
    if not texto:
        raise DadosEditalInvalidos("título inválido")
    if not isinstance(estrutura, (list, tuple)) or not estrutura:
        raise DadosEditalInvalidos("estrutura do edital inválida")

    banca = None
    if banca_alvo_id not in (None, ""):
        banca = _inteiro_positivo(banca_alvo_id, "id da banca")

    dados = _rpc(
        RPC_CRIAR,
        {
            "p_id_usuario": usuario,
            "p_titulo": texto,
            "p_estrutura": list(estrutura),
            "p_banca_alvo_id": banca,
            "p_data_prova": _normalizar_data(data_prova),
        },
        cliente=cliente,
        executar=executar,
    )
    if isinstance(dados, list):
        dados = dados[0] if dados else None
    if not isinstance(dados, dict) or dados.get("sucesso") is not True:
        raise ErroCriacaoEdital("A RPC não devolveu um edital criado.")

    try:
        identificador = int(dados.get("id_edital"))
    except (TypeError, ValueError, OverflowError) as exc:
        raise ErroCriacaoEdital("A RPC devolveu um id de edital inválido.") from exc
    if identificador <= 0:
        raise ErroCriacaoEdital("A RPC devolveu um id de edital inválido.")
    return identificador
