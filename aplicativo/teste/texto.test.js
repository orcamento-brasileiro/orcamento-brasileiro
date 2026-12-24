import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { caminho } from "../src/dados.js";
import { procurar } from "../src/texto.js";

const cidades = JSON.parse(readFileSync(new URL("../src/cidades.json", import.meta.url)));

test("busca sem acento, da maior para a menor, e Brasília com o código certo", () => {
  assert.deepEqual(procurar(cidades, "uberl")[0], ["Uberlândia", "MG", 3170206]);
  assert.equal(procurar(cidades, "sao p")[0][0], "São Paulo");
  assert.deepEqual(procurar(cidades, "brasilia")[0], ["Brasília", "DF", 5300108]);
  assert.equal(procurar(cidades, "  ").length, 0);
  assert.equal(cidades.length, 5570);
});

test("o endereço da cidade é o do site", () => {
  assert.equal(caminho(["Uberlândia", "MG", 3170206]), "/cidades/mg/uberlandia");
  assert.equal(caminho(["Alta Floresta D'Oeste", "RO", 1100015]), "/cidades/ro/alta-floresta-d-oeste");
  assert.equal(caminho(["Outra", "SP", 1, "/cidades/sp/outra-coisa"]), "/cidades/sp/outra-coisa");
});
