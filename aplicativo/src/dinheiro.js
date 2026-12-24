// "Entrar no dinheiro": a tela é uma pilha de R$ 100, cada faixa com a altura do que vale. Tocar numa faixa entra nela, e ela se divide de novo, sem
// trocar de conta. Depois vêm as mesmas perguntas em todo assunto, uma resposta por tela. Por enquanto só a Saúde abre aqui; as outras áreas, as
// tabelas e a cidade sem arquivo continuam no site. As frases e os números vêm prontos de scripts/dinheiro.mjs.
import { DINHEIRO } from "./dados.js";
import { bandeira, desenhoDaArea, desenhoDoLugar } from "./desenhos.js";
import { escapar as x, simples } from "./texto.js";

const SITE = import.meta.env?.VITE_SITE || "https://orcamentobrasileiro.com.br";
const reais = (n) => `R$\u00a0${n}`;
const milhar = (n) => new Intl.NumberFormat("pt-BR").format(n);
const curto = (v) => (v >= 1e9 ? `${milhar(+(v / 1e9).toFixed(1))}\u00a0bi` : v >= 1e6 ? `${milhar(+(v / 1e6).toFixed(1))}\u00a0mi` : `${milhar(Math.round(v / 1e3))}\u00a0mil`);
const ponta = (d, classe) => `<svg class="${classe}" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/></svg>`;
const SETA = ponta("M9 5l7 7-7 7", "seta"), VOLTA = ponta("M15 5l-7 7 7 7", "volta");

// Onde cada área está na página da cidade, enquanto não tem tela aqui.
const NO_SITE = { 12: "educacao", 15: "ruas", 17: "ruas", 16: "ruas", "09": "previdencia", 28: "divida", "04": "com-o-que" };

// ---- Buscar o arquivo da cidade ----
let guardado = null;
/** O arquivo da cidade, ou null. O último fica no aparelho: a cidade escolhida abre também sem internet. */
async function carregar(ibge) {
  if (guardado?.ibge === ibge) return guardado;
  const antes = (() => { try { return JSON.parse(localStorage.getItem("dinheiro")); } catch { return null; } })();
  try {
    const r = await fetch(`${DINHEIRO}/${ibge}.json`, { signal: AbortSignal.timeout(6000) });
    if (!r.ok) throw new Error(r.status);
    guardado = await r.json();
    try { localStorage.setItem("dinheiro", JSON.stringify(guardado)); } catch { /* sem espaço: só não guarda */ }
  } catch { guardado = antes?.ibge === ibge ? antes : null; }
  return guardado;
}

// ---- Trocar de tela ----
// O caminho que a pessoa fez, para "voltar" voltar de verdade em vez de abrir a tela de antes por cima.
const trilha = [];
addEventListener("hashchange", () => { if (trilha.at(-2) === location.hash) trilha.pop(); else trilha.push(location.hash); });
trilha.push(location.hash);
/** Na tela de dentro, o botão de cima. */
const voltarPara = (tela) => { if (trilha.at(-2) === tela) history.back(); else trocar(tela); };
/** A próxima pergunta fica no lugar desta: um só "voltar" leva ao assunto. */
const trocar = (tela) => { trilha.pop(); location.replace(tela); };

/** A faixa tocada cresce até virar a tela (e encolhe na volta), onde o aparelho sabe fazer isso. */
function animar(jeito, desenhar) {
  if (!document.startViewTransition || matchMedia("(prefers-reduced-motion: reduce)").matches || !document.getElementById("tela").firstElementChild) return desenhar();
  document.documentElement.dataset.jeito = jeito;
  document.startViewTransition(desenhar).finished.finally(() => delete document.documentElement.dataset.jeito);
}

// ---- As peças ----
const TAMANHO = (n) => (n >= 24 ? "g" : n >= 14 ? "m" : "p");
const partes = (lista) => `<ul class="partes">${lista.map((p, i) => `<li class="${TAMANHO(p.n)} tom${Math.min(i, 3)}" style="flex-grow:${p.n}"><span>${x(p.nome)}</span><b>${reais(p.n)}</b></li>`).join("")}</ul>`;

function telaPilha(d, c) {
  const naCidade = `${SITE}${c.caminho}/`;
  return [`<main class="cheia">
    <div class="topo-pilha">
      <p class="de-quem">${bandeira("cidade", c)}<b>${x(c.nome)}</b></p>
      <h1 tabindex="-1">De cada ${reais(100)} que a prefeitura gastou em ${d.ano}</h1>
      ${d.aviso ? `<p class="atencao">${x(d.aviso)}</p>` : ""}
    </div>
    <div class="pilha">${d.areas.map((a) => `<a class="faixa area-${a.cod} ${TAMANHO(a.n)}" style="flex-grow:${Math.max(a.n, 1)}" href="${a.cod === "10" && d.saude ? "#/saude" : `${naCidade}#${NO_SITE[a.cod] ?? "para-onde"}`}">
      ${desenhoDaArea(a.cod)}<span class="nome">${x(a.nome)}${a.n >= 14 && a.sub && a.cod !== "outras" ? `<small>${x(a.sub)}</small>` : ""}</span><b>${a.texto ? `<span class="menos">menos de</span> ${reais(1)}` : reais(a.n)}</b></a>`).join("")}</div>
    <a class="tudo" href="${naCidade}">A página completa da cidade${SETA}</a>
  </main>`, c.nome];
}

const PERGUNTAS = [["muito", "É muito ou pouco?", "é muito ou pouco?"], ["resultado", "Dá resultado?", "dá resultado?"], ["quem", "Quem recebe o dinheiro?", "quem recebe?"], ["onde", "Onde sou atendido?", "onde sou atendido?"]];
/** Só as perguntas que esta cidade responde. */
const perguntasDe = (s) => PERGUNTAS.filter(([id]) => s[id]);

function telaSaude(d, c) {
  const s = d.saude;
  return [`<main class="cheia assunto">
    <div class="topo-assunto">
      <button type="button" class="voltar" data-para="#/dinheiro">${VOLTA}<span>${x(c.nome)}</span></button>
      <div class="titulo">${desenhoDaArea("10")}<h1 tabindex="-1">Saúde</h1><b><small>de ${reais(100)}</small>${reais(s.n)}</b></div>
    </div>
    ${s.partes.length ? partes(s.partes) : ""}
    <ul class="perguntas">${perguntasDe(s).map(([id, nome]) => `<li><a href="#/saude/${id}"><span><b>${nome}</b><small>${x(s[id].curta)}</small></span>${SETA}</a></li>`).join("")}</ul>
    <a class="tudo" href="${SITE}${c.caminho}/#saude">Todos os números da saúde${SETA}</a>
  </main>`, `Saúde em ${c.nome}`];
}

const RESPOSTAS = {
  muito(m, c, d) {
    const maior = Math.max(m.aqui, m.par ?? 0), vale = maior > 4000 ? 200 : 100, n = (v) => Math.max(1, Math.round(v / vale)), topo = n(maior);
    const monte = (nome, v, cheia) => `<div><div class="moedas${cheia ? " cheias" : ""}" style="height:${(100 * n(v)) / topo}%;max-height:${n(v) * 16}px">${"<i></i>".repeat(n(v))}</div><p>${x(nome)}<b>${reais(milhar(v))}</b></p></div>`;
    return `<h1 tabindex="-1">${x(m.frase)}</h1>
      <div class="montes">${monte(c.nome, m.aqui, true)}${m.par ? monte("Parecidas", m.par, false) : ""}</div>
      <p class="nota">Cada moeda vale ${reais(vale)}. ${x(m.nota)}</p>${d.aviso ? `<p class="atencao">${x(d.aviso)}</p>` : ""}`;
  },
  resultado(r) {
    return `<h1 tabindex="-1" id="frase"></h1>
      <div class="sinais" role="group" aria-label="Escolha o sinal">${r.sinais.map((s, i) => `<button type="button" data-sinal="${i}">${x(s.nome)}</button>`).join("")}</div>
      <div class="desenhado" id="desenhado"></div>
      <div class="junto"><p id="outras"></p><span class="selo" id="selo"></span></div>
      <p class="nota" id="aviso"></p>`;
  },
  quem(q) {
    return `<h1 tabindex="-1">${x(q.frase)}</h1>
      ${partes(q.partes)}
      ${q.lista ? `<h2>${x(q.lista.titulo)}</h2>
      <ul class="lista">${q.lista.itens.map((i) => `<li><span>${x(i.nome)}</span><b>${reais(curto(i.v))}</b></li>`).join("")}</ul>` : ""}`;
  },
  onde(o) {
    return `<h1 tabindex="-1">${x(o.frase)}</h1>
      <ul class="lugares">${o.tipos.map((t) => `<li>${desenhoDoLugar(t.tipo)}<b>${milhar(t.n)}</b><span>${x(t.nome)}</span></li>`).join("")}</ul>
      ${o.outros ? `<p class="nota">${x(o.outros)}</p>` : ""}
      <a class="procurar" href="#/saude/lugares">Procurar o do meu bairro${SETA}</a>`;
  },
};

/** 100 bolinhas (ou mil), as primeiras pintadas; ou as duas barras, para o que não é "de cada 100". */
function desenharSinal(s) {
  if (!s.de) {
    const maior = Math.max(s.v, s.par ?? 0) * 1.12, barra = (nome, v, cheia) => `<div class="barra"><p>${nome}<b>${milhar(v)}</b></p><span${cheia ? ' class="cheia-barra"' : ""} style="width:${(100 * v) / maior}%"></span></div>`;
    return `<div class="barras">${barra("Aqui", s.v, true)}${s.par ? barra("Parecidas", s.par, false) : ""}</div>`;
  }
  const colunas = s.de === 100 ? 10 : 40, linhas = s.de / colunas, passo = 10, raio = s.de === 100 ? 3.9 : 3.6, pintadas = Math.round(s.v);
  const bolas = (de, ate) => Array.from({ length: ate - de }, (_, k) => { const i = de + k; return `<circle cx="${(i % colunas) * passo + 5}" cy="${Math.floor(i / colunas) * passo + 5}" r="${raio}"/>`; }).join("");
  return `<svg class="bolas${s.de === 1000 ? " mil" : ""}" viewBox="0 0 ${colunas * passo} ${linhas * passo}" aria-hidden="true"><g class="pintada">${bolas(0, pintadas)}</g><g class="vazia">${bolas(pintadas, s.de)}</g></svg>`;
}
function ligarSinais(tela, r) {
  const botoes = [...tela.querySelectorAll("[data-sinal]")];
  const mostrar = (i) => {
    const s = r.sinais[i];
    botoes.forEach((b, k) => b.setAttribute("aria-pressed", k === i));
    tela.querySelector("#frase").textContent = s.frase;
    tela.querySelector("#desenhado").innerHTML = desenharSinal(s);
    tela.querySelector("#outras").textContent = s.nota;
    tela.querySelector("#aviso").textContent = s.nome === "Bebês" ? r.aviso : "";
    const selo = tela.querySelector("#selo");
    selo.textContent = s.lado ?? "";
    selo.hidden = !s.lado;
    tela.querySelector(".resposta").dataset.lado = s.lado ?? "";
  };
  botoes.forEach((b, i) => { b.onclick = () => mostrar(i); });
  mostrar(0);
}

function telaPergunta(d, c, id) {
  const s = d.saude, lista = perguntasDe(s), i = lista.findIndex(([k]) => k === id), depois = lista[i + 1];
  return [`<main class="cheia assunto resposta">
    <div class="topo-assunto fino">
      <button type="button" class="voltar" data-para="#/saude">${VOLTA}<span>Saúde</span></button>
      <span class="passos" role="img" aria-label="Pergunta ${i + 1} de ${lista.length}">${lista.map((_, k) => `<i${k === i ? ' class="aqui"' : ""}></i>`).join("")}</span>
    </div>
    <div class="miolo"><p class="pergunta">${lista[i][1]}</p>${RESPOSTAS[id](s[id], c, d)}</div>
    <button type="button" class="proxima" data-ir="${depois ? `#/saude/${depois[0]}` : "volta"}"><span>${depois ? `Próxima: ${depois[2]}` : "Voltar para a saúde"}</span>${SETA}</button>
  </main>`, `${lista[i][1]} Saúde em ${c.nome}`];
}

function telaLugares(d, c) {
  return [`<main class="cheia assunto">
    <div class="topo-assunto fino"><button type="button" class="voltar" data-para="#/saude/onde">${VOLTA}<span>Onde sou atendido?</span></button></div>
    <div class="miolo">
      <h1 tabindex="-1">Qual é o seu bairro?</h1>
      <input id="bairro" type="search" autocomplete="off" autocapitalize="words" spellcheck="false" placeholder="Bairro ou nome do posto" aria-label="Bairro ou nome do posto" enterkeyhint="search">
      <ul id="achados" class="lista-lugares"></ul>
      <p id="quantos" class="nota" role="status"></p>
    </div>
  </main>`, `Lugares de atendimento em ${c.nome}`];
}
const VISTOS = 40;
function ligarBusca(tela, lista) {
  const campo = tela.querySelector("#bairro"), certos = lista.map((l) => [simples(`${l[2]} ${l[0]}`), l]).sort((a, b) => a[1][2].localeCompare(b[1][2], "pt-BR"));
  const listar = () => {
    const b = simples(campo.value), achados = certos.filter(([t]) => ` ${t}`.includes(` ${b}`));
    tela.querySelector("#achados").innerHTML = achados.slice(0, VISTOS).map(([, [nome, tipo, bairro]]) => `<li><b>${x(nome)}</b><small>${x(tipo.charAt(0).toUpperCase() + tipo.slice(1))}${bairro ? ` · ${x(bairro)}` : ""}</small></li>`).join("");
    tela.querySelector("#quantos").textContent = !achados.length ? "Não achamos esse nome. Tente só o começo, ou o bairro vizinho." : achados.length > VISTOS ? `E mais ${milhar(achados.length - VISTOS)}. Escreva o bairro para achar o seu.` : "";
  };
  campo.oninput = listar;
  listar();
}

/** Abre a pilha da cidade, a saúde ou uma das perguntas. `mostrar` é a função de main.js que troca a tela. */
export async function abrir(nome, id, c, mostrar) {
  const aqui = location.hash, d = await carregar(c.ibge);
  if (location.hash !== aqui) return;   // a pessoa já foi para outra tela
  const noSite = `${SITE}${c.caminho}/`;
  if (!d) return location.replace(nome === "saude" ? `${noSite}#saude` : noSite);
  if (nome === "saude" && !d.saude) return location.replace(`${noSite}#saude`);
  if (id && id !== "lugares" && !d.saude[id]) return location.replace("#/saude");
  const antes = document.querySelector(".resposta") ? "pergunta" : "";
  const [html, titulo] = nome === "dinheiro" ? telaPilha(d, c) : !id ? telaSaude(d, c) : id === "lugares" ? telaLugares(d, c) : telaPergunta(d, c, id);
  animar(antes && id ? "lado" : "entra", () => {
    mostrar(html, titulo);
    const tela = document.getElementById("tela");
    tela.querySelectorAll("[data-para]").forEach((b) => { b.onclick = () => voltarPara(b.dataset.para); });
    tela.querySelectorAll("[data-ir]").forEach((b) => { b.onclick = () => (b.dataset.ir === "volta" ? voltarPara("#/saude") : trocar(b.dataset.ir)); });
    if (id === "resultado") ligarSinais(tela, d.saude.resultado);
    if (id === "lugares") ligarBusca(tela, d.saude.onde.lista);
  });
}
