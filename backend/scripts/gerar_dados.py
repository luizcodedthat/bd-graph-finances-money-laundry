"""Popula o banco com transações sintéticas e padrões de lavagem plantados.

Determinístico (seed fixa). Apaga e recria `contas`, `transacoes`, `gabarito` e `casos`.

    python backend/scripts/gerar_dados.py --contas 500 --transacoes 4000 --seed 42
"""

from __future__ import annotations

import argparse
import random
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bson import ObjectId  # noqa: E402

from app import db  # noqa: E402
from app.serializacao import brl  # noqa: E402

INICIO = datetime(2026, 1, 1, tzinfo=UTC)
DIAS = 90

NOMES = (
    "Ana Bruno Carla Daniel Eduarda Felipe Gabriela Henrique Isabela João Larissa Marcos "
    "Natália Otávio Paula Rafael Sabrina Tiago Vanessa Wagner Yasmin Lucas Beatriz Caio "
    "Débora Fábio Helena Igor Juliana Leonardo Mariana Nicolas Patrícia Renato Sílvia Thiago"
).split()
SOBRENOMES = (
    "Silva Souza Oliveira Santos Pereira Lima Carvalho Ferreira Rodrigues Almeida Costa "
    "Gomes Martins Araújo Barbosa Ribeiro Rocha Dias Teixeira Moreira Cardoso Nunes Mendes"
).split()
RAMOS = (
    "Comércio Importadora Serviços Construtora Transportes Consultoria Agropecuária "
    "Distribuidora Tecnologia Eventos Participações"
).split()
PAISES = ["BR"] * 92 + ["PY", "UY", "US", "PT", "PA", "KY", "AR", "CH"]
CANAIS = ["PIX", "TED", "BOLETO", "DINHEIRO"]
PESOS_CANAIS = [55, 20, 15, 10]


class Gerador:
    def __init__(self, seed: int, n_contas: int, n_transacoes: int) -> None:
        self.seed = seed
        self.rng = random.Random(seed)
        self.n_contas = n_contas
        self.n_transacoes = n_transacoes
        self.contador = 0
        self.contas: list[dict] = []
        self.transacoes: list[dict] = []
        self.gabarito: list[dict] = []

    # ---------------------------------------------------------------- utilidades
    def _oid(self, data: datetime) -> ObjectId:
        """ObjectId determinístico: timestamp da transação + contador."""
        self.contador += 1
        return ObjectId(int(data.timestamp()).to_bytes(4, "big") + self.contador.to_bytes(8, "big"))

    def _tx(self, origem: str, destino: str, valor: int, data: datetime, canal: str) -> dict:
        assert origem != destino, "sem autotransferência"
        data = data.replace(second=0, microsecond=0)
        t = {
            "_id": self._oid(data),
            "origem": origem,
            "destino": destino,
            "valor_centavos": int(valor),
            "data": data,
            "canal": canal,
        }
        self.transacoes.append(t)
        return t

    def _dia(self, de: int = 3, ate: int = DIAS - 4) -> datetime:
        return INICIO + timedelta(days=self.rng.randint(de, ate))

    def _fatiar(self, total: int, partes: int) -> list[int]:
        """Divide `total` em `partes` inteiros irregulares que somam exatamente `total`."""
        pesos = [self.rng.uniform(0.6, 1.4) for _ in range(partes)]
        soma = sum(pesos)
        fatias = [int(total * p / soma) for p in pesos]
        fatias[-1] += total - sum(fatias)
        return fatias

    # ---------------------------------------------------------------- contas
    def gerar_contas(self) -> None:
        for i in range(1, self.n_contas + 1):
            pj = self.rng.random() < 0.20
            sobrenome = self.rng.choice(SOBRENOMES)
            if pj:
                titular = f"{sobrenome} {self.rng.choice(RAMOS)} Ltda"
            else:
                titular = f"{self.rng.choice(NOMES)} {sobrenome}"
            aberta = datetime(2015, 1, 1, tzinfo=UTC) + timedelta(days=self.rng.randint(0, 3900))
            self.contas.append(
                {
                    "_id": f"C-{i:04d}",
                    "titular": titular,
                    "tipo": "PJ" if pj else "PF",
                    "pais": self.rng.choice(PAISES),
                    "aberta_em": aberta,
                    "saldo_centavos": 0,  # sorteado no fim de gerar(), com outro gerador
                    "status": "ativa",
                    "notas": [],
                }
            )
        ids = [c["_id"] for c in self.contas]
        sorteadas = self.rng.sample(ids, 6 + 2 + 12 + 4)
        self.camadas = sorteadas[:6]
        self.pontes = sorteadas[6:8]
        self.ciclos = [sorteadas[8:11], sorteadas[11:15], sorteadas[15:20]]
        self.smurfs = sorteadas[20:24]
        # As contas das camadas e as pontes não recebem ruído: assim a demo de "rastrear"
        # mostra a cadeia limpa e a razão saída/entrada das pontes é a plantada.
        reservadas = set(self.camadas) | set(self.pontes)
        self.ruido = [c for c in ids if c not in reservadas]
        # contrapartes "laranjas" dos padrões: contas sem nenhum papel plantado
        plantadas = set(sorteadas)
        self.laranjas = [c for c in ids if c not in plantadas]

    # ---------------------------------------------------------------- ruído
    def gerar_ruido(self) -> None:
        # Pesos de cauda longa (Pareto): poucas contas muito conectadas.
        pesos_saida = [self.rng.paretovariate(1.2) for _ in self.ruido]
        pesos_entrada = [self.rng.paretovariate(1.2) for _ in self.ruido]
        for _ in range(self.n_transacoes):
            origem = self.rng.choices(self.ruido, pesos_saida)[0]
            destino = origem
            while destino == origem:
                destino = self.rng.choices(self.ruido, pesos_entrada)[0]
            # log-normal: mediana ~R$ 250, maioria entre R$ 20 e R$ 3.000, teto R$ 40.000
            valor = int(self.rng.lognormvariate(10.1, 1.25))
            valor = max(2_000, min(valor, 4_000_000))
            data = INICIO + timedelta(seconds=self.rng.randint(0, DIAS * 86400 - 1))
            canal = self.rng.choices(CANAIS, PESOS_CANAIS)[0]
            self._tx(origem, destino, valor, data, canal)

    # ---------------------------------------------------------------- padrões
    def plantar_ciclos(self) -> None:
        for contas in self.ciclos:
            n = len(contas)
            # cada salto 1–24 h depois do anterior, e o ciclo inteiro dentro de 60 h
            # (para caber na janela padrão de 72 h da consulta)
            while True:
                intervalos = [self.rng.uniform(1, 24) for _ in range(n - 1)]
                if sum(intervalos) <= 60:
                    break
            data = self._dia(5, DIAS - 8) + timedelta(hours=self.rng.uniform(8, 18))
            valor = self.rng.randint(8_000_000, 20_000_000)
            ids = []
            for i in range(n):
                if i > 0:
                    data += timedelta(hours=intervalos[i - 1])
                    valor = int(valor * (1 - self.rng.uniform(0.02, 0.05)))
                t = self._tx(
                    contas[i], contas[(i + 1) % n], valor, data, self.rng.choice(["TED", "PIX"])
                )
                ids.append(t["_id"])
            self.gabarito.append(
                {
                    "padrao": "ciclo",
                    "contas": contas,
                    "transacoes": ids,
                    "descricao": f"Ciclo de {n} saltos, 2–5% de taxa por salto",
                }
            )

    def plantar_fracionamento(self) -> None:
        for origem in self.smurfs:
            dia = self._dia()
            n = self.rng.randint(12, 25)
            destinos = self.rng.sample(self.laranjas, n)
            ids, total = [], 0
            for destino in destinos:
                valor = self.rng.randint(900_000, 990_000)
                data = dia + timedelta(minutes=self.rng.randint(8 * 60, 20 * 60))
                t = self._tx(origem, destino, valor, data, self.rng.choice(["DINHEIRO", "PIX"]))
                ids.append(t["_id"])
                total += valor
            self.gabarito.append(
                {
                    "padrao": "fracionamento",
                    "contas": [origem],
                    "transacoes": ids,
                    "dia": dia,
                    "descricao": f"{n} transações entre R$ 9.000 e R$ 9.900 no mesmo dia "
                    f"(total {brl(total)})",
                }
            )

    def plantar_pontes(self) -> None:
        for ponte in self.pontes:
            dia = self._dia()
            k_in = self.rng.randint(5, 8)
            k_out = self.rng.randint(4, 7)
            contrapartes = self.rng.sample(self.laranjas, k_in + k_out)
            origens, destinos = contrapartes[:k_in], contrapartes[k_in:]
            entrada = self.rng.randint(25_000_000, 45_000_000)
            saida = int(entrada * self.rng.uniform(0.90, 0.99))
            ids = []
            # entradas de madrugada/manhã, saídas à tarde/noite: tudo no mesmo dia (< 24 h)
            for o, v in zip(origens, self._fatiar(entrada, k_in), strict=True):
                data = dia + timedelta(minutes=self.rng.randint(30, 10 * 60))
                ids.append(self._tx(o, ponte, v, data, "TED")["_id"])
            for d, v in zip(destinos, self._fatiar(saida, k_out), strict=True):
                data = dia + timedelta(minutes=self.rng.randint(11 * 60, 23 * 60))
                ids.append(self._tx(ponte, d, v, data, self.rng.choice(["TED", "PIX"]))["_id"])
            self.gabarito.append(
                {
                    "padrao": "ponte",
                    "contas": [ponte],
                    "transacoes": ids,
                    "dia": dia,
                    "descricao": f"Recebe de {k_in} origens e repassa {saida / entrada:.0%} "
                    f"para {k_out} destinos no mesmo dia",
                }
            )

    def plantar_camadas(self) -> None:
        contas = self.camadas
        data = self._dia(5, 60) + timedelta(hours=9)
        total = self.rng.randint(40_000_000, 60_000_000)
        ids = []
        for i in range(len(contas) - 1):
            fatias = self._fatiar(total, self.rng.randint(2, 4))
            for v in fatias:
                data += timedelta(minutes=self.rng.randint(10, 90))
                t = self._tx(contas[i], contas[i + 1], v, data, self.rng.choice(["TED", "PIX"]))
                ids.append(t["_id"])
            total = int(total * (1 - self.rng.uniform(0.01, 0.03)))
            data += timedelta(hours=self.rng.uniform(2, 12))
        self.gabarito.append(
            {
                "padrao": "camadas",
                "contas": contas,
                "transacoes": ids,
                "descricao": "Cadeia linear de 6 contas com o valor fatiado a cada salto",
            }
        )

    def sortear_saldos(self) -> None:
        """Saldos vêm de um gerador à parte, para não alterar a sequência dos padrões plantados."""
        rng = random.Random(self.seed + 1)
        for c in self.contas:
            c["saldo_centavos"] = (
                rng.randint(1_000_000, 50_000_000)
                if c["tipo"] == "PJ"
                else rng.randint(50_000, 5_000_000)
            )

    def gerar(self) -> None:
        self.gerar_contas()
        self.gerar_ruido()
        self.plantar_ciclos()
        self.plantar_fracionamento()
        self.plantar_pontes()
        self.plantar_camadas()
        self.transacoes.sort(key=lambda t: t["data"])
        self.sortear_saldos()


def popular(banco, seed: int = 42, n_contas: int = 500, n_transacoes: int = 4000) -> Gerador:
    g = Gerador(seed, n_contas, n_transacoes)
    g.gerar()
    for nome in (db.CONTAS, db.TRANSACOES, db.GABARITO, db.CASOS):
        banco.drop_collection(nome)
    db.preparar_banco(banco)
    banco[db.CONTAS].insert_many(g.contas)
    banco[db.TRANSACOES].insert_many(g.transacoes)
    banco[db.GABARITO].insert_many(g.gabarito)
    return g


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--contas", type=int, default=500)
    p.add_argument("--transacoes", type=int, default=4000, help="transações de ruído")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--banco", default=db.MONGO_DB)
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if a.contas < 100:
        p.error("--contas precisa ser >= 100 (os padrões usam ~80 contas)")

    inicio = time.perf_counter()
    banco = db.cliente()[a.banco]
    g = popular(banco, a.seed, a.contas, a.transacoes)
    seg = time.perf_counter() - inicio
    print(f"Banco '{a.banco}' populado em {seg:.1f} s")
    print(f"  contas:     {len(g.contas)}")
    print(f"  transações: {len(g.transacoes)} ({a.transacoes} de ruído)")
    print("  plantado:")
    for item in g.gabarito:
        print(f"    - {item['padrao']:<14} {', '.join(item['contas'])}  ({item['descricao']})")


if __name__ == "__main__":
    main()
