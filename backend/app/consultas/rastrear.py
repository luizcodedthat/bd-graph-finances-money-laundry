"""6.1 Rastrear: para onde foi o dinheiro que saiu de `conta`.

$graphLookup a partir da conta seguindo destino -> origem, até `saltos` saltos.
"""

from __future__ import annotations

from datetime import datetime

from app.consultas._comum import Plano
from app.consultas._fluxo import executar_fluxo
from app.consultas._fluxo import montar as _montar


def montar(
    conta: str,
    saltos: int = 3,
    data_ini: datetime | None = None,
    data_fim: datetime | None = None,
    valor_min_centavos: int | None = None,
) -> Plano:
    return _montar(conta, saltos, "destino", data_ini, data_fim, valor_min_centavos)


def rastrear(
    conta: str,
    saltos: int = 3,
    data_ini: datetime | None = None,
    data_fim: datetime | None = None,
    valor_min_centavos: int | None = None,
) -> dict:
    return executar_fluxo(
        "rastrear",
        "destino",
        conta,
        saltos,
        data_ini=data_ini,
        data_fim=data_fim,
        valor_min_centavos=valor_min_centavos,
    )
