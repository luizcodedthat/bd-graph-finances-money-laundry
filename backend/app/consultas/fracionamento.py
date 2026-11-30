"""6.4 Fracionamento (smurfing): muitas transações logo abaixo do limite, no mesmo dia.

$match na faixa [limite*(1-margem), limite) + $group por (origem, dia via $dateTrunc).
Limitação conhecida: a janela é fixa (dia de calendário UTC), não deslizante.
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


def montar(
    limite_centavos: int = 1_000_000,
    margem_pct: float = 15,
    min_tx: int = 8,
    total_min_centavos: int = 5_000_000,
) -> Plano:
    piso = int(limite_centavos * (100 - margem_pct) / 100)
    pipeline = [
        {"$match": {"valor_centavos": {"$gte": piso, "$lt": limite_centavos}}},
        {
            "$group": {
                "_id": {
                    "origem": "$origem",
                    "dia": {"$dateTrunc": {"date": "$data", "unit": "day"}},
                },
                "qtd": {"$sum": 1},
                "total": {"$sum": "$valor_centavos"},
                "transacoes": {"$push": "$_id"},
            }
        },
        {"$match": {"qtd": {"$gte": min_tx}, "total": {"$gte": total_min_centavos}}},
        {"$sort": {"total": -1}},
        # Enriquecimento (ainda no banco): traz as transações completas de cada grupo.
        {
            "$lookup": {
                "from": db.TRANSACOES,
                "localField": "transacoes",
                "foreignField": "_id",
                "as": "arestas",
            }
        },
    ]
    return Plano(colecao=db.TRANSACOES, pipeline=pipeline)


def fracionamento(
    limite_centavos: int = 1_000_000,
    margem_pct: float = 15,
    min_tx: int = 8,
    total_min_centavos: int = 5_000_000,
) -> dict:
    plano = montar(limite_centavos, margem_pct, min_tx, total_min_centavos)
    docs, stats = executar(plano)

    ids = {d["_id"]["origem"] for d in docs}
    ids |= {t["destino"] for d in docs for t in d["arestas"]}
    contas = buscar_contas(ids)

    grupos = []
    for d in docs:
        origem_id = d["_id"]["origem"]
        brutas = sorted(d["arestas"], key=lambda t: t["data"])
        # nível = ordem cronológica, para a animação revelar uma transferência por vez
        arestas = [aresta(t, nivel=i) for i, t in enumerate(brutas)]
        nivel_no = {origem_id: 0}
        for i, t in enumerate(brutas):
            nivel_no.setdefault(t["destino"], i + 1)
        nos = [no(cid, contas, nv) for cid, nv in nivel_no.items()]
        grupos.append(
            {
                "id": f"frac-{origem_id}-{iso(d['_id']['dia'])[:10]}",
                "tipo": "fracionamento",
                "conta": origem_id,
                "dia": iso(d["_id"]["dia"])[:10],
                "qtd": d["qtd"],
                "total_centavos": d["total"],
                "nos": nos,
                "arestas": arestas,
            }
        )
    nos, arestas = grafo_de_grupos(grupos)
    parametros = {
        "limite_centavos": limite_centavos,
        "margem_pct": margem_pct,
        "min_tx": min_tx,
        "total_min_centavos": total_min_centavos,
    }
    return resposta("fracionamento", plano, stats, nos, arestas, grupos, parametros)
