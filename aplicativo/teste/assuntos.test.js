import test from "node:test";
import assert from "node:assert/strict";
import { aberturas, ASSUNTOS, COMUNS, escolhidos, lugares } from "../src/assuntos.js";

const UFS = { MG: "Minas Gerais", DF: "Distrito Federal" };
const uberlandia = { nome: "Uberlândia", uf: "MG", ibge: 3170206 }, brasilia = { nome: "Brasília", uf: "DF", ibge: 5300108 };

test("o Início mostra só o que a pessoa escolheu, ou os quatro mais comuns", () => {
  assert.deepEqual(escolhidos({ assuntos: [] }).map(([cod]) => cod), COMUNS);
  assert.deepEqual(escolhidos({ assuntos: ["contas", "obras"] }).map(([cod]) => cod), ["obras", "contas"]);   // na ordem de sempre
});

test("os lugares inteiros: a cidade, o estado e o país", () => {
  assert.deepEqual(lugares(uberlandia, UFS).map((l) => [l.nome, l.tipo, l.endereco]), [["Uberlândia", "cidade", "#/dinheiro"], ["Minas Gerais", "estado", "#/estado/dinheiro"], ["Brasil", "país", "#/brasil/dinheiro"]]);
  assert.deepEqual(lugares(brasilia, UFS).map((l) => [l.nome, l.tipo]), [["Brasília", "cidade e estado"], ["Brasil", "país"]]);
  assert.deepEqual(lugares(null, UFS).map((l) => l.lugar), ["uniao"]);
});

test("cada assunto abre no lugar certo", () => {
  assert.deepEqual(aberturas("saude", uberlandia, UFS).map((l) => l.endereco), ["#/area/saude", "#/estado/area/saude", "#/brasil/area/saude"]);
});

test("em Brasília as telas são daqui, e alguns assuntos ficam noutro endereço", () => {
  const em = (cod) => aberturas(cod, brasilia, UFS).map((l) => l.endereco);
  assert.deepEqual([em("saude")[0], em("impostos")[0], em("contas")[0]], ["#/area/saude", "#/p/impostos", "#/cap/contas"]);
  assert.ok(ASSUNTOS.every(([cod]) => em(cod).length === 2 && !em(cod).some((onde) => onde.startsWith("#/estado"))));
  assert.match(aberturas("salarios", brasilia, UFS)[0].ve, /governo do DF/);
});

test("todo assunto existe nos três lugares, dentro do aplicativo", () => {
  assert.ok(ASSUNTOS.every((a) => a.length === 5 && a.slice(2).every(([ve, onde]) => ve && onde.startsWith("#/"))));
  assert.ok(ASSUNTOS.every((a) => a[4][1].startsWith("#/brasil/")));   // o governo federal também é uma tela daqui: nada leva ao site
});
