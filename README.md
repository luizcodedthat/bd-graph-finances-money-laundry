# Lavagem de dinheiro em grafos com MongoDB

Mini-projeto de Banco de Dados: transações financeiras sintéticas no MongoDB e cinco
perguntas de investigação respondidas **por agregações do banco** (`$graphLookup`,
`$group`, `$dateTrunc`, `$unionWith`, `$lookup`). A interface (Mithril.js + d3-force)
anima o caminho do dinheiro salto a salto e mostra a **pipeline exata** executada,
o tempo e o `explain()`.

## Como rodar

Pré-requisitos: Docker e [uv](https://docs.astral.sh/uv/) (ou Python 3.12 + `pip`).

```bash
docker compose up -d                                       # 1. MongoDB 7 na porta 27017
uv sync                                                    # 2. dependências Python
uv run python backend/scripts/gerar_dados.py               # 3. popula o banco (seed 42, < 1 s)
uv run python backend/scripts/verificar_gabarito.py        # 4. confere o que foi plantado
uv run uvicorn app.main:app --app-dir backend              # 5. API + página em http://localhost:8000
```

Testes (usam o banco `lavagem_test` no mesmo MongoDB, criado e apagado pelo pytest):

```bash
uv run pytest
```

Sem `uv`: `python -m venv .venv`, ative o ambiente e rode
`pip install fastapi uvicorn pymongo pytest httpx`. Depois use os mesmos comandos sem o `uv run`.
Para outro servidor MongoDB, defina `MONGO_URI` (padrão `mongodb://localhost:27017`) e `MONGO_DB` (padrão `lavagem`).

## O que tem dentro

| Consulta | Pergunta | Agregação |
|---|---|---|
| Rastrear | Para onde foi o dinheiro? | `$graphLookup` de `destino` para `origem`, até 6 saltos |
| Origem | De onde veio o dinheiro? | `$graphLookup` de `origem` para `destino` |
| Ciclos | O dinheiro volta para a conta de partida? | `$group` (candidatas) + `$graphLookup` + `$match` com `$expr` |
| Fracionamento | Muitas transações logo abaixo do limite no mesmo dia? | `$match` + `$group` por (origem, `$dateTrunc` dia) |
| Pontes | Recebe muito e repassa quase tudo na mesma janela? | `$group` + `$unionWith` + `$group` + razão saída/entrada |

Modelo: `contas` e `transacoes` (lista de arestas, valores em **centavos inteiros**), mais
`gabarito`, com o que o gerador plantou. As consultas nunca leem o `gabarito`: só
`verificar_gabarito.py` o usa. Índices: `{origem, data}`, `{destino, data}`, `{data}` e `{valor_centavos}`.

Código: `backend/app/consultas/*.py` monta cada pipeline como lista Python (`montar()`) e a executa.
A resposta da API inclui a pipeline serializada. Os valores monetários da API estão sempre em centavos.

## Roteiro de demo (seed 42)

O gerador imprime as contas plantadas. Com a seed padrão:

| Padrão | Contas |
|---|---|
| Camadas (cadeia) | `C-0096 → C-0480 → C-0384 → C-0493 → C-0447 → C-0475` |
| Ciclos | `C-0020 → C-0005 → C-0153`, `C-0291 → C-0309 → C-0055 → C-0476`, `C-0172 → … → C-0279` |
| Fracionamento | `C-0269`, `C-0253`, `C-0456`, `C-0481` |
| Pontes | `C-0149`, `C-0449` |

1. **Rastrear** `C-0096`, saltos = 5, clique em **Ir**. A animação revela um salto por vez. Aponte o `$graphLookup` no painel.
2. **Ver explain()**: a tabela "Uma busca por salto" compara IXSCAN em `origem_1_data_1` (examina 4 docs) com COLLSCAN (examina 4141 docs). O `$graphLookup` repete essa busca para cada conta, a cada salto.
3. **Ciclos**: clique num achado para destacá-lo. O painel mostra a perda por salto.
4. **Fracionamento**: `$group` + `$dateTrunc`, transações de R$ 9.000 a R$ 9.900.
5. **Pontes**: a agregação com `$unionWith`.
6. Duplo clique em qualquer nó rastreia a partir dele.

## Limitações (de propósito: conteúdo da apresentação)

- **`$graphLookup` devolve o conjunto de arestas alcançadas, não os caminhos.** Na consulta de
  ciclos, o caminho concreto é reconstruído em Python (`reconstruir()` em
  `backend/app/consultas/ciclos.py`). É uma busca em profundidade só sobre as poucas arestas que o banco
  devolveu. É o **único** pós-processamento de investigação do projeto. Rastrear/origem/fracionamento/pontes
  só formatam o resultado e buscam os dados das contas em uma query `$in`.
- **`$graphLookup` não conhece a ordem temporal entre saltos.** `restrictSearchWithMatch` não consegue
  comparar a data de uma aresta com a da anterior. Por isso, no rastrear, "alcançável" não significa
  "o dinheiro passou por ali depois". Nos ciclos, a ordem (cada salto depois do anterior, tudo dentro de
  `janela_horas`) é verificada depois, na reconstrução.
- **Limite de memória**: o `$graphLookup` usa até 100 MB e não usa disco. Por isso o escopo é pequeno
  (~500 contas, ~4 mil transações).
- **O explain não detalha o `$graphLookup`.** Ele aparece como um estágio com `nReturned`, sem mostrar
  as buscas internas nem o índice usado. O mesmo vale para o contador `docs examinados` (vem de
  `serverStatus`): ele inclui `$lookup`/`$unionWith`, mas não as buscas internas do `$graphLookup`. Por isso o
  `/api/explain` também explica a **busca por salto** (`find({origem: conta})`), com índice e com
  `hint: {$natural: 1}` (COLLSCAN).
- **Varredura de ciclos**: com `valor_min` baixo, quase toda conta vira candidata (com R$ 0, são 244
  candidatas e ~9 s). Com o padrão de R$ 50.000, são 12 candidatas e ~20 ms. A API exige `valor_min` ≥ R$ 1.000
  quando não há conta informada (~0,2 s).
- **Janelas fixas**: fracionamento agrupa por dia UTC e pontes por blocos de `janela_horas`
  (`$dateTrunc` com `binSize`). Não são janelas deslizantes: um padrão que atravessa a meia-noite é dividido.
- **Dados sintéticos**: o resultado depende do que nós mesmos plantamos. As contas da cadeia e as pontes
  não recebem tráfego de ruído, para a demo ficar legível.
- Extensão futura (não implementada): as mesmas perguntas em Neo4j/Cypher, para comparar.

## Decisões em relação à SPEC

- **Ciclos plantados com duração total ≤ 60 h.** A SPEC pede saltos de 1 a 24 h e janela padrão de 72 h.
  Um ciclo de 5 saltos poderia levar até 96 h e não ser encontrado com os parâmetros padrão.
- **Pontes exigem contrapartes diferentes** (`min_contrapartes`, padrão 3), como pede a descrição do
  padrão. Sem esse filtro, contas de ciclos e da cadeia (uma origem, um destino) também apareceriam.
- **Padrão de `valor_min` nos ciclos**: R$ 50.000. O ruído vai até R$ 40.000, e um ciclo plantado
  (R$ 80 a 200 mil, perdendo até 5% por salto) sempre fica acima disso.
- **Datas** são gravadas como `Date` do BSON (e não como string), porque o `$dateTrunc` precisa disso.
- **`ObjectId` determinístico** no gerador (timestamp da transação + contador), para a mesma seed gerar
  exatamente o mesmo banco.
- O estado global do front fica em `frontend/js/estado.js`. O `app.js` só monta a aplicação. A separação
  evita importações circulares entre os componentes.
