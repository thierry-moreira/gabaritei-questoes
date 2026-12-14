"""Parâmetros do motor adaptativo do Edital em Questões v2.

Todos os números ficam centralizados aqui para que o serviço, os testes e uma
eventual tela de configuração usem a mesma fonte. As funções puras aceitam
parâmetros opcionais para sobrescrever estes defaults em testes.
"""

# ---------------------------------------------------------------------------
# Sessão mista (entrega questão a questão)
# ---------------------------------------------------------------------------
PROPORCAO_PRIORIDADE = 0.60
PROPORCAO_REVISAO = 0.20
PROPORCAO_COBERTURA = 0.20

TAMANHO_SESSAO_PADRAO = 20
TAMANHO_SESSAO_MINIMO = 1
TAMANHO_SESSAO_MAXIMO = 100

# Mesmo teto da RPC fn_edital_pool.
LIMITE_POOL_POR_PAPEL = 200

# ---------------------------------------------------------------------------
# Revisão espaçada
# ---------------------------------------------------------------------------
INTERVALO_REVISAO_ERRO_DIAS = 3
INTERVALO_RETENCAO_ACERTO_DIAS = 7

# ---------------------------------------------------------------------------
# Incidência, pesos e prioridade
# ---------------------------------------------------------------------------
LAPLACE_ALFA = 1.0
IMPORTANCIA_MAXIMA = 100.0
BANCA_ALVO_MULTIPLICADOR = 2.0

LIMIAR_PRIORIDADE_ALTA = 80.0
LIMIAR_PRIORIDADE_MEDIA = 50.0

# ---------------------------------------------------------------------------
# Meta dinâmica por tópico
# ---------------------------------------------------------------------------
META_BASE = 10
META_FATOR_DESEMPENHO = 0.25
META_MINIMA = 5
META_MAXIMA = 30
META_TOPICO_NOVO = 20

# ---------------------------------------------------------------------------
# Domínio e cobertura
# ---------------------------------------------------------------------------
LIMIAR_DOMINIO = 0.80
MINIMO_RESOLVIDAS_DOMINIO = 10
COBERTURA_MINIMA_DOMINIO = 80.0

# ---------------------------------------------------------------------------
# Cotas do ciclo por matéria
# ---------------------------------------------------------------------------
TAMANHO_CICLO_PADRAO = 40
COTA_MINIMA_POR_MATERIA = 1
FATOR_DESEMPENHO_COTA = 0.50
FATOR_COBERTURA_COTA = 0.50
