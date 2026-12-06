// Grafo em SVG renderizado pelo Mithril. O d3-force só CALCULA posições (não toca no DOM).
// A cada tick da simulação agendamos UM m.redraw via requestAnimationFrame.

import { CONSULTAS, EXEMPLOS, estado, acoes, vistaAtual } from "../estado.js";
import { animacao } from "../animacao.js";
import { brl, data } from "../formato.js";

const m = window.m;
const d3 = window.d3;

export const CORES_NIVEL = ["#4cc9f0", "#4895ef", "#7b6cf6", "#b15cf0", "#f05ca8", "#ff7a59", "#ffc145"];
export const corNivel = (n) => CORES_NIVEL[Math.min(Math.max(n, 0), CORES_NIVEL.length - 1)];

// Grafo ainda sem consulta: explica o que vai aparecer e oferece um exemplo pronto.
const GrafoVazio = {
  view() {
    const def = CONSULTAS[estado.consulta];
    const ex = EXEMPLOS[estado.consulta];
    return m(".grafo-vazio", m(".vazio-cartao", [
      m("h2", "Nenhuma consulta ainda"),
      m("p", [
        "Preencha os campos acima e clique em ", m("b", "Consultar"), ". O resultado de ",
        m("b", def.titulo), " aparece aqui como um grafo, revelado salto a salto.",
      ]),
      ex ? m("button.secundario", { onclick: () => acoes.verExemplo(), disabled: estado.carregando }, "Ver um exemplo") : null,
      ex ? m("p.vazio-dica", ex.descricao) : null,
    ]));
  },
};

const raio = (valor, maxValor) => 7 + 13 * Math.sqrt(valor / Math.max(1, maxValor));
const espessura = (centavos) => Math.max(1, Math.min(7, 0.6 * Math.log10(Math.max(100, centavos / 100)) - 0.2));

export function Grafo() {
  let resultadoAtual = null;
  let sim = null;
  let nos = [];
  let links = [];
  let quadro = null;
  let vb = { x: -400, y: -250, w: 800, h: 500 };
  let grande = false;

  function agendarRedraw() {
    if (quadro) return;
    quadro = requestAnimationFrame(() => {
      quadro = null;
      ajustarViewBox(0.35);
      m.redraw();
    });
  }

  function ajustarViewBox(suavizar) {
    if (!nos.length) return;
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const n of nos) {
      x0 = Math.min(x0, n.x - n.r);
      y0 = Math.min(y0, n.y - n.r);
      x1 = Math.max(x1, n.x + n.r);
      y1 = Math.max(y1, n.y + n.r + 18);
    }
    const pad = 40;
    let w = Math.max(320, x1 - x0 + 2 * pad);
    let h = Math.max(220, y1 - y0 + 2 * pad);
    const alvo = { x: (x0 + x1) / 2 - w / 2, y: (y0 + y1) / 2 - h / 2, w, h };
    for (const k of ["x", "y", "w", "h"]) vb[k] += (alvo[k] - vb[k]) * suavizar;
  }

  function construir(r) {
    if (sim) sim.stop();
    resultadoAtual = r;
    const fluxo = r.consulta === "rastrear" || r.consulta === "origem";
    const sentido = r.consulta === "origem" ? -1 : 1;
    // tela em pé (celular): o fluxo desce de cima para baixo, para caber na largura
    const vertical = fluxo && window.matchMedia("(max-aspect-ratio: 1/1)").matches;
    const passoNivel = vertical ? 120 : 150;

    // valor movimentado por nó -> tamanho
    const movimentado = new Map();
    for (const a of r.arestas) {
      movimentado.set(a.origem, (movimentado.get(a.origem) || 0) + a.valor_centavos);
      movimentado.set(a.destino, (movimentado.get(a.destino) || 0) + a.valor_centavos);
    }
    const maxMov = Math.max(1, ...movimentado.values());
    grande = r.nos.length > 250;

    nos = r.nos.map((n, i) => {
      const nivel = n.nivel ?? 0;
      const espalha = ((i * 37) % 200) - 100;
      let x, y;
      if (vertical) [x, y] = [espalha, sentido * nivel * passoNivel];
      else if (fluxo) [x, y] = [sentido * nivel * passoNivel, espalha];
      else [x, y] = [Math.cos(i) * 120, Math.sin(i) * 120 + espalha];
      return { ...n, r: raio(movimentado.get(n.id) || 0, maxMov), x, y };
    });
    const porId = new Map(nos.map((n) => [n.id, n]));

    // arestas paralelas (A->B várias vezes, ou A->B e B->A) viram curvas afastadas
    const pares = new Map();
    for (const a of r.arestas) {
      const k = a.origem + "|" + a.destino;
      if (!pares.has(k)) pares.set(k, []);
      pares.get(k).push(a);
    }
    links = r.arestas
      .filter((a) => porId.has(a.origem) && porId.has(a.destino))
      .map((a) => {
        const lista = pares.get(a.origem + "|" + a.destino);
        const idx = lista.indexOf(a);
        const temVolta = pares.has(a.destino + "|" + a.origem);
        const off = (idx - (lista.length - 1) / 2) * 16 + (temVolta ? 14 : 0);
        return { ...a, source: a.origem, target: a.destino, off };
      });

    const n = nos.length;
    sim = d3
      .forceSimulation(nos)
      .force("link", d3.forceLink(links).id((d) => d.id).distance(fluxo ? 110 : 90).strength(0.5))
      .force("carga", d3.forceManyBody().strength(n > 150 ? -90 : -260))
      .force("centro", d3.forceCenter(0, 0))
      .force("colisao", d3.forceCollide().radius((d) => d.r + 6))
      .alphaDecay(n > 150 ? 0.05 : 0.03)
      .on("tick", agendarRedraw)
      .on("end", () => {
        ajustarViewBox(1);
        m.redraw();
      });
    if (vertical) {
      sim.force("nivel", d3.forceY((d) => sentido * (d.nivel ?? 0) * passoNivel).strength(0.3));
      sim.force("x", d3.forceX(0).strength(0.05));
    } else if (fluxo) {
      // dinheiro "andando" da esquerda para a direita (ou ao contrário, na origem)
      sim.force("nivel", d3.forceX((d) => sentido * (d.nivel ?? 0) * passoNivel).strength(0.25));
    } else {
      // achados desconexos (vários ciclos, várias pontes) ficam próximos, sem se espalhar
      sim.force("x", d3.forceX(0).strength(0.07)).force("y", d3.forceY(0).strength(0.07));
    }
    vb = { x: -400, y: -250, w: 800, h: 500 };
    ajustarViewBox(1);
  }

  function caminho(l) {
    const s = l.source;
    const t = l.target;
    const dx = t.x - s.x;
    const dy = t.y - s.y;
    const dist = Math.hypot(dx, dy) || 1;
    const cx = (s.x + t.x) / 2 + (-dy / dist) * l.off;
    const cy = (s.y + t.y) / 2 + (dx / dist) * l.off;
    // termina na borda do nó destino, para a seta aparecer
    const ux = t.x - cx;
    const uy = t.y - cy;
    const ud = Math.hypot(ux, uy) || 1;
    const ex = t.x - (ux / ud) * (t.r + 4);
    const ey = t.y - (uy / ud) * (t.r + 4);
    return `M${s.x.toFixed(1)},${s.y.toFixed(1)} Q${cx.toFixed(1)},${cy.toFixed(1)} ${ex.toFixed(1)},${ey.toFixed(1)}`;
  }

  function mostrarTooltip(e, linhas) {
    const caixa = e.currentTarget.ownerSVGElement.parentNode.getBoundingClientRect();
    estado.tooltip = { x: e.clientX - caixa.left + 14, y: e.clientY - caixa.top + 14, linhas };
  }
  function esconderTooltip() {
    estado.tooltip = null;
  }

  return {
    onremove() {
      if (sim) sim.stop();
      if (quadro) cancelAnimationFrame(quadro);
    },

    view() {
      const r = estado.resultado;
      if (!r) return m(GrafoVazio);
      if (r !== resultadoAtual) construir(r);
      if (!r.nos.length) {
        return m(".grafo-vazio", m(".vazio-cartao", [
          m("h2", "Nenhum achado com esses parâmetros"),
          m("p", "Tente diminuir os valores mínimos, aumentar os saltos ou ampliar a janela de tempo."),
        ]));
      }

      const v = vistaAtual();
      const passo = animacao.passo;
      const revelando = animacao.revelando;
      const rotular = nos.length <= 70;
      const comHover = links.length <= 900;

      const arestas = links.map((l) => {
        const nivel = v.nivelAresta.get(l.id);
        const doGrupo = nivel !== undefined;
        const classes = ["aresta"];
        if (v.alerta) classes.push("alerta");
        if (!doGrupo) classes.push("apagado");
        else if (nivel > passo) classes.push("oculto");
        else if (nivel === passo && revelando) classes.push("fluindo");
        const d = caminho(l);
        const linhas = [
          `${l.origem} → ${l.destino}`,
          brl(l.valor_centavos),
          `${data(l.data)} · ${l.canal}`,
          l.nivel !== undefined ? `salto ${l.nivel + 1}` : "",
        ];
        return m("g", { key: l.id }, [
          m("path", {
            class: classes.join(" "),
            d,
            pathLength: 100,
            "stroke-width": espessura(l.valor_centavos),
            "marker-end": `url(#seta-${v.alerta ? "alerta" : "normal"})`,
          }),
          comHover
            ? m("path.alvo", {
                d,
                onmouseenter: (e) => mostrarTooltip(e, linhas),
                onmousemove: (e) => mostrarTooltip(e, linhas),
                onmouseleave: esconderTooltip,
              })
            : null,
        ]);
      });

      const vertices = nos.map((n) => {
        const nivel = v.nivelNo.get(n.id);
        const doGrupo = nivel !== undefined;
        const classes = ["no"];
        if (!doGrupo) classes.push("apagado");
        else if (nivel > passo + 1) classes.push("oculto");
        else if (revelando && nivel === passo + 1) classes.push("pulsa");
        if (n.id === v.inicio) classes.push("inicio");
        const cor = corNivel(doGrupo ? nivel : n.nivel ?? 0);
        const forma =
          n.tipo === "PJ"
            ? m("rect.forma", { x: -n.r, y: -n.r, width: 2 * n.r, height: 2 * n.r, rx: 3, fill: cor })
            : m("circle.forma", { r: n.r, fill: cor });
        const linhas = [`${n.id} · ${n.tipo} · ${n.pais}`, n.titular, "duplo clique: rastrear daqui"];
        return m(
          "g",
          {
            key: n.id,
            class: classes.join(" "),
            transform: `translate(${n.x.toFixed(1)},${n.y.toFixed(1)})`,
            onmouseenter: (e) => mostrarTooltip(e, linhas),
            onmouseleave: esconderTooltip,
            ondblclick: () => acoes.rastrearDe(n.id),
          },
          [
            m("circle.halo", { r: n.r + 4 }),
            forma,
            rotular || n.id === v.inicio || (v.grupo && doGrupo)
              ? m("text", { y: n.r + 15 }, n.id)
              : null,
          ],
        );
      });

      return m(
        "svg.grafo",
        {
          viewBox: `${vb.x} ${vb.y} ${vb.w} ${vb.h}`,
          preserveAspectRatio: "xMidYMid meet",
          class: grande ? "grande" : "",
          // no celular não há "mouseleave": tocar no fundo fecha o tooltip
          onclick: (e) => {
            if (e.target === e.currentTarget) esconderTooltip();
          },
        },
        [
          m("defs", [
            ["normal", "alerta"].map((t) =>
              m(
                "marker",
                {
                  id: `seta-${t}`,
                  viewBox: "0 -5 10 10",
                  refX: 9,
                  refY: 0,
                  markerWidth: 10,
                  markerHeight: 10,
                  orient: "auto",
                  markerUnits: "userSpaceOnUse",
                },
                m("path", { d: "M0,-5L10,0L0,5", class: `seta seta-${t}` }),
              ),
            ),
          ]),
          m("g.arestas", arestas),
          m("g.nos", vertices),
        ],
      );
    },
  };
}
