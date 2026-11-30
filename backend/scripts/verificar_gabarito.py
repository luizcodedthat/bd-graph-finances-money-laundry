"""Roda as 5 consultas com os parâmetros padrão e confere se acham o que foi plantado.

O gabarito é lido SÓ aqui (as consultas nunca o usam). A conferência é "contém o
plantado": achados extras são permitidos, mas contados e mostrados no relatório.
Sai com código != 0 se algo plantado não for encontrado.

    python backend/scripts/verificar_gabarito.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db  # noqa: E402
from app.consultas.ciclos import ciclos  # noqa: E402
from app.consultas.fracionamento import fracionamento  # noqa: E402
from app.consultas.pontes import pontes  # noqa: E402
from app.consultas.rastrear import rastrear  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--banco", default=db.MONGO_DB)
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    banco = db.usar_banco(a.banco)

    gabarito = list(banco[db.GABARITO].find())
    if not gabarito:
        print("Gabarito vazio. Rode antes: python backend/scripts/gerar_dados.py")
        return 2
    por_padrao: dict[str, list[dict]] = {}
    for g in gabarito:
        por_padrao.setdefault(g["padrao"], []).append(g)
    plantadas = {c for g in gabarito for c in g["contas"]}

    falhas = 0
    linhas: list[str] = []

    def registrar(ok: bool, texto: str) -> None:
        nonlocal falhas
        falhas += 0 if ok else 1
        linhas.append(f"  [{'OK' if ok else 'FALHOU'}] {texto}")

    def extras(achados: list[frozenset], esperados: list[frozenset]) -> str:
        sobra = [x for x in achados if x not in esperados]
        de_outros = sum(1 for x in sobra if x <= plantadas)
        return (
            f"{len(sobra)} achado(s) extra(s): {de_outros} de outros padrões plantados, "
            f"{len(sobra) - de_outros} do ruído"
        )

    # --- ciclos -------------------------------------------------------------------
    r = ciclos()
    achados = [frozenset(g["contas"]) for g in r["grupos"]]
    esperados = [frozenset(g["contas"]) for g in por_padrao.get("ciclo", [])]
    linhas.append(
        f"Ciclos ({r['stats']['tempo_ms']:.0f} ms, {r['stats']['candidatas']} candidatas)"
    )
    for g in por_padrao.get("ciclo", []):
        registrar(frozenset(g["contas"]) in achados, f"ciclo {' -> '.join(g['contas'])}")
    linhas.append(f"  {extras(achados, esperados)}")

    # --- fracionamento ------------------------------------------------------------
    r = fracionamento()
    achados_tx = [frozenset(a["id"] for a in g["arestas"]) for g in r["grupos"]]
    linhas.append(f"Fracionamento ({r['stats']['tempo_ms']:.0f} ms)")
    for g in por_padrao.get("fracionamento", []):
        ids = frozenset(str(t) for t in g["transacoes"])
        registrar(any(ids <= x for x in achados_tx), f"{g['contas'][0]}: {g['descricao']}")
    achados = [frozenset([g["conta"]]) for g in r["grupos"]]
    esperados = [frozenset(g["contas"]) for g in por_padrao.get("fracionamento", [])]
    linhas.append(f"  {extras(achados, esperados)}")

    # --- pontes -------------------------------------------------------------------
    r = pontes()
    achados = [frozenset([g["conta"]]) for g in r["grupos"]]
    esperados = [frozenset(g["contas"]) for g in por_padrao.get("ponte", [])]
    linhas.append(f"Pontes ({r['stats']['tempo_ms']:.0f} ms)")
    for g in por_padrao.get("ponte", []):
        registrar(frozenset(g["contas"]) in achados, f"{g['contas'][0]}: {g['descricao']}")
    linhas.append(f"  {extras(achados, esperados)}")

    # --- camadas (rastrear) -------------------------------------------------------
    for g in por_padrao.get("camadas", []):
        r = rastrear(g["contas"][0], saltos=5)
        alcancadas = {n["id"] for n in r["nos"]}
        linhas.append(f"Rastrear camadas ({r['stats']['tempo_ms']:.0f} ms)")
        registrar(
            set(g["contas"]) <= alcancadas,
            f"de {g['contas'][0]} com saltos=5 alcança as {len(g['contas'])} contas "
            f"({len(alcancadas)} contas alcançadas no total)",
        )

    print("\n".join(linhas))
    print()
    print(
        "RESULTADO:",
        "OK, tudo o que foi plantado foi encontrado"
        if not falhas
        else f"FALHOU ({falhas} item(ns) não encontrado(s))",
    )
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
