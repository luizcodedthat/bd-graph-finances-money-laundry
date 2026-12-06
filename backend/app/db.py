"""Conexão com o MongoDB, nomes de coleções, validação de esquema e índices (idempotentes)."""

from __future__ import annotations

import os
import time
from functools import lru_cache

from pymongo import ASCENDING, DESCENDING, TEXT, MongoClient
from pymongo.database import Database

# Padrão: MongoDB instalado na máquina, na porta 27017. O mesmo endereço serve para o
# container do docker-compose. directConnection=true fala direto com esse nó, mesmo quando
# ele faz parte de um replica set (sem seguir o endereço que o replica set anuncia).
MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017/?directConnection=true")
MONGO_DB = os.environ.get("MONGO_DB", "lavagem")

CONTAS = "contas"
TRANSACOES = "transacoes"
GABARITO = "gabarito"
CASOS = "casos"

# Índices das transações. Os de origem/destino são os que o $graphLookup usa a cada salto.
INDICES_TRANSACOES: list[tuple[str, list[tuple[str, int]]]] = [
    ("origem_1_data_1", [("origem", ASCENDING), ("data", ASCENDING)]),
    ("destino_1_data_1", [("destino", ASCENDING), ("data", ASCENDING)]),
    ("data_1", [("data", ASCENDING)]),
    ("valor_centavos_1", [("valor_centavos", ASCENDING)]),
]

INDICES_CASOS: list[tuple[str, list[tuple[str, int]]]] = [
    ("status_1_criado_em_-1", [("status", ASCENDING), ("criado_em", DESCENDING)]),
]

_INT = ["int", "long"]
_NOTAS = {
    "bsonType": "array",
    "items": {
        "bsonType": "object",
        "required": ["texto", "em"],
        "properties": {
            "texto": {"bsonType": "string", "minLength": 1, "maxLength": 500},
            "em": {"bsonType": "date"},
        },
    },
}

# Validadores `$jsonSchema` de cada coleção (validationLevel strict, validationAction error).
ESQUEMAS: dict[str, dict] = {
    CONTAS: {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "_id",
                "titular",
                "tipo",
                "pais",
                "aberta_em",
                "saldo_centavos",
                "status",
            ],
            "properties": {
                "_id": {"bsonType": "string", "minLength": 1, "maxLength": 32},
                "titular": {"bsonType": "string", "minLength": 1, "maxLength": 120},
                "tipo": {"enum": ["PF", "PJ"]},
                "pais": {"bsonType": "string", "pattern": "^[A-Z]{2}$"},
                "aberta_em": {"bsonType": "date"},
                "saldo_centavos": {"bsonType": _INT, "minimum": 0},
                "status": {"enum": ["ativa", "em_observacao", "bloqueada"]},
                "notas": _NOTAS,
            },
        }
    },
    TRANSACOES: {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["origem", "destino", "valor_centavos", "data", "canal"],
            "properties": {
                "origem": {"bsonType": "string", "minLength": 1, "maxLength": 32},
                "destino": {"bsonType": "string", "minLength": 1, "maxLength": 32},
                "valor_centavos": {"bsonType": _INT, "minimum": 1},
                "data": {"bsonType": "date"},
                "canal": {"enum": ["PIX", "TED", "BOLETO", "DINHEIRO"]},
            },
        },
        "$expr": {"$ne": ["$origem", "$destino"]},
    },
    CASOS: {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["titulo", "padrao", "status", "contas", "criado_em", "atualizado_em"],
            "properties": {
                "titulo": {"bsonType": "string", "minLength": 1, "maxLength": 120},
                "padrao": {
                    "enum": ["camadas", "origem", "ciclo", "fracionamento", "ponte", "outro"]
                },
                "status": {"enum": ["aberto", "em_analise", "arquivado"]},
                "contas": {"bsonType": "array", "minItems": 1, "items": {"bsonType": "string"}},
                "transacoes": {"bsonType": "array", "items": {"bsonType": "objectId"}},
                "valor_total_centavos": {"bsonType": _INT, "minimum": 0},
                "parametros": {"bsonType": "object"},
                "notas": _NOTAS,
                "criado_em": {"bsonType": "date"},
                "atualizado_em": {"bsonType": "date"},
            },
        }
    },
}


@lru_cache(maxsize=1)
def cliente() -> MongoClient:
    # tz_aware=True: as datas voltam como datetime UTC, e não como datetime "ingênuo".
    return MongoClient(MONGO_URI, tz_aware=True, serverSelectionTimeoutMS=3000)


_banco_atual: Database | None = None


def banco() -> Database:
    """Banco em uso. Os testes trocam para `lavagem_test` com `usar_banco`."""
    global _banco_atual
    if _banco_atual is None:
        _banco_atual = cliente()[MONGO_DB]
    return _banco_atual


def usar_banco(nome: str) -> Database:
    global _banco_atual
    _banco_atual = cliente()[nome]
    return _banco_atual


def criar_indices(db: Database | None = None) -> None:
    """Cria os índices se ainda não existirem (create_index é idempotente)."""
    db = db if db is not None else banco()
    for nome, chaves in INDICES_TRANSACOES:
        db[TRANSACOES].create_index(chaves, name=nome)
    db[CONTAS].create_index([("titular", TEXT)], name="titular_text", default_language="portuguese")
    for nome, chaves in INDICES_CASOS:
        db[CASOS].create_index(chaves, name=nome)


def aplicar_esquemas(db: Database | None = None) -> None:
    """Cria (ou atualiza com collMod) cada coleção com seu validador. Idempotente."""
    db = db if db is not None else banco()
    existentes = set(db.list_collection_names())
    for nome, validador in ESQUEMAS.items():
        opcoes = {"validator": validador, "validationLevel": "strict", "validationAction": "error"}
        if nome in existentes:
            db.command("collMod", nome, **opcoes)
        else:
            db.create_collection(nome, **opcoes)


def preparar_banco(db: Database | None = None) -> None:
    """Aplica os esquemas de validação e cria os índices."""
    db = db if db is not None else banco()
    aplicar_esquemas(db)
    criar_indices(db)


# Modos do servidor. O padrão do projeto é o MongoDB instalado na máquina, que sobe
# como STANDALONE (sem transações) até o replica set ser habilitado no mongod.cfg e iniciado.
REPLICA_SET = "replica_set"
REPLICA_SET_NAO_INICIADO = "replica_set_nao_iniciado"
STANDALONE = "standalone"
SHARDED = "sharded"

MODOS_COM_TRANSACAO = {REPLICA_SET, SHARDED}


def modo_do_hello(info: dict) -> str:
    """Classifica o servidor pela resposta do comando `hello`."""
    if info.get("msg") == "isdbgrid":
        return SHARDED
    if info.get("setName"):
        return REPLICA_SET
    if info.get("isreplicaset"):
        # mongod iniciado com replSetName, mas rs.initiate() nunca rodou: recusa escritas.
        return REPLICA_SET_NAO_INICIADO
    return STANDALONE


def modo_servidor(db: Database | None = None) -> str:
    db = db if db is not None else banco()
    return modo_do_hello(db.client.admin.command("hello"))


def suporta_transacoes(db: Database | None = None) -> bool:
    """Transações multi-documento exigem replica set (ou cluster sharded)."""
    return modo_servidor(db) in MODOS_COM_TRANSACAO


def nome_do_replica_set(opcoes_linha_de_comando: dict) -> str | None:
    """Nome do replica set configurado (mongod.cfg ou --replSet), a partir de getCmdLineOpts."""
    replicacao = opcoes_linha_de_comando.get("parsed", {}).get("replication", {})
    return replicacao.get("replSetName") or replicacao.get("replSet")


def porta_do_servidor(opcoes_linha_de_comando: dict) -> int:
    """Porta em que o mongod escuta (net.port do mongod.cfg ou --port); 27017 se omitida."""
    return int(opcoes_linha_de_comando.get("parsed", {}).get("net", {}).get("port", 27017))


def iniciar_replica_set(c: MongoClient | None = None, espera_s: float = 20.0) -> str:
    """Roda o equivalente a rs.initiate() com um único membro e espera virar primário.

    Só age no modo REPLICA_SET_NAO_INICIADO; nos outros modos devolve o modo sem mudar nada.
    O membro é anunciado como localhost:<porta em que o mongod escuta>, igual ao que o
    docker-compose faz. A porta vem do próprio servidor, não do cliente: com Docker, a porta
    publicada no computador pode ser outra.
    """
    c = c if c is not None else cliente()
    modo = modo_do_hello(c.admin.command("hello"))
    if modo != REPLICA_SET_NAO_INICIADO:
        return modo
    opcoes = c.admin.command("getCmdLineOpts")
    nome = nome_do_replica_set(opcoes) or "rs0"
    porta = porta_do_servidor(opcoes)
    c.admin.command(
        "replSetInitiate", {"_id": nome, "members": [{"_id": 0, "host": f"localhost:{porta}"}]}
    )
    limite = time.monotonic() + espera_s
    while time.monotonic() < limite:
        if c.admin.command("hello").get("isWritablePrimary"):
            return REPLICA_SET
        time.sleep(0.5)
    raise TimeoutError(
        f"o replica set {nome} foi iniciado, mas não virou primário em {espera_s:.0f} s"
    )
