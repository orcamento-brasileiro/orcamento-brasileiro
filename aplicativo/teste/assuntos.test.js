import test from "node:test";
import assert from "node:assert/strict";
import { ASSUNTOS, paraVoce } from "../src/assuntos.js";

const UFS = { MG: "Minas Gerais", DF: "Distrito Federal" };
const uberlandia = { nome: "Uberlândia", uf: "MG", ibge: 3170206 }, tudo = ["cidade", "estado", "uniao"];

test("sem escolher nada, os três lugares com os quatro assuntos mais comuns", () => {
  const p = paraVoce(uberlandia, { assuntos: [], lugares: tudo }, UFS, 2025);
  assert.deepEqual(p.map((x) => x.nome), ["Uberlândia", "Minas Gerais", "Governo federal"]);
  assert.deepEqual(p.map((x) => x.endereco), ["/cidades/mg/uberlandia/", "/estados/mg/", "/explorer"]);
  assert.ok(p.every((x) => x.botoes.length === 4));
  assert.deepEqual(p[0].botoes[0], ["Saúde", "/cidades/mg/uberlandia/#saude", "saude"]);
  assert.deepEqual(p[2].botoes[0], ["Saúde", "/explorer?ano=2025&f=funcao:10&por=subfuncao&refin=0", "saude"]);
});

test("só o que a pessoa escolheu", () => {
  const p = paraVoce(uberlandia, { assuntos: ["obras"], lugares: ["uniao"] }, UFS);
  assert.deepEqual(p, [{ lugar: "uniao", nome: "Governo federal", endereco: "/explorer", botoes: [["Obras", "/obras", "obras"]] }]);
});

test("Brasília não tem estado à parte, e sem cidade sobra o governo federal", () => {
  assert.deepEqual(paraVoce({ nome: "Brasília", uf: "DF", ibge: 5300108 }, { assuntos: [], lugares: tudo }, UFS).map((x) => x.lugar), ["cidade", "uniao"]);
  assert.deepEqual(paraVoce(null, { assuntos: [], lugares: ["cidade", "estado"] }, UFS).map((x) => x.lugar), ["uniao"]);
});

test("a página da cidade com endereço próprio é respeitada, e todo assunto existe nos três lugares", () => {
  assert.equal(paraVoce({ ...uberlandia, caminho: "/cidades/mg/outra" }, { assuntos: [], lugares: ["cidade"] }, UFS)[0].endereco, "/cidades/mg/outra/");
  assert.ok(ASSUNTOS.every((a) => a.length === 5 && a.slice(2).every(([nome, onde]) => nome && /^[#/]/.test(onde))));
});
