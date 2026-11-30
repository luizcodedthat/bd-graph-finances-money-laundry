"""6.2 Origem: de onde veio o dinheiro que chegou a `conta`.

Igual ao 6.1 com a direção invertida (connectFromField "origem", connectToField "destino").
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
    return _montar(conta, saltos, "origem", data_ini, data_fim, valor_min_centavos)


def origem(
    conta: str,
    saltos: int = 3,
    data_ini: datetime | None = None,
    data_fim: datetime | None = None,
    valor_min_centavos: int | None = None,
) -> dict:
    return executar_fluxo(
        "origem",
        "origem",
        conta,
        saltos,
        data_ini=data_ini,
        data_fim=data_fim,
        valor_min_centavos=valor_min_centavos,
    )
