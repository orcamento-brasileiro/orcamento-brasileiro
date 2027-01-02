import assert from "node:assert/strict";
import test from "node:test";
globalThis.location ??= { hash: "" };   // as telas são do navegador
globalThis.addEventListener ??= () => {};
const { falta, gastoDaArea, noMapa, nomeDoCaso, textoPronto, TIPOS } = await import("../src/problemas.js");
const { foraDe, ruaPerto } = await import("../src/malha.js");

const ponto = [-48.2753854, -18.9178171], base = { tipo: "rua", caso: 0, ponto };

test("o texto diz o que é, onde é e o que pede, e leva o endereço do ponto", () => {
  assert.equal(textoPronto({ ...base, rua: "Avenida Brasil", foto: {} }), "Há um buraco na rua, no lugar marcado no mapa, perto de: Avenida Brasil. A foto vai junto. Peço o conserto e uma resposta no prazo da Lei 13.460, de 2017.\n\nO lugar no mapa: https://maps.google.com/?q=-18.917817,-48.275385");
});
test("sem foto, sem rua e sem mapa, o texto não promete o que não leva", () => {
  const t = textoPronto({ tipo: "outra", ponto: null });
  assert.equal(t, "Há um problema. Peço uma solução e uma resposta no prazo da Lei 13.460, de 2017.\n\nO que eu vi: (escreva aqui)\n\nO endereço é: (escreva aqui)");
});
test("a tela diz o que falta escrever, e só isso", () => {
  assert.deepEqual(falta({ tipo: "outra", ponto: null }), ["o que você viu", "o endereço"]);
  assert.deepEqual(falta({ tipo: "outra", ponto }), ["o que você viu"]);
  assert.deepEqual(falta({ tipo: "luz", caso: -1, ponto: null }), ["o endereço"]);
  assert.deepEqual(falta(base), []);
});
test("o que a pessoa escreveu entra no texto, e deixa de faltar", () => {
  const p = { tipo: "outra", ponto: null, endereco: "Rua das Flores, 210", escrito: "O banco da praça está quebrado" };
  assert.match(textoPronto(p), /O que eu vi: O banco da praça está quebrado\.\n\nO endereço é: Rua das Flores, 210\.$/);
  assert.deepEqual(falta(p), []);
});
test("um ponto em outra cidade é percebido, e perto da divisa não", () => {
  const quadrado = [[0, 0, 100, 0, 100, 100, 0, 100, 0, 0]];
  assert.equal(foraDe(quadrado, [50, 50]), false);
  assert.equal(foraDe(quadrado, [115, 50]), false);   // o contorno é simples: até uns 2 quilômetros, não dá para saber
  assert.equal(foraDe(quadrado, [130, 50]), true);
  assert.equal(foraDe([...quadrado, [200, 0, 240, 0, 240, 40, 200, 40, 200, 0]], [220, 20]), false);   // a cidade pode ter dois pedaços
});
test("a obra da lista entra com o nome dela", () => {
  assert.match(textoPronto({ tipo: "obra", obra: "Creche do Centro", ponto }), /^A obra "Creche do Centro" está parada, no lugar marcado no mapa\. Peço a volta da obra/);
  assert.equal(nomeDoCaso({ tipo: "obra", obra: "Creche do Centro" }), "Creche do Centro");
});
test("cada problema tem quatro casos ou nenhum, para os botões ficarem dois a dois", () => {
  for (const [tipo, t] of Object.entries(TIPOS)) {
    assert.ok([0, 4].includes(t.casos.length), tipo);
    for (const [nome, frase] of [...t.casos, t.geral]) { assert.ok(nome.length <= 30, nome); assert.match(frase, /^\p{Lu}.*[^.]$/u); }
  }
});
test("só há número quando o problema tem área certa e ela chega a R$ 1 de cada R$ 100", () => {
  const d = { ano: 2025, areas: [{ cod: "15", id: "ruas", nome: "Ruas, praças e obras", n: 9 }, { cod: "outras", id: "outras", nome: "Outras", n: 5 }], outras: [{ cod: "17", id: "agua", nome: "Água e esgoto", n: 2, v: "R$ 3 mi" }, { cod: "26", id: "transporte", nome: "Transporte", n: 0, v: "R$ 9 mil" }], abertas: { ruas: { fala: "ruas, praças e obras", v: "R$ 434,8 mi" } } };
  assert.deepEqual(gastoDaArea("rua", d), { n: 9, v: "R$ 434,8 mi", fala: "ruas, praças e obras", ano: 2025 });
  assert.deepEqual(gastoDaArea("agua", d), { n: 2, v: "R$ 3 mi", fala: "água e esgoto", ano: 2025 });
  for (const tipo of ["onibus", "luz", "lixo", "obra", "outra", "posto"]) assert.equal(gastoDaArea(tipo, d), null, tipo);
  assert.equal(gastoDaArea("rua", null), null);
});
test("a rua mais perto do ponto é a que passa por ele, e não a de longe", () => {
  const ruas = [{ nome: "Rua do Norte", l: [[-48.28, -18.9170], [-48.27, -18.9170]] }, { nome: "Rua do Ponto", l: [[-48.28, -18.91785], [-48.27, -18.91785]] }, { nome: undefined, l: [[-48.28, -18.917817], [-48.27, -18.917817]] }];
  assert.equal(ruaPerto(ruas, ponto), "Rua do Ponto");
  assert.equal(ruaPerto(ruas.slice(0, 1), ponto), "");
  assert.equal(ruaPerto([], ponto), "");
});
test("o endereço do ponto vem na ordem que os mapas esperam: latitude e depois longitude", () => assert.equal(noMapa([-43.2, -22.9]), "https://maps.google.com/?q=-22.900000,-43.200000"));
