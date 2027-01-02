import test from "node:test";
import assert from "node:assert/strict";
import { cobrou, daPrefeitura, doEstado, em100, emReais, empenhouEm, gente, impostoDaPrefeitura, mediaOuRepasse, recebeu, trocouAsLinhas } from "../scripts/somar.mjs";

const SUS = "1.7.1.3.00.0.0", DO_ESTADO = "1.7.2.3.00.0.0", FNDE = "1.7.1.4.00.0.0", SALARIO = "1.7.1.4.50.0.0", FUNDEB = "1.7.5.1.50.0.0";
const pop = 1000, ano = (porMes) => porMes * pop * 12;   // para escrever em reais por morador por mês

test("a prefeitura entra só com o dinheiro dela", () => {
  assert.deepEqual(daPrefeitura(10, { conta: "", gasto: ano(150), receita: { [SUS]: ano(40), [DO_ESTADO]: ano(10) }, pop }), { v: ano(100), uniao: ano(40), estado: ano(10) });
  assert.deepEqual([mediaOuRepasse(90, 40), mediaOuRepasse(90, 140)], [{ v: 90 }, { v: 140, mais: true }]);   // o que o outro governo mandou, se foi mais do que a média dele
});

test("o salário-educação e o Fundeb contam para quem recebe", () => {
  assert.equal(recebeu(12, { [FNDE]: 50, [SALARIO]: 30, [FUNDEB]: 900 }).uniao, 20);
});

test("sem uma conta que feche, não há número, e sim o porquê", () => {
  const de = (x) => daPrefeitura(10, { conta: "", gasto: ano(150), receita: { [SUS]: ano(40) }, pop, ...x }), por = (x) => de(x).por;
  assert.equal(por({ conta: "conta" }), "conta");
  assert.equal(por({ conta: "duvida" }), "duvida");
  assert.equal(por({ gasto: 0 }), "gasto");
  assert.equal(por({ gasto: undefined }), "gasto");
  const repasse = { por: "repasse", g: ano(150) };   // dá para dizer o que ela gastou, mas não separar o que é dela
  assert.deepEqual(de({ conta: "repasse" }), repasse);
  assert.deepEqual(de({ receita: {} }), { ...repasse, uniao: 0, estado: 0 });
  assert.deepEqual(de({ receita: { [SUS]: ano(3) } }), { ...repasse, uniao: ano(3), estado: 0 });   // menos do que qualquer cidade recebe do SUS
  assert.deepEqual(de({ receita: { [SUS]: ano(160) } }), { ...repasse, uniao: ano(160), estado: 0 });   // o que o governo federal mandou continua valendo para a parte dele
  assert.deepEqual(de({ receita: { [SUS]: ano(600) } }), repasse);   // quatro vezes o que ela gastou: um dos dois números está errado
  assert.equal(por({ receita: { [SUS]: ano(149.8) } }), "repasse");   // dizer que ela não pôs dinheiro dela seria acusar sem prova
});

test("na saúde, a parte pequena demais para ser verdade não aparece", () => {
  const FPM = "1.7.1.1.51.0.0", de = (cod, gasto) => daPrefeitura(cod, { conta: "", gasto: ano(gasto), receita: { [SUS]: ano(40), [FNDE]: ano(40), [FPM]: ano(200) }, pop });   // a lei manda pôr 30
  assert.deepEqual(de(10, 55).v, ano(15));
  assert.deepEqual(de(10, 54), { por: "repasse", g: ano(54), uniao: ano(40), estado: 0 });
  assert.deepEqual(de(12, 54).v, ano(14));   // a regra dos 15% é só da saúde
  const disse = (declarou) => daPrefeitura(10, { conta: "", gasto: ano(70), receita: { [SUS]: ano(40), [FPM]: ano(200) }, pop, declarou });   // pôs 30 de 200
  assert.deepEqual([disse(undefined).v, disse(0.2).v, disse(0.3).por], [ano(30), ano(30), "repasse"]);   // disse ter posto 60: a conta daqui não é a dela
});

test("a parte do estado desconta o que veio da União e das prefeituras, e nunca some calada", () => {
  assert.equal(doEstado(10, { gasto: ano(80), receita: { [SUS]: ano(15), "1.7.3.2.50.0.0": ano(5) }, pop }), 60 * 12);
  assert.throws(() => doEstado(10, { gasto: ano(10), receita: { [SUS]: ano(15) }, pop }), /área 10/);
});

test("salários e compras somam só os elementos deles", () => {
  const linhas = [["3.1.90.11.00", 100], ["3.1.90.04.00", 20], ["3.1.90.01.00", 500], ["3.1.90.13.00", 40], ["3.3.90.39.00", 30], ["4.4.90.51.00", 7], ["3.3.50.00.00", 900], ["3.3.90.46.00", 11]].map(([conta, valor]) => ({ conta, valor }));
  assert.equal(empenhouEm("salarios", linhas), 120);
  assert.equal(empenhouEm("compras", linhas), 37);
});

const ISS = "1.1.1.4.51.1.0", LUZ = "1.2.4.0.00.0.0", ICMS = "1.1.1.4.50.1.0";
test("o imposto é o que se pagou, sem o que foi devolvido ou perdoado", () => {
  assert.equal(cobrou("prefeitura", { [ISS]: 100, [LUZ]: 30, [ICMS]: 999 }, { [ISS]: -5, [LUZ]: 10 }), 125);
  assert.equal(cobrou("estado", { [ISS]: 100, [ICMS]: 999 }, {}), 1099);
});

test("o imposto da prefeitura que não parece certo fica de fora", () => {
  const de = (x) => impostoDaPrefeitura({ conta: "", receita: { [ISS]: ano(100) }, deducoes: {}, antes: [ano(90), ano(70), ano(20)], ...x });
  assert.deepEqual(de({}), { v: ano(100) });
  assert.deepEqual(de({ antes: [0, 0, 0] }), { v: ano(100) });   // sem a conta dos anos anteriores, não há com o que comparar
  assert.deepEqual(de({ antes: [ano(400), ano(350), 0] }), { por: "imposto" });
  assert.deepEqual(de({ antes: [ano(10), ano(12), ano(9)] }), { por: "imposto" });
  assert.deepEqual(de({ antes: [ano(400), ano(350), ano(90)] }), { v: ano(100) });   // um ano parecido basta
  assert.deepEqual(de({ deducoes: { [ISS]: ano(70) } }), { por: "imposto" });
  assert.deepEqual(de({ receita: {} }), { por: "receita" });
  assert.deepEqual(de({ conta: "repasse" }), { por: "receita" });
  assert.deepEqual(de({ conta: "duvida" }), { por: "duvida" });
});

test("de cada R$ 100: as partes dão sempre 100", () => {
  assert.deepEqual(em100([97.4, 57.7, 94.2]), [39, 23, 38]);
  assert.deepEqual(em100([1, 1, 1]), [34, 33, 33]);
  assert.deepEqual(em100([0.1, 300, 700]), [0, 30, 70]);
  for (let a = 1; a < 400; a += 7) for (let b = 1; b < 400; b += 11) assert.equal(em100([a, b, 94.3]).reduce((x, y) => x + y), 100);
});

test("os valores e os moradores por extenso", () => {
  const t = (f, v) => f(v).replaceAll("\u00a0", " ");
  for (const [v, diz] of [[2.276e9, "R$ 2,3 bilhões"], [43.2e9, "R$ 43 bilhões"], [330.4715e9, "R$ 330 bilhões"], [9.96e9, "R$ 10 bilhões"], [1.94e9, "R$ 1,9 bilhão"], [1.96e9, "R$ 2 bilhões"], [999.96e6, "R$ 1 bilhão"], [7.38e12, "R$ 7,4 trilhões"], [85_000, "R$ 85 mil"], [8_500, "R$ 8.500"], [0, "R$ 0"]]) assert.equal(t(emReais, v), diz);
  for (const [v, diz] of [[761_835, "762 mil"], [11_904_961, "11,9 milhões de"], [2_996_899, "3 milhões de"], [1_104_000, "1,1 milhão de"], [999_700, "1 milhão de"], [12_345, "12 mil"], [4_109, "4.109"], [833, "833"]]) assert.equal(t(gente, v), diz);
});

test("o ano inteiro lançado como despesa de anos anteriores não vira salário pequeno", () => {
  const de = (antes) => trocouAsLinhas([["3.1.90.11.00", 100], ["3.1.90.92.00", antes], ["3.1.90.00.00", 900], ["3.3.50.00.00", 900]].map(([conta, valor]) => ({ conta, valor })));
  assert.deepEqual([de(14), de(300)], [false, true]);
});
