# Plano: CRUD, visão geral do negócio e recursos do MongoDB

Spec: `SPEC.md` (projeto base) + este plano. Objetivo da disciplina: aprender MongoDB, armazenando dados e extraindo informação do negócio. O projeto hoje só lê; este plano acrescenta escrita (CRUD completo), rankings de negócio e recursos de banco (validação, índice de texto, transação multi-documento).

## Global Constraints

- Python 3.12, FastAPI, **pymongo síncrono**, Pydantic v2. Tipagem nas assinaturas públicas. `ruff` (linha 100). Rodar `uv run ruff check backend` e `uv run ruff format --check backend` antes de commitar.
- Testes: `uv run pytest` contra **MongoDB real** (o do `docker compose`, banco `lavagem_test`), **sem mocks**. O Mongo já está no ar como replica set `rs0` depois da Task 1 (`docker compose up -d`).
- Valores monetários **sempre em centavos inteiros** (`int`), nunca float. Datas em UTC; na API em ISO-8601 com `Z` (use `app.serializacao.iso` / `para_json`).
- Identificadores de domínio e mensagens ao usuário em **português do Brasil** (`conta`, `transacao`, `caso`, `saldo_centavos`). Termos técnicos padrão em inglês.
- **Não alterar** a lógica das 5 consultas existentes (`rastrear`, `origem`, `ciclos`, `fracionamento`, `pontes`) nem os valores do gerador que definem os casos plantados: as contas plantadas da seed 42 listadas no README (`C-0096 → C-0480 → …`, `C-0020 → C-0005 → C-0153`, etc.) **têm de continuar as mesmas**. `uv run python backend/scripts/verificar_gabarito.py` tem de continuar passando.
- Toda escrita que altera **mais de um documento** roda numa **transação multi-documento** (`client.start_session()` + `session.with_transaction(...)`) quando `db.suporta_transacoes()` é verdadeiro.
- Erros da API: 404 para recurso inexistente, 409 para conflito de regra de negócio (saldo insuficiente, conta bloqueada, conta com transações), 422 para entrada inválida (validação Pydantic). Corpo `{"detail": "<mensagem em português>"}`.
- Front-end: Mithril.js v2 (global `window.m`) e d3 vendorizados, **módulos ES sem etapa de build**, sem novas dependências, tema escuro existente em `frontend/css/estilo.css` (reaproveitar suas variáveis de cor), funcionar em 1280×720 e no celular (o CSS já tem layout empilhado; seguir o mesmo padrão de media query). Valores na tela em `R$ 12.500,00` (usar `frontend/js/formato.js`), datas dd/mm/aaaa.
- Commits pequenos, mensagem em português no estilo do repositório (`Contas: rotas de escrita com transação multi-documento`). **Nunca** incluir `Co-Authored-By`, link de sessão ou "Generated with Claude Code".
- Sem funcionalidade fora da tarefa. Sem `print` de depuração.

## Task 1: Banco — replica set, validação de esquema, índices novos e saldo das contas

**Arquivos:** `docker-compose.yml`, `backend/app/db.py`, `backend/app/main.py` (só o lifespan), `backend/scripts/gerar_dados.py`, `backend/tests/conftest.py`, novo `backend/tests/test_banco.py`.

1. `docker-compose.yml`: o serviço `mongo` passa a rodar como replica set de um nó (transações multi-documento exigem replica set):
   - `command: ["--replSet", "rs0", "--bind_ip_all"]`
   - healthcheck que também inicia o replica set na primeira vez:
     `["CMD", "mongosh", "--quiet", "--eval", "try { rs.status().ok } catch (e) { rs.initiate({_id: 'rs0', members: [{_id: 0, host: 'localhost:27017'}]}).ok }"]`, `interval: 5s`, `timeout: 5s`, `retries: 20`, `start_period: 10s`.
   - Depois de alterar, recriar o container (`docker compose up -d --force-recreate`) e esperar ficar `healthy`.
2. `db.py`:
   - `MONGO_URI` padrão vira `mongodb://localhost:27017/?directConnection=true`.
   - Nova constante `CASOS = "casos"`.
   - `ESQUEMAS: dict[str, dict]` com o validador de cada coleção (conteúdo exato abaixo) e `aplicar_esquemas(db=None)`: para cada coleção, `create_collection(nome, validator=..., validationLevel="strict", validationAction="error")` se não existir; senão `db.command("collMod", nome, validator=..., validationLevel="strict", validationAction="error")`. Idempotente.
   - `criar_indices` passa a criar também: em `contas`, índice de texto `titular_text` em `[("titular", TEXT)]` com `default_language="portuguese"`; em `casos`, `status_1_criado_em_-1` em `[("status", 1), ("criado_em", -1)]`. Os índices de `transacoes` não mudam.
   - `preparar_banco(db=None)`: chama `aplicar_esquemas` e depois `criar_indices`.
   - `suporta_transacoes(db=None) -> bool`: `True` se `admin.command("hello")` tiver `setName` (replica set) ou `msg == "isdbgrid"`.
   - O lifespan de `main.py` passa a chamar `db.preparar_banco()` no lugar de `db.criar_indices()`.
3. Validadores (`$jsonSchema`, `bsonType`):
   - `contas`: obrigatórios `_id, titular, tipo, pais, aberta_em, saldo_centavos, status`. `_id` string 1–32; `titular` string 1–120; `tipo` enum `PF|PJ`; `pais` string com `pattern: "^[A-Z]{2}$"`; `aberta_em` date; `saldo_centavos` `["int","long"]` `minimum: 0`; `status` enum `ativa|em_observacao|bloqueada`; `notas` (opcional) array de objetos com obrigatórios `texto` (string 1–500) e `em` (date).
   - `transacoes`: obrigatórios `origem, destino, valor_centavos, data, canal`. `origem`/`destino` string 1–32; `valor_centavos` `["int","long"]` `minimum: 1`; `data` date; `canal` enum `PIX|TED|BOLETO|DINHEIRO`. O validador também tem, ao lado do `$jsonSchema`, `"$expr": {"$ne": ["$origem", "$destino"]}` (proíbe autotransferência).
   - `casos`: obrigatórios `titulo, padrao, status, contas, criado_em, atualizado_em`. `titulo` string 1–120; `padrao` enum `camadas|origem|ciclo|fracionamento|ponte|outro`; `status` enum `aberto|em_analise|arquivado`; `contas` array de string, `minItems: 1`; `transacoes` (opcional) array de `objectId`; `valor_total_centavos` (opcional) `["int","long"]` `minimum: 0`; `parametros` (opcional) object; `notas` (opcional) igual a `contas.notas`; `criado_em`, `atualizado_em` date.
4. `gerar_dados.py`:
   - Cada conta ganha `saldo_centavos`, `status: "ativa"` e `notas: []`. O saldo é sorteado por um **gerador separado** `random.Random(seed + 1)`, depois de toda a geração, para não mudar a sequência aleatória que escolhe as contas plantadas: PF `randint(50_000, 5_000_000)`, PJ `randint(1_000_000, 50_000_000)`.
   - `popular()` apaga também `casos` (os casos salvos referenciam os dados antigos) e chama `db.preparar_banco(banco)` **antes** dos `insert_many`, para que os dados gerados passem pela validação.
   - Docstring do módulo atualizada (apaga e recria `contas`, `transacoes`, `gabarito` e `casos`).
5. `conftest.py`:
   - Cada conta da fixture ganha `saldo_centavos: 10_000_000` (R$ 100 mil), `status: "ativa"`, `notas: []`.
   - O fixture `banco` chama `db.preparar_banco(b)` antes de inserir.
   - Novo fixture **function-scoped** `banco_mutavel` (depende de `banco`): entrega o banco e, ao final do teste, restaura o estado original: `delete_many({})` em `contas`, `transacoes` e `casos` e reinsere `copy.deepcopy(CONTAS)` e `copy.deepcopy(TRANSACOES)`. As Tasks 2–4 usam esse fixture em todo teste que escreve, para não quebrar os testes de leitura (que esperam 10 contas e 23 transações).
6. `test_banco.py` (com o fixture `banco_mutavel`): o banco rejeita (`pymongo.errors.WriteError`, código 121) transação com `origem == destino`, com `valor_centavos: 0` e com `canal: "CHEQUE"`; rejeita conta com `tipo: "XX"` e com `saldo_centavos: -1`; aceita uma transação válida. `preparar_banco` pode ser chamado duas vezes sem erro. `contas.index_information()` contém `titular_text`. `suporta_transacoes()` é `True` (mensagem de falha: suba o Mongo com `docker compose up -d`, que roda em replica set).
7. Rodar `uv run python backend/scripts/gerar_dados.py` e `uv run python backend/scripts/verificar_gabarito.py` e conferir que as contas plantadas impressas são as mesmas do README. Suíte inteira verde.

## Task 2: Contas e transações — CRUD com transação multi-documento

**Arquivos:** novo pacote `backend/app/crud/` (`__init__.py`, `contas.py`, `transacoes.py`), `backend/app/main.py` (incluir os routers), novo `backend/tests/test_crud_contas.py`.

Cada módulo de `crud/` define seus modelos Pydantic, as funções de serviço e um `APIRouter` (prefixo `/api`), incluído em `main.py` com `app.include_router(...)` **antes** do `app.mount("/", StaticFiles...)`. A rota `GET /api/contas` (busca) já existe em `main.py` e continua lá. Use `para_json` nas respostas (contas com `id` em vez de `_id`, como a rota de busca já faz). Datas novas: `datetime.now(UTC)` truncado a milissegundos.

Contas (`crud/contas.py`):
- `GET /api/contas/{conta_id}`: `{conta, totais: {enviado_centavos, recebido_centavos, qtd_enviadas, qtd_recebidas}, extrato: [...]}`. `extrato` = últimas 20 transações em que a conta é origem ou destino (`find` com `$or`, `sort data -1`), no formato de `app.consultas._comum.aresta`. `totais` por uma agregação (`$match` com `$or` + `$group` com `$cond`). 404 se a conta não existe.
- `POST /api/contas` corpo `{titular, tipo, pais="BR", saldo_centavos=0}` → 201 com a conta criada. Id gerado pelo servidor: maior `_id` que casa `^C-\d{4}$` + 1, formato `C-0501`; `C-0001` se não houver nenhum. Em `DuplicateKeyError`, tentar de novo (até 3 vezes). `status: "ativa"`, `notas: []`, `aberta_em` agora.
- `PATCH /api/contas/{conta_id}` corpo `{titular?, status?, nota?}`: ao menos um campo (senão 422). `$set` de `titular`/`status`, `$push` de `{texto: nota, em: agora}` em `notas`. `find_one_and_update(..., return_document=AFTER)`. 404 se não existe. Devolve a conta.
- `PATCH /api/contas` (em lote) corpo `{contas: list[str] (1–100), status}` → `update_many({_id: {$in: contas}}, {$set: {status}})` → `{"encontradas": matched_count, "alteradas": modified_count}`.
- `DELETE /api/contas/{conta_id}`: 404 se não existe; **409** se houver qualquer transação com a conta como origem ou destino, com a mensagem `"A conta tem N transações. O MongoDB não tem chave estrangeira: a API impede a exclusão para não deixar transações órfãs."`; senão `delete_one` → 204.

Transações (`crud/transacoes.py`):
- `POST /api/transacoes` corpo `{origem, destino, valor_centavos (>= 1), canal (PIX|TED|BOLETO|DINHEIRO), data? (padrão agora)}`. `origem == destino` → 422. Passos, numa transação multi-documento:
  1. `update_one({_id: origem, status: {$ne: "bloqueada"}, saldo_centavos: {$gte: valor}}, {$inc: {saldo_centavos: -valor}})`. Se não casar: descobrir o motivo e falhar com 404 (`Conta de origem X não encontrada`), 409 (`Conta de origem X está bloqueada`) ou 409 (`Saldo insuficiente na conta X`).
  2. `update_one({_id: destino, status: {$ne: "bloqueada"}}, {$inc: {saldo_centavos: +valor}})`. Se não casar: 404 ou 409 do mesmo jeito.
  3. `insert_one` da transação.
  Um erro em qualquer passo levanta uma exceção dentro do callback de `with_transaction`, o que **desfaz** os passos anteriores; a rota converte a exceção em `HTTPException`. Sem replica set (`suporta_transacoes()` falso), os passos rodam sem sessão e, se o passo 2 ou 3 falhar, o débito do passo 1 é devolvido manualmente.
  Resposta 201: `{transacao: <aresta>, atomica: bool, saldos: {<origem>: x, <destino>: y}}`.
- `DELETE /api/transacoes/{transacao_id}` (estorno). Id que não é ObjectId válido → 404. Na transação: `find_one_and_delete` (404 se não existe); `update_one` no destino com `saldo_centavos: {$gte: valor}` e `$inc: -valor` (se não casar: 409 `Saldo da conta X insuficiente para o estorno`, e a transação volta a existir porque o abort desfaz o delete); `$inc: +valor` na origem. Resposta 200: `{estornada: <aresta>, atomica: bool, saldos: {...}}`. O estorno vale para qualquer transação, inclusive as geradas.

Testes (`test_crud_contas.py`, todos com `banco_mutavel`, via `cliente` da API): criar conta (id `C-0001` no banco de teste) e lê-la; `PATCH` com status + nota (a nota aparece com `em` em ISO); `PATCH` em lote; excluir conta sem transações (204, depois 404) e com transações (`A` → 409); `POST /api/transacoes` A→B R$ 1.000: saldos de A e B mudam, a resposta traz `atomica: true` e `/api/rastrear?conta=A&saltos=1` passa a mostrar a nova aresta; saldo insuficiente → 409 e nada muda; **destino inexistente → 404 e o saldo da origem não mudou** (prova de atomicidade); origem bloqueada → 409; `origem == destino` → 422; canal inválido → 422; estorno devolve os saldos e remove a transação; estorno com saldo insuficiente no destino → 409 e a transação continua existindo; estorno de id inexistente → 404.

## Task 3: Casos de investigação — CRUD da coleção `casos`

**Arquivos:** novo `backend/app/crud/casos.py`, `backend/app/main.py` (incluir router), novo `backend/tests/test_casos.py`.

Um caso guarda um achado das consultas: documento com arrays **embutidos** (`contas`, `transacoes`, `notas`), ao contrário de `transacoes`, que referencia `contas` pelo id.

- `POST /api/casos` corpo `{titulo, padrao, contas: list[str] (1–50), transacoes: list[str] (ids hex, até 500, padrão []), parametros: dict = {}, nota?: str}`. Id de transação inválido → 422. Contas inexistentes → 404 listando quais faltam (`count`/`find` com `$in`). `valor_total_centavos` calculado **no banco** (agregação `$match _id $in` + `$group $sum`; 0 se vazio). `status: "aberto"`, `notas: [{texto, em}]` se veio `nota`, senão `[]`; `criado_em = atualizado_em = agora`. Resposta 201 com o caso (`id` string, `transacoes` como strings).
- `GET /api/casos?status=&padrao=&limite=50` (limite 1–200): lista ordenada por `criado_em` desc, filtros opcionais. Cada item sem os arrays grandes: inclui `qtd_contas` e `qtd_transacoes` no lugar de `transacoes` (projeção com `$size` numa agregação ou `find` + projeção; escolha a mais simples).
- `GET /api/casos/{caso_id}`: agregação com `$match` + `$lookup` em `contas` (como `contas_info`: `id, titular, tipo, pais, status, saldo_centavos`) + `$lookup` em `transacoes` (como `transacoes_info`, no formato `aresta`). A resposta inclui `pipeline` (via `pipeline_para_json`), para a interface mostrar o `$lookup` como "join". 404 se não existe ou id inválido.
- `PATCH /api/casos/{caso_id}` corpo `{titulo?, status?, nota?}`: ao menos um (senão 422). `$set` + `$push` em `notas` + `atualizado_em`. `find_one_and_update` AFTER. 404.
- `DELETE /api/casos/{caso_id}`: `delete_one`; 404 se nada apagado; 204.

Testes (`test_casos.py`, com `banco_mutavel`): criar caso do ciclo E→F→G da fixture com as 3 transações → `valor_total_centavos == 29_100_000`; conta inexistente → 404; id de transação inválido → 422; padrão inválido → 422; listar com e sem filtro; detalhe traz `contas_info` com 3 contas, `transacoes_info` com 3 e `pipeline` com `$lookup`; `PATCH` muda status, acrescenta nota e avança `atualizado_em`; corpo vazio → 422; `DELETE` → 204 e depois 404.

## Task 4: Visão geral do negócio ($facet) e busca por texto

**Arquivos:** novo `backend/app/consultas/visao_geral.py`, `backend/app/main.py`, `backend/app/explain.py` (só se precisar para aceitar a nova consulta), novo `backend/tests/test_visao_geral.py`.

1. `visao_geral.montar(top: int = 10) -> Plano` sobre `transacoes`: **uma** agregação com `$facet` contendo:
   - `resumo`: `$group` geral → `qtd`, `total_centavos`, `media_centavos` (inteiro: `$toLong` de `$round` da média), `primeira`, `ultima` (datas).
   - `por_canal`: `$group` por `canal` → `qtd`, `total_centavos`, `media_centavos`; ordenado por `total_centavos` desc.
   - `mais_enviaram`: `$group` por `origem` → `total_centavos`, `qtd`; `$sort` desc; `$limit top`; `$lookup` em `contas` para `titular` e `tipo`.
   - `mais_receberam`: o mesmo por `destino`.
   - `mais_movimentaram`: cada transação conta para os dois lados (`$project` de um array `[origem, destino]` + `$unwind`), `$group` por conta → `total_centavos`, `qtd`; `$sort`, `$limit`, `$lookup`.
   - `por_tipo`: `$lookup` da conta de origem → `$group` por `tipo` (PF/PJ) → `qtd`, `total_centavos`.
   - `por_pais_destino`: `$lookup` da conta de destino → `$group` por `pais` → `qtd`, `total_centavos`; ordenado por `total_centavos` desc.
   - `por_semana`: `$group` por `$dateTrunc` (`unit: "week"`, `startOfWeek: "monday"`) → `qtd`, `total_centavos`; ordenado pela data asc.
   Os itens de ranking saem como `{conta, titular, tipo, total_centavos, qtd}` (e `{canal, ...}`, `{tipo, ...}`, `{pais, ...}`, `{semana, ...}` nos outros).
   `visao_geral(top: int = 10) -> dict` executa com `app.consultas._comum.executar` e devolve `{"consulta": "visao_geral", "parametros": {"top": top}, "colecao": "transacoes", "rankings": <o documento do $facet, com resumo como objeto e não lista>, "pipeline": ..., "stats": ...}`.
2. Rota `GET /api/visao-geral?top=10` (`top` 1–50). Incluir `visao_geral` em `CONSULTAS` e no `Literal` de `/api/explain` (com um modelo de parâmetros `ParamsVisaoGeral(top)`), conferindo que `explain.explicar` funciona com `$facet`.
3. Busca por texto em contas: `GET /api/contas` ganha `modo: Literal["regex", "texto"] = "regex"`. `regex` é o comportamento atual. `texto` usa `{"$text": {"$search": q}}` com projeção e ordenação por `{"$meta": "textScore"}` (sem devolver o score); `q` vazio cai na listagem normal.
4. `GET /api/contas/explain-busca?q=<texto>` (q obrigatório, 1–64): roda `explain` (`executionStats`) do `find` em `contas` nos dois modos e devolve `{"regex": resumo, "texto": resumo}`, com `resumo = {estagio, indice, docs_examinados, chaves_examinadas, retornados, tempo_ms}` (estágio vencedor mais relevante: `COLLSCAN`, `TEXT_MATCH`, `IXSCAN`…). Reaproveitar helpers de `explain.py` se couberem. **Atenção:** a Task 2 criou `GET /api/contas/{conta_id}`; a rota `/api/contas/explain-busca` tem de ser registrada **antes** dela para não ser capturada como id.

Testes (`test_visao_geral.py`, fixture `banco`, só leitura) com o mini-grafo de `conftest.py`: `resumo.qtd == 23`; `por_canal` tem PIX 11, TED 3, DINHEIRO 9; `mais_enviaram[0]` é `D` com `17_100_000`; `mais_receberam[0]` é `D` com `19_030_000`; `por_tipo` soma 23 transações; `/api/visao-geral?top=0` → 422; resposta traz `pipeline` com `$facet`; `/api/explain?consulta=visao_geral` → 200. Busca: `/api/contas?q=Titular&modo=texto` devolve contas; `/api/contas/explain-busca?q=titular` → o modo `regex` tem `estagio == "COLLSCAN"` e o `texto` usa o índice `titular_text`.

## Task 5: Front-end — páginas e a aba "Visão geral"

**Arquivos:** `frontend/js/estado.js`, `frontend/js/api.js`, `frontend/js/app.js`, `frontend/js/componentes/Barra.js`, novo `frontend/js/paginas/VisaoGeral.js`, `frontend/css/estilo.css`.

Hoje toda aba é uma consulta de grafo (`CONSULTAS` + `estado.consulta`). Esta tarefa cria o mecanismo de **páginas** que as Tasks 6 e 7 vão usar:
- `estado.js`: `export const PAGINAS = { visao_geral: { titulo: "Visão geral", pergunta: "Como o dinheiro circula na base?" } }` e `estado.pagina` (`null` quando a tela é uma consulta). `acoes.abrirPagina(nome)` e `acoes.trocarConsulta` zera `estado.pagina`. `acoes.rastrearDe` também zera `estado.pagina`.
- `Barra.js`: depois das abas de consulta, um separador visual e as abas de `PAGINAS`. Com uma página aberta, a barra não mostra os campos da consulta (a página tem seus próprios controles).
- `app.js`: com `estado.pagina`, `main.corpo` renderiza o componente da página (mapa `nome → componente`) em vez do grafo + painel lateral.
- `api.js`: `visaoGeral(top)`.
- `paginas/VisaoGeral.js`: carrega `/api/visao-geral` ao abrir (e um seletor de `top` 5/10/20). Mostra: cartões do `resumo` (transações, volume total, ticket médio, período); rankings `mais_movimentaram`, `mais_enviaram`, `mais_receberam` como listas com barra horizontal proporcional (div com largura %), clicar numa conta chama `acoes.rastrearDe(conta)`; `por_canal`, `por_tipo`, `por_pais_destino` como barras horizontais; `por_semana` como colunas simples (divs ou SVG renderizado pelo Mithril). Um bloco recolhível "Pipeline executada" (`<details>` com `<pre>` do JSON e o tempo/docs examinados de `stats`). Estados: carregando, erro, vazio.
- CSS: classes novas no mesmo tema, layout em grade que vira uma coluna no celular.
- Verificar: `node --check` em cada arquivo alterado (se a versão do Node não aceitar módulos ES com `--check`, use `node --experimental-default-type=module --check`); subir a API (`uv run uvicorn app.main:app --app-dir backend --port 8010`) e conferir com `curl` que `/`, `/js/paginas/VisaoGeral.js` e `/api/visao-geral` respondem 200. `uv run pytest` continua verde.

## Task 6: Front-end — aba "Contas" (CRUD, transferência e estorno)

**Arquivos:** `frontend/js/estado.js` (entrada em `PAGINAS` e estado da página), `frontend/js/api.js`, `frontend/js/app.js` (mapa de páginas), novo `frontend/js/paginas/Contas.js`, `frontend/css/estilo.css`.

- `api.js`: além de `get`, uma função `enviar(metodo, caminho, corpo)` com o mesmo tratamento de erro (`mensagemDeErro`), que aceita 204 sem corpo. Funções: `conta(id)`, `criarConta(c)`, `alterarConta(id, campos)`, `alterarContasEmLote(contas, status)`, `excluirConta(id)`, `criarTransacao(t)`, `estornarTransacao(id)`, `contasTexto(q)` (modo texto), `explainBusca(q)`.
- `PAGINAS.contas = { titulo: "Contas", pergunta: "Cadastre, altere e movimente contas" }`.
- `paginas/Contas.js`:
  - Busca com autocompletar (reaproveitar o padrão de `Barra.js`) e um seletor "regex / texto ($text)"; botão "Comparar no explain()" mostra a tabela regex × texto de `/api/contas/explain-busca` (estágio, índice, docs examinados, tempo).
  - Conta selecionada: titular, tipo, país, aberta em, **saldo**, status (select `ativa / em observação / bloqueada`, salva com `PATCH`), notas (lista + campo para acrescentar), totais enviado/recebido, extrato (as 20 últimas) com botão "Estornar" por linha (`confirm()` antes), botão "Rastrear daqui" (`acoes.rastrearDe`) e "Excluir conta" (`confirm()`; a mensagem 409 da API aparece na tela).
  - Formulário "Nova conta" (titular, tipo, país, saldo inicial em R$) que abre a conta criada.
  - Formulário "Nova transferência" (origem preenchida com a conta aberta, destino, valor em R$, canal): mostra o resultado, incluindo se foi **atômica** e os saldos novos, e recarrega a conta.
  - Valores digitados em reais viram centavos inteiros (`Math.round(v * 100)`). Mensagens de sucesso e de erro visíveis; botões desabilitados durante a requisição.
- Verificar como na Task 5, com `curl` em `/js/paginas/Contas.js`.

## Task 7: Front-end — aba "Casos" e "Salvar como caso"

**Arquivos:** `frontend/js/estado.js`, `frontend/js/api.js`, `frontend/js/app.js`, novo `frontend/js/paginas/Casos.js`, `frontend/js/componentes/Detalhes.js`, `frontend/css/estilo.css`.

- `api.js`: `casos(filtros)`, `caso(id)`, `criarCaso(c)`, `alterarCaso(id, campos)`, `excluirCaso(id)`.
- `PAGINAS.casos = { titulo: "Casos", pergunta: "Achados salvos para investigar" }`.
- `paginas/Casos.js`: lista com filtros de status e padrão (título, padrão, status, nº de contas, valor, criado em); ao selecionar: título editável, status (`aberto / em análise / arquivado`), notas + campo para acrescentar, tabela `contas_info` (clicar → `acoes.rastrearDe`), lista `transacoes_info`, valor total, bloco recolhível com a `pipeline` do `$lookup`, botão "Excluir caso" (`confirm()`).
- `Detalhes.js` (painel lateral das consultas de grafo): quando há resultado, botão **"Salvar como caso"**. Usa o grupo selecionado se houver (contas = ids de `grupo.nos`, transações = ids de `grupo.arestas`), senão o resultado inteiro (`r.nos`, `r.arestas`). `padrao`: rastrear → `camadas`, origem → `origem`, ciclos → `ciclo`, fracionamento → `fracionamento`, pontes → `ponte`. Título sugerido via `prompt()` (ex.: `Ciclo C-0020 → C-0005 → C-0153`). `parametros = r.parametros`. Depois de salvar, mostra um aviso com link "abrir caso" (abre a página Casos com ele selecionado).
- No mesmo painel, botão **"Colocar contas em observação"**: `PATCH /api/contas` em lote com as mesmas contas e `status: "em_observacao"`, mostrando "N contas alteradas" (demonstra `update_many`).
- Verificar como na Task 5.

## Task 8: Documentação

**Arquivos:** `README.md`, `SPEC.md`.

- README: atualizar a seção de execução (o compose agora sobe replica set; quem já tinha o container antigo roda `docker compose up -d --force-recreate`; `MONGO_URI` padrão com `directConnection=true`). Acrescentar as abas Visão geral, Contas e Casos na tabela de telas e no "Usando a interface". Nova seção "Escrevendo no banco (CRUD)" com uma tabela operação → rota → comando do MongoDB (`insert_one`, `find`/`aggregate`, `update_one` com `$set`/`$push`/`$inc`, `update_many`, `delete_one`, `find_one_and_delete`, transação multi-documento), explicando: por que transferência e estorno usam transação (débito e crédito juntos ou nada), por que o replica set é necessário, por que a exclusão de conta com transações é bloqueada (sem chave estrangeira no MongoDB), a validação `$jsonSchema` (com o `$expr` contra autotransferência) e documentos embutidos em `casos` × referências em `transacoes`. Atualizar "Dados" (coleção `casos`, campos `saldo_centavos`, `status`, `notas`), a lista de índices (texto em `titular`, `casos`) e a tabela de consultas (Visão geral com `$facet`). Acrescentar ao roteiro de demonstração: Visão geral; transferência sem saldo (409, nada muda); salvar um ciclo como caso; comparar regex × `$text` no explain.
- SPEC.md: atualizar §4 (modelo de dados e índices) e §7 (API) com as novas coleções, campos e rotas. Só o que existe no código.
- Português do Brasil, mesmo tom do README atual (frases diretas, sem exagero).
