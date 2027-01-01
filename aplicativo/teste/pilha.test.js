// As contas da pilha de R$ 100 do governo federal: node --test
import assert from "node:assert/strict";
import test from "node:test";
import { frasesDe, inteiros, partesDe } from "../scripts/federal/pilha.mjs";

const soma = (xs) => xs.reduce((s, x) => s + x, 0), moedaCurta = (v) => `R$ ${v}`;
const linhas = [["a", 60], ["a", 20], ["b", 15], ["c", 0.3], ["d", 4.7]].map(([area, v]) => ({ area, v })), de = (area) => (l) => l.area === area;

test("os reais inteiros somam o número escrito, e o valor vazio para tudo", () => {
  for (const valores of [[1, 1, 1], [33.4, 33.3, 33.3], [0.2, 0.3, 99.5], [7]]) assert.equal(soma(inteiros(100, valores, soma(valores))), 100);
  assert.throws(() => inteiros(100, [50, undefined], 100), /não dá para repartir/);
  assert.throws(() => inteiros(100, [300, 10], 100), /não dá para repartir/);   // mais do que cabe
});

test("as partes de uma área somam os reais dela, e a que dá menos de R$ 1 diz isso", () => {
  const partes = partesDe({ linhas, partes: [["Uma", de("a")], ["Duas", de("b")], ["Três", de("c")]], outros: "Outras", n: 100, total: 100, moedaCurta });
  assert.deepEqual(partes.map((p) => [p.nome, p.n]), [["Uma", 80], ["Duas", 15], ["Outras", 5], ["Três", 0]]);
  assert.match(partes[3].texto, /menos de R\$\s1/);
  assert.ok(partes.slice(0, 3).every((p) => !("texto" in p)));
});

test("na área de menos de R$ 10, as partes vêm em dinheiro do ano", () => {
  const partes = partesDe({ linhas, partes: [["Uma", de("a")], ["Duas", de("b")]], outros: "Outras", n: 6, total: 1600, moedaCurta });
  assert.deepEqual(partes.map((p) => [p.nome, p.v, p.p]), [["Uma", "R$ 80", 80], ["Duas", "R$ 15", 15], ["Outras", "R$ 5", 5]]);
});

test("a parte sem gasto no ano para tudo, e a área de uma parte só não se divide", () => {
  assert.throws(() => partesDe({ linhas, partes: [["Sumiu", de("z")]], outros: "Outras", n: 50, total: 100, moedaCurta }), /"Sumiu" não tem gasto/);
  assert.deepEqual(partesDe({ linhas: linhas.slice(0, 2), partes: [["Uma", de("a")]], outros: "Outras", n: 50, total: 100, moedaCurta }), []);
});

test("as frases da resposta vêm pelo número, e a que sumiu não passa calada", () => {
  const resposta = "Não toda. Em 2025, R$ 64 vieram da contribuição. O resto veio de impostos.";
  assert.equal(frasesDe(resposta, 2), "Em 2025, R$ 64 vieram da contribuição.");
  assert.equal(frasesDe(resposta, [1, 3]), "Não toda. O resto veio de impostos.");
  assert.equal(frasesDe(resposta, [2, 4]), "");
});
