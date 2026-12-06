# Mini-projeto de Banco de Dados: Investigação de Lavagem de Dinheiro com Grafos em MongoDB

> Documento de especificação para implementação (Claude Code).
> Trabalho de disciplina de Banco de Dados, com apresentação. Escopo pequeno, mas completo e demonstrável.

---

## 1. Objetivo

Construir um sistema pequeno que **armazena transações financeiras sintéticas no MongoDB** e **responde perguntas típicas de investigação de lavagem de dinheiro usando apenas queries e agregações do banco** (`$graphLookup`, `$group`, `$lookup`, `$unionWith`, `$dateTrunc` etc.). Uma interface web animada, feita em **Mithril.js**, mostra o grafo de contas e transações e o caminho do dinheiro se revelando salto a salto.

### Por que importa (contexto da apresentação)
- Mostrar que o MongoDB, mesmo não sendo um banco de grafos, resolve consultas de relacionamento via `$graphLookup`.
- Deixar o banco visível: ao lado do grafo, a tela mostra a **pipeline de agregação exata** que foi executada, o tempo gasto e o `explain()`.
- Discutir honestamente os limites do modelo (seção 11), o que rende bom conteúdo para a apresentação.

### Metas
1. Modelo de dados simples e justificável (2 coleções de domínio + 1 de gabarito).
2. Cinco consultas investigativas, cada uma implementada como **uma agregação do MongoDB** (o pós-processamento em Python deve ser mínimo e documentado).
3. Gerador de dados sintéticos **determinístico** (seed fixa) que planta padrões de lavagem conhecidos.
4. Verificação automática: as consultas devem encontrar o que foi plantado.
5. Interface em Mithril.js com grafo animado e painel da pipeline.
6. Subir tudo com poucos comandos (`docker compose` + um comando para a API).

### Não-metas
- Dados reais, autenticação, multiusuário, deploy em nuvem.
- Algoritmos de grafo pesados (centralidade, detecção de comunidades, PageRank). Ficam como extensão futura.
- Alta escala. O alvo é ~500 contas e alguns milhares de transações.
- Mongo Atlas e sharding. Há um replica set de um nó, só para as transações multi-documento das rotas de escrita.

### Anti-metas (seria falha mesmo que "funcione")
- Fazer a lógica de investigação em Python em vez de no banco (buscar tudo e filtrar no código).
- Usar dados fixos escritos à mão no front, sem passar pelo banco.
- Interface bonita sem mostrar a pipeline executada.

---

## 2. Stack e decisões

| Item | Escolha | Observação |
|---|---|---|
| Banco | **MongoDB 7** (imagem oficial `mongo:7`) em `docker compose` | `$dateTrunc` exige 5.0+ |
| Back-end | **Python 3.12 + FastAPI + pymongo** (síncrono) | Sem Motor/async; é desnecessário no escopo |
| Servidor | `uvicorn` | Serve a API **e** os arquivos estáticos do front |
| Front-end | **Mithril.js v2** (UMD, via `<script>`) | **Sem etapa de build** |
| Layout do grafo | **d3-force** (apenas cálculo das posições) | O Mithril renderiza o SVG; o D3 não toca no DOM |
| Gerenciador Python | `uv` (ou `pip` + `venv`, se `uv` não estiver disponível) | `pyproject.toml` |
| Testes | `pytest` contra um MongoDB real (do compose), banco `lavagem_test` | Sem mocks do Mongo |
| Dependências do front | Baixadas uma vez e salvas em `frontend/vendor/` | Para a demo rodar offline |

Dependências do front a vendorizar: `mithril.min.js` (v2.x) e `d3.min.js` (v7, bundle completo). Baixar via `npm pack` ou CDN e commitar em `frontend/vendor/`.

---

## 3. Estrutura do repositório

```
lavagem-grafos/
├── README.md                 # como rodar (curto)
├── SPEC.md                   # este documento
├── docker-compose.yml        # serviço mongo (replica set rs0 de um nó, porta 27017, volume nomeado)
├── pyproject.toml
├── backend/
│   ├── app/
│   │   ├── main.py           # FastAPI, rotas, StaticFiles do frontend
│   │   ├── db.py             # conexão, nomes de coleções, criação de índices
│   │   ├── serializacao.py   # bson.json_util / helpers p/ JSON
│   │   └── consultas/
│   │       ├── rastrear.py   # destino do dinheiro
│   │       ├── origem.py     # origem do dinheiro
│   │       ├── ciclos.py
│   │       ├── fracionamento.py
│   │       └── pontes.py
│   ├── scripts/
│   │   ├── gerar_dados.py          # popula o banco (seed fixa)
│   │   └── verificar_gabarito.py   # roda as consultas e confere o plantado
│   └── tests/
│       ├── conftest.py
│       └── test_consultas.py
└── frontend/
    ├── index.html
    ├── css/estilo.css
    ├── vendor/ (mithril.min.js, d3.min.js)
    └── js/
        ├── app.js            # monta m.mount, estado global
        ├── api.js            # chamadas fetch à API
        ├── componentes/
        │   ├── Barra.js          # botões de consulta + parâmetros
        │   ├── Grafo.js          # SVG + simulação d3-force
        │   ├── PainelPipeline.js # JSON da pipeline + stats + explain
        │   └── Detalhes.js       # lista/tabela do resultado
        └── animacao.js       # sequenciamento por nível (salto a salto)
```

---

## 4. Modelo de dados

Banco: `lavagem`. Valores monetários em **centavos inteiros** (`valor_centavos`), nunca `float`.

### Coleção `contas`
```json
{
  "_id": "C-0042",
  "titular": "Maria Souza",
  "tipo": "PF",            // "PF" | "PJ"
  "pais": "BR",
  "aberta_em": "2021-03-14T00:00:00Z",
  "saldo_centavos": 4290361,   // inteiro >= 0, movimentado por transferência e estorno
  "status": "ativa",           // "ativa" | "em_observacao" | "bloqueada"
  "notas": [{"texto": "...", "em": "2026-03-05T10:00:00Z"}]   // array embutido, opcional
}
```

### Coleção `transacoes` (lista de arestas)
```json
{
  "_id": "<ObjectId>",
  "origem": "C-0042",
  "destino": "C-0107",
  "valor_centavos": 1250000,
  "data": "2026-03-02T14:31:00Z",
  "canal": "PIX"           // "PIX" | "TED" | "BOLETO" | "DINHEIRO"
}
```

### Coleção `gabarito` (o que foi plantado; **nunca usada pelas consultas**)
```json
{
  "padrao": "ciclo",       // "ciclo" | "fracionamento" | "ponte" | "camadas"
  "contas": ["C-0007","C-0120","C-0333"],
  "transacoes": ["<ObjectId>", "..."],
  "descricao": "Ciclo de 3 saltos, ~3% de taxa por salto"
}
```

### Coleção `casos` (achados salvos; escrita pela API)
```json
{
  "_id": "<ObjectId>",
  "titulo": "Ciclo C-0020 → C-0005 → C-0153",
  "padrao": "ciclo",          // "camadas" | "origem" | "ciclo" | "fracionamento" | "ponte" | "outro"
  "status": "aberto",         // "aberto" | "em_analise" | "arquivado"
  "contas": ["C-0020", "C-0005", "C-0153"],     // referências (ids de contas), 1 a 50
  "transacoes": ["<ObjectId>", "..."],          // referências, até 500
  "valor_total_centavos": 15000000,             // soma das transações referenciadas
  "parametros": {},           // parâmetros da consulta que gerou o caso
  "notas": [{"texto": "...", "em": "2026-03-05T10:00:00Z"}],   // array embutido
  "criado_em": "2026-03-05T10:00:00Z",
  "atualizado_em": "2026-03-05T10:00:00Z"
}
```
Notas ficam **embutidas** no caso. Contas e transações são **referências**, resolvidas com `$lookup` em `GET /api/casos/{id}`.

### Validação (`$jsonSchema`, em `db.py`)
`contas`, `transacoes` e `casos` têm validador com `validationLevel: strict` e `validationAction: error`, criado ou atualizado (`collMod`) por `preparar_banco()` na subida da API e no `gerar_dados.py`. `transacoes` tem também `$expr: {$ne: ["$origem", "$destino"]}`, que recusa autotransferência. `gabarito` não tem validador.

### Índices (criar em `db.py`, idempotente)
- `transacoes`: `{origem: 1, data: 1}`, `{destino: 1, data: 1}`, `{data: 1}`, `{valor_centavos: 1}`
- `contas`: `_id` e índice de texto `titular_text` em `titular` (idioma português)
- `casos`: `{status: 1, criado_em: -1}`

> Os índices em `origem` e `destino` são essenciais: o `$graphLookup` faz uma busca por índice a cada salto. Um dos pontos de apresentação é mostrar o `explain()` antes e depois deles.

---

## 5. Gerador de dados (`scripts/gerar_dados.py`)

Determinístico (`random.Random(42)`), apaga e recria as coleções. Parâmetros por CLI: `--contas 500 --transacoes 4000 --seed 42`.

### Tráfego normal (ruído)
- ~500 contas (80% PF, 20% PJ), nomes brasileiros fictícios, países majoritariamente `BR`.
- ~4000 transações em 90 dias. Valores log-normais (a maioria entre R$ 20 e R$ 3.000, cauda até ~R$ 40.000). Origem/destino com algum viés (poucas contas bem conectadas, estilo *preferential attachment*) e **sem autotransferência**.
- Esse tráfego **não deve criar ciclos curtos longos por acaso em excesso**. Se criar, tudo bem, mas o gabarito só lista o plantado, então a verificação deve ser "contém o plantado", não "igual ao plantado".

### Padrões plantados (cada um registrado em `gabarito`)
1. **Ciclos (3)**, de 3, 4 e 5 saltos. Valor inicial entre R$ 80.000 e R$ 200.000, perdendo 2–5% por salto (taxa), cada salto 1–24 h depois do anterior. O dinheiro volta à conta de origem.
2. **Fracionamento (4)**. Uma conta origem faz de 12 a 25 transações entre R$ 9.000 e R$ 9.900 (abaixo do limite de R$ 10.000) dentro de um único dia, somando > R$ 100.000.
3. **Contas ponte (2)**. Contas que recebem muito e repassam em até 24 h quase o mesmo total (saída/entrada entre 0,90 e 1,00), com valores altos e intermediando origens e destinos diferentes.
4. **Camadas / cadeia longa (1)**. Cadeia linear de 6 contas (A→B→C→D→E→F) com o valor repassado fatiado, usada na demo de "rastrear".

Todo o plantado entra em `transacoes` misturado ao ruído (datas dentro do mesmo período) e é listado em `gabarito`.

---

## 6. Consultas (cada uma é uma agregação)

Todas as funções em `backend/app/consultas/*.py` recebem parâmetros, **montam a pipeline como lista Python**, executam `collection.aggregate(pipeline)` e devolvem o resultado **junto com a pipeline usada** (para a UI mostrar).

Parâmetros comuns opcionais: `data_ini`, `data_fim`, `valor_min_centavos`.

### 6.1 Rastrear (para onde foi o dinheiro)
Entrada: `conta`, `saltos` (1–6, padrão 3).
Pipeline na coleção `contas`:
```python
[
  {"$match": {"_id": conta}},
  {"$graphLookup": {
      "from": "transacoes",
      "startWith": "$_id",
      "connectFromField": "destino",
      "connectToField": "origem",
      "as": "arestas",
      "maxDepth": saltos - 1,          # maxDepth 0 = só os saltos diretos
      "depthField": "nivel",
      "restrictSearchWithMatch": {"data": {"$gte": ini, "$lte": fim},
                                   "valor_centavos": {"$gte": vmin}}
  }},
  {"$project": {"arestas": 1}}
]
```
Saída: arestas com `nivel` (0 = primeiro salto). O Python coleta os ids de contas das arestas e busca os dados das contas em **uma** query (`find({"_id": {"$in": ids}})`).

### 6.2 Origem (de onde veio o dinheiro)
Igual ao 6.1 invertendo: `connectFromField: "origem"`, `connectToField: "destino"`.

### 6.3 Ciclos
Entrada: `conta` (opcional), `max_saltos` (3–5), `valor_min_centavos`, `janela_horas` (padrão 72).
- **Modo conta:** `$graphLookup` a partir da conta como no 6.1, restrito por `valor_min_centavos`. Há ciclo se alguma aresta alcançada tem `destino == conta`.
- **Modo varredura** (sem `conta`, é o do botão "Ciclos"): primeiro um `$group` identifica contas candidatas (com ao menos 1 entrada e 1 saída acima do `valor_min`), depois o `$graphLookup` roda para cada candidata (`$lookup` + pipeline, ou laço de pipelines). **Medir o tempo**; se passar de ~5 s com ~500 contas, limitar candidatas (por exemplo só as que têm arestas ≥ `valor_min`) e documentar.
- **Reconstrução do caminho:** o `$graphLookup` devolve o *conjunto* de arestas alcançadas, não os caminhos. Reconstruir o ciclo concreto em Python (busca em largura sobre as poucas arestas retornadas) e **verificar a ordem temporal** (cada salto com data posterior ao anterior, dentro de `janela_horas` acumuladas). Esse é o único pós-processamento permitido e deve estar documentado no código e no README (ver limitações, seção 11).
- Saída: lista de ciclos `{contas: [...], arestas: [...], valor_inicial, valor_final, perda_pct}`.

### 6.4 Fracionamento (smurfing)
Entrada: `limite_centavos` (padrão 1.000.000), `margem_pct` (padrão 15, ou seja, faixa de 85% a 100% do limite), `min_tx` (padrão 8), `total_min_centavos` (padrão 5.000.000).
```python
[
  {"$match": {"valor_centavos": {"$gte": limite*0.85, "$lt": limite}}},
  {"$group": {
      "_id": {"origem": "$origem",
              "dia": {"$dateTrunc": {"date": "$data", "unit": "day"}}},
      "qtd": {"$sum": 1},
      "total": {"$sum": "$valor_centavos"},
      "transacoes": {"$push": "$_id"}}},
  {"$match": {"qtd": {"$gte": min_tx}, "total": {"$gte": total_min}}},
  {"$sort": {"total": -1}}
]
```
Limitação conhecida: janela fixa (dia), não deslizante. Documentar.

### 6.5 Contas ponte (passagem rápida)
Entrada: `janela_horas` (padrão 24), `valor_min_total_centavos`, `razao_min` (0,85) e `razao_max` (1,05).
Agregação sobre `transacoes`: `$group` por `destino` (entradas) + `$unionWith` com `$group` por `origem` (saídas), depois novo `$group` por conta somando entradas e saídas, `$match` com `saida/entrada` dentro da razão e totais mínimos, e `$lookup` em `contas` para enriquecer. Pode usar janela por dia com `$dateTrunc`.

---

## 7. API (FastAPI)

JSON. Prefixo `/api`. Validar parâmetros com Pydantic/`Query` e devolver 422 para valores inválidos. As consultas e a busca são `GET`; as rotas de escrita estão em "Escrita (CRUD)" abaixo. Erros: `{"detail": "<mensagem>"}` com 404 (inexistente), 409 (regra de negócio) ou 422 (entrada inválida).

| Rota | Parâmetros | Descrição |
|---|---|---|
| `/api/contas` | `q` (busca por id/titular), `limite` (1–50), `modo` (`regex` \| `texto`) | Autocompletar de contas; `texto` usa `$text` no índice `titular_text` |
| `/api/contas/explain-busca` | `q` | `explain` da busca por regex e da busca por `$text`, lado a lado |
| `/api/rastrear` | `conta`, `saltos`, `data_ini`, `data_fim`, `valor_min` | 6.1 |
| `/api/origem` | idem | 6.2 |
| `/api/ciclos` | `conta?`, `max_saltos`, `valor_min`, `janela_horas` | 6.3 |
| `/api/fracionamento` | `limite`, `margem_pct`, `min_tx`, `total_min` | 6.4 |
| `/api/pontes` | `janela_horas`, `valor_min_total`, `razao_min`, `razao_max` | 6.5 |
| `/api/visao-geral` | `top` (1–50, padrão 10) | Um `$facet` com resumo, por canal, três rankings de contas, por tipo, por país de destino e por semana. Resposta: `{consulta, parametros, colecao, rankings, pipeline, stats}` |
| `/api/explain` | `consulta` (nome, inclusive `visao_geral`) + os mesmos parâmetros dela | Devolve o `explain("executionStats")` da pipeline |
| `/api/saude` | — | `{ok: true, contas: N, transacoes: M}` |

### Escrita (CRUD)
Valores em centavos inteiros. Códigos: sucesso 200, criação 201, exclusão 204.

| Rota | Corpo / parâmetros | Operação no MongoDB |
|---|---|---|
| `GET /api/contas/{id}` | | `find_one`; `aggregate` com `$group` (totais enviados e recebidos); extrato das 20 últimas (`find`, `sort` por `data` desc) |
| `POST /api/contas` | `titular` (1–120), `tipo` (`PF`\|`PJ`), `pais` (padrão `BR`), `saldo_centavos` (padrão 0) | `insert_one`; id `C-NNNN` sequencial, `status: ativa` |
| `PATCH /api/contas/{id}` | `titular?`, `status?`, `nota?` (1–500); ao menos um | `find_one_and_update` com `$set` e `$push` em `notas` |
| `PATCH /api/contas` | `contas` (1–100 ids), `status` | `update_many` com `$set`; resposta `{encontradas, alteradas}` |
| `DELETE /api/contas/{id}` | | `delete_one`; 409 se a conta tem transações (sem chave estrangeira no MongoDB) |
| `POST /api/transacoes` | `origem`, `destino`, `valor_centavos` (>= 1), `canal`, `data?` | transação multi-documento: `update_one` com `$inc` no débito (exige saldo suficiente e conta não bloqueada), `update_one` com `$inc` no crédito, `insert_one`. Resposta `{transacao, atomica, saldos}`; 409 por saldo insuficiente ou conta bloqueada |
| `DELETE /api/transacoes/{id}` | | transação multi-documento: `find_one_and_delete` e dois `update_one` com `$inc`. Resposta `{estornada, atomica, saldos}`; 409 se o destino não tem saldo |
| `POST /api/casos` | `titulo` (1–120), `padrao`, `contas` (1–50), `transacoes?` (até 500), `parametros?`, `nota?` | `aggregate` (soma de `valor_centavos`) e `insert_one`; 404 se alguma conta não existe |
| `GET /api/casos` | `status?`, `padrao?`, `limite` (1–200, padrão 50) | `aggregate`: `$match`, `$sort` por `criado_em` desc, `$limit`, `$addFields` com `$size` (`qtd_contas`, `qtd_transacoes`) |
| `GET /api/casos/{id}` | | `aggregate` com dois `$lookup` (`contas_info`, `transacoes_info`); devolve também a `pipeline` |
| `PATCH /api/casos/{id}` | `titulo?`, `status?`, `nota?`; ao menos um | `find_one_and_update` com `$set` (inclui `atualizado_em`) e `$push` em `notas` |
| `DELETE /api/casos/{id}` | | `delete_one` |

`atomica` é `true` quando a escrita rodou em transação multi-documento (replica set). Sem replica set a API faz as mesmas operações em sequência, desfaz à mão em caso de falha e devolve `false`.

### Formato de resposta das consultas
```json
{
  "consulta": "rastrear",
  "nos": [{"id": "C-0042", "titular": "...", "tipo": "PF", "pais": "BR", "nivel": 0}],
  "arestas": [{"id": "...", "origem": "C-0042", "destino": "C-0107",
               "valor_centavos": 1250000, "data": "2026-03-02T14:31:00Z", "nivel": 0}],
  "grupos": [],             // ciclos/fracionamento/pontes: agrupamentos encontrados
  "pipeline": [ ... ],      // a pipeline realmente executada, serializada
  "stats": {"tempo_ms": 12.4, "docs_examinados": 1830, "nos": 14, "arestas": 31,
            "valor_total_centavos": 38000000}
}
```
- Datas em ISO-8601 UTC; `ObjectId` como string.
- `nivel` marca o salto (0 = primeiro), usado pela animação.
- Em consultas de grupos (ciclos, fracionamento, pontes), `grupos` lista cada achado com seus `nos`/`arestas`, para a UI exibir e destacar um por vez.

---

## 8. Front-end (Mithril.js)

### Layout
```
┌──────────────────────────────────────────────────────────┐
│ [Rastrear] [Origem] [Ciclos] [Fracionamento] [Pontes]    │
│ Conta: [C-0042 ▾]  Saltos: [3]  Valor mín: [R$ 0]  [Ir]  │
├────────────────────────────────────┬─────────────────────┤
│                                    │ Pipeline executada  │
│          GRAFO (SVG)               │ ┌─────────────────┐ │
│    nós = contas, arestas = PIX/TED │ │ [ {"$match":... │ │
│    animação salto a salto          │ └─────────────────┘ │
│                                    │ Resultado           │
│  [▶ Reproduzir] [⏸] [↺]            │ 14 contas, R$ 380k  │
│                                    │ 12 ms · 1830 docs   │
│                                    │ [Ver explain()]     │
│                                    │ ─ Detalhes ───────  │
│                                    │ lista de achados    │
└────────────────────────────────────┴─────────────────────┘
```

### Regras de implementação
- Estado global simples em objeto (`app.js`), com `m.redraw()` após cada mudança. Sem bibliotecas de estado.
- **Grafo:** `d3.forceSimulation` (forças `link`, `manyBody`, `center`, `collide`) calcula as posições. A simulação roda fora do DOM; a cada `tick`, atualizar o estado e agendar **um** `m.redraw` via `requestAnimationFrame` (não redesenhar a cada tick). O Mithril renderiza `<svg>` com `<line>`/`<path>` (aresta com seta, via `marker`) e `<circle>` + `<text>` (nó). **O D3 não manipula o DOM.** Evitar o D3 `selection`.
- **Animação:** o conjunto de arestas aparece por `nivel`. Ao reproduzir, a cada ~600 ms o próximo nível ganha classe `visivel` e a aresta anima (`stroke-dashoffset`, em CSS) como um fluxo da origem ao destino; o nó destino "pulsa" (`@keyframes`). Controles: reproduzir, pausar, reiniciar. Nós/arestas ainda não revelados ficam ocultos, ou apagados (opacidade 0,1).
- **Aparência dos nós:** cor por nível; PJ como quadrado e PF como círculo; conta de partida destacada; tamanho proporcional ao valor movimentado (limitado).
- **Aresta:** espessura ~ log do valor; ao passar o mouse, tooltip com valor (formatar `R$ 12.500,00`), data e canal.
- **Consultas de grupo (ciclos/fracionamento/pontes):** o painel direito lista os achados. Clicar em um destaca no grafo (os demais ficam apagados) e reinicia a animação.
- **Painel da pipeline:** `<pre>` com o JSON indentado, e botão para copiar. Botão "Ver explain()" chama `/api/explain` e mostra `executionStats` resumido (estágio, índice usado, `totalDocsExamined`, `executionTimeMillis`).
- **Responsivo mínimo:** funcionar bem em 1280×720 (projetor). Fonte legível a distância.
- **Estados:** carregando, erro (mensagem da API), vazio ("nenhum achado com esses parâmetros").
- Tema escuro com cores de bom contraste (a apresentação será projetada). Alertas/achados em vermelho/laranja.

---

## 9. Verificação e testes

### `scripts/verificar_gabarito.py`
Executa as 5 consultas com os parâmetros padrão contra o banco real populado e confere, usando `gabarito`:
- todos os 3 ciclos plantados são encontrados (mesmo conjunto de contas);
- os 4 casos de fracionamento são encontrados;
- as 2 contas ponte aparecem;
- `rastrear` a partir da primeira conta da cadeia em camadas alcança as 6 contas com `saltos=5`.
Imprime um relatório (OK/FALHOU por padrão) e sai com código ≠ 0 se algo faltar. Falsos positivos de ruído são **permitidos**, mas devem ser contados e mostrados no relatório.

### `tests/` (pytest)
- Fixture que cria `lavagem_test`, insere um **mini-grafo à mão** (10 contas, ~20 transações) com resultado conhecido, e apaga ao fim.
- Um teste por consulta com expectativas exatas no mini-grafo (incluindo caso sem resultado e caso de `saltos` limitando a profundidade).
- Teste de que a API devolve `pipeline` não vazia e `stats.tempo_ms`.
- Teste das rotas com `TestClient` (200 e 422 para parâmetros inválidos).

---

## 10. Ordem de implementação sugerida

1. `docker-compose.yml`, `pyproject.toml`, `db.py` (conexão + índices).
2. `gerar_dados.py` com os padrões plantados e o `gabarito`. Rodar e inspecionar no `mongosh`.
3. Consulta 6.1 (rastrear) + testes com o mini-grafo. Depois 6.2.
4. Consultas 6.4 e 6.5 (agregações sem grafo, mais simples).
5. Consulta 6.3 (ciclos), a mais delicada. Medir tempo.
6. `verificar_gabarito.py` até passar tudo.
7. API FastAPI (rotas, validação, `explain`) servindo `frontend/` estático.
8. Front: esqueleto Mithril + painel da pipeline, depois grafo estático, depois a animação.
9. Polimento visual, `README.md` curto, roteiro de demo testado.

Fazer commits pequenos a cada etapa.

---

## 11. Limitações conhecidas (documentar no README e usar na apresentação)

- `$graphLookup` devolve o conjunto de documentos alcançados, **não os caminhos**. A reconstrução de caminhos/ciclos é feita em Python sobre o subconjunto retornado.
- `$graphLookup` **não conhece ordem temporal entre saltos**: `restrictSearchWithMatch` não pode comparar a data da aresta atual com a da anterior. A coerência temporal é verificada depois (6.3).
- O estágio `$graphLookup` tem limite de memória (100 MB) e não usa disco. Por isso o escopo é pequeno.
- Fracionamento usa janela fixa (dia), não deslizante.
- Dados sintéticos: o resultado depende dos padrões que nós mesmos plantamos.
- Extensão futura (não implementar): comparar com Neo4j (Cypher) nas mesmas perguntas.

---

## 12. Critérios de aceite

- [ ] `docker compose up -d` sobe o Mongo; `python backend/scripts/gerar_dados.py` popula em < 30 s.
- [ ] `python backend/scripts/verificar_gabarito.py` passa 100% (ciclos, fracionamento, pontes, camadas).
- [ ] `pytest` passa.
- [ ] `uvicorn` sobe a API e a página em `http://localhost:8000/`.
- [ ] Cada um dos 5 botões executa a consulta real, mostra o grafo e a **pipeline executada**.
- [ ] A animação por salto funciona (reproduzir, pausar, reiniciar) em "Rastrear" e "Origem".
- [ ] `explain()` mostra uso de índice nas consultas de grafo.
- [ ] Nenhuma lógica de investigação em Python além da reconstrução de caminhos do 6.3.
- [ ] README explica como rodar em ≤ 5 comandos.

---

## 13. Roteiro de demo (≈ 5 min)

1. **Contexto (30 s):** o problema da lavagem e o modelo de dados em 2 coleções.
2. **Rastrear (1 min):** abrir a conta inicial da cadeia em camadas, `saltos=5`, reproduzir a animação, apontar o `$graphLookup` no painel.
3. **Ciclos (1 min):** clicar em "Ciclos", escolher um achado, mostrar o dinheiro voltando à origem com a perda por salto.
4. **Fracionamento (45 s):** o `$group` + `$dateTrunc`, as transações logo abaixo do limite.
5. **Pontes (45 s):** a agregação com `$unionWith`.
6. **Índices (45 s):** `explain()` com e sem índice em `origem`.
7. **Limites (30 s):** o que o `$graphLookup` não faz e o que seria a extensão (Neo4j).

---

## 14. Convenções

- Identificadores de domínio em português (`origem`, `destino`, `valor_centavos`); termos técnicos em inglês quando padrão.
- Python: tipagem nas assinaturas públicas, `ruff` para formatar/lint.
- JS: módulos simples, sem transpilação, sem TypeScript.
- **Commits e PRs: nunca incluir `Co-Authored-By`, link de sessão nem "Generated with Claude Code".**
