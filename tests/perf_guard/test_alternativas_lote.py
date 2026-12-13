from __future__ import annotations

import copy
import unittest
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import patch

from app import app
import rotas.questao as questao_module


class BancoFake:
    def __init__(self, questoes, alternativas):
        self.dados = {
            "filtros_salvos": [],
            "materias": [],
            "bancas": [],
            "orgaos": [],
            "niveis_escolaridade": [],
            "cargos": [],
            "historico_respostas": [],
            "view_questoes_completa": questoes,
            "view_comentarios_publicos": [],
            "view_taxa_acerto_questoes": [],
            "alternativas_questao": alternativas,
        }

    def table(self, nome):
        return QueryFake(self, nome)


class QueryFake:
    def __init__(self, banco, tabela):
        self.banco = banco
        self.tabela = tabela
        self.filtros_eq = []
        self.filtros_in = []
        self.ordenacao = None
        self.intervalo = None

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, coluna, valor):
        self.filtros_eq.append((coluna, valor))
        return self

    def in_(self, coluna, valores):
        self.filtros_in.append((coluna, valores))
        return self

    def order(self, coluna, **_kwargs):
        self.ordenacao = coluna
        return self

    def range(self, inicio, fim):
        self.intervalo = (inicio, fim)
        return self

    def limit(self, *_args):
        return self

    def is_(self, *_args):
        return self

    def execute(self):
        dados = copy.deepcopy(self.banco.dados[self.tabela])
        for coluna, valor in self.filtros_eq:
            dados = [linha for linha in dados if linha.get(coluna) == valor]
        for coluna, valores in self.filtros_in:
            valores = set(valores)
            dados = [linha for linha in dados if linha.get(coluna) in valores]
        if self.ordenacao == "letra":
            dados.sort(key=lambda linha: linha["letra"])
        total = len(dados) if self.tabela == "view_questoes_completa" else None
        if self.intervalo:
            inicio, fim = self.intervalo
            dados = dados[inicio:fim + 1]
        return SimpleNamespace(data=dados, count=total)


def executar_rota(banco) -> dict[str, Any]:
    usuario = SimpleNamespace(is_authenticated=True, role="aluno", id=123)
    with (
        app.test_request_context("/aluno/questoes"),
        patch.object(questao_module, "supabase", banco),
        patch.object(questao_module, "current_user", usuario),
        patch.object(
            questao_module,
            "render_template",
            new=lambda _template, **contexto: contexto,
        ),
    ):
        return cast(dict[str, Any], questao_module.resolver_questoes())


class TestAlternativasEmLoteEquivalencia(unittest.TestCase):
    def setUp(self):
        self.questoes = [
            {"id_questao": indice, "status": "publicada"}
            for indice in range(1, 11)
        ]
        self.alternativas = [
            {
                "id_alternativa": questao * 10 + indice,
                "id_questao": questao,
                "letra": letra,
                "texto_alternativa": f"Q{questao} {letra}",
                "is_correct": letra == "A",
            }
            for questao in range(1, 11)
            for indice, letra in enumerate(("C", "A", "B"))
            if questao != 4 or letra != "C"
        ]

    def test_preserva_conteudo_e_ordem_das_alternativas(self):
        contexto = executar_rota(BancoFake(self.questoes, self.alternativas))
        self.assertEqual(len(contexto["questoes"]), 10)
        for questao in contexto["questoes"]:
            id_questao = questao["id_questao"]
            alternativas = questao["alternativas_questao"]
            self.assertEqual(
                [alternativa["letra"] for alternativa in alternativas],
                ["A", "B"] if id_questao == 4 else ["A", "B", "C"],
            )
            for alternativa in alternativas:
                self.assertEqual(alternativa["id_questao"], id_questao)

    def test_pagina_sem_questoes_retorna_lista_vazia(self):
        with app.test_request_context("/aluno/questoes?page=2"):
            usuario = SimpleNamespace(is_authenticated=True, role="aluno", id=123)
            with (
                patch.object(questao_module, "supabase", BancoFake([], [])),
                patch.object(questao_module, "current_user", usuario),
                patch.object(
                    questao_module,
                    "render_template",
                    new=lambda _template, **contexto: contexto,
                ),
            ):
                contexto = cast(
                    dict[str, Any],
                    questao_module.resolver_questoes(),
                )
        self.assertEqual(contexto["questoes"], [])


if __name__ == "__main__":
    unittest.main()
