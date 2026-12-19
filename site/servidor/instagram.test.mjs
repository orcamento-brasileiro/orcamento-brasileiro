// Testes da busca de cidade pela DM do Instagram. Rodar dentro de site/:  node --test servidor/
import assert from "node:assert/strict";
import { createHmac } from "node:crypto";
import { test } from "node:test";
import { assinaturaConfere, atender, buscar, lerAviso, montarIndice, responder } from "./instagram.ts";

const ix = montarIndice([
  ["São Paulo", "SP", "/cidades/sp/sao-paulo", 11451999, 3550308],
  ["Rio de Janeiro", "RJ", "/cidades/rj/rio-de-janeiro", 6211223, 3304557],
  ["Brasília (Distrito Federal)", "DF", "/cidades/df/brasilia", 2923369, 53],
  ["Campinas", "SP", "/cidades/sp/campinas", 1139047, 3509502],
  ["São José dos Campos", "SP", "/cidades/sp/sao-jose-dos-campos", 697054, 3549904],
  ["São José", "SC", "/cidades/sc/sao-jose", 270299, 4216602],
  ["São José do Rio Preto", "SP", "/cidades/sp/sao-jose-do-rio-preto", 480393, 3549805],
  ["Itapetininga", "SP", "/cidades/sp/itapetininga", 157790, 3522307],
  ["Anápolis", "GO", "/cidades/go/anapolis", 398869, 5201108],
  ["Goiás", "GO", "/cidades/go/goias", 24071, 5208905],
  ["Natal", "RN", "/cidades/rn/natal", 751300, 2408102],
  ["Rio Grande", "RS", "/cidades/rs/rio-grande", 191900, 4315602],
  ["Feliz Natal", "MT", "/cidades/mt/feliz-natal", 10521, 5103700],
  ["Bom Jesus", "PI", "/cidades/pi/bom-jesus", 28796, 2201903],
  ["Bom Jesus", "RS", "/cidades/rs/bom-jesus", 11309, 4302303],
  ["Bonito", "MS", "/cidades/ms/bonito", 23659, 5002209],
  ["Bonito", "PA", "/cidades/pa/bonito", 12622, 1501600],
  ["Esperança", "PB", "/cidades/pb/esperanca", 31231, 2506004],
  ["Pau D'Arco", "PA", "/cidades/pa/pau-d-arco", 6931, 1505551],
  ["Governador Dix-Sept Rosado", "RN", "/cidades/rn/governador-dix-sept-rosado", 12374, 2404309],
]);
const videos = { "3509502": { instagram: "https://www.instagram.com/reel/AbCdEfGhIjK/" }, "5300108": { instagram: "https://www.instagram.com/reel/BrasiliaXYZ/" } };
const achou = (texto) => { const a = buscar(texto, ix); return a.tipo === "uma" ? `${a.cidade.nome} ${a.cidade.uf}` : a.tipo === "varias" ? a.cidades.map((c) => `${c.nome} ${c.uf}`).join(" | ") : a.tipo; };

test("nome exato, com ou sem acento, estado e pontuação", () => {
  for (const t of ["Campinas", "campinas", "CAMPINAS SP", "Campinas - SP", "Campinas/SP", "campinas são paulo"]) assert.equal(achou(t), "Campinas SP", t);
  assert.equal(achou("sao jose dos campos"), "São José dos Campos SP");
  assert.equal(achou("São José"), "São José SC");
  assert.equal(achou("pau d arco"), "Pau D'Arco PA");
  assert.equal(achou("Pau D’Arco"), "Pau D'Arco PA");
  assert.equal(achou("governador dix sept rosado"), "Governador Dix-Sept Rosado RN");
  assert.equal(achou("Brasília"), "Brasília DF");
});

test("o estado escrito depois do nome escolhe a cidade", () => {
  assert.equal(achou("Anápolis Goiás"), "Anápolis GO");
  assert.equal(achou("Natal Rio Grande do Norte"), "Natal RN");
  assert.equal(achou("Bonito no Pará"), "Bonito PA");
  assert.equal(achou("bom jesus rs"), "Bom Jesus RS");
});

test("mesmo nome em mais de um estado: pergunta qual, a maior primeiro", () => {
  assert.equal(achou("Bom Jesus"), "Bom Jesus PI | Bom Jesus RS");
  const [m] = responder(buscar("Bonito", ix), videos);
  assert.deepEqual(m.quick_replies.map((b) => [b.title, b.payload]), [["Bonito MS", "mun-5002209"], ["Bonito PA", "mun-1501600"]]);
});

test("frases em volta do nome", () => {
  assert.equal(achou("Quero o vídeo de Itapetininga por favor"), "Itapetininga SP");
  assert.equal(achou("Vocês poderiam fazer o de Itapetininga? Moro aqui há 20 anos"), "Itapetininga SP");
  assert.equal(achou("manda o link de campinas pfv"), "Campinas SP");
});

test("apelidos, pedaço do nome e erro de digitação", () => {
  assert.equal(achou("rio"), "Rio de Janeiro RJ");
  assert.equal(achou("campnas"), "Campinas SP");
  assert.equal(achou("itapetiniga sp"), "Itapetininga SP");
  assert.equal(achou("sao jose dos canpos"), "São José dos Campos SP");
  assert.equal(achou("sao jose do rio pre"), "São José do Rio Preto SP");
  assert.equal(buscar("campnas", ix).aproximada, true);
});

test("estado, cumprimento e conversa não viram cidade", () => {
  assert.deepEqual(buscar("Rio Grande do Sul", ix), { tipo: "estado", uf: "RS" });
  assert.deepEqual(buscar("Goiás", ix), { tipo: "estado", uf: "GO" });
  assert.equal(achou("São Paulo"), "São Paulo SP");
  for (const t of ["oi", "Bom dia!", "Quero ver a minha cidade"]) assert.equal(achou(t), "saudacao", t);
  for (const t of ["Feliz natal pra vocês!", "Parabéns pelo trabalho", "Obrigado", "👏👏👏", "Vocês são de esquerda ou de direita?",
    "que esperança de mudar isso", "Bonito lugar", "A saúde aqui é uma vergonha, ninguém faz nada"]) assert.equal(achou(t), "silencio", t);
  assert.equal(achou("Feliz Natal MT"), "Feliz Natal MT");
  assert.equal(achou("Esperança"), "Esperança PB");
  assert.equal(achou("xyzabc"), "nenhuma");
});

test("a resposta traz a página da prefeitura e o Reel, se houver", () => {
  const com = responder(buscar("Campinas", ix), videos);
  assert.equal(com.length, 2);
  assert.match(com[0].text, /^Campinas \(SP\)\n.*\nhttps:\/\/orcamentobrasileiro\.com\.br\/cidades\/sp\/campinas\/prefeitura\/$/);
  assert.match(com[1].text, /https:\/\/www\.instagram\.com\/reel\/AbCdEfGhIjK\/$/);
  assert.equal(responder(buscar("Itapetininga", ix), videos).length, 1);
  // Brasília está na lista com o código 53 e nos vídeos com o 5300108.
  assert.equal(responder(buscar("Brasília", ix), videos).length, 2);
  // Um endereço fora da forma esperada não é repassado.
  assert.equal(responder(buscar("Campinas", ix), { "3509502": { instagram: "https://exemplo.com/x" } }).length, 1);
  assert.deepEqual(responder({ tipo: "silencio" }, videos), []);
});

const aviso = (message, de = "17841400000000001") => ({ object: "instagram", entry: [{ id: "17841499999999999", time: 1, messaging: [{ sender: { id: de }, recipient: { id: "17841499999999999" }, timestamp: 1, message }] }] });

test("o aviso da Meta: só texto de outra pessoa", () => {
  const lida = { conta: "17841499999999999", de: "17841400000000001", texto: "Campinas", botao: null, mid: "m1" };
  assert.deepEqual(lerAviso(aviso({ mid: "m1", text: "Campinas" })), [lida]);
  // O mesmo aviso no outro formato que a Meta usa: `changes`, com field "messages".
  const emChanges = { object: "instagram", entry: [{ id: "17841499999999999", time: 1, changes: [
    { field: "messages", value: { sender: { id: "17841400000000001" }, recipient: { id: "17841499999999999" }, timestamp: 1, message: { mid: "m1", text: "Campinas" } } },
    { field: "comments", value: { id: "1", text: "Campinas" } },
  ] }] };
  assert.deepEqual(lerAviso(emChanges), [lida]);
  assert.deepEqual(lerAviso(aviso({ mid: "m2", text: "Campinas", is_echo: true })), []);
  assert.deepEqual(lerAviso(aviso({ mid: "m3", text: "Campinas" }, "17841499999999999")), []);
  assert.deepEqual(lerAviso(aviso({ mid: "m4", attachments: [{ type: "image" }] })), []);
  assert.deepEqual(lerAviso(aviso({ mid: "m5", text: "que legal", reply_to: { story: { id: "1" } } })), []);
  assert.deepEqual(lerAviso({ object: "page", entry: [] }), []);
  assert.deepEqual(lerAviso(null), []);
});

test("o botão tocado responde direto pela cidade; um payload estranho é ignorado", () => {
  const [m] = lerAviso(aviso({ mid: "m6", text: "Bonito PA", quick_reply: { payload: "mun-1501600" } }));
  assert.match(atender(m, ix, videos)[0].text, /^Bonito \(PA\)/);
  const [ruim] = lerAviso(aviso({ mid: "m7", text: "Campinas", quick_reply: { payload: "https://exemplo.com" } }));
  assert.equal(ruim.botao, null);
  assert.match(atender(ruim, ix, videos)[0].text, /^Campinas \(SP\)/);
});

test("a assinatura do aviso", async () => {
  const corpo = new TextEncoder().encode(JSON.stringify(aviso({ mid: "m8", text: "Campinas" })));
  const certa = `sha256=${createHmac("sha256", "segredo-de-teste").update(corpo).digest("hex")}`;
  assert.equal(await assinaturaConfere("segredo-de-teste", corpo.buffer, certa), true);
  assert.equal(await assinaturaConfere("outro-segredo", corpo.buffer, certa), false);
  assert.equal(await assinaturaConfere("segredo-de-teste", new TextEncoder().encode("{}").buffer, certa), false);
  assert.equal(await assinaturaConfere("segredo-de-teste", corpo.buffer, null), false);
  assert.equal(await assinaturaConfere("", corpo.buffer, certa), false);
});
