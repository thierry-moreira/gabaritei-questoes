"""Importação opcional de texto do edital com IA (etapa 3b do assistente).

O texto colado pelo aluno é interpretado pelo provedor BYOK configurado na
conta. A IA devolve nomes de matérias e tópicos; o casamento com a taxonomia
real acontece aqui, de forma determinística e testável, sem gravar nada.

Decisões:
* a IA nunca devolve IDs — IDs só saem do catálogo do banco;
* nomes são comparados sem acentos, maiúsculas ou pontuação;
* primeiro tenta exato/contido, depois similaridade (`difflib`);
* o que não casar volta em `nao_encontrados` para o aluno revisar na tela;
* o texto não é armazenado nem enviado a outro lugar além do provedor do aluno.
"""

from __future__ import annotations

import difflib
import json
import re
import unicodedata
from typing import Any, Callable, Mapping, Sequence

LIMITE_TEXTO = 20_000
TAMANHO_MINIMO_TEXTO = 40
LIMITE_NOMES = 200
LIMITE_TAMANHO_NOME = 160

LIMIAR_MATERIA = 0.82
LIMIAR_TOPICO = 0.86

PROMPT_SISTEMA = (
    "Você organiza editais de concurso para um aplicativo de estudos. "
    "Leia o texto e identifique apenas as matérias e os assuntos que fazem "
    "parte do conteúdo programático. Responda SOMENTE com JSON válido, sem "
    "markdown e sem explicações, no formato: "
    '{"materias":[{"nome":"Língua Portuguesa",'
    '"topicos":["Crase","Concordância"]}]}. '
    "Use os nomes como aparecem no texto; não invente assuntos e não repita "
    "itens. Se não houver conteúdo programático no texto, devolva "
    '{"materias":[]}.'
)


class ErroImportacaoEdital(ValueError):
    """Falha controlada da importação por IA."""

    def __init__(self, mensagem: str, *, codigo: str = "invalido"):
        super().__init__(mensagem)
        self.codigo = codigo


# ---------------------------------------------------------------------------
# Normalização e casamento de nomes
# ---------------------------------------------------------------------------
def normalizar_nome(valor: Any) -> str:
    """Minúsculas, sem acentos e sem pontuação, com espaços simples."""
    if valor is None:
        return ""
    decomposto = unicodedata.normalize("NFD", str(valor))
    sem_acento = "".join(
        caractere
        for caractere in decomposto
        if unicodedata.category(caractere) != "Mn"
    )
    return " ".join(
        re.sub(r"[^a-z0-9]+", " ", sem_acento.casefold()).split()
    )


def _comparar(nome: Any, alvo: Any) -> tuple[int, float]:
    """Categoria e similaridade entre o nome sugerido e o nome do catálogo."""
    nome_normalizado = normalizar_nome(nome)
    alvo_normalizado = normalizar_nome(alvo)
    if not nome_normalizado or not alvo_normalizado:
        return (0, 0.0)
    if nome_normalizado == alvo_normalizado:
        return (4, 1.0)
    if len(nome_normalizado) >= 4 and (
        nome_normalizado in alvo_normalizado
        or alvo_normalizado in nome_normalizado
    ):
        return (
            3,
            len(nome_normalizado) / max(len(alvo_normalizado), 1),
        )

    tokens_nome = set(nome_normalizado.split())
    tokens_alvo = set(alvo_normalizado.split())
    if (
        len(nome_normalizado) >= 4
        and tokens_nome
        and tokens_nome <= tokens_alvo
    ):
        return (2, len(tokens_nome) / max(len(tokens_alvo), 1))

    return (
        1,
        difflib.SequenceMatcher(
            None, nome_normalizado, alvo_normalizado
        ).ratio(),
    )


def _melhor_candidato(
    nome: str, candidatos: Sequence[Mapping[str, Any]], limiar: float
) -> Mapping[str, Any] | None:
    melhor = None
    melhor_chave = (0, 0.0, 0)
    for candidato in candidatos:
        categoria, similaridade = _comparar(nome, candidato.get("nome"))
        if categoria < 3 and similaridade < limiar:
            continue
        chave = (
            categoria,
            similaridade,
            -int(candidato.get("id") or 0),
        )
        if melhor is None or chave > melhor_chave:
            melhor = candidato
            melhor_chave = chave
    return melhor


def _achatar_catalogo(catalogo: Mapping[str, Any]) -> tuple[list, list]:
    materias = []
    topicos = []
    for materia in catalogo.get("materias") or []:
        if not isinstance(materia, Mapping):
            continue
        try:
            id_materia = int(materia.get("id_materia"))
        except (TypeError, ValueError, OverflowError):
            continue
        if id_materia <= 0:
            continue
        nome_materia = str(materia.get("nome_materia") or "").strip()
        materias.append(
            {
                "id": id_materia,
                "nome": nome_materia,
                "id_materia": id_materia,
            }
        )
        for topico in materia.get("topicos") or []:
            if not isinstance(topico, Mapping):
                continue
            try:
                id_topico = int(topico.get("id_topico"))
            except (TypeError, ValueError, OverflowError):
                continue
            if id_topico <= 0:
                continue
            topicos.append(
                {
                    "id": id_topico,
                    "nome": str(topico.get("nome_topico") or "").strip(),
                    "id_materia": id_materia,
                }
            )
    return materias, topicos


def selecionar_por_nomes(
    catalogo: Mapping[str, Any], grupos: Sequence[Mapping[str, Any]]
) -> dict:
    """Casa os nomes sugeridos pela IA com IDs reais do catálogo.

    Cada grupo traz uma matéria (opcional) e seus tópicos. A matéria dá
    contexto: os tópicos são procurados primeiro dentro dela. Quando o nome do
    tópico só existe em outra matéria, o casamento global ainda é tentado.
    """
    materias_catalogo, topicos_catalogo = _achatar_catalogo(catalogo)
    por_materia: dict[int, list] = {}
    for topico in topicos_catalogo:
        por_materia.setdefault(topico["id_materia"], []).append(topico)

    materias_selecionadas: set[int] = set()
    topicos_selecionados: set[int] = set()
    nao_encontrados: list[dict] = []
    reconhecidos_materias: dict[int, dict] = {}
    reconhecidos_topicos: dict[int, dict] = {}

    for grupo in grupos:
        if not isinstance(grupo, Mapping):
            continue
        nome_materia = str(grupo.get("materia") or "").strip()
        materia = None
        if nome_materia:
            materia = _melhor_candidato(
                nome_materia, materias_catalogo, LIMIAR_MATERIA
            )
            if materia is None:
                nao_encontrados.append(
                    {"tipo": "materia", "nome": nome_materia}
                )
            else:
                materias_selecionadas.add(materia["id_materia"])
                reconhecidos_materias[materia["id_materia"]] = {
                    "id_materia": materia["id_materia"],
                    "nome_materia": materia["nome"],
                    "nome_original": nome_materia,
                }

        candidatos = (
            por_materia.get(materia["id_materia"], [])
            if materia is not None
            else topicos_catalogo
        )
        for nome_topico in grupo.get("topicos") or []:
            nome_topico = str(nome_topico or "").strip()
            if not nome_topico:
                continue
            candidato = _melhor_candidato(
                nome_topico, candidatos, LIMIAR_TOPICO
            )
            if candidato is None and materia is not None:
                # Fallback: o tópico existe no catálogo, mas em outra matéria.
                candidato = _melhor_candidato(
                    nome_topico, topicos_catalogo, LIMIAR_TOPICO
                )
            if candidato is None:
                nao_encontrados.append(
                    {"tipo": "topico", "nome": nome_topico}
                )
                continue

            topicos_selecionados.add(candidato["id"])
            materias_selecionadas.add(candidato["id_materia"])
            reconhecidos_topicos[candidato["id"]] = {
                "id_topico": candidato["id"],
                "id_materia": candidato["id_materia"],
                "nome_topico": candidato["nome"],
                "nome_original": nome_topico,
            }

    return {
        "selecao": {
            "materias": sorted(materias_selecionadas),
            "topicos": sorted(topicos_selecionados),
        },
        "reconhecidos": {
            "materias": list(reconhecidos_materias.values()),
            "topicos": list(reconhecidos_topicos.values()),
        },
        "nao_encontrados": nao_encontrados,
    }


# ---------------------------------------------------------------------------
# Leitura da resposta da IA
# ---------------------------------------------------------------------------
def extrair_json(resposta: Any) -> dict:
    """Extrai o primeiro objeto JSON da resposta, tolerando cercas markdown."""
    texto = str(resposta or "").strip()
    if not texto:
        raise ErroImportacaoEdital(
            "A IA não devolveu uma resposta.", codigo="ia_invalida"
        )

    cerca = re.search(r"```(?:json)?\s*(.*?)```", texto, re.S | re.I)
    if cerca:
        texto = cerca.group(1).strip()

    inicio = texto.find("{")
    fim = texto.rfind("}")
    if inicio < 0 or fim <= inicio:
        raise ErroImportacaoEdital(
            "A IA não devolveu um JSON válido.", codigo="ia_invalida"
        )
    try:
        dados = json.loads(texto[inicio : fim + 1])
    except (TypeError, ValueError) as exc:
        raise ErroImportacaoEdital(
            "A IA não devolveu um JSON válido.", codigo="ia_invalida"
        ) from exc
    if not isinstance(dados, dict):
        raise ErroImportacaoEdital(
            "A IA não devolveu um JSON válido.", codigo="ia_invalida"
        )
    return dados


def _lista_de_nomes(valor: Any, campo: str) -> list[str]:
    if valor is None:
        return []
    if not isinstance(valor, (list, tuple)):
        raise ErroImportacaoEdital(
            f"Campo {campo} inválido na resposta da IA.",
            codigo="ia_invalida",
        )

    nomes = []
    for item in valor:
        if not isinstance(item, str):
            continue
        nome = item.strip()
        if not nome:
            continue
        nomes.append(nome[:LIMITE_TAMANHO_NOME])
        if len(nomes) > LIMITE_NOMES:
            raise ErroImportacaoEdital(
                "A IA devolveu itens demais para revisar.",
                codigo="ia_invalida",
            )
    return nomes


def extrair_grupos(dados: Mapping[str, Any]) -> list[dict]:
    """Aceita o formato agrupado e, por robustez, listas planas de nomes."""
    materias_raw = dados.get("materias")
    grupos: list[dict] = []

    if materias_raw is not None:
        if not isinstance(materias_raw, (list, tuple)):
            raise ErroImportacaoEdital(
                "Campo materias inválido na resposta da IA.",
                codigo="ia_invalida",
            )
        for item in materias_raw:
            if isinstance(item, str):
                nome = item.strip()
                if nome:
                    grupos.append(
                        {
                            "materia": nome[:LIMITE_TAMANHO_NOME],
                            "topicos": [],
                        }
                    )
                continue
            if not isinstance(item, Mapping):
                continue
            nome = (
                item.get("nome")
                or item.get("materia")
                or item.get("nome_materia")
            )
            nome = str(nome).strip()[:LIMITE_TAMANHO_NOME] if nome else None
            grupos.append(
                {
                    "materia": nome or None,
                    "topicos": _lista_de_nomes(
                        item.get("topicos"), "topicos"
                    ),
                }
            )

    topicos_planos = _lista_de_nomes(dados.get("topicos"), "topicos")
    if topicos_planos:
        grupos.append({"materia": None, "topicos": topicos_planos})

    return grupos


# ---------------------------------------------------------------------------
# Orquestração com o provedor de IA
# ---------------------------------------------------------------------------
def interpretar_edital(
    id_usuario: Any,
    texto: Any,
    *,
    catalogo: Mapping[str, Any],
    chamar: Callable[..., str] | None = None,
    configurada: Callable[[Any], bool] | None = None,
) -> dict:
    """Interpreta o texto com a IA do aluno e devolve a seleção casada.

    `chamar` e `configurada` são injetáveis nos testes; em produção usam a
    camada BYOK (`provedores_ia`). Nada é gravado no banco.
    """
    try:
        usuario = int(id_usuario)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ErroImportacaoEdital(
            "Usuário inválido.", codigo="invalido"
        ) from exc
    if usuario <= 0:
        raise ErroImportacaoEdital("Usuário inválido.", codigo="invalido")

    conteudo = str(texto or "").strip()
    if len(conteudo) < TAMANHO_MINIMO_TEXTO:
        raise ErroImportacaoEdital(
            "Cole um trecho maior do edital para a IA analisar.",
            codigo="texto_curto",
        )
    if len(conteudo) > LIMITE_TEXTO:
        raise ErroImportacaoEdital(
            f"O texto deve ter no máximo {LIMITE_TEXTO} caracteres.",
            codigo="texto_longo",
        )

    if not catalogo or not catalogo.get("materias"):
        raise ErroImportacaoEdital(
            "O catálogo de matérias está vazio.", codigo="catalogo_vazio"
        )

    from provedores_ia import (  # import tardio: testes puros não precisam de IA
        MSG_NAO_CONFIGURADA,
        chamar_ia,
        ia_configurada,
    )

    verificar = configurada or ia_configurada
    if not verificar(usuario):
        raise ErroImportacaoEdital(
            MSG_NAO_CONFIGURADA, codigo="sem_config"
        )

    gerar = chamar or chamar_ia
    try:
        resposta = gerar(
            usuario,
            system_prompt=PROMPT_SISTEMA,
            conteudo=[{"type": "text", "text": conteudo}],
            temperature=0.0,
        )
    except Exception as exc:
        if getattr(exc, "codigo", None) == "sem_config":
            raise ErroImportacaoEdital(
                MSG_NAO_CONFIGURADA, codigo="sem_config"
            ) from exc
        raise ErroImportacaoEdital(
            "Não foi possível analisar o texto agora. Tente novamente.",
            codigo="ia_falhou",
        ) from exc

    grupos = extrair_grupos(extrair_json(resposta))
    if not any(grupo.get("materia") or grupo.get("topicos") for grupo in grupos):
        raise ErroImportacaoEdital(
            "Não encontramos matérias ou tópicos no texto.",
            codigo="sem_resultado",
        )

    resultado = selecionar_por_nomes(catalogo, grupos)
    if (
        not resultado["selecao"]["materias"]
        and not resultado["selecao"]["topicos"]
    ):
        raise ErroImportacaoEdital(
            "Não conseguimos casar os nomes do texto com o catálogo. "
            "Selecione os assuntos manualmente.",
            codigo="sem_resultado",
        )

    resultado["caracteres"] = len(conteudo)
    return resultado
