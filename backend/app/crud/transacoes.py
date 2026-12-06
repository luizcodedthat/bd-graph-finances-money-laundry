"""Criação e estorno de transações, movimentando saldos numa transação multi-documento."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from pymongo.client_session import ClientSession

from app import db
from app.consultas._comum import aresta
from app.crud.contas import agora

router = APIRouter(prefix="/api")


class NovaTransacao(BaseModel):
    origem: str = Field(min_length=1, max_length=32)
    destino: str = Field(min_length=1, max_length=32)
    valor_centavos: int = Field(ge=1, le=1_000_000_000_000_000)
    canal: Literal["PIX", "TED", "BOLETO", "DINHEIRO"]
    data: datetime | None = None

    @field_validator("data")
    @classmethod
    def _utc(cls, v: datetime | None) -> datetime | None:
        if v is not None and v.tzinfo is None:
            return v.replace(tzinfo=UTC)
        return v

    @model_validator(mode="after")
    def _contas_diferentes(self):
        if self.origem == self.destino:
            raise ValueError("origem e destino devem ser contas diferentes")
        return self


def _falha_conta(conta_id: str, papel: str, sessao: ClientSession | None) -> HTTPException:
    """Descobre por que o update condicional não casou com a conta."""
    conta = db.banco()[db.CONTAS].find_one({"_id": conta_id}, session=sessao)
    if conta is None:
        return HTTPException(status_code=404, detail=f"Conta de {papel} {conta_id} não encontrada")
    if conta["status"] == "bloqueada":
        return HTTPException(status_code=409, detail=f"Conta de {papel} {conta_id} está bloqueada")
    return HTTPException(status_code=409, detail=f"Saldo insuficiente na conta {conta_id}")


def _executar(passos: Callable[[ClientSession | None], Any]) -> tuple[Any, bool]:
    """Roda `passos` numa transação multi-documento; devolve (resultado, atomica)."""
    if db.suporta_transacoes():
        with db.cliente().start_session() as sessao:
            return sessao.with_transaction(passos), True
    return passos(None), False


def _saldos(*contas: str) -> dict[str, int]:
    docs = db.banco()[db.CONTAS].find({"_id": {"$in": list(contas)}})
    return {d["_id"]: int(d["saldo_centavos"]) for d in docs}


@router.post("/transacoes", status_code=201)
def criar_transacao(corpo: NovaTransacao) -> dict:
    b = db.banco()
    valor = corpo.valor_centavos
    doc = {
        "origem": corpo.origem,
        "destino": corpo.destino,
        "valor_centavos": valor,
        "data": corpo.data or agora(),
        "canal": corpo.canal,
    }

    def passos(sessao: ClientSession | None) -> dict:
        debito = b[db.CONTAS].update_one(
            {
                "_id": corpo.origem,
                "status": {"$ne": "bloqueada"},
                "saldo_centavos": {"$gte": valor},
            },
            {"$inc": {"saldo_centavos": -valor}},
            session=sessao,
        )
        if debito.matched_count == 0:
            raise _falha_conta(corpo.origem, "origem", sessao)
        try:
            credito = b[db.CONTAS].update_one(
                {"_id": corpo.destino, "status": {"$ne": "bloqueada"}},
                {"$inc": {"saldo_centavos": valor}},
                session=sessao,
            )
            if credito.matched_count == 0:
                raise _falha_conta(corpo.destino, "destino", sessao)
            b[db.TRANSACOES].insert_one(doc, session=sessao)
        except Exception:
            if sessao is None:  # sem transação: devolve o débito manualmente
                b[db.CONTAS].update_one({"_id": corpo.origem}, {"$inc": {"saldo_centavos": valor}})
            raise
        return doc

    criada, atomica = _executar(passos)
    return {
        "transacao": aresta(criada),
        "atomica": atomica,
        "saldos": _saldos(corpo.origem, corpo.destino),
    }


@router.delete("/transacoes/{transacao_id}")
def estornar_transacao(transacao_id: str) -> dict:
    try:
        oid = ObjectId(transacao_id)
    except (InvalidId, TypeError):
        raise HTTPException(status_code=404, detail="Transação não encontrada") from None
    b = db.banco()

    def passos(sessao: ClientSession | None) -> dict:
        t = b[db.TRANSACOES].find_one_and_delete({"_id": oid}, session=sessao)
        if t is None:
            raise HTTPException(status_code=404, detail="Transação não encontrada")
        valor = t["valor_centavos"]

        def refazer(devolver_destino: bool = False) -> None:
            if sessao is None:  # sem transação: recria a transação apagada
                if devolver_destino:
                    b[db.CONTAS].update_one(
                        {"_id": t["destino"]}, {"$inc": {"saldo_centavos": valor}}
                    )
                b[db.TRANSACOES].insert_one(t)

        debito = b[db.CONTAS].update_one(
            {"_id": t["destino"], "saldo_centavos": {"$gte": valor}},
            {"$inc": {"saldo_centavos": -valor}},
            session=sessao,
        )
        if debito.matched_count == 0:
            refazer()
            raise HTTPException(
                status_code=409,
                detail=f"Saldo da conta {t['destino']} insuficiente para o estorno",
            )
        try:
            b[db.CONTAS].update_one(
                {"_id": t["origem"]}, {"$inc": {"saldo_centavos": valor}}, session=sessao
            )
        except Exception:
            refazer(devolver_destino=True)
            raise
        return t

    estornada, atomica = _executar(passos)
    return {
        "estornada": aresta(estornada),
        "atomica": atomica,
        "saldos": _saldos(estornada["origem"], estornada["destino"]),
    }
