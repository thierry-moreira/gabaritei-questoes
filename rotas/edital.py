"""Rotas HTTP do Edital v2; regras de negócio ficam no serviço."""
from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user

from extensoes import limiter
from repositories.edital_repo import DadosEditalInvalidos as ErroRepo
from repositories.edital_repo import ErroRespostaEdital, MigracaoEditalPendente
from services import edital_importacao, edital_service
from utils import aluno_required

edital_bp = Blueprint("edital", __name__)


def _json():
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        raise edital_service.DadosEditalInvalidos("Envie um objeto JSON válido.")
    return dados


def _api_error(mensagem, status=400, codigo=None):
    corpo = {"sucesso": False, "erro": str(mensagem)}
    if codigo: corpo["codigo"] = codigo
    return jsonify(corpo), status


@edital_bp.errorhandler(edital_service.DadosEditalInvalidos)
@edital_bp.errorhandler(ErroRepo)
def _dados_invalidos(exc): return _api_error(exc, 400)


@edital_bp.errorhandler(edital_service.EditalNaoEncontrado)
def _nao_encontrado(exc):
    if request.is_json or "/api/" in request.path: return _api_error(exc, 404)
    flash(str(exc), "warning")
    return redirect(url_for("edital.painel_editais"))


@edital_bp.errorhandler(edital_service.QuestaoNaoEncontrada)
def _questao_invalida(exc): return _api_error(exc, 404)


@edital_bp.errorhandler(MigracaoEditalPendente)
def _migration(exc):
    if request.is_json or request.method != "GET" or "/api/" in request.path:
        return _api_error(exc, 503, "migracao_pendente")
    flash("Os recursos do Edital v2 ainda não estão disponíveis neste banco. "
          "Exibindo o modo de compatibilidade; aplique as migrations em desenvolvimento/teste para ativá-los.", "warning")
    return redirect(url_for("edital.painel_editais"))


@edital_bp.errorhandler(ErroRespostaEdital)
def _falha_resposta(exc): return _api_error("Não foi possível registrar a resposta.", 502)


@edital_bp.route("/aluno/editais")
@aluno_required
def painel_editais():
    editais = edital_service.listar_editais(current_user.id)
    return render_template("editais/index.html", editais=editais,
        modo_compatibilidade=getattr(editais, "compatibilidade", False))


@edital_bp.route("/aluno/editais/novo")
@aluno_required
def novo_edital():
    return render_template("editais/novo.html", edital=None,
        **edital_service.obter_dados_wizard(current_user.id))


@edital_bp.route("/aluno/editais/criar", methods=["POST"])
@limiter.limit("30 per hour")
@aluno_required
def criar_edital():
    resultado = edital_service.criar_edital(current_user.id, _json())
    return jsonify({"sucesso": True, **resultado, "redirect": url_for("edital.painel_editais")}), 201


@edital_bp.route("/aluno/editais/<int:id_edital>/editar", methods=["GET", "POST"])
@limiter.limit("30 per hour", methods=["POST"])
@aluno_required
def editar_edital(id_edital):
    if request.method == "POST":
        resultado = edital_service.editar_edital(id_edital, current_user.id, _json())
        return jsonify({"sucesso": True, **resultado})
    edital = edital_service.obter_estrutura_edital(id_edital, current_user.id)
    return render_template("editais/novo.html", edital=edital,
        **edital_service.obter_dados_wizard(current_user.id))


@edital_bp.route("/aluno/editais/previsualizar-importancia", methods=["POST"])
@limiter.limit("60 per hour")
@aluno_required
def previsualizar_importancia():
    dados = _json()
    return jsonify({"sucesso": True, **edital_service.previsualizar_importancia(
        dados, dados.get("incidencias"))})


@edital_bp.route("/aluno/editais/estudar/<int:id_edital>")
@aluno_required
def estudar_edital(id_edital):
    edital = edital_service.validar_posse_edital(id_edital, current_user.id)
    dados = edital_service.obter_dashboard(id_edital, current_user.id)
    return render_template("editais/estudar.html", id_edital=id_edital, edital=edital,
        materias=dados["materias"], topicos=dados["topicos"])


@edital_bp.route("/aluno/editais/<int:id_edital>/proxima", methods=["POST"])
@limiter.limit("180 per hour")
@aluno_required
def proxima_edital(id_edital):
    dados = _json()
    ultimos = dados.get("ultimos_topicos") or []
    excluir = dados.get("excluir") or []
    if not isinstance(ultimos, list) or len(ultimos) > 30 or not isinstance(excluir, list) or len(excluir) > 500:
        raise edital_service.DadosEditalInvalidos("histórico da sessão inválido")
    if dados.get("modo", "misto") not in ("misto", "foco"):
        raise edital_service.DadosEditalInvalidos("modo inválido")
    resultado = edital_service.proxima_questao(id_edital, current_user.id,
        tamanho_sessao=dados.get("tamanho_sessao"), ultimos_topicos=ultimos,
        modo=dados.get("modo", "misto"), foco=dados.get("foco"), excluir=excluir,
        indice=dados.get("indice", 0), topicos_esgotados=dados.get("topicos_esgotados"))
    if not resultado.get("estado_vazio"):
        resultado["html"] = render_template("editais/_questao.html", questao=resultado["questao"],
            alternativas=resultado["alternativas"], categoria=resultado["categoria"], motivo=resultado["motivo"])
    return jsonify(resultado)


@edital_bp.route("/aluno/editais/responder", methods=["POST"])
@limiter.limit("180 per hour")
@aluno_required
def responder_edital():
    dados = _json()
    resultado = edital_service.responder_questao(dados.get("id_edital"), current_user.id,
        dados.get("id_questao"), letra=dados.get("alternativa"), id_alternativa=dados.get("id_alternativa"),
        request_id=dados.get("request_id"), tempo_resposta_ms=dados.get("tempo_ms", dados.get("tempo_resposta_ms")),
        posicao=dados.get("posicao", 0), tamanho_sessao=dados.get("tamanho_sessao", 20))
    return jsonify(resultado)


@edital_bp.route("/aluno/editais/dashboard/<int:id_edital>")
@aluno_required
def dashboard_edital(id_edital):
    return render_template("editais/dashboard.html", **edital_service.obter_dashboard(id_edital, current_user.id))


@edital_bp.route("/aluno/editais/<int:id_edital>/api/estatisticas")
@aluno_required
def estatisticas_edital(id_edital):
    return jsonify({"sucesso": True, **edital_service.obter_dashboard(id_edital, current_user.id)})


@edital_bp.route("/aluno/editais/<int:id_edital>/status", methods=["POST"])
@aluno_required
def status_edital(id_edital):
    resultado = edital_service.atualizar_status(id_edital, current_user.id, _json().get("status"))
    return jsonify(resultado)


@edital_bp.route("/aluno/editais/<int:id_edital>/reiniciar-ciclo", methods=["POST"])
@aluno_required
def reiniciar_ciclo(id_edital):
    return jsonify(edital_service.reiniciar_ciclo(id_edital, current_user.id))


@edital_bp.route("/aluno/editais/<int:id_edital>/duplicar", methods=["POST"])
@limiter.limit("30 per hour")
@aluno_required
def duplicar_edital(id_edital):
    return jsonify({"sucesso": True, **edital_service.duplicar_edital(id_edital, current_user.id)}), 201


@edital_bp.route("/aluno/editais/excluir/<int:id_edital>", methods=["POST"])
@aluno_required
def excluir_edital(id_edital):
    if edital_service.excluir_edital(id_edital, current_user.id):
        flash("Edital excluído com sucesso.", "success")
    else:
        flash("Edital não encontrado.", "warning")
    return redirect(url_for("edital.painel_editais"))


@edital_bp.route("/api/editais/modelos")
@aluno_required
def modelos_editais():
    return jsonify({"sucesso": True, "modelos": edital_service.listar_modelos()})


@edital_bp.route("/aluno/editais/novo-de-modelo/<int:id_modelo>", methods=["POST"])
@limiter.limit("30 per hour")
@aluno_required
def novo_de_modelo(id_modelo):
    return jsonify({"sucesso": True, **edital_service.novo_de_modelo(id_modelo, current_user.id)}), 201


@edital_bp.route("/aluno/editais/<int:id_edital>/modelo")
@aluno_required
def modelo_edital(id_edital):
    return jsonify({"sucesso": True, "modelo": edital_service.obter_modelo_edital(id_edital, current_user.id)})


@edital_bp.route("/aluno/editais/importar-texto", methods=["POST"])
@edital_bp.route("/aluno/editais/importar", methods=["POST"])
@limiter.limit("10 per hour")
@aluno_required
def importar_edital_texto():
    dados = _json()
    try:
        catalogo = edital_service.obter_catalogo(current_user.id)
        resultado = edital_importacao.interpretar_edital(current_user.id, dados.get("texto"), catalogo=catalogo)
    except edital_importacao.ErroImportacaoEdital as exc:
        status = 400 if exc.codigo in {"sem_config", "texto_curto", "texto_longo", "invalido", "catalogo_vazio"} else 422
        return _api_error(exc, status, exc.codigo)
    return jsonify({"sucesso": True, **resultado})
