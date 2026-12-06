"""Visão geral do negócio: rankings e totais em UMA agregação com $facet.

O $facet roda várias sub-pipelines sobre a mesma entrada (uma única leitura de `transacoes`):
resumo, por canal, quem mais enviou/recebeu/movimentou, por tipo e país e série semanal.
"""

from __future__ import annotations

from app import db
from app.consultas._comum import Plano, executar
from app.serializacao import para_json, pipeline_para_json

_TOTAIS = {"qtd": {"$sum": 1}, "total_centavos": {"$sum": "$valor_centavos"}}


def _com_media(grupo: dict) -> dict:
    return {
        "$group": {
            **grupo,
            **_TOTAIS,
            "media": {"$avg": "$valor_centavos"},
        }
    }


def _media_inteira() -> dict:
    return {"$set": {"media_centavos": {"$toLong": {"$round": ["$media", 0]}}}}


def _ranking_contas(top: int) -> list[dict]:
    """Sub-pipeline: `_id` = conta; ordena por total, corta no top e junta titular/tipo."""
    return [
        {"$sort": {"total_centavos": -1, "_id": 1}},
        {"$limit": top},
        {
            "$lookup": {
                "from": db.CONTAS,
                "localField": "_id",
                "foreignField": "_id",
                "as": "c",
            }
        },
        {"$set": {"c": {"$first": "$c"}}},
        {
            "$project": {
                "_id": 0,
                "conta": "$_id",
                "titular": "$c.titular",
                "tipo": "$c.tipo",
                "total_centavos": 1,
                "qtd": 1,
            }
        },
    ]


def _por_lado_da_conta(lado: str, campo: str) -> list[dict]:
    """Agrupa por conta de `lado` (origem/destino) ANTES do $lookup (um por conta, não por
    transação) e reagrupa pelo `campo` da conta (tipo/pais), somando os parciais."""
    return [
        {"$group": {"_id": f"${lado}", **_TOTAIS}},
        {
            "$lookup": {
                "from": db.CONTAS,
                "localField": "_id",
                "foreignField": "_id",
                "as": "c",
            }
        },
        {
            "$group": {
                "_id": {"$first": f"$c.{campo}"},
                "qtd": {"$sum": "$qtd"},
                "total_centavos": {"$sum": "$total_centavos"},
            }
        },
        {"$sort": {"total_centavos": -1, "_id": 1}},
        {"$project": {"_id": 0, campo: "$_id", "qtd": 1, "total_centavos": 1}},
    ]


def montar(top: int = 10) -> Plano:
    facet = {
        "resumo": [
            _com_media({"_id": None, "primeira": {"$min": "$data"}, "ultima": {"$max": "$data"}}),
            _media_inteira(),
            {"$project": {"_id": 0, "media": 0}},
        ],
        "por_canal": [
            _com_media({"_id": "$canal"}),
            _media_inteira(),
            {"$sort": {"total_centavos": -1, "_id": 1}},
            {
                "$project": {
                    "_id": 0,
                    "canal": "$_id",
                    "qtd": 1,
                    "total_centavos": 1,
                    "media_centavos": 1,
                }
            },
        ],
        "mais_enviaram": [
            {"$group": {"_id": "$origem", **_TOTAIS}},
            *_ranking_contas(top),
        ],
        "mais_receberam": [
            {"$group": {"_id": "$destino", **_TOTAIS}},
            *_ranking_contas(top),
        ],
        "mais_movimentaram": [
            {"$project": {"contas": ["$origem", "$destino"], "valor_centavos": 1}},
            {"$unwind": "$contas"},
            {"$group": {"_id": "$contas", **_TOTAIS}},
            *_ranking_contas(top),
        ],
        "por_tipo": _por_lado_da_conta("origem", "tipo"),
        "por_pais_destino": _por_lado_da_conta("destino", "pais"),
        "por_semana": [
            {
                "$group": {
                    "_id": {
                        "$dateTrunc": {"date": "$data", "unit": "week", "startOfWeek": "monday"}
                    },
                    **_TOTAIS,
                }
            },
            {"$sort": {"_id": 1}},
            {"$project": {"_id": 0, "semana": "$_id", "qtd": 1, "total_centavos": 1}},
        ],
    }
    return Plano(colecao=db.TRANSACOES, pipeline=[{"$facet": facet}])


def visao_geral(top: int = 10) -> dict:
    plano = montar(top)
    docs, stats = executar(plano)
    rankings = docs[0] if docs else {}
    rankings["resumo"] = rankings["resumo"][0] if rankings.get("resumo") else {}
    return {
        "consulta": "visao_geral",
        "parametros": {"top": top},
        "colecao": plano.colecao,
        "rankings": para_json(rankings),
        "pipeline": pipeline_para_json(plano.pipeline),
        "stats": stats,
    }
