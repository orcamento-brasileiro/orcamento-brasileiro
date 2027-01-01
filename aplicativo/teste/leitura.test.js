// As perguntas de um assunto, uma por tela, passando como nos Stories.
import assert from "node:assert/strict";
import test from "node:test";

globalThis.location ??= { hash: "" };
globalThis.addEventListener ??= () => {};
const { leitura } = await import("../src/telas.js");
const { tempoDeLer } = await import("../src/relogio.js");

const quadros = ["Quanto custa?", "Quem paga?", "Mudou com os anos?"].map((p, i) => ({ rota: `#/p/q${i}`, p, icone: "", html: `<p>resposta ${i}</p>` }));
const tela = (mais) => leitura({ cor: "azul", volta: "#/cap/x", nomeDaVolta: "Assunto", quadros, rota: "#/p/q1", fim: "Voltar para o assunto", ...mais });
const pes = (html) => html.match(/<div class="pe-do-quadro">[\s\S]*?<\/div>/g);

test("cada pergunta diz, no pé, o nome da próxima e da anterior", () => {
  const { nome, html } = tela(), p = pes(html);
  assert.equal(nome, "Quem paga?");
  assert.equal(p.length, 3);
  assert.match(p[0], /aria-label="Próxima: Quem paga\?"/);
  assert.doesNotMatch(p[0], /Anterior/);
  assert.match(p[1], /aria-label="Anterior: Quanto custa\?"/);
  assert.match(p[1], /aria-label="Próxima: Mudou com os anos\?"/);
  assert.match(p[1], /data-para="0"[\s\S]*data-para="2"/);
});

test("a última leva de volta ao assunto, e ainda volta uma pergunta", () => {
  const p = pes(tela().html).at(-1);
  assert.match(p, /data-voltar="#\/cap\/x"/);
  assert.match(p, /Voltar para o assunto/);
  assert.match(p, /aria-label="Anterior: Quem paga\?"/);
  assert.doesNotMatch(p, /Próxima/);
});

test("só a pergunta que abre ensina o gesto, e há um risco para cada uma", () => {
  const { html } = tela();
  assert.equal(html.split("toque ou arraste").length - 1, 1);
  assert.match(pes(html)[1], /toque ou arraste/);
  assert.equal(html.match(/<div class="passos"[\s\S]*?<\/div>/)[0].split("<i>").length - 1, 3);
  assert.match(html, /data-tempo/);
});

test("uma pergunta só não fala em passar", () => {
  const { html } = tela({ quadros: quadros.slice(0, 1), rota: "#/p/q0" });
  assert.doesNotMatch(html, /passos|data-para|data-tempo|arraste/);
  assert.match(pes(html)[0], /data-voltar/);
});

test("um endereço que o assunto não tem mais abre na primeira", () => {
  assert.equal(tela({ rota: "#/p/sumiu" }).nome, "Quanto custa?");
});

test("as três ações ficam embaixo, uma vez só", () => {
  for (const html of [tela().html, tela({ quadros: quadros.slice(0, 1), rota: "#/p/q0" }).html])
    for (const acao of ["data-guardar", "data-fonte", "data-mandar"]) assert.equal(html.split(acao).length - 1, 1, acao);
});

test("a pergunta fica o tempo de ler, nem pouco nem demais", () => {
  assert.equal(tempoDeLer(5), 6000);
  assert.equal(tempoDeLer(30), 9600);
  assert.ok(tempoDeLer(30, 20, true) < tempoDeLer(50, 0, true), "o texto depois da figura conta menos");
  assert.equal(tempoDeLer(400, 0, true), 14000);
  assert.equal(tempoDeLer(400), 25000);
});
