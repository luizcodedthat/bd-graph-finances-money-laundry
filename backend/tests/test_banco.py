"""Validação de esquema, índices e suporte a transações do banco."""

from datetime import UTC, datetime

import pytest
from bson import ObjectId
from pymongo.errors import NotPrimaryError, WriteError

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


# Respostas reais do comando `hello` (MongoDB 7), reduzidas aos campos que importam.
HELLO_STANDALONE = {"isWritablePrimary": True, "maxWireVersion": 21}
HELLO_RS = {"isWritablePrimary": True, "setName": "rs0", "hosts": ["localhost:27017"]}
HELLO_RS_NAO_INICIADO = {
    "isWritablePrimary": False,
    "secondary": False,
    "isreplicaset": True,
    "info": "Does not have a valid replica set config",
}
HELLO_MONGOS = {"isWritablePrimary": True, "msg": "isdbgrid"}


@pytest.mark.parametrize(
    ("hello", "modo"),
    [
        (HELLO_STANDALONE, db.STANDALONE),
        (HELLO_RS, db.REPLICA_SET),
        (HELLO_RS_NAO_INICIADO, db.REPLICA_SET_NAO_INICIADO),
        (HELLO_MONGOS, db.SHARDED),
    ],
)
def test_modo_do_hello(hello, modo):
    assert db.modo_do_hello(hello) == modo


def test_modo_do_servidor_e_coerente_com_transacoes(banco):
    """Vale para os dois jeitos de rodar: mongod local (standalone ou replica set) e Docker."""
    modo = db.modo_servidor(banco)
    assert modo in {db.STANDALONE, db.REPLICA_SET, db.SHARDED}
    assert db.suporta_transacoes(banco) is (modo in db.MODOS_COM_TRANSACAO)


@pytest.mark.parametrize(
    ("opcoes", "nome"),
    [
        ({"parsed": {"replication": {"replSet": "rs0"}}}, "rs0"),  # --replSet na linha de comando
        ({"parsed": {"replication": {"replSetName": "local"}}}, "local"),  # mongod.cfg
        ({"parsed": {"net": {"port": 27017}}}, None),
    ],
)
def test_nome_do_replica_set(opcoes, nome):
    assert db.nome_do_replica_set(opcoes) == nome


@pytest.mark.parametrize(
    ("opcoes", "porta"),
    [({"parsed": {"net": {"port": 27018}}}, 27018), ({"parsed": {"net": {"bindIp": "*"}}}, 27017)],
)
def test_porta_do_servidor(opcoes, porta):
    assert db.porta_do_servidor(opcoes) == porta


def test_iniciar_replica_set_nao_mexe_em_servidor_pronto(banco):
    antes = db.modo_servidor(banco)
    assert db.iniciar_replica_set(banco.client) == antes
    assert db.modo_servidor(banco) == antes


def test_saude_informa_o_modo(banco, cliente):
    corpo = cliente.get("/api/saude").json()
    assert corpo["ok"] is True
    assert corpo["modo"] == db.modo_servidor(banco)
    assert corpo["transacoes_atomicas"] is db.suporta_transacoes(banco)


def test_saude_com_replica_set_nao_iniciado(cliente, monkeypatch):
    monkeypatch.setattr(db, "modo_servidor", lambda _b=None: db.REPLICA_SET_NAO_INICIADO)
    corpo = cliente.get("/api/saude").json()
    assert corpo["ok"] is False and corpo["modo"] == db.REPLICA_SET_NAO_INICIADO
    assert "iniciar_replica_set.py" in corpo["erro"]


def test_escrita_recusada_por_replica_set_nao_iniciado_vira_503(cliente, monkeypatch):
    def recusa(*_a, **_k):
        raise NotPrimaryError("not primary")

    monkeypatch.setattr(db, "banco", recusa)
    r = cliente.get("/api/contas", params={"q": "A"})
    assert r.status_code == 503
    assert "iniciar_replica_set.py" in r.json()["detail"]
