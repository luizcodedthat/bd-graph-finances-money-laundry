"""Conversão de documentos BSON para JSON."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from bson import ObjectId, json_util
from bson.json_util import JSONMode, JSONOptions

# Extended JSON "relaxed": é como o mongosh/Compass mostram ({"$date": "..."}).
_OPCOES_PIPELINE = JSONOptions(json_mode=JSONMode.RELAXED, tz_aware=True)


def iso(dt: datetime) -> str:
    """datetime -> ISO-8601 em UTC com sufixo Z (ex.: 2026-03-02T14:31:00Z)."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    dt = dt.astimezone(UTC)
    texto = dt.strftime("%Y-%m-%dT%H:%M:%S")
    if dt.microsecond:
        texto += f".{dt.microsecond // 1000:03d}"
    return texto + "Z"


def brl(centavos: int) -> str:
    """1250000 -> 'R$ 12.500,00'."""
    texto = f"{centavos / 100:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"R$ {texto}"


def para_json(valor: Any) -> Any:
    """Converte recursivamente para tipos JSON simples (ObjectId -> str, datetime -> ISO)."""
    if isinstance(valor, dict):
        return {k: para_json(v) for k, v in valor.items()}
    if isinstance(valor, list | tuple):
        return [para_json(v) for v in valor]
    if isinstance(valor, ObjectId):
        return str(valor)
    if isinstance(valor, datetime):
        return iso(valor)
    return valor


def pipeline_para_json(pipeline: list[dict]) -> list[dict]:
    """Serializa a pipeline exatamente como foi executada, em Extended JSON."""
    return json.loads(json_util.dumps(pipeline, json_options=_OPCOES_PIPELINE))
