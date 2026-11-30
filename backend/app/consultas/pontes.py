"""6.5 Contas ponte (passagem rápida): recebe muito e repassa quase tudo na mesma janela.

$group das entradas por (destino, janela) + $unionWith com $group das saídas por
(origem, janela) -> novo $group por (conta, janela) -> $match na razão saída/entrada.
A janela é fixa: $dateTrunc em blocos de `janela_horas` horas (24 h = dia UTC).
"""

from __future__ import annotations

from app import db
from app.consultas._comum import (
    Plano,
    aresta,
    buscar_contas,
    executar,
    grafo_de_grupos,
    no,
    resposta,
)
from app.serializacao import iso


def _janela(janela_horas: int) -> dict:
    return {"$dateTrunc": {"date": "$data", "unit": "hour", "binSize": janela_horas}}


def montar(
    janela_horas: int = 24,
    valor_min_total_centavos: int = 10_000_000,
    razao_min: float = 0.85,
    razao_max: float = 1.05,
    min_contrapartes: int = 3,
) -> Plano:
    entradas = {
        "$group": {
            "_id": {"conta": "$destino", "janela": _janela(janela_horas)},
            "entrada": {"$sum": "$valor_centavos"},
            "origens": {"$addToSet": "$origem"},
            "tx_entrada": {"$push": "$_id"},
        }
    }
    saidas = {
        "$group": {
            "_id": {"conta": "$origem", "janela": _janela(janela_horas)},
            "saida": {"$sum": "$valor_centavos"},
            "destinos": {"$addToSet": "$destino"},
            "tx_saida": {"$push": "$_id"},
        }
    }
    pipeline = [
        entradas,
        {"$unionWith": {"coll": db.TRANSACOES, "pipeline": [saidas]}},
        # Cada (conta, janela) tem no máximo 1 doc de entradas e 1 de saídas: $max junta os dois
        # (campos ausentes são ignorados pelo $max).
        {
            "$group": {
                "_id": "$_id",
                "entrada": {"$sum": {"$ifNull": ["$entrada", 0]}},
                "saida": {"$sum": {"$ifNull": ["$saida", 0]}},
                "origens": {"$max": "$origens"},
                "destinos": {"$max": "$destinos"},
                "tx_entrada": {"$max": "$tx_entrada"},
                "tx_saida": {"$max": "$tx_saida"},
            }
        },
        {
            "$set": {
                "origens": {"$ifNull": ["$origens", []]},
                "destinos": {"$ifNull": ["$destinos", []]},
            }
        },
        {
            "$match": {
                "entrada": {"$gte": valor_min_total_centavos},
                "saida": {"$gte": int(valor_min_total_centavos * razao_min)},
            }
        },
        {
            "$addFields": {
                "razao": {
                    "$cond": [{"$gt": ["$entrada", 0]}, {"$divide": ["$saida", "$entrada"]}, None]
                }
            }
        },
        {
            "$match": {
                "razao": {"$gte": razao_min, "$lte": razao_max},
                # intermedia contrapartes diferentes (e não só repassa para uma conta)
                "$expr": {
                    "$and": [
                        {"$gte": [{"$size": "$origens"}, min_contrapartes]},
                        {"$gte": [{"$size": "$destinos"}, min_contrapartes]},
                    ]
                },
            }
        },
        {"$sort": {"entrada": -1}},
        {
            "$lookup": {
                "from": db.CONTAS,
                "localField": "_id.conta",
                "foreignField": "_id",
                "as": "conta",
            }
        },
        {"$set": {"conta": {"$first": "$conta"}}},
        {
            "$set": {
                "tx": {
                    "$concatArrays": [
                        {"$ifNull": ["$tx_entrada", []]},
                        {"$ifNull": ["$tx_saida", []]},
                    ]
                }
            }
        },
        {
            "$lookup": {
                "from": db.TRANSACOES,
                "localField": "tx",
                "foreignField": "_id",
                "as": "arestas",
            }
        },
        {"$project": {"tx": 0, "tx_entrada": 0, "tx_saida": 0}},
    ]
    return Plano(colecao=db.TRANSACOES, pipeline=pipeline)


def pontes(
    janela_horas: int = 24,
    valor_min_total_centavos: int = 10_000_000,
    razao_min: float = 0.85,
    razao_max: float = 1.05,
    min_contrapartes: int = 3,
) -> dict:
    plano = montar(janela_horas, valor_min_total_centavos, razao_min, razao_max, min_contrapartes)
    docs, stats = executar(plano)

    ids = {c for d in docs for t in d["arestas"] for c in (t["origem"], t["destino"])}
    contas = buscar_contas(ids)

    grupos = []
    for d in docs:
        ponte = d["_id"]["conta"]
        # nível 0 = entradas na ponte, nível 1 = saídas da ponte
        brutas = sorted(d["arestas"], key=lambda t: (t["origem"] == ponte, t["data"]))
        arestas = [aresta(t, nivel=0 if t["destino"] == ponte else 1) for t in brutas]
        nivel_no: dict[str, int] = {}
        for t in brutas:
            if t["destino"] == ponte:
                nivel_no.setdefault(t["origem"], 0)
        nivel_no[ponte] = 1
        for t in brutas:
            if t["origem"] == ponte:
                nivel_no.setdefault(t["destino"], 2)
        grupos.append(
            {
                "id": f"ponte-{ponte}-{iso(d['_id']['janela'])}",
                "tipo": "ponte",
                "conta": ponte,
                "janela_inicio": iso(d["_id"]["janela"]),
                "entrada_centavos": d["entrada"],
                "saida_centavos": d["saida"],
                "razao": round(d["razao"], 4),
                "qtd_origens": len(d["origens"]),
                "qtd_destinos": len(d["destinos"]),
                "nos": [no(cid, contas, nv) for cid, nv in nivel_no.items()],
                "arestas": arestas,
            }
        )
    nos, arestas = grafo_de_grupos(grupos)
    parametros = {
        "janela_horas": janela_horas,
        "valor_min_total_centavos": valor_min_total_centavos,
        "razao_min": razao_min,
        "razao_max": razao_max,
        "min_contrapartes": min_contrapartes,
    }
    return resposta("pontes", plano, stats, nos, arestas, grupos, parametros)
