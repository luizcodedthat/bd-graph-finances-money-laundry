"""Validação de esquema, índices e suporte a transações do banco."""

from datetime import UTC, datetime

import pytest
from bson import ObjectId
from pymongo.errors import WriteError

from app import db


def _tx(**mudancas) -> dict:
    t = {
        "origem": "A",
        "destino": "B",
        "valor_centavos": 100,
        "data": datetime(2026, 2, 1, tzinfo=UTC),
        "canal": "PIX",
    }
    return t | mudancas


def _conta(**mudancas) -> dict:
    c = {
        "_id": "Z",
        "titular": "Titular Z",
        "tipo": "PF",
        "pais": "BR",
        "aberta_em": datetime(2020, 1, 1, tzinfo=UTC),
        "saldo_centavos": 0,
        "status": "ativa",
    }
    return c | mudancas


@pytest.mark.parametrize(
    "mudancas",
    [
        {"destino": "A"},  # autotransferência
        {"valor_centavos": 0},
        {"canal": "CHEQUE"},
    ],
)
def test_transacao_invalida_e_rejeitada(banco_mutavel, mudancas):
    with pytest.raises(WriteError) as erro:
        banco_mutavel[db.TRANSACOES].insert_one(_tx(**mudancas))
    assert erro.value.code == 121


@pytest.mark.parametrize("mudancas", [{"tipo": "XX"}, {"saldo_centavos": -1}])
def test_conta_invalida_e_rejeitada(banco_mutavel, mudancas):
    with pytest.raises(WriteError) as erro:
        banco_mutavel[db.CONTAS].insert_one(_conta(**mudancas))
    assert erro.value.code == 121


def test_transacao_valida_e_aceita(banco_mutavel):
    r = banco_mutavel[db.TRANSACOES].insert_one(_tx())
    assert isinstance(r.inserted_id, ObjectId)


def test_preparar_banco_e_idempotente(banco_mutavel):
    db.preparar_banco(banco_mutavel)
    db.preparar_banco(banco_mutavel)


def test_indices_novos(banco):
    assert "titular_text" in banco[db.CONTAS].index_information()
    assert "status_1_criado_em_-1" in banco[db.CASOS].index_information()


def test_suporta_transacoes(banco):
    assert db.suporta_transacoes(banco), (
        "Suba o Mongo com `docker compose up -d`, que roda em replica set."
    )
