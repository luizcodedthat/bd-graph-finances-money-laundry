// Estado global (um objeto simples) e as ações que o alteram. Após cada mudança: m.redraw().

import { api } from "./api.js";
import { animacao } from "./animacao.js";

const m = window.m;

// Definição das consultas e dos campos da barra. Valores "reais" viram centavos na API.
export const CONSULTAS = {
  rastrear: {
    titulo: "Rastrear",
    pergunta: "Para onde foi o dinheiro que saiu desta conta?",
    sobre: {
      padrao: "Camadas (layering)",
      texto:
        "A lavagem costuma ter três fases: colocação (o dinheiro entra no sistema), " +
        "ocultação e integração (volta à economia com aparência legal). Na ocultação, o valor " +
        "passa por várias contas, muitas vezes fatiado, para afastar o dinheiro da origem.",
      sinal: "uma cadeia de repasses em sequência, com valores parecidos que diminuem pouco a cada salto.",
    },
    grafo: true,
    campos: [
      { k: "conta", rotulo: "Conta", tipo: "conta", obrigatorio: true },
      { k: "saltos", rotulo: "Saltos", tipo: "int", min: 1, max: 6 },
      { k: "valor_min", rotulo: "Valor mín. (R$)", tipo: "reais" },
      { k: "data_ini", rotulo: "De", tipo: "data" },
      { k: "data_fim", rotulo: "Até", tipo: "data" },
    ],
    padrao: { conta: "", saltos: 3, valor_min: 0, data_ini: "", data_fim: "" },
  },
  origem: {
    titulo: "Origem",
    pergunta: "De onde veio o dinheiro que chegou a esta conta?",
    sobre: {
      padrao: "Rastreio da origem",
      texto:
        "É o caminho inverso: parte de uma conta suspeita e volta pelas transferências até " +
        "a fonte dos recursos. É assim que se liga um beneficiário final ao crime que gerou " +
        "o dinheiro, ou se acha uma conta \"funil\" que junta dinheiro de muitas fontes.",
      sinal: "muitas origens diferentes convergindo, em poucos saltos, para a mesma conta.",
    },
    grafo: true,
    campos: [
      { k: "conta", rotulo: "Conta", tipo: "conta", obrigatorio: true },
      { k: "saltos", rotulo: "Saltos", tipo: "int", min: 1, max: 6 },
      { k: "valor_min", rotulo: "Valor mín. (R$)", tipo: "reais" },
      { k: "data_ini", rotulo: "De", tipo: "data" },
      { k: "data_fim", rotulo: "Até", tipo: "data" },
    ],
    padrao: { conta: "", saltos: 3, valor_min: 0, data_ini: "", data_fim: "" },
  },
  ciclos: {
    titulo: "Ciclos",
    pergunta: "Há dinheiro que sai de uma conta e volta para ela?",
    sobre: {
      padrao: "Ciclo (round-tripping)",
      texto:
        "O dinheiro sai de uma conta, passa por intermediários (empresas de fachada, " +
        "empréstimos ou serviços fictícios) e volta para quem enviou, agora com aparência de " +
        "receita legítima. A perda em cada salto representa as taxas pagas aos intermediários.",
      sinal: "um caminho fechado, em ordem cronológica e em pouco tempo, com valores altos.",
    },
    grafo: true,
    campos: [
      { k: "conta", rotulo: "Conta (opcional)", tipo: "conta" },
      { k: "max_saltos", rotulo: "Máx. saltos", tipo: "int", min: 2, max: 6 },
      { k: "valor_min", rotulo: "Valor mín. (R$)", tipo: "reais" },
      { k: "janela_horas", rotulo: "Janela (h)", tipo: "int", min: 1, max: 2160 },
    ],
    padrao: { conta: "", max_saltos: 5, valor_min: 50000, janela_horas: 72 },
  },
  fracionamento: {
    titulo: "Fracionamento",
    pergunta: "Quem faz muitas transações logo abaixo do limite no mesmo dia?",
    sobre: {
      padrao: "Fracionamento (smurfing)",
      texto:
        "Operações acima de certos valores precisam ser comunicadas às autoridades (nos EUA, " +
        "saques e depósitos em espécie acima de US$ 10 mil; aqui usamos R$ 10 mil como " +
        "exemplo). Para fugir da comunicação, o valor é dividido em muitas operações " +
        "menores, às vezes feitas por várias pessoas (os \"smurfs\").",
      sinal: "muitas transações de uma mesma conta, no mesmo dia, todas logo abaixo do limite.",
    },
    campos: [
      { k: "limite", rotulo: "Limite (R$)", tipo: "reais" },
      { k: "margem_pct", rotulo: "Margem (%)", tipo: "num", min: 1, max: 99 },
      { k: "min_tx", rotulo: "Mín. transações", tipo: "int", min: 2 },
      { k: "total_min", rotulo: "Total mín. (R$)", tipo: "reais" },
    ],
    padrao: { limite: 10000, margem_pct: 15, min_tx: 8, total_min: 50000 },
  },
  pontes: {
    titulo: "Pontes",
    pergunta: "Quem recebe muito e repassa quase tudo em seguida?",
    sobre: {
      padrao: "Conta de passagem (mula / laranja)",
      texto:
        "Contas em nome de terceiros, que só servem para o dinheiro passar: recebem de várias " +
        "origens e repassam quase tudo para vários destinos em poucas horas, sem guardar saldo. " +
        "Assim, a ligação direta entre quem paga e quem recebe se quebra.",
      sinal: "saída ≈ entrada (razão perto de 1) numa janela curta, com várias contrapartes.",
    },
    campos: [
      { k: "janela_horas", rotulo: "Janela (h)", tipo: "int", min: 1, max: 168 },
      { k: "valor_min_total", rotulo: "Entrada mín. (R$)", tipo: "reais" },
      { k: "razao_min", rotulo: "Razão mín.", tipo: "num", passo: 0.01 },
      { k: "razao_max", rotulo: "Razão máx.", tipo: "num", passo: 0.01 },
      { k: "min_contrapartes", rotulo: "Mín. contrapartes", tipo: "int", min: 1 },
    ],
    padrao: {
      janela_horas: 24,
      valor_min_total: 100000,
      razao_min: 0.85,
      razao_max: 1.05,
      min_contrapartes: 3,
    },
  },
};

// Exemplo oferecido no grafo vazio: parâmetros que mostram um caso plantado (semente 42).
export const EXEMPLOS = {
  rastrear: { descricao: "Rastrear C-0096 por 5 saltos", params: { conta: "C-0096", saltos: 5 } },
  origem: { descricao: "Origem de C-0475 por 5 saltos", params: { conta: "C-0475", saltos: 5 } },
  ciclos: { descricao: "Ciclos na base toda, valores padrão", params: {} },
  fracionamento: { descricao: "Fracionamento com os valores padrão", params: {} },
  pontes: { descricao: "Pontes com os valores padrão", params: {} },
};

// Páginas além das consultas de grafo. Para criar uma: entrada aqui, componente em
// js/paginas/ e a ligação nome -> componente em app.js (mapa PAGINA_COMPONENTE).
export const PAGINAS = {
  visao_geral: { titulo: "Visão geral", pergunta: "Como o dinheiro circula na base?" },
  contas: { titulo: "Contas", pergunta: "Cadastre, altere e movimente contas" },
  casos: { titulo: "Casos", pergunta: "Achados salvos para investigar" },
};

export const estado = {
  saude: null,
  consulta: "rastrear",
  pagina: null, // nome em PAGINAS quando uma página está aberta; null quando a tela é uma consulta
  params: Object.fromEntries(Object.entries(CONSULTAS).map(([k, c]) => [k, { ...c.padrao }])),
  carregando: false,
  erro: null,
  resultado: null, // resposta da API
  grupoSel: null, // id do grupo destacado (ciclos/fracionamento/pontes)
  explain: null,
  carregandoExplain: false,
  erroExplain: null,
  sugestoes: [], // autocompletar de contas
  tooltip: null, // {x, y, linhas: []}
  sobreAberto: true, // cartão "Sobre o padrão" sobre o grafo
};

// Converte o formulário (reais, datas do <input type=date>) para os parâmetros da API.
function paramsDaApi(nome) {
  const def = CONSULTAS[nome];
  const p = estado.params[nome];
  const saida = {};
  for (const c of def.campos) {
    let v = p[c.k];
    if (v === "" || v === null || v === undefined) continue;
    if (c.tipo === "reais") v = Math.round(Number(v) * 100);
    else if (c.tipo === "data") v = c.k === "data_fim" ? `${v}T23:59:59Z` : `${v}T00:00:00Z`;
    else if (c.tipo === "conta") v = String(v).trim().toUpperCase();
    if (c.tipo === "conta" && !v) continue;
    saida[c.k] = v;
  }
  return saida;
}

export const acoes = {
  async atualizarSaude() {
    try {
      estado.saude = await api.saude();
    } catch (e) {
      estado.saude = { ok: false, erro: e.message };
    }
    m.redraw();
  },

  iniciar() {
    return acoes.atualizarSaude();
  },

  abrirPagina(nome) {
    estado.pagina = nome;
    m.redraw();
  },

  trocarConsulta(nome) {
    if (nome !== estado.consulta) estado.sobreAberto = true;
    estado.pagina = null;
    estado.consulta = nome;
    m.redraw();
  },

  alterarParam(k, v) {
    estado.params[estado.consulta][k] = v;
  },

  async buscarContas(q) {
    try {
      estado.sugestoes = await api.contas(q);
    } catch (e) {
      estado.sugestoes = [];
    }
    m.redraw();
  },

  async executar(nome = estado.consulta) {
    const def = CONSULTAS[nome];
    const faltando = def.campos.find((c) => c.obrigatorio && !String(estado.params[nome][c.k]).trim());
    if (faltando) {
      estado.erro = `Informe: ${faltando.rotulo}`;
      m.redraw();
      return;
    }
    estado.pagina = null;
    estado.consulta = nome;
    estado.carregando = true;
    estado.erro = null;
    estado.explain = null;
    estado.erroExplain = null;
    animacao.parar();
    m.redraw();
    try {
      const r = await api.consultar(nome, paramsDaApi(nome));
      estado.resultado = r;
      estado.sobreAberto = false; // recolhe o texto para o grafo ficar livre (botão ⓘ reabre)
      estado.grupoSel = r.grupos.length ? r.grupos[0].id : null;
      animacao.preparar(true);
    } catch (e) {
      estado.erro = e.message;
    } finally {
      estado.carregando = false;
      m.redraw();
    }
  },

  verExemplo() {
    const ex = EXEMPLOS[estado.consulta];
    Object.assign(estado.params[estado.consulta], ex.params);
    acoes.executar();
  },

  // Duplo clique num nó: rastreia a partir dele.
  rastrearDe(conta) {
    estado.pagina = null;
    estado.params.rastrear.conta = conta;
    acoes.executar("rastrear");
  },

  selecionarGrupo(id) {
    estado.grupoSel = id;
    animacao.preparar(true);
    m.redraw();
  },

  async explicar() {
    if (!estado.resultado) return;
    const nome = estado.resultado.consulta;
    estado.carregandoExplain = true;
    estado.erroExplain = null;
    m.redraw();
    try {
      estado.explain = await api.explain(nome, paramsDaApi(nome));
    } catch (e) {
      estado.erroExplain = e.message;
    } finally {
      estado.carregandoExplain = false;
      m.redraw();
    }
  },

  fecharExplain() {
    estado.explain = null;
    m.redraw();
  },
};

// O que o grafo mostra agora: todos os nós/arestas do resultado, com o grupo selecionado
// em destaque e o nível de animação de cada elemento (do grupo, quando há um).
let _cache = { r: null, g: null, vista: null };
export function vistaAtual() {
  const r = estado.resultado;
  if (!r) return null;
  if (_cache.r === r && _cache.g === estado.grupoSel) return _cache.vista;

  const grupo = r.grupos.find((g) => g.id === estado.grupoSel) || null;
  const fonteNos = grupo ? grupo.nos : r.nos;
  const fonteArestas = grupo ? grupo.arestas : r.arestas;
  const nivelNo = new Map(fonteNos.map((n) => [n.id, n.nivel ?? 0]));
  const nivelAresta = new Map(fonteArestas.map((a) => [a.id, a.nivel ?? 0]));
  let max = 0;
  for (const v of nivelAresta.values()) max = Math.max(max, v);

  const inicio = grupo ? grupo.conta : r.parametros && r.parametros.conta;
  const vista = {
    grupo,
    inicio,
    nivelNo, // só elementos do grupo (ou tudo, se não há grupo) participam da animação
    nivelAresta,
    max: fonteArestas.length ? max : -1,
    alerta: ["ciclos", "fracionamento", "pontes"].includes(r.consulta),
  };
  _cache = { r, g: estado.grupoSel, vista };
  return vista;
}
