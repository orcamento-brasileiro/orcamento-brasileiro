import assert from "node:assert/strict";
import test from "node:test";
import { codigoDoEstado, daCidade, deUf, doEstado, FALAS, lugarDe, oBrasil } from "../src/lugar.js";
import { UFS } from "../src/texto.js";

const cuiaba = { nome: "Cuiabá", uf: "MT", ibge: 5103403, caminho: "/cidades/mt/cuiaba" }, brasilia = { nome: "Brasília", uf: "DF", ibge: 5300108, caminho: "/cidades/df/brasilia" };

test("o mesmo endereço na cidade e no estado dela", () => {
  const [c, resto] = lugarDe("#/area/saude", cuiaba), [e, doE] = lugarDe("#/estado/area/saude/muito", cuiaba);
  assert.deepEqual([c.raiz, c.ibge, c.fala.quem, resto], ["#/", 5103403, "a prefeitura", ["area", "saude"]]);
  assert.deepEqual([e.raiz, e.ibge, e.nome, e.caminho, doE], ["#/estado/", 51, "Mato Grosso", "/estados/mt", ["area", "saude", "muito"]]);
  assert.equal(codigoDoEstado(5103403), 51);
});
test("Brasília é uma só: o endereço do estado leva às telas dela", () => {
  const [c, resto] = lugarDe("#/estado/area/saude", brasilia);
  assert.deepEqual([c.raiz, c.ibge, c.fala, resto], ["#/", 5300108, FALAS.df, ["area", "saude"]]);
});
test("sem cidade escolhida não há lugar, e o endereço continua lido", () => {
  assert.deepEqual(lugarDe("#/cidade?comeco", null), [null, ["cidade", "comeco"]]);
});
test("o estado e a cidade de mesmo nome não se confundem", () => {
  const sp = { nome: "São Paulo", uf: "SP", ibge: 3550308, caminho: "/cidades/sp/sao-paulo" };
  assert.deepEqual([daCidade(sp).assina, doEstado(sp).assina, doEstado(sp).em], ["São Paulo (SP)", "Estado de São Paulo", "no estado de São Paulo"]);
});
test("todo estado tem a palavra certa antes do nome", () => {
  assert.equal(Object.keys(UFS).length, 27);
  assert.deepEqual(["BA", "PB", "CE", "RJ", "MG", "MT", "MS", "SC"].map(deUf), ["da Bahia", "da Paraíba", "do Ceará", "do Rio de Janeiro", "de Minas Gerais", "de Mato Grosso", "de Mato Grosso do Sul", "de Santa Catarina"]);
});

test("o governo federal é um lugar também, com ou sem cidade escolhida", () => {
  for (const c of [null, cuiaba, brasilia]) assert.deepEqual(lugarDe("#/brasil/area/saude/mudou", c), [oBrasil, ["area", "saude", "mudou"]]);
  assert.deepEqual([oBrasil.raiz, oBrasil.ibge, oBrasil.fala], ["#/brasil/", "brasil", FALAS.brasil]);
});
