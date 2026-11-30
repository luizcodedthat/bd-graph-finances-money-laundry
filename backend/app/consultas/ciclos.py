"""6.3 Ciclos: dinheiro que sai de uma conta e volta para ela.

No banco (uma agregação):
  - modo varredura (sem `conta`): $match nas transações >= valor_min, $group por conta
    para achar candidatas (>= 1 entrada e >= 1 saída acima do valor_min), $graphLookup a
    partir de cada candidata e $match das que alcançam uma aresta que volta para ela;
  - modo conta: o mesmo $graphLookup a partir de uma conta só.

Em Python (o ÚNICO pós-processamento de investigação do projeto):
  O $graphLookup devolve o CONJUNTO de arestas alcançadas, não os caminhos, e não sabe
  comparar a data de uma aresta com a da anterior. Por isso o ciclo concreto é
  reconstruído por busca em profundidade sobre as poucas arestas devolvidas, exigindo
  ordem temporal (cada salto depois do anterior) e duração total <= `janela_horas`.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from app import db
from app.consultas._comum import (
    Plano,
    aresta,
    buscar_contas,
    executar,
    filtro_arestas,
    grafo_de_grupos,
    no,
    resposta,
)

MAX_CICLOS = 200  # trava de segurança para parâmetros muito abertos


def montar(
    conta: str | None = None,
    max_saltos: int = 5,
    valor_min_centavos: int = 5_000_000,
    janela_horas: int = 72,
    data_ini: datetime | None = None,
    data_fim: datetime | None = None,
) -> Plano:
    restricao = filtro_arestas(data_ini, data_fim, valor_min_centavos)
    graph_lookup: dict = {
        "from": db.TRANSACOES,
        "startWith": "$_id",
        "connectFromField": "destino",
        "connectToField": "origem",
        "as": "arestas",
        "maxDepth": max_saltos - 1,
        "depthField": "nivel",
    }
    if restricao:
        graph_lookup["restrictSearchWithMatch"] = restricao
    volta_para_inicio = {"$match": {"$expr": {"$in": ["$_id", "$arestas.destino"]}}}

    if conta:
        pipeline = [
            {"$match": {"_id": conta}},
            {"$graphLookup": graph_lookup},
            volta_para_inicio,
            {"$project": {"arestas": 1}},
        ]
        colecao = db.CONTAS
    else:
        pipeline = [
            {"$match": restricao},
            {
                "$project": {
                    "pontas": [
                        {"conta": "$origem", "saida": 1, "entrada": 0},
                        {"conta": "$destino", "saida": 0, "entrada": 1},
                    ]
                }
            },
            {"$unwind": "$pontas"},
            {
                "$group": {
                    "_id": "$pontas.conta",
                    "saidas": {"$sum": "$pontas.saida"},
                    "entradas": {"$sum": "$pontas.entrada"},
                }
            },
            {"$match": {"saidas": {"$gte": 1}, "entradas": {"$gte": 1}}},
            {"$graphLookup": graph_lookup},
            volta_para_inicio,
            {"$project": {"arestas": 1}},
        ]
        colecao = db.TRANSACOES
    salto = {"origem": conta or "<conta>", **restricao}
    return Plano(colecao=colecao, pipeline=pipeline, salto=salto)


def reconstruir(inicio: str, arestas: list[dict], max_saltos: int, janela_horas: int) -> list:
    """Caminhos inicio -> ... -> inicio com datas crescentes e duração <= janela.

    Busca em profundidade sobre o subconjunto (pequeno) devolvido pelo $graphLookup.
    """
    janela = timedelta(hours=janela_horas)
    saindo: dict[str, list[dict]] = {}
    for t in sorted(arestas, key=lambda t: t["data"]):
        saindo.setdefault(t["origem"], []).append(t)

    ciclos: list[list[dict]] = []

    def dfs(atual: str, caminho: list[dict], visitadas: set[str]) -> None:
        if len(ciclos) >= MAX_CICLOS:
            return
        for t in saindo.get(atual, []):
            if caminho:
                if t["data"] <= caminho[-1]["data"]:
                    continue  # o salto precisa ser posterior ao anterior
                if t["data"] - caminho[0]["data"] > janela:
                    continue  # fora da janela acumulada
            if t["destino"] == inicio:
                ciclos.append([*caminho, t])
            elif t["destino"] not in visitadas and len(caminho) + 1 < max_saltos:
                visitadas.add(t["destino"])
                dfs(t["destino"], [*caminho, t], visitadas)
                visitadas.discard(t["destino"])

    dfs(inicio, [], {inicio})
    # descarta "ciclos" de 1 salto (autotransferência), que não existem no modelo
    return [c for c in ciclos if len(c) >= 2]


def ciclos(
    conta: str | None = None,
    max_saltos: int = 5,
    valor_min_centavos: int = 5_000_000,
    janela_horas: int = 72,
    data_ini: datetime | None = None,
    data_fim: datetime | None = None,
) -> dict:
    plano = montar(conta, max_saltos, valor_min_centavos, janela_horas, data_ini, data_fim)
    docs, stats = executar(plano)

    encontrados: dict[tuple, list[dict]] = {}
    for d in docs:
        for caminho in reconstruir(d["_id"], d["arestas"], max_saltos, janela_horas):
            chave = tuple(sorted(str(t["_id"]) for t in caminho))
            encontrados.setdefault(chave, caminho)
            if len(encontrados) >= MAX_CICLOS:
                break

    ids = {t["origem"] for c in encontrados.values() for t in c}
    contas = buscar_contas(ids)

    grupos = []
    for caminho in sorted(encontrados.values(), key=lambda c: -c[0]["valor_centavos"]):
        seq = [t["origem"] for t in caminho]
        inicial = caminho[0]["valor_centavos"]
        final = caminho[-1]["valor_centavos"]
        duracao_h = (caminho[-1]["data"] - caminho[0]["data"]).total_seconds() / 3600
        grupos.append(
            {
                "id": "ciclo-" + "-".join(seq),
                "tipo": "ciclo",
                "conta": seq[0],
                "contas": seq,
                "saltos": len(caminho),
                "valor_inicial": inicial,
                "valor_final": final,
                "perda_pct": round((1 - final / inicial) * 100, 2),
                "duracao_horas": round(duracao_h, 1),
                "nos": [no(c, contas, i) for i, c in enumerate(seq)],
                "arestas": [aresta(t, nivel=i) for i, t in enumerate(caminho)],
            }
        )
    nos, arestas = grafo_de_grupos(grupos)
    stats["candidatas"] = len(docs)
    parametros = {
        "conta": conta,
        "max_saltos": max_saltos,
        "valor_min_centavos": valor_min_centavos,
        "janela_horas": janela_horas,
    }
    return resposta("ciclos", plano, stats, nos, arestas, grupos, parametros)
