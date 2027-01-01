// O contato da ouvidoria no texto pronto. Os números e os endereços daqui são inventados.
import assert from "node:assert/strict";
import test from "node:test";
globalThis.location ??= { hash: "" };
globalThis.addEventListener ??= () => {};
const { contatosDaOuvidoria } = await import("../src/ouvidoria.js");
const { contatos } = await import("../scripts/ouvidorias.mjs");

const pedido = { c: { nome: "Cidade Exemplo", uf: "MG" }, q: { a: "a prefeitura", da: "da prefeitura" }, texto: "Há um buraco & lama.\n\nPeço o conserto.", assunto: "Buraco na rua, Cidade Exemplo", foto: false };
const links = (r) => [...(r.principal + r.outros).matchAll(/href="([^"]*)"/g)].map(([, h]) => h);

test("com tudo: e-mail com o texto escrito, a página e o telefone; a procura na internet fica na nota", () => {
  const r = contatosDaOuvidoria({ p: "https://www.exemplo.mg.gov.br/ouvidoria", t: "(34) 3000-0000", e: "ouvidoria@exemplo.mg.gov.br", d: "2027-01-01" }, pedido);
  const [email, pagina, telefone] = links(r);
  assert.match(r.principal, /class="botao".*Mandar por e-mail.*O texto já vai escrito/);
  assert.match(email, /^mailto:ouvidoria@exemplo\.mg\.gov\.br\?subject=Buraco%20na%20rua/);
  assert.ok(email.includes("buraco%20%26%20lama.%0D%0A%0D%0APe%C3%A7o"));
  assert.deepEqual([pagina, telefone], ["https://www.exemplo.mg.gov.br/ouvidoria", "tel:+553430000000"]);
  assert.match(r.nota, /vistos em 01\/01\/2027.*google\.com/);
});
test("só com o contato geral, diz que ele é da prefeitura, e não da ouvidoria", () => {
  const r = contatosDaOuvidoria({ tg: "(34) 3000-0001", eg: "contato@exemplo.mg.gov.br", d: "2027-01-01" }, pedido);
  assert.match(r.principal, /Mandar para o e-mail da prefeitura.*não achamos o da ouvidoria/);
  assert.match(r.outros, /Ligar para a prefeitura/);
  assert.ok(!(r.principal + r.outros).includes("Ligar para a ouvidoria"));
});
test("o da ouvidoria vem antes do geral, mesmo sendo só a página ou só o telefone", () => {
  assert.match(contatosDaOuvidoria({ p: "https://a.gov.br/o", eg: "geral@a.gov.br", d: "2027-01-01" }, pedido).principal, /Abrir a página da ouvidoria/);
  const r = contatosDaOuvidoria({ t: "(34) 3000-0000", eg: "geral@a.gov.br", d: "2027-01-01" }, pedido);
  assert.match(r.principal, /Ligar para a ouvidoria/);
  assert.match(r.outros, /Mandar para o e-mail da prefeitura/);
});
test("sem contato nenhum, fica a procura na internet, como antes", () => {
  const r = contatosDaOuvidoria(null, pedido);
  assert.match(r.principal, /Procurar a ouvidoria/);
  assert.deepEqual([links(r).length, r.nota], [1, ""]);
});
test("0800 e 162 discam sem o +55", () => {
  for (const [t, n] of [["0800 000 0000", "tel:08000000000"], ["162", "tel:162"]]) assert.deepEqual(links(contatosDaOuvidoria({ t, d: "2027-01-01" }, pedido)), [n]);
});
test("o arquivo: só cidade com contato, endereço que não é página fica fora, e o geral só vai quando falta o da ouvidoria", () => {
  const csv = ["ibge,uf,cidade,pagina,telefone,email,telefone_geral,email_geral,fonte,data",
    '1,MG,"Um, Dois",https://a.gov.br/o,(34) 3000-0000,,(34) 3000-0001,geral@a.gov.br,https://a.gov.br,2027-01-01', "2,MG,Nada,,,,,,,2027-01-01", "3,MG,Torta,javascript:x,,,(34) 3000-0002,,,2027-01-01"].join("\n");
  assert.deepEqual(contatos(csv), { 1: { p: "https://a.gov.br/o", t: "(34) 3000-0000", eg: "geral@a.gov.br", d: "2027-01-01" }, 3: { tg: "(34) 3000-0002", d: "2027-01-01" } });
});
test("o ramal aparece escrito, mas não entra na ligação", () => {
  const r = contatosDaOuvidoria({ t: "(34) 3000-0000 ramal 211", d: "2027-01-01" }, pedido);
  assert.ok(r.principal.includes("ramal 211"));
  assert.equal(links(r)[0], "tel:+553430000000");
});
