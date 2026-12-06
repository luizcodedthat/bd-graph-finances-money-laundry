// Monta a aplicação. O estado global e as ações ficam em estado.js.

import { CONSULTAS, estado, acoes, vistaAtual } from "./estado.js";
import { animacao } from "./animacao.js";
import { Barra } from "./componentes/Barra.js";
import { Grafo, CORES_NIVEL } from "./componentes/Grafo.js";
import { PainelPipeline } from "./componentes/PainelPipeline.js";
import { Detalhes } from "./componentes/Detalhes.js";
import { VisaoGeral } from "./paginas/VisaoGeral.js";
import { Contas } from "./paginas/Contas.js";
import { Casos } from "./paginas/Casos.js";

const m = window.m;

// Página aberta (estado.pagina) -> componente. Páginas novas acrescentam uma linha aqui.
const PAGINA_COMPONENTE = {
  visao_geral: VisaoGeral,
  contas: Contas,
  casos: Casos,
};

const Controles = {
  view() {
    const v = vistaAtual();
    if (!v || v.max < 0) return null;
    const passo = Math.max(0, animacao.passo + 1);
    return m(".controles", [
      animacao.tocando
        ? m("button", { onclick: () => animacao.pausar(), title: "pausar" }, "⏸ Pausar")
        : m("button", { onclick: () => animacao.tocar(), title: "reproduzir" }, "▶ Reproduzir"),
      m("button", { onclick: () => animacao.reiniciar(), title: "reiniciar" }, "↺ Reiniciar"),
      m("button", { onclick: () => animacao.pularParaFim(), title: "mostrar tudo" }, "⏭ Tudo"),
      m("span.passo", `salto ${passo} de ${v.max + 1}`),
    ]);
  },
};

const Legenda = {
  view() {
    const r = estado.resultado;
    if (!r || !r.nos.length) return null;
    const v = vistaAtual();
    const niveis = Math.min(CORES_NIVEL.length, Math.max(1, v.max + 2));
    return m(".legenda", [
      m("span", [m("i.forma-pf"), "PF"]),
      m("span", [m("i.forma-pj"), "PJ"]),
      m("span", [m("i.forma-inicio"), "início"]),
      m(
        "span.cores",
        { title: "cor = salto em que a conta aparece" },
        CORES_NIVEL.slice(0, niveis).map((c, i) => m("i.cor", { style: { background: c } }, i)),
      ),
    ]);
  },
};

// Texto curto sobre a estratégia de lavagem que a consulta atual procura.
const Sobre = {
  view() {
    const s = CONSULTAS[estado.consulta].sobre;
    if (!s) return null;
    const alternar = () => (estado.sobreAberto = !estado.sobreAberto);
    if (!estado.sobreAberto) {
      return m("button.sobre-botao", { onclick: alternar, title: "sobre o padrão" }, `ⓘ ${s.padrao}`);
    }
    return m("aside.sobre", [
      m(".sobre-topo", [
        m("span.rotulo", "Estratégia"),
        m("button.fechar", { onclick: alternar, title: "recolher", "aria-label": "recolher" }, "×"),
      ]),
      m("h3", s.padrao),
      m("p", s.texto),
      m("p.sinal", [m("strong", "Sinal procurado: "), s.sinal]),
    ]);
  },
};

const Tooltip = {
  view() {
    const t = estado.tooltip;
    if (!t) return null;
    return m(
      ".tooltip",
      { style: { left: `${t.x}px`, top: `${t.y}px` } },
      t.linhas.filter(Boolean).map((l, i) => m(i === 0 ? "strong" : "div", l)),
    );
  },
};

const App = {
  oninit: () => acoes.iniciar(),
  view() {
    return m(".app", [
      m(Barra),
      estado.pagina
        ? m("main.corpo.corpo-pagina", m(PAGINA_COMPONENTE[estado.pagina]))
        : m("main.corpo", [
            m("section.area-grafo", { onmouseleave: () => (estado.tooltip = null) }, [
              m(Grafo),
              m(Controles),
              m(Legenda),
              m(Sobre),
              m(Tooltip),
              estado.carregando ? m(".carregando", m(".spinner"), "consultando o MongoDB…") : null,
            ]),
            m("aside.lateral", [m(PainelPipeline), m(Detalhes)]),
          ]),
    ]);
  },
};

m.mount(document.getElementById("app"), App);
