// Chamadas à API (fetch). Toda consulta passa pelo banco; nada de dado fixo no front.

function montarUrl(caminho, params) {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params || {})) {
    if (v === null || v === undefined || v === "") continue;
    qs.set(k, v);
  }
  const s = qs.toString();
  return s ? `${caminho}?${s}` : caminho;
}

function mensagemDeErro(status, corpo) {
  const detalhe = corpo && corpo.detail;
  if (Array.isArray(detalhe)) {
    // 422 do FastAPI: lista de erros de validação
    return detalhe
      .map((e) => {
        const campo = (e.loc || []).filter((x) => x !== "query").join(".");
        const msg = (e.msg || "").replace(/^Value error, /, "");
        return campo ? `${campo}: ${msg}` : msg;
      })
      .join(" · ");
  }
  if (typeof detalhe === "string") return detalhe;
  return `Erro HTTP ${status}`;
}

async function get(caminho, params) {
  let resp;
  try {
    resp = await fetch(montarUrl(caminho, params));
  } catch (e) {
    throw new Error("Não foi possível falar com a API. O uvicorn está rodando?");
  }
  let corpo = null;
  try {
    corpo = await resp.json();
  } catch (e) {
    /* corpo vazio ou não-JSON */
  }
  if (!resp.ok) throw new Error(mensagemDeErro(resp.status, corpo));
  return corpo;
}

export const api = {
  saude: () => get("/api/saude"),
  contas: (q, limite = 12) => get("/api/contas", { q, limite }),
  consultar: (nome, params) => get(`/api/${nome}`, params),
  visaoGeral: (top = 10) => get("/api/visao-geral", { top }),
  explain: (nome, params) => get("/api/explain", { consulta: nome, ...params }),
};
