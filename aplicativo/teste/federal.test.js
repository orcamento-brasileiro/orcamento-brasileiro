import test from "node:test";
import assert from "node:assert/strict";
import { lerPaginas } from "../scripts/paginas.mjs";
import { CAPITULOS, DA_PAGINA, PAGINAS } from "../scripts/federal/assuntos.mjs";
globalThis.location ??= { hash: "" };   // as telas são do navegador
globalThis.addEventListener ??= () => {};
const { doMeuLugar } = await import("../src/dinheiro.js");

const pergunta = (ancora, p, resposta, resto = "", figura = "") => `<section class="q" id="${ancora}"><h2><span class="q-p">${p}</span></h2><div class="q-c"><div class="tx"><p class="resp">${resposta}</p>${resto}</div>${figura ? `<div class="gr">${figura}</div>` : ""}</div></section>`;
const ler = (a, b, opcoes) => lerPaginas([{ pre: "divida", caminho: "/divida/", html: a }, { pre: "juros", caminho: "/juros/", html: b }], opcoes);

test("uma página aponta para a pergunta da outra, e o resto vira texto", () => {
  const d = ler(pergunta("quanto", "Quanto deve?", "<strong>R$ 9,7 trilhões</strong> hoje.", '<p>Veja <a href="/juros/#quem">quem recebe</a>, <a href="/juros">os juros</a>, <a href="/emendas">as emendas</a> e <a href="/mapa">o mapa</a>.</p>'), pergunta("quem", "Quem recebe?", "Quem emprestou."), { rotas: { "/emendas": "#/cap/emendas" } });
  const texto = JSON.stringify(d.perguntas["divida-quanto"]);
  assert.deepEqual(Object.keys(d.perguntas), ["divida-quanto", "juros-quem"]);
  for (const rota of ["#/p/juros-quem", "#/cap/juros", "#/cap/emendas"]) assert.ok(texto.includes(rota), rota);
  assert.ok(!texto.includes("/mapa") && texto.includes("o mapa"));   // a página que não está no aplicativo perde a ligação, e não a palavra
  assert.equal(d.perguntas["divida-quanto"].no, "/divida/#quanto");
});

test("uma figura desconhecida não some calada", () => {
  const d = ler(pergunta("quanto", "Quanto deve?", "Muito.", "", '<div class="roda-gigante"><b>1</b></div>'), pergunta("quem", "Quem recebe?", "Quem emprestou."));
  assert.equal(d.estranhos.length, 1);
  assert.match(d.estranhos[0], /roda-gigante/);
});

test("trilhões e bilhões na mesma figura, e o título separado do texto dele", () => {
  const passos = '<ol class="passos"><li><span><strong>A Selic sobe</strong>Os bancos ganham mais.</span></li><li><span><strong>O crédito encarece</strong>Veja <a href="/juros/#quem">quem recebe</a>.</span></li></ol>';
  const contas = '<div class="fig"><ul class="leg"><li><i class="a"></i>Conta do governo: R$ 1,5 tri</li><li><i class="b"></i>Notas de real: R$ 500 bi</li></ul><div class="q100"></div></div>';
  const { perguntas: d, estranhos } = ler(pergunta("quanto", "Quanto deve?", "Muito.", "", passos), pergunta("quem", "Quem recebe?", "Quem emprestou.", "", contas));
  assert.deepEqual(estranhos, []);
  assert.deepEqual(d["divida-quanto"].b[0].l.map(([t]) => t), ["A Selic sobe", "O crédito encarece"]);
  assert.match(d["divida-quanto"].b[0].l[0][1], /^Os bancos ganham mais/);
  assert.deepEqual(d["juros-quem"].b[0].l.map((l) => l.p), [75, 25]);
});

const linha = (nome, valor, barras, extra = "") => `<li${extra}><span class="ro">${nome}</span><span class="tr">${barras}</span><span class="va">${valor}</span></li>`, b = (largura, classe = "") => `<span class="b ${classe}" style="width:${largura}%"></span>`;
const umaSo = (figura, opcoes, resto = "") => { const d = ler(pergunta("quanto", "Quanto deve?", "Muito. Mesmo.", resto, figura), pergunta("quem", "Quem recebe?", "Quem emprestou."), opcoes); return { q: d.perguntas["divida-quanto"], estranhos: d.estranhos }; };

test("o ano em que faltou dinheiro desce, com a palavra no lugar do sinal", () => {
  const { q, estranhos } = umaSo(`<div class="fig"><ul class="leg"><li><i class="b"></i>Sobrou</li><li><i class="vm"></i>Faltou</li></ul><ul class="ln">${linha("2012", "+1,4%", b(70))}${linha("2013", "+0,5%", b(25))}${linha("2014", "−2,0%", b(100, "vm"))}</ul></div>`);
  assert.deepEqual(estranhos, []);
  const anos = q.b.find((p) => p.t === "anos");
  assert.deepEqual(anos.l.map(([a, v, , alto]) => [a, v, Math.sign(alto)]), [["2012", "sobrou 1,4%", 1], ["2013", "sobrou 0,5%", 1], ["2014", "faltou 2,0%", -1]]);
});

test("nenhum número sai da largura de uma barra: com duas cores, ele tem de vir da fonte", () => {
  const figura = `<div class="fig"><ul class="leg"><li><i class="a"></i>Pago</li><li><i class="b"></i>Sem desembolso</li></ul><ul class="ln">${linha("Pronaf", "R$ 9,1 bi", `<span class="seg">${b(88)}${b(3)}</span>`)}${linha("Fies", "R$ 2,7 bi", `<span class="seg">${b(0)}${b(27)}</span>`)}</ul></div>`;
  assert.match(umaSo(figura).estranhos[0], /duas cores.*Pronaf/);
  const { q, estranhos } = umaSo(figura, { ajustes: { "divida-quanto": (p) => { p.b[0].l[0].s = "R$ 8,87 bi pagos"; } } });
  assert.deepEqual(estranhos, []);
  assert.deepEqual(q.b[0].l.map((i) => i.s), ["R$ 8,87 bi pagos", "sem desembolso"]);   // de uma cor só, a legenda diz qual
  assert.match(umaSo(figura, { ajustes: { "divida-quanto": (p) => { p.b.push({ t: "nota", x: "Outra coisa." }); } } }).estranhos[0], /duas cores.*Pronaf/);   // um ajuste qualquer não basta
});

test("anos para cima e para baixo sem legenda viram um aviso, e não um erro sem nome", () => {
  const { estranhos } = umaSo(`<ul class="ln">${linha("2012", "+1,4%", b(70))}${linha("2013", "+0,5%", b(25))}${linha("2014", "−2,0%", b(100, "vm"))}</ul>`);
  assert.match(estranhos.join(), /para cima e para baixo sem legenda/);
});

test("a ligação para o fecho da página abre a pergunta dele", () => {
  const fecho = '<section class="fecho" id="ruim"><h2>É ruim?</h2><div class="cols"><div><h3>Não</h3><p>Nem sempre.</p></div><div><h3>Depende</h3><p>Do juro.</p></div></div></section>';
  const { q, estranhos } = (() => { const d = ler(pergunta("quanto", "Quanto deve?", "Muito.", '<p>Veja <a href="#ruim">se é ruim</a>.</p>') + fecho, pergunta("quem", "Quem recebe?", "Quem emprestou.")); return { q: d.perguntas["divida-quanto"], estranhos: d.estranhos }; })();
  assert.deepEqual(estranhos, []);
  assert.match(q.b[0].x, /#\/p\/divida-fecho/);
});

test("o ajuste recebe o que o site mostra em cima de cada barra, e reclama se a pergunta sumiu", () => {
  let dicas;
  const figura = `<ul class="ln">${linha("2014", "+1 bi", b(50), ' title="2014: juros R$ 3 bi"')}${linha("2015", "+2 bi", b(100), ' title="2015: juros R$ 4 bi"')}</ul>`;
  const { estranhos } = umaSo(figura, { ajustes: { "divida-quanto": (q, d) => { dicas = d; }, "divida-sumiu": (q) => q.b.length } });
  assert.deepEqual(dicas, ["2014: juros R$\u00a03\u00a0bi", "2015: juros R$\u00a04\u00a0bi"]);
  assert.deepEqual(estranhos, ["divida-sumiu: a pergunta do ajuste não existe"]);
});

test("a troca não liga para o espaço que não quebra; a que não acha o trecho, e a frase que fala do desenho do site, param tudo", () => {
  const resto = "<p>Hoje faltam R$ 32,7 bilhões.</p>";
  assert.equal(umaSo("", { trocas: [["divida-quanto", "Hoje faltam R$ 32,7 bilhões.", "Em 2026, faltaram R$ 32,7 bilhões."]] }, resto).q.b[0].x, "Em 2026, faltaram R$\u00a032,7\u00a0bilhões.");
  assert.match(umaSo("", { trocas: [["divida-quanto", "Amanhã", "Ontem"]] }, resto).estranhos[0], /não achei o trecho/);
  assert.match(umaSo("", {}, "<p>A última coluna é de cada R$ 100.</p>").estranhos[0], /fala do desenho/);
});

test("os números do alto da página viram uma pergunta, com a resposta curta deles", () => {
  const alto = '<section class="numeros" aria-label="A dívida em dois números"><div><span>Quanto deve</span><strong>R$ 9,7 tri</strong></div><div><span>Juros</span><strong>R$ 1,0 tri</strong><small>em 12 meses</small></div></section>';
  const tres = (v) => `<section class="tres"><h2>De cada R$ 100</h2><ul><li><strong>${v}</strong><span>é quanto deve.</span></li></ul><p>Não sobra dinheiro. Por isso a dívida cresce.</p></section>`;
  const resumo = (v) => ler(alto + tres(v) + pergunta("quanto", "Quanto deve?", "Muito."), pergunta("quem", "Quem recebe?", "Quem emprestou."));
  const d = resumo("R$ 71"), q = d.perguntas["divida-resumo"];
  assert.deepEqual(d.estranhos, []);
  assert.deepEqual(d.paginas.divida.q, ["divida-resumo", "divida-quanto"]);
  assert.deepEqual([q.p, q.c, q.b.map((p) => p.t)], ["A dívida em dois números", "Não sobra dinheiro", ["numeros", "h", "destaques", "p"]]);
  assert.deepEqual(resumo("R$ 9,7 tri").perguntas["divida-resumo"].b.map((p) => p.t), ["numeros", "p"]);   // o que já foi dito não se repete
  assert.match(ler('<section class="novidade"><p>Algo novo.</p></section>' + pergunta("quanto", "Quanto deve?", "Muito."), "").estranhos[0], /ninguém leu/);
});

test("cada página tem um assunto, e cada assunto, um nome curto", () => {
  const nos = CAPITULOS.flatMap((k) => k.paginas ?? []);
  assert.deepEqual([...nos].sort(), PAGINAS.map(([pre]) => pre).sort());
  assert.equal(new Set(CAPITULOS.map((k) => k.id)).size, CAPITULOS.length);
  for (const k of CAPITULOS) assert.ok(k.n && (k.k ?? k.n).length <= 20, k.id);
});

test("a área do governo federal abre na cidade de quem usa", () => {
  const e = "\u00a0", [[, saude]] = DA_PAGINA[10], [, [, estado]] = DA_PAGINA.repasses, mg = { nome: "Uberlândia", uf: "MG" };
  assert.deepEqual(doMeuLugar(saude, mg, { saude: { p: [39, 23, 38] } }), { p: "Quanto é para a minha cidade?", curta: `De cada R$${e}100 usados na saúde em Uberlândia, R$${e}38 saem do governo federal`, vai: "#/comparar/saude" });
  assert.match(doMeuLugar(saude, { nome: "Brasília", uf: "DF" }, { saude: { p: [35, 65] } }).curta, /em Brasília, R\$.65 saem/);
  // Sem a parte da prefeitura, ou sem internet, não há R$ 100 da cidade inteira.
  for (const juntos of [{ saude: { p: [null, 34, 66] } }, null, undefined]) assert.doesNotMatch(doMeuLugar(saude, mg, juntos).curta, /\d|\{/);
  const [[, prefeitura]] = DA_PAGINA.repasses;
  assert.match(doMeuLugar(prefeitura, mg).curta, /prefeitura/);
  assert.doesNotMatch(doMeuLugar(prefeitura, { nome: "Brasília", uf: "DF" }).curta, /prefeitura/);   // Brasília não tem
  assert.equal(doMeuLugar(estado, mg).p, "Quanto chega em Minas Gerais?");
  assert.equal(doMeuLugar(estado, { nome: "Brasília", uf: "DF" }), null);   // Brasília já é a linha de cima
  assert.deepEqual(doMeuLugar(estado, null), { p: "Quanto chega no meu estado?", curta: "Escolha a sua cidade para ver", vai: "#/cidade" });
});
