// "Usar onde estou" e o desenho do fundo: node --test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { doBairro, naCidade, recadoDe } from "../src/perto.js";

const LISTA = [["Posto A", "Posto de saúde", "Morumbi", "Rua Um, 10", "(11) 3000-0001", "38407294"], ["Posto B", "Posto de saúde", "Centro", "Rua Dois", "", "38400100"], ["Posto C", "Hospital", "São Jorge", "", "", "38410486"], ["Escola D", "100 alunos", "Centro"]];
const nomes = ({ lugares }) => lugares.map(([n]) => n).join(), cidade = { nome: "Uberlândia", uf: "MG" };

test("o bairro que o telefone diz acha o da lista, mesmo escrito de outro jeito", () => {
  assert.equal(nomes(doBairro(LISTA, { bairro: "centro" })), "Posto B,Escola D");
  assert.equal(nomes(doBairro(LISTA, { bairro: "Jardim Morumbi" })), "Posto A");
  assert.equal(nomes(doBairro(LISTA, { bairro: "Sao Jorge" })), "Posto C");
});
test("sem o bairro na lista, vale o começo do CEP; o CEP único da cidade não diz nada", () => {
  assert.deepEqual([nomes(doBairro(LISTA, { bairro: "Outro", cep: "38407-000" })), doBairro(LISTA, { bairro: "Outro", cep: "38407-000" }).como], ["Posto A", "cep"]);
  assert.equal(nomes(doBairro(LISTA, { bairro: "Outro", cep: "76954-000" })), "");
  assert.equal(nomes(doBairro([["Posto", "", "Zona Rural", "Estrada", "", "76950000"]], { bairro: "Outro", cep: "76950-000" })), "");
  assert.equal(nomes(doBairro(LISTA, {})), "");
});
test("a tela diz o que aconteceu", () => {
  assert.match(recadoDe({ negado: true }, cidade, { como: "" }), /não deixou/);
  assert.match(recadoDe({}, cidade, { como: "" }), /Não deu para saber/);
  assert.match(recadoDe({ cidade: "Araguari", bairro: "Centro" }, cidade, { como: "" }), /Você está em Araguari/);
  assert.match(recadoDe({ desligado: true }, cidade, { como: "" }), /está desligada/);
  assert.match(recadoDe({ cidade: "Uberlândia", estado: "Minas Gerais" }, cidade, { como: "" }), /só disse a cidade/);   // com a posição aproximada, o bairro não vem
  assert.match(recadoDe({ cidade: "Uberlândia", estado: "Goiás", bairro: "Centro" }, cidade, { como: "" }), /Você está em Uberlândia \(Goiás\).*Uberlândia \(Minas Gerais\)/);
  assert.ok(naCidade({ cidade: "Uberlândia", estado: "MG" }, cidade) && naCidade({}, cidade) && !naCidade({ cidade: "Uberlândia", estado: "GO" }, cidade));
  assert.match(recadoDe({ cidade: "UBERLANDIA", bairro: "Centro" }, cidade, { como: "bairro" }), /bairro Centro/);
});
test("quase toda cidade tem contorno, e ele cabe na moldura", () => {
  const ler = (f) => JSON.parse(readFileSync(new URL(f, import.meta.url), "utf8")), d = ler("../src/contornos.json"), cidades = ler("../src/cidades.json"), sem = cidades.filter(([, , ibge]) => !d.mun[ibge]);
  assert.ok(sem.length <= 1, `sem contorno: ${sem.map(([n]) => n)}`);
  assert.equal(Object.keys(d.uf).length, 27);
  for (const [l, a, caminho] of [...Object.values(d.mun), ...Object.values(d.uf)]) {
    assert.ok(Math.max(l, a) <= 121 && /^(M\d+ \d+l[\d -]+z)+$/.test(caminho));
    for (const [, x, y] of caminho.matchAll(/M(\d+) (\d+)/g)) assert.ok(x <= l && y <= a);
  }
});
