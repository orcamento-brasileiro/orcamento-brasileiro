// Cada pedaço que os programas de scripts/ fazem tem um desenho aqui: node --test
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import test from "node:test";

globalThis.location ??= { hash: "" };
globalThis.addEventListener ??= () => {};
const { comFigura, desenhar, linhaDaLista, numero, TIPOS } = await import("../src/pecas.js"), { lido } = await import("../src/telas.js");

test("todo tipo de pedaço que sai da página tem desenho", () => {
  const federal = readdirSync(new URL("../scripts/federal/", import.meta.url)).filter((f) => f.endsWith(".mjs")).map((f) => `federal/${f}`);
  const fonte = ["converter.mjs", "paginas.mjs", "federal.mjs", ...federal].map((f) => readFileSync(new URL(`../scripts/${f}`, import.meta.url), "utf8")).join("\n");
  const feitos = new Set([...fonte.matchAll(/\bt: "([a-z]+)"/g)].map(([, t]) => t));
  ["legenda", "resp"].forEach((t) => feitos.delete(t));   // viram lista e a resposta da pergunta antes de sair
  assert.deepEqual([...feitos].filter((t) => !TIPOS.includes(t)), []);
});

test("a lista comprida mostra cinco e abre inteira em outra tela; a que o site corta abre pelas emendas", () => {
  const l = Array.from({ length: 20 }, (_, i) => ({ n: `Item <${i}>`, v: String(i) }));
  const html = desenhar([{ t: "lista", l }], () => true, "#/p/postos");
  assert.equal(html.match(/<li/g).length, 5);
  assert.match(html, /href="#\/p\/postos\/lista\/0"/);
  assert.match(html, /Item &lt;0&gt;/);
  const cortada = desenhar([{ t: "lista", l }, { t: "resto", x: "E mais 740 empresas." }], () => true, "#/p/emendas-pagou");
  assert.doesNotMatch(cortada, /lista\/0/);
  assert.match(cortada, /#\/emendas\/empresas/);
});

test("a linha destacada aparece mesmo no fim da lista comprida, com a posição dela", () => {
  const l = Array.from({ length: 30 }, (_, i) => ({ n: i === 24 ? "Brasil" : `País ${i + 1}`, v: `${99 - i}`, ...(i === 24 ? { aqui: 1, s: "em 2025" } : {}) })), html = desenhar([{ t: "lista", l }], () => true, "#/p/paises");
  assert.equal(html.match(/<li/g).length, 5);
  assert.match(html, /Brasil[\s\S]*25º de 30 · em 2025/);
});

test("o valor abaixo de zero desce da linha", () => {
  const html = desenhar([{ t: "anos", l: [["2012", "sobrou 1%", "", 50], ["2013", "faltou 2%", "", -100], ["2014", "sobrou 1%", "", 50]] }], () => true, "#/p/contas");
  assert.match(html, /com-zero/);
  assert.equal(html.match(/class="[^"]*desce/g)?.length, 1);
});

test("em cima das colunas, o valor do ano e as partes dele embaixo", () => {
  assert.deepEqual(lido("R$ 31,4 bi · R$ 10,6 bi por causa do limite · R$ 20,8 bi por causa da meta"), ["R$ 31,4 bi", "R$ 10,6 bi por causa do limite · R$ 20,8 bi por causa da meta"]);
  assert.deepEqual(lido("R$ 5,8 mil"), ["R$ 5,8 mil", ""]);
});

test("com muita gente apoiando, os nomes todos abrem num toque", () => {
  const html = desenhar([{ t: "lista", l: [{ n: "Obras", v: "R$\u00a01\u00a0mi", s: "Comissão <1>", x: ["<b>6 apoiaram:</b> A, B, C e mais 3"], g: ["Ver os 6 nomes", "A, B, C, D, E, F"] }] }], () => true, "#/p/emendas-apoio");
  assert.match(html, /<details><summary>Ver os 6 nomes<\/summary><p>A, B, C, D, E, F<\/p><\/details>/);
  assert.match(html, /Comissão &lt;1&gt;/);
});

test("a ligação da comissão, em quem mais mandou, é tocável e leva à tela deste lugar", () => {
  const q = { id: "emendas", r: ["Chegaram R$ 2 mi."], b: [{ t: "h", x: "Quem mais mandou" }, { t: "lista", l: [{ n: "Fulana <1>", v: "R$\u00a01\u00a0mi", s: "deputada federal", p: 100 }, { n: "Comissão de Saúde", v: "R$\u00a0474\u00a0mil", s: "emenda de comissão: <r #/p/emendas-apoio>veja quem apoiou</r>", p: 47 }] }] };
  const tela = (tem) => desenhar(comFigura(q, tem), tem, "#/p/emendas");
  assert.match(tela(() => "#/de/1/p/emendas-apoio"), /emenda de comissão: <a href="#\/de\/1\/p\/emendas-apoio">veja quem apoiou<\/a>/);
  assert.doesNotMatch(tela(() => false), /&lt;r|<a /);   // onde a outra tela não existe, fica só o texto
  assert.match(tela(() => false), /Fulana &lt;1&gt;/);
});

test("a altura da coluna vem do valor escrito", () => {
  assert.equal(numero("8,6"), 8.6);
  assert.equal(numero("R$\u00a01.242"), 1242);
  assert.equal(numero("R$\u00a04,6\u00a0bi"), 4.6e9);
  assert.equal(numero("R$\u00a01,2\u00a0tri"), 1.2e12);   // ao lado de bilhões, a coluna do trilhão é a maior
  assert.equal(numero("3,7\u00a0milhões"), 3.7e6);
});

test("a barra vai até onde o número diz, quando ele é uma parte de cem", () => {
  const larguras = (b) => [...desenhar([b], () => true, "#/p/x").matchAll(/width:([\d.]+)%/g)].map(([, n]) => Math.round(n));
  assert.deepEqual(larguras({ t: "lista", l: [{ n: "a", v: "53,2%", p: 100 }, { n: "b", v: "46,8%", p: 88 }] }), [53, 47]);
  assert.deepEqual(larguras({ t: "lista", l: [{ n: "a", v: "R$\u00a037", p: 60.7 }, { n: "b", v: "R$\u00a02", p: 3.3 }, { n: "c", v: "R$\u00a061", p: 100 }] }), [37, 2, 61]);
  assert.deepEqual(larguras({ t: "lista", l: [{ n: "a", v: "R$\u00a09,2\u00a0mi", p: 100 }, { n: "b", v: "R$\u00a04,6\u00a0mi", p: 50 }] }), [100, 50]);   // em reais, a cheia é a maior
  assert.deepEqual(larguras({ t: "medida", n: "Mata", l: [["Aqui", "0,05%", 13], ["Brasil", "0,35%", 100]] }), [13, 100]);   // pequena demais para uma parte de cem
  assert.deepEqual(larguras({ t: "medida", n: "Obras", s: "de cada R$\u00a0100 que entraram", l: [["Aqui", "R$\u00a015", 100], ["Meta", "R$\u00a012", 80]] }), [15, 12]);
  assert.deepEqual(larguras({ t: "medida", n: "Salários", l: [["Aqui", "R$\u00a057", 100], ["Meta", "R$\u00a045", 79]] }), [100, 79]);   // a soma perto de cem só diz algo numa lista de partes
  assert.deepEqual(larguras({ t: "medida", n: "Para entidades", s: "De cada R$\u00a0100 da saúde", l: [["Aqui", "menos de R$\u00a01", 100], ["Parecidas", "R$\u00a00", 0]] }), [1]);   // zero não tem barra
  assert.deepEqual(larguras({ t: "riscos", l: [{ n: "a", v: "R$\u00a075", p: 100, r: 60 }, { n: "b", v: "R$\u00a025", p: 33.3, r: 13.3 }] }), [75, 25]);
});

test("só a barra que vai de 0 a 100 tem contorno; a que se compara com a do lado, não", () => {
  const soltas = (b) => [...desenhar([b], () => true, "#/p/x").matchAll(/class="trilho( solta)?"/g)].map(([, s]) => !!s);
  const medida = (s, l, tr) => ({ t: "medida", n: "x", s, l, ...(tr ? { tr } : {}) });
  assert.deepEqual(soltas(medida("2 anos ou mais acima da idade", [["Aqui", "5%", 5], ["Brasil", "20%", 20]], 1)), [false, false]);
  assert.deepEqual(soltas(medida("Nota de 0 a 10", [["Aqui", "5,7", 57], ["Brasil", "6,0", 60]], 1)), [false, false]);
  assert.deepEqual(soltas(medida("saíram da escola no ano", [["Aqui", "0,7%", 17], ["Brasil", "4,1%", 100]])), [true, true]);
  assert.deepEqual(soltas(medida("Por morador", [["Aqui", "R$\u00a010", 100], ["Parecidas", "R$\u00a07", 70]], 1)), [true, true]);   // em reais, a régua do site é por acaso
  assert.deepEqual(soltas(medida("A cada 100\u00a0mil moradores", [["Aqui", "23,0", 100], ["Brasil", "20,0", 87]])), [true, true]);
  assert.deepEqual(soltas(medida("para cada R$\u00a0100 que entraram", [["Aqui", "R$\u00a0434", 100], ["Meta", "R$\u00a030", 7]])), [true, true]);
  assert.deepEqual(soltas({ t: "lista", l: [{ n: "a", v: "R$\u00a09,2\u00a0mi", p: 100 }, { n: "b", v: "R$\u00a04,6\u00a0mi", p: 50 }] }), [true, true]);
});

test("o mês sem dado fica sem coluna, e não com uma pequena", () => {
  const html = desenhar([{ t: "meses", n: "Salário", l: [["outubro", 2026, "R$\u00a040.824,10", 100], ["novembro", 2026, "sem dado", 3]] }], () => true, "#/p/x");
  assert.match(html, /<i style="height:100%"><\/i>.*novembro de 2026.*<i class="falta" style="height:0%">/s);
});

test("quem não tem letra diz isso por escrito, e a linha só com traços some", () => {
  const cel = (v) => ({ v, t: "nada" });
  const html = desenhar([{ t: "portal", letra: "—", x: "", quem: [{ n: "Prefeitura", l: "" }, { n: "Câmara", l: "B−" }], l: [{ n: "Aviso", c: [cel("Pede captcha"), cel("—")] }, { n: "Está em dia?", c: [cel("—"), cel("—")] }] }], () => true, "#/p/x");
  assert.equal(html.match(/sem letra/g).length, 2);
  assert.match(html, /B−/); assert.match(html, /Aviso/); assert.doesNotMatch(html, /Está em dia/);
});

test("na lista, o valor de um nome comprido vai para baixo dele", () => {
  const igual = (t) => t;
  assert.match(linhaDaLista({ n: "a".repeat(46), v: "1" }, igual), /comprida/);
  assert.doesNotMatch(linhaDaLista({ n: "Saúde", v: "1" }, igual), /comprida/);
});

test("o que mais conferimos no portal mostra a resposta e a nota", () => {
  const mais = { n: "O que mais conferimos", l: [{ p: "O governo diz quanto gasta em cada cidade?", q: "", v: "Em parte", l: "C", x: "" }] };
  assert.match(desenhar([{ t: "portal", letra: "B", x: "", quem: [{ n: "Governo", l: "A" }], l: [], mais }], (t) => t), /Em parte · nota C/);
});

test("na página de outra cidade, as listas que se abrem são as dela", () => {
  const repasse = { n: "Praça", v: "R$\u00a01\u00a0mi" }, blocos = [{ t: "medida", n: "Diz o que faz com as emendas", ir: "#/emendas/sem" }, { t: "lista", l: [{ n: "Empresa", v: "R$\u00a01" }] }, { t: "resto", x: "E mais 740 empresas." }, { t: "repasses", quais: "com", l: [repasse, repasse, repasse] }];
  const links = (onde) => [...desenhar(blocos, () => true, onde).matchAll(/href="([^"]*emendas[^"]*)"/g)].map(([, h]) => h);
  assert.deepEqual(links("#/p/emendas-pagou"), ["#/emendas/sem", "#/emendas/empresas", "#/emendas/com"]);
  assert.deepEqual(links("#/de/4106902/p/emendas-pagou"), ["#/de/4106902/emendas/sem", "#/de/4106902/emendas/empresas", "#/de/4106902/emendas/com"]);
});
