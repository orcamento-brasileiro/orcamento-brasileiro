import assert from "node:assert/strict";
import test from "node:test";
globalThis.location ??= { hash: "" };   // as telas são do navegador
globalThis.addEventListener ??= () => {};
const guardado = new Map();
globalThis.localStorage ??= { getItem: (k) => guardado.get(k) ?? null, setItem: (k, v) => guardado.set(k, v), removeItem: (k) => guardado.delete(k) };
const { frase, haDias, inteiros, sua, viram } = await import("../src/vizinhos.js");
const { chamada, juntar, motivoDe } = await import("../src/meus.js");
const { REGRAS, regrasNaTela, TEXTO } = await import("../src/regras.js");
const { LIGADO } = await import("../src/ligado.js");
const { codigo } = await import("../src/dados.js");

const ponto = { id: "a1", tipo: "rua", caso: 0, lng: -48.27, lat: -18.91, dia: "2026-12-20", viram: 7, ibge: 3170206, situacao: "mapa" };

test("só entra o ponto que tem a forma certa", () => {
  assert.equal(inteiros([ponto, { ...ponto, id: "<b>" }, { ...ponto, tipo: "lua" }, { ...ponto, lat: "1" }, { ...ponto, dia: "ontem" }, { ...ponto, dia: "2026-99-99" }, { ...ponto, lat: 200 }, { ...ponto, id: 7 }, null]).length, 1);
  assert.deepEqual(inteiros({ pontos: 1 }), []);
  assert.equal(inteiros([{ ...ponto, viram: "<i>" }])[0].viram, 0);
});
test("quantas pessoas viram e há quantos dias", () => {
  assert.deepEqual([0, 1, 7].map(viram), ["ninguém confirmou ainda", "1 pessoa viu", "7 pessoas viram"]);
  assert.equal(frase(viram(0)), "Ninguém confirmou ainda.");
  const hoje = new Date("2027-01-01T15:00:00Z");
  assert.deepEqual(["2027-01-01", "2026-12-31", "2026-12-20"].map((d) => haDias(d, hoje)), ["hoje", "há 1 dia", "há 12 dias"]);
  // De manhã cedo também: a conta é de dia para dia, e não de 24 em 24 horas.
  assert.deepEqual(["2027-01-01", "2026-12-31", "2026-12-24"].map((d) => haDias(d, new Date(2027, 0, 1, 9))), ["hoje", "há 1 dia", "há 8 dias"]);
  assert.deepEqual(["2027-01-01", "2026-12-31"].map((d) => haDias(d, new Date(2027, 0, 1, 23, 59))), ["hoje", "há 1 dia"]);
});
test("a lista junta o que o servidor diz com o que só o aparelho sabe", () => {
  const [p] = juntar([{ ...ponto, rua: "de fora", obra: "de fora" }], [{ id: "a1", rua: "Avenida Brasil", obra: "", comFoto: true }]);
  assert.deepEqual([p.rua, p.obra, p.comFoto, p.viram], ["Avenida Brasil", "", true, 7]);
  assert.deepEqual(juntar([{ ...ponto, situacao: "constructor" }], []), []);
  assert.deepEqual(juntar([], [ponto]), []);
});
test("a linha do mapa diz primeiro o que precisa de atenção", () => {
  const l = (...s) => s.map((situacao) => ({ situacao }));
  assert.equal(chamada(l("mapa", "recusada", "tirada")), "uma foto não entrou no mapa");
  assert.equal(chamada(l("recusada", "recusada")), "2 fotos não entraram no mapa");
  assert.equal(chamada(l("mapa", "tirada")), "um ponto saiu do mapa");
  assert.equal(chamada([{ situacao: "recusada", conferido: true }]), "1 problema");
  assert.equal(chamada(l("mapa", "esperando", "denovo")), "3 problemas");
});
test("o motivo é sempre uma frase escrita por nós", () => {
  assert.equal(motivoDe("placa")[0], "Ela mostra a placa de um carro");
  for (const m of ["<b>texto livre</b>", "toString", undefined]) assert.equal(motivoDe(m)[0], "Ela não segue as regras");
});
test("as regras inteiras na tela, e só com ligações do próprio site", () => {
  const t = regrasNaTela();
  assert.equal(t.match(/<h2>/g).length, TEXTO.match(/^## /gm).length);
  assert.equal(t.match(/<li>/g).length, TEXTO.match(/^- /gm).length);
  assert.deepEqual([...t.matchAll(/href="(.+?)"/g)].map((m) => m[1]), ["https://orcamento.com.br/termos", "https://orcamento.com.br/privacidade"]);
  assert.ok(!/\*\*|\]\(|^#/m.test(t.replace(/<[^>]+>/g, "")));
});
test("o mapa só pode ser ligado com a data das regras escrita", () => assert.ok(!LIGADO.vizinhos || /^\d{4}-\d\d-\d\d$/.test(REGRAS.data)));
test("o código é sorteado, só quando precisa, e é sempre o mesmo neste aparelho", () => {
  assert.equal(codigo(), null);
  const c = codigo(true);
  assert.match(c, /^[0-9a-f]{32}$/);
  assert.equal(codigo(true), c);
});
test("as telas desta parte não tomam o lugar das que funcionam sem servidor", () => {
  assert.ok(sua("") && sua("meus") && sua("regras"));
  for (const t of ["tipo", "rua", "obra", "onde", "texto"]) assert.ok(!sua(t), t);
});
