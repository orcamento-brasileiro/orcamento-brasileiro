// As perguntas guardadas: cada uma continua sendo do lugar em que foi guardada, mesmo quando a pessoa troca de cidade.
import assert from "node:assert/strict";
import test from "node:test";

globalThis.location ??= { hash: "" };
globalThis.addEventListener ??= () => {};
const { daqui, fixa, guardadas } = await import("../src/guardar.js");
const { linha } = await import("../src/guardadas.js");
const { lugarDe } = await import("../src/lugar.js");
const cuiaba = { nome: "Cuiabá", uf: "MT", ibge: 5103403, caminho: "/cidades/mt/cuiaba" }, recife = { nome: "Recife", uf: "PE", ibge: 2611606, caminho: "/cidades/pe/recife" };
const achar = (qual) => [cuiaba, recife].find((c) => c.uf === qual || String(c.ibge) === qual);
const ida = (rota, c) => fixa(rota, lugarDe(rota, c, achar)[0]);

test("o endereço guardado diz de que lugar é a pergunta", () => {
  assert.equal(ida("#/p/divida", cuiaba), "#/de/5103403/p/divida");
  assert.equal(ida("#/estado/p/obras-paradas", cuiaba), "#/uf/MT/p/obras-paradas");
  assert.equal(ida("#/brasil/p/juros", cuiaba), "#/brasil/p/juros");
  assert.equal(ida("#/de/2611606/area/saude/mudou", cuiaba), "#/de/2611606/area/saude/mudou");
});
test("com a mesma cidade, a guardada abre nas telas de sempre", () => {
  for (const rota of ["#/p/divida", "#/estado/p/obras-paradas", "#/brasil/p/juros", "#/de/2611606/p/divida"]) assert.equal(daqui(ida(rota, cuiaba), cuiaba), rota);
});
test("quem trocou de cidade, ou não tem uma, ainda vê a de antes", () => {
  for (const c of [recife, null]) {
    const [cidade, resto] = lugarDe(daqui("#/de/5103403/p/divida", c), c, achar), [estado] = lugarDe(daqui("#/uf/MT/p/obras-paradas", c), c, achar);
    assert.deepEqual([cidade.ibge, cidade.outra, resto], [5103403, true, ["p", "divida"]]);
    assert.deepEqual([estado.ibge, estado.raiz, estado.outra, estado.tudo], [51, "#/uf/MT/", true, "Tudo sobre Mato Grosso"]);
  }
});
test("o estado que tem o nome da capital diz que é o estado", () => {
  const santos = { nome: "Santos", uf: "SP", ibge: 3548500, caminho: "/cidades/sp/santos" }, [estado] = lugarDe("#/uf/SP/tudo", cuiaba, () => santos);
  assert.equal(estado.tudo, "Tudo sobre o estado de São Paulo");
});
test("o que está gravado errado não derruba a tela", () => {
  const antes = globalThis.localStorage;
  for (const [valor, quantas] of [["{}", 0], ["não é json", 0], ["[null,{\"p\":1}]", 0], ["[{\"rota\":\"#/p/divida\"}]", 1]]) {
    Object.defineProperty(globalThis, "localStorage", { value: { getItem: () => valor }, configurable: true, writable: true });
    assert.equal(guardadas().length, quantas, valor);
  }
  Object.defineProperty(globalThis, "localStorage", { value: antes, configurable: true, writable: true });
});
test("o número guardado há muito tempo não aparece na lista", () => {
  const g = { rota: "#/de/5103403/p/divida", p: "A prefeitura deve?", onde: "Cuiabá (MT)", r: "R$ 20 de cada <b>", quando: 1e12 };
  assert.match(linha(g, cuiaba, 1e12 + 864e5), /href="#\/p\/divida"[\s\S]*Cuiabá \(MT\): R\$ 20 de cada &lt;b&gt;/);
  const velha = linha(g, recife, 1e12 + 100 * 864e5);
  assert.match(velha, /href="#\/de\/5103403\/p\/divida"[\s\S]*Cuiabá \(MT\)<\/small>/);
});
