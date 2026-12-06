"""Fixture com um mini-grafo escrito à mão no banco `lavagem_test` (MongoDB real).

Contas A..J. Transações (valores em reais; datas em jan/2026, UTC):

  Cadeia      A -> B -> C -> D            (R$ 1.000, 900, 800)        dias 1-2
  Ciclo       E -> F -> G -> E            (R$ 100.000, 97.000, 94.000) dia 10, 10h/14h/20h
  Laço lento  H -> I (dia 12) e I -> H (dia 16): ciclo de 96 h, fora da janela padrão de 72 h
  Fracion.    J -> A,B,C,D,E,F,G,H,I      9 x R$ 9.500 no dia 15
  Ponte       A,B,C -> D (R$ 60.000 cada) e D -> E,F,G (R$ 57.000 cada) no dia 20

Totais: 10 contas, 23 transações.
"""

from __future__ import annotations

import copy
from datetime import UTC, datetime

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from app import db

BANCO_TESTE = "lavagem_test"


def d(dia: int, hora: int = 12, minuto: int = 0) -> datetime:
    return datetime(2026, 1, dia, hora, minuto, tzinfo=UTC)


def _tx(origem: str, destino: str, reais: int, data: datetime, canal: str = "PIX") -> dict:
    return {
        "_id": ObjectId(),
        "origem": origem,
        "destino": destino,
        "valor_centavos": reais * 100,
        "data": data,
        "canal": canal,
    }


CONTAS = [
    {
        "_id": c,
        "titular": f"Titular {c}",
        "tipo": "PJ" if c in "DJ" else "PF",
        "pais": "BR",
        "aberta_em": datetime(2020, 1, 1, tzinfo=UTC),
        "saldo_centavos": 10_000_000,  # R$ 100 mil
        "status": "ativa",
        "notas": [],
    }
    for c in "ABCDEFGHIJ"
]

TRANSACOES = [
    # cadeia
    _tx("A", "B", 1_000, d(1, 9)),
    _tx("B", "C", 900, d(1, 15)),
    _tx("C", "D", 800, d(2, 10)),
    # ciclo válido E -> F -> G -> E
    _tx("E", "F", 100_000, d(10, 10), "TED"),
    _tx("F", "G", 97_000, d(10, 14), "TED"),
    _tx("G", "E", 94_000, d(10, 20), "TED"),
    # laço lento: só é ciclo com janela >= 96 h
    _tx("H", "I", 80_000, d(12)),
    _tx("I", "H", 79_000, d(16)),
    # fracionamento: 9 x R$ 9.500 no mesmo dia
    *[_tx("J", c, 9_500, d(15, 8 + i), "DINHEIRO") for i, c in enumerate("ABCDEFGHI")],
    # ponte D
    _tx("A", "D", 60_000, d(20, 8)),
    _tx("B", "D", 60_000, d(20, 9)),
    _tx("C", "D", 60_000, d(20, 10)),
]
TRANSACOES += [_tx("D", c, 57_000, d(20, 15 + i)) for i, c in enumerate("EFG")]

assert len(CONTAS) == 10 and len(TRANSACOES) == 23


@pytest.fixture(scope="session")
def banco():
    b = db.usar_banco(BANCO_TESTE)
    b.client.drop_database(BANCO_TESTE)
    db.preparar_banco(b)
    b[db.CONTAS].insert_many(copy.deepcopy(CONTAS))
    b[db.TRANSACOES].insert_many(copy.deepcopy(TRANSACOES))
    yield b
    b.client.drop_database(BANCO_TESTE)
    db.usar_banco(db.MONGO_DB)


@pytest.fixture
def banco_mutavel(banco):
    """Banco para testes que escrevem: ao final, restaura as 10 contas e 23 transações."""
    yield banco
    for nome in (db.CONTAS, db.TRANSACOES, db.CASOS):
        banco[nome].delete_many({})
    banco[db.CONTAS].insert_many(copy.deepcopy(CONTAS))
    banco[db.TRANSACOES].insert_many(copy.deepcopy(TRANSACOES))


@pytest.fixture(scope="session")
def cliente(banco):
    from app.main import app

    with TestClient(app) as c:
        yield c
