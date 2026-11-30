"""explain("executionStats") das pipelines, resumido para a UI.

O explain de uma agregação NÃO detalha as buscas internas do $graphLookup (ele só
aparece como um estágio com nReturned). Para mostrar o índice usado a cada salto,
as consultas de grafo também explicam a busca que o $graphLookup faz por salto
({connectToField: conta} + restrição), com índice e forçando COLLSCAN
(hint {$natural: 1}), para comparar.
"""

from __future__ import annotations

from typing import Any

from app import db
from app.consultas._comum import Plano
from app.serializacao import pipeline_para_json


def _indices_e_estagios(plano: Any) -> tuple[list[str], list[str]]:
    """Percorre a árvore do winningPlan (formato clássico ou SBE) coletando estágios/índices."""
    estagios: list[str] = []
    indices: list[str] = []

    def visitar(n: Any) -> None:
        if isinstance(n, dict):
            if "stage" in n and isinstance(n["stage"], str):
                estagios.append(n["stage"])
            if "indexName" in n:
                indices.append(n["indexName"])
            for chave in ("queryPlan", "inputStage", "outerStage", "innerStage"):
                if chave in n:
                    visitar(n[chave])
            for filho in n.get("inputStages", []):
                visitar(filho)

    visitar(plano)
    return estagios, sorted(set(indices))


def _resumo_cursor(qp: dict, es: dict) -> dict:
    estagios, indices = _indices_e_estagios(qp.get("winningPlan", {}))
    return {
        "plano": " <- ".join(estagios),
        "indices": indices,
        "colscan": "COLLSCAN" in estagios,
        "nReturned": es.get("nReturned"),
        "totalDocsExamined": es.get("totalDocsExamined"),
        "totalKeysExamined": es.get("totalKeysExamined"),
        "executionTimeMillis": es.get("executionTimeMillis"),
    }


def resumir_agregacao(bruto: dict) -> list[dict]:
    if "stages" not in bruto:  # pipeline inteira empurrada para a camada de query
        qp = bruto.get("queryPlanner", {})
        return [{"estagio": "$cursor", **_resumo_cursor(qp, bruto.get("executionStats", {}))}]
    resumo = []
    for st in bruto["stages"]:
        nome = next(k for k in st if k.startswith("$"))
        item: dict[str, Any] = {"estagio": nome}
        if nome == "$cursor":
            c = st["$cursor"]
            item.update(_resumo_cursor(c.get("queryPlanner", {}), c.get("executionStats", {})))
        else:
            item["nReturned"] = st.get("nReturned")
            item["executionTimeMillisEstimate"] = st.get("executionTimeMillisEstimate")
            for k in ("totalDocsExamined", "totalKeysExamined", "collectionScans", "indexesUsed"):
                if k in st:
                    item[k] = st[k]
            if nome == "$graphLookup":
                item["obs"] = (
                    "o explain não detalha as buscas internas do $graphLookup; veja 'por_salto'"
                )
        resumo.append(item)
    return resumo


def _explicar_find(filtro: dict, hint: Any = None) -> dict:
    cmd: dict[str, Any] = {"find": db.TRANSACOES, "filter": filtro}
    if hint is not None:
        cmd["hint"] = hint
    bruto = db.banco().command({"explain": cmd, "verbosity": "executionStats"})
    return _resumo_cursor(bruto.get("queryPlanner", {}), bruto.get("executionStats", {}))


def explicar(nome: str, plano: Plano) -> dict:
    bruto = db.banco().command(
        {
            "explain": {"aggregate": plano.colecao, "pipeline": plano.pipeline, "cursor": {}},
            "verbosity": "executionStats",
        }
    )
    saida: dict[str, Any] = {
        "consulta": nome,
        "colecao": plano.colecao,
        "pipeline": pipeline_para_json(plano.pipeline),
        "estagios": resumir_agregacao(bruto),
    }
    if plano.salto is not None:
        filtro = dict(plano.salto)
        campo = "origem" if "origem" in filtro else "destino"
        if filtro[campo] == "<conta>":  # varredura de ciclos: usa uma conta real de exemplo
            restricao = {k: v for k, v in filtro.items() if k != campo}
            exemplo = db.banco()[db.TRANSACOES].find_one(restricao, {campo: 1})
            filtro[campo] = exemplo[campo] if exemplo else ""
        total = db.banco()[db.TRANSACOES].estimated_document_count()
        saida["por_salto"] = {
            "descricao": f"Busca que o $graphLookup executa em cada salto, para cada conta "
            f"da fronteira (coleção com {total} transações)",
            "filtro": pipeline_para_json([filtro])[0],
            "com_indice": _explicar_find(filtro),
            "sem_indice": _explicar_find(filtro, hint={"$natural": 1}),
        }
    return saida
