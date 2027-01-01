// O contorno de cada cidade, dos estados e do Brasil, para o fundo claro das telas:
//
//   node scripts/contornos.mjs
//
// Lê os mapas do site (site/public/data/mapa, da malha do IBGE) e grava src/contornos.json: {br: [largura, altura, {uf: desenho}], uf: {uf: [largura, altura,
// desenho]}, mun: {ibge: [largura, altura, desenho, x e y da cidade dentro do estado]}}. O desenho é um caminho de SVG com números inteiros, até 120 de lado:
// não serve para medir nada, só para a pessoa reconhecer o lugar.
//
// Grava também src/malha.json, dos mapas que se tocam (src/malha.js): {uf: {uf: [anéis]}, mun: {ibge: [x e y do meio dela, anéis]}}, com cada anel num texto de
// passos ("20642 7084 28 22-16 42…") em milésimos de grau, a partir de 75° oeste e 6° norte. São os mesmos pontos dos dois lados de uma divisa: não sobra fresta.
import { readFileSync, writeFileSync } from "node:fs";

const ler = (nome) => JSON.parse(readFileSync(new URL(`../../site/public/data/mapa/${nome}.geojson`, import.meta.url), "utf8")).features;
const CIDADES = JSON.parse(readFileSync(new URL("../src/cidades.json", import.meta.url), "utf8")), LADO = 120;
const UF = { 11: "RO", 12: "AC", 13: "AM", 14: "RR", 15: "PA", 16: "AP", 17: "TO", 21: "MA", 22: "PI", 23: "CE", 24: "RN", 25: "PB", 26: "PE", 27: "AL", 28: "SE", 29: "BA", 31: "MG", 32: "ES", 33: "RJ", 35: "SP", 41: "PR", 42: "SC", 43: "RS", 50: "MS", 51: "MT", 52: "GO", 53: "DF" };

const area = (anel) => Math.abs(anel.reduce((s, [x, y], i) => { const [a, b] = anel[(i + 1) % anel.length]; return s + x * b - a * y; }, 0)) / 2;
/** Só o lado de fora, e sem as ilhas miúdas: a de Trindade fica a mil quilômetros do Espírito Santo. */
function aneis({ geometry: { type, coordinates } }) {
  const fora = (type === "Polygon" ? [coordinates] : coordinates).map(([anel]) => anel), maior = Math.max(...fora.map(area));
  return fora.filter((a) => area(a) > maior * 0.02);
}
/** Onde cada ponto cai no desenho: a longitude encolhe com a latitude, e o sul fica embaixo. */
function moldura(todos) {
  const ys = todos.flat().map(([, y]) => y), k = Math.cos((((Math.min(...ys) + Math.max(...ys)) / 2) * Math.PI) / 180), xs = todos.flat().map(([x]) => x * k);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)], e = LADO / Math.max(x1 - x0, y1 - y0);
  return { largura: Math.ceil((x1 - x0) * e), altura: Math.ceil((y1 - y0) * e), ponto: ([x, y]) => [Math.round((x * k - x0) * e), Math.round((y1 - y) * e)] };
}
function caminho(todos, ponto) {
  return todos.map((anel) => {
    const p = anel.map(ponto).filter(([x, y], i, l) => !i || x !== l[i - 1][0] || y !== l[i - 1][1]);
    if (p.length < 4) return "";
    let [x, y] = p[0];
    const passos = p.slice(1, -1).map(([a, b]) => { const t = `${a - x} ${b - y}`; [x, y] = [a, b]; return t; }).join(" ").replace(/ -/g, "-");
    return `M${p[0].join(" ")}l${passos}z`;
  }).join("");
}

const estados = Object.fromEntries(ler("estados").map((f) => [UF[f.properties.id], aneis(f)])), molduras = Object.fromEntries(Object.entries(estados).map(([uf, a]) => [uf, moldura(a)]));
const pais = moldura(Object.values(estados).flat()), municipios = Object.fromEntries(ler("municipios").map((f) => [f.properties.id, aneis(f)]));
const mun = {};
for (const [nome, uf, ibge] of CIDADES) {
  const a = municipios[ibge];
  if (!a) { console.log(`sem contorno: ${nome} (${uf})`); continue; }
  const m = moldura(a), maior = a.reduce((x, y) => (area(y) > area(x) ? y : x)), meio = [0, 1].map((k) => (Math.min(...maior.map((p) => p[k])) + Math.max(...maior.map((p) => p[k]))) / 2);
  mun[ibge] = [m.largura, m.altura, caminho(a, m.ponto), ...molduras[uf].ponto(meio)];
}
const uf = Object.fromEntries(Object.entries(estados).map(([k, a]) => [k, [molduras[k].largura, molduras[k].altura, caminho(a, molduras[k].ponto)]]));
const tudo = JSON.stringify({ br: [pais.largura, pais.altura, Object.fromEntries(Object.entries(estados).map(([k, a]) => [k, caminho(a, pais.ponto)]))], uf, mun });
writeFileSync(new URL("../src/contornos.json", import.meta.url), tudo);
console.log(`${Object.keys(mun).length} cidades, ${Object.keys(uf).length} estados, ${(tudo.length / 1e3).toFixed(0)} KB`);

// ---- Os mapas que se tocam ----
const passos = (anel) => {
  let x = 0, y = 0, s = "";
  for (const [lon, lat] of anel.slice(0, -1)) {
    const a = Math.round((lon + 75) * 1000), b = Math.round((6 - lat) * 1000);
    if (s && a === x && b === y) continue;
    s += `${s && a - x >= 0 ? " " : ""}${a - x}${b - y < 0 ? "" : " "}${b - y}`;
    [x, y] = [a, b];
  }
  return s;
};
/** O meio do pedaço maior, onde fica o nome ou o ponto da cidade. */
function meioDe(todos) {
  const anel = todos.reduce((x, y) => (area(y) > area(x) ? y : x));
  let a = 0, x = 0, y = 0;
  anel.forEach(([x1, y1], i) => { const [x0, y0] = anel[(i || anel.length) - 1], c = x0 * y1 - x1 * y0; a += c; x += (x0 + x1) * c; y += (y0 + y1) * c; });
  return [Math.round((x / (3 * a) + 75) * 1000), Math.round((6 - y / (3 * a)) * 1000)];
}
const malha = JSON.stringify({ uf: Object.fromEntries(Object.entries(estados).map(([k, a]) => [k, a.map(passos)])), mun: Object.fromEntries(CIDADES.filter(([, , ibge]) => municipios[ibge]).map(([, , ibge]) => [ibge, [...meioDe(municipios[ibge]), ...municipios[ibge].map(passos)]])) });
writeFileSync(new URL("../src/malha.json", import.meta.url), malha);
console.log(`malha: ${(malha.length / 1e3).toFixed(0)} KB`);
