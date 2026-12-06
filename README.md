# Lavagem em grafos

**Seguindo o dinheiro com MongoDB.** Uma base de transferências bancárias (fictícias) e uma interface que encontra, desenha e anima os esquemas clássicos de lavagem de dinheiro, com toda a investigação feita por consultas de agregação do MongoDB.

![Três ciclos encontrados; o selecionado aparece colorido, salto a salto](docs/ciclos.png)

Mini-projeto da disciplina de Tópicos Avançados em Banco de Dados. A proposta era guardar dados no MongoDB e extrair deles informação. Aqui, os dados são 500 contas e 4.141 transferências, e a informação é a resposta às perguntas de quem investiga lavagem de dinheiro.

📄 **Relatório completo (PDF):** [docs/relatorio/relatorio.pdf](docs/relatorio/relatorio.pdf). Explica o projeto, o modelo de dados, cada consulta e os comandos do MongoDB usados, com figuras.

## Em resumo

- **O problema vira um grafo.** Cada conta é um ponto e cada transferência é uma seta. Os esquemas de lavagem são formatos que se procuram nesse grafo.
- **A investigação acontece dentro do banco.** Cada pergunta é uma pipeline de agregação (`$graphLookup`, `$group`, `$unionWith`, `$facet`, `$lookup`).
- **O banco fica visível.** Ao lado de cada resultado, a tela mostra a consulta que rodou, quanto tempo levou e o `explain()`.
- **O resultado é verificável.** O gerador de dados planta casos de cada esquema e anota onde estão. Um script confere se as consultas encontram todos.
- **Também escreve no banco.** Cadastro de contas, transferência e estorno (com **transação multi-documento**) e registro de casos, com **validação de esquema** em todas as coleções.

## Os esquemas procurados

![Os quatro formatos de lavagem procurados no grafo](docs/figuras/padroes.svg)

| Aba | Pergunta | O que revela |
|---|---|---|
| **Rastrear** | Para onde foi o dinheiro desta conta? | Camadas: repasses em cadeia para afastar o dinheiro da origem |
| **Origem** | De onde veio o dinheiro desta conta? | O mesmo caminho, de trás para frente, até a fonte |
| **Ciclos** | Tem dinheiro saindo e voltando para a mesma conta? | *Round-tripping*: a volta que transforma dinheiro sujo em "receita" |
| **Fracionamento** | Quem faz várias transferências logo abaixo do limite no mesmo dia? | *Smurfing*: fatiar o valor para não ser comunicado às autoridades |
| **Pontes** | Quem recebe muito e repassa quase tudo em seguida? | Conta laranja: só serve de passagem |
| **Visão geral** | Como o dinheiro circula na base? | Quem mais movimenta, por canal, por tipo, por país e por semana |
| **Contas** | Quem é esta conta, quanto tem e o que movimentou? | Cadastro, transferência e estorno |
| **Casos** | Quais achados foram salvos para investigar? | Status, notas e acompanhamento de cada caso |

Os resultados são **sinais para investigar**, não acusações: uma conta que repassa quase tudo pode ser um intermediário legítimo.

## Números da base de demonstração

| Item | Valor |
|---|---|
| Contas | 500 (cerca de 20% empresas) |
| Transferências | 4.141, de 01/01/2026 a 31/03/2026 |
| Volume total | R$ 8.449.947,42 (média de R$ 2.040,56) |
| Casos plantados | 1 cadeia de camadas, 3 ciclos, 4 contas de fracionamento, 2 pontes |
| Encontrados pelas consultas | todos |
| Testes automatizados | 91 |

## Rodando na sua máquina

O projeto funciona com o MongoDB **instalado direto na máquina** (o padrão) ou com o MongoDB **em Docker**. Os dois usam o mesmo endereço, `localhost:27017`, então os comandos da aplicação são os mesmos.

Você precisa de [uv](https://docs.astral.sh/uv/) (para o Python 3.12) e de uma das duas opções abaixo.

### Opção padrão: MongoDB instalado na máquina

1. Instale o **MongoDB Community Server 7** ou mais novo ([download](https://www.mongodb.com/try/download/community)). No Windows, deixe marcada a opção de instalar como serviço; no Linux e no macOS, use o pacote oficial ou o Homebrew. O serviço sobe na porta 27017.
2. Habilite o **replica set**, necessário para as transações multi-documento (passo recomendado, feito uma vez). Acrescente ao arquivo de configuração do `mongod`:

   ```yaml
   replication:
     replSetName: rs0
   ```

   | Sistema | Arquivo de configuração | Reiniciar o serviço |
   |---|---|---|
   | Windows | `C:\Program Files\MongoDB\Server\<versão>\bin\mongod.cfg` | `Restart-Service MongoDB` (PowerShell como administrador) |
   | Linux | `/etc/mongod.conf` | `sudo systemctl restart mongod` |
   | macOS (Homebrew) | `/opt/homebrew/etc/mongod.conf` | `brew services restart mongodb-community` |

3. Rode a aplicação:

```bash
uv sync                                                # instala as dependências
uv run python backend/scripts/iniciar_replica_set.py   # inicia o replica set (o rs.initiate), só na 1ª vez
uv run python backend/scripts/gerar_dados.py           # cria os dados (leva menos de 1 s)
uv run python backend/scripts/verificar_gabarito.py    # confere se tudo é encontrado
uv run uvicorn app.main:app --app-dir backend          # abre em http://localhost:8000
```

O `iniciar_replica_set.py` faz o papel do `rs.initiate()` sem precisar do `mongosh` (que no Windows é instalado à parte). Ele detecta o modo do servidor e diz o que fazer: se o replica set já está ativo, só confirma; se foi configurado e nunca iniciado, inicia; se o `mongod` está sem replica set, mostra os passos acima. Pode rodar quantas vezes quiser.

**Pular o passo 2 também funciona.** Sem replica set, todas as consultas e telas funcionam, mas transferência e estorno deixam de ser atômicos: a API faz os passos em sequência, desfaz à mão o que der em caso de falha e responde `"atomica": false`. O indicador no canto superior direito da interface mostra "sem transações" nesse caso.

### Alternativa: MongoDB em Docker

Com [Docker](https://docs.docker.com/get-docker/), um comando sobe o MongoDB 7 já como replica set de um nó (o próprio compose o inicia). Use isto **no lugar** da instalação local; os dois não podem ocupar a porta 27017 ao mesmo tempo.

```bash
docker compose up -d                                  # MongoDB 7 em replica set, na porta 27017
uv sync
uv run python backend/scripts/gerar_dados.py
uv run python backend/scripts/verificar_gabarito.py
uv run uvicorn app.main:app --app-dir backend
```

Se você já tinha o container antigo, sem replica set, recrie-o com `docker compose up -d --force-recreate` e rode o `gerar_dados.py` de novo.

### Outras opções

Para abrir de outro aparelho da mesma rede (o celular, por exemplo), acrescente `--host 0.0.0.0` ao último comando e acesse `http://<ip-do-computador>:8000`. A interface funciona em telas pequenas.

Para usar outro servidor ou outra porta, defina `MONGO_URI` (padrão `mongodb://localhost:27017/?directConnection=true`) e `MONGO_DB` (padrão `lavagem`).

<details>
<summary>Sem uv</summary>

```bash
python -m venv .venv
# ative o ambiente (.venv\Scripts\activate no Windows, source .venv/bin/activate no Linux/macOS)
pip install fastapi uvicorn pymongo pytest httpx
```

Depois, use os mesmos comandos sem o `uv run`.
</details>

<details>
<summary>Se algo der errado</summary>

| O que aparece | Causa | O que fazer |
|---|---|---|
| "MongoDB indisponível em localhost:27017" | o serviço não está no ar | inicie o serviço do MongoDB (ou `docker compose up -d`) |
| "Replica set não iniciado" no topo da interface | `replSetName` configurado, mas `rs.initiate()` nunca rodou; o `mongod` recusa escritas | `uv run python backend/scripts/iniciar_replica_set.py` |
| "sem transações" no topo da interface | `mongod` sem replica set | opcional: habilite o replica set (passo 2) |
| erro ao subir o Docker na porta 27017 | o MongoDB local já usa a porta | pare um dos dois |
</details>

## Usando a interface

1. Escolha uma **aba** no topo. As de **Investigar** fazem uma pergunta ao grafo; as de **Base de dados** abrem páginas de consulta e escrita.
2. Ajuste os campos, se quiser. Todos vêm preenchidos com valores que funcionam.
3. Clique em **Consultar** (ou em **Ver um exemplo**, com o grafo ainda vazio).

As cinco primeiras abas (Rastrear a Pontes) desenham um grafo e revelam o dinheiro **salto a salto** (um salto é uma transferência no caminho). O botão ⓘ explica o esquema que a aba procura.

**Como ler o grafo:**

- **Círculo** é pessoa física e **quadrado** é empresa.
- Quanto **maior o nó**, mais dinheiro passou pela conta. Quanto **mais grossa a seta**, maior a transferência.
- A **cor** indica o salto em que a conta foi alcançada (azul no começo, amarelo no fim).
- Passe o mouse (ou toque) para ver detalhes. **Duplo clique** num nó rastreia a partir dele.

**O painel à direita** mostra a **pipeline executada** (pronta para colar no `mongosh`), o **resultado** com o tempo da consulta e o botão **Ver explain()**, que mostra como o banco executou a consulta. Ele também tem **Salvar como caso** e **Colocar contas em observação**.

![A cadeia de camadas a partir de C-0096, com a consulta executada ao lado](docs/rastrear.png)

As outras três abas são páginas próprias:

- **Visão geral:** totais (transações, volume, ticket médio, período), rankings de quem mais movimentou, enviou e recebeu, e o volume por canal, por tipo de titular, por país de destino e por semana. Clicar numa conta do ranking rastreia a partir dela.
- **Contas:** busca por id ou titular (modo **regex** ou **texto**, e **Comparar no explain()**), ficha com saldo, totais, status e notas, extrato com botão **Estornar**, formulários de **transferência** e de **nova conta**, e **Excluir conta**.
- **Casos:** lista dos casos salvos (filtro por status e padrão) e o detalhe do caso: título, status, notas, contas e transações.

![Visão geral: totais e rankings calculados por um único $facet](docs/visao-geral.png)

![Contas: ficha da conta C-0149, com saldo e totais, e os formulários de nova conta e de transferência](docs/contas.png)

![Casos: um ciclo salvo, em análise, com as notas do investigador](docs/casos.png)

<details>
<summary>O que significam os campos</summary>

| Campo | Onde aparece | O que faz |
|---|---|---|
| **Conta** | Rastrear, Origem, Ciclos | Onde a busca começa. Em Ciclos é opcional: vazio procura na base toda |
| **Saltos** | Rastrear, Origem, Ciclos | Quantas transferências de distância seguir, ou o tamanho máximo do ciclo |
| **Valor mín.** | Rastrear, Origem, Ciclos | Ignora transferências menores, para deixar só o dinheiro grande |
| **De / Até** | Rastrear, Origem | Considera só as transferências nesse período |
| **Janela (h)** | Ciclos | Tempo máximo entre a primeira e a última transferência do ciclo |
| **Janela (h)** | Pontes | Tamanho do período em que entrada e saída são comparadas |
| **Limite e Margem** | Fracionamento | Definem a faixa "logo abaixo do limite": R$ 10 mil com 15% vai de R$ 8.500 a R$ 9.999,99 |
| **Mín. transações e Total mín.** | Fracionamento | Quantas transações na faixa, no mesmo dia, e quanto precisam somar |
| **Razão mín. / máx.** | Pontes | Saída ÷ entrada. Entre 0,85 e 1,05 significa "repassou quase tudo" |
| **Mín. contrapartes** | Pontes | Mínimo de contas diferentes de onde recebeu e para onde mandou |
</details>

## Roteiro para uma demonstração

Com os dados padrão (semente 42), os casos plantados estão nestas contas:

| Esquema | Contas |
|---|---|
| Camadas | `C-0096 → C-0480 → C-0384 → C-0493 → C-0447 → C-0475` |
| Ciclos | `C-0020 → C-0005 → C-0153`, `C-0291 → C-0309 → C-0055 → C-0476`, `C-0172 → … → C-0279` |
| Fracionamento | `C-0269`, `C-0253`, `C-0456`, `C-0481` |
| Pontes | `C-0149`, `C-0449` |

1. **Rastrear** `C-0096` com 5 saltos e veja a cadeia aparecer, um salto por vez.
2. Clique em **Ver explain()**. Com o índice, cada salto examina 4 documentos; sem ele, 4.141.
3. **Ciclos**, **Fracionamento** e **Pontes** com os valores padrão. Clique em cada achado para destacá-lo.
4. **Visão geral:** as contas que lideram os rankings são as dos esquemas plantados.
5. **Contas:** abra `C-0149` e transfira mais do que o saldo. A API responde **409** e nada muda. Depois transfira com saldo e veja os dois saldos mudarem juntos; em seguida, estorne.
6. **Ciclos** de novo: selecione um ciclo, **Salvar como caso**, abra o caso na aba **Casos**, mude o status e acrescente uma nota.
7. **Contas**, busque `silva` e clique em **Comparar no explain()**: o regex examina 500 documentos; o `$text`, 31.

Os passos 5 a 7 alteram os dados. Para voltar ao estado original (e esvaziar os casos), rode `uv run python backend/scripts/gerar_dados.py`.

---

## Parte técnica

Daqui para baixo, o detalhe de como o MongoDB é usado. O [relatório em PDF](docs/relatorio/relatorio.pdf) traz o mesmo conteúdo em formato de texto corrido, com mais explicações.

## Arquitetura

![Arquitetura: navegador, API e MongoDB](docs/figuras/arquitetura.svg)

- **Navegador:** página única em Mithril.js 2, sem etapa de build. O d3-force calcula só a posição dos nós; o desenho e a animação são em SVG.
- **API:** Python 3.12, FastAPI, pymongo (síncrono) e Pydantic v2. Valida os parâmetros, monta a pipeline, executa e devolve o resultado **junto com a pipeline** e as estatísticas (tempo, documentos examinados).
- **MongoDB 7**, instalado na máquina (padrão) ou em Docker, de preferência como replica set de um único nó (`rs0`), exigência das transações multi-documento. Sem replica set, tudo funciona, mas as escritas deixam de ser atômicas.

## Modelo de dados

![Coleções, referências e arrays embutidos](docs/figuras/modelo-dados.svg)

São quatro coleções no banco `lavagem`:

| Coleção | Papel | Campos |
|---|---|---|
| `contas` | os nós do grafo | `_id` (`C-0042`), `titular`, `tipo` (PF/PJ), `pais`, `aberta_em`, `saldo_centavos`, `status`, `notas[]` |
| `transacoes` | as arestas | `origem`, `destino`, `valor_centavos`, `data`, `canal` (PIX/TED/BOLETO/DINHEIRO) |
| `casos` | achados salvos | `titulo`, `padrao`, `status`, `contas[]`, `transacoes[]` (ids), `valor_total_centavos`, `parametros`, `notas[]`, `criado_em`, `atualizado_em` |
| `gabarito` | o que o gerador plantou | só o `verificar_gabarito.py` lê |

```js
// contas                                   // transacoes
{                                           {
  _id: "C-0149",                              _id: ObjectId("…"),
  titular: "Bruno Santos",                    origem: "C-0096",
  tipo: "PF", pais: "BR",                     destino: "C-0480",
  aberta_em: ISODate("2019-08-21"),           valor_centavos: 10560000,
  saldo_centavos: 4290361,                    data: ISODate("2026-02-11T14:31Z"),
  status: "ativa",                            canal: "TED"
  notas: []                                 }
}
```

**Decisões de modelagem:**

- **Transações como lista de arestas.** Cada transferência é um documento próprio que referencia as duas contas. É o formato que o `$graphLookup` percorre: liga o `destino` de uma aresta à `origem` da próxima.
- **Dinheiro em centavos inteiros**, nunca `float`, para não acumular erro de arredondamento.
- **Datas como `Date` do BSON**, porque `$dateTrunc` e as comparações de janela precisam do tipo data.
- **Embutir ou referenciar.** Em `casos`, as **notas** ficam **embutidas** (só existem junto do caso e são lidas com ele). As **contas** e **transações** são **referências**, porque existem por conta própria e mudam: o saldo de uma conta não pode ficar copiado dentro do caso.
- **Sem chave estrangeira.** O MongoDB não impede apagar uma conta que ainda aparece em `transacoes`. A API impede: só contas sem transações podem ser excluídas (409 caso contrário).

**Gerador.** `backend/scripts/gerar_dados.py` é determinístico: a mesma semente (42) gera exatamente o mesmo banco, inclusive os `ObjectId`s (data + contador). Ele apaga as coleções, recria validadores e índices com `preparar_banco()`, insere 4.000 transferências comuns e planta os casos, registrando cada um em `gabarito`.

## Consultas de investigação

Cada uma fica em `backend/app/consultas/` e expõe uma função `montar()` que devolve a pipeline. As pipelines abaixo são as geradas com os parâmetros padrão, na sintaxe do `mongosh`.

| Consulta | Estágios principais | Resultado padrão | Tempo |
|---|---|---|---|
| Rastrear | `$graphLookup` ligando `destino` → `origem` | cadeia de 6 contas, 16 arestas | ~2 ms |
| Origem | `$graphLookup` no sentido inverso | | |
| Ciclos | `$group` acha candidatas, `$graphLookup`, `$match` com `$expr` | 3 ciclos de 12 candidatas | ~6 ms |
| Fracionamento | `$match` na faixa de valor, `$group` por conta e dia (`$dateTrunc`) | 4 contas | ~3 ms |
| Pontes | `$group` das entradas, `$unionWith` das saídas, `$group`, razão | 2 contas | ~80 ms |
| Visão geral | um único `$facet` com oito sub-pipelines | | ~100 ms |

### Rastrear e Origem: `$graphLookup`

![O $graphLookup expande a fronteira a cada salto](docs/figuras/graphlookup.svg)

```js
db.contas.aggregate([
  { $match: { _id: "C-0096" } },
  { $graphLookup: {
      from: "transacoes",
      startWith: "$_id",
      connectFromField: "destino",   // a conta que recebeu…
      connectToField: "origem",      // …é a origem da próxima transferência
      as: "arestas",
      maxDepth: 4,                   // 5 saltos (o primeiro é a profundidade 0)
      depthField: "nivel",
      restrictSearchWithMatch: { valor_centavos: { $gte: 100000 } }   // opcional
  } },
  { $project: { arestas: 1 } }
])
```

O `nivel` diz em que salto cada transferência foi alcançada; a interface usa isso para revelar o grafo aos poucos. A consulta **Origem** é a mesma com `connectFromField: "origem"` e `connectToField: "destino"`.

### Fracionamento: `$match` + `$group` por dia

```js
db.transacoes.aggregate([
  { $match: { valor_centavos: { $gte: 850000, $lt: 1000000 } } },     // R$ 8.500,00 a R$ 9.999,99
  { $group: {
      _id: { origem: "$origem", dia: { $dateTrunc: { date: "$data", unit: "day" } } },
      qtd: { $sum: 1 }, total: { $sum: "$valor_centavos" }, transacoes: { $push: "$_id" }
  } },
  { $match: { qtd: { $gte: 8 }, total: { $gte: 5000000 } } },        // 8+ transações, R$ 50 mil+
  { $sort: { total: -1 } },
  { $lookup: { from: "transacoes", localField: "transacoes", foreignField: "_id", as: "arestas" } }
])
```

### Ciclos: candidatas + `$graphLookup` + `$expr`

Para não disparar um `$graphLookup` por conta da base, a pipeline primeiro acha as **candidatas** (contas que enviam e recebem acima do valor mínimo) e só expande essas. Há ciclo quando alguma aresta alcançada volta para a própria candidata:

```js
db.transacoes.aggregate([
  { $match: { valor_centavos: { $gte: 5000000 } } },
  { $project: { pontas: [ { conta: "$origem", saida: 1, entrada: 0 },
                          { conta: "$destino", saida: 0, entrada: 1 } ] } },
  { $unwind: "$pontas" },
  { $group: { _id: "$pontas.conta", saidas: { $sum: "$pontas.saida" }, entradas: { $sum: "$pontas.entrada" } } },
  { $match: { saidas: { $gte: 1 }, entradas: { $gte: 1 } } },
  { $graphLookup: { from: "transacoes", startWith: "$_id", connectFromField: "destino",
                    connectToField: "origem", as: "arestas", maxDepth: 4, depthField: "nivel",
                    restrictSearchWithMatch: { valor_centavos: { $gte: 5000000 } } } },
  { $match: { $expr: { $in: [ "$_id", "$arestas.destino" ] } } }
])
```

O `$graphLookup` devolve o **conjunto** de arestas alcançadas, não os caminhos. O caminho de cada ciclo (em ordem cronológica e dentro da janela) é remontado em Python, em `reconstruir()` de `backend/app/consultas/ciclos.py`. É o único trecho da investigação fora do banco.

### Pontes: `$unionWith`

```js
db.transacoes.aggregate([
  { $group: { _id: { conta: "$destino", janela: { $dateTrunc: { date: "$data", unit: "hour", binSize: 24 } } },
              entrada: { $sum: "$valor_centavos" }, origens: { $addToSet: "$origem" } } },
  { $unionWith: { coll: "transacoes", pipeline: [
      { $group: { _id: { conta: "$origem", janela: { … } },
                  saida: { $sum: "$valor_centavos" }, destinos: { $addToSet: "$destino" } } } ] } },
  { $group: { _id: "$_id", entrada: { $sum: { $ifNull: ["$entrada", 0] } },
                         saida: { $sum: { $ifNull: ["$saida", 0] } }, … } },
  { $addFields: { razao: { $divide: ["$saida", "$entrada"] } } },
  { $match: { razao: { $gte: 0.85, $lte: 1.05 },
              $expr: { $and: [ { $gte: [ { $size: "$origens" }, 3 ] }, { $gte: [ { $size: "$destinos" }, 3 ] } ] } } }
])
```

## Visão geral: `$facet`

![A coleção é lida uma vez; cada sub-pipeline produz um ranking](docs/figuras/facet.svg)

`GET /api/visao-geral?top=10` roda **uma** agregação: o `$facet` executa oito sub-pipelines sobre a mesma entrada e devolve um único documento.

```js
db.transacoes.aggregate([ { $facet: {
  mais_enviaram: [
    { $group: { _id: "$origem", qtd: { $sum: 1 }, total_centavos: { $sum: "$valor_centavos" } } },
    { $sort: { total_centavos: -1, _id: 1 } },
    { $limit: 10 },
    { $lookup: { from: "contas", localField: "_id", foreignField: "_id", as: "c" } },
    { $project: { _id: 0, conta: "$_id", titular: { $first: "$c.titular" }, total_centavos: 1, qtd: 1 } }
  ],
  por_tipo: [
    // agrupa por conta antes de juntar com contas: no máximo 500 lookups em vez de 4.141
    { $group: { _id: "$origem", qtd: { $sum: 1 }, total_centavos: { $sum: "$valor_centavos" } } },
    { $lookup: { from: "contas", localField: "_id", foreignField: "_id", as: "c" } },
    { $group: { _id: { $first: "$c.tipo" }, qtd: { $sum: "$qtd" }, total_centavos: { $sum: "$total_centavos" } } }
  ],
  por_semana: [
    { $group: { _id: { $dateTrunc: { date: "$data", unit: "week", startOfWeek: "monday" } }, … } },
    { $sort: { _id: 1 } }
  ]
  // e ainda: resumo, por_canal, mais_receberam, mais_movimentaram, por_pais_destino
} } ])
```

Agrupar antes do `$lookup` levou a visão geral de cerca de 650 ms para cerca de 100 ms, com o mesmo resultado.

| Canal | Transações | Volume |
|---|---:|---:|
| PIX | 2.267 | R$ 4.238.541,81 |
| TED | 854 | R$ 3.402.425,48 |
| Dinheiro | 432 | R$ 507.775,62 |
| Boleto | 588 | R$ 301.204,51 |

O ranking de quem mais movimentou é liderado por `C-0149` (ponte), seguido por `C-0480`, `C-0384`, `C-0493` e `C-0447` (a cadeia de camadas): um ranking simples já aponta para as contas que as consultas de grafo identificam.

## Índices e `explain()`

```js
db.transacoes.createIndex({ origem: 1, data: 1 })     // $graphLookup para frente, extrato
db.transacoes.createIndex({ destino: 1, data: 1 })    // $graphLookup para trás (Origem)
db.transacoes.createIndex({ data: 1 })
db.transacoes.createIndex({ valor_centavos: 1 })      // fracionamento e ciclos
db.contas.createIndex({ titular: "text" }, { default_language: "portuguese" })   // titular_text
db.casos.createIndex({ status: 1, criado_em: -1 })    // lista de casos por status
```

Os índices são criados de forma idempotente na inicialização da API (`preparar_banco()` em `backend/app/db.py`) e pelo gerador.

![Documentos examinados com e sem índice](docs/figuras/indices.svg)

O `explain()` do `$graphLookup` não detalha as buscas internas que ele faz a cada salto. Por isso o `/api/explain` mede à parte a busca de um salto, com o índice e forçando a leitura completa:

```js
db.transacoes.find({ origem: "C-0096" }).explain("executionStats")                         // IXSCAN: 4 docs
db.transacoes.find({ origem: "C-0096" }).hint({ $natural: 1 }).explain("executionStats")  // COLLSCAN: 4.141
db.contas.find({ titular: { $regex: "silva", $options: "i" } }).explain("executionStats") // COLLSCAN: 500
db.contas.find({ $text: { $search: "silva" } }).explain("executionStats")                  // TEXT_MATCH: 31
```

As duas buscas por nome não devolvem o mesmo conjunto: o regex procura um trecho de texto, o `$text` procura palavras reduzidas ao radical do português.

## Escrevendo no banco (CRUD)

A API de escrita fica em `backend/app/crud/`. Cada operação usa um comando diferente:

| Operação | Rota | Comando do MongoDB |
|---|---|---|
| Criar conta | `POST /api/contas` (201) | `insert_one` (o id `C-NNNN` é o próximo da sequência) |
| Abrir conta, com totais e extrato | `GET /api/contas/{id}` | `find_one` + `aggregate` (`$group` dos totais) + `find` ordenado, limite 20 |
| Buscar contas | `GET /api/contas?q=&modo=regex\|texto` | `find` com `$regex` ou `$text` (ordenado por `textScore`) |
| Comparar as buscas | `GET /api/contas/explain-busca?q=` | `explain` de cada `find` |
| Editar titular, status ou nota | `PATCH /api/contas/{id}` | `find_one_and_update` com `$set` e `$push` (nota) |
| Mudar o status de várias contas | `PATCH /api/contas` | `update_many` com `$set`, filtro `$in` |
| Excluir conta | `DELETE /api/contas/{id}` (204) | `count_documents` + `delete_one` (só sem transações) |
| Transferir | `POST /api/transacoes` (201) | **transação**: 2 × `update_one` com `$inc` e `insert_one` |
| Estornar | `DELETE /api/transacoes/{id}` | **transação**: `find_one_and_delete` e 2 × `update_one` com `$inc` |
| Criar caso | `POST /api/casos` (201) | `aggregate` (`$group` soma o valor) + `insert_one` |
| Listar casos | `GET /api/casos?status=&padrao=&limite=` | `aggregate` (`$match`, `$sort`, `$limit`, `$size`) |
| Abrir caso | `GET /api/casos/{id}` | `aggregate` com dois `$lookup` |
| Editar caso | `PATCH /api/casos/{id}` | `find_one_and_update` com `$set` e `$push` (nota) |
| Excluir caso | `DELETE /api/casos/{id}` (204) | `delete_one` |

```js
// acrescentar uma nota e mudar o status numa única operação atômica
db.contas.findOneAndUpdate(
  { _id: "C-0149" },
  { $set: { status: "em_observacao" }, $push: { notas: { texto: "Repassa 95% no mesmo dia", em: new Date() } } },
  { returnDocument: "after" }
)

// abrir um caso: junta as contas e transações referenciadas
db.casos.aggregate([
  { $match: { _id: ObjectId("…") } },
  { $lookup: { from: "contas",     localField: "contas",     foreignField: "_id", as: "contas_info" } },
  { $lookup: { from: "transacoes", localField: "transacoes", foreignField: "_id", as: "transacoes_info" } }
])
```

**Limites e erros.** Titular e título do caso: até 120 caracteres. Nota: 1 a 500. Caso: 1 a 50 contas e até 500 transações. Lote de contas: 1 a 100. Valores em centavos inteiros. Os erros vêm como `{"detail": "..."}`:

| Código | Quando |
|---|---|
| 404 | conta, transação ou caso inexistente |
| 409 | saldo insuficiente, conta bloqueada, exclusão de conta que tem transações, estorno sem saldo no destino |
| 422 | entrada inválida (origem igual ao destino, valor menor que 1, nenhum campo na edição) |

## Transações multi-documento

![Os três passos de uma transferência dentro de with_transaction](docs/figuras/transacao.svg)

Transferir mexe em três documentos: debita a origem, credita o destino e grava a transação. Ou os três acontecem, ou nenhum. A regra de negócio está no **filtro** do débito, que só casa se a conta não estiver bloqueada e tiver saldo; verificar e debitar na mesma operação evita condição de corrida. Trecho de `backend/app/crud/transacoes.py`:

```python
def passos(sessao):
    debito = b.contas.update_one(
        {"_id": origem, "status": {"$ne": "bloqueada"}, "saldo_centavos": {"$gte": valor}},
        {"$inc": {"saldo_centavos": -valor}},
        session=sessao,
    )
    if debito.matched_count == 0:
        raise _falha_conta(origem, "origem", sessao)      # 404 ou 409: aborta a transação
    credito = b.contas.update_one(
        {"_id": destino, "status": {"$ne": "bloqueada"}},
        {"$inc": {"saldo_centavos": valor}},
        session=sessao,
    )
    if credito.matched_count == 0:
        raise _falha_conta(destino, "destino", sessao)    # o débito acima é desfeito
    b.transacoes.insert_one(doc, session=sessao)
    return doc

with cliente.start_session() as sessao:
    criada = sessao.with_transaction(passos)              # commit, ou abort na exceção
```

O estorno faz o caminho inverso, também numa transação: `find_one_and_delete` na transferência, débito no destino (se tiver saldo) e crédito na origem.

**Por que o replica set.** O MongoDB só aceita transações multi-documento em replica set (ou cluster com shards), porque elas dependem do *oplog* e das sessões lógicas. Basta um replica set de um único nó.

**MongoDB instalado na máquina (padrão).** O `mongod` instalado sobe como *standalone*. Com `replication.replSetName: rs0` no arquivo de configuração, ele passa a ser membro de um replica set, mas só aceita escritas depois do `rs.initiate()`. O `backend/scripts/iniciar_replica_set.py` faz isso pelo driver, lendo do próprio servidor o nome do replica set e a porta (`getCmdLineOpts`):

```python
c.admin.command("replSetInitiate", {"_id": "rs0", "members": [{"_id": 0, "host": "localhost:27017"}]})
```

**Docker (alternativa).** O `docker-compose.yml` sobe o servidor com `--replSet rs0` e o healthcheck o inicia na primeira vez:

```yaml
services:
  mongo:
    image: mongo:7
    command: ["--replSet", "rs0", "--bind_ip_all"]
    healthcheck:
      test: ["CMD", "mongosh", "--quiet", "--eval",
             "try { rs.status().ok } catch (e) { rs.initiate({_id: 'rs0', members: [{_id: 0, host: 'localhost:27017'}]}).ok }"]
```

A API conecta com `mongodb://localhost:27017/?directConnection=true` nos dois casos, para falar direto com o nó em vez de seguir o endereço anunciado pelo replica set.

**Os quatro modos do servidor.** `db.modo_servidor()` classifica o servidor pela resposta do comando `hello`, e o `/api/saude` informa o modo e se as transferências são atômicas:

| Modo | Como aparece no `hello` | Comportamento da API |
|---|---|---|
| `replica_set` | tem `setName` | transferência e estorno em transação (`"atomica": true`) |
| `sharded` | `msg: "isdbgrid"` (mongos) | idem |
| `standalone` | sem `setName` nem `isreplicaset` | passos em sequência com compensação manual (`"atomica": false`) |
| `replica_set_nao_iniciado` | `isreplicaset: true`, sem `setName` | o `mongod` recusa escritas; a API responde 503 explicando como iniciar |

A aba Contas mostra se a última escrita foi atômica.

## Validação de esquema (`$jsonSchema`)

Cada coleção tem um validador com `validationLevel: "strict"` e `validationAction: "error"`, criado em `backend/app/db.py`. É a segunda barreira, depois do Pydantic na API, e vale também para quem escreve no banco por fora da aplicação.

```js
db.createCollection("transacoes", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["origem", "destino", "valor_centavos", "data", "canal"],
      properties: {
        origem:         { bsonType: "string", minLength: 1, maxLength: 32 },
        destino:        { bsonType: "string", minLength: 1, maxLength: 32 },
        valor_centavos: { bsonType: ["int", "long"], minimum: 1 },
        data:           { bsonType: "date" },
        canal:          { enum: ["PIX", "TED", "BOLETO", "DINHEIRO"] }
      }
    },
    $expr: { $ne: ["$origem", "$destino"] }      // sem autotransferência
  },
  validationLevel: "strict",
  validationAction: "error"
})
```

O `$jsonSchema` não compara um campo com outro, por isso a regra "origem diferente do destino" vai num `$expr` ao lado. Um documento inválido falha com o erro 121 (*Document failed validation*).

| Coleção | Regras principais |
|---|---|
| `contas` | `saldo_centavos` inteiro ≥ 0, `tipo` em PF/PJ, `status` em ativa/em_observacao/bloqueada, `pais` com duas letras maiúsculas, notas de 1 a 500 caracteres |
| `transacoes` | `valor_centavos` inteiro ≥ 1, `canal` em PIX/TED/BOLETO/DINHEIRO, origem ≠ destino |
| `casos` | `padrao` em camadas/origem/ciclo/fracionamento/ponte/outro, `status` em aberto/em_analise/arquivado, ao menos uma conta |

> **Banco criado antes desta versão:** as contas antigas não têm `saldo_centavos` nem `status`, e o validador recusa atualizá-las. Rode `uv run python backend/scripts/gerar_dados.py` de novo.

## Estrutura das pastas

```text
backend/
  app/
    main.py           rotas da API (consultas, busca de contas, visão geral, explain)
    db.py             conexão, validadores $jsonSchema e índices
    crud/             rotas de escrita: contas, transações e casos
    consultas/        uma pipeline por pergunta
    explain.py        resumo do explain() e comparação com/sem índice
  scripts/            gerador de dados, verificação do gabarito e iniciar_replica_set.py
  tests/              testes com um mini-grafo de 10 contas
frontend/
  index.html          página única, sem etapa de build
  js/                 estado, chamadas à API e componentes
    paginas/          Visão geral, Contas e Casos
  css/                tema escuro e layout para celular
docs/
  relatorio/          relatório (HTML e PDF)
  figuras/            figuras SVG usadas aqui e no relatório
docker-compose.yml    alternativa: MongoDB em Docker (replica set de um nó)
```

## Testes

```bash
uv run pytest                                          # 91 testes
uv run python backend/scripts/verificar_gabarito.py    # confere os casos plantados
```

Os testes rodam contra um MongoDB real, num banco `lavagem_test` com um mini-grafo em que cada esquema aparece uma vez, e o apagam no final. Cobrem as cinco consultas, o `$facet`, a busca textual, o CRUD, a atomicidade da transferência (transferir para uma conta inexistente não altera o saldo da origem), o fallback sem replica set, a detecção do modo do servidor (standalone, replica set, replica set não iniciado) e os validadores (erro 121).

A suíte passa nos dois jeitos de rodar: contra um `mongod` sem replica set, os testes de transferência esperam `"atomica": false` e o caminho de compensação; com replica set, esperam a transação. Para rodar contra outro servidor, defina `MONGO_URI`.

## Gerando o PDF do relatório

O relatório é escrito em HTML ([docs/relatorio/relatorio.html](docs/relatorio/relatorio.html)) e convertido com o Edge (ou Chrome) em modo headless:

```bash
"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --headless --no-pdf-header-footer \
  --print-to-pdf=docs/relatorio/relatorio.pdf docs/relatorio/relatorio.html
```

## Limites conhecidos

<details>
<summary>O que o <code>$graphLookup</code> não faz, e como contornamos</summary>

- **Ele devolve as arestas alcançadas, não os caminhos.** Nos ciclos, o caminho é remontado em Python (`reconstruir()` em `backend/app/consultas/ciclos.py`), por busca em profundidade sobre as poucas arestas que o banco devolveu.
- **Ele não conhece a ordem no tempo.** O `restrictSearchWithMatch` não compara a data de uma aresta com a da anterior. No Rastrear, "alcançável" não quer dizer "o dinheiro passou por ali depois". Nos ciclos, a ordem e a janela são verificadas na reconstrução.
- **Ele tem limite de memória.** Usa até 100 MB e não recorre ao disco. Por isso a base é pequena.
- **O explain não detalha as buscas internas dele.** Por isso o `/api/explain` mostra à parte a busca de um salto, com e sem índice.
</details>

<details>
<summary>Outros limites</summary>

- **Varredura de ciclos.** Com valor mínimo baixo, quase toda conta vira candidata: com R$ 0, são 244 candidatas e cerca de 9 s. Com o padrão de R$ 50 mil, 12 candidatas e poucos milissegundos. Sem conta informada, a API exige valor mínimo de pelo menos R$ 1.000.
- **Janelas fixas.** Fracionamento agrupa por dia (UTC) e Pontes por blocos de `janela_horas` alinhados ao relógio. Um esquema que atravessa a meia-noite fica dividido.
- **Dados sintéticos.** Os resultados dependem do que nós mesmos plantamos. As contas da cadeia e as pontes não recebem movimento comum, para a demonstração ficar legível.
- **Ideias para o futuro:** fazer as mesmas perguntas em Neo4j/Cypher e comparar; usar *change streams* para recalcular sinais a cada transferência; janelas deslizantes com `$setWindowFields`.
</details>

<details>
<summary>Decisões tomadas em relação à especificação (SPEC.md)</summary>

- **Os ciclos plantados duram no máximo 60 h.** A especificação pede saltos de 1 a 24 h e janela padrão de 72 h. Um ciclo de 5 saltos poderia levar até 96 h e não seria encontrado com os valores padrão.
- **Pontes exigem várias contrapartes** (`min_contrapartes`, padrão 3), como pede a descrição do esquema. Sem esse filtro, contas de ciclos e da cadeia (uma origem, um destino) também apareceriam.
- **O valor mínimo padrão dos ciclos é R$ 50 mil.** O movimento comum vai até R$ 40 mil, e um ciclo plantado (R$ 80 a 200 mil, perdendo até 5% por salto) fica sempre acima disso.
- **As datas são gravadas como `Date` do BSON**, não como texto, porque o `$dateTrunc` precisa disso.
- **O gerador cria `ObjectId`s determinísticos** (data da transação + contador), para a mesma semente gerar exatamente o mesmo banco.
- **O estado da interface fica em `frontend/js/estado.js`**, e o `app.js` só monta a aplicação. Isso evita importações circulares entre os componentes.
</details>
