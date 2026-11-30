// Lista/tabela do resultado. Nas consultas de grupo, clicar num achado o destaca no grafo.

import { estado, acoes } from "../estado.js";
import { brl, brlCurto, data, dia, pct } from "../formato.js";

const m = window.m;
const LIMITE_LINHAS = 150;

function resumoGrupo(g) {
  if (g.tipo === "ciclo") {
    return {
      titulo: [...g.contas, g.contas[0]].join(" → "),
      linhas: [
        `${g.saltos} saltos em ${g.duracao_horas.toLocaleString("pt-BR")} h`,
        `${brl(g.valor_inicial)} → ${brl(g.valor_final)} (−${g.perda_pct.toLocaleString("pt-BR")}%)`,
      ],
    };
  }
  if (g.tipo === "fracionamento") {
    return {
      titulo: `${g.conta} · ${dia(g.dia)}`,
      linhas: [`${g.qtd} transações abaixo do limite`, `total ${brl(g.total_centavos)}`],
    };
  }
  return {
    titulo: `${g.conta} · ${dia(g.janela_inicio)}`,
    linhas: [
      `entrou ${brl(g.entrada_centavos)} · saiu ${brl(g.saida_centavos)} (${pct(g.razao)})`,
      `${g.qtd_origens} origens → ${g.qtd_destinos} destinos`,
    ],
  };
}

const ListaGrupos = {
  view({ attrs: { r } }) {
    return m(
      "ol.grupos",
      r.grupos.map((g) => {
        const s = resumoGrupo(g);
        return m(
          "li.grupo",
          {
            key: g.id,
            class: g.id === estado.grupoSel ? "selecionado" : "",
            onclick: () => acoes.selecionarGrupo(g.id),
          },
          [m(".titulo", s.titulo), ...s.linhas.map((l) => m(".linha", l))],
        );
      }),
    );
  },
};

const TabelaFluxo = {
  view({ attrs: { r } }) {
    const linhas = r.arestas.slice(0, LIMITE_LINHAS);
    return m(".tabela-rolagem", [
      m("table.fluxo", [
        m("thead", m("tr", ["Salto", "De → Para", "Valor", "Data", "Canal"].map((h) => m("th", h)))),
        m(
          "tbody",
          linhas.map((a) =>
            m("tr", { key: a.id }, [
              m("td.num", a.nivel + 1),
              m("td", `${a.origem} → ${a.destino}`),
              m("td.num", { title: brl(a.valor_centavos) }, brlCurto(a.valor_centavos)),
              m("td", { title: data(a.data) }, data(a.data).replace(/\/\d{4},?/, "").replace(" UTC", "")),
              m("td", a.canal),
            ]),
          ),
        ),
      ]),
      r.arestas.length > LIMITE_LINHAS
        ? m("p.mudo", `… e mais ${r.arestas.length - LIMITE_LINHAS} transações (use valor mínimo ou menos saltos)`)
        : null,
    ]);
  },
};

export const Detalhes = {
  view() {
    const r = estado.resultado;
    if (!r) return null;
    const grupo = r.grupos.length > 0;
    let corpo;
    if (grupo) corpo = m(ListaGrupos, { r });
    else if (["ciclos", "fracionamento", "pontes"].includes(r.consulta))
      corpo = m("p.vazio", "Nenhum achado com esses parâmetros.");
    else if (!r.arestas.length) corpo = m("p.vazio", "Nenhuma transação encontrada com esses parâmetros.");
    else corpo = m(TabelaFluxo, { r });
    return m("section.painel.detalhes", [
      m("h2", grupo ? `Achados (${r.grupos.length})` : "Detalhes"),
      corpo,
    ]);
  },
};
