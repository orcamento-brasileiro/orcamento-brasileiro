import test from "node:test";
import assert from "node:assert/strict";
import { ASSUNTOS, COMUNS, paraVoce } from "../src/assuntos.js";

const UFS = { MG: "Minas Gerais", DF: "Distrito Federal" };
const uberlandia = { nome: "Uberlândia", uf: "MG", ibge: 3170206 }, tudo = ["cidade", "estado", "uniao"];

test("sem escolher nada, os três lugares com os quatro assuntos mais comuns", () => {
  const p = paraVoce(uberlandia, { assuntos: [], lugares: tudo }, UFS, 2025);
  assert.deepEqual(p.map((x) => x.nome), ["Uberlândia", "Minas Gerais", "Governo federal"]);
  assert.deepEqual(p.map((x) => x.endereco), ["#/dinheiro", "/estados/mg/", "/explorer"]);
  assert.ok(p.every((x) => x.botoes.length === 4));
  assert.deepEqual(p[0].botoes.map(([, , cod]) => cod), COMUNS);   // os que "O que você quer ver?" mostra marcados
  assert.deepEqual(p[0].botoes[0], ["Saúde", "#/area/saude", "saude"]);
  assert.deepEqual(p[1].botoes[0], ["Saúde", "/estados/mg/#saude", "saude"]);
  assert.deepEqual(p[2].botoes[0], ["Saúde", "/explorer?ano=2025&f=funcao:10&por=subfuncao&refin=0", "saude"]);
});

test("só o que a pessoa escolheu", () => {
  const p = paraVoce(uberlandia, { assuntos: ["obras"], lugares: ["uniao"] }, UFS);
  assert.deepEqual(p, [{ lugar: "uniao", nome: "Governo federal", endereco: "/explorer", botoes: [["Obras", "/obras", "obras"]] }]);
});

test("a página de Brasília é a do site, cada assunto na sua parte", () => {
  const [p] = paraVoce({ nome: "Brasília", uf: "DF", ibge: 5300108, caminho: "/cidades/df/brasilia" }, { assuntos: [], lugares: ["cidade"] }, UFS);
  assert.equal(p.endereco, "/cidades/df/brasilia/");
  assert.deepEqual(p.botoes.map(([, onde]) => onde), ["/cidades/df/brasilia/#saude-g", "/cidades/df/brasilia/#educacao-g", "/cidades/df/brasilia/#de-onde", "/cidades/df/brasilia/#contas"]);
});

test("Brasília não tem estado à parte, e sem cidade sobra o governo federal", () => {
  assert.deepEqual(paraVoce({ nome: "Brasília", uf: "DF", ibge: 5300108 }, { assuntos: [], lugares: tudo }, UFS).map((x) => x.lugar), ["cidade", "uniao"]);
  assert.deepEqual(paraVoce(null, { assuntos: [], lugares: ["cidade", "estado"] }, UFS).map((x) => x.lugar), ["uniao"]);
});

test("todo assunto existe nos três lugares", () => {
  assert.ok(ASSUNTOS.every((a) => a.length === 5 && a.slice(2).every(([nome, onde]) => nome && /^[#/]/.test(onde))));
});
