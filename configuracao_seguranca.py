"""Validação de configurações sensíveis, independente da inicialização do Flask."""

from __future__ import annotations


SECRET_KEY_MIN_BYTES = 32
_SECRET_KEYS_PLACEHOLDERS = frozenset({
    "sua_chave_secreta_flask_aqui",
    "flask_secret_key",
    "flask-secret-key",
    "secret",
    "secret-key",
    "supersecret",
    "changeme",
    "change-me",
    "password",
    "senha",
})


def normalizar_secret_key(valor: object) -> str:
    """Retorna a chave sem espaços externos ou rejeita configurações fracas.

    O tamanho mínimo representa 32 bytes. A checagem de variedade de caracteres
    e de padrões repetidos rejeita defaults óbvios; ela não substitui a geração
    criptograficamente segura documentada no `.env.example`.
    """
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError("FLASK_SECRET_KEY não configurada.")

    chave = valor.strip()
    if chave.casefold() in _SECRET_KEYS_PLACEHOLDERS:
        raise ValueError("FLASK_SECRET_KEY usa um placeholder público conhecido.")
    if len(chave.encode("utf-8")) < SECRET_KEY_MIN_BYTES:
        raise ValueError("FLASK_SECRET_KEY deve conter pelo menos 32 bytes aleatórios.")
    if len(set(chave)) < 8:
        raise ValueError("FLASK_SECRET_KEY possui entropia insuficiente.")

    # Rejeita cadeias formadas pela repetição de um bloco curto, como
    # '12345678' repetido até atingir o tamanho mínimo.
    for tamanho in range(1, min(16, len(chave) // 2) + 1):
        if len(chave) % tamanho == 0 and chave == chave[:tamanho] * (len(chave) // tamanho):
            raise ValueError("FLASK_SECRET_KEY não pode ser formada por um padrão repetido.")

    return chave
