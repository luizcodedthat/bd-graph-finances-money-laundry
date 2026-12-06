// Lista/tabela do resultado. Nas consultas de grupo, clicar num achado o destaca no grafo.

import { estado, acoes } from "../estado.js";
import { api } from "../api.js";
import { selecionarCaso } from "../paginas/Casos.js";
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

// Limites da API (backend/app/crud/casos.py e contas.py).
const LIMITE = { casoContas: 50, casoTransacoes: 500, loteContas: 100 };

const PADRAO_DA_CONSULTA = {
  rastrear: "camadas",
  origem: "origem",
  ciclos: "ciclo",
  fracionamento: "fracionamento",
  pontes: "ponte",
};

// Escopo das ações de caso: o grupo selecionado, se houver; senão o resultado inteiro.
function escopo(r) {
  const g = r.grupos.find((x) => x.id === estado.grupoSel) || null;
  const fonte = g || r;
  return { grupo: g, contas: fonte.nos.map((n) => n.id), transacoes: fonte.arestas.map((a) => a.id) };
}

function tituloSugerido(r, grupo) {
  if (grupo && grupo.tipo === "ciclo") return `Ciclo ${[...grupo.contas, grupo.contas[0]].join(" → ")}`;
  const nome = r.consulta[0].toUpperCase() + r.consulta.slice(1);
  const conta = (grupo && grupo.conta) || (r.parametros && r.parametros.conta);
  return conta ? `${nome} ${conta}` : nome;
}

// Um aviso por ação ("caso" e "obs"), cada um ligado ao resultado em que foi feito: {tipo, texto, r, casoId?}
const ac = { ocupado: false, caso: null, obs: null };

async function agir(r, slot, acao) {
  if (ac.ocupado) return;
  ac.ocupado = true;
  ac[slot] = null;
  m.redraw();
  try {
    ac[slot] = { ...(await acao()), r };
  } catch (e) {
    ac[slot] = { tipo: "erro", texto: e.message, r };
  } finally {
    ac.ocupado = false;
    m.redraw();
  }
}

// Texto do problema quando o escopo passa do limite da API (ou null se cabe).
function excedeu(r, limiteContas, limiteTransacoes) {
  const { contas, transacoes } = escopo(r);
  const dica = "Selecione um achado ou reduza os saltos.";
  if (contas.length > limiteContas)
    return `Resultado grande demais: ${contas.length} contas (limite ${limiteContas}). ${dica}`;
  if (limiteTransacoes && transacoes.length > limiteTransacoes)
    return `Resultado grande demais: ${transacoes.length} transações (limite ${limiteTransacoes}). ${dica}`;
  return null;
}

function salvarCaso(r) {
  const problema = excedeu(r, LIMITE.casoContas, LIMITE.casoTransacoes);
  if (problema) {
    ac.caso = { tipo: "erro", texto: problema, r };
    m.redraw();
    return;
  }
  const { grupo, contas, transacoes } = escopo(r);
  const titulo = window.prompt("Título do caso:", tituloSugerido(r, grupo));
  if (titulo === null) return;
  if (!titulo.trim()) {
    ac.caso = { tipo: "erro", texto: "Informe o título do caso.", r };
    return;
  }
  return agir(r, "caso", async () => {
    const c = await api.criarCaso({
      titulo: titulo.trim(),
      padrao: PADRAO_DA_CONSULTA[r.consulta] || "outro",
      contas,
      transacoes,
      parametros: r.parametros,
    });
    return { tipo: "ok", texto: "Caso salvo.", casoId: c.id };
  });
}

function observar(r) {
  const problema = excedeu(r, LIMITE.loteContas, 0);
  if (problema) {
    ac.obs = { tipo: "erro", texto: problema, r };
    m.redraw();
    return;
  }
  const { contas } = escopo(r);
  return agir(r, "obs", async () => {
    const res = await api.alterarContasEmLote(contas, "em_observacao");
    return { tipo: "ok", texto: `${res.alteradas} contas alteradas para em observação (${res.encontradas} encontradas).` };
  });
}

const AcoesCaso = {
  view({ attrs: { r } }) {
    const vazio = escopo(r).contas.length === 0;
    return m(".acoes-caso", [
      m(".linha-form", [
        m("button.mini", { onclick: () => salvarCaso(r), disabled: ac.ocupado || vazio }, "Salvar como caso"),
        m("button.mini", { onclick: () => observar(r), disabled: ac.ocupado || vazio }, "Colocar contas em observação"),
      ]),
      ...["caso", "obs"].map((slot) => aviso(ac[slot] && ac[slot].r === r ? ac[slot] : null)),
    ]);
  },
};

function aviso(msg) {
  return msg
    ? m(msg.tipo === "erro" ? ".erro" : ".sucesso", { role: msg.tipo === "erro" ? "alert" : "status" }, [
        msg.texto,
        msg.casoId
          ? [
              " ",
              m(
                "a.link-caso[href=#]",
                {
                  onclick: (e) => {
                    e.preventDefault();
                    acoes.abrirPagina("casos");
                    selecionarCaso(msg.casoId);
                  },
                },
                "abrir caso",
              ),
            ]
          : null,
          ])
    : null;
}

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
      m(AcoesCaso, { r }),
      corpo,
    ]);
  },
};
