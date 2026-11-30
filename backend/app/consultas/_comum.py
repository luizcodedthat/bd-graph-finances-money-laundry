"""Peças compartilhadas pelas consultas: execução medida, filtros e formato da resposta.

Nada aqui contém lógica de investigação: só executa a pipeline, mede e formata.
"""

from __future__ import annotations

import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app import db
from app.serializacao import iso, para_json, pipeline_para_json


@dataclass
class Plano:
    """Uma consulta pronta para rodar: coleção + pipeline. Também é o que o explain usa."""

    colecao: str
    pipeline: list[dict]
    # Para as consultas de grafo: como é a busca que o $graphLookup faz a cada salto.
    # Usado só pelo /api/explain para mostrar o índice usado por salto.
    salto: dict | None = None
    extra: dict = field(default_factory=dict)


def _contadores() -> tuple[int, int]:
    metricas = db.banco().client.admin.command("serverStatus")["metrics"]["queryExecutor"]
    return int(metricas["scannedObjects"]), int(metricas["scanned"])


def executar(plano: Plano) -> tuple[list[dict], dict]:
    """Executa a agregação e mede tempo e documentos examinados.

    `docs_examinados` vem da diferença do contador global `serverStatus.metrics.
    queryExecutor.scannedObjects` antes/depois. Inclui as buscas internas do
    $graphLookup/$lookup. É exato num banco local de um usuário só (o caso da demo).
    """
    docs_antes, chaves_antes = _contadores()
    inicio = time.perf_counter()
    resultado = list(db.banco()[plano.colecao].aggregate(plano.pipeline))
    tempo_ms = (time.perf_counter() - inicio) * 1000
    docs_depois, chaves_depois = _contadores()
    stats = {
        "tempo_ms": round(tempo_ms, 2),
        "docs_examinados": docs_depois - docs_antes,
        "chaves_examinadas": chaves_depois - chaves_antes,
    }
    return resultado, stats


def filtro_arestas(
    data_ini: datetime | None = None,
    data_fim: datetime | None = None,
    valor_min_centavos: int | None = None,
) -> dict:
    """Filtro opcional sobre transações (usado em $match e em restrictSearchWithMatch)."""
    filtro: dict[str, Any] = {}
    if data_ini is not None or data_fim is not None:
        filtro["data"] = {}
        if data_ini is not None:
            filtro["data"]["$gte"] = data_ini
        if data_fim is not None:
            filtro["data"]["$lte"] = data_fim
    if valor_min_centavos:
        filtro["valor_centavos"] = {"$gte": valor_min_centavos}
    return filtro


def buscar_contas(ids: Iterable[str]) -> dict[str, dict]:
    """Dados das contas em UMA query ($in). Só enriquecimento para exibição."""
    lista = sorted(set(ids))
    if not lista:
        return {}
    return {c["_id"]: c for c in db.banco()[db.CONTAS].find({"_id": {"$in": lista}})}


def no(conta_id: str, contas: dict[str, dict], nivel: int | None = None) -> dict:
    c = contas.get(conta_id, {})
    item = {
        "id": conta_id,
        "titular": c.get("titular", "?"),
        "tipo": c.get("tipo", "PF"),
        "pais": c.get("pais", "?"),
    }
    if nivel is not None:
        item["nivel"] = nivel
    return item


def aresta(t: dict, nivel: int | None = None) -> dict:
    item = {
        "id": str(t["_id"]),
        "origem": t["origem"],
        "destino": t["destino"],
        "valor_centavos": int(t["valor_centavos"]),
        "data": iso(t["data"]),
        "canal": t.get("canal", "?"),
    }
    nv = nivel if nivel is not None else t.get("nivel")
    if nv is not None:
        item["nivel"] = int(nv)
    return item


def resposta(
    consulta: str,
    plano: Plano,
    stats: dict,
    nos: list[dict],
    arestas: list[dict],
    grupos: list[dict] | None = None,
    parametros: dict | None = None,
) -> dict:
    stats = {
        **stats,
        "nos": len(nos),
        "arestas": len(arestas),
        "valor_total_centavos": sum(a["valor_centavos"] for a in arestas),
    }
    if grupos is not None:
        stats["grupos"] = len(grupos)
    return {
        "consulta": consulta,
        "parametros": para_json(parametros or {}),
        "colecao": plano.colecao,
        "nos": nos,
        "arestas": arestas,
        "grupos": grupos or [],
        "pipeline": pipeline_para_json(plano.pipeline),
        "stats": stats,
    }


def grafo_de_grupos(grupos: list[dict]) -> tuple[list[dict], list[dict]]:
    """União dos nós/arestas de todos os grupos (sem repetição), para o grafo geral."""
    nos: dict[str, dict] = {}
    arestas: dict[str, dict] = {}
    for g in grupos:
        for n in g["nos"]:
            nos.setdefault(n["id"], n)
        for a in g["arestas"]:
            arestas.setdefault(a["id"], a)
    return list(nos.values()), list(arestas.values())
