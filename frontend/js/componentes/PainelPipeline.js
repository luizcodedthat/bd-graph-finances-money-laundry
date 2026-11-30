// Painel com a pipeline EXATA executada no MongoDB, estatísticas e explain().

import { estado, acoes } from "../estado.js";
import { brl, num } from "../formato.js";

const m = window.m;

let copiado = false;
function textoMongosh(r) {
  return `db.${r.colecao}.aggregate(${JSON.stringify(r.pipeline, null, 2)})`;
}
async function copiar(r) {
  try {
    await navigator.clipboard.writeText(textoMongosh(r));
    copiado = true;
    setTimeout(() => {
      copiado = false;
      m.redraw();
    }, 1500);
  } catch (e) {
    /* sem permissão de clipboard: ignora */
  }
  m.redraw();
}

// Destaca os nomes dos estágios ("$graphLookup", "$group"…) no JSON.
function jsonColorido(obj) {
  const texto = JSON.stringify(obj, null, 2);
  const partes = texto.split(/("\$[A-Za-z]+")(?=:)/g);
  return partes.map((p, i) => (i % 2 ? m("span.estagio", p) : p));
}

const GRAFO = ["rastrear", "origem", "ciclos"];

export const PainelPipeline = {
  view() {
    const r = estado.resultado;
    if (!r) {
      return m("section.painel.pipeline", [
        m("h2", "Pipeline executada"),
        m("p.mudo", "A agregação enviada ao MongoDB aparece aqui."),
      ]);
    }
    const s = r.stats;
    return m("section.painel.pipeline", [
      m(".titulo-linha", [
        m("h2", "Pipeline executada"),
        m("button.mini", { onclick: () => copiar(r), title: "copiar para o mongosh" }, copiado ? "copiado ✓" : "copiar"),
      ]),
      m("pre.codigo", [m("span.mudo", `db.${r.colecao}.aggregate(`), "\n", jsonColorido(r.pipeline), m("span.mudo", "\n)")]),
      m("h2", "Resultado"),
      m(".numeros", [
        m(".grande", [
          `${num(s.nos)} contas · ${num(s.arestas)} transações`,
          s.grupos !== undefined ? ` · ${num(s.grupos)} achado(s)` : "",
        ]),
        m(".valor", { title: "soma dos valores das transações exibidas" }, [
          brl(s.valor_total_centavos),
          m("small.mudo", " em transações"),
        ]),
        m(".mudo", [
          `${s.tempo_ms.toLocaleString("pt-BR")} ms · ${num(s.docs_examinados)} docs examinados`,
          s.candidatas !== undefined ? ` · ${num(s.candidatas)} candidatas` : "",
        ]),
        GRAFO.includes(r.consulta)
          ? m(".nota", "O contador do MongoDB não inclui as buscas internas do $graphLookup; o explain() mostra a busca por salto.")
          : null,
      ]),
      m(
        "button.secundario",
        { onclick: () => (estado.explain ? acoes.fecharExplain() : acoes.explicar()), disabled: estado.carregandoExplain },
        estado.carregandoExplain ? "Executando explain…" : estado.explain ? "Fechar explain()" : "Ver explain()",
      ),
      estado.erroExplain ? m(".erro", estado.erroExplain) : null,
      estado.explain ? m(Explain, { e: estado.explain }) : null,
    ]);
  },
};

function linhaCursor(c) {
  return [
    m("td", c.plano || "—"),
    m("td", c.indices && c.indices.length ? c.indices.join(", ") : c.colscan ? m("span.ruim", "COLLSCAN") : "—"),
    m("td.num", c.totalDocsExamined ?? "—"),
    m("td.num", c.totalKeysExamined ?? "—"),
    m("td.num", c.executionTimeMillis ?? "—"),
  ];
}

const Explain = {
  view({ attrs: { e } }) {
    return m(".explain", { oncreate: (v) => v.dom.scrollIntoView({ behavior: "smooth", block: "start" }) }, [
      m("h3", 'explain("executionStats")'),
      m("table", [
        m("thead", m("tr", ["Estágio", "Plano / índice", "nReturned", "docs", "ms"].map((h) => m("th", h)))),
        m(
          "tbody",
          e.estagios.map((st) =>
            m("tr", [
              m("td.estagio", st.estagio),
              m("td", [
                st.plano ? m("div", st.plano) : null,
                st.indices && st.indices.length ? m("div.bom", "índice: " + st.indices.join(", ")) : null,
                st.colscan ? m("div.ruim", "COLLSCAN") : null,
                st.indexesUsed && st.indexesUsed.length ? m("div.bom", "índice: " + st.indexesUsed.join(", ")) : null,
                st.collectionScans ? m("div.ruim", `${st.collectionScans} COLLSCAN`) : null,
                st.obs ? m("div.mudo", st.obs) : null,
              ]),
              m("td.num", st.nReturned ?? "—"),
              m("td.num", st.totalDocsExamined ?? "—"),
              m("td.num", st.executionTimeMillis ?? st.executionTimeMillisEstimate ?? "—"),
            ]),
          ),
        ),
      ]),
      e.por_salto
        ? m(".por-salto", [
            m("h3", "Uma busca por salto do $graphLookup"),
            m("p.mudo", e.por_salto.descricao),
            m("pre.codigo.curto", `db.transacoes.find(${JSON.stringify(e.por_salto.filtro)})`),
            m("table", [
              m("thead", m("tr", ["", "Plano", "Índice", "docs", "chaves", "ms"].map((h) => m("th", h)))),
              m("tbody", [
                m("tr", [m("th", "com índice"), ...linhaCursor(e.por_salto.com_indice)]),
                m("tr", [m("th", "sem índice"), ...linhaCursor(e.por_salto.sem_indice)]),
              ]),
            ]),
          ])
        : null,
    ]);
  },
};
