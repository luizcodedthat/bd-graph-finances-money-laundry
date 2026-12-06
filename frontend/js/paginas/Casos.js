// Página "Casos": achados salvos para investigar (lista com filtros, detalhe com $lookup, edição).

import { acoes, PAGINAS } from "../estado.js";
import { api } from "../api.js";
import { brl, data, dia, num } from "../formato.js";

const m = window.m;

const STATUS = [
  ["aberto", "aberto"],
  ["em_analise", "em análise"],
  ["arquivado", "arquivado"],
];
export const PADROES = [
  ["camadas", "camadas"],
  ["origem", "origem"],
  ["ciclo", "ciclo"],
  ["fracionamento", "fracionamento"],
  ["ponte", "ponte"],
  ["outro", "outro"],
];
const rotulo = (lista, v) => (lista.find(([k]) => k === v) || [v, v])[1];

const st = {
  lista: null, // null = ainda não carregou
  filtro: { status: "", padrao: "" },
  atual: null, // resposta de /api/casos/{id}
  titulo: "", // título em edição
  nota: "",
  carregando: false,
  ocupado: false,
  msg: null, // {tipo: "ok" | "erro", texto}
};

const avisar = (tipo, texto) => {
  st.msg = { tipo, texto };
};

async function carregarLista() {
  st.carregando = true;
  m.redraw();
  try {
    st.lista = await api.casos(st.filtro);
  } catch (e) {
    avisar("erro", e.message);
  } finally {
    st.carregando = false;
    m.redraw();
  }
}

// Abre um caso no detalhe; devolve true se deu certo. Também usado pelo link "abrir caso".
async function abrir(id, { limparMsg = true } = {}) {
  let ok = false;
  if (limparMsg) st.msg = null;
  try {
    const c = await api.caso(id);
    st.atual = c;
    st.titulo = c.titulo;
    st.nota = "";
    ok = true;
  } catch (e) {
    avisar("erro", e.message);
  } finally {
    m.redraw();
  }
  return ok;
}

export function selecionarCaso(id) {
  return abrir(id);
}

// Executa uma escrita: bloqueia os botões, mostra erro ou sucesso (só depois de gravar) e redesenha.
async function escrever(acao) {
  if (st.ocupado) return;
  st.ocupado = true;
  st.msg = null;
  m.redraw();
  try {
    await acao();
  } catch (e) {
    avisar("erro", e.message);
  } finally {
    st.ocupado = false;
    m.redraw();
  }
}

// Recarrega detalhe e lista depois de uma escrita bem-sucedida.
async function recarregar(id, textoOk) {
  const ok = await abrir(id, { limparMsg: false });
  await carregarLista();
  if (ok) {
    if (!st.msg) avisar("ok", textoOk); // não esconde uma falha ao recarregar a lista
  }
  else avisar("erro", `Feito no servidor, mas não consegui recarregar o caso (${st.msg.texto}).`);
}

function alterar(campos, textoOk) {
  const id = st.atual.id;
  return escrever(async () => {
    await api.alterarCaso(id, campos);
    await recarregar(id, textoOk);
  });
}

function salvarTitulo() {
  const t = st.titulo.trim();
  if (!t) return avisar("erro", "Informe o título.");
  if (t === st.atual.titulo) return;
  return alterar({ titulo: t }, "Título atualizado.");
}

function acrescentarNota() {
  const n = st.nota.trim();
  if (!n) return;
  return alterar({ nota: n }, "Nota acrescentada.");
}

function excluir() {
  const c = st.atual;
  if (!window.confirm(`Excluir o caso "${c.titulo}"? As contas e transações não são alteradas.`)) return;
  return escrever(async () => {
    await api.excluirCaso(c.id);
    st.atual = null;
    await carregarLista();
    if (!st.msg) avisar("ok", "Caso excluído.");
  });
}

// ---------------------------------------------------------------- visão

const Campo = (texto, entrada) => m("label.campo", [m("span", texto), entrada]);

function Filtros() {
  const opcoes = (lista, atual, todos) => [
    m("option", { value: "", selected: atual === "" }, todos),
    ...lista.map(([v, r]) => m("option", { value: v, selected: v === atual }, r)),
  ];
  const mudar = (k) => (e) => {
    st.filtro[k] = e.target.value;
    carregarLista();
  };
  return m(".linha-form", [
    Campo("Status", m("select", { value: st.filtro.status, onchange: mudar("status") }, opcoes(STATUS, st.filtro.status, "todos"))),
    Campo("Padrão", m("select", { value: st.filtro.padrao, onchange: mudar("padrao") }, opcoes(PADROES, st.filtro.padrao, "todos"))),
    m("button.mini", { onclick: carregarLista, disabled: st.carregando }, st.carregando ? "carregando…" : "atualizar"),
  ]);
}

function Lista() {
  let corpo;
  if (!st.lista) corpo = m("p.mudo", st.carregando ? "Carregando casos…" : "Lista indisponível. Use \"atualizar\".");
  else if (!st.lista.length) corpo = m("p.mudo", "Nenhum caso salvo. Rode uma consulta e use \"Salvar como caso\".");
  else
    corpo = m(".explain", [
      m("table.fluxo", [
        m("thead", m("tr", ["Título", "Padrão", "Status", "Contas", "Valor", "Criado em"].map((h) => m("th", h)))),
        m(
          "tbody",
          st.lista.map((c) =>
            m("tr.clicavel", { key: c.id, class: st.atual && st.atual.id === c.id ? "selecionada" : "", onclick: () => abrir(c.id) }, [
              m("td.titulo-caso", c.titulo),
              m("td", rotulo(PADROES, c.padrao)),
              m("td", rotulo(STATUS, c.status)),
              m("td.num", c.qtd_contas),
              m("td.num", brl(c.valor_total_centavos)),
              m("td", dia(c.criado_em)),
            ]),
          ),
        ),
      ]),
    ]);
  return m("section.painel.cartao", [m("h2", `Casos${st.lista ? ` (${st.lista.length})` : ""}`), Filtros(), corpo]);
}

function Notas(c) {
  return m(".notas", [
    m("h3", "Notas"),
    c.notas.length
      ? m("ul.lista-notas", c.notas.map((n) => m("li", [n.texto, m("small.mudo", ` · ${data(n.em)}`)])))
      : m("p.mudo", "Sem notas."),
    m(
      "form.linha-form",
      {
        onsubmit: (e) => {
          e.preventDefault();
          acrescentarNota();
        },
      },
      [
        m("input.nota", {
          type: "text",
          placeholder: "acrescentar nota",
          "aria-label": "Nova nota",
          value: st.nota,
          oninput: (e) => (st.nota = e.target.value),
        }),
        m("button.mini[type=submit]", { disabled: st.ocupado || !st.nota.trim() }, "Acrescentar"),
      ],
    ),
  ]);
}

function TabelaContas(c) {
  return m(".explain", [
    m("table.fluxo", [
      m("thead", m("tr", ["Conta", "Titular", "Tipo", "País", "Status", "Saldo"].map((h) => m("th", h)))),
      m(
        "tbody",
        c.contas_info.map((x) =>
          m("tr.clicavel", { key: x.id, title: "rastrear a partir desta conta", onclick: () => acoes.rastrearDe(x.id) }, [
            m("td", x.id),
            m("td", x.titular),
            m("td", x.tipo),
            m("td", x.pais),
            m("td", x.status.replace("_", " ")),
            m("td.num", brl(x.saldo_centavos)),
          ]),
        ),
      ),
    ]),
  ]);
}

function TabelaTransacoes(c) {
  if (!c.transacoes_info.length) return m("p.mudo", "Nenhuma transação ligada ao caso.");
  return m(".explain", [
    m("table.fluxo", [
      m("thead", m("tr", ["Data", "De → Para", "Valor", "Canal"].map((h) => m("th", h)))),
      m(
        "tbody",
        c.transacoes_info.map((t) =>
          m("tr", { key: t.id }, [m("td", dia(t.data)), m("td", `${t.origem} → ${t.destino}`), m("td.num", brl(t.valor_centavos)), m("td", t.canal)]),
        ),
      ),
    ]),
  ]);
}

function Pipeline(c) {
  return m("details.pipeline-vg", [
    m("summary", "Pipeline executada ($lookup)"),
    m("pre.codigo", `db.casos.aggregate(${JSON.stringify(c.pipeline, null, 2)})`),
  ]);
}

function Detalhe(c) {
  return m("section.painel.cartao", [
    m("h2", "Caso selecionado"),
    m(
      "form.linha-form",
      {
        onsubmit: (e) => {
          e.preventDefault();
          salvarTitulo();
        },
      },
      [
        Campo("Título", m("input.titulo-edit", { type: "text", value: st.titulo, oninput: (e) => (st.titulo = e.target.value) })),
        m("button.mini[type=submit]", { disabled: st.ocupado || !st.titulo.trim() || st.titulo.trim() === c.titulo }, "Salvar título"),
      ],
    ),
    m(".linha-form", [
      Campo(
        "Status",
        m(
          "select",
          { value: c.status, disabled: st.ocupado, onchange: (e) => alterar({ status: e.target.value }, "Status atualizado.") },
          STATUS.map(([v, r]) => m("option", { value: v, selected: v === c.status }, r)),
        ),
      ),
      m("button.mini.perigo", { onclick: excluir, disabled: st.ocupado }, "Excluir caso"),
    ]),
    m(".ficha", [
      ["Padrão", rotulo(PADROES, c.padrao)],
      ["Valor total", m("span.saldo", brl(c.valor_total_centavos))],
      ["Criado em", dia(c.criado_em)],
      ["Contas", num(c.contas.length)],
      [
        "Transações",
        c.transacoes_info.length === c.transacoes.length
          ? num(c.transacoes_info.length)
          : [num(c.transacoes_info.length), m("small.mudo", ` (${num(c.transacoes.length - c.transacoes_info.length)} removidas por estorno)`)],
      ],
      ["Atualizado em", dia(c.atualizado_em)],
    ].map(([r, v]) => m(".ficha-item", [m(".resumo-rotulo", r), m(".ficha-valor", v)]))),
    Notas(c),
    m("h3.sub", "Contas (clique para rastrear)"),
    TabelaContas(c),
    m("h3.sub", "Transações"),
    TabelaTransacoes(c),
    Pipeline(c),
  ]);
}

export const Casos = {
  oninit() {
    // o estado sobrevive à troca de aba: recarrega a lista e o caso aberto
    st.msg = null;
    carregarLista();
    if (st.atual) abrir(st.atual.id);
  },
  view() {
    return m(".pagina.casos", [
      m(".pagina-topo", m("div", [m("h2.pagina-titulo", PAGINAS.casos.titulo), m("p.pergunta", PAGINAS.casos.pergunta)])),
      st.msg ? m(st.msg.tipo === "erro" ? ".erro" : ".sucesso", { role: st.msg.tipo === "erro" ? "alert" : "status" }, st.msg.texto) : null,
      m(".grade-contas", [m(".coluna-contas", Lista()), m(".coluna-contas", st.atual ? Detalhe(st.atual) : m("p.mudo.vg-aviso", "Selecione um caso na lista."))]),
    ]);
  },
};
