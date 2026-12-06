"""CRUD de casos: documento com arrays embutidos e $lookup no detalhe."""

from __future__ import annotations

import time

from bson import ObjectId

from app import db


def _ciclo(banco) -> list[str]:
    return [str(t["_id"]) for t in banco[db.TRANSACOES].find({"canal": "TED"})]


def _criar(cliente, banco, **extra):
    corpo = {
        "titulo": "Ciclo E-F-G",
        "padrao": "ciclo",
        "contas": ["E", "F", "G"],
        "transacoes": _ciclo(banco),
        **extra,
    }
    return cliente.post("/api/casos", json=corpo)


def test_criar_caso_calcula_total_no_banco(cliente, banco_mutavel):
    r = _criar(cliente, banco_mutavel, nota="achado inicial")
    assert r.status_code == 201
    caso = r.json()
    assert caso["valor_total_centavos"] == 29_100_000
    assert caso["status"] == "aberto"
    assert caso["criado_em"] == caso["atualizado_em"]
    assert [n["texto"] for n in caso["notas"]] == ["achado inicial"]
    assert all(isinstance(t, str) for t in caso["transacoes"])
    assert banco_mutavel[db.CASOS].count_documents({}) == 1


def test_criar_caso_sem_transacoes_tem_total_zero(cliente, banco_mutavel):
    r = cliente.post("/api/casos", json={"titulo": "x", "padrao": "outro", "contas": ["A"]})
    assert r.status_code == 201
    assert r.json()["valor_total_centavos"] == 0
    assert r.json()["notas"] == []


def test_criar_caso_validacoes(cliente, banco_mutavel):
    r = cliente.post("/api/casos", json={"titulo": "x", "padrao": "outro", "contas": ["A", "ZZ"]})
    assert r.status_code == 404
    assert "ZZ" in r.json()["detail"]
    r = _criar(cliente, banco_mutavel, transacoes=[str(ObjectId())])
    assert r.status_code == 404 and "Transações não encontradas" in r.json()["detail"]
    r = _criar(cliente, banco_mutavel, transacoes=["nao-e-id"])
    assert r.status_code == 422
    r = _criar(cliente, banco_mutavel, padrao="golpe")
    assert r.status_code == 422
    assert banco_mutavel[db.CASOS].count_documents({}) == 0


def test_listar_com_e_sem_filtro(cliente, banco_mutavel):
    _criar(cliente, banco_mutavel)
    time.sleep(0.01)
    cliente.post("/api/casos", json={"titulo": "Outro", "padrao": "ponte", "contas": ["D"]})
    todos = cliente.get("/api/casos").json()
    assert [c["titulo"] for c in todos] == ["Outro", "Ciclo E-F-G"]
    assert todos[1]["qtd_contas"] == 3 and todos[1]["qtd_transacoes"] == 3
    assert "transacoes" not in todos[1] and "contas" not in todos[1]
    assert [c["padrao"] for c in cliente.get("/api/casos?padrao=ponte").json()] == ["ponte"]
    assert cliente.get("/api/casos?status=arquivado").json() == []
    assert len(cliente.get("/api/casos?limite=1").json()) == 1


def test_detalhe_traz_lookups_e_pipeline(cliente, banco_mutavel):
    caso_id = _criar(cliente, banco_mutavel).json()["id"]
    r = cliente.get(f"/api/casos/{caso_id}")
    assert r.status_code == 200
    corpo = r.json()
    assert [c["id"] for c in corpo["contas_info"]] == ["E", "F", "G"]
    assert corpo["contas_info"][0]["titular"] == "Titular E"
    assert len(corpo["transacoes_info"]) == 3
    assert {t["canal"] for t in corpo["transacoes_info"]} == {"TED"}
    assert any("$lookup" in etapa for etapa in corpo["pipeline"])
    assert cliente.get("/api/casos/invalido").status_code == 404
    assert cliente.get(f"/api/casos/{'0' * 24}").status_code == 404


def test_editar_caso(cliente, banco_mutavel):
    caso = _criar(cliente, banco_mutavel).json()
    time.sleep(0.01)
    r = cliente.patch(f"/api/casos/{caso['id']}", json={"status": "em_analise", "nota": "revisar"})
    assert r.status_code == 200
    novo = r.json()
    assert novo["status"] == "em_analise"
    assert [n["texto"] for n in novo["notas"]] == ["revisar"]
    assert novo["atualizado_em"] > caso["atualizado_em"]
    assert novo["criado_em"] == caso["criado_em"]
    assert cliente.patch(f"/api/casos/{caso['id']}", json={}).status_code == 422
    assert cliente.patch(f"/api/casos/{'0' * 24}", json={"titulo": "x"}).status_code == 404


def test_excluir_caso(cliente, banco_mutavel):
    caso_id = _criar(cliente, banco_mutavel).json()["id"]
    assert cliente.delete(f"/api/casos/{caso_id}").status_code == 204
    assert cliente.delete(f"/api/casos/{caso_id}").status_code == 404
