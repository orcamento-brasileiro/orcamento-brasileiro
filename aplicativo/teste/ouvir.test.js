// O que a voz do telefone conta à tela, e o que a tela de ouvir mostra em cada momento.
import assert from "node:assert/strict";
import { test } from "node:test";
const ouvintes = new Set();
globalThis.addEventListener = (n, f) => { if (n === "voz") ouvintes.add(f); };
globalThis.removeEventListener = (_, f) => ouvintes.delete(f);
const { escutar, deixarPergunta, pegarPergunta } = await import("../src/ouvir.js");
const { alturas, dito, telaDeEscuta } = await import("../src/escuta.js");
const voz = (o, texto = "") => ouvintes.forEach((f) => f({ detail: { o, texto } }));

test("a tela ouve só enquanto está aberta", () => {
  const ditas = [];
  voz("texto", "antes");
  const largar = escutar(({ o, texto }) => ditas.push([o, texto]));
  voz("texto", "quanto"); voz("fim", "quanto vai");
  largar();
  voz("texto", "depois");
  assert.deepEqual(ditas, [["texto", "quanto"], ["fim", "quanto vai"]]);
});
test("a pergunta escrita no Início é entregue uma vez", () => { deixarPergunta("e a escola?"); assert.equal(pegarPergunta(), "e a escola?"); assert.equal(pegarPergunta(), ""); });
test("o que se lê: antes de falar, falando e sem ninguém falar", () => {
  assert.match(dito("pronta"), /O que você quer saber\?.*Pode falar\. Quem responde é o próprio aplicativo\./s);
  assert.match(dito("falando", "quanto vai para a saúde"), /Estou ouvindo.*quanto vai para a <span>saúde…<\/span>/s);
  assert.match(dito("falando", "<b>oi"), /&lt;b>oi|&lt;b&gt;oi/);
  assert.match(dito("nada"), /Não ouvi nada\..*Toque para falar de novo\./s);
});
test("nada manda segurar o botão", async () => {
  const { readFileSync, readdirSync } = await import("node:fs"), pasta = new URL("../src/", import.meta.url);
  for (const f of readdirSync(pasta).filter((n) => n.endsWith(".js"))) assert.ok(!/segur(e|ar) o botão|solt(e|ar) o botão/i.test(readFileSync(new URL(f, pasta), "utf8")), f);
  assert.match(telaDeEscuta(), /Quando você parar de falar, a resposta aparece\..*Prefiro escrever/s);
});
test("a onda cresce com a voz e é mais alta no meio", () => {
  assert.ok(alturas(0).every((h) => h === 0));
  const l = alturas(1);
  assert.ok(l.every((h) => h > 0 && h <= 1) && Math.max(...l) === Math.max(...l.slice(4, 12)) && l[0] < l[8]);
});
