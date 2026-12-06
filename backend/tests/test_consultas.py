"""Testes das 5 consultas e da API contra o mini-grafo de conftest.py (MongoDB real)."""

from __future__ import annotations

import pytest

from app.consultas.ciclos import ciclos
from app.consultas.fracionamento import fracionamento
from app.consultas.origem import origem
from app.consultas.pontes import pontes
from app.consultas.rastrear import rastrear
from tests.conftest import d

pytestmark = pytest.mark.usefixtures("banco")
ATE_DIA_2 = d(2, 23, 59)  # recorta só a cadeia A -> B -> C -> D


def pares(r: dict) -> set[tuple[str, str]]:
    return {(a["origem"], a["destino"]) for a in r["arestas"]}


# --------------------------------------------------------------------- 6.1 rastrear
def test_rastrear_cadeia_completa():
    r = rastrear("A", saltos=3, data_fim=ATE_DIA_2)
    assert pares(r) == {("A", "B"), ("B", "C"), ("C", "D")}
    assert {a["nivel"] for a in r["arestas"]} == {0, 1, 2}
    assert {n["id"]: n["nivel"] for n in r["nos"]} == {"A": 0, "B": 1, "C": 2, "D": 3}


def test_rastrear_saltos_limita_profundidade():
    r = rastrear("A", saltos=2, data_fim=ATE_DIA_2)
    assert pares(r) == {("A", "B"), ("B", "C")}
    r = rastrear("A", saltos=1)  # sem filtro: os dois saltos diretos de A
    assert pares(r) == {("A", "B"), ("A", "D")}


def test_rastrear_valor_minimo():
    r = rastrear("A", saltos=1, valor_min_centavos=5_000_000)
    assert pares(r) == {("A", "D")}


def test_rastrear_sem_resultado():
    r = rastrear("A", saltos=3, data_ini=d(25))
    assert r["arestas"] == []
    assert [n["id"] for n in r["nos"]] == ["A"]


def test_rastrear_conta_inexistente():
    r = rastrear("ZZZ", saltos=3)
    assert r["nos"] == [] and r["arestas"] == []


# --------------------------------------------------------------------- 6.2 origem
def test_origem_inverte_direcao():
    r = origem("D", saltos=3, data_fim=ATE_DIA_2)
    assert pares(r) == {("C", "D"), ("B", "C"), ("A", "B")}
    assert {n["id"]: n["nivel"] for n in r["nos"]} == {"D": 0, "C": 1, "B": 2, "A": 3}
    gl = r["pipeline"][1]["$graphLookup"]
    assert (gl["connectFromField"], gl["connectToField"]) == ("origem", "destino")


def test_origem_um_salto():
    r = origem("D", saltos=1, data_fim=ATE_DIA_2)
    assert pares(r) == {("C", "D")}


# --------------------------------------------------------------------- 6.3 ciclos
def test_ciclos_varredura_padrao():
    r = ciclos()
    assert [g["contas"] for g in r["grupos"]] == [["E", "F", "G"]]
    g = r["grupos"][0]
    assert g["valor_inicial"] == 10_000_000 and g["valor_final"] == 9_400_000
    assert g["perda_pct"] == 6.0
    assert [a["nivel"] for a in g["arestas"]] == [0, 1, 2]


def test_ciclos_janela_temporal():
    # H -> I -> H leva 96 h: só aparece com janela maior
    r = ciclos(janela_horas=120)
    assert sorted(g["contas"] for g in r["grupos"]) == [["E", "F", "G"], ["H", "I"]]


def test_ciclos_max_saltos():
    r = ciclos(max_saltos=2, janela_horas=120)
    assert [g["contas"] for g in r["grupos"]] == [["H", "I"]]


def test_ciclos_modo_conta():
    assert [g["contas"] for g in ciclos(conta="E")["grupos"]] == [["E", "F", "G"]]
    # F participa do ciclo, mas a partir de F a ordem temporal não fecha (F->G->E->F volta no tempo)
    assert ciclos(conta="F")["grupos"] == []
    assert ciclos(conta="A")["grupos"] == []


# --------------------------------------------------------------------- 6.4 fracionamento
def test_fracionamento_padrao():
    r = fracionamento()
    assert len(r["grupos"]) == 1
    g = r["grupos"][0]
    assert (g["conta"], g["dia"], g["qtd"], g["total_centavos"]) == (
        "J",
        "2026-01-15",
        9,
        8_550_000,
    )
    assert len(g["arestas"]) == 9


def test_fracionamento_sem_resultado():
    assert fracionamento(min_tx=10)["grupos"] == []
    assert fracionamento(limite_centavos=900_000)["grupos"] == []


# --------------------------------------------------------------------- 6.5 pontes
def test_pontes_padrao():
    r = pontes()
    assert [g["conta"] for g in r["grupos"]] == ["D"]
    g = r["grupos"][0]
    assert (g["entrada_centavos"], g["saida_centavos"]) == (18_000_000, 17_100_000)
    assert g["razao"] == 0.95 and (g["qtd_origens"], g["qtd_destinos"]) == (3, 3)
    assert len(g["arestas"]) == 6


def test_pontes_contrapartes():
    # com 1 contraparte basta, F (recebe 100k de E e repassa 97k para G) também vira ponte
    r = pontes(min_contrapartes=1)
    assert {g["conta"] for g in r["grupos"]} == {"D", "F"}


def test_pontes_sem_resultado():
    assert pontes(razao_min=0.99, razao_max=1.0)["grupos"] == []


# --------------------------------------------------------------------- API
@pytest.mark.parametrize(
    "url",
    [
        "/api/rastrear?conta=A&saltos=3",
        "/api/origem?conta=D&saltos=2",
        "/api/ciclos",
        "/api/fracionamento",
        "/api/pontes",
    ],
)
def test_api_consultas_devolvem_pipeline_e_stats(cliente, url):
    r = cliente.get(url)
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["pipeline"], "pipeline vazia"
    assert isinstance(corpo["stats"]["tempo_ms"], float)
    assert corpo["nos"] and corpo["arestas"]
    assert all(isinstance(a["id"], str) and a["data"].endswith("Z") for a in corpo["arestas"])


@pytest.mark.parametrize(
    "url",
    [
        "/api/rastrear",  # conta obrigatória
        "/api/rastrear?conta=A&saltos=0",
        "/api/rastrear?conta=A&saltos=7",
        "/api/rastrear?conta=A&valor_min=-1",
        "/api/rastrear?conta=A&data_ini=ontem",
        "/api/rastrear?conta=A&data_ini=2026-02-01&data_fim=2026-01-01",
        "/api/ciclos?valor_min=10",  # varredura com valor_min muito baixo
        "/api/ciclos?max_saltos=9",
        "/api/fracionamento?margem_pct=100",
        "/api/pontes?razao_min=1.2&razao_max=1.0",
        "/api/explain?consulta=inexistente",
        "/api/explain?consulta=rastrear",  # faltou a conta
        "/api/contas?limite=0",
    ],
)
def test_api_parametros_invalidos_422(cliente, url):
    assert cliente.get(url).status_code == 422


def test_api_conta_inexistente_404(cliente):
    assert cliente.get("/api/rastrear?conta=ZZZ").status_code == 404


def test_api_saude_e_contas(cliente):
    saude = cliente.get("/api/saude").json()
    assert {k: saude[k] for k in ("ok", "banco", "contas", "transacoes")} == {
        "ok": True,
        "banco": "lavagem_test",
        "contas": 10,
        "transacoes": 23,
    }
    assert saude["modo"] in {"standalone", "replica_set", "sharded"}
    r = cliente.get("/api/contas?q=titular j")
    assert [c["id"] for c in r.json()] == ["J"]


def test_api_explain_mostra_indice_por_salto(cliente):
    r = cliente.get("/api/explain?consulta=rastrear&conta=A&saltos=3")
    assert r.status_code == 200, r.text
    salto = r.json()["por_salto"]
    assert salto["com_indice"]["indices"] == ["origem_1_data_1"]
    assert salto["sem_indice"]["colscan"] is True
    assert salto["sem_indice"]["totalDocsExamined"] == 23
    estagios = [e["estagio"] for e in r.json()["estagios"]]
    assert "$graphLookup" in estagios


def test_api_explain_agregacao_simples(cliente):
    r = cliente.get("/api/explain?consulta=fracionamento")
    assert r.status_code == 200
    assert r.json()["estagios"][0]["indices"] == ["valor_centavos_1"]
    assert "por_salto" not in r.json()


def test_frontend_servido(cliente):
    r = cliente.get("/")
    assert r.status_code == 200 and "mithril" in r.text
