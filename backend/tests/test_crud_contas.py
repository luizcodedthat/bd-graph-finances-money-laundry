"""CRUD de contas e transações contra o MongoDB real (banco `lavagem_test`)."""

from __future__ import annotations

from bson import ObjectId

from app import db


def _saldo(conta: str) -> int:
    return db.banco()[db.CONTAS].find_one({"_id": conta})["saldo_centavos"]


def _transferir(cliente, origem="A", destino="B", valor=100_000, **extra):
    corpo = {"origem": origem, "destino": destino, "valor_centavos": valor, "canal": "PIX"}
    return cliente.post("/api/transacoes", json={**corpo, **extra})


def test_criar_e_ler_conta(banco_mutavel, cliente):
    r = cliente.post("/api/contas", json={"titular": "Nova Ltda", "tipo": "PJ"})
    assert r.status_code == 201
    criada = r.json()
    assert criada["id"] == "C-0001"
    assert criada["status"] == "ativa" and criada["saldo_centavos"] == 0 and criada["pais"] == "BR"
    lida = cliente.get("/api/contas/C-0001").json()
    assert lida["conta"]["titular"] == "Nova Ltda"
    assert lida["totais"] == {
        "enviado_centavos": 0,
        "recebido_centavos": 0,
        "qtd_enviadas": 0,
        "qtd_recebidas": 0,
    }
    assert lida["extrato"] == []
    assert cliente.post("/api/contas", json={"titular": "Outra", "tipo": "PF"}).json()["id"] == (
        "C-0002"
    )


def test_ler_conta_com_totais_e_extrato(banco_mutavel, cliente):
    r = cliente.get("/api/contas/B")
    assert r.status_code == 200
    corpo = r.json()
    # B recebe A->B 1.000 e J->B 9.500; envia B->C 900 e B->D 60.000
    assert corpo["totais"]["qtd_recebidas"] == 2 and corpo["totais"]["qtd_enviadas"] == 2
    assert corpo["totais"]["recebido_centavos"] == (1_000 + 9_500) * 100
    assert corpo["totais"]["enviado_centavos"] == (900 + 60_000) * 100
    assert len(corpo["extrato"]) == 4
    assert cliente.get("/api/contas/ZZZ").status_code == 404


def test_editar_conta_com_status_e_nota(banco_mutavel, cliente):
    r = cliente.patch("/api/contas/A", json={"status": "em_observacao", "nota": "Revisar fluxo"})
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["status"] == "em_observacao"
    assert corpo["notas"][0]["texto"] == "Revisar fluxo"
    assert corpo["notas"][0]["em"].endswith("Z")
    assert cliente.patch("/api/contas/A", json={}).status_code == 422
    assert cliente.patch("/api/contas/ZZZ", json={"status": "ativa"}).status_code == 404


def test_editar_em_lote(banco_mutavel, cliente):
    r = cliente.patch("/api/contas", json={"contas": ["A", "B", "ZZZ"], "status": "bloqueada"})
    assert r.json() == {"encontradas": 2, "alteradas": 2}
    r = cliente.patch("/api/contas", json={"contas": ["A", "B"], "status": "bloqueada"})
    assert r.json() == {"encontradas": 2, "alteradas": 0}
    assert cliente.patch("/api/contas", json={"contas": [], "status": "ativa"}).status_code == 422


def test_excluir_conta(banco_mutavel, cliente):
    cliente.post("/api/contas", json={"titular": "Descartável", "tipo": "PF"})
    assert cliente.delete("/api/contas/C-0001").status_code == 204
    assert cliente.delete("/api/contas/C-0001").status_code == 404
    r = cliente.delete("/api/contas/A")
    assert r.status_code == 409
    assert "A conta tem 3 transações" in r.json()["detail"]
    assert "chave estrangeira" in r.json()["detail"]


def test_transferencia_move_saldos_e_aparece_no_rastreio(banco_mutavel, cliente):
    r = _transferir(cliente, valor=100_000)
    assert r.status_code == 201
    corpo = r.json()
    # atômica com replica set; sem ele (mongod local padrão), a API usa o caminho de compensação
    assert corpo["atomica"] is db.suporta_transacoes()
    assert corpo["saldos"] == {"A": 10_000_000 - 100_000, "B": 10_000_000 + 100_000}
    assert _saldo("A") == 9_900_000 and _saldo("B") == 10_100_000
    arestas = cliente.get("/api/rastrear", params={"conta": "A", "saltos": 1}).json()["arestas"]
    assert corpo["transacao"]["id"] in {a["id"] for a in arestas}


def test_saldo_insuficiente_nao_altera_nada(banco_mutavel, cliente):
    r = _transferir(cliente, valor=10_000_001)
    assert r.status_code == 409
    assert "Saldo insuficiente" in r.json()["detail"]
    assert _saldo("A") == 10_000_000 and _saldo("B") == 10_000_000
    assert db.banco()[db.TRANSACOES].count_documents({}) == 23


def test_destino_inexistente_desfaz_o_debito(banco_mutavel, cliente):
    r = _transferir(cliente, destino="ZZZ")
    assert r.status_code == 404
    assert "ZZZ" in r.json()["detail"]
    assert _saldo("A") == 10_000_000  # desfeito pelo abort (ou pela compensação, sem replica set)
    assert db.banco()[db.TRANSACOES].count_documents({}) == 23


def test_origem_bloqueada_e_inexistente(banco_mutavel, cliente):
    cliente.patch("/api/contas/A", json={"status": "bloqueada"})
    r = _transferir(cliente)
    assert r.status_code == 409 and "bloqueada" in r.json()["detail"]
    assert _transferir(cliente, origem="ZZZ").status_code == 404


def test_transferencia_invalida(banco_mutavel, cliente):
    assert _transferir(cliente, destino="A").status_code == 422
    assert _transferir(cliente, canal="CHEQUE").status_code == 422
    assert _transferir(cliente, valor=0).status_code == 422


def test_estorno_devolve_saldos_e_remove_transacao(banco_mutavel, cliente):
    criada = _transferir(cliente, valor=100_000).json()["transacao"]
    r = cliente.delete(f"/api/transacoes/{criada['id']}")
    assert r.status_code == 200
    assert r.json()["estornada"]["id"] == criada["id"]
    assert r.json()["atomica"] is db.suporta_transacoes()
    assert _saldo("A") == 10_000_000 and _saldo("B") == 10_000_000
    assert db.banco()[db.TRANSACOES].count_documents({"_id": ObjectId(criada["id"])}) == 0


def test_estorno_com_saldo_insuficiente_mantem_a_transacao(banco_mutavel, cliente):
    criada = _transferir(cliente, valor=100_000).json()["transacao"]
    db.banco()[db.CONTAS].update_one({"_id": "B"}, {"$set": {"saldo_centavos": 0}})
    r = cliente.delete(f"/api/transacoes/{criada['id']}")
    assert r.status_code == 409
    assert "insuficiente para o estorno" in r.json()["detail"]
    assert db.banco()[db.TRANSACOES].count_documents({"_id": ObjectId(criada["id"])}) == 1
    assert _saldo("A") == 9_900_000


def test_estorno_de_id_inexistente_ou_invalido(banco_mutavel, cliente):
    assert cliente.delete(f"/api/transacoes/{ObjectId()}").status_code == 404
    assert cliente.delete("/api/transacoes/nao-e-um-id").status_code == 404


def test_valores_acima_do_limite_dao_422(banco_mutavel, cliente):
    assert _transferir(cliente, valor=10**19).status_code == 422
    r = cliente.post("/api/contas", json={"titular": "X", "tipo": "PF", "saldo_centavos": 10**19})
    assert r.status_code == 422


def test_sem_replica_set_transferencia_nao_e_atomica(banco_mutavel, cliente, monkeypatch):
    monkeypatch.setattr(db, "suporta_transacoes", lambda: False)
    r = _transferir(cliente, valor=100_000)
    assert r.status_code == 201 and r.json()["atomica"] is False
    assert _saldo("A") == 9_900_000 and _saldo("B") == 10_100_000


def test_sem_replica_set_destino_inexistente_compensa_o_debito(banco_mutavel, cliente, monkeypatch):
    monkeypatch.setattr(db, "suporta_transacoes", lambda: False)
    assert _transferir(cliente, destino="ZZZ").status_code == 404
    assert _saldo("A") == 10_000_000
    assert db.banco()[db.TRANSACOES].count_documents({}) == 23


def test_sem_replica_set_estorno_sem_saldo_mantem_a_transacao(banco_mutavel, cliente, monkeypatch):
    criada = _transferir(cliente, valor=100_000).json()["transacao"]
    db.banco()[db.CONTAS].update_one({"_id": "B"}, {"$set": {"saldo_centavos": 0}})
    monkeypatch.setattr(db, "suporta_transacoes", lambda: False)
    r = cliente.delete(f"/api/transacoes/{criada['id']}")
    assert r.status_code == 409
    assert db.banco()[db.TRANSACOES].count_documents({"_id": ObjectId(criada["id"])}) == 1
    assert _saldo("A") == 9_900_000 and _saldo("B") == 0
