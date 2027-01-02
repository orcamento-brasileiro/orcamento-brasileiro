import assert from "node:assert/strict";
import test from "node:test";
globalThis.location ??= { hash: "" };   // as telas são do navegador
globalThis.addEventListener ??= () => {};
const { linhasDaConta, porExtenso } = await import("../src/sugerir.js");

const a = (cod, n, nome = cod) => ({ cod, id: cod, nome, n }), cidade = { areas: [a("10", 30), a("12", 21), a("17", 10), a("04", 10), a("09", 10), a("15", 9), a("outras", 10)], outras: [a("28", 4), a("08", 2), a("01", 2), a("27", 1), a("13", 1)] };
const soma = (l) => l.reduce((s, x) => s + x.n, 0), resumo = (l) => l.map((x) => `${x.cod} ${x.n}${x.presa ? " presa" : ""}`);

test("as linhas são saúde, educação, as três maiores, todo o resto e as aposentadorias, e somam R$ 100", () => {
  const l = linhasDaConta(cidade);
  assert.deepEqual(resumo(l), ["10 30", "12 21", "17 10", "04 10", "15 9", "resto 10", "09 10 presa"]);
  assert.equal(soma(l), 100);
});
test("a dívida já foi acertada: fica dentro de todo o resto, que não desce abaixo dela", () => {
  assert.deepEqual(linhasDaConta(cidade).filter((x) => x.cod === "resto").map((x) => [x.pelo, x.sub]), [[4, "R$\u00a04 são de dívidas e repasses"]]);
});
test("quando a dívida está entre as três maiores, tem a linha dela, e ninguém mexe", () => {
  const l = linhasDaConta({ areas: [a("10", 30), a("12", 30), a("28", 15), a("04", 12), a("15", 8), a("outras", 5)], outras: [a("08", 5)] });
  assert.deepEqual(resumo(l), ["10 30", "12 30", "04 12", "15 8", "resto 5", "28 15 presa"]);
  assert.equal(l.find((x) => x.cod === "resto").pelo, 0);
});
test("aposentadoria de menos de R$ 1 não aparece, e uma cidade com poucas áreas também soma R$ 100", () => {
  const l = linhasDaConta({ areas: [a("10", 40), a("12", 45), a("04", 15), a("09", 0)] });
  assert.deepEqual(resumo(l), ["10 40", "12 45", "04 15"]);
  assert.equal(soma(l), 100);
});
test("o que cada R$ 1 vale em dinheiro, por extenso", () => {
  assert.deepEqual([45990678, 1.2e9, 2e9, 350400, 1e6, 999700, 1.96e6, 870].map((v) => porExtenso(v)), ["R$\u00a046\u00a0milhões", "R$\u00a01,2\u00a0bilhão", "R$\u00a02\u00a0bilhões", "R$\u00a0350\u00a0mil", "R$\u00a01\u00a0milhão", "R$\u00a01\u00a0milhão", "R$\u00a02\u00a0milhões", "R$\u00a0870"]);
  // +3, −1, −1 e −1 somam zero também para quem soma o que está escrito.
  assert.deepEqual([1, 3].map((n) => porExtenso(1.136e9, n)), ["R$\u00a01,1\u00a0bilhão", "R$\u00a03,3\u00a0bilhões"]);
  assert.deepEqual([1, 2, 3].map((n) => porExtenso(450.4e6, n)), ["R$\u00a0450\u00a0milhões", "R$\u00a0900\u00a0milhões", "R$\u00a01,35\u00a0bilhão"]);
  assert.deepEqual([porExtenso(919e3, 5), porExtenso(391e6, 5), porExtenso(1e6, 90), porExtenso(870, 3)], ["R$\u00a04,595\u00a0milhões", "R$\u00a01,955\u00a0bilhão", "R$\u00a090\u00a0milhões", "R$\u00a02.610"]);
});
