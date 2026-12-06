"""CRUD de contas: leitura com extrato, criação, edição (individual e em lote) e exclusão."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app import db
from app.consultas._comum import aresta
from app.serializacao import para_json

router = APIRouter(prefix="/api")

Status = Literal["ativa", "em_observacao", "bloqueada"]
PADRAO_ID = r"^C-\d{4}$"
TENTATIVAS_ID = 3
TAMANHO_EXTRATO = 20


def agora() -> datetime:
    """Agora em UTC, truncado a milissegundos (a precisão do BSON date)."""
    t = datetime.now(UTC)
    return t.replace(microsecond=t.microsecond // 1000 * 1000)


def conta_para_json(doc: dict) -> dict:
    return para_json({"id": doc["_id"], **{k: v for k, v in doc.items() if k != "_id"}})


class NovaConta(BaseModel):
    titular: str = Field(min_length=1, max_length=120)
    tipo: Literal["PF", "PJ"]
    pais: str = Field("BR", pattern=r"^[A-Z]{2}$")
    saldo_centavos: int = Field(0, ge=0, le=1_000_000_000_000_000)


class EdicaoConta(BaseModel):
    titular: str | None = Field(None, min_length=1, max_length=120)
    status: Status | None = None
    nota: str | None = Field(None, min_length=1, max_length=500)

    @model_validator(mode="after")
    def _algum_campo(self):
        if self.titular is None and self.status is None and self.nota is None:
            raise ValueError("informe ao menos um campo: titular, status ou nota")
        return self


class EdicaoEmLote(BaseModel):
    contas: Annotated[list[str], Field(min_length=1, max_length=100)]
    status: Status


def _proximo_id() -> str:
    ultima = db.banco()[db.CONTAS].find_one({"_id": {"$regex": PADRAO_ID}}, sort=[("_id", -1)])
    n = int(ultima["_id"][2:]) if ultima else 0
    return f"C-{n + 1:04d}"


def _nao_encontrada(conta_id: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"Conta {conta_id} não encontrada")


@router.get("/contas/{conta_id}")
def obter_conta(conta_id: str) -> dict:
    b = db.banco()
    conta = b[db.CONTAS].find_one({"_id": conta_id})
    if conta is None:
        raise _nao_encontrada(conta_id)
    filtro = {"$or": [{"origem": conta_id}, {"destino": conta_id}]}
    agregado = list(
        b[db.TRANSACOES].aggregate(
            [
                {"$match": filtro},
                {
                    "$group": {
                        "_id": None,
                        "enviado_centavos": {
                            "$sum": {
                                "$cond": [{"$eq": ["$origem", conta_id]}, "$valor_centavos", 0]
                            }
                        },
                        "recebido_centavos": {
                            "$sum": {
                                "$cond": [{"$eq": ["$destino", conta_id]}, "$valor_centavos", 0]
                            }
                        },
                        "qtd_enviadas": {"$sum": {"$cond": [{"$eq": ["$origem", conta_id]}, 1, 0]}},
                        "qtd_recebidas": {
                            "$sum": {"$cond": [{"$eq": ["$destino", conta_id]}, 1, 0]}
                        },
                    }
                },
            ]
        )
    )
    totais = {"enviado_centavos": 0, "recebido_centavos": 0, "qtd_enviadas": 0, "qtd_recebidas": 0}
    if agregado:
        totais = {k: int(agregado[0][k]) for k in totais}
    extrato = b[db.TRANSACOES].find(filtro).sort("data", -1).limit(TAMANHO_EXTRATO)
    return {
        "conta": conta_para_json(conta),
        "totais": totais,
        "extrato": [aresta(t) for t in extrato],
    }


@router.post("/contas", status_code=201)
def criar_conta(corpo: NovaConta) -> dict:
    colecao = db.banco()[db.CONTAS]
    for tentativa in range(TENTATIVAS_ID):
        doc = {
            "_id": _proximo_id(),
            "titular": corpo.titular,
            "tipo": corpo.tipo,
            "pais": corpo.pais,
            "aberta_em": agora(),
            "saldo_centavos": corpo.saldo_centavos,
            "status": "ativa",
            "notas": [],
        }
        try:
            colecao.insert_one(doc)
        except DuplicateKeyError:
            if tentativa == TENTATIVAS_ID - 1:
                raise HTTPException(
                    status_code=409, detail="Não foi possível gerar um id de conta; tente de novo"
                ) from None
            continue
        return conta_para_json(doc)
    raise AssertionError("inalcançável")


@router.patch("/contas/{conta_id}")
def editar_conta(conta_id: str, corpo: EdicaoConta) -> dict:
    atualizacao: dict[str, Any] = {}
    definir = {k: v for k, v in (("titular", corpo.titular), ("status", corpo.status)) if v}
    if definir:
        atualizacao["$set"] = definir
    if corpo.nota is not None:
        atualizacao["$push"] = {"notas": {"texto": corpo.nota, "em": agora()}}
    conta = db.banco()[db.CONTAS].find_one_and_update(
        {"_id": conta_id}, atualizacao, return_document=ReturnDocument.AFTER
    )
    if conta is None:
        raise _nao_encontrada(conta_id)
    return conta_para_json(conta)


@router.patch("/contas")
def editar_em_lote(corpo: EdicaoEmLote) -> dict:
    r = db.banco()[db.CONTAS].update_many(
        {"_id": {"$in": corpo.contas}}, {"$set": {"status": corpo.status}}
    )
    return {"encontradas": r.matched_count, "alteradas": r.modified_count}


@router.delete("/contas/{conta_id}", status_code=204)
def excluir_conta(conta_id: str) -> None:
    b = db.banco()
    if b[db.CONTAS].count_documents({"_id": conta_id}, limit=1) == 0:
        raise _nao_encontrada(conta_id)
    n = b[db.TRANSACOES].count_documents({"$or": [{"origem": conta_id}, {"destino": conta_id}]})
    if n:
        raise HTTPException(
            status_code=409,
            detail=(
                f"A conta tem {n} transações. O MongoDB não tem chave estrangeira: "
                "a API impede a exclusão para não deixar transações órfãs."
            ),
        )
    b[db.CONTAS].delete_one({"_id": conta_id})
