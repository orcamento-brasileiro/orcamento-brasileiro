// O que foi falado não se perde se a pessoa solta o botão antes de a conversa abrir, e não volta depois de já ter sido ouvido.
import assert from "node:assert/strict";
import { test } from "node:test";
const ouvintes = [];
globalThis.addEventListener = (n, f) => { if (n === "voz") ouvintes.push(f); };
const { escutar, deixarPergunta, pegarPergunta } = await import("../src/ouvir.js");
const voz = (o, texto = "") => ouvintes.forEach((f) => f({ detail: { o, texto } }));

test("a fala curta espera a conversa abrir, e só vale uma vez", () => {
  const ditas = [], ouvir = () => escutar(({ o, texto }) => ditas.push([o, texto]));
  voz("ouvindo"); voz("texto", "e a saúde?"); voz("fim", "e a saúde?");
  ouvir()();
  ouvir()();
  assert.deepEqual(ditas, [["fim", "e a saúde?"]]);
});
test("quem abre no meio da fala já vê o que foi dito; o que ela ouviu não se repete", () => {
  const ditas = [];
  voz("ouvindo"); voz("texto", "quanto");
  const largar = escutar(({ o, texto }) => ditas.push([o, texto]));
  voz("fim", "quanto vai");
  largar();
  escutar((a) => ditas.push(["de novo", a.texto]))();
  assert.deepEqual(ditas, [["texto", "quanto"], ["fim", "quanto vai"]]);
});
test("a pergunta escrita no Início é entregue uma vez", () => { deixarPergunta("e a escola?"); assert.equal(pegarPergunta(), "e a escola?"); assert.equal(pegarPergunta(), ""); });
