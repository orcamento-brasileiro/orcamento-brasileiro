import assert from "node:assert/strict";
import test from "node:test";
globalThis.location ??= { hash: "" };   // as telas são do navegador
globalThis.addEventListener ??= () => {};
const { conferida, escrita, semOrigem } = await import("../src/conversa.js");

const boa = { texto: ["A prefeitura gastou R$ 1,4 bilhão em 2025."], numeros: ["R$ 1,4 bilhão", "2025"], cartao: { onde: "cidade", area: "saude" }, ver: [["Ver as emendas", "#/p/emendas"]], mais: ["É muito ou pouco?"] };
const naoSei = (r) => r.texto[0].startsWith("Isso eu não sei.");

test("a resposta com todos os números dos nossos dados passa inteira", () => assert.deepEqual(conferida(boa), { texto: boa.texto, cartao: boa.cartao, ver: boa.ver, mais: boa.mais }));
test("um número que não veio dos dados esconde a resposta", () => {
  assert.deepEqual(semOrigem("Gastou R$ 1,4 bilhão, 30% mais que em 2024.", ["R$ 1,4 bilhão", 2025]), ["30", "2024"]);
  assert.ok(naoSei(conferida({ ...boa, texto: ["A prefeitura gastou R$ 1,5 bilhão em 2025."] })));
  assert.ok(naoSei(conferida({ ...boa, numeros: undefined })));
});
test("resposta vazia, torta ou de outra forma vira \"isso eu não sei\"", () => {
  for (const r of [null, {}, { texto: "solto" }, { texto: [] }, { texto: [3] }]) assert.ok(naoSei(conferida(r)));
});
test("só passam endereços de telas do aplicativo e cartões que existem", () => {
  const r = conferida({ ...boa, ver: [["Fora", "https://exemplo.com"], ["Outro", "javascript:alert(1)"]], cartao: { onde: "lua", area: "saude" } });
  assert.deepEqual([r.ver, r.cartao], [[], null]);
});
test("o texto entra sem HTML, com o dinheiro em negrito", () => {
  assert.equal(escrita("<i>Foram</i> R$ 1,4 bilhão."), "&lt;i&gt;Foram&lt;/i&gt; <b>R$ 1,4 bilhão</b>.");
  assert.equal(escrita("Isso eu não sei. Tente de outro jeito."), "<b>Isso eu não sei.</b> Tente de outro jeito.");
});
