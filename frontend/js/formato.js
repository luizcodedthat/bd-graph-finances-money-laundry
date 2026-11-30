// Formatação para exibição (pt-BR).

const moeda = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const moedaCurta = new Intl.NumberFormat("pt-BR", {
  style: "currency",
  currency: "BRL",
  notation: "compact",
  maximumFractionDigits: 1,
});
const numero = new Intl.NumberFormat("pt-BR");
const dataHora = new Intl.DateTimeFormat("pt-BR", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "UTC",
});

// "R$ 12.500,00" (o Intl usa espaço não separável; trocamos por espaço comum)
export const brl = (centavos) => moeda.format(centavos / 100).replace(/ /g, " ");
export const brlCurto = (centavos) => moedaCurta.format(centavos / 100).replace(/ /g, " ");
export const num = (n) => numero.format(n);
export const data = (iso) => dataHora.format(new Date(iso)) + " UTC";
export const dia = (iso) => iso.slice(8, 10) + "/" + iso.slice(5, 7) + "/" + iso.slice(0, 4);
export const pct = (x, casas = 1) =>
  (x * 100).toLocaleString("pt-BR", { maximumFractionDigits: casas }) + "%";
