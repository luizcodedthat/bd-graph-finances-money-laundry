"""Base comum de 6.1 (rastrear) e 6.2 (origem): um $graphLookup sobre `transacoes`.

A única diferença entre as duas é a direção em que as arestas são seguidas.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from app import db
from app.consultas._comum import (
    Plano,
    aresta,
    buscar_contas,
    executar,
    filtro_arestas,
    no,
    resposta,
)

Direcao = Literal["destino", "origem"]


def montar(
    conta: str,
    saltos: int = 3,
    direcao: Direcao = "destino",
    data_ini: datetime | None = None,
    data_fim: datetime | None = None,
    valor_min_centavos: int | None = None,
) -> Plano:
    # direcao="destino": segue o dinheiro para frente (destino da aresta -> origem da próxima).
    # direcao="origem":  segue para trás (origem da aresta -> destino da anterior).
    connect_from = direcao
    connect_to = "origem" if direcao == "destino" else "destino"
    graph_lookup: dict = {
        "from": db.TRANSACOES,
        "startWith": "$_id",
        "connectFromField": connect_from,
        "connectToField": connect_to,
        "as": "arestas",
        "maxDepth": saltos - 1,  # maxDepth 0 = só os saltos diretos
        "depthField": "nivel",
    }
    restricao = filtro_arestas(data_ini, data_fim, valor_min_centavos)
    if restricao:
        graph_lookup["restrictSearchWithMatch"] = restricao
    pipeline = [
        {"$match": {"_id": conta}},
        {"$graphLookup": graph_lookup},
        {"$project": {"arestas": 1}},
    ]
    # A busca que o $graphLookup faz por salto: {connectToField: valor} + restrição.
    salto = {connect_to: conta, **restricao}
    return Plano(colecao=db.CONTAS, pipeline=pipeline, salto=salto)


def executar_fluxo(nome: str, direcao: Direcao, conta: str, saltos: int = 3, **filtros) -> dict:
    plano = montar(conta, saltos, direcao, **filtros)
    docs, stats = executar(plano)
    brutas = docs[0]["arestas"] if docs else []
    brutas.sort(key=lambda t: (t["nivel"], t["data"]))

    # Nível de cada nó = salto em que ele aparece pela primeira vez (só para a animação).
    lado_distante = "destino" if direcao == "destino" else "origem"
    nivel_no: dict[str, int] = {conta: 0} if docs else {}
    for t in brutas:
        vizinho = t[lado_distante]
        nivel_no[vizinho] = min(nivel_no.get(vizinho, 99), int(t["nivel"]) + 1)

    contas = buscar_contas(nivel_no)
    nos = [no(cid, contas, nv) for cid, nv in sorted(nivel_no.items(), key=lambda x: x[1])]
    arestas = [aresta(t) for t in brutas]
    parametros = {"conta": conta, "saltos": saltos, **filtros}
    return resposta(nome, plano, stats, nos, arestas, parametros=parametros)
