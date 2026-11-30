"""Conexão com o MongoDB, nomes de coleções e criação (idempotente) de índices."""

from __future__ import annotations

import os
from functools import lru_cache

from pymongo import ASCENDING, MongoClient
from pymongo.database import Database

MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.environ.get("MONGO_DB", "lavagem")

CONTAS = "contas"
TRANSACOES = "transacoes"
GABARITO = "gabarito"

# Índices das transações. Os de origem/destino são os que o $graphLookup usa a cada salto.
INDICES_TRANSACOES: list[tuple[str, list[tuple[str, int]]]] = [
    ("origem_1_data_1", [("origem", ASCENDING), ("data", ASCENDING)]),
    ("destino_1_data_1", [("destino", ASCENDING), ("data", ASCENDING)]),
    ("data_1", [("data", ASCENDING)]),
    ("valor_centavos_1", [("valor_centavos", ASCENDING)]),
]


@lru_cache(maxsize=1)
def cliente() -> MongoClient:
    # tz_aware=True: as datas voltam como datetime UTC, e não como datetime "ingênuo".
    return MongoClient(MONGO_URI, tz_aware=True, serverSelectionTimeoutMS=3000)


_banco_atual: Database | None = None


def banco() -> Database:
    """Banco em uso. Os testes trocam para `lavagem_test` com `usar_banco`."""
    global _banco_atual
    if _banco_atual is None:
        _banco_atual = cliente()[MONGO_DB]
    return _banco_atual


def usar_banco(nome: str) -> Database:
    global _banco_atual
    _banco_atual = cliente()[nome]
    return _banco_atual


def criar_indices(db: Database | None = None) -> None:
    """Cria os índices se ainda não existirem (create_index é idempotente)."""
    db = db if db is not None else banco()
    for nome, chaves in INDICES_TRANSACOES:
        db[TRANSACOES].create_index(chaves, name=nome)
    # `contas` usa apenas o índice padrão de `_id`.
