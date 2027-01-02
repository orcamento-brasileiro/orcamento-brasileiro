// O mapa que se navega (src/terra.js) e o que ele diz (src/mapas.js). Aqui não há tela: só as contas.
import assert from "node:assert/strict";
import test from "node:test";
import { nomesDasFaixas } from "../src/malha.js";

globalThis.location ??= { hash: "" };
globalThis.addEventListener ??= () => {};
const { comZoom, emGraus, mundo, nivelDe, zoomDe } = await import("../src/terra.js");
const { corDoNumero, emOrdem, faixasDe, TEMAS } = await import("../src/mapas.js");
const limpo = (t) => t.replaceAll("\u00a0", " ");

test("longitude e latitude viram a medida do mapa e voltam ao mesmo lugar", () => {
  for (const p of [[-48.2772, -18.9186], [-60.67, 2.82], [-53.46, -33.69], [-34.8, -7.1]]) {
    emGraus(...mundo(...p)).forEach((v, i) => assert.ok(Math.abs(v - p[i]) < 1e-9, `${p}`));
  }
});
test("o mapa das ruas fica do mesmo tamanho que o de cima", () => {
  // No mapa das ruas, o mundo inteiro tem 512 pontos no zero e dobra a cada número; no de cima, `s` pontos por milésimo de grau.
  for (const s of [0.5, 2, 30, 400]) {
    assert.ok(Math.abs((512 * 2 ** zoomDe(s)) / 360 / (s * 1000) - 1) < 1e-9);
    assert.ok(Math.abs(comZoom(zoomDe(s)) / s - 1) < 1e-9);
  }
});
test("de longe o mapa é dos estados; depois, das cidades; de perto, das ruas", () => {
  assert.deepEqual([0.0085, 0.03, 0.3, 2].map(nivelDe), [0, 1, 1, 2]);
});
test("a cor muda na faixa certa, e sem número o lugar fica sem cor", () => {
  assert.deepEqual(nomesDasFaixas([60, 70, 80]), ["até 60", "61 a 70", "71 a 80", "81 ou mais"]);
  const t = TEMAS.saude, cores = [21, 22, 25, 29].map((v) => corDoNumero(t, "mun", v));
  assert.equal(new Set(cores).size, 4);
  assert.equal(corDoNumero(t, "mun", 24), cores[1]);
  for (const v of [null, undefined]) assert.ok(!cores.includes(corDoNumero(t, "mun", v)));
  assert.notEqual(corDoNumero(t, "mun", 0), corDoNumero(t, "mun", null));   // zero é um número
  for (const [nome, um] of Object.entries(TEMAS)) for (const tipo of ["uf", "mun"]) assert.equal(faixasDe(um, tipo).length, 4, `${nome} ${tipo}`);
});
test("a lista vai do maior para o menor, e quem não tem o número fica fora dela", () => {
  const linha = (saude, nota) => [20, 10, 5, 60, 5, saude, 20, 0, 1.5e6, nota, 7];
  const d = { uf: { MG: { saude: 24 }, SP: { saude: 27 }, DF: { saude: null } }, mun: { 3170206: linha(30, 851), 3106200: linha(31, null), 3118601: linha(null, 700) } };
  assert.deepEqual(emOrdem(d, "saude", "MG").map((l) => l.slice(1, 3)), [["Belo Horizonte", 31], ["Uberlândia", 30]]);
  assert.deepEqual(emOrdem(d, "nota", "MG").map((l) => l[1]), ["Uberlândia", "Contagem"]);
  assert.deepEqual(emOrdem(d, "saude", "").map((l) => l[0]), ["SP", "MG"]);
  assert.equal(emOrdem(d, "origem", "MG")[0][2], 35);   // do estado, de Brasília e do fundo das escolas
});
test("o número é escrito como se fala", () => {
  assert.equal(TEMAS.nota.mostra(851), "8,5");
  assert.equal(TEMAS.nota.mostra(675), "6,8");
  assert.equal(limpo(TEMAS.emendas.mostra(67089283, null)), "R$ 67 milhões");
  assert.equal(TEMAS.emendas.mostra(0, null), "nada");
  assert.equal(limpo(TEMAS.saude.mostra(0)), "menos de R$ 1");
});
