"""Visão geral ($facet) e busca por texto, sobre o mini-grafo do conftest (só leitura)."""

from __future__ import annotations


def test_resumo_e_canais(banco, cliente):
    r = cliente.get("/api/visao-geral")
    assert r.status_code == 200
    corpo = r.json()
    rk = corpo["rankings"]
    assert rk["resumo"]["qtd"] == 23
    assert isinstance(rk["resumo"]["media_centavos"], int)
    assert rk["resumo"]["primeira"].endswith("Z")
    canais = {c["canal"]: c["qtd"] for c in rk["por_canal"]}
    assert canais == {"PIX": 11, "TED": 3, "DINHEIRO": 9}
    totais = [c["total_centavos"] for c in rk["por_canal"]]
    assert totais == sorted(totais, reverse=True)
    assert "$facet" in corpo["pipeline"][0]


def test_rankings(banco, cliente):
    rk = cliente.get("/api/visao-geral?top=3").json()["rankings"]
    assert rk["mais_enviaram"][0]["conta"] == "D"
    assert rk["mais_enviaram"][0]["total_centavos"] == 17_100_000
    assert rk["mais_enviaram"][0]["titular"] == "Titular D"
    assert rk["mais_receberam"][0]["conta"] == "D"
    assert rk["mais_receberam"][0]["total_centavos"] == 19_030_000
    assert len(rk["mais_movimentaram"]) == 3
    assert sum(t["qtd"] for t in rk["por_tipo"]) == 23
    assert sum(p["qtd"] for p in rk["por_pais_destino"]) == 23
    assert sum(s["qtd"] for s in rk["por_semana"]) == 23


def test_top_invalido(cliente):
    assert cliente.get("/api/visao-geral?top=0").status_code == 422


def test_explain_visao_geral(banco, cliente):
    r = cliente.get("/api/explain?consulta=visao_geral")
    assert r.status_code == 200
    assert r.json()["consulta"] == "visao_geral"
    assert "$facet" in [e["estagio"] for e in r.json()["estagios"]]


def test_busca_por_texto(banco, cliente):
    r = cliente.get("/api/contas?q=Titular&modo=texto&limite=50")
    assert r.status_code == 200
    contas = r.json()
    assert sorted(c["id"] for c in contas) == list("ABCDEFGHIJ")
    assert cliente.get("/api/contas?q=inexistentexyz&modo=texto").json() == []
    assert all("score" not in c for c in contas)
    assert cliente.get("/api/contas?q=&modo=texto").status_code == 200


def test_explain_busca(banco, cliente):
    r = cliente.get("/api/contas/explain-busca?q=titular")
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["regex"]["estagio"] == "COLLSCAN"
    assert corpo["texto"]["indice"] == "titular_text"
    assert corpo["texto"]["retornados"] == 10
    assert cliente.get("/api/contas/explain-busca").status_code == 422
