import assert from "node:assert/strict";
import test from "node:test";

globalThis.location ??= { hash: "" };
globalThis.addEventListener ??= () => {};
const { folha, linkDeComparar } = await import("../src/comparar.js"), { daCidade, deOutra, doEstado, oBrasil } = await import("../src/lugar.js");

const mg = { nome: "Uberlândia", uf: "MG", ibge: 3170206, caminho: "/cidades/mg/uberlandia" }, sp = { nome: "São Paulo", uf: "SP", ibge: 3550308, caminho: "/cidades/sp/sao-paulo" };
const rio = { nome: "Rio de Janeiro", uf: "RJ", ibge: 3304557, caminho: "/cidades/rj/rio-de-janeiro" }, df = { nome: "Brasília", uf: "DF", ibge: 5300108, caminho: "/cidades/df/brasilia" };
const R = (v) => `R$\u00a0${v.replaceAll(" ", "\u00a0")}`;
const d = {
  ano: 2025, gente: "762\u00a0mil", saude: { t: R("2,3 bilhões"), p: [39, 23, 38] }, educacao: { t: R("2,3 bilhões"), p: [41, 29, 30] }, salarios: { t: R("3 bilhões"), p: [37, 40, 23] }, compras: { t: R("2,4 bilhões"), p: [52, 26, 22] },
  impostos: { p: [9, 28, 63] }, contas: { t: R("7,4 trilhões"), v: [R("320 milhões"), R("187 bilhões"), R("7,2 trilhões")], p: [320, 187102, 7194837] },
  emendas: { ano: 2026, v: [R("56 milhões"), R("3,7 bilhões"), R("45 bilhões")] }, obras: { em: "abril de 2026", v: [1, 321, 4215] },
};
const DE_CEM = ["saude", "educacao", "salarios", "compras", "impostos"], TODOS = [...DE_CEM, "contas"];
const texto = (html) => html.replace(/<svg[\s\S]*?<\/svg>/g, " ").replace(/<span class="(sai|inteiro)[^>]*>([^<]*)<\/span>/g, "$2").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
const partes = (html) => [...html.matchAll(/<b class="valor[^>]*>([^<]*)<\/b>/g)].map(([, v]) => v.replace(/\u00a0/g, " "));
const nada = /undefined|null|NaN/;

test("em cima, o que custou para todos; embaixo, quanto sai de cada governo em R$ 100", () => {
  assert.equal(texto(folha("saude", d, mg)), "Em 2025, a saúde pública custou cerca de R$ 2,3 bilhões para os 762 mil moradores de Uberlândia, juntos De cada R$ 100 usados para pagar a saúde Uberlândia saem da prefeitura R$ 39 Minas Gerais saem do governo do estado R$ 23 Brasil saem do governo federal R$ 38 O que um governo repassa a outro conta uma vez só. A parte do estado e a do governo federal são calculadas pela população.");
  for (const cod of DE_CEM) assert.deepEqual(partes(folha(cod, d, mg)), d[cod].p.map((n) => `R$ ${n}`), cod);
  for (const cod of TODOS) { const t = texto(folha(cod, d, mg)); assert.doesNotMatch(t, /por morador|por mês/, cod); assert.doesNotMatch(t, nada, cod); }
});

test("os impostos dizem quem cobra e para que servem, sem um total da cidade", () => {
  assert.match(texto(folha("impostos", d, mg)), /^De cada R\$ 100 de imposto Quem cobra Uberlândia prefeitura R\$ 9 .*Brasil governo federal R\$ 63 Para que serve Esse dinheiro paga/);
  assert.doesNotMatch(folha("impostos", d, mg), /moradores|milh|bilh/);
  // A linha da cidade abre a pergunta que tem o número; sem ele, o assunto inteiro.
  assert.match(folha("impostos", d, mg), /href="#\/p\/impostos"/);
  const sem = folha("impostos", { ...d, impostos: { p: [null, 28, 72], por: "receita" } }, mg);
  assert.match(sem, /href="#\/cap\/de-onde"/);
  assert.doesNotMatch(sem, /#\/p\/impostos/);
});

test("nas dívidas, cada governo com a sua, por extenso", () => {
  const html = folha("contas", d, mg);
  assert.match(texto(html), /^No fim de 2025, os três governos juntos deviam R\$ 7,4 trilhões Quem deve Uberlândia prefeitura R\$ 320 milhões Minas/);
  assert.match(html, /href="#\/p\/divida"/);
  const sem = folha("contas", { ...d, contas: { ...d.contas, v: [R("0"), ...d.contas.v.slice(1)], p: [0, 187102, 7194837] } }, mg);
  assert.match(texto(sem), /Uberlândia tem mais dinheiro guardado do que dívida R\$ 0 Minas/);
  assert.equal(sem.match(/style="flex/g).length, 2);
});

test("sem a parte da prefeitura, ela sai da conta e uma caixa diz por quê", () => {
  const sem = (cod, mais) => folha(cod, { ...d, [cod]: { ...d[cod], p: [null, 34, 66], ...mais } }, mg), t = texto(sem("saude", { por: "conta" }));
  assert.match(t, /^Em 2025, o estado e o governo federal gastaram com a saúde cerca de R\$ 2,3 bilhões para os 762 mil moradores de Uberlândia, juntos De cada R\$ 100 desses dois governos Minas Gerais/);
  assert.match(t, /Falta a prefeitura de Uberlândia A conta de 2025 dela ainda não está no Tesouro\. Ver a cidade/);
  assert.match(texto(folha("saude", { ...d, ultima: 2024, saude: { ...d.saude, p: [null, 34, 66], por: "naofecha" } }, mg)), /Ver a conta de 2024/);
  assert.match(texto(sem("saude", { por: "repasse", g: R("916 milhões") })), /Ela gastou R\$ 916 milhões em 2025\. Não dá para separar o que é dela e o que é repasse\. Ver a cidade/);
  assert.match(sem("saude", { por: "conta" }), /class="ir-para" href="#\/area\/saude"/);
  assert.match(sem("contas", { por: "divida", v: [null, ...d.contas.v.slice(1)] }), /class="ir-para" href="#\/p\/prefeitura"/);
  for (const [cod, frase] of [["salarios", "os salários dos servidores"], ["compras", "compras, serviços e obras"]]) assert.match(texto(sem(cod, { por: cod })), new RegExp(`gastaram com ${frase} cerca de`));
  assert.match(texto(folha("saude", { ...d, saude: { ...d.saude, p: [null, 34, 66], por: "conta" } }, rio)), /Falta a prefeitura do Rio de Janeiro/);
});

test("quem mandou para a cidade mais do que a média entra com o que mandou, e a nota diz", () => {
  const t = (mais) => texto(folha("saude", { ...d, saude: { ...d.saude, mais } }, mg));
  assert.match(t([0, 1]), /A parte do estado é calculada pela população\. A do governo federal é o que ele mandou para cá, mais do que a média\.$/);
  assert.match(t([1, 0]), /A do estado é o que ele mandou/);
  assert.match(t([1, 1]), /são o que eles mandaram para cá/);
});

test("todo motivo de scripts/somar.mjs e juntos.mjs tem a sua frase", () => {
  for (const por of ["conta", "naofecha", "duvida", "repasse", "gasto", "salarios", "compras", "receita", "imposto", "divida", "um-motivo-novo"]) {
    const t = texto(folha("impostos", { ...d, impostos: { p: [null, 28, 72], por, g: R("10 milhões") } }, mg));
    assert.match(t, /Falta a prefeitura de Uberlândia [AENO]\S* .*\. Ver a cidade/, por);
    assert.doesNotMatch(t, nada, por);
    assert.equal(/Ainda não temos a parte dela/.test(t), por === "um-motivo-novo", por);   // a frase de reserva não esconde a que falta
  }
  assert.match(texto(folha("impostos", { ...d, impostos: { p: [null, 28, 72], por: "receita" } }, mg)), /De cada R\$ 100 de imposto desses dois governos/);
});

test("o assunto que o arquivo não tem mostra só os lugares", () => {
  const { saude: _, ...sem } = d;
  assert.match(texto(folha("saude", sem, mg)), /^Escolha um lugar/);
});

test("um real sai, dois saem; menos do que isso não vira zero", () => {
  const t = (p) => texto(folha("salarios", { ...d, salarios: { ...d.salarios, p } }, mg));
  assert.match(t([1, 29, 70]), /Uberlândia sai da prefeitura R\$ 1 Minas/);
  assert.match(t([0, 30, 70]), /Uberlândia sai da prefeitura menos de R\$ 1 Minas/);
});

test("Brasília tem dois governos, e o fundo dela só aparece onde há fundo", () => {
  const dois = { ...d, gente: "3\u00a0milhões de", ...Object.fromEntries(DE_CEM.map((cod) => [cod, { ...d[cod], p: [35, 65] }])), contas: { ...d.contas, v: d.contas.v.slice(1), p: [6222, 7194837] } };
  const t = texto(folha("saude", dois, df));
  assert.match(t, /para os 3 milhões de moradores de Brasília, juntos .*Brasília saem do governo do DF R\$ 35 Brasil saem do governo federal, com o fundo do DF R\$ 65/);
  assert.match(t, /A parte do governo federal é calculada pela população\. O fundo do DF é dinheiro federal/);
  for (const cod of ["impostos", "contas"]) assert.doesNotMatch(texto(folha(cod, dois, df)), /fundo/);
  assert.match(texto(folha("contas", dois, df)), /os dois governos juntos deviam/);
  assert.match(texto(folha("emendas", { ...d, emendas: { ano: 2026, v: [R("900 milhões"), R("45 bilhões")] } }, df)), /No Brasil inteiro R\$ 45 bilhões Desse dinheiro, para Brasília R\$ 900 milhões$/);
});

test("as emendas vão do país para a cidade, uma dentro da outra", () => {
  assert.equal(texto(folha("emendas", d, mg)), "Quanto chegou em 2026 No Brasil inteiro R$ 45 bilhões Desse dinheiro, para Minas Gerais R$ 3,7 bilhões E dessa parte, para Uberlândia R$ 56 milhões");
});

test("o estado e a cidade de mesmo nome dizem o que são", () => {
  assert.match(texto(folha("emendas", d, sp)), /para o estado de São Paulo .* para a cidade de São Paulo/);
  assert.match(texto(folha("obras", d, rio)), /no estado do Rio de Janeiro .* na cidade do Rio de Janeiro/);
});

test("uma obra, várias ou nenhuma; onde não há nada, não há aonde ir", () => {
  assert.equal(texto(folha("obras", d, mg)), "Obras paradas que têm dinheiro do governo federal No Brasil inteiro 4.215 obras Dessas, em Minas Gerais 321 obras E dessas, em Uberlândia 1 obra Contagem do TCU em abril de 2026.");
  const sem = folha("obras", { ...d, obras: { em: "abril de 2026", v: [0, 321, 4215] } }, mg);
  assert.match(texto(sem), /em Uberlândia Nenhuma Contagem/);
  assert.equal(sem.match(/<a /g).length, 2);
  const semEmenda = folha("emendas", { ...d, emendas: { ano: 2026, v: [null, ...d.emendas.v.slice(1)] } }, mg);
  assert.match(texto(semEmenda), /para Uberlândia Nada$/);
  assert.equal(semEmenda.match(/<a /g).length, 2);
});

test("as compras levam à busca de contratos", () => {
  assert.match(folha("compras", d, mg), /href="https:[^"]+\/contratos">.*Procurar um contrato/);
  for (const cod of TODOS) if (cod !== "compras") assert.doesNotMatch(folha(cod, d, mg), /Procurar um contrato/);
});

test("sem internet, a comparação leva a cada lugar", () => {
  assert.match(texto(folha("saude", null, mg)), /^Escolha um lugar .*Confira a internet/);
  assert.equal(folha("saude", null, mg).match(/<li>/g).length, 3);
  assert.match(texto(folha("saude", undefined, mg)), /está demorando para chegar/);
  assert.match(texto(folha("compras", { ano: 2025 }, mg)), /^Escolha um lugar/);   // um arquivo antigo, guardado no aparelho
});

test("o nome da cidade entra como texto", () => {
  assert.doesNotMatch(folha("saude", d, { ...mg, nome: "<b>x" }), /<b>x/);
});

test("o caminho até a comparação diz com quem, em cada lugar", () => {
  const diz = (tela, lugar, c) => texto(linkDeComparar(tela, lugar, c));
  assert.equal(diz("saude", daCidade(mg), mg), "Comparar com Minas Gerais e o Brasil");
  assert.equal(diz("saude", doEstado(mg), mg), "Comparar com Uberlândia e o Brasil");
  assert.equal(diz("saude", oBrasil, mg), "Comparar com Uberlândia e Minas Gerais");
  assert.equal(diz("saude", oBrasil, rio), "Comparar com a cidade e o estado");
  assert.equal(diz("saude", daCidade(df), df), "Comparar com o Brasil");
  assert.equal(diz("saude", oBrasil, df), "Comparar com Brasília");
  assert.match(linkDeComparar("servidores", daCidade(mg), mg), /href="#\/comparar\/salarios"/);
});
test("a tela que fala também de outras coisas diz o que se compara", () => {
  assert.match(texto(linkDeComparar("cuida-bem", daCidade(mg), mg)), /^Comparar a dívida com/);
  assert.match(texto(linkDeComparar("obras-paradas", daCidade(mg), mg)), /^Comparar as obras paradas com/);
  assert.match(texto(linkDeComparar("de-onde", daCidade(mg), mg)), /^Comparar os impostos com/);
  assert.match(texto(linkDeComparar("impostos", doEstado(mg), mg)), /^Comparar os impostos com Uberlândia e o Brasil/);   // no estado, uma pergunta dentro das contas
  assert.match(texto(linkDeComparar("servidores", daCidade(mg), mg)), /^Comparar os salários com/);
  // "São Paulo" sozinho parece a cidade.
  assert.match(texto(linkDeComparar("saude", daCidade({ nome: "Campinas", uf: "SP", ibge: 3509502 }), { nome: "Campinas", uf: "SP", ibge: 3509502 })), /com o estado de São Paulo e o Brasil/);
});
test("sem cidade, em outra cidade e no assunto que não se compara, não há o que tocar", () => {
  assert.equal(linkDeComparar("saude", oBrasil, null), "");
  assert.equal(linkDeComparar("saude", deOutra(sp), mg), "");
  assert.equal(linkDeComparar("trabalho", daCidade(mg), mg), "");
});
