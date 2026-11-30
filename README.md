# Lavagem em grafos

**Seguindo o dinheiro com MongoDB.** Uma base de transferências bancárias (fictícias) e uma
interface que encontra, desenha e anima cinco esquemas clássicos de lavagem de dinheiro.

![Três ciclos encontrados; o selecionado aparece colorido, salto a salto](docs/ciclos.png)

Mini-projeto da disciplina de Banco de Dados. Toda a investigação é feita **dentro do banco**,
com consultas de agregação do MongoDB. A tela mostra a consulta que rodou, quanto tempo levou e
como o banco a executou.

## A ideia em um minuto

Lavar dinheiro é fazer dinheiro de origem ilegal parecer legítimo. Para isso, ele é passado por
muitas contas, dividido em pedaços ou mandado numa volta que termina onde começou.

Se cada **conta** é um ponto e cada **transferência** é uma seta entre dois pontos, o
conjunto vira um **grafo**. Os esquemas de lavagem passam a ser formatos que se pode procurar
nesse desenho:

| Tela | Pergunta | Esquema que revela |
|---|---|---|
| **Rastrear** | Para onde foi o dinheiro desta conta? | Camadas: repasses em cadeia para afastar o dinheiro da origem |
| **Origem** | De onde veio o dinheiro desta conta? | O mesmo caminho, de trás para frente, até a fonte |
| **Ciclos** | Tem dinheiro saindo e voltando para a mesma conta? | *Round-tripping*: a volta que transforma dinheiro sujo em "receita" |
| **Fracionamento** | Quem faz várias transferências logo abaixo do limite no mesmo dia? | *Smurfing*: fatiar o valor para não ser comunicado às autoridades |
| **Pontes** | Quem recebe muito e repassa quase tudo em seguida? | Conta laranja: só serve de passagem |

Os dados são gerados por um script: 500 contas e cerca de 4 mil transferências em 90 dias.
Quase tudo é movimento comum. No meio, o gerador **planta** alguns casos de cada esquema e
anota onde estão, para conferir se as consultas os encontram.

## Rodando na sua máquina

Você precisa de [Docker](https://docs.docker.com/get-docker/) (para o MongoDB) e
[uv](https://docs.astral.sh/uv/) (para o Python 3.12).

```bash
docker compose up -d                                  # sobe o MongoDB 7
uv sync                                               # instala as dependências
uv run python backend/scripts/gerar_dados.py          # cria os dados (leva menos de 1 s)
uv run python backend/scripts/verificar_gabarito.py   # confere se tudo é encontrado
uv run uvicorn app.main:app --app-dir backend         # abre em http://localhost:8000
```

Para abrir de outro aparelho da mesma rede (o celular, por exemplo), acrescente
`--host 0.0.0.0` ao último comando e acesse `http://<ip-do-computador>:8000`. A interface
funciona em telas pequenas.

<details>
<summary>Sem uv, ou com outro MongoDB</summary>

```bash
python -m venv .venv
# ative o ambiente (.venv\Scripts\activate no Windows, source .venv/bin/activate no Linux/macOS)
pip install fastapi uvicorn pymongo pytest httpx
```

Depois, use os mesmos comandos sem o `uv run`.

Para apontar para outro servidor, defina `MONGO_URI` (padrão `mongodb://localhost:27017`) e
`MONGO_DB` (padrão `lavagem`).
</details>

## Usando a interface

1. Escolha uma **aba** no topo. Cada uma faz uma pergunta.
2. Ajuste os campos, se quiser. Todos vêm preenchidos com valores que funcionam.
3. Clique em **Ir**.

O grafo aparece e o dinheiro é revelado **salto a salto** (um salto é uma transferência no
caminho). O botão ⓘ explica o esquema que a aba procura.

**Como ler o grafo:**

- **Círculo** é pessoa física e **quadrado** é empresa.
- Quanto **maior o nó**, mais dinheiro passou pela conta. Quanto **mais grossa a seta**, maior
  a transferência.
- A **cor** indica o salto em que a conta foi alcançada (azul no começo, amarelo no fim).
- Passe o mouse (ou toque) para ver detalhes. **Duplo clique** num nó rastreia a partir dele.

**O painel à direita** mostra:

- **Pipeline executada:** a consulta exata que o MongoDB rodou. Dá para copiar e colar no
  `mongosh`.
- **Resultado:** números da resposta e o tempo da consulta.
- **Ver explain():** como o banco executou a consulta, por exemplo se usou um índice ou leu a
  coleção inteira.

### O que significam os campos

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

## Roteiro para uma demonstração

Com os dados padrão (semente 42), os casos plantados estão nestas contas:

| Esquema | Contas |
|---|---|
| Camadas | `C-0096 → C-0480 → C-0384 → C-0493 → C-0447 → C-0475` |
| Ciclos | `C-0020 → C-0005 → C-0153`, `C-0291 → C-0309 → C-0055 → C-0476`, `C-0172 → … → C-0279` |
| Fracionamento | `C-0269`, `C-0253`, `C-0456`, `C-0481` |
| Pontes | `C-0149`, `C-0449` |

1. **Rastrear** `C-0096` com 5 saltos e veja a cadeia aparecer, um salto por vez.
2. Clique em **Ver explain()**. A tabela "uma busca por salto" mostra a diferença do índice:
   com ele, o banco examina 4 documentos; sem ele, examina 4.141.
3. **Ciclos** com os valores padrão. Clique em cada achado da lista para destacá-lo.
4. **Fracionamento** e **Pontes** com os valores padrão.
5. Dê duplo clique em qualquer conta para rastrear a partir dela.

![A cadeia de camadas a partir de C-0096, com a consulta executada ao lado](docs/rastrear.png)

## Como funciona

```text
navegador (Mithril.js + d3-force)  ──►  API (FastAPI)  ──►  MongoDB 7
        desenha e anima                 monta a pipeline     executa a agregação
```

**Dados.** São três coleções:

- `contas`: os nós do grafo.
- `transacoes`: as arestas, com origem, destino, valor em **centavos inteiros**, data e canal.
- `gabarito`: o que o gerador plantou. As consultas nunca a leem; só o
  `verificar_gabarito.py` usa.

Os índices são `{origem, data}`, `{destino, data}`, `{data}` e `{valor_centavos}`.

**Consultas.** Cada uma fica em `backend/app/consultas/` e monta uma pipeline de agregação:

| Consulta | Estágios principais |
|---|---|
| Rastrear | `$graphLookup` ligando `destino` → `origem`, até 6 saltos |
| Origem | `$graphLookup` no sentido inverso (`origem` → `destino`) |
| Ciclos | `$group` para achar candidatas, `$graphLookup` e `$match` com `$expr` |
| Fracionamento | `$match` na faixa de valor e `$group` por conta e dia (`$dateTrunc`) |
| Pontes | `$group` das entradas, `$unionWith` das saídas, `$group` e razão saída/entrada |

A resposta da API traz o resultado e a pipeline que o produziu. Os valores monetários da API
estão sempre em centavos.

### Estrutura das pastas

```text
backend/
  app/
    main.py           rotas da API
    consultas/        uma pipeline por pergunta
    explain.py        resumo do explain() e comparação com/sem índice
  scripts/            gerador de dados e verificação do gabarito
  tests/              testes com um mini-grafo de 10 contas
frontend/
  index.html          página única, sem etapa de build
  js/                 estado, chamadas à API e componentes
  css/                tema escuro e layout para celular
docker-compose.yml    MongoDB
```

### Testes

```bash
uv run pytest
```

Os testes criam um banco `lavagem_test` no mesmo MongoDB, com um mini-grafo em que cada esquema
aparece uma vez, e o apagam no final.

## Limites conhecidos

<details>
<summary>O que o <code>$graphLookup</code> não faz, e como contornamos</summary>

- **Ele devolve as arestas alcançadas, não os caminhos.** Nos ciclos, o caminho é remontado em
  Python (`reconstruir()` em `backend/app/consultas/ciclos.py`). É uma busca em profundidade
  sobre as poucas arestas que o banco devolveu, e é o **único** trecho da investigação fora do
  banco. As outras consultas só formatam o resultado e buscam os dados das contas numa
  consulta `$in`.
- **Ele não conhece a ordem no tempo.** O `restrictSearchWithMatch` não compara a data de uma
  aresta com a da anterior. No rastrear, "alcançável" não quer dizer "o dinheiro passou por ali
  depois". Nos ciclos, a ordem e a janela são verificadas na reconstrução.
- **Ele tem limite de memória.** Usa até 100 MB e não recorre ao disco. Por isso a base é
  pequena.
- **O explain não detalha as buscas internas dele.** O estágio aparece com `nReturned`, sem
  índice nem documentos examinados. O contador "docs examinados" (do `serverStatus`) também não
  as inclui. Por isso o `/api/explain` mostra à parte uma **busca por salto**
  (`find({origem: conta})`), com índice e forçando leitura completa (`hint: {$natural: 1}`).
</details>

<details>
<summary>Outros limites</summary>

- **Varredura de ciclos.** Com valor mínimo baixo, quase toda conta vira candidata: com R$ 0,
  são 244 candidatas e cerca de 9 s. Com o padrão de R$ 50 mil, são 12 candidatas e cerca de
  20 ms. Sem conta informada, a API exige valor mínimo de pelo menos R$ 1.000 (cerca de 0,2 s).
- **Janelas fixas.** Fracionamento agrupa por dia (UTC) e Pontes por blocos de `janela_horas`
  alinhados ao relógio. Não são janelas deslizantes: um esquema que atravessa a meia-noite fica
  dividido.
- **Dados sintéticos.** Os resultados dependem do que nós mesmos plantamos. As contas da cadeia
  e as pontes não recebem movimento comum, para a demonstração ficar legível.
- **Ideia para o futuro:** fazer as mesmas perguntas em Neo4j/Cypher e comparar.
</details>

<details>
<summary>Decisões tomadas em relação à especificação (SPEC.md)</summary>

- **Os ciclos plantados duram no máximo 60 h.** A especificação pede saltos de 1 a 24 h e
  janela padrão de 72 h. Um ciclo de 5 saltos poderia levar até 96 h e não seria encontrado com
  os valores padrão.
- **Pontes exigem várias contrapartes** (`min_contrapartes`, padrão 3), como pede a descrição
  do esquema. Sem esse filtro, contas de ciclos e da cadeia (uma origem, um destino) também
  apareceriam.
- **O valor mínimo padrão dos ciclos é R$ 50 mil.** O movimento comum vai até R$ 40 mil, e um
  ciclo plantado (R$ 80 a 200 mil, perdendo até 5% por salto) fica sempre acima disso.
- **As datas são gravadas como `Date` do BSON**, não como texto, porque o `$dateTrunc` precisa
  disso.
- **O gerador cria `ObjectId`s determinísticos** (data da transação + contador), para a mesma
  semente gerar exatamente o mesmo banco.
- **O estado da interface fica em `frontend/js/estado.js`**, e o `app.js` só monta a
  aplicação. Isso evita importações circulares entre os componentes.
</details>
