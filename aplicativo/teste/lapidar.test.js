// O texto da página da cidade, arrumado para virar uma tela por pergunta: node --test
import assert from "node:assert/strict";
import test from "node:test";
import { lapidar } from "../scripts/lapidar.mjs";

const um = (q) => lapidar({ perguntas: { q: { id: "q", p: "?", r: [], b: [], ...q } } }).perguntas.q;

test("a palavra técnica é explicada na primeira vez, sem repetir a marca que a página já deu", () => {
  assert.deepEqual(um({ r: ["É a mediana. A mediana é a do meio."] }).r, ["É a <g mediana>mediana</g>. A mediana é a do meio."]);
  assert.deepEqual(um({ r: ["A <g mediana>mediana</g> e a mediana."] }).r, ["A <g mediana>mediana</g> e a mediana."]);
});
test("a diferença é a dos dois números da tela", () => {
  const b = [{ t: "medida", l: [["Aqui", "R$\u00a01.819", 100, 1], ["Parecidas", "R$\u00a01.421", 78]], nota: "R$\u00a0397 a mais por morador" }];
  assert.equal(um({ b }).b[0].nota, "R$\u00a0398 a mais por morador");
});
test("some o que só existe no site", () => {
  assert.equal(um({ r: ["O município, que no resto da página chamamos de cidade, tem o o maior salário."] }).r[0], "O município, que aqui chamamos de cidade, tem o maior salário.");
});
