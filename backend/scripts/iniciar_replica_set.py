"""Verifica o modo do MongoDB e, se preciso, inicia o replica set (o rs.initiate() do mongosh).

Para o MongoDB instalado na máquina, que é o padrão do projeto:

    uv run python backend/scripts/iniciar_replica_set.py

- Replica set já ativo (ou o container do docker-compose): só confirma.
- mongod com `replSetName` no mongod.cfg, mas nunca iniciado: inicia com um membro
  (localhost:<porta>) e espera virar primário. Basta rodar uma vez; fica gravado no banco.
- mongod sem replica set (standalone): explica como habilitar. A aplicação funciona assim
  mesmo, mas transferência e estorno deixam de ser atômicos.

Não precisa do mongosh, que no Windows é instalado à parte do servidor.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pymongo.errors import PyMongoError  # noqa: E402

from app import db  # noqa: E402

COMO_HABILITAR = """\
O MongoDB está rodando sem replica set (standalone). A aplicação funciona, mas transferência e
estorno não são atômicos (a API responde "atomica": false). Para habilitar as transações:

1. Edite o arquivo de configuração do mongod e acrescente:

       replication:
         replSetName: rs0

   Onde fica o arquivo:
   - Windows: C:\\Program Files\\MongoDB\\Server\\<versão>\\bin\\mongod.cfg
   - Linux (pacote oficial): /etc/mongod.conf
   - macOS (Homebrew): /opt/homebrew/etc/mongod.conf (ou /usr/local/etc/mongod.conf)

2. Reinicie o serviço:
   - Windows (PowerShell como administrador): Restart-Service MongoDB
   - Linux: sudo systemctl restart mongod
   - macOS: brew services restart mongodb-community

3. Rode este script de novo para iniciar o replica set."""


def main() -> int:
    try:
        c = db.cliente()
        modo = db.modo_servidor(c[db.MONGO_DB])
    except PyMongoError as e:
        print(f"Não consegui falar com o MongoDB em {db.MONGO_URI}: {e}")
        print("Inicie o serviço do MongoDB (ou, com Docker, rode `docker compose up -d`).")
        return 1

    if modo == db.STANDALONE:
        print(COMO_HABILITAR)
        return 0
    if modo == db.SHARDED:
        print("Conectado a um cluster sharded (mongos): transações já são suportadas.")
        return 0
    if modo == db.REPLICA_SET:
        nome = c.admin.command("hello").get("setName")
        print(f"Replica set {nome} ativo: transações multi-documento disponíveis.")
        return 0

    print("Replica set configurado, mas não iniciado. Iniciando…")
    try:
        db.iniciar_replica_set(c)
    except (PyMongoError, TimeoutError) as e:
        print(f"Falhou: {e}")
        return 1
    nome = c.admin.command("hello").get("setName")
    print(f"Pronto: replica set {nome} iniciado. Transações multi-documento disponíveis.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
