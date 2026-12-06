"""API FastAPI (prefixo /api) + arquivos estáticos do front-end em /.

    uv run uvicorn app.main:app --app-dir backend

Valores monetários na API são sempre em CENTAVOS inteiros.
"""

from __future__ import annotations

import re
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from pymongo.errors import NotPrimaryError, PyMongoError, ServerSelectionTimeoutError

from app import db
from app.consultas import ciclos, fracionamento, origem, pontes, rastrear, visao_geral
from app.crud import casos as crud_casos
from app.crud import contas as crud_contas
from app.crud import transacoes as crud_transacoes
from app.explain import _indices_e_estagios, explicar
from app.serializacao import para_json

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
VALOR_MIN_VARREDURA = 100_000  # R$ 1.000: abaixo disso a varredura de ciclos fica lenta

MSG_SEM_BANCO = (
    "MongoDB indisponível em localhost:27017. Inicie o serviço do MongoDB instalado na máquina "
    "(ou, na alternativa com Docker, rode `docker compose up -d`)."
)
MSG_RS_NAO_INICIADO = (
    "O MongoDB está configurado com replica set, mas ele ainda não foi iniciado, e por isso "
    "recusa escritas. Rode `uv run python backend/scripts/iniciar_replica_set.py` uma vez."
)


@asynccontextmanager
async def _ciclo_de_vida(_: FastAPI):
    try:
        db.preparar_banco()
    except PyMongoError:
        pass  # o banco pode não estar no ar ainda; /api/saude avisa
    yield


app = FastAPI(
    title="Lavagem de dinheiro com grafos em MongoDB", version="0.1.0", lifespan=_ciclo_de_vida
)


@app.exception_handler(ServerSelectionTimeoutError)
def _sem_banco(_: Request, exc: ServerSelectionTimeoutError) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"detail": MSG_SEM_BANCO},
    )


@app.exception_handler(NotPrimaryError)
def _rs_nao_iniciado(_: Request, exc: NotPrimaryError) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": MSG_RS_NAO_INICIADO})


@app.exception_handler(PyMongoError)
def _erro_banco(_: Request, exc: PyMongoError) -> JSONResponse:
    return JSONResponse(status_code=500, content={"detail": f"Erro no MongoDB: {exc}"})


# --------------------------------------------------------------------------- parâmetros
class _Base(BaseModel):
    model_config = ConfigDict(extra="ignore")

    @field_validator("data_ini", "data_fim", mode="after", check_fields=False)
    @classmethod
    def _utc(cls, v: datetime | None) -> datetime | None:
        if v is not None and v.tzinfo is None:
            return v.replace(tzinfo=UTC)
        return v

    @model_validator(mode="after")
    def _intervalo(self):
        ini, fim = getattr(self, "data_ini", None), getattr(self, "data_fim", None)
        if ini and fim and ini > fim:
            raise ValueError("data_ini deve ser anterior a data_fim")
        return self


class ParamsFluxo(_Base):
    conta: str = Field(min_length=1, max_length=32)
    saltos: int = Field(3, ge=1, le=6)
    data_ini: datetime | None = None
    data_fim: datetime | None = None
    valor_min: int = Field(0, ge=0, description="centavos")

    def kwargs(self) -> dict:
        return {
            "conta": self.conta,
            "saltos": self.saltos,
            "data_ini": self.data_ini,
            "data_fim": self.data_fim,
            "valor_min_centavos": self.valor_min or None,
        }


class ParamsCiclos(_Base):
    conta: str | None = Field(None, max_length=32)
    max_saltos: int = Field(5, ge=2, le=6)
    valor_min: int = Field(5_000_000, ge=0, description="centavos")
    janela_horas: int = Field(72, ge=1, le=24 * 90)
    data_ini: datetime | None = None
    data_fim: datetime | None = None

    @model_validator(mode="after")
    def _limite_varredura(self):
        if not self.conta:
            self.conta = None
            if self.valor_min < VALOR_MIN_VARREDURA:
                raise ValueError(
                    f"na varredura (sem conta) valor_min deve ser >= {VALOR_MIN_VARREDURA} "
                    "centavos (R$ 1.000); abaixo disso a busca fica lenta (ver README)"
                )
        return self

    def kwargs(self) -> dict:
        return {
            "conta": self.conta,
            "max_saltos": self.max_saltos,
            "valor_min_centavos": self.valor_min,
            "janela_horas": self.janela_horas,
            "data_ini": self.data_ini,
            "data_fim": self.data_fim,
        }


class ParamsFracionamento(_Base):
    limite: int = Field(1_000_000, gt=0, description="centavos")
    margem_pct: float = Field(15, gt=0, lt=100)
    min_tx: int = Field(8, ge=2, le=1000)
    total_min: int = Field(5_000_000, ge=0, description="centavos")

    def kwargs(self) -> dict:
        return {
            "limite_centavos": self.limite,
            "margem_pct": self.margem_pct,
            "min_tx": self.min_tx,
            "total_min_centavos": self.total_min,
        }


class ParamsPontes(_Base):
    janela_horas: int = Field(24, ge=1, le=24 * 7)
    valor_min_total: int = Field(10_000_000, ge=1, description="centavos")
    razao_min: float = Field(0.85, gt=0, le=2)
    razao_max: float = Field(1.05, gt=0, le=2)
    min_contrapartes: int = Field(3, ge=1, le=100)

    @model_validator(mode="after")
    def _razao(self):
        if self.razao_min > self.razao_max:
            raise ValueError("razao_min deve ser <= razao_max")
        return self

    def kwargs(self) -> dict:
        return {
            "janela_horas": self.janela_horas,
            "valor_min_total_centavos": self.valor_min_total,
            "razao_min": self.razao_min,
            "razao_max": self.razao_max,
            "min_contrapartes": self.min_contrapartes,
        }


class ParamsVisaoGeral(_Base):
    top: int = Field(10, ge=1, le=50)

    def kwargs(self) -> dict:
        return {"top": self.top}


# Incluído antes do CRUD: /contas/explain-busca não pode ser lido como /contas/{conta_id}.
contas_busca = APIRouter()

CONSULTAS: dict[str, tuple[type[_Base], Any, Any]] = {
    # nome: (parâmetros, montar pipeline, executar)
    "rastrear": (ParamsFluxo, rastrear.montar, rastrear.rastrear),
    "origem": (ParamsFluxo, origem.montar, origem.origem),
    "ciclos": (ParamsCiclos, ciclos.montar, ciclos.ciclos),
    "fracionamento": (ParamsFracionamento, fracionamento.montar, fracionamento.fracionamento),
    "pontes": (ParamsPontes, pontes.montar, pontes.pontes),
    "visao_geral": (ParamsVisaoGeral, visao_geral.montar, visao_geral.visao_geral),
}


def _exigir_conta(conta: str | None) -> None:
    if conta and db.banco()[db.CONTAS].count_documents({"_id": conta}, limit=1) == 0:
        raise HTTPException(status_code=404, detail=f"Conta {conta} não encontrada")


# --------------------------------------------------------------------------- rotas
@app.get("/api/saude")
def saude() -> dict:
    b = db.banco()
    modo = db.modo_servidor(b)
    if modo == db.REPLICA_SET_NAO_INICIADO:
        return {"ok": False, "banco": b.name, "modo": modo, "erro": MSG_RS_NAO_INICIADO}
    return {
        "ok": True,
        "banco": b.name,
        "modo": modo,
        "transacoes_atomicas": modo in db.MODOS_COM_TRANSACAO,
        "contas": b[db.CONTAS].count_documents({}),
        "transacoes": b[db.TRANSACOES].count_documents({}),
    }


def _filtro_busca(q: str, modo: str) -> dict:
    if not q.strip():
        return {}
    if modo == "texto":
        return {"$text": {"$search": q.strip()}}
    rx = {"$regex": re.escape(q.strip()), "$options": "i"}
    return {"$or": [{"_id": rx}, {"titular": rx}]}


@app.get("/api/contas")
def contas(
    q: Annotated[str, Query(max_length=64)] = "",
    limite: Annotated[int, Query(ge=1, le=50)] = 10,
    modo: Literal["regex", "texto"] = "regex",
) -> list[dict]:
    filtro = _filtro_busca(q, modo)
    if "$text" in filtro:
        score = {"$meta": "textScore"}
        cursor = (
            db.banco()[db.CONTAS]
            .find(filtro, {"score": score})
            .sort([("score", score), ("_id", 1)])
            .limit(limite)
        )
        docs = [{k: v for k, v in d.items() if k != "score"} for d in cursor]
    else:
        docs = db.banco()[db.CONTAS].find(filtro).sort("_id", 1).limit(limite)
    return [para_json({"id": d.pop("_id"), **d}) for d in docs]


def _resumo_busca(filtro: dict) -> dict:
    bruto = db.banco().command(
        {"explain": {"find": db.CONTAS, "filter": filtro}, "verbosity": "executionStats"}
    )
    es = bruto["executionStats"]
    estagios, indices = _indices_e_estagios(bruto["queryPlanner"]["winningPlan"])
    # estágio mais relevante: o que lê os dados (TEXT_MATCH/COLLSCAN/IXSCAN), não FETCH/PROJECTION
    prioridade = ("TEXT_MATCH", "COLLSCAN", "IXSCAN")
    estagio = next((e for e in prioridade if e in estagios), estagios[0] if estagios else "?")
    return {
        "estagio": estagio,
        "indice": indices[0] if indices else None,
        "docs_examinados": es["totalDocsExamined"],
        "chaves_examinadas": es["totalKeysExamined"],
        "retornados": es["nReturned"],
        "tempo_ms": es["executionTimeMillis"],
    }


@contas_busca.get("/api/contas/explain-busca")
def explain_busca(q: Annotated[str, Query(min_length=1, max_length=64)]) -> dict:
    """Compara, via explain, a busca por regex com a busca por texto (índice titular_text)."""
    return {
        "regex": _resumo_busca(_filtro_busca(q, "regex")),
        "texto": _resumo_busca(_filtro_busca(q, "texto")),
    }


@app.get("/api/rastrear")
def api_rastrear(p: Annotated[ParamsFluxo, Query()]) -> dict:
    _exigir_conta(p.conta)
    return rastrear.rastrear(**p.kwargs())


@app.get("/api/origem")
def api_origem(p: Annotated[ParamsFluxo, Query()]) -> dict:
    _exigir_conta(p.conta)
    return origem.origem(**p.kwargs())


@app.get("/api/ciclos")
def api_ciclos(p: Annotated[ParamsCiclos, Query()]) -> dict:
    _exigir_conta(p.conta)
    return ciclos.ciclos(**p.kwargs())


@app.get("/api/fracionamento")
def api_fracionamento(p: Annotated[ParamsFracionamento, Query()]) -> dict:
    return fracionamento.fracionamento(**p.kwargs())


@app.get("/api/pontes")
def api_pontes(p: Annotated[ParamsPontes, Query()]) -> dict:
    return pontes.pontes(**p.kwargs())


@app.get("/api/visao-geral")
def api_visao_geral(p: Annotated[ParamsVisaoGeral, Query()]) -> dict:
    return visao_geral.visao_geral(**p.kwargs())


@app.get("/api/explain")
def api_explain(
    request: Request,
    consulta: Literal["rastrear", "origem", "ciclos", "fracionamento", "pontes", "visao_geral"],
) -> dict:
    """explain("executionStats") da pipeline de `consulta`, com os mesmos parâmetros dela."""
    modelo, montar, _ = CONSULTAS[consulta]
    brutos = {k: v for k, v in request.query_params.items() if k != "consulta"}
    try:
        p = modelo.model_validate(brutos)
    except ValidationError as e:
        raise RequestValidationError(e.errors(include_url=False)) from e
    kwargs = p.kwargs()
    _exigir_conta(kwargs.get("conta"))
    return explicar(consulta, montar(**kwargs))


app.include_router(contas_busca)
app.include_router(crud_contas.router)
app.include_router(crud_transacoes.router)
app.include_router(crud_casos.router)

if FRONTEND.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
