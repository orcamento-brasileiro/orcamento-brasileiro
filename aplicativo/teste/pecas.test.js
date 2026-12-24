// Cada pedaço que o scripts/converter.mjs faz tem um desenho aqui: node --test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

globalThis.location ??= { hash: "" };
globalThis.addEventListener ??= () => {};
const { desenhar, numero, TIPOS } = await import("../src/pecas.js");

test("todo tipo de pedaço que sai da página tem desenho", () => {
  const fonte = readFileSync(new URL("../scripts/converter.mjs", import.meta.url), "utf8");
  const feitos = new Set([...fonte.matchAll(/\bt: "([a-z]+)"/g)].map(([, t]) => t));
  feitos.delete("legenda");   // vira lista antes de sair
  assert.deepEqual([...feitos].filter((t) => !TIPOS.includes(t)), []);
});

test("a lista comprida mostra cinco e abre inteira em outra tela; a que o site corta abre pelas emendas", () => {
  const l = Array.from({ length: 20 }, (_, i) => ({ n: `Item <${i}>`, v: String(i) }));
  const html = desenhar([{ t: "lista", l }], () => true, "#/p/postos");
  assert.equal(html.match(/<li/g).length, 5);
  assert.match(html, /href="#\/p\/postos\/lista\/0"/);
  assert.match(html, /Item &lt;0&gt;/);
  const cortada = desenhar([{ t: "lista", l }, { t: "resto", x: "E mais 740 empresas." }], () => true, "#/p/emendas-pagou");
  assert.doesNotMatch(cortada, /lista\/0/);
  assert.match(cortada, /#\/emendas\/empresas/);
});

test("a altura da coluna vem do valor escrito", () => {
  assert.equal(numero("8,6"), 8.6);
  assert.equal(numero("R$\u00a01.242"), 1242);
  assert.equal(numero("R$\u00a04,6\u00a0bi"), 4.6e9);
});

test("a barra vai até onde o número diz, quando ele é uma parte de cem", () => {
  const larguras = (b) => [...desenhar([b], () => true, "#/p/x").matchAll(/width:([\d.]+)%/g)].map(([, n]) => Math.round(n));
  assert.deepEqual(larguras({ t: "lista", l: [{ n: "a", v: "53,2%", p: 100 }, { n: "b", v: "46,8%", p: 88 }] }), [53, 47]);
  assert.deepEqual(larguras({ t: "lista", l: [{ n: "a", v: "R$\u00a037", p: 60.7 }, { n: "b", v: "R$\u00a02", p: 3.3 }, { n: "c", v: "R$\u00a061", p: 100 }] }), [37, 2, 61]);
  assert.deepEqual(larguras({ t: "lista", l: [{ n: "a", v: "R$\u00a09,2\u00a0mi", p: 100 }, { n: "b", v: "R$\u00a04,6\u00a0mi", p: 50 }] }), [100, 50]);   // em reais, a cheia é a maior
  assert.deepEqual(larguras({ t: "medida", n: "Mata", l: [["Aqui", "0,05%", 13], ["Brasil", "0,35%", 100]] }), [13, 100]);   // pequena demais para uma parte de cem
});
