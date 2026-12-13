from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone, tzinfo
from types import SimpleNamespace
from typing import cast
from unittest.mock import patch

import utils


AGORA_UTC = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)


class DateTimeCongelado(datetime):
    @classmethod
    def now(cls, tz: tzinfo | None = None) -> "DateTimeCongelado":
        if tz is None:
            return cls(2026, 1, 15, 12, 0)
        return cast("DateTimeCongelado", AGORA_UTC.astimezone(tz))


class QueryFake:
    def __init__(self, registros):
        self.registros = registros

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, *_args, **_kwargs):
        return self

    def order(self, *_args, **_kwargs):
        return self

    def execute(self):
        return SimpleNamespace(data=self.registros)


class SupabaseFake:
    def __init__(self, registros):
        self.registros = registros

    def table(self, nome):
        assert nome == "historico_respostas"
        return QueryFake(self.registros)


def ofensiva_oraculo(registros):
    """Cópia do algoritmo original usada como golden master."""
    datas_resolvidas = []
    for registro in registros:
        try:
            data_str = registro["criado_em"][:19].replace("T", " ")
            dt_utc = datetime.strptime(data_str, "%Y-%m-%d %H:%M:%S")
            dt_brasilia = dt_utc - timedelta(hours=3)
            datas_resolvidas.append(dt_brasilia.date())
        except Exception:
            continue

    datas_resolvidas = sorted(list(set(datas_resolvidas)), reverse=True)
    hoje_brasilia = (AGORA_UTC - timedelta(hours=3)).date()
    ofensiva = 0
    data_esperada = hoje_brasilia

    for data in datas_resolvidas:
        if data == data_esperada:
            ofensiva += 1
            data_esperada -= timedelta(days=1)
        elif data > data_esperada:
            continue
        else:
            if ofensiva == 0 and data == hoje_brasilia - timedelta(days=1):
                ofensiva = 1
                data_esperada = data - timedelta(days=1)
                continue
            break
    return ofensiva


def registro(dia, hora=12):
    return {"criado_em": f"{dia}T{hora:02d}:00:00Z"}


class TestOfensivaEquivalencia(unittest.TestCase):
    def assert_equivalente(self, registros):
        esperado = ofensiva_oraculo(registros)
        with (
            patch.object(utils, "supabase", SupabaseFake(registros)),
            patch.object(utils, "datetime", DateTimeCongelado),
        ):
            obtido = utils.calcular_ofensiva_usuario(123)
        self.assertEqual(obtido, esperado)

    def test_sequencias_lacunas_duplicados_e_datas_futuras(self):
        cenarios = {
            "vazio": [],
            "hoje": [registro("2026-01-15")],
            "hoje_e_ontem": [
                registro("2026-01-15"),
                registro("2026-01-15", 13),
                registro("2026-01-14"),
            ],
            "somente_ontem": [registro("2026-01-14")],
            "lacuna": [
                registro("2026-01-15"),
                registro("2026-01-14"),
                registro("2026-01-12"),
            ],
            "antigo": [registro("2026-01-10")],
            "futuro_e_hoje": [
                registro("2026-01-20"),
                registro("2026-01-15"),
                registro("2026-01-14"),
            ],
            "virada_fuso": [
                registro("2026-01-15", 1),
                registro("2026-01-14", 2),
            ],
        }
        for nome, registros in cenarios.items():
            with self.subTest(nome=nome):
                self.assert_equivalente(registros)

    def test_formatos_antigos_e_entradas_invalidas(self):
        registros = [
            {"criado_em": "2026-1-15T03:00:00Z"},
            {"criado_em": "2026-01-5T03:00:00Z"},
            {"criado_em": "2026-01-15T3:00:00Z"},
            {"criado_em": "15/01/2026 03:00:00"},
            {"criado_em": None},
            {"criado_em": 123},
            {},
            registro("2026-01-14"),
        ]
        self.assert_equivalente(registros)

    def test_volume_com_duplicados(self):
        registros = []
        for dia in range(15, 0, -1):
            for hora in range(100):
                registros.append(registro(f"2026-01-{dia:02d}", hora % 24))
        registros.append(registro("2025-12-30"))
        self.assert_equivalente(registros)

    def test_falha_da_consulta_retorna_zero(self):
        class QueryComErro(QueryFake):
            def execute(self):
                raise RuntimeError("falha sintética")

        class SupabaseComErro(SupabaseFake):
            def table(self, nome):
                return QueryComErro([])

        with patch.object(utils, "supabase", SupabaseComErro([])):
            self.assertEqual(utils.calcular_ofensiva_usuario(123), 0)


if __name__ == "__main__":
    unittest.main()
