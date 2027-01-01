// O mapa dos problemas apontados pelos moradores: DESLIGADO (ligado.js). Com ele desligado, este arquivo nem é carregado. Para ligar, falta quem guarde os pontos, quem
// confira cada foto antes de ela aparecer, o texto das regras e o dono escolher as cidades (README.md, "O que está desligado").
// O servidor, quando existir, responde a (VITE_VIZINHOS):
//   GET  /pontos/<ibge>.json    {pontos: [{id, tipo, caso, lng, lat, dia: "2027-01-12", viram, foto: endereço ou null}]}, só o que já foi conferido
//   POST /pontos                {ibge, tipo, caso, lng, lat, foto: a imagem em texto, ou ""}: sem nome, e-mail, telefone nem código do aparelho
//   POST /pontos/<id>           {resposta: "ainda" ou "consertou"}; com três "consertou", o ponto sai do mapa
//   POST /pontos/<id>/errado    {motivo}; "pessoa" esconde a foto na hora, e ela é conferida de novo
import { combinou, combinar, respondi, responder } from "./dados.js";
import { desenho } from "./desenhos.js";
import { nomeDoCaso, TIPOS } from "./problemas.js";
import { abrirCartao, barraDoAlto, botaoVoltar, desviar, esperar, milhar, pintar, semDados, SETA } from "./telas.js";
import { deCidade, emCidade, escapar as x } from "./texto.js";

const SERVIDOR = import.meta.env?.VITE_VIZINHOS || "";
const figura = ([nome, cor], classe = "") => desenho(nome, `cor-${cor} ${classe}`.trim());
const tela = (nome, titulo, voltar, html, ligar) => ({ nome, titulo, ligar, html: `<main class="cheia assunto cor-geral apontar">
    ${barraDoAlto(voltar)}
    <div class="miolo">${html}</div>
  </main>` });
async function pedir(onde, corpo) {
  if (!SERVIDOR) throw new Error("desligado");
  const r = await fetch(`${SERVIDOR}${onde}`, { signal: AbortSignal.timeout(20000), ...(corpo ? { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(corpo) } : {}) });
  if (!r.ok) throw new Error(r.status);
  return corpo ? null : r.json();
}
/** Os pontos de uma cidade, só enquanto o aplicativo está aberto. O servidor é de fora: o que não tem a forma certa não entra. */
let daqui = null;
async function pontosDe(c) {
  if (daqui?.ibge !== c.ibge) { const { pontos = [] } = await pedir(`/pontos/${c.ibge}.json`); daqui = { ibge: c.ibge, pontos: pontos.filter((p) => TIPOS[p.tipo] && Number.isFinite(p.lng) && Number.isFinite(p.lat) && /^[\w-]{1,40}$/.test(p.id)) }; }
  return daqui.pontos;
}
export const viram = (n) => (n === 1 ? "1 pessoa viu" : `${milhar(n)} pessoas viram`);
export const haDias = (dia, hoje = new Date()) => { const n = Math.max(0, Math.floor((hoje - new Date(`${dia}T12:00:00-03:00`)) / 864e5)); return n === 0 ? "hoje" : n === 1 ? "há 1 dia" : `há ${milhar(n)} dias`; };
/** Com o ponto de outra pessoa na tela, a foto só abre se veio do nosso servidor. */
const nossa = (foto) => (SERVIDOR && foto?.startsWith(`${SERVIDOR}/`) ? foto : "");

function telaDoMapa(c, pontos) {
  const mais = [...pontos].sort((a, b) => b.viram - a.viram).slice(0, 5);
  return tela("Mapa", "O que precisa de conserto", botaoVoltar("#/menu", "Menu"), `
      <h1 tabindex="-1">O que precisa de conserto ${x(emCidade(c.nome))}</h1>
      <div class="ruas"><div id="ruas"></div><small>© OpenStreetMap</small></div>
      <a class="botao" href="#/apontar/${combinou() ? "tipo" : "combinado"}">Apontar um problema</a>
      ${mais.length ? `<h2>O que mais gente viu</h2><ul class="perguntas menores">${mais.map((p) => `<li><a href="#/apontar/ponto/${p.id}"><span><b>${x(nomeDoCaso(p))}</b><small>${viram(p.viram)}</small></span>${SETA}</a></li>`).join("")}</ul>` : `<p class="nota">Ninguém apontou nada aqui ainda.</p>`}`, async (onde) => {
    const quadro = onde.querySelector(".ruas");
    let ruas = null;
    addEventListener("hashchange", () => { ruas?.mapa.remove(); ruas = null; }, { once: true });
    try { ruas = await (await import("./ruas.js")).abrirRuas(onde.querySelector("#ruas"), { cidade: c, mexeu: () => {} }); } catch { quadro.hidden = true; return; }
    if (!quadro.isConnected) return ruas.mapa.remove();
    for (const p of pontos) ruas.marcar([p.lng, p.lat], `<a class="ponto" href="#/apontar/ponto/${p.id}" aria-label="${x(nomeDoCaso(p))}">${figura(TIPOS[p.tipo].icone)}</a>`);
    quadro.classList.add("pronto");
  });
}
const COMBINADOS = [["Só o que é de todos", "Rua, praça, escola, posto. Nada de dentro da casa de alguém."], ["Sem rosto, nome nem placa de carro", "A foto é do problema, não de uma pessoa."], ["Só o que você viu", "A foto é conferida antes de aparecer. O que ofende ou inventa sai do mapa."]];
const telaDoCombinado = () => tela("Combinados", "Três combinados", botaoVoltar("#/apontar", "Mapa"), `
      <h1 tabindex="-1">Três combinados antes de apontar</h1>
      <ol class="em-passos">${COMBINADOS.map(([t, s], i) => `<li><i>${i + 1}</i><span><b>${t}</b>${s}</span></li>`).join("")}</ol>
      <button type="button" class="botao">Combinado</button>
      <p class="nota">Aparece só na primeira vez.</p>`, (onde) => { onde.querySelector(".botao").onclick = () => { combinar(); desviar("#/apontar/tipo"); }; });

function telaDoPonto(c, p) {
  const foto = nossa(p.foto), ja = respondi(p.id);
  return tela(nomeDoCaso(p), nomeDoCaso(p), botaoVoltar("#/apontar", "Mapa"), `
      <h1 tabindex="-1">${x(nomeDoCaso(p))}</h1>
      <p class="texto">Apontado ${haDias(p.dia)}. ${viram(p.viram)}.</p>
      ${foto ? `<div class="foto"><img src="${x(foto)}" alt="A foto de quem apontou"></div>` : ""}
      <h2>Você passou por lá?</h2>
      <div class="escolher" role="group" aria-label="Você passou por lá?"><button type="button" data-r="ainda" aria-pressed="${ja === "ainda"}">Ainda está assim</button><button type="button" data-r="consertou" aria-pressed="${ja === "consertou"}">Já consertaram</button></div>
      <p class="nota" role="status"></p>
      <ul class="perguntas menores"><li><div><b>Quando sai do mapa?</b><small>Quando 3 pessoas disserem que já consertaram.</small></div></li></ul>
      <a class="simples" href="#/apontar/errado/${p.id}">Isto não devia estar aqui</a>`, (onde) => {
    const aviso = onde.querySelector("[role=status]"), botoes = [...onde.querySelectorAll("[data-r]")], dizer = () => { aviso.textContent = respondi(p.id) ? "A sua resposta foi contada, sem o seu nome." : ""; };
    const travar = (sim) => botoes.forEach((b) => { b.disabled = sim; });
    travar(!!ja);
    dizer();
    botoes.forEach((b) => { b.onclick = async () => {
      travar(true);
      try { await pedir(`/pontos/${p.id}`, { resposta: b.dataset.r }); responder(p.id, b.dataset.r); b.setAttribute("aria-pressed", "true"); dizer(); } catch { travar(false); aviso.textContent = "Não deu para mandar. Confira a internet e tente de novo."; }
    }; });
  });
}
const MOTIVOS = [["pessoa", "Mostra uma pessoa ou uma placa"], ["falso", "O problema não existe"], ["ofensa", "Ofende alguém"], ["outro", "Outro motivo"]];
const telaDoErrado = (p) => tela("O que há de errado?", "O que há de errado?", botaoVoltar(`#/apontar/ponto/${p.id}`, nomeDoCaso(p)), `
      <h1 tabindex="-1">O que há de errado?</h1>
      <p class="texto">O ponto é conferido de novo. Se não puder ficar, sai do mapa.</p>
      <div class="motivos">${MOTIVOS.map(([m, nome]) => `<button type="button" class="contorno" data-m="${m}">${nome}</button>`).join("")}</div>
      <p class="nota" role="status">O aviso vai sem o seu nome.</p>`, (onde) => {
  const bs = [...onde.querySelectorAll("[data-m]")], aviso = onde.querySelector("[role=status]");
  bs.forEach((b) => { b.onclick = async () => {
    bs.forEach((o) => { o.disabled = true; });
    try { await pedir(`/pontos/${p.id}/errado`, { motivo: b.dataset.m }); aviso.textContent = "Recebemos o aviso. O ponto vai ser conferido de novo."; if (b.dataset.m === "pessoa") p.foto = null; } catch { bs.forEach((o) => { o.disabled = false; }); aviso.textContent = "Não deu para mandar. Confira a internet e tente de novo."; }
  }; });
});
const telaAnotado = (tipo, c) => tela("Anotado", "Anotado", botaoVoltar("#/apontar", "Mapa"), `
      ${figura(TIPOS[tipo].icone)}
      <h1 tabindex="-1">Anotado. Quer que ${c.uf === "DF" ? "o governo" : "a prefeitura"} responda?</h1>
      <p class="texto">Mande também para a ouvidoria. Lá, a lei dá 30 dias para a resposta, que podem virar 60.</p>
      <a class="botao" href="#/apontar/${tipo}/texto">Ver o texto pronto</a>
      <ul class="perguntas menores"><li><div><b>Por que mandar para os dois?</b><small>Aqui, os vizinhos confirmam. Na ouvidoria, é obrigatório responder.</small></div></li><li><div><b>E se não responderem?</b><small>Dá para levar à Câmara ${c.uf === "DF" ? "Legislativa" : "de Vereadores"} e ao Ministério Público.</small></div></li></ul>
      <p class="nota">A foto é conferida antes de aparecer para os outros. Lei 13.460, de 2017, artigo 16.</p>`);

/** As telas desta parte: o endereço sem nada é o mapa. */
export const sua = (parte) => !parte || ["combinado", "ponto", "errado", "anotado"].includes(parte);
export async function abrir([parte, qual], c, mostrar) {
  if (parte === "combinado") return pintar(telaDoCombinado(), mostrar);
  if (parte === "anotado") return TIPOS[qual] ? pintar(telaAnotado(qual, c), mostrar) : desviar("#/apontar");
  const rota = location.hash;
  let pontos;
  try { pontos = await esperar(pontosDe(c), mostrar); } catch { return semDados({ de: deCidade(c.nome) }, mostrar, "Não deu para abrir o mapa dos vizinhos"); }
  if (location.hash !== rota) return;
  if (!parte) return pintar(telaDoMapa(c, pontos), mostrar);
  const p = pontos.find((k) => k.id === qual);
  return p ? pintar(parte === "ponto" ? telaDoPonto(c, p) : telaDoErrado(p), mostrar) : desviar("#/apontar");
}
/** Manda o ponto para o mapa: o tipo, o lugar e a foto. Nada sobre a pessoa. */
export async function mandarPonto(c, { tipo, caso, ponto: [lng, lat], foto }, botao) {
  const imagem = foto ? await new Promise((certo, erro) => { const l = new FileReader(); l.onload = () => certo(l.result.split(",")[1]); l.onerror = () => erro(l.error); l.readAsDataURL(foto.arquivo); }) : "";
  try { await pedir("/pontos", { ibge: c.ibge, tipo, caso, lng, lat, foto: imagem }); return true; } catch { abrirCartao("Não deu para mandar", "<p>Confira a internet e tente de novo.</p>", botao); return false; }
}
