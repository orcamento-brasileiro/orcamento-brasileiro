// O que a voz do telefone conta à tela, o que a barra da voz mostra em cada momento, e como um valor é lido em voz alta.
import assert from "node:assert/strict";
import { test } from "node:test";
const ouvintes = new Set();
globalThis.addEventListener = (n, f) => { if (n === "voz") ouvintes.add(f); };
globalThis.removeEventListener = (_, f) => ouvintes.delete(f);
const { escutar, deixarPergunta, foiFalada, pegarPergunta } = await import("../src/ouvir.js");
const { andar, barraDaVoz, dito, ligarEscuta, principal } = await import("../src/escuta.js");
const { paraFalar } = await import("../src/fala.js");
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
test("a pergunta que esperou o sim lembra se foi falada", () => { deixarPergunta("e a escola?", true); assert.ok(foiFalada()); deixarPergunta("e a escola?"); assert.ok(!foiFalada()); });
test("o que se lê na barra em cada momento", () => {
  assert.equal(dito("pronta"), "Pode falar");
  assert.match(dito("falando", "quanto vai para a saúde"), /quanto vai para a <span>saúde…<\/span>/);
  assert.match(dito("falando", "<b>oi"), /&lt;b>oi|&lt;b&gt;oi/);
  assert.match(dito("nada"), /^Não ouvi nada\./);
  assert.deepEqual(["pronta", "falando", "dizendo", "nada"].map((e) => principal(e)[1]), ["Perguntar", "Perguntar", "Interromper e falar", "Falar"]);
});
test("a barra não cobre a conversa nem manda segurar o botão", async () => {
  const { readFileSync, readdirSync } = await import("node:fs"), pasta = new URL("../src/", import.meta.url);
  for (const f of readdirSync(pasta).filter((n) => n.endsWith(".js"))) assert.ok(!/segur(e|ar) o botão|solt(e|ar) o botão/i.test(readFileSync(new URL(f, pasta), "utf8")), f);
  const regra = readFileSync(new URL("estilo.css", pasta), "utf8").match(/\n\.escuta \{[^}]*\}/)[0];
  assert.ok(!/fixed|absolute|inset/.test(regra) && barraDaVoz().includes("hidden"));
});
test("a onda anda da direita para a esquerda", () => { assert.deepEqual(andar([0, 0.2, 0.4], 0.9), [0.2, 0.4, 0.9]); assert.deepEqual(andar([0, 0], 3), [0, 1]); });
test("um valor é lido como se fala", () => {
  for (const [escrito, falado] of [["R$ 1,4 bilhão", "1,4 bilhão de reais"], ["São R$\u00a046\u00a0milhões.", "São 46 milhões de reais."], ["R$ 350 mil para a escola", "350 mil reais para a escola"], ["R$ 14,30 de cada R$ 100.", "14 reais e 30 centavos de cada 100 reais."],
    ["R$ 14,3 de cada R$ 100", "14 reais e 30 centavos de cada 100 reais"], ["R$ 1.234", "1234 reais"], ["R$ 1", "1 real"], ["R$ 0,50", "50 centavos"], ["12,5% do total", "12,5 por cento do total"], ["R$ 2 tri", "2 trilhões de reais"], ["Foram R$ 1,4 bi em 2025.", "Foram 1,4 bilhão de reais em 2025."], ["em 2026", "em 2026"]]) assert.equal(paraFalar(escrito), falado);
});

/** Um painel de mentira, com o que a barra usa. */
function painel() {
  const peca = () => ({ style: {}, dataset: {}, focus() {}, hidden: false }), pecas = { ".dito": peca(), ".primeiro": peca(), ".segundo": peca() }, tracos = [peca(), peca()];
  return { ...peca(), hidden: true, isConnected: true, pecas, querySelector: (q) => pecas[q], querySelectorAll: () => tracos };
}
const volta = () => new Promise((r) => setTimeout(r, 0));
const ligada = (resposta = "São R$ 100.") => {
  const faladas = [], p = painel(), feito = { escrito: [], perguntou: [], aberta: [] };
  globalThis.SpeechSynthesisUtterance = class { constructor(t) { this.texto = t; } };
  globalThis.speechSynthesis = { speak: (u) => faladas.push(u), cancel() {} };
  globalThis.dispatchEvent = ({ detail }) => voz(detail.o);
  const e = ligarEscuta(p, { escrito: (t) => feito.escrito.push(t), perguntou: async (t) => { feito.perguntou.push(t); return resposta; }, aberta: (s) => feito.aberta.push(s), semVoz: () => {} });
  return { e, p, feito, faladas };
};
test("ditar: o texto volta para o campo, ou vai com a seta, e nada é lido em voz alta", async () => {
  const a = ligada();
  // No computador não há microfone: a resposta "sem" chega depois, e aqui o que importa é o que vem do telefone.
  a.e.abrir("ditar"); voz("texto", "quanto vai"); assert.equal(a.p.dataset.estado, "falando"); voz("fim", "quanto vai");
  assert.deepEqual([a.feito.escrito, a.feito.perguntou, a.p.hidden], [["quanto vai"], [], true]);
  a.e.abrir("ditar"); a.p.pecas[".primeiro"].onclick(); voz("fim", "e a escola");
  assert.deepEqual([a.feito.perguntou, a.faladas.length], [["e a escola"], 0]);
  await volta(); ouvintes.clear();
});
test("conversar: pergunta, lê a resposta e volta a ouvir, até ninguém falar", async () => {
  const a = ligada();
  a.e.abrir("conversar"); voz("fim", "quanto vai para a saúde");
  assert.equal(a.p.dataset.estado, "pensando");
  await volta();
  assert.deepEqual([a.p.dataset.estado, a.faladas[0].texto, a.p.hidden], ["dizendo", "São 100 reais.", false]);
  voz("texto", "eco"); assert.equal(a.p.dataset.estado, "dizendo", "enquanto lê, o telefone não ouve");
  a.faladas[0].onend(); assert.equal(a.p.dataset.estado, "pronta");
  voz("fim"); assert.equal(a.p.dataset.estado, "nada");
  a.e.fechar(); assert.ok(a.p.hidden); assert.deepEqual(a.feito.aberta, [true, false]);
  await volta(); ouvintes.clear();
});
test("encerrar enquanto a resposta vem: nada é lido", async () => {
  const a = ligada();
  a.e.abrir("conversar"); voz("fim", "oi"); a.p.pecas[".segundo"].onclick(); await volta();
  assert.deepEqual([a.p.hidden, a.faladas.length], [true, 0]); ouvintes.clear();
});
