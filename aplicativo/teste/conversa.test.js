import assert from "node:assert/strict";
import test from "node:test";
globalThis.location ??= { hash: "" };   // as telas são do navegador
globalThis.addEventListener ??= () => {};
const { conferida, escrita } = await import("../src/conversa.js");

const boa = { texto: ["A prefeitura gastou {0} em {1}."], numeros: ["R$ 1,4 bilhão", 2025], cartao: { onde: "cidade", area: "saude" }, ver: [["Ver as emendas", "#/p/emendas"]], mais: ["É muito ou pouco?", "E em 2024?"] };
const naoSei = (r) => r.texto[0].startsWith("Isso eu não sei.");

test("quem escreve os números é o programa, com os dos nossos dados", () => assert.deepEqual(conferida(boa), { texto: ["A prefeitura gastou R$ 1,4 bilhão em 2025."], cartao: boa.cartao, ver: boa.ver, mais: boa.mais }));
test("um número escrito pela inteligência artificial, com algarismo ou por extenso, esconde a resposta", () => {
  for (const t of ["Gastou R$ 1,4 milhão.", "Gastou {0}, 30% do total.", "Subiu {1}% em um ano.", "Gastou dois bilhões de reais.", "Três em cada dez reais.", "É a metade do que gastou antes.", "O dobro de {0}.", "Um terço vai para a saúde.", "O gasto dobrou.", "Triplicou em {1}.", "Gastou zero com cultura.", "Um sexto do dinheiro.", "Uma dúzia de obras.", "Foram R$ 1,4 bilhão em {1}."]) assert.ok(naoSei(conferida({ ...boa, texto: [t] })), t);
  for (const t of ["Gastou {0} com a saúde.", "É um gasto que a lei pede, segundo a prefeitura.", "O dinheiro vem da cidade e de Brasília.", "Comilão e milharal não são números.", "A duplicação da rodovia custou {0}."]) assert.ok(!naoSei(conferida({ ...boa, texto: [t] })), t);
});
test("o nome da cidade pode ter número, e só ele", () => {
  const cidades = ["Três Lagoas", "Três Rios"];
  assert.equal(conferida({ ...boa, texto: ["Três Lagoas gastou {0}."], mais: ["E em Três Rios?"] }, cidades).texto[0], "Três Lagoas gastou R$ 1,4 bilhão.");
  assert.deepEqual(conferida({ ...boa, mais: ["E em Três Rios?"] }, cidades).mais, ["E em Três Rios?"]);
  assert.ok(naoSei(conferida({ ...boa, texto: ["Três Lagoas gastou três milhões."] }, cidades)));
  assert.ok(naoSei(conferida({ ...boa, texto: ["São três lagoas."] }, cidades)));
});
test("um número que não veio esconde a resposta", () => {
  assert.ok(naoSei(conferida({ ...boa, texto: ["Gastou {7}."] })));
  assert.ok(naoSei(conferida({ ...boa, numeros: undefined })));
  assert.ok(naoSei(conferida({ ...boa, numeros: [{}, "sem número"] })));
});
test("os botões e as perguntas seguintes também não trazem número", () => {
  const r = conferida({ ...boa, ver: [["Ver os R$ 9 bilhões", "#/p/emendas"], ["Ver as emendas", "#/p/emendas"]], mais: ["Por que gastou R$ 9 bilhões?", "E em 2024?"] });
  assert.deepEqual([r.ver, r.mais], [[["Ver as emendas", "#/p/emendas"]], ["E em 2024?"]]);
});
test("as poucas palavras que também são número só passam quando vêm à parte, conferidas pelo servidor", () => {
  assert.equal(conferida({ ...boa, texto: ["As {0} cidades gastam {1} a cada {2} nascidos."], numeros: ["duas", "7,9", "mil"] }).texto[0], "As duas cidades gastam 7,9 a cada mil nascidos.");
  assert.ok(naoSei(conferida({ ...boa, texto: ["As duas cidades gastam {0}."] })));
  for (const n of ["dois bilhões", "quase metade", "o dobro", "muito"]) assert.ok(naoSei(conferida({ ...boa, texto: ["Gastou {0}."], numeros: [n] })), n);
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
  assert.equal(escrita("Foram R$ 5,3 milhões e R$ 12 mil."), "Foram <b>R$ 5,3 milhões</b> e <b>R$ 12 mil</b>.");
  assert.equal(escrita("Isso eu não sei. Tente de outro jeito."), "<b>Isso eu não sei.</b> Tente de outro jeito.");
});
