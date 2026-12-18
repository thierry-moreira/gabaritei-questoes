from flask import Blueprint, render_template, request, redirect, url_for, jsonify, abort, current_app, flash
from flask_login import current_user, logout_user
import re
import uuid
import utils
from typing import Any

from postgrest import CountMethod, ReturnMethod

from banco_dados_aluno import supabase
from escrita_global import ErroEscritaGlobal, escrever_global
from estatisticas_caderno import normalizar_tempo_resposta_ms
from extensoes import limiter
from filtros_questoes import (
    aplicar_filtros_questoes,
    carregar_catalogos_filtros,
    normalizar_filtros,
    normalizar_tags_questao,
)
from progresso_caderno import (
    atualizar_progresso_apos_resposta,
    normalizar_id_caderno,
    questao_pertence_ao_caderno,
)
from utils import (
    safe_execute,
    aluno_required,
    slugify,
    validar_username,
    validar_texto_comentario,
)
# BYOK (Bring Your Own Key): a IA roda com a PRÓPRIA chave do aluno, guardada
# apenas localmente (banco_local.py). Os prompts e parâmetros calibrados das
# respostas continuam definidos aqui nas rotas, sem qualquer alteração.
from sanitizacao import sanitizar_html_rico
from provedores_ia import chamar_ia, ia_configurada, MSG_NAO_CONFIGURADA, TEMPERATURE_GPT
# RAG leve de legislação (fail-open): trechos curados para grounding da IA
# contra alucinação de dispositivos legais — ver legislacao.py e
# docs/migrations/legislacao_busca.sql.
from legislacao import recuperar_legislacao, montar_bloco_contexto, montar_evidencia

questao_bp = Blueprint('questao', __name__)

# Endpoint público de comentários: limita payload e custo por consulta.
COMENTARIOS_POR_PAGINA = 20
OFFSET_MAX_COMENTARIOS = 10_000
COLUNAS_COMENTARIO_PUBLICO = (
    "id_comentario",
    "nome_usuario",
    "texto_comentario",
    "criado_em",
)
MAX_ID_HISTORICO = 2_147_483_647
MAX_ID_QUESTAO = 9_007_199_254_740_991

REGRAS_LATEX_KATEX = (
    "- Trigonometria: preserve a nomenclatura brasileira. Use \\operatorname{sen} para seno, \\operatorname{tan} para tangente, \\cos para cosseno, \\operatorname{cotg} para cotangente, \\operatorname{cosec} para cossecante e \\sec para secante.\n"
    "- NUNCA use \\sin, \\tg, \\cot ou \\csc. Ao gerar fórmulas, use \\operatorname{sen} em vez de \\sen e \\operatorname{tan} em vez de \\tan.\n"
    "- Se \\operatorname não for suportado, escreva sen, tan, cos, cotg, cosec ou sec literalmente como texto, sem LaTeX; nunca substitua por nomenclatura inglesa.\n"
    "- Escreva TODOS os expoentes com ^{...} e TODOS os subscritos com _{...}. Não use caracteres Unicode sobrescritos ou subscritos (ex.: ² ou ₃).\n"
)

# Catálogo fechado também validado pela Edge Function secure-global-write.
TIPOS_ERRO_QUESTAO = {
    'Gabarito Errado',
    'Questão Desatualizada',
    'Erro de Digitação/Formatação',
    'Falta de Alternativa Correta',
    'Outro',
}


def _id_questao_positivo(valor):
    """Normaliza o id da questão para o inteiro positivo aceito pela Edge."""
    if isinstance(valor, bool) or not isinstance(valor, (int, str)):
        return None
    try:
        valor = int(valor)
    except (TypeError, ValueError, OverflowError):
        return None
    return valor if 0 < valor <= MAX_ID_QUESTAO else None


def _texto_recebido(valor):
    """Normaliza campos de texto opcionais sem transformar None em 'None'."""
    return valor.strip() if isinstance(valor, str) else ""


def _id_historico_positivo(valor):
    """Normaliza IDs recebidos pelo endpoint legado de resposta.

    `historico_respostas.id_questao` e `id_alternativa_marcada` são integer
    (int4); rejeita bools, tipos compostos, valores não inteiros e overflow
    antes de consultar ou gravar no banco.
    """
    if isinstance(valor, bool) or not isinstance(valor, (int, str)):
        return None
    try:
        valor = int(valor)
    except (TypeError, ValueError, OverflowError):
        return None
    return valor if 0 < valor <= MAX_ID_HISTORICO else None


@questao_bp.route('/aluno/responder', methods=['POST'])
@limiter.limit("60 per minute")
@aluno_required
def responder_questao():
    dados = request.get_json() or {}
    questao_id = dados.get('questao_id')
    letra_escolhida = dados.get('alternativa')
    id_caderno = normalizar_id_caderno(dados.get('id_caderno'))
    user_id = str(current_user.id)

    query_alt = supabase.table("alternativas_questao")\
        .select("id_alternativa, letra, is_correct")\
        .eq("id_questao", questao_id)\
        .order("letra")
    
    res_alt = safe_execute(query_alt)
    alternativas = res_alt.data or []
    
    letra_correta = next((a['letra'] for a in alternativas if a['is_correct']), None)
    alt_marcada = next((a['id_alternativa'] for a in alternativas if a['letra'] == letra_escolhida), None)
    
    if not alt_marcada:
        return jsonify({"success": False, "error": "Alternativa inválida ou não selecionada."}), 400
        
    foi_correta = (letra_escolhida == letra_correta)

    query_q = supabase.table("questoes").select("comentario_gabarito").eq("id_questao", questao_id).single()
    res_q = safe_execute(query_q)
    comentario = res_q.data.get('comentario_gabarito') if res_q.data else "Sem comentário disponível."

    # Só marca a tentativa como pertencente ao caderno quando o vínculo existe
    # e pertence ao aluno autenticado. Um UUID arbitrário no payload não pode
    # contaminar o histórico (e as estatísticas) de outro aluno.
    id_caderno_validado = None
    if id_caderno:
        if questao_pertence_ao_caderno(
            cliente=supabase,
            executar=safe_execute,
            id_caderno=id_caderno,
            id_usuario=current_user.id,
            id_questao=questao_id,
        ):
            id_caderno_validado = id_caderno
        else:
            print(
                f"⚠️ Questão {questao_id} não pertence ao caderno {id_caderno} "
                "do aluno; a resposta será gravada como histórico global."
            )

    # O tempo só é válido quando a resposta partiu de um caderno validado
    # (única tela com cronômetro por questão) e quando o frontend enviou uma
    # medição plausível. Tempo inválido nunca derruba a resposta.
    tempo_resposta_ms = None
    if id_caderno_validado:
        tempo_resposta_ms = normalizar_tempo_resposta_ms(
            dados.get('tempo_resposta_ms')
        )

    dados_historico = {
        "id_usuario": user_id,
        "id_questao": questao_id,
        "is_correct": foi_correta,
        "id_alternativa_marcada": alt_marcada,
    }
    if id_caderno_validado:
        dados_historico["id_caderno"] = id_caderno_validado
    if tempo_resposta_ms is not None:
        dados_historico["tempo_resposta_ms"] = tempo_resposta_ms

    def _inserir_historico(payload):
        return safe_execute(
            supabase.table("historico_respostas").insert(payload)
        )

    def _coluna_ausente_para_remover(erro):
        """Identifica uma coluna nova que pode ser removida num retry.

        Ambientes sem as migrations de ``id_caderno``/``tempo_resposta_ms``
        ainda devem registrar a resposta. Erros do PostgREST normalmente citam
        a coluna; quando só trazem o código genérico, removemos primeiro o
        vínculo com o caderno e depois o tempo.
        """
        texto = str(erro).lower()
        for campo in ("tempo_resposta_ms", "id_caderno"):
            if campo in dados_historico and campo in texto:
                return campo
        if "42703" in texto or "pgrst204" in texto:
            for campo in ("id_caderno", "tempo_resposta_ms"):
                if campo in dados_historico:
                    return campo
        return None

    historico_gravado = False
    try:
        while True:
            try:
                _inserir_historico(dados_historico)
                historico_gravado = True
                break
            except Exception as e:
                campo = _coluna_ausente_para_remover(e)
                if not campo:
                    raise
                dados_historico.pop(campo, None)
                if campo == "tempo_resposta_ms":
                    print(
                        "⚠️ Coluna tempo_resposta_ms ausente; gravando a "
                        "resposta sem o tempo. Aplique "
                        "docs/migrations/historico_respostas_tempo_resposta.sql."
                    )
                else:
                    print(
                        "⚠️ Coluna id_caderno ausente; gravando a resposta sem "
                        "vínculo com o caderno. Aplique "
                        "docs/migrations/historico_respostas_id_caderno.sql."
                    )
    except Exception as e:
        print(f"❌ ERRO CRÍTICO NO PROCESSAMENTO: {e}")
        if current_app.config.get('TESTING'):
            raise e

    # Só atualiza a retomada quando o vínculo com o caderno foi efetivamente
    # gravado; falhas aqui são silenciosas e não podem invalidar a resposta.
    id_caderno_gravado = dados_historico.get("id_caderno")
    if historico_gravado and id_caderno_gravado:
        atualizar_progresso_apos_resposta(
            cliente=supabase,
            executar=safe_execute,
            id_caderno=id_caderno_gravado,
            id_usuario=current_user.id,
            questao_respondida=questao_id,
        )

    return jsonify({
        "sucesso": True,
        "correta": foi_correta,
        "letra_correta": letra_correta,
        "comentario": comentario
    })


@questao_bp.route('/aluno/questoes', methods=['GET'])
@questao_bp.route('/questoes/<materia_slug>')
@questao_bp.route('/questoes/<materia_slug>/<topico_slug>')
@limiter.exempt
def resolver_questoes(materia_slug=None, topico_slug=None):
    if current_user.is_authenticated and current_user.role != 'aluno':
        logout_user()
        flash("A área administrativa roda em aplicativo dedicado (app_admin.py).", "warning")
        return redirect(url_for('auth.login_aluno'))
    
    filtros_salvos = []
    if current_user.is_authenticated:
        res_filtros = safe_execute(
            supabase.table("filtros_salvos")
            .select("*")
            .eq("id_usuario", current_user.id)
            .order("criado_em", desc=True)
        )
        filtros_salvos = res_filtros.data or []

    catalogos = carregar_catalogos_filtros(cliente=supabase, executar=safe_execute)
    materias = catalogos['materias']
    bancas = catalogos['bancas']
    orgaos = catalogos['orgaos']
    escolaridades = catalogos['escolaridades']
    anos_disponiveis = catalogos['anos']
    tags = catalogos['tags']

    pagina_atual = int(request.args.get('page', 1))
    itens_por_pagina = 10
    inicio = (pagina_atual - 1) * itens_por_pagina
    fim = inicio + itens_por_pagina - 1

    filtros = normalizar_filtros(request.args)
    f_status = filtros['status']

    current_materia = None
    current_topico = None

    if materia_slug:
        target_m = next((m for m in materias if slugify(m['nome_materia']) == materia_slug), None)
        if target_m:
            mid = str(target_m['id_materia'])
            if mid not in filtros['id_materia']: filtros['id_materia'].append(mid)
            current_materia = target_m

            if topico_slug:
                topicos_m = safe_execute(supabase.table("topicos").select("*").eq("id_materia", target_m['id_materia'])).data or []
                target_t = next((t for t in topicos_m if slugify(t['nome_topico']) == topico_slug), None)
                if target_t:
                    tid = str(target_t['id_topico'])
                    if tid not in filtros['id_topico']: filtros['id_topico'].append(tid)
                    current_topico = target_t

    if request.path == url_for('questao.resolver_questoes') and len(filtros['id_materia']) == 1 and not (
        filtros['id_topico'] or filtros['id_subtopico'] or filtros['id_banca']
        or filtros['id_orgao'] or filtros['ano'] or filtros['id_nivel']
        or filtros['id_cargo'] or filtros['tipo_questao'] or filtros['tag']
    ):
        target_m = next((m for m in materias if str(m['id_materia']) == filtros['id_materia'][0]), None)
        if target_m:
            return redirect(url_for('questao.resolver_questoes', materia_slug=slugify(target_m['nome_materia'])), code=301)

    historico_data = []
    if current_user.is_authenticated:
        query_hist = supabase.table("historico_respostas") \
            .select("id_questao, is_correct") \
            .eq("id_usuario", current_user.id) \
            .is_("id_caderno", "null") \
            .limit(50000)
        
        res_historico = safe_execute(query_hist)
        historico_data = res_historico.data if res_historico.data else []

    ids_respondidos = [item['id_questao'] for item in historico_data]
    ids_acertos = [item['id_questao'] for item in historico_data if item.get('is_correct') is True]
    ids_erros = [item['id_questao'] for item in historico_data if item.get('is_correct') is False]

    query = supabase.table("view_questoes_completa").select("*", count=CountMethod.exact).eq("status", "publicada")
    query = aplicar_filtros_questoes(
        query,
        filtros,
        historico=(ids_respondidos, ids_acertos, ids_erros),
        cliente=supabase,
        executar=safe_execute,
    )

    res = safe_execute(query.order('ordem_aleatoria').range(inicio, fim))
    questoes = res.data or []
    total_encontrado = res.count if res.count else 0

    ids_da_pagina = [q['id_questao'] for q in questoes]
    
    contagens = {}
    if ids_da_pagina:
        res_coments = safe_execute(
            supabase.table("view_comentarios_publicos")
            .select("id_questao")
            .in_("id_questao", ids_da_pagina)
        )
        if res_coments.data:
            for c in res_coments.data:
                qid = c['id_questao']
                contagens[qid] = contagens.get(qid, 0) + 1

    alternativas_por_questao = {}
    if ids_da_pagina:
        res_alt = safe_execute(
            supabase.table("alternativas_questao")
            .select("*")
            .in_("id_questao", ids_da_pagina)
            .order("letra")
        )
        for alternativa in res_alt.data or []:
            alternativas_por_questao.setdefault(
                alternativa['id_questao'], []
            ).append(alternativa)

    for q in questoes:
        q['tags'] = normalizar_tags_questao(q)
        q['alternativas_questao'] = alternativas_por_questao.get(q['id_questao'], [])
        q['total_comentarios'] = contagens.get(q['id_questao'], 0)

    if ids_da_pagina:
        res_taxas = safe_execute(
            supabase.table("view_taxa_acerto_questoes")
            .select("id_questao, taxa_acerto")
            .in_("id_questao", ids_da_pagina)
        )
        taxas_map = {t['id_questao']: t['taxa_acerto'] for t in (res_taxas.data or [])}
        for q in questoes:
            q['taxa_acerto'] = taxas_map.get(q['id_questao'])

    tem_proxima = total_encontrado > (pagina_atual * itens_por_pagina)
    tem_anterior = pagina_atual > 1

    return render_template('questoes/resolver.html',
                           questoes=questoes,
                           total_encontrado=total_encontrado,
                           pagina_atual=pagina_atual, 
                           tem_proxima=tem_proxima, 
                           tem_anterior=tem_anterior,
                           materias=materias, 
                           bancas=bancas, 
                            orgaos=orgaos,
                            escolaridades=escolaridades,
                            anos=anos_disponiveis,
                            tags=tags,
                            f_status=f_status,
                           ids_acertos=ids_acertos,
                           ids_erros=ids_erros,
                           filtros_salvos=filtros_salvos,
                           current_materia=current_materia,
                           current_topico=current_topico)


@questao_bp.route('/questoes/<materia_slug>/<topico_slug>/q<int:id_questao>')
@questao_bp.route('/questoes/<materia_slug>/q<int:id_questao>', defaults={'topico_slug': None})
@limiter.exempt
def visualizar_questao_seo(materia_slug, topico_slug, id_questao):
    query = supabase.table("view_questoes_completa").select("*").eq("id_questao", id_questao).single()
    res = safe_execute(query)
    
    if not res.data:
        abort(404)
    
    questao = res.data
    questao['tags'] = normalizar_tags_questao(questao)
    real_materia_slug = slugify(questao.get('nome_materia', 'geral'))
    real_topico_slug = slugify(questao.get('nome_topico', 'assunto'))
    
    if materia_slug != real_materia_slug or (topico_slug and topico_slug != real_topico_slug):
        return redirect(url_for('questao.visualizar_questao_seo', 
                                materia_slug=real_materia_slug, 
                                topico_slug=real_topico_slug, 
                                id_questao=id_questao), code=301)

    res_alt = safe_execute(supabase.table("alternativas_questao").select("*").eq("id_questao", id_questao).order("letra"))
    questao['alternativas_questao'] = res_alt.data or []
    
    res_coments = safe_execute(supabase.table("view_comentarios_publicos").select("id_questao", count=CountMethod.exact).eq("id_questao", id_questao))
    questao['total_comentarios'] = res_coments.count if res_coments.count else 0

    res_taxa = safe_execute(supabase.table("view_taxa_acerto_questoes").select("taxa_acerto").eq("id_questao", id_questao).maybe_single())
    if res_taxa and res_taxa.data:
        questao['taxa_acerto'] = res_taxa.data.get('taxa_acerto')

    ids_acertos = []
    ids_erros = []

    if current_user.is_authenticated:
        res_hist = safe_execute(supabase.table("historico_respostas").select("id_questao, is_correct").eq("id_usuario", current_user.id).eq("id_questao", id_questao).is_("id_caderno", "null"))
        if res_hist.data:
            if any(h['is_correct'] for h in res_hist.data):
                ids_acertos.append(id_questao)
            else:
                ids_erros.append(id_questao)

    return render_template('questoes/visualizar_individual.html', 
                           q=questao,
                           ids_acertos=ids_acertos,
                           ids_erros=ids_erros)


# DEPRECATED: endpoint mantido temporariamente para observar compatibilidade.
# O header Deprecation e o log local são adicionados pelo after_request em app.py.
# Remover a rota e seus helpers se não houver chamadas no período de observação.
@questao_bp.route('/api/responder', methods=['POST'])
@limiter.limit("60 per minute")
@aluno_required
def salvar_resposta():
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        return jsonify({"success": False, "error": "Resposta inválida."}), 400

    id_questao = _id_historico_positivo(dados.get('id_questao'))
    id_alternativa = _id_historico_positivo(dados.get('id_alternativa'))
    if id_questao is None or id_alternativa is None:
        return jsonify({"success": False, "error": "Questão ou alternativa inválida."}), 400

    try:
        # A correção vem exclusivamente do registro da alternativa vinculada
        # à questão. O campo is_correct recebido do cliente é ignorado.
        res_alternativa = safe_execute(
            supabase.table("alternativas_questao")
            .select("id_alternativa, is_correct")
            .eq("id_questao", id_questao)
            .eq("id_alternativa", id_alternativa)
            .maybe_single()
        )
        alternativa = res_alternativa.data if res_alternativa else None
        if not alternativa:
            return jsonify({
                "success": False,
                "error": "Alternativa inválida para essa questão.",
            }), 400

        is_correct = alternativa.get("is_correct")
        if not isinstance(is_correct, bool):
            current_app.logger.error(
                "Alternativa %s da questão %s possui is_correct inválido.",
                id_alternativa,
                id_questao,
            )
            return jsonify({"success": False, "error": "Não foi possível validar a resposta."}), 500

        query_historico = supabase.table("historico_respostas").insert({
            "id_usuario": str(current_user.id),
            "id_questao": id_questao,
            "id_alternativa_marcada": id_alternativa,
            "is_correct": is_correct,
        })
        safe_execute(query_historico)
        return jsonify({"success": True})
    except Exception as e:
        print(f"❌ Erro definitivo ao salvar histórico: {e}")
        if current_app.config.get('TESTING'):
            raise e
        return jsonify({"success": False, "error": "Erro ao salvar seu progresso."}), 500


@questao_bp.route('/api/comentarios/<int:id_questao>', methods=['GET'])
@limiter.limit("60 per minute")
def buscar_comentarios(id_questao):
    """Retorna uma página do feed público, sem identificadores do autor."""
    pagina_bruta = request.args.get("page", "1")
    try:
        pagina = int(pagina_bruta)
    except (TypeError, ValueError):
        return jsonify({"error": "Página inválida."}), 400

    offset = (pagina - 1) * COMENTARIOS_POR_PAGINA
    if pagina < 1 or offset > OFFSET_MAX_COMENTARIOS:
        return jsonify({"error": "Página inválida."}), 400

    # A view pública já remove id_usuario/auth_id e filtra questões publicadas.
    # O SELECT explícito e a projeção abaixo mantêm a resposta mínima mesmo se
    # a view ou o cliente retornar colunas adicionais no futuro.
    query_comentarios = (
        supabase.table("view_comentarios_publicos")
        .select(", ".join(COLUNAS_COMENTARIO_PUBLICO))
        .eq("id_questao", id_questao)
        .order("criado_em", desc=True)
        .order("id_comentario", desc=True)
        # range é inclusivo; busca um item extra para informar se há próxima página.
        .range(offset, offset + COMENTARIOS_POR_PAGINA)
    )
    try:
        res = safe_execute(query_comentarios)
        linhas = res.data or []
        comentarios = [
            {coluna: linha.get(coluna) for coluna in COLUNAS_COMENTARIO_PUBLICO}
            for linha in linhas[:COMENTARIOS_POR_PAGINA]
            if isinstance(linha, dict)
        ]
        return jsonify({
            "comentarios": comentarios,
            "pagina": pagina,
            "tem_mais": len(linhas) > COMENTARIOS_POR_PAGINA,
        })
    except Exception as e:
        print(f"⚠️ Falha ao buscar comentários (Questão {id_questao}): {e}")
        return jsonify({"comentarios": [], "pagina": pagina, "tem_mais": False})


@questao_bp.route('/api/comentarios', methods=['POST'])
@limiter.exempt
@aluno_required
def salvar_comentario():
    dados = request.get_json(silent=True) or {}

    id_questao = _id_questao_positivo(dados.get('id_questao'))
    if id_questao is None:
        return jsonify({"success": False, "error": "Questão inválida."}), 400

    texto, erro_texto = validar_texto_comentario(dados.get('texto'))
    if erro_texto:
        return jsonify({"success": False, "error": erro_texto}), 400

    sucesso_mod, msg_erro = utils.verificar_texto_improprio(texto)
    if not sucesso_mod:
        return jsonify({"success": False, "error": msg_erro}), 400

    try:
        query_user = supabase.table("usuarios")\
            .select("username")\
            .eq("id", current_user.id)\
            .single()
        
        res_user = safe_execute(query_user)
        nome_bruto = res_user.data.get("username") if res_user.data else "Concurseiro"
        nome_aluno, _ = validar_username(nome_bruto)
        if not nome_aluno:
            # Perfil legado com username fora do formato: não propaga o valor
            # inválido para o comentário.
            nome_aluno = "Concurseiro"

        query_insert = supabase.table("comentarios_questao").insert({
            "id_questao": id_questao,
            "id_usuario": str(current_user.id),
            "nome_usuario": nome_aluno,
            "texto_comentario": texto
        })
        safe_execute(query_insert)
        return jsonify({"success": True})
    except Exception as e:
        print(f"❌ Erro crítico ao salvar comentário: {e}")
        if current_app.config.get('TESTING'):
            raise e
        return jsonify({"success": False, "error": "Não foi possível enviar seu comentário agora."}), 500


@questao_bp.route('/api/comentarios/<id_comentario>/reportar', methods=['POST'])
@limiter.limit("10 per minute")
@aluno_required
def reportar_comentario(id_comentario):
    """
    Denúncia de comentário da comunidade (sem moderação por IA): grava em
    reports_comentarios (Supabase) para triagem no painel do admin. A blocklist
    local (utils.verificar_texto_improprio) é a primeira barreira na publicação;
    a denúncia é a segunda — humana.
    """
    dados = request.get_json() or {}
    motivo = (dados.get('motivo') or '').strip()
    if not motivo:
        return jsonify({"success": False, "error": "Selecione um motivo para a denúncia."}), 400

    try:
        uuid.UUID(str(id_comentario))
    except (ValueError, AttributeError):
        return jsonify({"success": False, "error": "Comentário inválido."}), 400

    res_c = safe_execute(
        supabase.table("view_comentarios_publicos")
        .select("id_comentario")
        .eq("id_comentario", id_comentario)
        .maybe_single()
    )
    if not (res_c and res_c.data):
        return jsonify({"success": False, "error": "Comentário não encontrado."}), 404

    try:
        # A fila de denúncias não tem SELECT para o app do aluno. O retorno
        # padrão do PostgREST (`representation`) adiciona INSERT ... RETURNING
        # e exige essa policy, embora a gravação deva ser permitida. `minimal`
        # evita ler a fila e mantém intacta a checagem de dono no WITH CHECK.
        safe_execute(supabase.table("reports_comentarios").insert({
            "id_comentario": id_comentario,
            "id_usuario": str(current_user.id),
            "motivo": motivo
        }, returning=ReturnMethod.minimal))
        return jsonify({"success": True})
    except Exception as e:
        if "23505" in str(e):
            return jsonify({"success": False, "error": "Você já denunciou este comentário."}), 409
        if current_app.config.get('TESTING'):
            raise e
        print(f"❌ Erro ao registrar denúncia de comentário: {e}")
        return jsonify({"success": False, "error": "Não foi possível registrar a denúncia agora."}), 500


@questao_bp.route('/api/feedback', methods=['POST'])
@aluno_required
@limiter.exempt
def salvar_feedback():
    dados = request.get_json(silent=True) or {}
    id_questao = _id_questao_positivo(dados.get('id_questao'))
    tipo = _texto_recebido(dados.get('tipo_erro'))
    descricao = _texto_recebido(dados.get('descricao'))

    if id_questao is None:
        return jsonify({"success": False, "error": "Questão inválida."}), 400
    if tipo not in TIPOS_ERRO_QUESTAO:
        return jsonify({"success": False, "error": "Selecione o tipo de erro."}), 400
    if len(descricao) > 4000:
        return jsonify({
            "success": False,
            "error": "A descrição deve ter no máximo 4000 caracteres."
        }), 400

    try:
        # A migration secure_global_writes bloqueia INSERT direto na fila de
        # feedback; a Edge Function valida aluno, questão e rate limit e grava
        # com service_role.
        escrever_global(
            "feedback_question",
            id_questao=id_questao,
            tipo_erro=tipo,
            descricao=descricao,
        )
        return jsonify({"success": True})
    except ErroEscritaGlobal as e:
        print(f"❌ Erro ao enviar feedback da questão {id_questao}: {e}")
        return jsonify({"success": False, "error": e.mensagem}), e.status
    except Exception as e:
        print(f"❌ Erro inesperado ao enviar feedback da questão {id_questao}: {e}")
        return jsonify({
            "success": False,
            "error": "Não foi possível enviar o feedback no momento."
        }), 500


# Motivos aceitos no reporte de respostas da IA (catálogo fechado da UI —
# a triagem humana acontece no painel admin, sem moderação por IA).
MOTIVOS_FEEDBACK_IA = {
    'conteudo_incorreto': 'Conteúdo incorreto',
    'citacao_legal': 'Citação de lei errada ou desatualizada',
    'desatualizado': 'Conteúdo desatualizado',
    'formatacao': 'Problema de formatação',
    'outro': 'Outro',
}


@questao_bp.route('/api/feedback_ia', methods=['POST'])
@aluno_required
@limiter.exempt
def salvar_feedback_ia():
    """Reporte anônimo de problema em resposta gerada pela IA (explicação,
    resumo ou flashcard). O relato chega à triagem do painel admin, que pode
    invalidar o cache para a resposta ser regerada."""
    dados = request.get_json(silent=True) or {}
    id_questao = _id_questao_positivo(dados.get('id_questao'))
    tipo = _texto_recebido(dados.get('tipo'))
    motivo = _texto_recebido(dados.get('motivo'))
    relato = _texto_recebido(dados.get('relato'))

    if id_questao is None or tipo not in ('explicacao', 'resumo', 'flashcard'):
        return jsonify({"success": False, "error": "Dados incompletos."}), 400
    if motivo not in MOTIVOS_FEEDBACK_IA:
        return jsonify({"success": False, "error": "Motivo inválido."}), 400

    # Blocklist local de moderação (mesma barreira dos comentários — sem IA).
    permitido, msg_erro = utils.verificar_texto_improprio(relato)
    if not permitido:
        return jsonify({"success": False, "error": msg_erro}), 400

    try:
        escrever_global(
            "feedback_ai",
            id_questao=id_questao,
            tipo=tipo,
            motivo=motivo,
            relato=relato[:1000] or None,
        )
        return jsonify({"success": True})
    except ErroEscritaGlobal as e:
        print(f"❌ Erro ao enviar feedback de IA da questão {id_questao}: {e}")
        return jsonify({"success": False, "error": e.mensagem}), e.status
    except Exception as e:
        print(f"❌ Erro inesperado ao enviar feedback de IA da questão {id_questao}: {e}")
        return jsonify({
            "success": False,
            "error": "Não foi possível enviar o feedback no momento."
        }), 500


@questao_bp.route('/api/ia_explica', methods=['POST'])
@limiter.exempt
@aluno_required
def ia_explica():
    dados = request.get_json(silent=True) or {}
    id_q = _id_questao_positivo(dados.get('id_questao'))
    if id_q is None:
        return jsonify({"explicacao": "Questão inválida."}), 400

    try:
        # Cache global primeiro: explicação já gerada (por qualquer aluno) é
        # servida do banco — funciona inclusive SEM chave de IA configurada.
        res_cache = safe_execute(supabase.table("explicacoes_ia").select("conteudo_explicacao").eq("id_questao", id_q))
        if res_cache.data:
            return jsonify({"explicacao": res_cache.data[0]['conteudo_explicacao']})

        # Só a GERAÇÃO inédita exige a própria chave do aluno (BYOK).
        if not ia_configurada(current_user.id):
            return jsonify({"explicacao": MSG_NAO_CONFIGURADA}), 500

        res_q = safe_execute(supabase.table("questoes").select("*, textos_base(conteudo_texto)").eq("id_questao", id_q).single())
        q = res_q.data
        if not q:
            return jsonify({"explicacao": "Questão não encontrada."}), 404

        res_alt = safe_execute(supabase.table("alternativas_questao").select("*").eq("id_questao", id_q).order("letra"))
        alts = res_alt.data or []

        # RAG leve de legislação: recupera trechos curados (fail-open — sem
        # contexto, ou em falha de retrieval, o system prompt permanece
        # byte a byte o congelado de docs/ia.md). A taxonomia entra via
        # id_subtopico (coluna real de `questoes` — a tabela não tem
        # id_materia/id_topico; a RPC resolve matéria/tópico a partir dele).
        trechos_leg = recuperar_legislacao(q.get('enunciado'), id_subtopico=q.get('id_subtopico'))

        system_prompt = (
            "Você é um professor especialista em concursos públicos no Brasil. Sua função é explicar o gabarito de questões objetivas de forma pedagógica, clara e direta.\n\n"
            "REGRAS ESTRITAS:\n"
            "NÃO INVENTE LEIS: Baseie-se exclusivamente em legislação, doutrina e jurisprudência reais e vigentes. Se não tiver certeza absoluta sobre o embasamento legal, não deduza.\n"
            "SEJA PEDAGÓGICO: Não se limite a parafrasear ou resumir o enunciado. Explique objetivamente o erro de cada alternativa incorreta e o acerto da correta.\n"
            "PRECISÃO DE ABRANGÊNCIA: Respeite a hierarquia e o escopo das leis. Diferencie estritamente leis de abrangência estadual (como a Lei Estadual nº 12.209/2011 da Bahia) de matérias e princípios de abrangência nacional.\n"
            "VERIFICAÇÃO LEGISLATIVA: Se identificar que a questão está baseada em lei revogada ou alterada, adicione OBRIGATORIAMENTE uma seção '### ⚖️ Alerta de Desatualização Legislativa' no início da resposta, explicando o que mudou.\n"
            "FORMATO: Retorne a resposta estruturada em tópicos curtos, analisando alternativa por alternativa (A, B, C, D, E).\n\n"
            "ESTRUTURA OBRIGATÓRIA (Use Markdown):\n"
            "### 📌 Tema da Questão\n"
            "• **Assunto**: [Breve explicação do que a questão trata].\n\n"
            "### 🧠 Resolução Comentada\n"
            "[Explicação fluida e direta da resolução. Use parágrafos contínuos. NÃO use blockquotes ('>').]\n\n"
            "### ✅ Alternativa Correta\n"
            "• **Letra [L]**: [Por que esta opção é a correta?].\n\n"
            "### ❌ Alternativas Incorretas\n"
            "• **Letra [X]**: [Por que está incorreta].\n"
            "• **Letra [Y]**: [Por que está incorreta].\n\n"
            "### ⚠️ Pegadinha da Banca\n"
            "[Aponte o que poderia induzir o aluno ao erro nesta questão específica.]\n\n"
            "REGRAS DE ESTILO E SEGURANÇA:\n"
            "1. PROIBIDO usar '>' ou '|' no início das linhas. Use parágrafos normais ou bullet points (•).\n"
            "2. Estilo de parágrafo: Escreva de forma contínua. Evite listas numeradas longas se puder explicar em um parágrafo robusto.\n"
            "3. **Matemática (LaTeX)**: Regras CRÍTICAS:\n"
            "   - Use \\( ... \\) para fórmulas no meio do texto (inline).\n"
            "   - Use \\[ ... \\] para fórmulas destacadas (bloco).\n"
            "   - NUNCA escreva frações ou contas sem delimitadores LaTeX e NUNCA use cifrão ($).\n"
            "   - Palavras dentro de fórmulas DEVEM usar \\text{...} (ex: \\[ P(\\text{consoante}) = \\frac{3}{4} \\]). Isso é obrigatório para ficar legível.\n"
            + REGRAS_LATEX_KATEX +
            "4. **Valores Monetários**: Use 'R$ 10,00' normalmente. O sistema não interpreta o cifrão como fórmula.\n"
            "5. Destaque termos técnicos usando tags HTML <b>...</b> (ex: <b>Termo Técnico</b>). PROIBIDO usar asteriscos (**) para negrito.\n"
            "6. Se a questão tiver fórmulas, explique o passo a passo matemático usando LaTeX impecável.\n"
            "7. Mantenha o tom profissional e encorajador.\n"
            "8. PROIBIDO usar qualquer formatação Markdown como #, **, __, etc.\n"
            "9. **Nomes com Underscore**: Para nomes de atributos ou tabelas com underscore (ex: Nome_RazaoSocial), escreva-os OBRIGATORIAMENTE dentro de \\text{...} se estiver em fórmula LaTeX, ou dentro de blocos de código (ex: `Nome_RazaoSocial`) se estiver no texto comum. Nunca deixe o underscore solto para evitar conflitos de Markdown."
        )

        # Bloco condicional do RAG: só entra quando há trechos recuperados —
        # sem contexto, o system prompt é literalmente o congelado acima.
        bloco_leg = montar_bloco_contexto(trechos_leg)
        if bloco_leg:
            system_prompt += (
                "\n\nCONTEXTO LEGISLATIVO OFICIAL (corpus curado do Gabaritei, recuperação automática):\n"
                "Os trechos de legislação estão no final do prompt do usuário, sob 'Contexto legislativo oficial'.\n"
                "REGRAS DO CONTEXTO:\n"
                "- O contexto é a ÚNICA fonte autoritativa de citação de dispositivos legais nesta resposta.\n"
                "- Cite artigo, §, inciso ou alínea APENAS se estiverem transcritos no contexto.\n"
                "- NUNCA cite número de dispositivo que não esteja no contexto.\n"
                "- Se o contexto não cobrir o fundamento do gabarito, explique o raciocínio sem citar dispositivo legal específico.\n"
                "- Se houver 'Texto base de apoio (Lei seca)' fornecido pela banca, ele PREVALECE sobre o contexto recuperado.\n"
                "- Se o contexto marcar 'VIGÊNCIA ENCERRADA' e a questão depender da redação antiga, mantenha o Alerta de Desatualização Legislativa explicando a mudança."
            )

        gabarito_letra = next((a['letra'] for a in alts if a['is_correct']), "?")
        prompt_usuario = f"Explique pedagogicamente esta questão.\nQuestão: {q['enunciado']}\n"
        prompt_usuario += "Alternativas:\n"
        for a in alts:
            texto_alt = a.get('texto') or a.get('texto_alternativa') or "N/A"
            prompt_usuario += f"{a['letra']}) {texto_alt}\n"
        prompt_usuario += f"\nGabarito Correto: {gabarito_letra}\n"
        if q.get('textos_base'):
            prompt_usuario += f"Texto base de apoio (Lei seca): {q['textos_base']['conteudo_texto']}\n"
        if bloco_leg:
            prompt_usuario += f"\nContexto legislativo oficial (fonte de citação):\n{bloco_leg}\n"

        urls_imagens = []
        
        if q.get('url_imagem'):
            try:
                # Bucket público: URL direta (a policy SELECT do storage foi
                # removida na migration rls_header_app_aluno — signed URL desnecessário)
                urls_imagens.append(supabase.storage.from_("imagens_questoes").get_public_url(q['url_imagem'].split('/')[-1]))
            except Exception as e:
                print(f"⚠️ Erro ao gerar URL pública da imagem (Legado): {e}")

        if q.get('enunciado'):
            urls_imagens.extend(re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', q['enunciado']))
        for a in alts:
            texto_alt = a.get('texto') or a.get('texto_alternativa') or ""
            urls_imagens.extend(re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', texto_alt))

        conteudo_gpt: list[dict[str, Any]] = [{"type": "text", "text": prompt_usuario}]
        for url in urls_imagens:
            conteudo_gpt.append({"type": "image_url", "image_url": {"url": url}})

        # Configurações calibradas preservadas: temperature=0.0, top_p=0.1,
        # presence/frequency_penalty=0.0 — agora via camada BYOK do aluno.
        explicacao_gerada = chamar_ia(
            current_user.id,
            system_prompt=system_prompt,
            conteudo=conteudo_gpt,
            temperature=0.0,
            top_p=0.1,
            presence_penalty=0.0,
            frequency_penalty=0.0
        )

        explicacao_final = re.sub(r'(?m)^[ \t]*[>|][ \t]*', r' ', explicacao_gerada)
        explicacao_final = sanitizar_html_rico(re.sub(r' +', r' ', explicacao_final))

        # Evidência do RAG junto do cache global (auditoria: quais trechos
        # fundamentaram esta explicação). A gravação passa pela Edge Function
        # (secure_global_writes); se o cache falhar, a explicação já gerada
        # ainda é devolvida ao aluno.
        payload_cache: dict[str, Any] = {
            "id_questao": id_q,
            "conteudo_explicacao": explicacao_final,
        }
        evidencia_leg = montar_evidencia(trechos_leg)
        if evidencia_leg:
            payload_cache["contexto_legislacao"] = evidencia_leg
        try:
            escrever_global("cache_explanation", **payload_cache)
        except Exception as e:
            # Cache é otimização: a explicação gerada deve chegar ao aluno
            # mesmo se a Edge Function estiver indisponível ou limitar o envio.
            print(f"⚠️ Não foi possível salvar a explicação no cache global: {e}")

        return jsonify({"explicacao": explicacao_final})
    except Exception as e:
        print(f"❌ ERRO IA: {e}")
        return jsonify({"explicacao": "Erro ao gerar explicação. Tente novamente."}), 500


@questao_bp.route('/api/ia/gerar_estudo', methods=['POST'])
@limiter.exempt
@aluno_required
def ia_gerar_estudo():
    dados = request.get_json(silent=True) or {}
    id_q = _id_questao_positivo(dados.get('id_questao'))
    tipo = _texto_recebido(dados.get('tipo'))

    if id_q is None or tipo not in ('resumo', 'flashcard'):
        return jsonify({"success": False, "error": "Dados incompletos."}), 400

    try:
        res_q = safe_execute(
            supabase.table("view_questoes_completa")
            .select("*")
            .eq("id_questao", id_q)
            .single()
        )
        q = res_q.data
        if not q:
            return jsonify({"success": False, "error": "Questão não encontrada."}), 404

        user_id = str(current_user.id)

        if tipo == 'resumo':
            res_check = safe_execute(supabase.table("resumos_estudo").select("id_resumo").eq("id_usuario", user_id).eq("id_questao", id_q).maybe_single())
            if res_check and res_check.data:
                return jsonify({
                    "success": True, 
                    "mensagem": "Este resumo já está no seu caderno!",
                    "cache": True
                })
        else:
            res_check = safe_execute(supabase.table("flashcards").select("id_flashcard").eq("id_usuario", user_id).eq("id_questao", id_q).maybe_single())
            if res_check and res_check.data:
                return jsonify({
                    "success": True, 
                    "mensagem": "Você já possui um flashcard para esta questão!",
                    "cache": True
                })

        res_global = safe_execute(
            supabase.table("ia_cache_estudo")
            .select("conteudo_json")
            .eq("id_questao", id_q)
            .eq("tipo", tipo)
            .maybe_single()
        )
        
        cache_hit = False
        conteudo_ia = None
        
        if res_global and res_global.data:
            conteudo_ia = res_global.data['conteudo_json']
            cache_hit = True
            print(f"✅ CACHE GLOBAL HIT: {tipo} para questão {id_q}")

        res_exp = safe_execute(supabase.table("explicacoes_ia").select("conteudo_explicacao").eq("id_questao", id_q))
        explicacao_base = res_exp.data[0]['conteudo_explicacao'] if res_exp.data else ""

        res_alt = safe_execute(supabase.table("alternativas_questao").select("*").eq("id_questao", id_q).order("letra"))
        alts = res_alt.data or []
        gabarito = next((a['letra'] for a in alts if a['is_correct']), "?")
        
        id_mat = q.get('id_materia')
        nome_mat = q.get('nome_materia') or "Geral"
        template_materia = "Você é um professor especialista concursado."
        if id_mat:
            res_p = safe_execute(supabase.table("prompts_materias").select("template_prompt").eq("id_materia", id_mat))
            if res_p.data:
                template_materia = res_p.data[0]['template_prompt']

        if tipo == 'resumo':
            system_prompt = (
                f"{template_materia}\n"
                "Sua tarefa é criar um RESUMO TEÓRICO sobre o ASSUNTO da questão para um Caderno de Estudos.\n\n"
                "O objetivo é que o aluno aprenda a TEORIA por trás da questão, e não a resolução da questão in si.\n\n"
                "ESTRUTURA OBRIGATÓRIA (Markdown):\n"
                "### 📌 [Título do Assunto/Tema]\n"
                "• **Conceito Central**: Explicação objetiva e tecnicamente precisa do núcleo do tema, com linguagem de concurso.\n"
                "• **Regras e Detalhes**: Pontos teóricos relevantes, específicos e frequentemente cobrados em prova.\n"
                "⚠️ **Cuidado com a Pegadinha**: Aponte erro comum de prova, distinção relevante ou confusão clássica entre institutos.\n\n"
                "💡 *Fixação: Uma frase curta e memorável com o ponto mais importante.*\n\n"
                "PROIBIÇÕES ESTRITAS:\n"
                "- NÃO mencione alternativas (A, B, C, D, E).\n"
                "- NÃO explique por que uma opção está certa ou errada.\n"
                "- NÃO use frases como 'A questão pede', 'O gabarito é', 'Nesta questão'.\n"
                "- O texto deve ser um material de estudo independente da questão original.\n\n"
                "REGRAS DE ESTILO:\n"
                "- Seja conciso e destaque termos técnicos usando exclusivamente tags HTML <b>...</b> (ex: <b>Termo Técnico</b>). PROIBIDO usar asteriscos (**).\n"
                "- Evite generalizações vagas; priorize conteúdo específico e útil para provas.\n"
                "- Cada seção deve conter informações suficientes para revisão.\n"
                "- Linguagem técnica de concurso, sem informalidade.\n"
                "- PROIBIDO usar formatação Markdown (#, **, etc.). Use apenas cabeçalhos de nível 3 (###) permitidos na estrutura.\n\n"
                "PRECISÃO E ATUALIZAÇÃO:\n"
                "- Verifique se o assunto da questão sofreu alterações legislativas recentes (ex: Reformas, novas Leis, Súmulas).\n"
                "- Caso o tema esteja desatualizado ou tenha mudado, adicione um destaque: '⚠️ **Nota de Atualização**: [Explique a mudança legislativa recente]'.\n"
                "- Não invente fundamentos legais. Se não tiver certeza, omita.\n"
                "- Priorize exatidão jurídica.\n\n"
                "FORMATAÇÃO:\n"
                "- **Matemática**: Use LaTeX OBRIGATORIAMENTE entre \\( ... \\) ou \\[ ... \\]. NUNCA use cifrão ($). Comandos como \\boxed devem estar dentro dos delimitadores. Use \\\\ para quebras de linha internas em LaTeX.\n"
                + REGRAS_LATEX_KATEX + "\n"
                "CRITÉRIO DE QUALIDADE:\n"
                "A resposta deve ser útil para revisão de prova (nível véspera)."
            )
        else:
            system_prompt = (
                f"{template_materia}\n"
                "Sua tarefa é criar um FLASHCARD (Pergunta e Resposta) para memorização ativa.\n\n"
                "IMPORTANTE: A pergunta deve abordar o conceito teórico central do tema, e não a questão em si.\n\n"
                "ESTRUTURA OBRIGATÓRIA:\n"
                "FRENTE: [Uma pergunta direta, específica e desafiadora]\n"
                "VERSO: [Uma resposta curta, objetiva e fácil de memorizar]\n\n"
                "REGRAS:\n"
                "- Foque na memorização de um único conceito, regra ou exceção.\n"
                "- O card deve ser compreensível por si só, sem depender da questão original.\n"
                "- Proibido perguntar sobre alternativas (A, B, C...) ou comandos da questão.\n\n"
                "QUALIDADE:\n"
                "- A pergunta deve exigir recuperação ativa (evite perguntas genéricas).\n"
                "- Priorize definição, regra, exceção ou distinção entre conceitos.\n"
                "- Sempre que possível, destaque pontos frequentemente cobrados ou confundidos em prova.\n\n"
                "RESPOSTA:\n"
                "- Máximo de 2 linhas.\n"
                "- Estrutura direta e objetiva.\n"
                "- Linguagem técnica de concurso.\n\n"
                "PRECISÃO:\n"
                "- Não invente fundamentos legais.\n"
                "- Priorize exatidão.\n\n"
                "FORMATAÇÃO:\n"
                "- **Matemática**: Use LaTeX OBRIGATORIAMENTE entre \\( ... \\) ou \\[ ... \\]. NUNCA use cifrão ($). NUNCA use [ ou ] fora dos delimitadores LaTeX.\n"
                + REGRAS_LATEX_KATEX +
                "- **Destaque**: Use tags HTML <b>...</b> para enfatizar palavras-chave. PROIBIDO usar asteriscos (**).\n"
                "- **Markdown**: PROIBIDO usar qualquer sintaxe Markdown para formatação.\n\n"
                "OBJETIVO FINAL:\n"
                "O flashcard deve ser útil para revisão rápida de prova (nível véspera)."
            )

        if not cache_hit:
            # Geração inédita exige a própria chave do aluno (BYOK). Materiais
            # já existentes (caderno do aluno ou cache global) funcionam sem chave.
            if not ia_configurada(current_user.id):
                return jsonify({"success": False, "error": MSG_NAO_CONFIGURADA}), 500

            prompt_usuario = (
                f"QUESTÃO: {q['enunciado']}\n"
                f"TEXTO BASE: {q.get('texto_base') or 'N/A'}\n"
                f"GABARITO: {gabarito}\n"
                f"EXPLICAÇÃO PRÉVIA: {explicacao_base}\n"
            )

            urls_imagens = []
            
            if q.get('url_imagem'):
                try:
                    # Bucket público: URL direta (a policy SELECT do storage foi
                    # removida na migration rls_header_app_aluno — signed URL desnecessário)
                    urls_imagens.append(supabase.storage.from_("imagens_questoes").get_public_url(q['url_imagem'].split('/')[-1]))
                except Exception as e:
                    print(f"⚠️ Erro ao gerar URL pública da imagem (Legado): {e}")

            if q.get('enunciado'):
                urls_imagens.extend(re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', q['enunciado']))
            
            conteudo_gpt: list[dict[str, Any]] = [{"type": "text", "text": prompt_usuario}]
            for url in urls_imagens:
                conteudo_gpt.append({"type": "image_url", "image_url": {"url": url}})

            # Configuração calibrada preservada: TEMPERATURE_GPT = 0.3 —
            # agora via camada BYOK (própria chave do aluno).
            conteudo_gerado = chamar_ia(
                current_user.id,
                system_prompt=system_prompt,
                conteudo=conteudo_gpt,
                temperature=TEMPERATURE_GPT
            )
            
            if tipo == 'resumo':
                conteudo_ia = {"conteudo": sanitizar_html_rico(conteudo_gerado)}
            else:
                f_match = re.search(r"FRENTE:\s*(.*?)(?=\s*VERSO:|$)", conteudo_gerado, re.S | re.I)
                v_match = re.search(r"VERSO:\s*(.*)", conteudo_gerado, re.S | re.I)
                frente_final = f_match.group(1).strip() if f_match else "Revisão: " + nome_mat
                verso_final = v_match.group(1).strip() if v_match else conteudo_gerado
                conteudo_ia = {
                    "frente": sanitizar_html_rico(frente_final),
                    "verso": sanitizar_html_rico(verso_final),
                }

            try:
                escrever_global(
                    "cache_study",
                    id_questao=id_q,
                    tipo=tipo,
                    conteudo_json=conteudo_ia,
                )
            except Exception as e:
                # O material do aluno é salvo normalmente mesmo se o cache
                # global não puder ser atualizado (ex.: rate limit).
                print(f"⚠️ Não foi possível salvar o cache global de estudo: {e}")
            print(f"💾 CACHE GLOBAL SALVO: {tipo} para questão {id_q}")

        user_id = str(current_user.id)

        # Type narrowing: conteudo_ia is guaranteed to be a dict
        conteudo_ia_dict: dict = conteudo_ia  # type: ignore[assignment]

        if tipo == 'resumo':
            safe_execute(supabase.table("resumos_estudo").insert({
                "id_usuario": user_id,
                "id_questao": id_q,
                "id_materia": id_mat,
                "conteudo": conteudo_ia_dict.get('conteudo', '')
            }))
        else:
            res_cat = safe_execute(
                supabase.table("flashcard_categorias")
                .select("id_categoria")
                .eq("id_usuario", user_id)
                .eq("nome_categoria", nome_mat)
            )
            
            if res_cat.data:
                id_cat = res_cat.data[0]['id_categoria']
            else:
                res_new_cat = safe_execute(supabase.table("flashcard_categorias").insert({
                    "id_usuario": user_id,
                    "nome_categoria": nome_mat,
                    "id_materia": id_mat
                }))
                
                if res_new_cat and res_new_cat.data:
                    id_cat = res_new_cat.data[0]['id_categoria']
                else:
                    return jsonify({"success": False, "error": "Falha ao criar categoria automática."}), 500

            safe_execute(supabase.table("flashcards").insert({
                "id_usuario": user_id,
                "id_categoria": id_cat,
                "id_questao": id_q,
                "frente": conteudo_ia['frente'] if conteudo_ia else "Revisão",
                "verso": conteudo_ia['verso'] if conteudo_ia else "..."
            }))

        return jsonify({"success": True, "tipo": tipo})

    except Exception as e:
        print(f"❌ ERRO GERAR ESTUDO IA ({tipo}): {e}")
        return jsonify({"success": False, "error": "Erro ao gerar conteúdo de estudo."}), 500
