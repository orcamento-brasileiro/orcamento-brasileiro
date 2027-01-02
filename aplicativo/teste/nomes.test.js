// O acento que a fonte não traz: node --test
import assert from "node:assert/strict";
import test from "node:test";
import { acentuar, nomeDeEntidade, nomeDoLugar } from "../scripts/nomes.mjs";

test("o nome da entidade fica como a pessoa escreveria", () => {
  assert.equal(nomeDeEntidade("FUNDACAO DE ASSISTENCIA ESTUDO E PESQUISA DE UBERLANDIA", "Uberlândia"), "Fundação de Assistência Estudo e Pesquisa de Uberlândia");
  assert.equal(nomeDeEntidade("SPDM - ASSOCIACAO PAULISTA PARA O DESENVOLVIMENTO DA MEDICINA"), "SPDM");
  assert.equal(nomeDeEntidade("FUNDACAO HOSPITALAR SAO FRANCISCO DE ASSIS - FHSFA"), "Fundação Hospitalar São Francisco de Assis");
});
test("a palavra que tem outra leitura sem acento não muda", () => {
  assert.equal(nomeDeEntidade("ASSOCIACAO DE PAIS E AMIGOS DOS EXCEPCIONAIS"), "Associação de Pais e Amigos dos Excepcionais");
  assert.equal(acentuar("UBS Jardim Brasilia II"), "UBS Jardim Brasília II");
});
test("o nome do posto e o da escola ficam como estão na placa", () => {
  assert.equal(nomeDoLugar("UBSF SHOPPING PARK VII", "Uberlândia"), "UBSF Shopping Park VII");
  assert.equal(nomeDoLugar("UPA 24H DA ZONA SUL"), "UPA 24H da Zona Sul");
});
