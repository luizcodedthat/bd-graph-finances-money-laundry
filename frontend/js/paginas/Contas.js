// Página "Contas": busca, cadastro, alteração, transferência e estorno (escritas via API).

import { acoes, PAGINAS } from "../estado.js";
import { api } from "../api.js";
import { brl, data, dia } from "../formato.js";

const m = window.m;

const STATUS = [
  ["ativa", "ativa"],
  ["em_observacao", "em observação"],
  ["bloqueada", "bloqueada"],
];
const CANAIS = ["PIX", "TED", "BOLETO", "DINHEIRO"];

const st = {
  q: "",
  modo: "regex",
  sugestoes: [],
  comparacao: null, // resposta de /api/contas/explain-busca
  comparando: false,
  atual: null, // resposta de /api/contas/{id}
  carregando: false,
  ocupado: false, // há uma escrita em andamento
  transferindo: false, // a escrita em andamento é uma transferência
  msg: null, // {tipo: "ok" | "erro", texto}
  transferencia: null, // resultado da última transferência/estorno
  nota: "",
  nova: { titular: "", tipo: "PF", pais: "BR", saldo: "" },
  transf: { destino: "", valor: "", canal: "PIX" },
};

// Dinheiro em pt-BR ("1.234,56", "1500,5", "1.500", "12.5") -> centavos inteiros; NaN se inválido.
// Ponto seguido de exatamente 3 dígitos é separador de milhar; senão, é decimal.
function centavos(texto) {
  const t = String(texto).trim();
  let n;
  if (/^\d{1,3}(\.\d{3})*(,\d{1,2})?$/.test(t) || /^\d+(,\d{1,2})?$/.test(t)) n = t.replace(/\./g, "").replace(",", ".");
  else if (/^\d+\.\d{1,2}$/.test(t)) n = t;
  else return NaN;
  return Math.round(Number(n) * 100);
}

const avisar = (tipo, texto) => {
  st.msg = { tipo, texto };
};

// Executa uma escrita: bloqueia os botões, mostra erro ou sucesso e redesenha.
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

// Carrega a conta; devolve true se deu certo (em erro, a mensagem fica em st.msg).
async function abrir(id, { limparMsg = true } = {}) {
  let ok = false;
  st.carregando = true;
  if (limparMsg) st.msg = null;
  m.redraw();
  try {
    const d = await api.conta(id);
    if (!st.atual || st.atual.conta.id !== d.conta.id) st.transferencia = null;
    st.atual = d;
    st.transf.destino = "";
    st.nota = "";
    ok = true;
  } catch (e) {
    avisar("erro", e.message);
  } finally {
    st.carregando = false;
    m.redraw();
  }
  return ok;
}

// Recarrega a conta depois de uma escrita bem-sucedida e avisa o resultado de verdade.
async function recarregar(id, textoOk) {
  if (await abrir(id, { limparMsg: false })) avisar("ok", textoOk);
  else avisar("erro", `Feito no servidor, mas não consegui recarregar a conta (${st.msg.texto}). Abra a conta de novo.`);
}

let espera = null;
function sugerir(q, modo = st.modo) {
  clearTimeout(espera);
  espera = setTimeout(async () => {
    try {
      st.sugestoes = q.trim() ? await (modo === "texto" ? api.contasTexto(q) : api.contas(q)) : [];
    } catch (e) {
      st.sugestoes = [];
    }
    m.redraw();
  }, 180);
}

function abrirDaBusca() {
  const q = st.q.trim();
  if (!q) return;
  if (/^C-\d+$/i.test(q)) return abrir(q.toUpperCase());
  if (st.sugestoes.length) return abrir(st.sugestoes[0].id);
  avisar("erro", "Nenhuma conta encontrada. Digite um id (C-0042) ou parte do titular.");
}

async function comparar() {
  const q = st.q.trim();
  if (!q) return avisar("erro", "Digite um termo para comparar a busca.");
  st.comparando = true;
  st.msg = null;
  m.redraw();
  try {
    st.comparacao = await api.explainBusca(q);
  } catch (e) {
    avisar("erro", e.message);
  } finally {
    st.comparando = false;
    m.redraw();
  }
}

function criar() {
  const f = st.nova;
  const saldo = f.saldo.trim() ? centavos(f.saldo) : 0;
  if (!f.titular.trim()) return avisar("erro", "Informe o titular.");
  if (Number.isNaN(saldo) || saldo < 0) return avisar("erro", "Saldo inicial inválido.");
  return escrever(async () => {
    const c = await api.criarConta({
      titular: f.titular.trim(),
      tipo: f.tipo,
      pais: f.pais.trim().toUpperCase(),
      saldo_centavos: saldo,
    });
    st.nova = { titular: "", tipo: "PF", pais: "BR", saldo: "" };
    await recarregar(c.id, `Conta ${c.id} criada.`);
    acoes.atualizarSaude();
  });
}

function mudarStatus(status) {
  const c = st.atual.conta;
  return escrever(async () => {
    st.atual.conta = await api.alterarConta(c.id, { status });
    avisar("ok", `Status de ${c.id} alterado para ${rotuloStatus(status)}.`);
  });
}

function acrescentarNota() {
  const texto = st.nota.trim();
  if (!texto) return;
  return escrever(async () => {
    st.atual.conta = await api.alterarConta(st.atual.conta.id, { nota: texto });
    st.nota = "";
    avisar("ok", "Nota acrescentada.");
  });
}

function excluir() {
  const id = st.atual.conta.id;
  if (!confirm(`Excluir a conta ${id}? Não dá para desfazer.`)) return;
  return escrever(async () => {
    await api.excluirConta(id);
    st.atual = null;
    st.transferencia = null;
    avisar("ok", `Conta ${id} excluída.`);
    acoes.atualizarSaude();
  });
}

function transferir() {
  const origem = st.atual.conta.id;
  const f = st.transf;
  const valor = centavos(f.valor);
  if (!f.destino.trim()) return avisar("erro", "Informe a conta de destino.");
  if (Number.isNaN(valor) || valor <= 0) return avisar("erro", "Informe um valor maior que zero.");
  st.transferindo = true;
  return escrever(async () => {
    const r = await api.criarTransacao({
      origem,
      destino: f.destino.trim().toUpperCase(),
      valor_centavos: valor,
      canal: f.canal,
    });
    st.transferencia = { rotulo: "Transferência realizada", ...r };
    f.valor = "";
    await recarregar(origem, `Transferência de ${brl(valor)} realizada.`);
    acoes.atualizarSaude();
  }).finally(() => {
    st.transferindo = false;
    m.redraw();
  });
}

function estornar(t) {
  if (!confirm(`Estornar ${brl(t.valor_centavos)} de ${t.origem} para ${t.destino}?`)) return;
  return escrever(async () => {
    const r = await api.estornarTransacao(t.id);
    st.transferencia = { rotulo: "Estorno realizado", ...r };
    await recarregar(st.atual.conta.id, "Transação estornada.");
    acoes.atualizarSaude();
  });
}

const rotuloStatus = (s) => (STATUS.find(([v]) => v === s) || [s, s])[1];

// ---------------------------------------------------------------- visão

function Campo(rotulo, entrada) {
  return m("label.campo", [m("span", rotulo), entrada]);
}

function Busca() {
  return m("section.painel.cartao", [
    m("h2", "Buscar conta"),
    m(
      "form.linha-form",
      {
        onsubmit: (e) => {
          e.preventDefault();
          abrirDaBusca();
        },
      },
      [
        Campo(
          "Id ou titular",
          m("input.busca", {
            type: "text",
            list: "contas-sugeridas",
            placeholder: "C-0042 ou nome",
            autocomplete: "off",
            spellcheck: false,
            value: st.q,
            oninput: (e) => {
              st.q = e.target.value;
              sugerir(st.q);
            },
          }),
        ),
        Campo(
          "Modo",
          m(
            "select",
            {
              value: st.modo,
              onchange: (e) => {
                st.modo = e.target.value;
                sugerir(st.q);
              },
            },
            [m("option", { value: "regex", selected: st.modo === "regex" }, "regex"), m("option", { value: "texto", selected: st.modo === "texto" }, "texto ($text)")],
          ),
        ),
        m("button.ir[type=submit]", { disabled: st.carregando }, st.carregando ? "Abrindo…" : "Abrir"),
        m("button.mini[type=button]", { onclick: comparar, disabled: st.comparando }, st.comparando ? "comparando…" : "Comparar no explain()"),
        m("datalist#contas-sugeridas", st.sugestoes.map((s) => m("option", { value: s.id }, `${s.titular} (${s.tipo})`))),
      ],
    ),
    st.comparacao ? Comparacao(st.comparacao) : null,
  ]);
}

function Comparacao(c) {
  const linha = (nome, r) =>
    m("tr", [
      m("td", nome),
      m("td.estagio", r.estagio),
      m("td", r.indice || "—"),
      m("td.num", r.docs_examinados),
      m("td.num", r.retornados),
      m("td.num", `${r.tempo_ms} ms`),
    ]);
  return m(".explain", [
    m("table", [
      m("thead", m("tr", ["Busca", "Estágio", "Índice", "Docs examinados", "Retornados", "Tempo"].map((h) => m("th", h)))),
      m("tbody", [linha("regex", c.regex), linha("texto ($text)", c.texto)]),
    ]),
    m("p.mudo", "O regex sem âncora varre a coleção; o $text usa o índice de texto (palavras inteiras do titular)."),
  ]);
}

function Ficha(d) {
  const c = d.conta;
  const t = d.totais;
  const item = (rotulo, valor) => m(".ficha-item", [m(".resumo-rotulo", rotulo), m(".ficha-valor", valor)]);
  return m("section.painel.cartao", [
    m("h2", [`Conta ${c.id}`, m("span.mudo", ` · ${c.titular}`)]),
    m(".ficha", [
      item("Tipo", c.tipo),
      item("País", c.pais),
      item("Aberta em", dia(c.aberta_em)),
      item("Saldo", m("span.saldo", brl(c.saldo_centavos))),
      item("Enviado", `${brl(t.enviado_centavos)} · ${t.qtd_enviadas} tx`),
      item("Recebido", `${brl(t.recebido_centavos)} · ${t.qtd_recebidas} tx`),
    ]),
    m(".linha-form", [
      Campo(
        "Status",
        m(
          "select",
          { value: c.status, disabled: st.ocupado, onchange: (e) => mudarStatus(e.target.value) },
          STATUS.map(([v, r]) => m("option", { value: v, selected: v === c.status }, r)),
        ),
      ),
      m("button.mini", { onclick: () => acoes.rastrearDe(c.id) }, "Rastrear daqui"),
      m("button.mini.perigo", { onclick: excluir, disabled: st.ocupado }, "Excluir conta"),
    ]),
    Notas(c),
  ]);
}

function Notas(c) {
  return m(".notas", [
    m("h3", "Notas"),
    c.notas.length
      ? m(
          "ul.lista-notas",
          c.notas.map((n) => m("li", [n.texto, m("small.mudo", ` · ${data(n.em)}`)])),
        )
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

function Extrato(d) {
  const id = d.conta.id;
  const linhas = d.extrato.slice(0, 20);
  return m("section.painel.cartao", [
    m("h2", "Extrato (20 últimas)"),
    linhas.length
      ? m(".explain", [
          m("table.fluxo", [
            m("thead", m("tr", ["Data", "Origem", "Destino", "Valor", "Canal", ""].map((h) => m("th", h)))),
            m(
              "tbody",
              linhas.map((t) =>
                m("tr", [
                  m("td", dia(t.data)),
                  m("td", t.origem === id ? m("strong", t.origem) : t.origem),
                  m("td", t.destino === id ? m("strong", t.destino) : t.destino),
                  m("td.num", brl(t.valor_centavos)),
                  m("td", t.canal),
                  m("td", m("button.mini", { onclick: () => estornar(t), disabled: st.ocupado }, "Estornar")),
                ]),
              ),
            ),
          ]),
        ])
      : m("p.mudo", "Sem transações."),
  ]);
}

function Transferencia(d) {
  const f = st.transf;
  const r = st.transferencia;
  return m("section.painel.cartao", [
    m("h2", "Nova transferência"),
    m(
      "form.linha-form",
      {
        onsubmit: (e) => {
          e.preventDefault();
          transferir();
        },
      },
      [
        Campo("Origem", m("input.conta", { type: "text", value: d.conta.id, readonly: true })),
        Campo(
          "Destino",
          m("input.conta", {
            type: "text",
            list: "contas-sugeridas",
            placeholder: "C-0001",
            autocomplete: "off",
            spellcheck: false,
            value: f.destino,
            oninput: (e) => {
              f.destino = e.target.value;
              sugerir(f.destino, "regex");
            },
          }),
        ),
        Campo("Valor (R$)", m("input.largo", { type: "text", inputmode: "decimal", placeholder: "1.500,00", value: f.valor, oninput: (e) => (f.valor = e.target.value) })),
        Campo(
          "Canal",
          m(
            "select",
            { value: f.canal, onchange: (e) => (f.canal = e.target.value) },
            CANAIS.map((c) => m("option", { value: c, selected: c === f.canal }, c)),
          ),
        ),
        m("button.ir[type=submit]", { disabled: st.ocupado }, st.transferindo ? "Enviando…" : "Transferir"),
      ],
    ),
    r ? Resultado(r) : null,
  ]);
}

function Resultado(r) {
  return m(".resultado", [
    m("strong", r.rotulo),
    m("span", r.atomica ? " · atômica (transação multi-documento)" : " · não atômica (sem transação no servidor)"),
    m(
      "ul.lista-notas",
      Object.entries(r.saldos).map(([id, c]) => m("li", [m("code", id), ` saldo novo: ${brl(c)}`])),
    ),
  ]);
}

function NovaConta() {
  const f = st.nova;
  return m("section.painel.cartao", [
    m("h2", "Nova conta"),
    m(
      "form.linha-form",
      {
        onsubmit: (e) => {
          e.preventDefault();
          criar();
        },
      },
      [
        Campo("Titular", m("input.busca", { type: "text", value: f.titular, oninput: (e) => (f.titular = e.target.value) })),
        Campo(
          "Tipo",
          m(
            "select",
            { value: f.tipo, onchange: (e) => (f.tipo = e.target.value) },
            ["PF", "PJ"].map((t) => m("option", { value: t, selected: t === f.tipo }, t)),
          ),
        ),
        Campo("País", m("input.pais", { type: "text", maxlength: 2, value: f.pais, oninput: (e) => (f.pais = e.target.value) })),
        Campo("Saldo inicial (R$)", m("input.largo", { type: "text", inputmode: "decimal", placeholder: "0,00", value: f.saldo, oninput: (e) => (f.saldo = e.target.value) })),
        m("button.ir[type=submit]", { disabled: st.ocupado }, "Criar conta"),
      ],
    ),
  ]);
}

export const Contas = {
  oninit() {
    // o estado sobrevive à troca de aba: a conta pode ter mudado (ex.: "colocar em observação")
    st.msg = null;
    if (st.atual) abrir(st.atual.conta.id);
  },
  view() {
    return m(".pagina.contas", [
      m(".pagina-topo", m("div", [m("h2.pagina-titulo", PAGINAS.contas.titulo), m("p.pergunta", PAGINAS.contas.pergunta)])),
      st.msg ? m(st.msg.tipo === "erro" ? ".erro" : ".sucesso", { role: st.msg.tipo === "erro" ? "alert" : "status" }, st.msg.texto) : null,
      m(".grade-contas", [
        m(".coluna-contas", [Busca(), st.atual ? [Ficha(st.atual), Extrato(st.atual)] : m("p.mudo.vg-aviso", "Busque uma conta para ver os detalhes.")]),
        m(".coluna-contas", [NovaConta(), st.atual ? Transferencia(st.atual) : null]),
      ]),
    ]);
  },
};
