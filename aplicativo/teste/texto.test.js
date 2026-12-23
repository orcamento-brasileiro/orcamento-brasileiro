import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { curto, nomeMes, paraQue, procurar, quemRecebeu } from "../src/texto.js";

const s = (t) => t.replaceAll("\u00a0", " ");
const cidades = JSON.parse(readFileSync(new URL("../src/cidades.json", import.meta.url)));

test("valores curtos", () => {
  assert.equal(s(curto(2163084)), "R$ 2,2 milhões");
  assert.equal(s(curto(1000000)), "R$ 1 milhão");
  assert.equal(s(curto(1949999)), "R$ 1,9 milhão");
  assert.equal(s(curto(999600)), "R$ 1 milhão");
  assert.equal(s(curto(275780)), "R$ 276 mil");
  assert.equal(s(curto(534)), "R$ 534");
  assert.equal(s(curto(2.5e9)), "R$ 2,5 bilhões");
});

test("mês com e sem ano", () => {
  assert.equal(nomeMes("2026-12", 2026), "dezembro");
  assert.equal(nomeMes("2025-03", 2026), "março de 2025");
});

test("para que é e quem recebeu", () => {
  assert.equal(paraQue({ para: "Postos de saúde" }), "Postos de saúde");
  assert.equal(paraQue({ pedido: "varios", tipo: "Pix" }), "Emenda Pix, com vários usos planejados");
  assert.equal(paraQue({ area: "Cultura" }), "Para a área de cultura");
  assert.equal(quemRecebeu({ grupo: "Prefeitura" }, "MG"), "a prefeitura");
  assert.equal(quemRecebeu({ grupo: "Prefeitura" }, "DF"), "o governo do Distrito Federal");
});

test("busca sem acento, da maior para a menor, e Brasília com o código certo", () => {
  assert.deepEqual(procurar(cidades, "uberl")[0], ["Uberlândia", "MG", 3170206]);
  assert.equal(procurar(cidades, "sao p")[0][0], "São Paulo");
  assert.deepEqual(procurar(cidades, "brasilia")[0], ["Brasília", "DF", 5300108]);
  assert.equal(procurar(cidades, "  ").length, 0);
  assert.equal(cidades.length, 5570);
});
