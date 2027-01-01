// Faz o modelo do ajudante (src/ajudante.json) com as frases de exemplo de scripts/ajudante/exemplos.tsv: uma tabela de pesos, sem nada baixado e sem placa de vídeo, em menos de um minuto.
// As frases de teste (teste/ajudante) nunca entram aqui.   node scripts/ajudante.mjs [voltas]
import { readFileSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { pedacos } from "../src/entende.js";
import { simples } from "../src/texto.js";

const AQUI = new URL("./ajudante/", import.meta.url);
/** Sorteio com semente: o mesmo arquivo de exemplos dá sempre o mesmo modelo. */
const sorteio = (s) => () => { s = (s + 0x6d2b79f5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
/** A mesma frase com um ou dois erros de dedo: letra que falta, dobra, troca de lugar. */
function comErro(t, r) {
  const p = t.split(" ");
  for (let n = 1 + (r() < 0.3); n > 0; n--) { const i = Math.floor(r() * p.length), w = p[i]; if (w.length < 4 || w.includes("{")) continue; const k = 1 + Math.floor(r() * (w.length - 2)), q = r(); p[i] = q < 0.4 ? w.slice(0, k) + w.slice(k + 1) : q < 0.6 ? w.slice(0, k) + w[k] + w.slice(k) : w.slice(0, k) + w[k + 1] + w[k] + w.slice(k + 2); }
  return p.join(" ");
}
/** `exemplos`: [[tema, frase]]. Devolve o modelo pronto para gravar. `cortar`: quantos pesos ficam por tema. */
export function treinar(exemplos, { voltas = 14, passo = 1.1, freio = 2e-5, cortar = 900, semente = 7, calor = 1 } = {}) {
  const r = sorteio(semente), temas = [...new Set(exemplos.map(([t]) => t))].sort(), doTema = new Map(temas.map((t, i) => [t, i])), vistos = new Map(), quantos = temas.map(() => 0);
  const frases = exemplos.map(([t, f]) => [t, f.replace(/\{C\}/g, "{c}").replace(/\{E\}/g, "{e}").replace(/\{P\}/g, "{p}")]);
  for (const [t] of frases) quantos[doTema.get(t)]++;
  const numero = (k) => { if (!vistos.has(k)) vistos.set(k, vistos.size); return vistos.get(k); };
  const linhas = frases.flatMap(([t, f]) => [f, comErro(simplesComMarcas(f), r), comErro(simplesComMarcas(f), r)].map((g, i) => { const p = pedacos(g); return { y: doTema.get(t), peso: (i ? 0.35 : 1) * Math.min(2, Math.sqrt(25 / quantos[doTema.get(t)])), ids: Int32Array.from(p, ([k]) => numero(k)), vs: Float32Array.from(p, ([, v]) => v) }; }));
  const C = temas.length, F = vistos.size, P = new Float32Array(F * C), vies = new Float32Array(C), nota = new Float64Array(C), ESCALA = 6;
  for (let e = 0; e < voltas; e++) {
    const lr = passo * (1 - e / voltas) + 0.05;
    for (let i = linhas.length - 1; i > 0; i--) { const j = Math.floor(r() * (i + 1)); [linhas[i], linhas[j]] = [linhas[j], linhas[i]]; }
    for (const { y, peso, ids, vs } of linhas) {
      nota.set(vies);
      for (let k = 0; k < ids.length; k++) { const b = ids[k] * C, v = vs[k] * ESCALA; for (let c = 0; c < C; c++) nota[c] += v * P[b + c]; }
      let m = -Infinity, s = 0; for (let c = 0; c < C; c++) if (nota[c] > m) m = nota[c];
      for (let c = 0; c < C; c++) s += nota[c] = Math.exp(nota[c] - m);
      for (let c = 0; c < C; c++) nota[c] = (nota[c] / s - (c === y)) * lr * peso;
      for (let c = 0; c < C; c++) vies[c] -= 0.05 * nota[c];
      for (let k = 0; k < ids.length; k++) { const b = ids[k] * C, v = vs[k]; for (let c = 0; c < C; c++) P[b + c] -= v * nota[c] + lr * freio * P[b + c]; }
    }
  }
  // Ficam os pesos que mais importam em cada tema, num byte cada.
  const limites = temas.map((_, c) => { const l = new Float32Array(F); for (let f = 0; f < F; f++) l[f] = Math.abs(P[f * C + c]); l.sort(); return l[Math.max(0, F - cortar)]; });
  let maior = 0; for (const v of P) if (Math.abs(v) > maior) maior = Math.abs(v);
  const escala = (maior * ESCALA) / 127, nomes = [], bytes = [];
  for (const [k, f] of vistos) {
    const l = []; for (let c = 0; c < C; c++) { const v = P[f * C + c], q = Math.round((v * ESCALA) / escala); if (q && Math.abs(v) >= limites[c]) l.push([c, q]); }
    if (!l.length || k.includes("|")) continue;
    l.sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).splice(255);
    nomes.push(k); bytes.push(l.length); for (const [c, q] of l) bytes.push(c & 255, c >> 8, q & 255);
  }
  const palavras = [...new Set(frases.flatMap(([, f]) => simples(f.replace(/\{\w\}/g, " ")).split(" ")).filter((w) => w.length > 2))].sort().join("|");
  return { temas, vies: [...vies].map((v) => Math.round(v * 1000) / 1000), escala, calor, palavras, pedacos: nomes.join("|"), pesos: Buffer.from(bytes).toString("base64") };
}
const simplesComMarcas = (f) => f.split(/(\{\w\})/).map((p) => (p[0] === "{" ? p : simples(p))).filter(Boolean).join(" ");
export const lerExemplos = (onde = new URL("exemplos.tsv", AQUI)) => readFileSync(onde, "utf8").split("\n").filter((l) => l.includes("\t")).map((l) => l.split("\t").map((t) => t.trim()));

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  const m = treinar(lerExemplos(), process.argv[2] ? { voltas: Number(process.argv[2]) } : {}), texto = JSON.stringify(m);
  writeFileSync(new URL("../src/ajudante.json", import.meta.url), texto);
  console.log(`${m.temas.length} temas, ${m.pedacos.split("|").length} pedaços, ${Math.round(texto.length / 1024)} KB`);
}
