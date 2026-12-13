from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone, tzinfo
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import MagicMock, patch

from app import app
import rotas.aluno as aluno_module


FUSO_BR = timezone(timedelta(hours=-3))
AGORA_BR = datetime(2026, 6, 15, 9, 0, tzinfo=FUSO_BR)
AGORA_UTC = AGORA_BR.astimezone(timezone.utc)


class DateTimeCongelado(datetime):
    @classmethod
    def now(cls, tz: tzinfo | None = None) -> "DateTimeCongelado":
        if tz is None:
            return cls(2026, 6, 15, 9, 0)
        return cast("DateTimeCongelado", AGORA_UTC.astimezone(tz))


def registro(dias_atras, hora=12, correto=True):
    data = (AGORA_BR - timedelta(days=dias_atras)).replace(hour=hora)
    return {
        "criado_em": data.astimezone(timezone.utc).isoformat(),
        "is_correct": correto,
    }


def metricas_oraculo(historico, total_resolvidas, acertos):
    hoje_br = AGORA_BR.date()
    ontem_br = hoje_br - timedelta(days=1)
    datas_unicas_br = set()
    for item in historico:
        dt_utc = datetime.fromisoformat(item["criado_em"].replace("Z", "+00:00"))
        datas_unicas_br.add(dt_utc.astimezone(FUSO_BR).date())
    datas_ordenadas = sorted(list(datas_unicas_br), reverse=True)

    streak_count = 0
    if datas_ordenadas and datas_ordenadas[0] in (hoje_br, ontem_br):
        streak_count = 1
        for indice in range(len(datas_ordenadas) - 1):
            if (datas_ordenadas[indice] - datas_ordenadas[indice + 1]).days == 1:
                streak_count += 1
            else:
                break

    dados_grafico = {}
    for indice in range(29, -1, -1):
        dia = (AGORA_BR - timedelta(days=indice)).strftime("%d/%m")
        dados_grafico[dia] = {"acertos": 0, "erros": 0}

    hoje_resolvidas = 0
    semana_atual_count = 0
    semana_anterior_count = 0
    sete_dias_atras = hoje_br - timedelta(days=7)
    quatorze_dias_atras = hoje_br - timedelta(days=14)

    for item in historico:
        data_iso = item.get("criado_em")
        if data_iso:
            dt_utc = datetime.fromisoformat(data_iso.replace("Z", "+00:00"))
            dt_br = dt_utc.astimezone(FUSO_BR)
            dia_formatado = dt_br.strftime("%d/%m")
            if dia_formatado in dados_grafico:
                if item.get("is_correct") is True:
                    dados_grafico[dia_formatado]["acertos"] += 1
                elif item.get("is_correct") is False:
                    dados_grafico[dia_formatado]["erros"] += 1

        dt_utc = datetime.fromisoformat(item["criado_em"].replace("Z", "+00:00"))
        dt_br = dt_utc.astimezone(FUSO_BR).date()
        if dt_br == hoje_br:
            hoje_resolvidas += 1
        if dt_br > sete_dias_atras:
            semana_atual_count += 1
        elif quatorze_dias_atras < dt_br <= sete_dias_atras:
            semana_anterior_count += 1

    taxa_acerto = round((acertos / total_resolvidas) * 100) if total_resolvidas else 0
    if semana_anterior_count > 0:
        evolucao = round(
            ((semana_atual_count - semana_anterior_count) / semana_anterior_count) * 100
        )
    else:
        evolucao = semana_atual_count * 100 if semana_atual_count > 0 else 0

    if taxa_acerto >= 80:
        performance = "Alto Desempenho"
    elif taxa_acerto >= 60:
        performance = "Bom Desempenho"
    elif taxa_acerto >= 40:
        performance = "Desempenho Regular"
    else:
        performance = "Precisa de Foco"

    return {
        "total_resolvidas": total_resolvidas,
        "taxa_acerto": taxa_acerto,
        "labels_grafico": list(dados_grafico.keys()),
        "dados_acertos": [dia["acertos"] for dia in dados_grafico.values()],
        "dados_erros": [dia["erros"] for dia in dados_grafico.values()],
        "streak_count": streak_count,
        "hoje_resolvidas": hoje_resolvidas,
        "evolucao_percentual": evolucao,
        "performance_nivel": performance,
    }


def executar_painel(historico, total, acertos):
    usuario = SimpleNamespace(is_authenticated=True, role="aluno", id=99988)
    respostas = [
        SimpleNamespace(count=total),
        SimpleNamespace(count=acertos),
        SimpleNamespace(data=historico),
    ]
    with (
        app.test_request_context("/aluno/painel"),
        patch.object(aluno_module, "supabase", MagicMock()),
        patch.object(aluno_module, "safe_execute", side_effect=respostas),
        patch.object(aluno_module, "current_user", usuario),
        patch.object(aluno_module, "datetime", DateTimeCongelado),
        patch("utils.current_user", usuario),
        patch.object(
            aluno_module,
            "render_template",
            new=lambda _template, **contexto: contexto,
        ),
    ):
        return cast(dict[str, Any], aluno_module.area_do_aluno())


class TestPainelMetricasEquivalencia(unittest.TestCase):
    def assert_equivalente(self, historico, total, acertos):
        esperado = metricas_oraculo(historico, total, acertos)
        obtido = executar_painel(historico, total, acertos)
        for chave, valor in esperado.items():
            with self.subTest(chave=chave):
                self.assertEqual(obtido[chave], valor)

    def test_historico_vazio(self):
        self.assert_equivalente([], 0, 0)

    def test_limites_de_semana_grafico_e_streak(self):
        historico = [
            registro(0, correto=True),
            registro(0, hora=13, correto=False),
            registro(1, correto=True),
            registro(2, correto=False),
            registro(4, correto=True),
            registro(6, correto=False),
            registro(7, correto=True),
            registro(8, correto=False),
            registro(14, correto=True),
            registro(29, correto=False),
            registro(30, correto=True),
            registro(45, correto=False),
        ]
        self.assert_equivalente(historico, len(historico), 6)

    def test_lacuna_duplicados_e_falha_de_data(self):
        historico = [
            registro(0),
            registro(0, hora=13),
            registro(1),
            registro(3),
            registro(4),
        ]
        self.assert_equivalente(historico, 5, 5)

        contexto = executar_painel([{}], 1, 0)
        self.assertEqual(contexto["total_resolvidas"], 0)
        self.assertEqual(contexto["labels_grafico"], [])
        self.assertEqual(contexto["streak_count"], 0)


if __name__ == "__main__":
    unittest.main()
