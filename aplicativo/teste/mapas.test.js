import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { caixa, caminho, clara, corDe, MEDIDA, meio, moldura, nomesDasFaixas, nomesQueCabem, pontos, SEM_COR } from "../src/malha.js";

const malha = JSON.parse(readFileSync(new URL("../src/malha.json", import.meta.url), "utf8")), CIDADES = JSON.parse(readFileSync(new URL("../src/cidades.json", import.meta.url), "utf8"));

test("os passos de um contorno viram os pontos dele", () => {
  assert.deepEqual([...pontos("100 50 10-5-3 0-7 5")], [100, 50, 110, 45, 107, 45, 100, 50]);
});
test("há contorno para os 27 estados e para quase todas as cidades, cada uma com o meio dentro da própria caixa", () => {
  assert.equal(Object.keys(malha.uf).length, 27);
  assert.ok(CIDADES.filter(([, , ibge]) => !malha.mun[ibge]).length <= 2);
  for (const [ibge, [x, y, ...aneis]] of Object.entries(malha.mun)) {
    const [x0, y0, x1, y1] = caixa(aneis.map(pontos));
    assert.ok(x > x0 && x < x1 && y > y0 && y < y1, ibge);
  }
});
test("duas cidades vizinhas têm os mesmos pontos na divisa: não sobra fresta entre elas", () => {
  const de = (ibge) => new Set(malha.mun[ibge].slice(2).flatMap((a) => { const p = pontos(a), l = []; for (let i = 0; i < p.length; i += 2) l.push(`${p[i]} ${p[i + 1]}`); return l; }));
  const uberlandia = de("3170206"), uberaba = de("3170107");
  assert.ok([...uberlandia].filter((p) => uberaba.has(p)).length > 2);
});
test("o lugar cabe inteiro na moldura, e o que fica de fora dela não é desenhado", () => {
  const mg = malha.uf.MG.map(pontos), m = moldura(caixa(mg)), d = caminho(mg, m);
  assert.match(d, /^M\d/);
  const [x0, y0, x1, y1] = caixa(mg), [a, b] = m.ponto(x0, y0), [c, e] = m.ponto(x1, y1);
  assert.ok(a >= 0 && b >= 0 && c <= m.largura && e <= m.altura);
  assert.equal(caminho(malha.uf.RS.map(pontos), m), "");
});
test("o meio de um estado fica no pedaço maior, e não numa ilha", () => {
  const quadrado = (x, y, l) => Int32Array.from([x, y, x + l, y, x + l, y + l, x, y + l]);
  assert.deepEqual(meio([quadrado(0, 0, 10), quadrado(500, 500, 2)]).map(Math.round), [5, 5]);
});
test("a cor muda na faixa certa, e sem número a cidade fica sem cor", () => {
  const f = [60, 70, 80], cor = "#2f8f86";
  assert.deepEqual(nomesDasFaixas(f), ["até 60", "61 a 70", "71 a 80", "81 ou mais"]);
  assert.equal(corDe(cor, 60, f), clara(cor, 0.8));
  assert.equal(corDe(cor, 61, f), clara(cor, 0.55));
  assert.equal(corDe(cor, 81, f), cor);
  assert.equal(corDe(cor, null, f), SEM_COR);
});
test("os nomes em cima do mapa não encostam um no outro nem passam da beirada", () => {
  const m = { largura: 335 * MEDIDA, altura: 290 * MEDIDA }, postos = nomesQueCabem([["Uberlândia", 670, 580, 15], ["Colada", 680, 590, 12], ["Longe", 300, 200, 12], ["Na beirada", 5, 580, 12], ["Monte Alegre de Minas", 300, 800, 12]], m);
  assert.deepEqual(postos.map((p) => p.linhas.join("/")), ["Uberlândia", "Longe", "Monte Alegre/de Minas"]);
});
