import random
from datetime import datetime, timezone
from flask import (
    Blueprint,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user

from banco_dados_aluno import supabase
from extensoes import limiter
from repositories.edital_repo import (
    ErroRespostaEdital,
    MigracaoEditalPendente,
)
from services import edital_importacao, edital_service
from utils import safe_execute, aluno_required

edital_bp = Blueprint('edital', __name__)

META_MINIMA_QUESTOES = 5
META_MAXIMA_QUESTOES = 30
PESO_DESEMPENHO = 0.5
PENALIDADE_RECENTE = 20
PENALIDADE_RECENTE_DECAI = 10
BONUS_NOVIDADE = 15
LIMIAR_DOMINIO = 0.8
INTERVALO_REVISIAO_DIAS = 3

PESO_MATERIA_MUITO_RUIM = 100
PESO_MATERIA_RUIM = 75
PESO_MATERIA_REGULAR = 50
PESO_MATERIA_BOM = 25


def _calcular_desempenho_materia(id_edital_materia):
    res = safe_execute(
        supabase.table("editais_materias")
        .select("questoes_resolvidas, questoes_acertadas")
        .eq("id_edital_materia", id_edital_materia)
        .single()
    )
    if not res.data:
        return 0.0

    resolvidas = res.data.get('questoes_resolvidas') or 0
    acertadas = res.data.get('questoes_acertadas') or 0

    if resolvidas == 0:
        return 0.0

    return acertadas / resolvidas


def _selecionar_proxima_materia(materias_ids):
    if not materias_ids:
        return None

    if len(materias_ids) == 1:
        return materias_ids[0]

    pesos = []
    for id_mat in materias_ids:
        taxa = _calcular_desempenho_materia(id_mat)

        if taxa <= 0.4:
            peso = PESO_MATERIA_MUITO_RUIM
        elif taxa <= 0.6:
            peso = PESO_MATERIA_RUIM
        elif taxa <= 0.8:
            peso = PESO_MATERIA_REGULAR
        else:
            peso = PESO_MATERIA_BOM

        pesos.append(peso)

    total = sum(pesos)
    if total == 0:
        return random.choice(materias_ids)

    sorteio = random.uniform(0, total)
    acumulado = 0
    for i, id_mat in enumerate(materias_ids):
        acumulado += pesos[i]
        if sorteio <= acumulado:
            return id_mat

    return materias_ids[-1]


def _calcular_peso_topico(id_edital_topico, historico_topicos=None):
    historico_topicos = historico_topicos or []

    res = safe_execute(
        supabase.table("editais_topicos")
        .select("questoes_resolvidas, questoes_acertadas, ultimo_estudado_em, vezes_estudado")
        .eq("id_edital_topico", id_edital_topico)
        .single()
    )

    if not res.data:
        return 50

    resolvidas = res.data.get('questoes_resolvidas') or 0
    acertadas = res.data.get('questoes_acertadas') or 0
    ultimo_estudado = res.data.get('ultimo_estudado_em')

    peso = 50.0

    if resolvidas > 0:
        taxa_acerto = acertadas / resolvidas
        peso += (1.0 - taxa_acerto) * 100 * PESO_DESEMPENHO
    else:
        peso += BONUS_NOVIDADE

    if historico_topicos:
        try:
            idx = historico_topicos.index(id_edital_topico)
            if idx == 0:
                peso -= PENALIDADE_RECENTE
            elif idx == 1:
                peso -= PENALIDADE_RECENTE_DECAI
        except ValueError:
            pass

    if resolvidas > 0:
        taxa_acerto = acertadas / resolvidas
        if taxa_acerto >= LIMIAR_DOMINIO:
            if ultimo_estudado:
                data_ultimo = datetime.fromisoformat(ultimo_estudado.replace('Z', '+00:00'))
                dias_desde = (datetime.now(timezone.utc) - data_ultimo).days
                if dias_desde < INTERVALO_REVISIAO_DIAS:
                    peso -= 30
                else:
                    peso -= 10
            else:
                peso -= 10

    return max(0, peso)


def _calcular_meta_dinamica(id_edital_topico):
    res = safe_execute(
        supabase.table("editais_topicos")
        .select("questoes_resolvidas, questoes_acertadas")
        .eq("id_edital_topico", id_edital_topico)
        .single()
    )

    if not res.data:
        return 15

    resolvidas = res.data.get('questoes_resolvidas') or 0
    acertadas = res.data.get('questoes_acertadas') or 0

    if resolvidas == 0:
        return 20

    taxa_acerto = acertadas / resolvidas
    taxa_percent = taxa_acerto * 100

    meta = round(10 + (100 - taxa_percent) * 0.25)
    return max(META_MINIMA_QUESTOES, min(META_MAXIMA_QUESTOES, meta))


def _avancar_ciclo_edital(id_edital, marcar_concluido=False):
    res_prog = safe_execute(
        supabase.table("editais_progresso").select("*").eq("id_edital", id_edital).single()
    )
    progresso = res_prog.data
    if not progresso:
        return False, "Erro ao carregar progresso.", None

    id_top_atual = progresso['topico_atual_id']
    historico_topicos = progresso.get('historico_topicos') or []

    if marcar_concluido:
        safe_execute(
            supabase.table("editais_topicos").update({"concluido": True})
            .eq("id_edital_topico", id_top_atual)
        )

    if isinstance(historico_topicos, list):
        historico_topicos = [t for t in historico_topicos if t != id_top_atual]
    else:
        historico_topicos = []
    historico_topicos.insert(0, id_top_atual)
    historico_topicos = historico_topicos[:5]

    res_materias = safe_execute(
        supabase.table("editais_materias")
        .select("id_edital_materia")
        .eq("id_edital", id_edital)
        .order("ordem")
    )
    todas_materias = res_materias.data or []
    materias_ids = [m['id_edital_materia'] for m in todas_materias]

    if not materias_ids:
        return False, "Nenhuma matéria encontrada no edital.", None

    id_mat_prox = _selecionar_proxima_materia(materias_ids)

    res_topicos = safe_execute(
        supabase.table("editais_topicos")
        .select("id_edital_topico")
        .eq("id_edital_materia", id_mat_prox)
        .eq("concluido", False)
    )
    topicos_disponiveis = res_topicos.data or []

    if not topicos_disponiveis:
        safe_execute(
            supabase.table("editais_topicos").update({"concluido": False})
            .eq("id_edital_materia", id_mat_prox)
        )
        res_topicos = safe_execute(
            supabase.table("editais_topicos")
            .select("id_edital_topico")
            .eq("id_edital_materia", id_mat_prox)
        )
        topicos_disponiveis = res_topicos.data or []

    if not topicos_disponiveis:
        return False, "Erro: nenhum tópico disponível.", None

    topicos_com_peso = []
    for t in topicos_disponiveis:
        peso = _calcular_peso_topico(t['id_edital_topico'], historico_topicos)
        topicos_com_peso.append((t['id_edital_topico'], peso))

    topicos_com_peso.sort(key=lambda x: x[1], reverse=True)

    top_candidatos = topicos_com_peso[:min(3, len(topicos_com_peso))]
    if len(top_candidatos) > 1:
        total_peso = sum(p for _, p in top_candidatos)
        sorteio = random.uniform(0, total_peso)
        acumulado = 0
        id_top_prox = top_candidatos[0][0]
        for tid, p in top_candidatos:
            acumulado += p
            if sorteio <= acumulado:
                id_top_prox = tid
                break
    else:
        id_top_prox = top_candidatos[0][0]

    meta_dinamica = _calcular_meta_dinamica(id_top_prox)

    # O incremento de `vezes_estudado` é feito abaixo, em uma única escrita.
    # Não existe RPC `increment` no banco; chamá-la quebrava todo o avanço de ciclo.
    safe_execute(
        supabase.table("editais_topicos").update({
            "ultimo_estudado_em": datetime.now(timezone.utc).isoformat(),
        }).eq("id_edital_topico", id_top_prox)
    )
    
    res_times = safe_execute(
        supabase.table("editais_topicos")
        .select("vezes_estudado")
        .eq("id_edital_topico", id_top_prox)
        .single()
    )
    if res_times.data:
        vezes = (res_times.data.get('vezes_estudado') or 0) + 1
        safe_execute(
            supabase.table("editais_topicos").update({
                "vezes_estudado": vezes
            }).eq("id_edital_topico", id_top_prox)
        )

    safe_execute(supabase.table("editais_progresso").update({
        "materia_atual_id": id_mat_prox,
        "topico_atual_id": id_top_prox,
        "questoes_resolvidas_neste_topico": 0,
        "meta_dinamica": meta_dinamica,
        "historico_topicos": historico_topicos
    }).eq("id_edital", id_edital))

    res_nome_mat = safe_execute(
        supabase.table("editais_materias")
        .select("materias(nome_materia)")
        .eq("id_edital_materia", id_mat_prox)
        .single()
    )
    nome_mat = res_nome_mat.data['materias']['nome_materia'] if res_nome_mat.data else ""

    msg = f"Avançando para {nome_mat} — meta: {meta_dinamica} questões."
    return True, msg, meta_dinamica


@edital_bp.route('/aluno/editais', methods=['GET'])
@limiter.exempt
@aluno_required
def painel_editais():
    editais = edital_service.listar_editais(current_user.id)
    return render_template('editais/index.html', editais=editais)


def _erro_json(mensagem, status, codigo=None):
    corpo = {"sucesso": False, "erro": mensagem}
    if codigo:
        corpo["codigo"] = codigo
    return jsonify(corpo), status


@edital_bp.route('/aluno/editais/novo', methods=['GET'])
@limiter.exempt
@aluno_required
def novo_edital():
    migracao_pendente = False
    try:
        dados = edital_service.obter_dados_wizard(current_user.id)
    except MigracaoEditalPendente as exc:
        migracao_pendente = True
        dados = {
            "catalogo": {
                "materias": [],
                "total_materias": 0,
                "total_topicos": 0,
            },
            "bancas": [],
            "editais": edital_service.listar_editais(current_user.id),
        }
        flash(str(exc), "warning")

    return render_template(
        'editais/novo.html',
        migracao_pendente=migracao_pendente,
        **dados,
    )


@edital_bp.route('/aluno/editais/criar', methods=['POST'])
@limiter.limit("30 per hour")
@aluno_required
def criar_edital():
    dados = request.get_json(silent=True) if request.is_json else None
    if not isinstance(dados, dict):
        return _erro_json(
            "Envie os dados do edital no formato JSON.", 400
        )

    try:
        resultado = edital_service.criar_edital(current_user.id, dados)
    except edital_service.DadosEditalInvalidos as exc:
        return _erro_json(str(exc), 400)
    except MigracaoEditalPendente as exc:
        return _erro_json(str(exc), 503, "migracao_pendente")
    except Exception as exc:
        print(f"❌ Erro ao criar edital: {exc}")
        return _erro_json(
            "Erro interno ao criar o edital. Tente novamente.", 500
        )

    return jsonify(
        {
            "sucesso": True,
            **resultado,
            "redirect": "/aluno/editais",
        }
    )


@edital_bp.route('/aluno/editais/<int:id_edital>/modelo', methods=['GET'])
@limiter.exempt
@aluno_required
def modelo_edital(id_edital):
    try:
        modelo = edital_service.obter_modelo_edital(
            id_edital, current_user.id
        )
    except edital_service.EditalNaoEncontrado as exc:
        return _erro_json(str(exc), 404)
    except MigracaoEditalPendente as exc:
        return _erro_json(str(exc), 503, "migracao_pendente")
    except Exception as exc:
        print(f"❌ Erro ao carregar modelo do edital {id_edital}: {exc}")
        return _erro_json(
            "Erro interno ao carregar o modelo do edital.", 500
        )
    return jsonify({"sucesso": True, "modelo": modelo})


@edital_bp.route('/aluno/editais/importar', methods=['POST'])
@limiter.limit("10 per hour")
@aluno_required
def importar_edital_texto():
    dados = request.get_json(silent=True) if request.is_json else None
    if not isinstance(dados, dict):
        return _erro_json(
            "Envie o texto do edital no formato JSON.", 400
        )

    try:
        catalogo = edital_service.obter_catalogo(current_user.id)
        resultado = edital_importacao.interpretar_edital(
            current_user.id,
            dados.get("texto"),
            catalogo=catalogo,
        )
    except edital_importacao.ErroImportacaoEdital as exc:
        status = 400 if exc.codigo in {
            "sem_config",
            "texto_curto",
            "texto_longo",
            "invalido",
            "catalogo_vazio",
        } else 422
        return _erro_json(str(exc), status, exc.codigo)
    except MigracaoEditalPendente as exc:
        return _erro_json(str(exc), 503, "migracao_pendente")
    except Exception as exc:
        print(f"❌ Erro ao importar texto do edital: {exc}")
        return _erro_json(
            "Erro interno ao analisar o texto do edital.", 500
        )

    return jsonify({"sucesso": True, **resultado})


PAPEIS_SESSAO = ('prioridade', 'revisao', 'cobertura')


def _chave_sessao_estudo(id_edital):
    return f'edital_sessao_estudo_{int(id_edital)}'


def _foco_da_requisicao():
    foco = {}
    for parametro, campo in (
        ('materia', 'id_materia'),
        ('topico', 'id_topico'),
    ):
        valor = request.args.get(parametro)
        if valor in (None, ''):
            continue
        try:
            numero = int(valor)
        except (TypeError, ValueError):
            continue
        if numero > 0:
            foco[campo] = numero
    return foco or None


def _tamanho_da_requisicao():
    valor = request.args.get('tamanho')
    if valor in (None, ''):
        return None
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def _carregar_sessao_estudo(id_edital):
    dados = session.get(_chave_sessao_estudo(id_edital))
    if not isinstance(dados, dict):
        return None

    brutos = dados.get('itens')
    if not isinstance(brutos, list):
        return None

    itens = []
    for par in brutos:
        if not isinstance(par, (list, tuple)) or len(par) != 2:
            continue
        try:
            id_questao = int(par[0])
        except (TypeError, ValueError):
            continue
        papel = par[1] if par[1] in PAPEIS_SESSAO else 'prioridade'
        if id_questao > 0:
            itens.append([id_questao, papel])

    if brutos and not itens:
        return None

    try:
        posicao = int(dados.get('posicao') or 0)
    except (TypeError, ValueError):
        posicao = 0

    foco = dados.get('foco')
    if not isinstance(foco, dict):
        foco = None

    return {
        'id_edital': int(id_edital),
        'titulo': str(dados.get('titulo') or 'Edital'),
        'itens': itens,
        'posicao': max(0, posicao),
        'foco': foco,
        'tamanho_solicitado': dados.get('tamanho_solicitado'),
        'revisao_forcada': bool(dados.get('revisao_forcada')),
        'foco_vazio': bool(dados.get('foco_vazio')),
    }


def _salvar_sessao_estudo(id_edital, resultado):
    itens = []
    for item in resultado.get('itens') or []:
        try:
            id_questao = int(item.get('id_questao'))
        except (TypeError, ValueError, AttributeError):
            continue
        if id_questao <= 0:
            continue
        papel = item.get('papel')
        if papel not in PAPEIS_SESSAO:
            papel = 'prioridade'
        itens.append([id_questao, papel])

    foco = resultado.get('foco')
    if not isinstance(foco, dict):
        foco = None

    dados = {
        'itens': itens,
        'posicao': 0,
        'foco': foco,
        'tamanho_solicitado': resultado.get('tamanho_solicitado'),
        'revisao_forcada': bool(resultado.get('revisao_forcada')),
        'foco_vazio': bool(resultado.get('foco_vazio')),
    }
    session[_chave_sessao_estudo(id_edital)] = dados
    return dados


def _contar_papeis(itens):
    return {
        papel: sum(1 for _, atual in itens if atual == papel)
        for papel in PAPEIS_SESSAO
    }


def _url_estudo(id_edital, posicao):
    return url_for(
        'edital.estudar_edital',
        id_edital=int(id_edital),
        pos=int(posicao),
    )


@edital_bp.route('/aluno/editais/estudar/<int:id_edital>')
@limiter.exempt
@aluno_required
def estudar_edital(id_edital):
    """Entrega a sessão mista do motor adaptativo, questão a questão.

    A fila é guardada na sessão assinada do Flask apenas com ids e papéis; o
    conteúdo da questão é recarregado do banco a cada página e validado contra
    o escopo do edital. Assim um cookie antigo nunca injeta enunciado ou
    alternativa.
    """
    try:
        edital_atual = edital_service.validar_posse_edital(
            id_edital, current_user.id
        )
        foco = _foco_da_requisicao()
        tamanho = _tamanho_da_requisicao()
        nova = request.args.get('nova') in ('1', 'true', 'sim')

        dados_sessao = _carregar_sessao_estudo(id_edital)
        recriar = dados_sessao is None or nova
        if dados_sessao and not recriar:
            if foco is not None and foco != dados_sessao.get('foco'):
                recriar = True
            if (
                tamanho is not None
                and dados_sessao.get('tamanho_solicitado') != tamanho
            ):
                recriar = True

        if recriar:
            resultado = edital_service.montar_sessao(
                id_edital,
                current_user.id,
                tamanho=tamanho,
                foco=foco,
            )
            dados_sessao = _salvar_sessao_estudo(id_edital, resultado)

        itens = dados_sessao['itens']
        total = len(itens)
        posicao = dados_sessao.get('posicao') or 0
        try:
            posicao = int(request.args.get('pos', posicao))
        except (TypeError, ValueError):
            posicao = 0
        posicao = max(0, min(posicao, total))

        questao = None
        alternativas = None
        papel_atual = None
        while posicao < total:
            id_questao, papel = itens[posicao]
            try:
                dados_questao = edital_service.obter_questao_estudo(
                    id_edital, current_user.id, id_questao
                )
            except edital_service.QuestaoNaoEncontrada:
                posicao += 1
                continue
            questao = dados_questao['questao']
            alternativas = dados_questao['alternativas']
            papel_atual = papel
            break

        dados_sessao['posicao'] = posicao
        session[_chave_sessao_estudo(id_edital)] = dados_sessao

        proxima_url = _url_estudo(id_edital, min(posicao + 1, total))
        parametros_nova = {'id_edital': id_edital, 'nova': 1}
        foco_sessao = dados_sessao.get('foco') or {}
        if foco_sessao.get('id_materia'):
            parametros_nova['materia'] = foco_sessao['id_materia']
        if foco_sessao.get('id_topico'):
            parametros_nova['topico'] = foco_sessao['id_topico']
        if dados_sessao.get('tamanho_solicitado'):
            parametros_nova['tamanho'] = dados_sessao['tamanho_solicitado']
        nova_url = url_for('edital.estudar_edital', **parametros_nova)
        resumo = {
            'tamanho': total,
            'papeis': _contar_papeis(itens),
            'foco': dados_sessao.get('foco'),
            'foco_vazio': dados_sessao.get('foco_vazio', False),
            'revisao_forcada': dados_sessao.get('revisao_forcada', False),
            'tamanho_solicitado': dados_sessao.get('tamanho_solicitado'),
        }
        edital_info = {
            'id_edital': id_edital,
            'titulo': edital_atual.get('titulo')
            or dados_sessao.get('titulo')
            or 'Edital',
        }

        return render_template(
            'editais/estudar.html',
            id_edital=id_edital,
            edital=edital_info,
            sessao=resumo,
            posicao=posicao,
            total=total,
            questao=questao,
            alternativas=alternativas,
            papel=papel_atual,
            proxima_url=proxima_url,
            nova_url=nova_url,
            concluida=total > 0 and posicao >= total,
            sem_questoes=total == 0,
        )

    except edital_service.EditalNaoEncontrado as exc:
        flash(str(exc), "warning")
        return redirect('/aluno/editais')
    except MigracaoEditalPendente as exc:
        flash(str(exc), "warning")
        return redirect('/aluno/editais')
    except Exception as e:
        import traceback
        print(f"❌ Erro na Rota Estudar Edital: {e}")
        print(f"❌ Traceback completo:\n{traceback.format_exc()}")
        flash("Erro ao carregar a sessão de estudo.", "danger")
        return redirect('/aluno/editais')


@edital_bp.route('/aluno/editais/responder', methods=['POST'])
@limiter.exempt
@aluno_required
def responder_edital():
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        return _erro_json(
            "Envie a resposta no formato JSON.", 400
        )

    posicao_enviada = None
    if dados.get('posicao') not in (None, ''):
        try:
            posicao_enviada = int(dados.get('posicao'))
        except (TypeError, ValueError):
            return _erro_json("Posição da questão inválida.", 400)
        if posicao_enviada < 0:
            return _erro_json("Posição da questão inválida.", 400)

        try:
            edital_service.validar_posse_edital(
                dados.get('id_edital'), current_user.id
            )
        except edital_service.DadosEditalInvalidos as exc:
            return _erro_json(str(exc), 400)
        except edital_service.EditalNaoEncontrado as exc:
            return _erro_json(str(exc), 403)

        try:
            edital_sessao = int(dados.get('id_edital'))
            questao_sessao = int(dados.get('id_questao'))
        except (TypeError, ValueError):
            edital_sessao = 0
            questao_sessao = 0

        if edital_sessao > 0 and questao_sessao > 0:
            sessao_estudo = _carregar_sessao_estudo(edital_sessao)
            if sessao_estudo:
                itens_sessao = sessao_estudo['itens']
                if (
                    posicao_enviada >= len(itens_sessao)
                    or itens_sessao[posicao_enviada][0] != questao_sessao
                ):
                    return _erro_json(
                        "A posição não corresponde à questão desta sessão.",
                        409,
                    )

    try:
        resultado = edital_service.responder_questao(
            dados.get('id_edital'),
            current_user.id,
            dados.get('id_questao'),
            letra=dados.get('alternativa'),
            id_alternativa=dados.get('id_alternativa'),
            request_id=dados.get('request_id'),
            tempo_resposta_ms=dados.get('tempo_resposta_ms'),
        )
    except edital_service.DadosEditalInvalidos as exc:
        return _erro_json(str(exc), 400)
    except edital_service.EditalNaoEncontrado as exc:
        return _erro_json(str(exc), 403)
    except edital_service.QuestaoNaoEncontrada as exc:
        return _erro_json(str(exc), 404)
    except MigracaoEditalPendente as exc:
        return _erro_json(str(exc), 503, "migracao_pendente")
    except ErroRespostaEdital as exc:
        print(f"❌ RPC de resposta do edital falhou: {exc}")
        return _erro_json(
            "Não foi possível registrar a resposta no banco.", 502
        )
    except Exception as e:
        print(f"❌ Erro ao responder ciclo: {e}")
        return _erro_json(
            "Erro interno ao processar resposta.", 500
        )

    proxima_url = None
    sessao_concluida = False
    try:
        id_edital = int(dados.get('id_edital'))
        id_questao = int(resultado.get('id_questao') or dados.get('id_questao'))
    except (TypeError, ValueError):
        id_edital = 0
        id_questao = 0

    if id_edital > 0 and id_questao > 0:
        sessao_estudo = _carregar_sessao_estudo(id_edital)
        if sessao_estudo:
            itens = sessao_estudo['itens']
            if (
                posicao_enviada is not None
                and posicao_enviada < len(itens)
                and itens[posicao_enviada][0] == id_questao
            ):
                indice = posicao_enviada
            else:
                indice = next(
                    (
                        posicao
                        for posicao, (questao, _) in enumerate(itens)
                        if questao == id_questao
                    ),
                    None,
                )
            if indice is not None:
                proxima = indice + 1
                proxima = min(proxima, len(itens))
                proxima_url = _url_estudo(id_edital, proxima)
                sessao_concluida = proxima >= len(itens)
                sessao_estudo['posicao'] = proxima
                session[_chave_sessao_estudo(id_edital)] = sessao_estudo

    corpo = {"sucesso": True, **resultado}
    corpo["proxima_url"] = proxima_url
    corpo["sessao_concluida"] = sessao_concluida
    return jsonify(corpo)


@edital_bp.route('/aluno/editais/pular/<int:id_edital>', methods=['POST'])
@limiter.exempt
@aluno_required
def pular_topico_edital(id_edital):
    try:
        res_ownership = safe_execute(
            supabase.table('editais_ciclo').select('id_edital')
            .eq('id_edital', id_edital).eq('id_usuario', current_user.id).single()
        )
        if not res_ownership.data:
            flash("Edital não encontrado ou sem permissão de acesso.", "warning")
            return redirect('/aluno/editais')

        success = _avancar_ciclo_edital(id_edital, marcar_concluido=True)[0]

        if success:
            flash("Tópico pulado! O sistema avançou para o próximo assunto do seu Edital.", "info")
        else:
            flash("Erro ao tentar pular o assunto.", "danger")

        return redirect(f'/aluno/editais/estudar/{id_edital}')

    except Exception as e:
        print(f"Erro ao pular tópico: {e}")
        flash("Erro ao tentar pular o assunto.", "danger")
        return redirect(f'/aluno/editais/estudar/{id_edital}')


@edital_bp.route('/aluno/editais/dashboard/<int:id_edital>')
@limiter.exempt
@aluno_required
def dashboard_edital(id_edital):
    try:
        dados = edital_service.obter_dashboard(id_edital, current_user.id)
    except edital_service.EditalNaoEncontrado as exc:
        flash(str(exc), "warning")
        return redirect('/aluno/editais')
    except MigracaoEditalPendente as exc:
        flash(str(exc), "warning")
        return redirect('/aluno/editais')
    except Exception as e:
        print(f"❌ Erro ao carregar dashboard do edital: {e}")
        flash("Erro ao carregar o relatório de desempenho.", "danger")
        return redirect('/aluno/editais')

    return render_template('editais/dashboard.html', **dados)


@edital_bp.route('/aluno/editais/excluir/<id_edital>', methods=['POST'])
@limiter.exempt
@aluno_required
def excluir_edital(id_edital):
    try:
        query_del = supabase.table("editais_ciclo").delete().eq("id_edital", int(id_edital)).eq("id_usuario", current_user.id)
        res = safe_execute(query_del)

        if res.data:
            flash("Edital e todo o seu progresso foram excluídos com sucesso!", "success")
        else:
            flash("Você não tem permissão para excluir este edital ou ele já não existe.", "warning")

    except Exception as e:
        print(f"❌ Erro ao excluir edital {id_edital}: {e}")
        flash("Erro de conexão ao tentar excluir o edital.", "danger")

    return redirect('/aluno/editais')
