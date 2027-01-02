import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { caixa, meio, pontos } from "../src/malha.js";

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
test("o meio de um estado fica no pedaço maior, e não numa ilha", () => {
  const quadrado = (x, y, l) => Int32Array.from([x, y, x + l, y, x + l, y + l, x, y + l]);
  assert.deepEqual(meio([quadrado(0, 0, 10), quadrado(500, 500, 2)]).map(Math.round), [5, 5]);
});
