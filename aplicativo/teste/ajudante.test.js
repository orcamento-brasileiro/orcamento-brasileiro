// O ajudante (src/entende.js e responde.js): o que a frase pede e a resposta com os nossos números. Os dados daqui são inventados e pequenos; a medida de acerto com perguntas de verdade é outra
// (teste/ajudante/medir.mjs).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

globalThis.location ??= { hash: "" };
globalThis.addEventListener ??= () => {};
const ler = (a) => JSON.parse(readFileSync(new URL(a, import.meta.url), "utf8"));
const { abrirModelo, continua, entender } = await import("../src/entende.js");
const { noAnoPedido, responder } = await import("../src/responde.js");
const { ACOES, COMUNS, NAO } = await import("../src/sabe.js");

const cidades = ler("../src/cidades.json"), modelo = abrirModelo(ler("../src/ajudante.json"));
const achar = (q) => { const k = cidades.find((o) => o[1] === q || String(o[2]) === String(q)); return k && { nome: k[0], uf: k[1], ibge: k[2], caminho: "" }; };
const c = achar("3170206"), politicos = [["Fulano Exemplo de Tal", "Deputado federal", "fulano-exemplo"]];
const le = (frase, cidade = c) => entender(frase, { cidades, c: cidade, modelo, comuns: COMUNS, politicos });
const pilha = { ano: 2025, total: "R$ 9", areas: [{ cod: "10", id: "saude", nome: "Saúde", n: 30 }], abertas: { saude: { cod: "10", nome: "Saúde", fala: "a saúde", n: 30, v: "R$ 7,7 mi" } } };
const tudo = { ano: 2025, capitulos: [], perguntas: {
  saude: { p: "Saúde", r: ["<b>R$ 30</b> de cada R$ 100"] },
  divida: { p: "A prefeitura deve muito?", r: ["Em 2025, devia <b>R$ 5,5 milhões</b>."] },
  seguranca: { p: "A cidade é violenta?", r: ["Em 2024, <b>3 moradores</b>."], b: [{ t: "medida", n: "Homicídios, 2024", l: [] }, { t: "anos", n: "Ano a ano, a cada 100 mil", l: [[2019, "11,7"]] }] } } };
const arquivo = async (tipo) => (tipo === "tudo" ? tudo : tipo === "" ? pilha : null);
const responde = (r, antes) => responder(r, c, { arquivo, achar }, antes);
const texto = (r) => r.texto.join(" ").replace(/<[^>]*>/g, "").replaceAll("\u00a0", " ");

test("todo código do modelo está na lista fechada", () => {
  const temas = ler("../src/ajudante.json").temas;
  for (const t of temas) assert.ok(COMUNS[t] || t.startsWith("b:") || ACOES[t] || NAO[t] || ACOES[t.slice(2)] || NAO[t.slice(2)], t);
});
test("a pergunta sobre um gasto responde com o número da tela, e o botão abre essa tela", async () => {
  const r = await responde(le("quanto a prefeitura gasta com saúde?"));
  assert.match(texto(r), /^R\$ 30 de cada R\$ 100 da prefeitura vão para a saúde\. Foram R\$ 7,7 mi em 2025\.$/);
  assert.equal(r.rota, "#/area/saude");
});
test("“e no estado?” continua no mesmo assunto; sozinha, não abre nada", () => {
  const antes = le("quanto a prefeitura gasta com saúde?"), r = continua(le("e no estado?"), antes);
  assert.deepEqual([r.tema, r.onde.lugar, r.faz], ["saude", "estado", "abrir"]);
  assert.notEqual(continua(le("e no estado?"), undefined).faz, "abrir");
});
test("a barra de cada R$ 100 só aparece quando a resposta fala dela", async () => {
  assert.match((await responde(le("quanto a prefeitura gasta com saúde?"))).cartao, /class="cem"/);
  const comGasto = { ...pilha, abertas: { ...pilha.abertas, seguranca: { cod: "06", nome: "Segurança", fala: "a segurança", n: 19, v: "R$ 1 mi" } } };
  const r = await responder(le("homicídios em 2019"), c, { arquivo: async (t) => (t === "tudo" ? tudo : t === "" ? comGasto : null), achar });
  assert.doesNotMatch(r.cartao, /class="cem"/);
});
test("depois de uma dúvida, a continuação também pergunta", () => {
  const antes = { ...le("quanto a prefeitura gasta com saúde?"), faz: "opcoes" };
  assert.equal(continua(le("e em 2022?"), antes).faz, "opcoes");
});
test("o ano pedido: o do gráfico, com o nome da conta; sem ele, diz que não tem", async () => {
  assert.match(texto(await responde(le("homicídios em 2019"))), /^Homicídios em 2019: 11,7 a cada 100 mil\.$/);
  assert.match(texto(await responde(le("a prefeitura deve muito em 2016?"))), /^De 2016, esse número eu não tenho\. O mais novo é este: Em 2025/);
  assert.equal(noAnoPedido({ id: "x", p: "?", r: [], b: [] }, 2010, 2025, null), null);
});
test("não diz em quem votar, nem responde o que não tem", async () => {
  const voto = await responde(le("em quem eu devo votar pra prefeito?"));
  assert.match(texto(voto), /^Eu não digo em quem votar\./);
  assert.ok(!voto.cartao);
  assert.match(texto(await responde({ ...le("x"), faz: "nao", tema: "n:sem-dado" })), /^Isso eu não sei\./);
});
test("nome de mais de uma cidade: pergunta qual", async () => {
  const r = await responde(le("quanto Bonito gasta com educação"));
  assert.ok(r.cidades.length > 1 && r.cidades.every((k) => k.nome === "Bonito"));
});
test("“São Paulo” é o estado; “São Paulo capital”, a cidade", () => {
  assert.equal(le("quanto são paulo gasta com saúde").onde.lugar, "uf");
  assert.equal(le("quanto são paulo capital gasta com saúde").onde.cidade?.ibge, 3550308);
});
test("trocar de cidade pede o sim; guardar só guarda a última resposta", async () => {
  assert.equal((await responde(le("troca pra São Paulo capital"))).trocar.ibge, 3550308);
  assert.ok(!(await responde(le("guarda isso"))).guardar);
  const antes = await responde(le("quanto a prefeitura gasta com saúde?"));
  assert.equal((await responde(le("guarda isso"), antes)).guardar.rota, "#/area/saude");
});
test("político: abre a página dele no site, sem número nem opinião", async () => {
  const r = await responde(le("fulano exemplo de tal"));
  assert.match(r.cartao, /\/politicos\/fulano-exemplo\//);
  assert.ok(!/R\$/.test(texto(r)));
});
test("sem internet, não inventa: diz que não abriu", async () => {
  assert.ok((await responder(le("quanto a prefeitura gasta com saúde?"), c, { arquivo: async () => null, achar })).rede);
});
test("nenhum texto fixo do ajudante traz número de conta pública", () => {
  for (const a of ["../src/responde.js", "../src/ajudante.js"]) assert.ok(!/R\$[\s\u00a0]?\d[\d.,]*\s?(?:mil|mi|bi|tri)/.test(readFileSync(new URL(a, import.meta.url), "utf8")), a);
});
