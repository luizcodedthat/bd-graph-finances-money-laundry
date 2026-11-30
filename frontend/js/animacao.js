// Sequenciamento por nível: a cada passo o próximo nível de arestas é revelado.
//   aresta visível  <=> aresta.nivel <= passo
//   nó visível      <=> no.nivel     <= passo + 1   (o nó 0 já aparece antes do 1º salto)

import { vistaAtual } from "./estado.js";

const m = window.m;
const PASSO_MS = 600;
const DURACAO_MAX_MS = 7000; // muitos níveis (ex.: fracionamento) -> passos mais curtos
const FLUXO_MS = 650; // duração do efeito de fluxo/pulso (igual ao CSS)

export const animacao = {
  passo: -1,
  tocando: false,
  revelouEm: 0,
  _timer: null,

  // true enquanto o nível `passo` acabou de ser revelado (efeito de fluxo/pulso ativo)
  get revelando() {
    return this.passo >= 0 && performance.now() - this.revelouEm < FLUXO_MS;
  },

  get max() {
    const v = vistaAtual();
    return v ? v.max : -1;
  },

  get terminou() {
    return this.passo >= this.max;
  },

  duracaoPasso() {
    const niveis = this.max + 1;
    return Math.max(160, Math.min(PASSO_MS, DURACAO_MAX_MS / Math.max(1, niveis)));
  },

  preparar(tocarDepois) {
    this.parar();
    this.passo = -1;
    if (tocarDepois) this.tocar();
  },

  tocar() {
    if (this.max < 0) return;
    if (this.terminou) this.passo = -1;
    this.parar();
    this.tocando = true;
    const avancar = () => {
      this.passo += 1;
      this.revelouEm = performance.now();
      if (this.terminou) {
        this.tocando = false;
        this._timer = null;
        // redesenha depois do efeito de fluxo, para o último nível "assentar"
        setTimeout(() => m.redraw(), FLUXO_MS + 50);
      } else {
        this._timer = setTimeout(avancar, this.duracaoPasso());
      }
      m.redraw();
    };
    this._timer = setTimeout(avancar, this.passo < 0 ? 450 : this.duracaoPasso());
    m.redraw();
  },

  pausar() {
    this.parar();
    m.redraw();
  },

  reiniciar() {
    this.passo = -1;
    this.tocar();
  },

  // mostra tudo de uma vez
  pularParaFim() {
    this.parar();
    this.passo = this.max;
    m.redraw();
  },

  parar() {
    if (this._timer) clearTimeout(this._timer);
    this._timer = null;
    this.tocando = false;
  },
};
