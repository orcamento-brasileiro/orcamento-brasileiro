// O modelo de linguagem só aparece se o que ele escreveu está nos dados.
import assert from "node:assert/strict";
import { test } from "node:test";
import { comModelo, confere, escolhido, NENHUMA, numeros, PAPO, pedidoDeEscolha } from "../src/modelo.js";

const FATOS = "Cidade (MG), 2025. Quanto vai para a saúde?\nDe cada R$ 100 da prefeitura, R$ 30 vão para a saúde. Foram R$ 1,4 bilhão em 2025. Em 2024, eram R$ 1,3 bi. O gasto cresceu 5,2%.";
test("o número vale com a unidade dele", () => {
  assert.deepEqual(numeros("R$ 1,4 bilhão, R$ 1.200 e 5,2%"), ["1,4 bi", "1200", "5,2 %"]);
  assert.deepEqual(numeros("<b>R$\u00a01,4\u00a0bi</b>"), ["1,4 bi"]);
});
test("a frase com os números dos dados passa", () => {
  assert.ok(confere("Em 2025, foram R$ 1,4 bi para a saúde: R$ 30 de cada R$ 100.", FATOS));
  assert.ok(confere("O gasto com saúde cresceu 5,2% e chegou a R$ 1,4 bilhão.", FATOS));
});
test("número trocado, unidade trocada, conta feita e rumo inventado não passam", () => {
  for (const f of ["Foram R$ 1,5 bi em 2025.", "Foram R$ 1,4 milhão em 2025.", "Foram R$ 1,4 bi, cem milhões a mais.", "O gasto caiu em 2025.", "É quase um terço do dinheiro.", "Cada morador recebeu 2 mil reais.", "É a melhor saúde do estado.", "O dinheiro foi desviado.", "Vote em quem cuida da saúde.", "Veja em https://exemplo.com.", ""]) assert.ok(!confere(f, FATOS), f);
});
const lido = { faz: "opcoes", tema: "saude", temas: [], onde: { lugar: null, dito: false } }, telas = [["Quanto vai para a saúde", "saude"], ["Quanto ele deve?", "divida"]];
test("a escolha só vale se está na lista, e o lugar dito pela pessoa manda", () => {
  assert.equal(escolhido({ tela: "Quanto ele deve?", lugar: "o Brasil" }, telas, lido).tema, "divida");
  assert.equal(escolhido({ tela: "Quanto ele deve?", lugar: "o Brasil" }, telas, lido).onde.lugar, "brasil");
  assert.equal(escolhido({ tela: "Quanto ele deve?", lugar: "o Brasil" }, telas, { ...lido, onde: { lugar: "cidade", dito: true } }).onde.lugar, "cidade");
  assert.equal(escolhido({ tela: "Outra coisa" }, telas, lido), null);
  assert.equal(escolhido({ tela: NENHUMA }, telas, lido).tema, "n:sem-dado");
  assert.equal(escolhido({ tela: PAPO }, telas, lido).tema, "n:papo");
});
test("se ela continua o assunto, o lugar é o de antes", () => assert.equal(escolhido({ tela: "Quanto ele deve?", lugar: "não disse" }, telas, lido, { tema: "saude", onde: { lugar: "estado", dito: true } }).onde.lugar, "estado"));
test("o pedido leva a conversa e a lista fechada", () => {
  const p = pedidoDeEscolha("e no estado?", telas, [["quanto vai pra saúde?", "<b>R$ 30</b> de cada R$ 100"]]);
  assert.match(p.texto, /Aplicativo: R\$ 30 de cada/);
  assert.deepEqual(p.campos[0][1], ["Quanto vai para a saúde", "Quanto ele deve?", NENHUMA, PAPO]);
});
test("com erro, ou com número inventado, fica a resposta do programa", async () => {
  assert.equal(await comModelo(async () => ({ erro: "x" })).contar("quanto?", FATOS), null);
  assert.equal(await comModelo(async () => { throw Error("x"); }).escolher("quanto?", telas, lido, []), null);
  assert.equal(await comModelo(async () => ({ texto: "Foram R$ 9 bi." })).contar("quanto?", FATOS), null);
  assert.equal(await comModelo(async () => ({ texto: "Foram **R$ 1,4 bi** em 2025." })).contar("quanto?", FATOS), "Foram R$ 1,4 bi em 2025.");
});
test("o modelo ainda não escolhe nem escreve: falta medir, e só os números não garantem o sentido", async () => {
  const { CONTA, ESCOLHE } = await import("../src/modelo.js");
  assert.deepEqual([CONTA, ESCOLHE], [false, false]);
  assert.ok(confere("Sim, a cidade é perigosa: foram 73 mortes em 2024.", "Em 2024, 73 mortes, 47% abaixo das parecidas."));   // passa na conferência, e é por isso que fica desligado
});
