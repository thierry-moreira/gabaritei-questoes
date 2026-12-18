from flask import Blueprint, render_template, redirect, url_for, abort, jsonify, request
from flask_login import current_user
from typing import Any
from uuid import UUID

from banco_dados_aluno import supabase
from extensoes import limiter
from estatisticas_caderno import carregar_estatisticas_caderno
from filtros_questoes import (
    MAXIMO_QUESTOES_CADERNO,
    TAGS_QUESTOES,
    carregar_catalogos_filtros,
    carregar_historico_respostas,
    contar_questoes,
    normalizar_filtros,
    normalizar_tags_questao,
    selecionar_ids_questoes,
)
from progresso_caderno import (
    QUESTOES_POR_PAGINA,
    atualizar_progresso_caderno,
    calcular_retomada,
    carregar_caderno_com_progresso,
    carregar_historico_caderno,
    carregar_ids_questoes_caderno,
    pagina_da_questao,
    total_paginas,
)
from utils import safe_execute, aluno_required

caderno_bp = Blueprint('caderno', __name__)

NOME_CADERNO_MAX = 120
ORDENS_CADERNO = ('padrao', 'aleatoria')


def _catalogos_filtros():
    """Catálogos do criador de cadernos; falha de leitura não derruba a página."""
    try:
        return carregar_catalogos_filtros(cliente=supabase, executar=safe_execute)
    except Exception as e:
        print(f"⚠️ Erro ao carregar catálogos dos filtros: {e}")
        return {
            'materias': [],
            'bancas': [],
            'orgaos': [],
            'escolaridades': [],
            'anos': [str(ano) for ano in range(2026, 1999, -1)],
            'tags': list(TAGS_QUESTOES),
        }


def _reordenar_questoes(questoes, ids_ordenados):
    por_id = {
        questao.get('id_questao'): questao
        for questao in questoes
        if isinstance(questao, dict)
    }
    return [por_id[id_questao] for id_questao in ids_ordenados if id_questao in por_id]


def _anexar_total_cadernos(pastas, id_usuario):
    """Conta os cadernos de cada pasta em uma única consulta.

    A listagem principal não pode depender de uma chamada por pasta (N+1);
    além disso, uma falha na contagem não deve derrubar a página.
    """
    if not pastas:
        return pastas

    contagem: dict[Any, int] = {}
    try:
        res = safe_execute(
            supabase.table("cadernos")
            .select("id_pasta")
            .eq("id_usuario", id_usuario)
        )
        for item in (res.data or []) if res else []:
            if isinstance(item, dict) and item.get("id_pasta") is not None:
                contagem[item["id_pasta"]] = contagem.get(item["id_pasta"], 0) + 1
    except Exception as e:
        print(f"⚠️ Erro ao contar cadernos por pasta: {e}")

    for pasta in pastas:
        pasta["total_cadernos"] = contagem.get(pasta.get("id_pasta"), 0)
    return pastas


@caderno_bp.route('/aluno/meus_cadernos')
@limiter.exempt
@aluno_required
def meus_cadernos():
    try:
        res_pastas = safe_execute(
            supabase.table("pastas")
            .select("id_pasta, nome_pasta, criado_em")
            .eq("id_usuario", current_user.id)
            .order("criado_em", desc=True)
        )
        pastas = _anexar_total_cadernos(
            res_pastas.data if res_pastas.data else [],
            current_user.id,
        )

        res_cadernos = safe_execute(
            supabase.table("cadernos")
            .select("id_caderno, nome_caderno, criado_em, id_pasta")
            .eq("id_usuario", current_user.id)
            .is_("id_pasta", "null")
            .order("criado_em", desc=True)
        )
        cadernos_sem_pasta = res_cadernos.data if res_cadernos.data else []

        return render_template(
            'questoes/cadernos.html',
            pastas=pastas,
            cadernos=cadernos_sem_pasta,
            **_catalogos_filtros(),
        )
    except Exception as e:
        print(f"⚠️ Erro ao carregar página de cadernos: {e}")
        return render_template(
            'questoes/cadernos.html',
            pastas=[],
            cadernos=[],
            erro="Falha na conexão com o banco.",
            **_catalogos_filtros(),
        )


@caderno_bp.route('/aluno/pasta/<id_pasta>')
@limiter.exempt
@aluno_required
def visualizar_pasta(id_pasta):
    try:
        res_pasta = safe_execute(
            supabase.table("pastas")
            .select("id_pasta, nome_pasta")
            .eq("id_pasta", id_pasta)
            .eq("id_usuario", current_user.id)
            .limit(1)
        )
    except Exception as e:
        print(f"❌ ERRO AO CARREGAR PASTA: {str(e)}")
        return redirect(url_for('caderno.meus_cadernos'))

    if not res_pasta or not res_pasta.data:
        abort(404)

    pasta = res_pasta.data[0]

    try:
        res_cadernos = safe_execute(
            supabase.table("cadernos")
            .select("id_caderno, nome_caderno, criado_em")
            .eq("id_pasta", id_pasta)
            .eq("id_usuario", current_user.id)
            .order("criado_em", desc=True)
        )
        cadernos = res_cadernos.data if res_cadernos.data else []
        pasta["total_cadernos"] = len(cadernos)

        return render_template(
            'questoes/cadernos.html',
            pasta_atual=pasta,
            cadernos=cadernos,
            pastas=[],
            **_catalogos_filtros(),
        )
    except Exception as e:
        print(f"❌ ERRO AO CARREGAR CADERNOS DA PASTA: {str(e)}")
        return redirect(url_for('caderno.meus_cadernos'))


@caderno_bp.route('/aluno/caderno/<id_caderno>')
@limiter.exempt
@aluno_required
def visualizar_caderno(id_caderno):
    try:
        res_caderno = carregar_caderno_com_progresso(
            cliente=supabase,
            executar=safe_execute,
            id_caderno=id_caderno,
            id_usuario=current_user.id,
        )
    except Exception as e:
        print(f"❌ ERRO CRÍTICO NO CADERNO: {str(e)}")
        return redirect(url_for('caderno.meus_cadernos'))

    if not res_caderno or not res_caderno.data:
        abort(404)

    caderno = res_caderno.data[0]
    nome_caderno = caderno.get('nome_caderno', "Caderno sem nome")
    progresso_salvo = caderno.get('progresso_questao_id')

    try:
        ids_questoes = carregar_ids_questoes_caderno(
            cliente=supabase,
            executar=safe_execute,
            id_caderno=id_caderno,
            id_usuario=current_user.id,
        )
        total_questoes = len(ids_questoes)
        paginas = total_paginas(total_questoes)

        respondidas, ids_acertos, ids_erros = carregar_historico_caderno(
            cliente=supabase,
            executar=safe_execute,
            id_caderno=id_caderno,
            id_usuario=current_user.id,
            ids_questoes=ids_questoes,
        )

        indice_retomada, questao_retomada = calcular_retomada(
            ids_questoes, respondidas
        )

        pagina_solicitada = request.args.get('page', type=int)
        if pagina_solicitada is None:
            pagina_atual = pagina_da_questao(indice_retomada)
        else:
            pagina_atual = min(max(pagina_solicitada, 1), paginas)

        # O ponteiro é cache: recalcular a cada abertura corrige respostas
        # feitas em outra tela e questões removidas do caderno.
        if questao_retomada != progresso_salvo:
            atualizar_progresso_caderno(
                cliente=supabase,
                executar=safe_execute,
                id_caderno=id_caderno,
                id_usuario=current_user.id,
                progresso_questao_id=questao_retomada,
            )

        # Sem `page` na URL, a retomada é automática. O redirect leva a âncora
        # da questão para o navegador rolar direto até ela.
        if (
            pagina_solicitada is None
            and indice_retomada is not None
            and indice_retomada > 0
        ):
            return redirect(
                url_for(
                    'caderno.visualizar_caderno',
                    id_caderno=id_caderno,
                    page=pagina_atual,
                    _anchor=f'questao-{questao_retomada}',
                )
            )

        inicio = (pagina_atual - 1) * QUESTOES_POR_PAGINA
        ids_pagina = ids_questoes[inicio:inicio + QUESTOES_POR_PAGINA]

        questoes_lista = []
        if ids_pagina:
            query_detalhes = supabase.table("view_questoes_completa")\
                .select("*, alternativas_questao(*)")\
                .in_("id_questao", ids_pagina)
            res_detalhes = safe_execute(query_detalhes)
            if res_detalhes and res_detalhes.data:
                questoes_lista = _reordenar_questoes(res_detalhes.data, ids_pagina)

        for questao in questoes_lista:
            questao['tags'] = normalizar_tags_questao(questao)

        return render_template('questoes/visualizar.html',
                               nome_caderno=nome_caderno,
                               questoes=questoes_lista,
                               id_caderno=id_caderno,
                               ids_acertos=ids_acertos,
                               ids_erros=ids_erros,
                               pagina_atual=pagina_atual,
                               tem_anterior=pagina_atual > 1,
                               tem_proxima=pagina_atual < paginas,
                               total_questoes=total_questoes,
                               total_respondidas=len(respondidas),
                               total_paginas=paginas)
    except Exception as e:
        print(f"❌ ERRO CRÍTICO NO CADERNO: {str(e)}")
        return redirect(url_for('caderno.meus_cadernos'))


@caderno_bp.route('/aluno/caderno/<id_caderno>/estatisticas')
@limiter.exempt
@aluno_required
def estatisticas_caderno(id_caderno):
    """Painel de desempenho do caderno: cobertura, acerto, relevância e tempo."""
    try:
        res_caderno = carregar_caderno_com_progresso(
            cliente=supabase,
            executar=safe_execute,
            id_caderno=id_caderno,
            id_usuario=current_user.id,
        )
    except Exception as e:
        print(f"❌ ERRO AO CARREGAR CADERNO PARA ESTATÍSTICAS: {e}")
        return redirect(url_for('caderno.meus_cadernos'))

    if not res_caderno or not res_caderno.data:
        abort(404)

    caderno = res_caderno.data[0]
    nome_caderno = caderno.get('nome_caderno', "Caderno sem nome")

    try:
        ids_questoes = carregar_ids_questoes_caderno(
            cliente=supabase,
            executar=safe_execute,
            id_caderno=id_caderno,
            id_usuario=current_user.id,
        )
        estatisticas = carregar_estatisticas_caderno(
            cliente=supabase,
            executar=safe_execute,
            id_usuario=current_user.id,
            id_caderno=id_caderno,
            ids_questoes=ids_questoes,
        )
    except Exception as e:
        print(f"❌ ERRO AO CARREGAR ESTATÍSTICAS DO CADERNO: {e}")
        return redirect(
            url_for('caderno.visualizar_caderno', id_caderno=id_caderno)
        )

    return render_template(
        'questoes/caderno_estatisticas.html',
        nome_caderno=nome_caderno,
        id_caderno=id_caderno,
        estatisticas=estatisticas,
    )


@caderno_bp.route('/api/pastas', methods=['GET'])
@limiter.exempt
@aluno_required
def listar_pastas():
    query = supabase.table("pastas").select("id_pasta, nome_pasta, criado_em").eq("id_usuario", current_user.id).order("criado_em", desc=True)
    try:
        res = safe_execute(query)
        pastas = _anexar_total_cadernos(
            res.data if res.data else [],
            current_user.id,
        )
        return jsonify(pastas)
    except Exception as e:
        print(f"⚠️ Erro ao listar pastas: {e}")
        return jsonify([])


@caderno_bp.route('/api/pastas/nova', methods=['POST'])
@limiter.exempt
@aluno_required
def criar_pasta():
    nome = request.get_json().get('nome')
    if not nome:
        return jsonify({"error": "Nome da pasta é obrigatório"}), 400

    query = supabase.table("pastas").insert({
        "id_usuario": current_user.id,
        "nome_pasta": nome
    })
    try:
        res = safe_execute(query)
        if res.data:
            pasta = res.data[0]
            pasta["total_cadernos"] = 0
            return jsonify({"success": True, "pasta": pasta})
        return jsonify({"success": False, "error": "Falha ao criar pasta"}), 500
    except Exception as e:
        msg = str(e).lower()
        if "limite de 50 pastas" in msg or "p0001" in msg:
            return jsonify({"error": "Você atingiu o limite de 50 pastas. Exclua uma pasta antes de criar outra."}), 400
        print(f"❌ Erro ao criar pasta: {e}")
        return jsonify({"error": "Falha ao criar pasta"}), 500


@caderno_bp.route('/api/pastas/excluir/<id_pasta>', methods=['POST'])
@limiter.exempt
@aluno_required
def excluir_pasta(id_pasta):
    try:
        res_pasta = safe_execute(
            supabase.table("pastas")
            .select("id_pasta")
            .eq("id_pasta", id_pasta)
            .eq("id_usuario", current_user.id)
            .limit(1)
        )
    except Exception as e:
        print(f"❌ Erro ao validar pasta {id_pasta}: {e}")
        return jsonify({"success": False, "error": "Erro de conexão ao excluir"}), 500

    if not res_pasta or not res_pasta.data:
        return jsonify({"success": False, "error": "Pasta não encontrada"}), 404

    query_delete = supabase.table("pastas").delete().eq("id_pasta", id_pasta).eq("id_usuario", current_user.id)
    try:
        safe_execute(query_delete)
        return jsonify({"success": True})
    except Exception as e:
        print(f"❌ Erro ao excluir pasta {id_pasta}: {e}")
        return jsonify({"success": False, "error": "Não foi possível excluir a pasta. Tente novamente."}), 500


@caderno_bp.route('/api/cadernos', methods=['GET'])
@limiter.exempt
@aluno_required
def listar_cadernos():
    query = supabase.table("cadernos").select("*").eq("id_usuario", current_user.id)
    try:
        res = safe_execute(query)
        return jsonify(res.data if res.data else [])
    except Exception as e:
        print(f"⚠️ Erro ao listar cadernos: {e}")
        return jsonify([])


@caderno_bp.route('/api/cadernos/novo', methods=['POST'])
@limiter.exempt
@aluno_required
def criar_caderno():
    dados = request.get_json() or {}
    nome = dados.get('nome')
    id_pasta = dados.get('id_pasta')

    if not nome:
        return jsonify({"error": "Nome do caderno é obrigatório"}), 400

    insert_data = {
        "id_usuario": current_user.id,
        "nome_caderno": nome
    }

    if id_pasta:
        try:
            res_pasta = safe_execute(
                supabase.table("pastas")
                .select("id_pasta")
                .eq("id_pasta", id_pasta)
                .eq("id_usuario", current_user.id)
                .limit(1)
            )
        except Exception as e:
            print(f"❌ Erro ao validar pasta {id_pasta}: {e}")
            return jsonify({"error": "Erro de conexão ao criar caderno"}), 500

        if not res_pasta or not res_pasta.data:
            return jsonify({"error": "Pasta não encontrada"}), 404

        insert_data["id_pasta"] = id_pasta

    query = supabase.table("cadernos").insert(insert_data)
    try:
        res = safe_execute(query)
        if res.data:
            return jsonify({"success": True, "caderno": res.data[0]})
        return jsonify({"success": False, "error": "Falha ao criar caderno"}), 500
    except Exception as e:
        msg = str(e).lower()
        if "limite de 25 cadernos" in msg or "p0001" in msg:
            return jsonify({"error": "Limite de 25 cadernos por pasta atingido."}), 400
        print(f"❌ Erro ao criar caderno: {e}")
        return jsonify({"error": "Falha ao criar caderno"}), 500



@caderno_bp.route('/api/cadernos/contar', methods=['POST'])
@limiter.exempt
@aluno_required
def contar_questoes_caderno():
    """Contagem em tempo real do criador de cadernos (sem carregar questões)."""
    dados = request.get_json(silent=True) or {}
    if not isinstance(dados, dict):
        return jsonify({"success": False, "error": "Dados inválidos."}), 400

    filtros = normalizar_filtros(dados.get('filtros') or {})

    try:
        historico = None
        if filtros['status'] != 'todas':
            historico = carregar_historico_respostas(
                current_user.id, cliente=supabase, executar=safe_execute
            )
        total = contar_questoes(
            filtros,
            historico=historico,
            cliente=supabase,
            executar=safe_execute,
        )
    except Exception as e:
        print(f"❌ Erro ao contar questões do caderno: {e}")
        return jsonify({
            "success": False,
            "error": "Não foi possível contar as questões agora."
        }), 500

    return jsonify({
        "success": True,
        "total": total,
        "limite": MAXIMO_QUESTOES_CADERNO,
        "total_limitado": min(total, MAXIMO_QUESTOES_CADERNO),
    })


def _normalizar_quantidade(valor):
    if valor in (None, ''):
        return None
    if isinstance(valor, bool):
        raise ValueError("Quantidade inválida.")
    try:
        quantidade = int(valor)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Quantidade inválida.")
    if quantidade < 1 or quantidade > MAXIMO_QUESTOES_CADERNO:
        raise ValueError(
            f"A quantidade deve estar entre 1 e {MAXIMO_QUESTOES_CADERNO}."
        )
    return quantidade


def _erro_geracao_caderno(e):
    texto = str(e).lower()
    if (
        "could not find the function" in texto
        or "pgrst202" in texto
        or "42883" in texto
    ):
        return (
            "A geração de cadernos ainda não está habilitada no banco. "
            "Aplique a migration docs/migrations/caderno_filtros_ordem.sql "
            "no Supabase e tente novamente.",
            503,
        )
    if "limite de 25 cadernos" in texto or "p0001" in texto:
        return "Limite de 25 cadernos por pasta atingido.", 400
    if "pasta não encontrada" in texto or "p0002" in texto:
        return "Pasta não encontrada.", 404
    if "22023" in texto:
        return "Os filtros ou a quantidade informados não são válidos.", 400
    return "Não foi possível gerar o caderno agora.", 500


@caderno_bp.route('/api/cadernos/gerar', methods=['POST'])
@limiter.exempt
@aluno_required
def gerar_caderno_com_filtros():
    """Cria um caderno em uma única operação no banco, a partir dos filtros.

    O frontend envia apenas filtros + nome/pasta/quantidade/ordem. O backend
    reexecuta a consulta (nunca confia em IDs enviados pelo cliente), limita a
    500 questões e chama a RPC transacional `criar_caderno_com_questoes`.
    """
    dados = request.get_json(silent=True) or {}
    if not isinstance(dados, dict):
        return jsonify({"success": False, "error": "Dados inválidos."}), 400

    nome = dados.get('nome')
    nome = nome.strip() if isinstance(nome, str) else ''
    if not nome:
        return jsonify({
            "success": False,
            "error": "Nome do caderno é obrigatório."
        }), 400
    if len(nome) > NOME_CADERNO_MAX:
        return jsonify({
            "success": False,
            "error": f"O nome do caderno deve ter no máximo {NOME_CADERNO_MAX} caracteres."
        }), 400

    id_pasta_bruto = dados.get('id_pasta')
    id_pasta = None
    if id_pasta_bruto not in (None, ''):
        try:
            id_pasta = str(UUID(str(id_pasta_bruto)))
        except (ValueError, AttributeError, TypeError):
            return jsonify({"success": False, "error": "Pasta inválida."}), 400

    try:
        quantidade = _normalizar_quantidade(dados.get('quantidade'))
    except ValueError as e:
        return jsonify({"success": False, "error": str(e)}), 400

    ordem = str(dados.get('ordem') or 'padrao').strip().lower()
    if ordem not in ORDENS_CADERNO:
        return jsonify({"success": False, "error": "Ordem inválida."}), 400

    filtros = normalizar_filtros(dados.get('filtros') or {})

    if id_pasta:
        try:
            res_pasta = safe_execute(
                supabase.table("pastas")
                .select("id_pasta")
                .eq("id_pasta", id_pasta)
                .eq("id_usuario", current_user.id)
                .limit(1)
            )
        except Exception as e:
            print(f"❌ Erro ao validar pasta {id_pasta}: {e}")
            return jsonify({
                "success": False,
                "error": "Erro de conexão ao validar a pasta."
            }), 500

        if not res_pasta or not res_pasta.data:
            return jsonify({"success": False, "error": "Pasta não encontrada."}), 404

    try:
        historico = None
        if filtros['status'] != 'todas':
            historico = carregar_historico_respostas(
                current_user.id, cliente=supabase, executar=safe_execute
            )

        total = contar_questoes(
            filtros,
            historico=historico,
            cliente=supabase,
            executar=safe_execute,
        )
        if total <= 0:
            return jsonify({
                "success": False,
                "error": "Nenhuma questão encontrada com os filtros selecionados."
            }), 400

        limite = quantidade if quantidade is not None else MAXIMO_QUESTOES_CADERNO
        qtd_efetiva = min(total, limite, MAXIMO_QUESTOES_CADERNO)

        ids_questoes = selecionar_ids_questoes(
            filtros,
            limite=qtd_efetiva,
            ordem=ordem,
            historico=historico,
            cliente=supabase,
            executar=safe_execute,
        )
        if not ids_questoes:
            return jsonify({
                "success": False,
                "error": "Nenhuma questão encontrada com os filtros selecionados."
            }), 400

        res_rpc = safe_execute(
            supabase.rpc('criar_caderno_com_questoes', {
                'p_nome': nome,
                'p_id_pasta': id_pasta,
                'p_id_usuario': current_user.id,
                'p_ids_questao': ids_questoes,
            })
        )
        retorno_rpc = res_rpc.data if res_rpc else None
        if isinstance(retorno_rpc, list):
            retorno_rpc = retorno_rpc[0] if retorno_rpc else None
        if not isinstance(retorno_rpc, dict):
            retorno_rpc = {}

        return jsonify({
            "success": True,
            "caderno": {
                "id_caderno": retorno_rpc.get('id_caderno'),
                "nome_caderno": nome,
            },
            "total_questoes": int(retorno_rpc.get('total') or len(ids_questoes)),
        })
    except Exception as e:
        mensagem, status = _erro_geracao_caderno(e)
        if status >= 500:
            print(f"❌ Erro ao gerar caderno por filtros: {e}")
        return jsonify({"success": False, "error": mensagem}), status


@caderno_bp.route('/api/cadernos/mover', methods=['POST'])
@limiter.exempt
@aluno_required
def mover_caderno():
    dados = request.get_json() or {}
    id_caderno = dados.get('id_caderno')
    id_pasta = dados.get('id_pasta')

    if not id_caderno:
        return jsonify({"success": False, "error": "ID do caderno é obrigatório"}), 400

    try:
        res_caderno = safe_execute(
            supabase.table("cadernos")
            .select("id_caderno")
            .eq("id_caderno", id_caderno)
            .eq("id_usuario", current_user.id)
            .limit(1)
        )
    except Exception as e:
        print(f"❌ Erro ao validar caderno {id_caderno}: {e}")
        return jsonify({"success": False, "error": "Erro de conexão"}), 500

    if not res_caderno or not res_caderno.data:
        return jsonify({"success": False, "error": "Caderno não encontrado"}), 404

    if id_pasta:
        try:
            res_pasta = safe_execute(
                supabase.table("pastas")
                .select("id_pasta")
                .eq("id_pasta", id_pasta)
                .eq("id_usuario", current_user.id)
                .limit(1)
            )
        except Exception as e:
            print(f"❌ Erro ao validar pasta {id_pasta}: {e}")
            return jsonify({"success": False, "error": "Erro de conexão"}), 500

        if not res_pasta or not res_pasta.data:
            return jsonify({"success": False, "error": "Pasta não encontrada"}), 404

    update_data = {"id_pasta": id_pasta}

    try:
        res = safe_execute(
            supabase.table("cadernos")
            .update(update_data)
            .eq("id_caderno", id_caderno)
            .eq("id_usuario", current_user.id)
        )
        if res.data:
            return jsonify({"success": True})
        return jsonify({"success": False, "error": "Falha ao mover caderno"}), 500
    except Exception as e:
        msg = str(e).lower()
        if "limite de 25 cadernos" in msg or "p0001" in msg:
            return jsonify({"error": "Limite de 25 cadernos por pasta atingido."}), 400
        print(f"❌ Erro ao mover caderno: {e}")
        return jsonify({"success": False, "error": "Erro ao mover caderno"}), 500


@caderno_bp.route('/api/cadernos/salvar', methods=['POST'])
@limiter.exempt
@aluno_required
def salvar_na_pasta():
    dados = request.get_json(silent=True) or {}
    id_caderno = dados.get('id_caderno')
    id_questao = dados.get('id_questao')

    if not id_caderno or id_questao is None:
        return jsonify({"success": False, "error": "Dados incompletos"}), 400

    try:
        id_questao_int = int(id_questao)
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "Formato do ID da questão inválido."}), 400

    try:
        res_caderno = safe_execute(
            supabase.table("cadernos")
            .select("id_caderno")
            .eq("id_caderno", id_caderno)
            .eq("id_usuario", current_user.id)
            .limit(1)
        )
    except Exception as e:
        print(f"❌ Erro ao validar caderno {id_caderno}: {e}")
        return jsonify({"success": False, "error": "Erro de conexão ao salvar"}), 500

    if not res_caderno or not res_caderno.data:
        return jsonify({"success": False, "error": "Caderno não encontrado"}), 404

    query = supabase.table("caderno_questoes").insert({
        "id_caderno": id_caderno,
        "id_questao": id_questao_int,
        "id_usuario": current_user.id
    })
    try:
        safe_execute(query)
        return jsonify({"success": True})
    except Exception as e:
        msg = str(e).lower()
        if "duplicate key" in msg:
            return jsonify({"success": False, "error": "Esta questão já está neste caderno"}), 400
        if "caderno_questoes_caderno_dono_fkey" in msg or "caderno_questoes_id_caderno_fkey" in msg:
            return jsonify({"success": False, "error": "Caderno não encontrado"}), 404
        if "caderno_questoes_id_questao_fkey" in msg:
            return jsonify({"success": False, "error": "Questão não encontrada"}), 400
        print(f"❌ Erro ao salvar questão no caderno: {e}")
        return jsonify({"success": False, "error": "Erro de conexão ao salvar"}), 500



@caderno_bp.route('/api/cadernos/excluir/<id_caderno>', methods=['POST'])
@limiter.exempt
@aluno_required
def excluir_caderno(id_caderno):
    query_delete = supabase.table("cadernos")        .delete()        .eq("id_caderno", id_caderno)        .eq("id_usuario", current_user.id)
    try:
        safe_execute(query_delete)
        return jsonify({"success": True})
    except Exception as e:
        print(f"❌ Erro ao excluir caderno {id_caderno}: {e}")
        return jsonify({"success": False, "error": "Não foi possível excluir o caderno. Tente novamente."}), 500


@caderno_bp.route('/api/cadernos/remover_questao', methods=['POST'])
@limiter.exempt
@aluno_required
def remover_questao_caderno():
    if current_user.role != 'aluno':
        return jsonify({"success": False, "error": "Acesso negado"}), 403

    dados = request.get_json()
    id_caderno = dados.get('id_caderno')
    id_questao = dados.get('id_questao')

    if not id_caderno or not id_questao:
        return jsonify({"success": False, "error": "Dados incompletos"}), 400

    try:
        id_questao_int = int(id_questao)
        user_id = current_user.id

        query_delete = (
            supabase.table("caderno_questoes")
            .delete()
            .eq("id_caderno", id_caderno)
            .eq("id_questao", id_questao_int)
            .eq("id_usuario", user_id)
        )
        safe_execute(query_delete)
        return jsonify({"success": True})
    except ValueError:
        return jsonify({"success": False, "error": "Formato do ID da questão inválido."}), 400
    except Exception as e:
        print(f"❌ Erro REAL ao remover questão do caderno: {e}")
        return jsonify({"success": False, "error": "Erro ao remover questão do caderno."}), 500
