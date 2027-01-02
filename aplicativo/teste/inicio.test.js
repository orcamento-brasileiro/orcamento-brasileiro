import assert from "node:assert/strict";
import test from "node:test";

globalThis.location ??= { hash: "" };
globalThis.addEventListener ??= () => {};
globalThis.innerWidth ??= 390;
globalThis.document ??= { documentElement: {} };
globalThis.getComputedStyle ??= () => ({ getPropertyValue: () => "1" });
const { abas, achadosDe, emOrdem, faixaDosCem, miolo, telaDoLugar } = await import("../src/inicio.js");
const { daCidade, deOutra, doEstado, oBrasil } = await import("../src/lugar.js"), { buscaNosAssuntos } = await import("../src/perguntas.js");
const { telaDeParticipar } = await import("../src/participar.js"), { telaDosAjustes } = await import("../src/ajustes.js");

const mg = { nome: "Uberlândia", uf: "MG", ibge: 3170206, caminho: "/cidades/mg/uberlandia" }, rio = { nome: "Rio de Janeiro", uf: "RJ", ibge: 3304557, caminho: "/cidades/rj/rio-de-janeiro" }, df = { nome: "Brasília", uf: "DF", ibge: 5300108, caminho: "/cidades/df/brasilia" };
const texto = (html) => html.replace(/<svg[\s\S]*?<\/svg>/g, " ").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim(), links = (html) => [...html.matchAll(/href="([^"]+)"/g)].map(([, h]) => h);
const pergunta = (p, r = []) => ({ p, r, b: [] });
const d = { ano: 2025, pop: 761835, como: [], n: {}, perguntas: { saude: pergunta("Quanto vai para a saúde?"), postos: pergunta("Quantos postos há?", ["São 70 postos de saúde."]), educacao: pergunta("E as escolas?"), escolas: pergunta("Onde há creche?"), "para-onde": pergunta("Para onde vai?"), areas: pergunta("E as áreas?"), emendas: pergunta("Quanto chegou?"), "obras-paradas": pergunta("Há obra parada?"), divida: pergunta("A prefeitura deve?") },
  capitulos: [{ id: "para-onde", n: "", q: ["para-onde", "areas"] }, { id: "cuida-bem", n: "Cuida?", q: ["divida", "obras-paradas"] }, { id: "emendas", n: "", q: ["emendas"] }, { id: "educacao", n: "", q: ["educacao", "escolas"] }, { id: "saude", n: "", q: ["saude", "postos"] }, { id: "trabalho", n: "Trabalho", q: [] }] };
const p = { ano: 2025, abertas: {}, areas: [{ id: "saude", cod: "10", nome: "Saúde", n: 30 }, { id: "aposentadorias", cod: "09", nome: "Aposentadorias dos servidores", n: 21 }, { id: "educacao", cod: "12", nome: "Educação", n: 20 }, { id: "outras", cod: "outras", nome: "Outras 11 áreas", n: 29 }] };

test("as abas: a cidade, o estado e o país, e qual está aberta", () => {
  assert.deepEqual([texto(abas(mg, daCidade(mg))), links(abas(mg, daCidade(mg)))], ["Uberlândia Minas Gerais Brasil", ["#/inicio", "#/inicio/estado", "#/inicio/brasil"]]);
  for (const [lugar, qual] of [[daCidade(mg), "#/inicio"], [doEstado(mg), "#/inicio/estado"], [oBrasil, "#/inicio/brasil"]]) assert.deepEqual([...abas(mg, lugar).matchAll(/href="([^"]+)" aria-current="page"/g)].map(([, h]) => h), [qual]);
  assert.equal(abas(mg, daCidade(mg)).match(/class="bandeira"/g).length, 3);
});
test("nomes iguais viram Cidade e Estado; Brasília já é o estado dela; sem cidade não há o que trocar", () => {
  assert.equal(texto(abas(rio, daCidade(rio))), "Cidade Estado Brasil");
  assert.equal(texto(abas(df, daCidade(df))), "Brasília Brasil");
  assert.equal(abas(null, oBrasil), "");
});
test("a faixa: as duas áreas maiores e o resto somam R$ 100, e ela abre a lista inteira", () => {
  const html = faixaDosCem(p, daCidade(mg));
  assert.equal(texto(html), "Para onde vai cada R$ 100 De cada R$ 100 que a prefeitura gastou em 2025: R$ 30 Saúde R$ 21 Aposentadorias R$ 49 Todo o resto Ver a lista inteira");
  assert.match(html, /^<details class="faixa-dos-cem"><summary>/);   // recolhida, até a pessoa abrir
  assert.match(faixaDosCem(p, daCidade(mg), true), /^<details class="faixa-dos-cem" open>/);
  assert.deepEqual(links(html), ["#/dinheiro"]);
  assert.match(texto(faixaDosCem(p, doEstado(mg))), /que o governo do estado gastou/);
  assert.match(texto(faixaDosCem(p, oBrasil)), /que o governo federal gastou/);
  assert.match(texto(faixaDosCem(p, daCidade(df))), /que o governo do DF gastou/);
  assert.match((faixaDosCem({ ...p, aviso: "Os números de 2025 podem estar errados." }, daCidade(mg))), /<small>[^<]*podem estar errados\.<\/small><\/summary>/);
});
test("numa conta com erro pode haver uma área só: a faixa abre assim mesmo", () => {
  const so = { ...p, aviso: "Os números de 2025 podem estar errados.", areas: [{ id: "aposentadorias", cod: "09", nome: "Aposentadorias dos servidores", n: 100 }] };
  assert.equal(texto(faixaDosCem(so, daCidade(mg))), "Para onde vai cada R$ 100 Os números de 2025 podem estar errados. De cada R$ 100 que a prefeitura gastou em 2025: R$ 100 Aposentadorias Ver a lista inteira");
});
test("os mais procurados primeiro; com a faixa, 'Para onde vai' é ela", () => {
  const ids = (...a) => emOrdem(d, daCidade(mg), ...a).map((k) => k.id);
  assert.deepEqual(ids(), ["saude", "educacao", "emendas", "para-onde", "cuida-bem"]);
  assert.deepEqual(ids([], true), ["saude", "educacao", "emendas", "cuida-bem"]);
});
test("o que a pessoa escolheu vem antes de tudo, e as obras paradas ganham um lugar", () => {
  const de = (e) => emOrdem(d, daCidade(mg), e, true).map((k) => k.id);
  assert.deepEqual(de(["contas", "emendas"]), ["cuida-bem", "emendas", "saude", "educacao"]);
  assert.deepEqual(de(["obras"]), ["obras-paradas", "saude", "educacao", "emendas", "cuida-bem"]);
  assert.equal(emOrdem(d, daCidade(mg), ["obras"])[0].onde, "#/p/obras-paradas");
  // Os impostos: na cidade, o quadro "Imposto" e o "De onde vem"; no estado e em Brasília, a pergunta que fica dentro das contas.
  const nota = { id: "imposto", n: "", q: ["saude"] }, vem = { id: "de-onde", n: "", q: ["saude"] }, com = { ...d, perguntas: { ...d.perguntas, impostos: pergunta("Que impostos?") } };
  assert.deepEqual(emOrdem({ ...com, capitulos: [...d.capitulos, nota, vem] }, daCidade(mg), ["impostos"], true).slice(0, 3).map((k) => k.id), ["imposto", "de-onde", "saude"]);
  assert.deepEqual(emOrdem(com, doEstado(mg), ["impostos"], true).slice(0, 2).map((k) => [k.id, k.onde]), [["impostos", "#/estado/p/impostos"], ["saude", "#/estado/cap/saude"]]);
});
test("nenhum assunto fica sozinho na última linha, e nada some", () => {
  const celulas = (html) => html.match(/<li>/g).length, par = miolo(d, p, daCidade(mg)), impar = miolo(d, null, daCidade(mg)), video = miolo({ ...d, video: "https://youtu.be/x" }, null, daCidade(mg));
  for (const html of [par, impar, video]) { assert.equal(celulas(html) % 2, 0); assert.equal(html.match(/Como lemos as contas/g).length, 1); }
  assert.equal(texto(video).match(/em vídeo/g).length, 1);
  assert.match(texto(miolo({ ...d, video: "https://youtu.be/x" }, p, daCidade(mg))), /Ver Uberlândia em vídeo/);
});
test("sem os números de um lugar, a tela diz isso e deixa tentar de novo", () => {
  assert.match(texto(miolo(null, null, doEstado(mg))), /^Não deu para abrir os números do estado de Minas Gerais\. .* Tentar de novo$/);
  assert.match(texto(miolo(null, p, daCidade(mg))), /^Para onde vai cada R\$ 100/);   // o que veio aparece
});
test("sem cidade, o governo federal e o botão de escolher; em outra cidade, o botão de voltar", () => {
  const sem = telaDoLugar(oBrasil, null, ""), outra = telaDoLugar(deOutra(rio), mg, "", 100), minha = telaDoLugar(daCidade(mg), mg, "", 761835);
  for (const tela of [sem, minha, telaDoLugar(doEstado(mg), mg, "")]) assert.match(tela, /<h1[^>]*><span class="bandeira">/);   // a bandeira vem antes do nome
  assert.match(texto(sem), /^Fechar Brasil Governo federal Escolher a minha cidade$/);
  assert.match(sem, /href="#\/ajustes" aria-label="Ajustes"/);
  assert.match(texto(outra), /^Início Tudo sobre o Rio de Janeiro Rio de Janeiro, 100 moradores$/);
  assert.doesNotMatch(outra, /class="abas"|#\/ajustes|lugares-embaixo/);
  assert.match(texto(minha), /^Fechar Uberlândia 761\.835 moradores Uberlândia Minas Gerais Brasil$/);
  assert.match(texto(telaDoLugar(doEstado(mg), mg, "", 21e6)), /^Fechar Minas Gerais Governo do estado, 21\.000\.000 moradores /);
  assert.doesNotMatch(minha, /Escolher a minha cidade|#\/menu/);
});
test("a busca junta os assuntos, as cidades, os políticos e as obras, o nome antes do texto", () => {
  const dados = { politicos: [["Ana Creche", "Deputada federal, MG", "ana"]], obras: [[3170206, ["Creche do bairro"]]] }, procurar = buscaNosAssuntos(d, daCidade(mg), p), titulos = (html) => [...html.matchAll(/<h2>([^<]+)/g)].map(([, t]) => t);
  assert.deepEqual(titulos(achadosDe("creche", procurar, mg, dados)), ["Assuntos", "Políticos", "Obras paradas"]);
  assert.match(achadosDe("creche", procurar, mg, dados), /href="#\/p\/obras-paradas"/);
  assert.deepEqual(links(achadosDe("uberlandia", procurar, mg, null)), ["#/inicio"]);
  assert.match(achadosDe("belo horizonte", procurar, mg, null), /href="#\/de\/3106200\/tudo"/);
  assert.match(achadosDe("minas gerais", procurar, mg, null), /href="#\/inicio\/estado"/);
  assert.equal(achadosDe("zzzz", procurar, mg, dados), "");
});
test("Participar: Brasília não tem prefeitura, e sem cidade a tela pede uma", () => {
  assert.deepEqual(links(telaDeParticipar(mg)), ["#/sugerir", "#/apontar"]);
  assert.deepEqual(links(telaDeParticipar(df)), ["#/apontar"]);
  assert.deepEqual(links(telaDeParticipar(null)), ["#/cidade"]);
});
test("Ajustes: a cidade, a ordem, os avisos e o site; sem cidade não há aviso", () => {
  assert.match(texto(telaDosAjustes(mg, { assuntos: ["emendas", "saude"] }, true)), /Uberlândia sua cidade, em Minas Gerais Trocar Mostrar as notas A nota da cidade e a de cada assunto O que vem primeiro no Início Saúde e emendas Avisos Ligados Mais no site Política de privacidade$/);
  assert.ok(!links(telaDosAjustes(null, { assuntos: [] }, false)).includes("#/avisos"));
});
