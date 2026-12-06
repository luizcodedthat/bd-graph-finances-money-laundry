"""CRUD de casos de investigação: documentos com arrays embutidos (contas, transações, notas)."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, field_validator, model_validator
from pymongo import ReturnDocument

from app import db
from app.consultas._comum import aresta
from app.crud.contas import agora
from app.serializacao import para_json, pipeline_para_json

router = APIRouter(prefix="/api")

Padrao = Literal["camadas", "origem", "ciclo", "fracionamento", "ponte", "outro"]
StatusCaso = Literal["aberto", "em_analise", "arquivado"]


class NovoCaso(BaseModel):
    titulo: str = Field(min_length=1, max_length=120)
    padrao: Padrao
    contas: list[str] = Field(min_length=1, max_length=50)
    transacoes: list[str] = Field(default_factory=list, max_length=500)
    parametros: dict[str, Any] = Field(default_factory=dict)
    nota: str | None = Field(None, min_length=1, max_length=500)

    @field_validator("transacoes")
    @classmethod
    def _ids_validos(cls, v: list[str]) -> list[str]:
        for item in v:
            if not ObjectId.is_valid(item):
                raise ValueError(f"id de transação inválido: {item}")
        return v


class EdicaoCaso(BaseModel):
    titulo: str | None = Field(None, min_length=1, max_length=120)
    status: StatusCaso | None = None
    nota: str | None = Field(None, min_length=1, max_length=500)

    @model_validator(mode="after")
    def _algum_campo(self):
        if self.titulo is None and self.status is None and self.nota is None:
            raise ValueError("informe ao menos um campo: titulo, status ou nota")
        return self


def _nao_encontrado() -> HTTPException:
    return HTTPException(status_code=404, detail="Caso não encontrado")


def _oid(caso_id: str) -> ObjectId:
    try:
        return ObjectId(caso_id)
    except (InvalidId, TypeError):
        raise _nao_encontrado() from None


def caso_para_json(doc: dict) -> dict:
    return para_json({"id": doc["_id"], **{k: v for k, v in doc.items() if k != "_id"}})


@router.post("/casos", status_code=201)
def criar_caso(corpo: NovoCaso) -> dict:
    b = db.banco()
    contas = list(dict.fromkeys(corpo.contas))
    existentes = {d["_id"] for d in b[db.CONTAS].find({"_id": {"$in": contas}}, {"_id": 1})}
    faltam = [c for c in contas if c not in existentes]
    if faltam:
        raise HTTPException(status_code=404, detail=f"Contas não encontradas: {', '.join(faltam)}")
    ids = [ObjectId(t) for t in dict.fromkeys(corpo.transacoes)]
    achadas = {d["_id"] for d in b[db.TRANSACOES].find({"_id": {"$in": ids}}, {"_id": 1})}
    sumiram = [str(i) for i in ids if i not in achadas]
    if sumiram:
        raise HTTPException(
            status_code=404, detail=f"Transações não encontradas: {', '.join(sumiram)}"
        )
    total = list(
        b[db.TRANSACOES].aggregate(
            [
                {"$match": {"_id": {"$in": ids}}},
                {"$group": {"_id": None, "total": {"$sum": "$valor_centavos"}}},
            ]
        )
    )
    momento = agora()
    doc = {
        "titulo": corpo.titulo,
        "padrao": corpo.padrao,
        "status": "aberto",
        "contas": contas,
        "transacoes": ids,
        "valor_total_centavos": int(total[0]["total"]) if total else 0,
        "parametros": corpo.parametros,
        "notas": [{"texto": corpo.nota, "em": momento}] if corpo.nota else [],
        "criado_em": momento,
        "atualizado_em": momento,
    }
    b[db.CASOS].insert_one(doc)
    return caso_para_json(doc)


@router.get("/casos")
def listar_casos(
    status: StatusCaso | None = None,
    padrao: Padrao | None = None,
    limite: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[dict]:
    filtro = {k: v for k, v in (("status", status), ("padrao", padrao)) if v}
    pipeline: list[dict] = [
        {"$match": filtro},
        {"$sort": {"criado_em": -1}},
        {"$limit": limite},
        {
            "$addFields": {
                "qtd_contas": {"$size": "$contas"},
                "qtd_transacoes": {"$size": {"$ifNull": ["$transacoes", []]}},
            }
        },
        {"$project": {"contas": 0, "transacoes": 0, "notas": 0, "parametros": 0}},
    ]
    return [caso_para_json(d) for d in db.banco()[db.CASOS].aggregate(pipeline)]


@router.get("/casos/{caso_id}")
def obter_caso(caso_id: str) -> dict:
    pipeline: list[dict] = [
        {"$match": {"_id": _oid(caso_id)}},
        {
            "$lookup": {
                "from": db.CONTAS,
                "localField": "contas",
                "foreignField": "_id",
                "as": "contas_info",
            }
        },
        {
            "$lookup": {
                "from": db.TRANSACOES,
                "localField": "transacoes",
                "foreignField": "_id",
                "as": "transacoes_info",
            }
        },
    ]
    docs = list(db.banco()[db.CASOS].aggregate(pipeline))
    if not docs:
        raise _nao_encontrado()
    doc = docs[0]
    contas_info = [
        {
            "id": c["_id"],
            "titular": c["titular"],
            "tipo": c["tipo"],
            "pais": c["pais"],
            "status": c["status"],
            "saldo_centavos": int(c["saldo_centavos"]),
        }
        for c in sorted(doc.pop("contas_info"), key=lambda c: c["_id"])
    ]
    transacoes_info = [
        aresta(t) for t in sorted(doc.pop("transacoes_info"), key=lambda t: t["data"])
    ]
    return {
        **caso_para_json(doc),
        "contas_info": contas_info,
        "transacoes_info": transacoes_info,
        "pipeline": pipeline_para_json(pipeline),
    }


@router.patch("/casos/{caso_id}")
def editar_caso(caso_id: str, corpo: EdicaoCaso) -> dict:
    momento = agora()
    definir: dict[str, Any] = {"atualizado_em": momento}
    if corpo.titulo is not None:
        definir["titulo"] = corpo.titulo
    if corpo.status is not None:
        definir["status"] = corpo.status
    atualizacao: dict[str, Any] = {"$set": definir}
    if corpo.nota is not None:
        atualizacao["$push"] = {"notas": {"texto": corpo.nota, "em": momento}}
    doc = db.banco()[db.CASOS].find_one_and_update(
        {"_id": _oid(caso_id)}, atualizacao, return_document=ReturnDocument.AFTER
    )
    if doc is None:
        raise _nao_encontrado()
    return caso_para_json(doc)


@router.delete("/casos/{caso_id}", status_code=204)
def excluir_caso(caso_id: str) -> None:
    if db.banco()[db.CASOS].delete_one({"_id": _oid(caso_id)}).deleted_count == 0:
        raise _nao_encontrado()
