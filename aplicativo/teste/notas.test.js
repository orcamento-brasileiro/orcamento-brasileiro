// As notas da cidade (src/notas.js): o que se lê da pergunta do índice e o que aparece nas telas.
import assert from "node:assert/strict";
import test from "node:test";

globalThis.location ??= { hash: "" };
globalThis.addEventListener ??= () => {};
const { escrita, mostrador, naGrade, notaDe, notaDoMeio, notaNaTela, valorDoAssunto } = await import("../src/notas.js");
const { FALAS } = await import("../src/lugar.js");

const E = "\u00a0", limpo = (h) => h.replace(/<[^>]+>/g, " ").replace(/[\s\u00a0]+/g, " ").trim();
const medida = (n, minha, parecidas) => ({ t: "medida", n, l: [["Uberlândia", minha, 90, 1], ...(parecidas ? [["Parecidas", parecidas, 78, 0]] : []), ["Brasil", "5,6", 56, 0]] });
const PARTES = ["Vida longa", "Segurança", "Saúde", "Educação", "Renda", "Moradia e infraestrutura"];
const LUGAR = "O índice dá nota <b>8,51</b>: a 12ª das 853 de Minas Gerais e a 74ª das 5.570 do Brasil.";
const cidade = (parecidas = "7,6", r = LUGAR) => ({ perguntas: {
  ibdm: { r: [r], b: [medida("IBDM", "8,51", parecidas), ...PARTES.map((n) => medida(n, n === "Saúde" ? "8,3" : "7,5", parecidas))] },
  ideb: { r: [""], b: [{ t: "medida", n: "Anos iniciais (1º ao 5º)", s: "Ideb 2023", l: [["Uberlândia", "5,9", 59, 1]] }] },
  emendas: { r: [`Em 2025, a cidade recebeu <b>R$${E}67,1${E}milhões</b> em emendas.`], b: [] },
  receitas: { r: [`Em 2025, a prefeitura recebeu <b>R$${E}4,5${E}bilhões</b>. Os gastos comprometidos somaram R$${E}4,6${E}bilhões: <b>faltaram R$${E}56${E}milhões</b>.`], b: [] },
} });
const c = { ibge: 3170206, nome: "Uberlândia", uf: "MG", lugar: "cidade", fala: FALAS.cidade };

test("a nota vem da pergunta do índice, com as seis partes e o lugar entre as cidades", () => {
  const n = notaDe(cidade());
  assert.deepEqual([n.geral, n.posicao, n.de, n.seis.length], [851, 74, 5570, 6]);
  assert.deepEqual(n.seis[2], { nome: "Saúde", minha: 830, parecidas: 760 });
  assert.equal(n.seis[5].nome, "Casa, rua e água");
  assert.equal(notaDe(cidade(null, "É a primeira das 5.570 cidades do Brasil.")).posicao, 1);
  assert.equal(notaDe(cidade(null)).seis[0].parecidas, null);   // Brasília não tem cidade parecida
  for (const d of [null, { perguntas: {} }]) assert.equal(notaDe(d), null);
});
test("ao lado do nome, a nota é só o número, e diz a quem não vê a tela que o toque explica", () => {
  const m = mostrador({ geral: 851 });
  assert.equal(limpo(m), "8,5 nota");
  assert.match(m, /aria-label="A nota da cidade é 8,5\. O que é esta nota\?"/);
});
test("a nota tem uma casa, arredondada em centésimos inteiros", () => {
  assert.deepEqual([851, 675, 1000, 604].map(escrita), ["8,5", "6,8", "10,0", "6,0"]);
});
test("na grade, o assunto com nota mostra a nota; o de dinheiro, o valor; os outros, nada", () => {
  const d = cidade(), n = notaDe(d), ve = (id) => limpo(naGrade(d, n, id));
  assert.equal(ve("saude"), "nota 8,3");
  assert.equal(ve("emendas"), "R$ 67,1 milhões");
  assert.equal(ve("de-onde"), "R$ 4,5 bilhões");
  assert.equal(ve("prefeitura"), "R$ 4,6 bilhões");   // o que gastou, e não o que faltou
  for (const id of ["imposto", "compras", "servidores"]) assert.equal(ve(id), "");
  assert.equal(valorDoAssunto({ perguntas: {} }, "emendas"), "");
});
test("o quadro da nota só aparece na saúde e na educação da cidade", () => {
  assert.match(limpo(notaNaTela(cidade(), c, "educacao")), /^A nota da educação é 7,5 Uberlândia 7,5 Cidades parecidas 7,6 Junta oito números.*Ideb, 1º ao 5º ano 5,9/);
  assert.match(limpo(notaNaTela(cidade(), c, "saude")), /^A nota da saúde é 8,3/);
  assert.equal(notaNaTela(cidade(), c, "emendas"), "");
  assert.equal(notaNaTela(cidade(), { ...c, lugar: "estado", fala: FALAS.estado }, "saude"), "");
});
test("no estado e no país, a nota é a da cidade do meio", () => {
  const mapa = { uf: { MG: { nota: 675 }, BR: { nota: 614 } } };
  assert.match(limpo(notaDoMeio(mapa, "MG", "em Minas Gerais")), /^6,8 é a nota da cidade do meio em Minas Gerais/);
  assert.equal(notaDoMeio(null, "MG", ""), "");
  assert.equal(notaDoMeio({ uf: { MG: {} } }, "MG", ""), "");
});
