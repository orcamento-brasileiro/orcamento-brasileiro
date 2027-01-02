// O mapa dos problemas apontados pelos moradores: DESLIGADO (ligado.js). Com ele desligado, este arquivo nem é carregado. Para ligar, falta o servidor, quem confira cada
// foto antes de ela aparecer, a leitura das regras por um advogado e o dono escolher as cidades (README.md, "O que está desligado"). Os pontos de quem está olhando são com meus.js.
// O servidor, quando existir, responde a (VITE_VIZINHOS). O `codigo` é sorteado pelo aplicativo (dados.js), vai só no corpo do pedido e nunca volta para ninguém:
//   GET  /pontos/<ibge>.json    {pontos: [{id, tipo, caso, lng, lat, dia: "2027-01-12", viram, foto: endereço ou null}]}, só o que já foi conferido. `viram`: quantas pessoas
//                               confirmaram, sem contar quem apontou
//   POST /pontos                {codigo, envio, ibge, tipo, caso, lng, lat, foto: a imagem em texto, ou "", troca: o ponto que esta foto substitui, ou ""} → {id}. Sem nome, e-mail nem telefone.
//                               403: este código mandou coisa proibida mais de uma vez. `envio` é sorteado para cada problema: o mesmo código com o mesmo envio é o mesmo ponto, com o que
//                               chegou por último, e não outro. Com a internet lenta, o pedido chega e a resposta se perde, e a pessoa toca de novo
//   POST /pontos/<id>           {codigo, resposta: "ainda" ou "consertou"}: vale a última de cada código. Com três "consertou", ou seis meses sem "ainda", o ponto sai do mapa
//   POST /pontos/<id>/errado    {codigo, motivo}: "pessoa" esconde a foto na hora, e ela é conferida de novo
//   POST /pontos/<id>/tirar     {codigo}: só quem mandou; a foto é apagada em até 30 dias
//   POST /pontos/<id>/conferir  {codigo}: quem mandou não concorda; uma vez por foto
//   Os quatro acima respondem só que deu certo (2xx), sem mais nada.
//   POST /meus                  {codigo} → {pontos: [{id, tipo, caso, lng, lat, ibge, dia, viram, situacao, motivo, conferido}]}, com as situações e os motivos de meus.js
import { figura, quem, tela } from "./apontar.js";
import { apontei, codigo, combinar, combinou, guardarApontei, respondi, responder, sortear } from "./dados.js";
import { abrirMeus, chamada, deMim, guardarFoto, meusPontos } from "./meus.js";
import { nomeDoCaso, TIPOS } from "./problemas.js";
import { REGRAS, regrasNaTela } from "./regras.js";
import { abrirCartao, botaoVoltar, desviar, esperar, milhar, pintar, semDados, SETA } from "./telas.js";
import { deCidade, emCidade, escapar as x } from "./texto.js";

const SERVIDOR = import.meta.env?.VITE_VIZINHOS || "";
export async function pedir(onde, corpo, espera = 20000) {
  if (!SERVIDOR) throw new Error("desligado");
  const r = await fetch(`${SERVIDOR}${onde}`, { signal: AbortSignal.timeout(espera), ...(corpo ? { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(corpo) } : {}) });
  if (!r.ok) throw new Error(r.status);
  const t = await r.text();
  return t ? JSON.parse(t) : {};
}
/** O servidor é de fora: o que não tem a forma certa não entra. */
export const inteiros = (pontos) => (Array.isArray(pontos) ? pontos : []).filter((p) => p && TIPOS[p.tipo] && Number.isFinite(p.lng) && Number.isFinite(p.lat) && Math.abs(p.lng) <= 180 && Math.abs(p.lat) <= 90 && typeof p.id === "string" && /^[\w-]{1,40}$/.test(p.id) && /^\d{4}-\d\d-\d\d$/.test(p.dia) && !Number.isNaN(Date.parse(p.dia))).map((p) => ({ ...p, viram: Math.max(0, Math.floor(Number(p.viram) || 0)) }));
/** Os pontos de uma cidade. O mapa pede de novo cada vez que abre; quem toca num ponto vê os que já vieram. */
let daqui = null;
export const esquecerPontos = () => { daqui = null; };
async function pontosDe(c, deNovo) {
  const tenho = daqui?.ibge === c.ibge;
  if (tenho && !deNovo) return daqui.pontos;
  try { daqui = { ibge: c.ibge, pontos: inteiros((await pedir(`/pontos/${c.ibge}.json`)).pontos) }; } catch (e) {
    if (e.message === "404") daqui = { ibge: c.ibge, pontos: [] };   // ninguém apontou nada nesta cidade
    else if (!tenho) throw e;
  }
  return daqui.pontos;
}
export const viram = (n) => (n === 0 ? "ninguém confirmou ainda" : n === 1 ? "1 pessoa viu" : `${milhar(n)} pessoas viram`);
export const haDias = (dia, hoje = new Date()) => { const n = Math.max(0, Math.round((hoje - new Date(`${dia}T12:00:00`)) / 864e5)); return n === 0 ? "hoje" : n === 1 ? "há 1 dia" : `há ${milhar(n)} dias`; };
export const frase = (t) => `${t.charAt(0).toUpperCase()}${t.slice(1)}.`;
export const SEM_REDE = "Não deu para mandar. Confira a internet e tente de novo.";
/** Com o ponto de outra pessoa na tela, a foto só abre se veio do nosso servidor. */
const nossa = (foto) => (SERVIDOR && typeof foto === "string" && foto.startsWith(`${SERVIDOR}/`) ? foto : "");
/** As regras de agora já têm o sim da pessoa? */
export const aceitou = () => combinou() >= REGRAS.sim;

// ---- O mapa ----
/** Sem internet, `pontos` é null: os dos vizinhos não aparecem, e apontar continua funcionando. */
function telaDoMapa(c, pontos, meus) {
  const mais = [...(pontos ?? [])].sort((a, b) => b.viram - a.viram).slice(0, 5);
  return tela("Mapa", "O que precisa de conserto", botaoVoltar("#/participar", "Participar"), `
      <h1 tabindex="-1">O que precisa de conserto ${x(emCidade(c.nome))}</h1>
      ${pontos ? `<div class="ruas"><div id="ruas"></div><small>© OpenStreetMap</small></div>` : `<p class="texto">Não deu para abrir o que os vizinhos apontaram. Você pode apontar mesmo assim.</p>`}
      <a class="botao" href="#/apontar/${aceitou() ? "tipo" : "combinado"}">Apontar um problema</a>
      ${meus.length ? `<ul class="perguntas menores"><li><a href="#/apontar/meus"><span><b>O que você apontou</b><small>${chamada(meus)}</small></span>${SETA}</a></li></ul>` : ""}
      ${mais.length ? `<h2>O que mais gente viu</h2><ul class="perguntas menores">${mais.map((p) => `<li><a href="#/apontar/ponto/${p.id}"><span><b>${x(nomeDoCaso(p))}</b><small>${viram(p.viram)}</small></span>${SETA}</a></li>`).join("")}</ul>` : pontos ? `<p class="nota">Ninguém apontou nada aqui ainda.</p>` : ""}`, async (onde) => {
    if (!pontos) return;
    const quadro = onde.querySelector(".ruas");
    let ruas = null;
    addEventListener("hashchange", () => { ruas?.mapa.remove(); ruas = null; }, { once: true });
    try { ruas = await (await import("./ruas.js")).abrirRuas(onde.querySelector("#ruas"), { cidade: c, mexeu: () => {} }); } catch { quadro.hidden = true; return; }
    if (!quadro.isConnected) return ruas.mapa.remove();
    for (const p of pontos) ruas.marcar([p.lng, p.lat], `<a class="ponto" href="#/apontar/ponto/${p.id}" aria-label="${x(nomeDoCaso(p))}">${figura(TIPOS[p.tipo].icone)}</a>`);
    quadro.classList.add("pronto");
  });
}

// ---- Os combinados e as regras ----
const COMBINADOS = [["Só o que é de todos", "Rua, praça, escola, posto. Nada de dentro da casa de alguém."], ["Sem rosto, nome nem placa de carro", "A foto é do problema, não de uma pessoa."], ["Só o que você viu", "A foto é conferida antes de aparecer. O que ofende ou inventa sai do mapa."], ["Só com 18 anos ou mais", "Se você é mais novo, peça a um adulto responsável para mandar."]];
const telaDoCombinado = () => tela("Combinados", "Quatro combinados", botaoVoltar("#/apontar", "Mapa"), `
      <h1 tabindex="-1">Quatro combinados antes de apontar</h1>
      <ul class="perguntas menores inteiras">${COMBINADOS.map(([t, s]) => `<li><div><b>${t}</b><small>${s}</small></div></li>`).join("")}</ul>
      <div class="lado-a-lado"><a class="contorno" href="#/apontar/regras">Ler as regras</a><button type="button" class="botao">Combinado</button></div>
      <p class="nota">${combinou() ? "As regras mudaram. Por isso, o aplicativo pede o seu sim de novo." : "Aparece só na primeira vez."}</p>`, (onde) => { onde.querySelector("button.botao").onclick = () => { combinar(REGRAS.sim); desviar("#/apontar/tipo"); }; });
const telaDasRegras = () => tela("Regras", "Regras para apontar um problema", aceitou() ? botaoVoltar("#/apontar", "Mapa") : botaoVoltar("#/apontar/combinado", "Combinados"), `
      <h1 tabindex="-1">Regras para apontar um problema</h1>
      ${REGRAS.data ? `<p class="nota">Valem desde ${REGRAS.data.split("-").reverse().join("/")}.</p>` : ""}
      <div class="regras">${regrasNaTela()}</div>`);

// ---- O ponto de outra pessoa ----
/** "Ainda está assim" e "Já consertaram". A pessoa pode mudar de resposta: vale a última. */
export const ESTADO = (id, titulo) => `<h2>${titulo}</h2>
      <div class="escolher" role="group" aria-label="${titulo}">${[["ainda", "Ainda está assim"], ["consertou", "Já consertaram"]].map(([r, nome]) => `<button type="button" data-r="${r}" aria-pressed="${respondi(id) === r}">${nome}</button>`).join("")}</div>
      <p class="nota" role="status" id="da-resposta">${respondi(id) ? "A sua resposta foi contada, sem o seu nome." : ""}</p>`;
/** Diz se foi. */
export async function mandarEstado(id, resposta) {
  try { await pedir(`/pontos/${id}`, { codigo: codigo(true), resposta }); } catch { return false; }
  responder(id, resposta);
  esquecerPontos();
  return true;
}
export function ligarEstado(onde, id) {
  const aviso = onde.querySelector("#da-resposta"), botoes = [...onde.querySelectorAll("[data-r]")];
  botoes.forEach((b) => { b.onclick = async () => {
    botoes.forEach((o) => { o.disabled = true; });
    const foi = await mandarEstado(id, b.dataset.r);
    if (foi) botoes.forEach((o) => o.setAttribute("aria-pressed", String(o === b)));
    aviso.textContent = foi ? "A sua resposta foi contada, sem o seu nome." : SEM_REDE;
    botoes.forEach((o) => { o.disabled = false; });
  }; });
}
function telaDoPonto(p) {
  const foto = nossa(p.foto);
  return tela(nomeDoCaso(p), nomeDoCaso(p), botaoVoltar("#/apontar", "Mapa"), `
      <h1 tabindex="-1">${x(nomeDoCaso(p))}</h1>
      <p class="texto">Apontado ${haDias(p.dia)}. ${frase(viram(p.viram))}</p>
      ${foto ? `<div class="foto"><img src="${x(foto)}" alt="A foto de quem apontou"></div>` : ""}
      ${ESTADO(p.id, "Você passou por lá?")}
      <ul class="perguntas menores inteiras"><li><div><b>Quando sai do mapa?</b><small>Quando 3 pessoas disserem que já consertaram.</small></div></li></ul>
      <a class="simples" href="#/apontar/errado/${p.id}">Isto não devia estar aqui</a>`, (onde) => ligarEstado(onde, p.id));
}
const MOTIVOS = [["pessoa", "Mostra uma pessoa ou uma placa"], ["falso", "O problema não existe"], ["ofensa", "Ofende alguém"], ["outro", "Outro motivo"]];
const telaDoErrado = (p) => tela("O que há de errado?", "O que há de errado?", botaoVoltar(`#/apontar/ponto/${p.id}`, nomeDoCaso(p)), `
      <h1 tabindex="-1">O que há de errado?</h1>
      <p class="texto">O ponto é conferido de novo. Se não puder ficar, sai do mapa.</p>
      <ul class="perguntas menores">${MOTIVOS.map(([m, nome]) => `<li><button type="button" data-m="${m}"><b>${nome}</b>${SETA}</button></li>`).join("")}</ul>
      <p class="nota" role="status">O aviso vai sem o seu nome.</p>`, (onde) => {
  const bs = [...onde.querySelectorAll("[data-m]")], aviso = onde.querySelector("[role=status]");
  bs.forEach((b) => { b.onclick = async () => {
    bs.forEach((o) => { o.disabled = true; });
    try { await pedir(`/pontos/${p.id}/errado`, { codigo: codigo(true), motivo: b.dataset.m }); aviso.textContent = "Recebemos o aviso. O ponto vai ser conferido de novo."; if (b.dataset.m === "pessoa") p.foto = null; } catch { bs.forEach((o) => { o.disabled = false; }); aviso.textContent = SEM_REDE; }
  }; });
});

// ---- Depois de mandar ----
const telaAnotado = (tipo, c) => tela("Anotado", "Anotado", botaoVoltar("#/apontar", "Mapa"), `
      ${figura(TIPOS[tipo].icone)}
      <h1 tabindex="-1">Anotado. Quer que ${quem(c).para} responda?</h1>
      <p class="texto">Mande também para a ouvidoria. Lá, a lei dá 30 dias para a resposta, que podem virar 60.</p>
      <a class="botao" href="#/apontar/${tipo}/texto">Ver o texto pronto</a>
      <ul class="perguntas menores inteiras"><li><div><b>Por que mandar para os dois?</b><small>Aqui, os vizinhos confirmam. Na ouvidoria, é obrigatório responder.</small></div></li><li><div><b>E se não responderem?</b><small>Dá para levar à Câmara ${c.uf === "DF" ? "Legislativa" : "de Vereadores"} e ao Ministério Público.</small></div></li></ul>
      <p class="nota">A foto é conferida antes de aparecer para os outros. Lei 13.460, de 2017, artigo 16.</p>`);

/** As telas desta parte: o endereço sem nada é o mapa. */
const DE_TODOS = ["combinado", "regras", "ponto", "errado", "anotado"], SO_MINHAS = ["meus", "meu", "tirar", "motivo"];
export const sua = (parte) => !parte || DE_TODOS.includes(parte) || SO_MINHAS.includes(parte);
export async function abrir([parte, qual], c, mostrar) {
  if (SO_MINHAS.includes(parte)) return abrirMeus([parte, qual], c, mostrar);
  if (parte === "combinado") return pintar(telaDoCombinado(), mostrar);
  if (parte === "regras") return pintar(telaDasRegras(), mostrar);
  if (parte === "anotado") return TIPOS[qual] ? pintar(telaAnotado(qual, c), mostrar) : desviar("#/apontar");
  if (parte === "ponto" && deMim(qual)) return desviar(`#/apontar/meu/${qual}`);
  const rota = location.hash;
  let pontos, meus = [];
  try { [pontos, meus] = await esperar(Promise.all([parte ? pontosDe(c) : pontosDe(c, true).catch(() => null), parte ? [] : meusPontos().catch(() => apontei())]), mostrar); } catch { if (location.hash === rota) semDados({ de: deCidade(c.nome) }, mostrar, "Não deu para abrir o mapa dos vizinhos"); return; }
  if (location.hash !== rota) return;
  if (!parte) return pintar(telaDoMapa(c, pontos, meus), mostrar);
  const p = pontos.find((k) => k.id === qual);
  return p ? pintar(parte === "ponto" ? telaDoPonto(p) : telaDoErrado(p), mostrar) : desviar("#/apontar");
}
/** Manda o ponto para o mapa: o tipo, o lugar e a foto. Nada sobre a pessoa. Devolve o código do ponto, ou null se não deu; `botao` diz onde está o botão
 *  na hora da resposta, que pode ser outro: a pessoa saiu da tela e voltou. */
export async function mandarPonto(c, problema, botao) {
  const { tipo, caso, obra, daLista, rua, ponto, foto, troca = "" } = problema;
  problema.envio ??= sortear();
  if (!aceitou()) { desviar("#/apontar/combinado"); return null; }
  try {
    const imagem = foto ? await new Promise((certo, erro) => { const l = new FileReader(); l.onload = () => certo(l.result.split(",")[1]); l.onerror = () => erro(l.error); l.readAsDataURL(foto.arquivo); }) : "";
    const { id } = await pedir("/pontos", { codigo: codigo(true), envio: problema.envio, ibge: c.ibge, tipo, caso, lng: ponto[0], lat: ponto[1], foto: imagem, troca }, 120000);   // a foto demora na internet fraca
    if (!/^[\w-]{1,40}$/.test(id)) throw new Error("resposta");
    // O nome da rua, o da obra e o da cidade não vão para o servidor: ficam aqui, para o texto da ouvidoria.
    guardarApontei([{ id, tipo, caso, obra, daLista, rua, lng: ponto[0], lat: ponto[1], ibge: c.ibge, cidade: { nome: c.nome, uf: c.uf, ibge: c.ibge }, dia: new Date().toLocaleDateString("sv-SE"), viram: 0, situacao: "esperando", comFoto: !!foto }, ...apontei().filter((p) => p.id !== troca && p.id !== id)]);
    await guardarFoto(id, foto?.arquivo);
    if (troca && troca !== id) await guardarFoto(troca, null);
    esquecerPontos();
    return id;
  } catch (e) {
    if (e.message === "403") abrirCartao("Este telefone não pode mandar", "<p>Fotos mandadas daqui desrespeitaram as regras mais de uma vez. Se você não concorda, escreva para contato@orcamentobrasileiro.com.br.</p>", botao());
    else abrirCartao("Não deu para mandar", "<p>Confira a internet e tente de novo.</p>", botao());
    return null;
  }
}
