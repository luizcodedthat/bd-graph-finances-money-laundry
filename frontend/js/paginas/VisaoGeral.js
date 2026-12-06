// Página "Visão geral": rankings e totais da coleção de transações (uma agregação com $facet).

import { acoes, PAGINAS } from "../estado.js";
import { api } from "../api.js";
import { brl, brlCurto, num, dia } from "../formato.js";

const m = window.m;

const TOPS = [5, 10, 20];

const vg = { top: 10, dados: null, carregando: false, erro: null };

async function carregar() {
  vg.carregando = true;
  vg.erro = null;
  m.redraw();
  try {
    vg.dados = await api.visaoGeral(vg.top);
  } catch (e) {
    vg.erro = e.message;
  } finally {
    vg.carregando = false;
    m.redraw();
  }
}

// Lista de barras horizontais proporcionais ao maior valor. `clicavel` recebe o item.
function Barras(linhas, { clicavel } = {}) {
  const maior = Math.max(1, ...linhas.map((l) => l.total_centavos));
  return m(
    "ul.barras",
    linhas.map((l) =>
      m(
        "li.barra-linha",
        clicavel
          ? { class: "clicavel", tabindex: 0, title: "rastrear a partir desta conta", onclick: () => clicavel(l), onkeydown: (e) => e.key === "Enter" && clicavel(l) }
          : {},
        [
          m(".barra-rotulo", [m("strong", l.rotulo), l.sub ? m("small.mudo", ` ${l.sub}`) : null]),
          m(".barra-trilho", m(".barra-preench", { style: { width: `${(l.total_centavos / maior) * 100}%` } })),
          m(".barra-valor", [brl(l.total_centavos), m("small.mudo", ` · ${num(l.qtd)} tx`)]),
        ],
      ),
    ),
  );
}

function Cartao(titulo, filhos, classe = "") {
  return m("section.painel.cartao", { class: classe }, [m("h2", titulo), filhos]);
}

function rankingContas(titulo, linhas) {
  const itens = linhas.map((r) => ({
    rotulo: r.conta,
    sub: `${r.titular} (${r.tipo})`,
    total_centavos: r.total_centavos,
    qtd: r.qtd,
    conta: r.conta,
  }));
  return Cartao(titulo, itens.length ? Barras(itens, { clicavel: (l) => acoes.rastrearDe(l.conta) }) : m("p.mudo", "Sem dados."));
}

function colunasSemana(semanas) {
  const maior = Math.max(1, ...semanas.map((s) => s.total_centavos));
  return m(
    ".colunas",
    semanas.map((s) =>
      m(
        ".coluna",
        { title: `semana de ${dia(s.semana)}: ${brl(s.total_centavos)} em ${num(s.qtd)} transações` },
        [
          m(".coluna-valor", brlCurto(s.total_centavos)),
          m(".coluna-trilho", m(".coluna-preench", { style: { height: `${(s.total_centavos / maior) * 100}%` } })),
          m(".coluna-qtd", `${num(s.qtd)} tx`),
          m(".coluna-rotulo", dia(s.semana).slice(0, 5)),
        ],
      ),
    ),
  );
}

function resumo(r) {
  const itens = [
    ["Transações", num(r.qtd)],
    ["Volume total", brl(r.total_centavos)],
    ["Ticket médio", brl(r.media_centavos)],
    ["Período", r.primeira ? `${dia(r.primeira)} a ${dia(r.ultima)}` : "—"],
  ];
  return m(
    ".resumo",
    itens.map(([rotulo, valor]) => m(".resumo-item", [m(".resumo-rotulo", rotulo), m(".resumo-valor", valor)])),
  );
}

function pipeline(d) {
  const s = d.stats || {};
  return m("details.painel.pipeline-vg", [
    m("summary", "Pipeline executada"),
    m(
      "p.mudo",
      `${num(s.tempo_ms ?? 0)} ms · ${num(s.docs_examinados ?? 0)} docs examinados · ${num(s.chaves_examinadas ?? 0)} chaves de índice`,
    ),
    m("pre.codigo", `db.${d.colecao}.aggregate(${JSON.stringify(d.pipeline, null, 2)})`),
  ]);
}

function conteudo() {
  if (vg.erro) return m(".erro", { role: "alert" }, vg.erro);
  if (!vg.dados) return m("p.mudo.vg-aviso", "Carregando a visão geral…");
  const d = vg.dados;
  const r = d.rankings;
  if (!r.resumo || !r.resumo.qtd) return m("p.mudo.vg-aviso", "Não há transações na base. Rode o gerador (seed) para popular.");
  return [
    resumo(r.resumo),
    m(".grade-vg", [
      rankingContas("Mais movimentaram", r.mais_movimentaram),
      rankingContas("Mais enviaram", r.mais_enviaram),
      rankingContas("Mais receberam", r.mais_receberam),
      Cartao("Por canal", Barras(r.por_canal.map((c) => ({ rotulo: c.canal, total_centavos: c.total_centavos, qtd: c.qtd })))),
      Cartao("Por tipo de titular", Barras(r.por_tipo.map((c) => ({ rotulo: c.tipo, total_centavos: c.total_centavos, qtd: c.qtd })))),
      Cartao("Por país de destino", Barras(r.por_pais_destino.map((c) => ({ rotulo: c.pais, total_centavos: c.total_centavos, qtd: c.qtd })))),
      Cartao("Volume por semana", colunasSemana(r.por_semana), "larga"),
    ]),
    pipeline(d),
  ];
}

export const VisaoGeral = {
  oninit: carregar,
  view() {
    return m(".pagina.visao-geral", [
      m(".pagina-topo", [
        m("div", [m("h2.pagina-titulo", PAGINAS.visao_geral.titulo), m("p.pergunta", PAGINAS.visao_geral.pergunta)]),
        m("label.campo", [
          m("span", "Top"),
          m(
            "select",
            {
              value: vg.top,
              disabled: vg.carregando,
              onchange: (e) => {
                vg.top = Number(e.target.value);
                carregar();
              },
            },
            TOPS.map((t) => m("option", { value: t, selected: t === vg.top }, t)),
          ),
        ]),
        m("button.mini", { onclick: carregar, disabled: vg.carregando }, vg.carregando ? "carregando…" : "atualizar"),
      ]),
      conteudo(),
    ]);
  },
};
