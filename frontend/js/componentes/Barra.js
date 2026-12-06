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

const Marca = {
  view() {
    return m(".marca", [
      m(
        "svg.marca-icone",
        { viewBox: "0 0 32 32", "aria-hidden": "true" },
        [
          m("path", { d: "M8 9 L24 12 L14 25 Z", fill: "none", stroke: "currentColor", "stroke-width": 1.6, opacity: 0.55 }),
          m("circle", { cx: 8, cy: 9, r: 4.5, fill: "#4cc9f0" }),
          m("circle", { cx: 24, cy: 12, r: 4.5, fill: "#ff8a4c" }),
          m("circle", { cx: 14, cy: 25, r: 4.5, fill: "#7b6cf6" }),
        ],
      ),
      m("div", [
        m("h1", "Lavagem em grafos"),
        m("p.marca-sub", "Investigação de transferências com MongoDB"),
      ]),
    ]);
  },
};

function grupoAbas(rotulo, itens) {
  return m(".grupo-abas", { role: "group", "aria-label": rotulo }, [
    m("span.grupo-rotulo", rotulo),
    m(".abas-itens", itens),
  ]);
}

export const Barra = {
  view() {
    const def = CONSULTAS[estado.consulta];
    const valores = estado.params[estado.consulta];
    const emPagina = estado.pagina !== null;
    return m("header.barra", [
      m(".linha-topo", [m(Marca), m(Saude)]),
      m("nav.abas", [
        grupoAbas(
          "Investigar",
          Object.entries(CONSULTAS).map(([nome, c]) =>
            m(
              "button.aba",
              {
                class: !emPagina && nome === estado.consulta ? "ativa" : "",
                "aria-current": !emPagina && nome === estado.consulta ? "page" : null,
                onclick: () => acoes.trocarConsulta(nome),
              },
              c.titulo,
            ),
          ),
        ),
        grupoAbas(
          "Base de dados",
          Object.entries(PAGINAS).map(([nome, p]) =>
            m(
              "button.aba",
              {
                class: estado.pagina === nome ? "ativa" : "",
                "aria-current": estado.pagina === nome ? "page" : null,
                onclick: () => acoes.abrirPagina(nome),
              },
              p.titulo,
            ),
          ),
        ),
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
          m("h2.pergunta", def.pergunta),
          m(".campos", [
            ...def.campos.map((c) => campo(c, valores)),
            m(
              "button.ir[type=submit]",
              { disabled: estado.carregando },
              estado.carregando ? "Consultando…" : "Consultar",
            ),
          ]),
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
    if (!s) return m(".saude", [m("i.ponto"), "Conectando ao MongoDB…"]);
    if (!s.ok) {
      const texto = s.modo === "replica_set_nao_iniciado" ? "Replica set não iniciado" : "API ou MongoDB fora do ar";
      return m(".saude.ruim", { title: s.erro }, [m("i.ponto"), texto]);
    }
    const semTransacao = s.transacoes_atomicas === false;
    return m(".saude.ok", { title: `banco ${s.banco} · ${s.modo === "standalone" ? "sem replica set" : "replica set"}` }, [
      m("i.ponto"),
      m("span", [m("b", s.contas.toLocaleString("pt-BR")), " contas"]),
      m("span", [m("b", s.transacoes.toLocaleString("pt-BR")), " transações"]),
      semTransacao
        ? m(
            "span.saude-aviso",
            { title: "MongoDB sem replica set: transferência e estorno não são atômicos. Veja o README." },
            "sem transações",
          )
        : null,
    ]);
  },
};
