// Botões das consultas + parâmetros da consulta escolhida.

import { CONSULTAS, PAGINAS, estado, acoes } from "../estado.js";

const m = window.m;

let espera = null;
function sugerir(q) {
  clearTimeout(espera);
  espera = setTimeout(() => acoes.buscarContas(q), 180);
}

function campo(c, valores) {
  const valor = valores[c.k];
  const comum = {
    id: `campo-${c.k}`,
    value: valor,
    oninput: (e) => {
      acoes.alterarParam(c.k, e.target.value);
      if (c.tipo === "conta") sugerir(e.target.value);
    },
  };
  let entrada;
  if (c.tipo === "conta") {
    entrada = m("input.conta", {
      ...comum,
      type: "text",
      list: "lista-contas",
      placeholder: c.obrigatorio ? "C-0042" : "todas",
      autocomplete: "off",
      spellcheck: false,
      onfocus: (e) => sugerir(e.target.value),
    });
  } else if (c.tipo === "data") {
    entrada = m("input", { ...comum, type: "date" });
  } else {
    entrada = m("input", {
      ...comum,
      type: "number",
      min: c.min ?? 0,
      max: c.max,
      step: c.passo ?? (c.tipo === "reais" ? 100 : 1),
      class: c.tipo === "reais" ? "largo" : "",
    });
  }
  return m("label.campo", { for: comum.id }, [m("span", c.rotulo), entrada]);
}

export const Barra = {
  view() {
    const def = CONSULTAS[estado.consulta];
    const valores = estado.params[estado.consulta];
    const emPagina = estado.pagina !== null;
    return m("header.barra", [
      m(".linha-topo", [
        m("h1", ["Lavagem ", m("span.em", "em grafos"), m("small", " · MongoDB $graphLookup")]),
        m("nav.abas", [
          Object.entries(CONSULTAS).map(([nome, c]) =>
            m(
              "button.aba",
              {
                class: !emPagina && nome === estado.consulta ? "ativa" : "",
                onclick: () => acoes.trocarConsulta(nome),
              },
              c.titulo,
            ),
          ),
          m("span.separador", { "aria-hidden": "true" }),
          Object.entries(PAGINAS).map(([nome, p]) =>
            m(
              "button.aba",
              { class: estado.pagina === nome ? "ativa" : "", onclick: () => acoes.abrirPagina(nome) },
              p.titulo,
            ),
          ),
        ]),
        m(Saude),
      ]),
      emPagina ? null : m(
        "form.parametros",
        {
          onsubmit: (e) => {
            e.preventDefault();
            acoes.executar();
          },
        },
        [
          m("p.pergunta", def.pergunta),
          ...def.campos.map((c) => campo(c, valores)),
          m(
            "button.ir[type=submit]",
            { disabled: estado.carregando },
            estado.carregando ? "Consultando…" : "Ir",
          ),
          m(
            "datalist#lista-contas",
            estado.sugestoes.map((s) => m("option", { value: s.id }, `${s.titular} (${s.tipo})`)),
          ),
        ],
      ),
      !emPagina && estado.erro ? m(".erro", { role: "alert" }, estado.erro) : null,
    ]);
  },
};

const Saude = {
  view() {
    const s = estado.saude;
    if (!s) return m(".saude", "conectando…");
    if (!s.ok) return m(".saude.ruim", { title: s.erro }, "● API/MongoDB indisponível");
    return m(
      ".saude.ok",
      { title: `banco ${s.banco}` },
      `● ${s.contas.toLocaleString("pt-BR")} contas · ${s.transacoes.toLocaleString("pt-BR")} transações`,
    );
  },
};
