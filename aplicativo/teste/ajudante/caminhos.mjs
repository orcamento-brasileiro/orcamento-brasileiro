// Os caminhos comparados, todos com a mesma entrada (a frase) e a mesma saída: {faz: "abrir" | "opcoes" | "nao", tema, temas, onde, ano}. Quem mede é medir.mjs.
import { readFileSync } from "node:fs";
import { assuntos, entender, pedacos } from "../../src/entende.js";
import { COMUNS } from "../../src/sabe.js";

export const CIDADES = JSON.parse(readFileSync(new URL("../../src/cidades.json", import.meta.url), "utf8"));
export const MINHA = { nome: "Uberlândia", uf: "MG", ibge: 3170206, caminho: "/cidades/mg/uberlandia" };
/** Com o modelo nosso, ou com `notas`, outra conta que dá [[tema, chance]] para a frase. */
export const comLista = (modelo, politicos, extra = {}) => (frase) => entender(frase, { cidades: CIDADES, c: MINHA, modelo, comuns: COMUNS, politicos, ...extra });
/** A busca melhorada, sem nada treinado: o exemplo com mais palavras raras em comum (a conta é a das buscas comuns, TF-IDF), com o lugar tirado da frase. */
export function vizinho(exemplos, calor = 14) {
  const linhas = exemplos.map(([t, f]) => [t, pedacos(f.replace(/\{([CEP])\}/g, (_, k) => `{${k.toLowerCase()}}`))]), em = new Map(), onde = new Map();
  for (const [, p] of linhas) for (const [k] of p) em.set(k, (em.get(k) ?? 0) + 1);
  const raro = (k) => Math.log(1 + linhas.length / em.get(k));
  const pesar = (p) => { const l = p.filter(([k]) => em.has(k)).map(([k, v]) => [k, v * raro(k)]), n = Math.hypot(...l.map(([, v]) => v)) || 1; return l.map(([k, v]) => [k, v / n]); };
  linhas.forEach(([t, p], i) => { for (const [k, v] of pesar(p)) { if (!onde.has(k)) onde.set(k, []); onde.get(k).push([i, v]); } });
  const temas = [...new Set(linhas.map(([t]) => t))];
  return (texto, _, pode) => {
    const s = new Float64Array(linhas.length), melhor = new Map(temas.map((t) => [t, 0]));
    for (const [k, v] of pesar(pedacos(texto))) for (const [i, w] of onde.get(k)) s[i] += v * w;
    linhas.forEach(([t], i) => { if (s[i] > melhor.get(t)) melhor.set(t, s[i]); });
    const e = temas.map((t) => [t, (Math.exp(calor * melhor.get(t)) - 1) * pode(t) + 1e-9]), soma = e.reduce((a, [, v]) => a + v, 0);
    return e.map(([t, v]) => [t, v / soma]).sort((a, b) => b[1] - a[1]);
  };
}
export const nossas = (modelo) => (texto, _, pode) => assuntos(texto, modelo, pode);
/** Duas contas juntas: a média das chances. */
export const juntas = (a, b, peso = 0.5) => (texto, m, pode) => { const k = new Map(b(texto, m, pode)); return a(texto, m, pode).map(([t, v]) => [t, peso * v + (1 - peso) * (k.get(t) ?? 0)]).sort((x, y) => y[1] - x[1]); };
