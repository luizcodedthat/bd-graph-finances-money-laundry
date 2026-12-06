# Lavagem em grafos

**Seguindo o dinheiro com MongoDB.** Uma base de transferências bancárias (fictícias) e uma interface que encontra, desenha e anima cinco esquemas clássicos de lavagem de dinheiro.

![Três ciclos encontrados; o selecionado aparece colorido, salto a salto](docs/ciclos.png)

Mini-projeto da disciplina de Tópicos Avançados em Banco de Dados. Toda a investigação é feita **dentro do banco**, com consultas de agregação do MongoDB. A tela mostra a consulta que rodou, quanto tempo levou e como o banco a executou.

Além de ler, a interface também **escreve** no banco: cadastra contas, transfere dinheiro, estorna e guarda achados como casos. As escritas usam comandos diferentes do MongoDB, listados em "Escrevendo no banco (CRUD)".

## A ideia em um minuto

Lavar dinheiro é fazer dinheiro de origem ilegal parecer legítimo. Para isso, ele é passado por muitas contas, dividido em pedaços ou mandado numa volta que termina onde começou.

Se cada **conta** é um ponto e cada **transferência** é uma seta entre dois pontos, o conjunto vira um **grafo**. Os esquemas de lavagem passam a ser formatos que se pode procurar nesse desenho:

| Tela | Pergunta | Esquema que revela |
|---|---|---|
| **Rastrear** | Para onde foi o dinheiro desta conta? | Camadas: repasses em cadeia para afastar o dinheiro da origem |
| **Origem** | De onde veio o dinheiro desta conta? | O mesmo caminho, de trás para frente, até a fonte |
| **Ciclos** | Tem dinheiro saindo e voltando para a mesma conta? | *Round-tripping*: a volta que transforma dinheiro sujo em "receita" |
| **Fracionamento** | Quem faz várias transferências logo abaixo do limite no mesmo dia? | *Smurfing*: fatiar o valor para não ser comunicado às autoridades |
| **Pontes** | Quem recebe muito e repassa quase tudo em seguida? | Conta laranja: só serve de passagem |
| **Visão geral** | Como o dinheiro circula na base? | Contexto: quem mais movimenta, por canal, por tipo e por semana |
| **Contas** | Quem é esta conta, quanto tem e o que ela movimentou? | Cadastro, transferência e estorno (escrita) |
| **Casos** | Quais achados já foram salvos para investigar? | Anotações e acompanhamento de cada caso |

Os dados são gerados por um script: 500 contas e cerca de 4 mil transferências em 90 dias. Quase tudo é movimento comum. No meio, o gerador **planta** alguns casos de cada esquema e anota onde estão, para conferir se as consultas os encontram.

## Rodando na sua máquina

Você precisa de [Docker](https://docs.docker.com/get-docker/) (para o MongoDB) e [uv](https://docs.astral.sh/uv/) (para o Python 3.12).

```bash
docker compose up -d                                  # sobe o MongoDB 7 (como replica set de um nó)
uv sync                                               # instala as dependências
uv run python backend/scripts/gerar_dados.py          # cria os dados (leva menos de 1 s)
uv run python backend/scripts/verificar_gabarito.py   # confere se tudo é encontrado
uv run uvicorn app.main:app --app-dir backend         # abre em http://localhost:8000
```

O compose sobe o MongoDB com `--replSet rs0` e inicia o replica set sozinho (o healthcheck roda `rs.initiate`). Ele é necessário para as **transações multi-documento** (ver "Escrevendo no banco"). Se você já tinha o container antigo, sem replica set, recrie-o:

```bash
docker compose up -d --force-recreate
```

O volume `mongo-dados` é mantido, mas o banco precisa ser repopulado (`gerar_dados.py`): veja o aviso em "Dados".

Para abrir de outro aparelho da mesma rede (o celular, por exemplo), acrescente `--host 0.0.0.0` ao último comando e acesse `http://<ip-do-computador>:8000`. A interface funciona em telas pequenas.

<details>
<summary>Sem uv, ou com outro MongoDB</summary>

```bash
python -m venv .venv
# ative o ambiente (.venv\Scripts\activate no Windows, source .venv/bin/activate no Linux/macOS)
pip install fastapi uvicorn pymongo pytest httpx
```

Depois, use os mesmos comandos sem o `uv run`.

Para apontar para outro servidor, defina `MONGO_URI` (padrão `mongodb://localhost:27017/?directConnection=true`) e `MONGO_DB` (padrão `lavagem`). O `directConnection=true` faz o driver falar direto com o `localhost:27017`, em vez de seguir o endereço que o replica set anuncia. Sem replica set, a API continua funcionando, mas transferência e estorno deixam de ser atômicos (a resposta traz `"atomica": false`).
</details>

## Usando a interface

1. Escolha uma **aba** no topo. Cada uma faz uma pergunta.
2. Ajuste os campos, se quiser. Todos vêm preenchidos com valores que funcionam.
3. Clique em **Ir**.

As cinco primeiras abas (Rastrear a Pontes) desenham um grafo. As outras três são páginas próprias:

- **Visão geral:** painel com os totais (transações, volume, ticket médio, período), os rankings de quem mais movimentou, enviou e recebeu, e o volume por canal, por tipo de titular, por país de destino e por semana. Um seletor **Top** (5, 10 ou 20) define o tamanho dos rankings. Clicar numa conta do ranking rastreia a partir dela. A pipeline (um único `$facet`) fica numa seção recolhida no fim da página.
- **Contas:** busca por id ou titular (modo **regex** ou **texto**, e o botão **Comparar no explain()**), ficha da conta com saldo, totais enviados e recebidos, **status** e notas, extrato das 20 últimas transações com botão **Estornar**, formulário de **nova transferência** e de **nova conta**, e **Excluir conta**.
- **Casos:** lista dos casos salvos (filtro por status e por padrão), com detalhe do caso selecionado: título, status, notas, contas e transações. Dá para renomear, mudar o status, acrescentar notas e excluir.

![Visão geral: totais e rankings calculados por um único $facet](docs/visao-geral.png)

![Contas: ficha da conta C-0149, com saldo, status, notas e extrato](docs/contas.png)

Nas abas de grafo, o painel de detalhes tem dois botões: **Salvar como caso** (guarda o resultado, ou o achado selecionado, na aba Casos) e **Colocar contas em observação** (muda o status das contas do resultado). Os dois respeitam os limites da API: até 50 contas e 500 transações por caso, e 100 contas por lote.

O grafo aparece e o dinheiro é revelado **salto a salto** (um salto é uma transferência no caminho). O botão ⓘ explica o esquema que a aba procura.

**Como ler o grafo:**

- **Círculo** é pessoa física e **quadrado** é empresa.
- Quanto **maior o nó**, mais dinheiro passou pela conta. Quanto **mais grossa a seta**, maior a transferência.
- A **cor** indica o salto em que a conta foi alcançada (azul no começo, amarelo no fim).
- Passe o mouse (ou toque) para ver detalhes. **Duplo clique** num nó rastreia a partir dele.

**O painel à direita** mostra:

- **Pipeline executada:** a consulta exata que o MongoDB rodou. Dá para copiar e colar no `mongosh`.
- **Resultado:** números da resposta e o tempo da consulta.
- **Ver explain():** como o banco executou a consulta, por exemplo se usou um índice ou leu a coleção inteira.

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
2. Clique em **Ver explain()**. A tabela "uma busca por salto" mostra a diferença do índice: com ele, o banco examina 4 documentos; sem ele, examina 4.141.
3. **Ciclos** com os valores padrão. Clique em cada achado da lista para destacá-lo.
4. **Fracionamento** e **Pontes** com os valores padrão.
5. Dê duplo clique em qualquer conta para rastrear a partir dela.
6. **Visão geral:** mostra o contexto da base inteira, calculado por uma única agregação com `$facet`.
7. **Contas:** abra `C-0149` e transfira mais do que o saldo dela. A API responde **409** ("Saldo insuficiente") e nada muda: nem o saldo, nem o extrato. Depois faça uma transferência com saldo e veja os dois saldos mudarem juntos.
8. **Ciclos** de novo: selecione um ciclo e clique em **Salvar como caso**. Abra o caso na aba **Casos**, mude o status e acrescente uma nota.
9. **Contas**, modo regex, busque `silva` e clique em **Comparar no explain()**. O regex varre a coleção (`COLLSCAN`, 500 documentos examinados). O `$text` usa o índice `titular_text` e examina só os 31 documentos que casam (ele também acha variações da palavra, por isso devolve mais resultados).

Os passos 7 a 9 alteram os dados: transferências criam transações com a data de agora, e estornar uma transação plantada a remove. Para voltar aos dados originais (e esvaziar os casos), rode `uv run python backend/scripts/gerar_dados.py`.

![A cadeia de camadas a partir de C-0096, com a consulta executada ao lado](docs/rastrear.png)

## Escrevendo no banco (CRUD)

Cada operação da interface usa um comando diferente do MongoDB. A API fica em `backend/app/crud/`.

| Operação | Rota | Comando do MongoDB |
|---|---|---|
| Criar conta | `POST /api/contas` (201) | `insert_one` (o id `C-NNNN` é o próximo da sequência) |
| Abrir conta, com totais e extrato | `GET /api/contas/{id}` | `find_one` + `aggregate` (`$group` dos totais) + `find` ordenado, limite 20 |
| Buscar contas | `GET /api/contas?q=&modo=regex\|texto` | `find` com `$regex` ou `$text` (ordenado por `textScore`) |
| Comparar as buscas | `GET /api/contas/explain-busca?q=` | `explain` de cada `find` |
| Editar titular, status ou nota | `PATCH /api/contas/{id}` | `find_one_and_update` com `$set` e `$push` (nota) |
| Mudar o status de várias contas | `PATCH /api/contas` | `update_many` com `$set`, filtro `$in`. Resposta: `{encontradas, alteradas}` |
| Excluir conta | `DELETE /api/contas/{id}` (204) | `delete_one` (só se não houver transações) |
| Transferir | `POST /api/transacoes` (201) | **transação multi-documento**: `update_one` com `$inc` (débito), `update_one` com `$inc` (crédito) e `insert_one` |
| Estornar | `DELETE /api/transacoes/{id}` | **transação multi-documento**: `find_one_and_delete` e dois `update_one` com `$inc` |
| Criar caso | `POST /api/casos` (201) | `aggregate` (`$group` soma o valor) + `insert_one` |
| Listar casos | `GET /api/casos?status=&padrao=&limite=` | `aggregate` (`$match`, `$sort`, `$limit`, `$addFields` com `$size`) |
| Abrir caso | `GET /api/casos/{id}` | `aggregate` com dois `$lookup` (contas e transações) |
| Editar caso | `PATCH /api/casos/{id}` | `find_one_and_update` com `$set` e `$push` (nota) |
| Excluir caso | `DELETE /api/casos/{id}` (204) | `delete_one` |

**Limites e erros.** Titular e título do caso: até 120 caracteres. Nota: de 1 a 500. Caso: 1 a 50 contas e até 500 transações. Lote de contas: 1 a 100. Valores em centavos inteiros. Os erros vêm como `{"detail": "..."}`:

| Código | Quando |
|---|---|
| 404 | conta, transação ou caso inexistente |
| 409 | saldo insuficiente, conta bloqueada, exclusão de conta que tem transações, estorno sem saldo no destino |
| 422 | entrada inválida (por exemplo, origem igual ao destino, valor menor que 1, nenhum campo na edição) |

**Por que transferência e estorno usam transação.** Transferir mexe em três documentos: debita a origem, credita o destino e grava a transação. Ou os três acontecem, ou nenhum. Se o débito falha por falta de saldo (o filtro do `update_one` exige `saldo_centavos >= valor` e conta não bloqueada), a API devolve 409 e nada é gravado. O estorno apaga a transação e devolve o valor: o destino é debitado (se tiver saldo) e a origem é creditada.

**Por que o replica set.** O MongoDB só aceita transações multi-documento em replica set (ou cluster com shards). Por isso o compose sobe um replica set de um único nó. Se a API detectar um servidor sem replica set, ela faz as mesmas operações em sequência, desfaz à mão o que der e avisa na resposta com `"atomica": false`. A tela da aba Contas mostra se a última escrita foi atômica.

**Por que a exclusão de conta é bloqueada.** O MongoDB não tem chave estrangeira: nada impede apagar uma conta que ainda aparece em `transacoes`, deixando transações órfãs. A regra fica na API. Se a conta tem transações, a resposta é 409 com a quantidade. Só contas sem movimento podem ser excluídas.

**Validação no banco (`$jsonSchema`).** Cada coleção tem um validador (`validationLevel: strict`, `validationAction: error`), criado em `backend/app/db.py`. O banco recusa o que a API deixar passar:

- `contas`: `saldo_centavos` inteiro e maior ou igual a 0, `tipo` em `PF`/`PJ`, `status` em `ativa`/`em_observacao`/`bloqueada`, `pais` com duas letras maiúsculas.
- `transacoes`: `valor_centavos` inteiro e maior ou igual a 1, `canal` em `PIX`/`TED`/`BOLETO`/`DINHEIRO`, e um `$expr` (`{$ne: ["$origem", "$destino"]}`) que impede a **autotransferência**. O `$jsonSchema` não compara um campo com outro, por isso essa regra vai em `$expr`.
- `casos`: `padrao` em `camadas`/`origem`/`ciclo`/`fracionamento`/`ponte`/`outro`, `status` em `aberto`/`em_analise`/`arquivado`, ao menos uma conta.

**Embutir ou referenciar.** Em `casos`, as **notas** ficam **embutidas** (um array dentro do próprio documento), porque só fazem sentido junto do caso e são lidas com ele. As **contas** e as **transações** do caso são **referências** (ids), porque esses documentos existem por conta própria e mudam: o saldo de uma conta não pode ficar copiado dentro do caso. Para mostrar o caso, o `GET /api/casos/{id}` junta tudo com `$lookup`. A lista de casos não precisa disso: usa só `$size` dos arrays.

## Como funciona

```text
navegador (Mithril.js + d3-force)  ──►  API (FastAPI)  ──►  MongoDB 7
        desenha e anima                 monta a pipeline     executa a agregação
```

**Dados.** São quatro coleções:

- `contas`: os nós do grafo. Além de `titular`, `tipo`, `pais` e `aberta_em`, têm `saldo_centavos` (inteiro, maior ou igual a 0), `status` (`ativa`, `em_observacao` ou `bloqueada`) e `notas` (array embutido de `{texto, em}`).
- `transacoes`: as arestas, com origem, destino, valor em **centavos inteiros**, data e canal.
- `casos`: achados salvos para investigar, com `titulo`, `padrao`, `status` (`aberto`, `em_analise` ou `arquivado`), `contas` e `transacoes` (listas de ids), `valor_total_centavos`, `parametros`, `notas`, `criado_em` e `atualizado_em`.
- `gabarito`: o que o gerador plantou. As consultas nunca a leem; só o `verificar_gabarito.py` usa.

Os índices são:

- `transacoes`: `{origem, data}`, `{destino, data}`, `{data}` e `{valor_centavos}`.
- `contas`: índice de **texto** `titular_text` em `titular` (idioma português), usado pela busca em modo `texto`.
- `casos`: `{status, criado_em: -1}`, para a lista filtrada por status, do mais novo ao mais antigo.

O gerador sorteia o `saldo_centavos` (de R$ 500 a R$ 50 mil para PF e de R$ 10 mil a R$ 500 mil para PJ) com um gerador à parte, sem mudar as contas plantadas. Todas as contas começam `ativa` e sem notas.

> **Banco criado antes desta versão:** as contas antigas não têm `saldo_centavos` nem `status`, e o validador recusa atualizá-las. Rode `uv run python backend/scripts/gerar_dados.py` de novo. Ele apaga as quatro coleções e as recria já com os validadores e os índices.

**Consultas.** Cada uma fica em `backend/app/consultas/` e monta uma pipeline de agregação:

| Consulta | Estágios principais |
|---|---|
| Rastrear | `$graphLookup` ligando `destino` → `origem`, até 6 saltos |
| Origem | `$graphLookup` no sentido inverso (`origem` → `destino`) |
| Ciclos | `$group` para achar candidatas, `$graphLookup` e `$match` com `$expr` |
| Fracionamento | `$match` na faixa de valor e `$group` por conta e dia (`$dateTrunc`) |
| Pontes | `$group` das entradas, `$unionWith` das saídas, `$group` e razão saída/entrada |
| Visão geral | Um único `$facet` com sub-pipelines: resumo, por canal, três rankings (`$group`, `$sort`, `$limit`, `$lookup` das contas), por tipo e por país, e por semana (`$dateTrunc`) |

A resposta da API traz o resultado e a pipeline que o produziu. Os valores monetários da API estão sempre em centavos. A Visão geral é `GET /api/visao-geral?top=10` (`top` de 1 a 50) e o `/api/explain` também aceita `consulta=visao_geral`.

### Estrutura das pastas

```text
backend/
  app/
    main.py           rotas da API (consultas e busca de contas)
    db.py             conexão, validadores $jsonSchema e índices
    crud/             rotas de escrita: contas, transações e casos
    consultas/        uma pipeline por pergunta
    explain.py        resumo do explain() e comparação com/sem índice
  scripts/            gerador de dados e verificação do gabarito
  tests/              testes com um mini-grafo de 10 contas
frontend/
  index.html          página única, sem etapa de build
  js/                 estado, chamadas à API e componentes
    paginas/          Visão geral, Contas e Casos
  css/                tema escuro e layout para celular
docker-compose.yml    MongoDB (replica set de um nó)
```

### Testes

```bash
uv run pytest
```

Os testes criam um banco `lavagem_test` no mesmo MongoDB, com um mini-grafo em que cada esquema aparece uma vez, e o apagam no final.

## Limites conhecidos

<details>
<summary>O que o <code>$graphLookup</code> não faz, e como contornamos</summary>

- **Ele devolve as arestas alcançadas, não os caminhos.** Nos ciclos, o caminho é remontado em Python (`reconstruir()` em `backend/app/consultas/ciclos.py`). É uma busca em profundidade sobre as poucas arestas que o banco devolveu, e é o **único** trecho da investigação fora do banco. As outras consultas só formatam o resultado e buscam os dados das contas numa consulta `$in`.
- **Ele não conhece a ordem no tempo.** O `restrictSearchWithMatch` não compara a data de uma aresta com a da anterior. No rastrear, "alcançável" não quer dizer "o dinheiro passou por ali depois". Nos ciclos, a ordem e a janela são verificadas na reconstrução.
- **Ele tem limite de memória.** Usa até 100 MB e não recorre ao disco. Por isso a base é pequena.
- **O explain não detalha as buscas internas dele.** O estágio aparece com `nReturned`, sem índice nem documentos examinados. O contador "docs examinados" (do `serverStatus`) também não as inclui. Por isso o `/api/explain` mostra à parte uma **busca por salto** (`find({origem: conta})`), com índice e forçando leitura completa (`hint: {$natural: 1}`).
</details>

<details>
<summary>Outros limites</summary>

- **Varredura de ciclos.** Com valor mínimo baixo, quase toda conta vira candidata: com R$ 0, são 244 candidatas e cerca de 9 s. Com o padrão de R$ 50 mil, são 12 candidatas e cerca de 20 ms. Sem conta informada, a API exige valor mínimo de pelo menos R$ 1.000 (cerca de 0,2 s).
- **Janelas fixas.** Fracionamento agrupa por dia (UTC) e Pontes por blocos de `janela_horas` alinhados ao relógio. Não são janelas deslizantes: um esquema que atravessa a meia-noite fica dividido.
- **Dados sintéticos.** Os resultados dependem do que nós mesmos plantamos. As contas da cadeia e as pontes não recebem movimento comum, para a demonstração ficar legível.
- **Ideia para o futuro:** fazer as mesmas perguntas em Neo4j/Cypher e comparar.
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
