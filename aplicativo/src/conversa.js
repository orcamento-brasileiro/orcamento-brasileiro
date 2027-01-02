// Perguntar à inteligência artificial: DESLIGADO (ligado.js). Com ela desligada, este arquivo nem é carregado e nada sai do telefone. Para ligar, falta o servidor que fala
// com a empresa da inteligência artificial (a chave fica só nele), quem paga, quantas perguntas por dia e a página de privacidade (README.md, "O que está desligado").
// A voz também fica para essa hora: o pedido de microfone tem de vir escrito no aplicativo, e as lojas o mostram mesmo com a conversa desligada.
// O servidor, quando existir, responde a (VITE_CONVERSA):
//   POST /perguntar   {pergunta, cidade: código do IBGE ou null, antes: as duas últimas, [[pergunta, resposta]]}: sem nome nem código do aparelho
//                     {texto: [um parágrafo por linha, com {0}, {1}… no lugar de cada número], numeros: ["R$ 1,4 bilhão", "2025", "duas"…, tirados dos nossos dados], cartao: {onde: "cidade", "estado" ou "brasil", area: "saude"} ou null,
//                      ver: [[nome, "#/endereço de uma tela"]], mais: [o que perguntar depois]}; 429 quando as perguntas do dia acabaram
// Com o ajudante também ligado, a tela é a dele (ajudante.js), que já ouve e fala: daqui ele usa `perguntarAoServidor`, e estas telas são só a de pedir e a de avisar erro. Quem diz "agora não",
// ou está sem o servidor, recebe a resposta do próprio telefone.
//   POST /errado      {pergunta, resposta, motivo}
import { arquivo, conversou, guardarConversa } from "./dados.js";
import { desenho, desenhoDaArea, desenhoDaPergunta } from "./desenhos.js";
import { LIGADO } from "./ligado.js";
import { daCidade, doEstado, lugarDe, oBrasil } from "./lugar.js";
import { deixarPergunta } from "./ouvir.js";
import { abrirCartao, desviar, pintar, reais, seguirTeclado, SETA } from "./telas.js";
import { aCidade, escapar as x } from "./texto.js";

const SERVIDOR = import.meta.env?.VITE_CONVERSA || "";
/** Quem recebe a pergunta. É o dono do projeto que escolhe: sem isto escrito, a tela de pedir não abre e nada é mandado. */
const EMPRESA = import.meta.env?.VITE_CONVERSA_EMPRESA || "";
export const temServidor = !!(SERVIDOR && EMPRESA);
const POR_DIA = Number(import.meta.env?.VITE_CONVERSA_POR_DIA) || 10, MAIOR = 300;
/** A tela em que a pessoa pergunta. */
const CASA = LIGADO.ajudante ? "#/ajudante" : "#/perguntar";
const icone = (d) => `<svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/></svg>`;
const FECHAR = icone("M6.500 6.500l11 11M17.500 6.500l-11 11"), ENVIAR = icone("M12 19V5M6 11l6-6 6 6"), SOM = icone("M5 9.500h3l4-3.500v12l-4-3.500H5zM15.500 9a4 4 0 0 1 0 6M18 6.500a8 8 0 0 1 0 11"), BANDEIRA = icone("M6 21V4h11l-2.500 4L17 12H6");

// ---- A resposta ----
/** Número escrito pela inteligência artificial, com algarismo ou por extenso: "30%", "dois bilhões", "a metade", "três em cada dez". Com um que seja, a resposta não aparece. Só o
 *  programa escreve número, no lugar de {0}, {1}…: assim nenhum valor chega trocado, nem com "milhão" no lugar de "bilhão". */
const SOLTO = /[\d%‰½¼¾]|(?<!\p{L})(?:por cento|metade|dobro|triplo|qu[áa]druplo|ter[çc]os?|quartos?|quintos?|d[ée]cimos?|dezenas?|centenas?|cem|cento|mil|milhar(?:es)?|(?:mi|bi|tri)lh(?:[ãa]o|[õo]es)|dois|duas|tr[êe]s|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|treze|cat?orze|quinze|dezess?[eé]is|dezessete|dezoito|dezenove|vinte|trinta|quarenta|cinquenta|sessenta|setenta|oitenta|noventa|zero|dobr(?:a|ou|aram|ar|ando|ado)|(?:du|tri|quadru)plic(?:a|ou|aram|ar|ando|ado)|sextos?|s[ée]timos?|oitavos?|nonos?|cent[ée]simos?|mil[ée]simos?|d[úu]zias?|(?:duz|trez|quatroc|quinh|seisc|setec|oitoc|novec)ent[oa]s|quinhent[oa]s)(?!\p{L})/iu;
export const temNumeroSolto = (t) => SOLTO.test(t);
/** As poucas palavras que o servidor também pode mandar como número, depois de conferir: "as duas cidades", "a cada mil nascidos". */
const POR_EXTENSO = /^(?:dois|duas|três|quatro|metade|mil)$/i;
/** O texto com os números no lugar; null se algum não veio. */
function preenchido(t, numeros, semNomes) {
  if (temNumeroSolto(semNomes(t).replace(/\{\d{1,3}\}/g, ""))) return null;
  let falta = false;
  const pronto = t.replace(/\{(\d{1,3})\}/g, (_, i) => { const n = numeros[i]; if (!["string", "number"].includes(typeof n) || !(/\d/.test(n) || POR_EXTENSO.test(n)) || String(n).length > 40) falta = true; return n; });
  return falta ? null : pronto;
}
const NAO_SEI = { texto: ["Isso eu não sei. Não achei esse número nos dados do Orçamento Brasileiro."], ver: [], mais: [], cartao: null };
/** O que veio de fora, na forma certa: texto sem HTML, só endereços de telas do aplicativo e nenhum número sem origem. `cidades`: as que têm número
 *  no nome, como Três Lagoas; escrito igual, ele não conta. */
export function conferida(r, cidades = []) {
  const semNomes = (t) => cidades.reduce((s, nome) => s.replaceAll(nome, "·"), t);
  const lista = (l, n) => (Array.isArray(l) ? l.slice(0, n) : []), numeros = lista(r?.numeros, 200), texto = lista(r?.texto, 4).filter((t) => typeof t === "string" && t.trim()).map((t) => preenchido(t, numeros, semNomes));
  if (!texto.length || texto.includes(null)) return NAO_SEI;
  const k = r.cartao, cartao = k && ["cidade", "estado", "brasil"].includes(k.onde) && /^[a-z-]{2,30}$/.test(k.area) ? { onde: k.onde, area: k.area } : null;
  return { texto, cartao, ver: lista(r.ver, 2).filter((v) => typeof v?.[0] === "string" && v[0].length <= 40 && !temNumeroSolto(semNomes(v[0])) && /^#\/[a-z0-9/-]*$/.test(v[1])), mais: lista(r.mais, 2).filter((m) => typeof m === "string" && m.length <= 60 && !temNumeroSolto(semNomes(m).replace(/(?<!\d)20\d\d(?!\d)/g, ""))) };   // "E em 2024?" pode
}
/** O texto com o dinheiro em negrito, e também a frase que diz que não sabe ou que não responde. */
export const escrita = (t) => x(t).replace(/R\$[\s\u00a0]?\d+(?:[.,]\d+)*(?:[\s\u00a0](?:mil|milhão|milhões|bilhão|bilhões|trilhão|trilhões)(?!\p{L}))?/gu, "<b>$&</b>").replace(/^(Isso eu não sei|Eu não digo em quem votar)\./, "<b>$1.</b>");
/** O cartão é preenchido pelo programa, com os mesmos dados da tela que ele abre: a inteligência artificial só diz qual é. */
async function cartaoDe({ onde, area }, c) {
  const lugar = onde === "brasil" ? oBrasil : onde === "estado" ? c && c.uf !== "DF" && doEstado(c) : c && daCidade(c), d = lugar && await arquivo("", lugar.ibge), a = d && [...(d.areas ?? []), ...(d.outras ?? [])].find((k) => k.id === area);
  if (!a?.n || !d.abertas?.[area]) return "";
  const de = { cidade: c?.uf === "DF" ? "do governo do Distrito Federal" : "da prefeitura", estado: "do governo do estado", brasil: "do governo federal" }[onde];
  return `<a class="cartao-da-conversa cor-${a.cod}" href="${lugar.raiz}area/${area}"><p class="grande"><span class="num p">${reais(a.n)}</span><span class="ao-lado">de cada ${reais(100)} ${de}</span></p><span class="cem"><i style="width:${a.n}%"></i></span><span class="abrir">${desenhoDaArea(a.cod)}<b>Abrir: ${x(a.nome)}, ${x(lugar.nome)}</b>${SETA}</span></a>`;
}

// ---- Pedir ----
/** Uma tela que mostra o que a resposta disse: {cartao, rota, p, lugar}, ou null. O nome e o número são os da própria tela; o servidor só diz o endereço. */
async function daTela(rota, c, achar) {
  const [lugar, [tipo, id]] = lugarDe(rota, c, achar);
  if (!lugar) return null;
  const area = tipo === "area" && (await arquivo("", lugar.ibge))?.abertas?.[id]?.nome, deArea = area && !lugar.outra && await cartaoDe({ onde: lugar.lugar, area: id }, c);
  if (deArea) return { cartao: deArea, rota, p: area, lugar };
  const nome = tipo === "p" ? (await arquivo("tudo", lugar.ibge))?.perguntas[id]?.p : tipo === "dinheiro" ? `Para onde vão os ${reais(100)}` : ["tudo", "inicio"].includes(tipo) ? lugar.tudo : area;
  return nome ? { rota, p: nome, lugar, cartao: `<a class="cartao-da-conversa" href="${x(rota)}"><span class="abrir">${desenhoDaPergunta(tipo === "p" ? id : "para-onde")}<b>${x(nome)}${tipo === "p" ? `<small>${x(lugar.assina)}</small>` : ""}</b>${SETA}</span></a>` } : null;
}

let falas = [], esperando = false, guardada = "", redesenhar = () => {};   // a conversa some quando o aplicativo fecha; `redesenhar` é da tela aberta agora, que pode não ser a que perguntou
const hoje = () => new Date().toLocaleDateString("sv-SE");
const feitas = () => { const g = conversou(); return g.dia === hoje() ? g.n : 0; };
async function pedir(onde, corpo) {
  if (!SERVIDOR) throw new Error("desligado");
  const r = await fetch(`${SERVIDOR}${onde}`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(corpo), signal: AbortSignal.timeout(45000) });
  if (!r.ok) throw new Error(r.status);
  return r.json();
}
/** Para a tela do ajudante. `antes`: as duas últimas, [[pergunta, resposta]]. Devolve a resposta como ele a desenha; "429" quando as perguntas do dia acabaram. */
export async function perguntarAoServidor(pergunta, c, antes, { cidades, achar }) {
  if (feitas() >= POR_DIA) throw new Error("429");
  const comNumero = cidades.map(([nome]) => nome).filter(temNumeroSolto).sort((a, b) => b.length - a.length);
  const r = conferida(await pedir("/perguntar", { pergunta, cidade: c?.ibge ?? null, antes }), comNumero), telas = [];
  guardarConversa({ ...conversou(), dia: hoje(), n: feitas() + 1 });
  for (const [, rota] of r.ver) { const t = await daTela(rota, c, achar); if (t) telas.push(t); }
  return { texto: r.texto.map(escrita), ...telas[0], cartao: telas.map((t) => t.cartao).join(""), mais: r.mais, aviso: falas.push({ pergunta, resposta: r }) - 1 };
}
const moldura = (topo, meio, pe) => `<main class="conversa"${LIGADO.ajudante ? " data-sem-barra" : ""}><header><h1 tabindex="-1">${topo}</h1><button type="button" class="fechar" aria-label="Fechar">${FECHAR}</button></header><div class="falas">${meio}</div><div class="pe-da-conversa">${pe}</div></main>`;
const ligarFechar = (t, onde) => { t.querySelector(".fechar").onclick = () => desviar(onde); };

function exemplos(c) {
  if (!c) return [["Quem mandou mais emendas?", desenho("carta", "cor-emendas")], ["Que estado gasta mais com saúde?", desenho("maleta", "cor-10")]];
  return [[`Quanto ${c.uf === "DF" ? "Brasília" : aCidade(c.nome)} gasta com saúde?`, desenho("maleta", "cor-10")], ["Quem mandou emenda para cá?", desenho("carta", "cor-emendas")], ["Quanto vai para a educação?", desenho("livro", "cor-12")]];
}
const vazia = (c) => `<h2 class="o-que">O que você quer saber?</h2><p class="texto">A resposta vem dos dados do Orçamento Brasileiro.</p>
  <ul class="exemplos">${exemplos(c).map(([p, figura]) => `<li><button type="button" data-pergunta="${x(p)}">${figura}<span>${x(p)}</span></button></li>`).join("")}</ul>
  <p class="nota">Quem responde é uma inteligência artificial, que pode errar. A pergunta vai para ela sem o seu nome. Não conte CPF, telefone nem dados de outras pessoas.</p>`;
const COMO_PARAR = `<p class="nota"><a href="#/perguntar/pode">O que vai na sua pergunta, e como parar</a></p>`;
const PARADA = {
  rede: ["mundo", "Sem internet, não dá para conversar", "As telas que você já abriu continuam funcionando."],
  limite: ["moedas", "Por hoje, acabaram as perguntas", "Amanhã tem mais. Cada resposta custa um pouco, e assim dá para todo mundo perguntar."],
};
function umaFala(f, i, ultima) {
  const pergunta = `<p class="minha">${x(f.pergunta)}</p>`;
  if (f.parada) { const [figura, titulo, frase] = PARADA[f.parada]; return `${pergunta}<div class="parada">${desenho(figura, "cor-geral")}<h2>${titulo}</h2><p class="texto">${frase}</p>${f.parada === "rede" ? `<button type="button" class="contorno" data-de-novo="${i}">Tentar de novo</button>` : `<a class="botao" href="#/inicio">Escolher um assunto</a>`}</div>`; }
  if (!f.resposta) return `${pergunta}<p class="texto" role="status">Procurando nos dados…</p>`;
  const { texto, ver, mais } = f.resposta;
  return `${pergunta}<div class="dela">${texto.map((t) => `<p>${escrita(t)}</p>`).join("")}${f.cartao ?? ""}
    <div class="da-resposta">${globalThis.speechSynthesis ? `<button type="button" data-ouvir="${i}">${SOM}<span>Ouvir</span></button>` : ""}<a href="#/perguntar/errado-${i}">${BANDEIRA}<span>Avisar erro</span></a></div></div>
    ${ver.length ? `<div class="dois">${ver.map(([nome, rota]) => `<a class="contorno" href="${x(rota)}">${x(nome)}</a>`).join("")}</div>` : ""}
    ${ultima && mais.length ? `<div class="dois">${mais.map((m) => `<button type="button" class="contorno" data-pergunta="${x(m)}">${x(m)}</button>`).join("")}</div>` : ""}`;
}

function telaDaConversa(c) {
  return { nome: "Conversa", titulo: "Conversa", html: moldura("Conversa", "", `<form><input type="text" maxlength="${MAIOR}" autocomplete="off" enterkeyhint="send" aria-label="A sua pergunta"><button type="submit" aria-label="Mandar a pergunta">${ENVIAR}</button></form>`), ligar(t) {
    const lugar = t.querySelector(".falas"), campo = t.querySelector("input"), rota = location.hash;
    const mostrar = (rolar) => {
      if (!lugar.isConnected || location.hash !== rota) return;
      lugar.innerHTML = falas.length ? falas.map((f, i) => umaFala(f, i, i === falas.length - 1)).join("") : vazia(c);
      if (conversou().pode) lugar.insertAdjacentHTML("beforeend", COMO_PARAR);
      campo.placeholder = falas.length ? "Pergunte mais" : "Escreva a sua pergunta";
      t.querySelector("form button").disabled = esperando;
      if (rolar) [...lugar.querySelectorAll(".minha")].at(-1)?.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    };
    const perguntar = async (pergunta) => {
      pergunta = pergunta.trim().slice(0, MAIOR);
      if (!pergunta || esperando) return;
      if (!conversou().pode) { guardada = pergunta; location.hash = "#/perguntar/pode"; return; }
      const f = { pergunta };
      falas.push(f);
      campo.value = "";
      if (feitas() >= POR_DIA) { f.parada = "limite"; return mostrar(true); }
      esperando = true;
      mostrar(true);
      try {
        const antes = falas.slice(0, -1).filter((k) => k.resposta).slice(-2).map((k) => [k.pergunta, k.resposta.texto.join(" ")]);
        const comNumero = (await import("./cidades.json")).default.map(([nome]) => nome).filter(temNumeroSolto).sort((a, b) => b.length - a.length);
        f.resposta = conferida(await pedir("/perguntar", { pergunta, cidade: c?.ibge ?? null, antes }), comNumero);
        guardarConversa({ ...conversou(), dia: hoje(), n: feitas() + 1 });
        f.cartao = f.resposta.cartao ? await cartaoDe(f.resposta.cartao, c) : "";
      } catch (e) { f.parada = e.message === "429" ? "limite" : "rede"; } finally { esperando = false; }
      if (lugar.isConnected) mostrar(true);
      else redesenhar();   // a pessoa fechou a conversa e abriu de novo enquanto esperava
    };
    redesenhar = () => mostrar(false);
    seguirTeclado(t.querySelector(".conversa"));
    ligarFechar(t, "#/inicio");
    t.querySelector("form").onsubmit = (e) => { e.preventDefault(); perguntar(campo.value); };
    lugar.onclick = (e) => {
      const b = e.target.closest("button");
      if (b?.dataset.pergunta) perguntar(b.dataset.pergunta);
      else if (b?.dataset.deNovo) { const [f] = falas.splice(Number(b.dataset.deNovo), 1); perguntar(f.pergunta); }
      else if (b?.dataset.ouvir) falar(falas[Number(b.dataset.ouvir)].resposta.texto.join(" "));
    };
    addEventListener("hashchange", () => globalThis.speechSynthesis?.cancel(), { once: true });
    mostrar(false);
    if (guardada && conversou().pode) { const p = guardada; guardada = ""; perguntar(p); }
  } };
}
/** A voz é a do próprio telefone. O segundo toque para. */
function falar(texto) {
  const voz = globalThis.speechSynthesis;
  if (voz.speaking) return voz.cancel();
  voz.speak(Object.assign(new SpeechSynthesisUtterance(texto), { lang: "pt-BR" }));
}

/** Antes da primeira pergunta: diz quem recebe, o que vai e o que não vai, e espera o sim. Depois, é aqui que a pessoa volta atrás. */
const telaDePedir = (ja) => ({ nome: "Posso mandar?", semBarra: LIGADO.ajudante, titulo: ja ? "O que vai na sua pergunta" : "Posso mandar a sua pergunta?", html: moldura("Conversa", `<h2 class="o-que">${ja ? "O que vai na sua pergunta" : "Posso mandar a sua pergunta?"}</h2><p class="texto">Quem responde é uma inteligência artificial de outra empresa. Ela pode errar.</p>
  <dl class="o-que-vai">${[["Quem recebe", EMPRESA], ["O que vai", "A pergunta, as duas de antes com as respostas, e a cidade que você escolheu"], ["O que não vai", "O seu nome"], ["Só com 18 anos ou mais", "Se você é mais novo, peça a um adulto responsável para perguntar"]].map(([n, v]) => `<div><dt>${n}</dt><dd>${x(v)}</dd></div>`).join("")}</dl>
  <p class="nota">Não conte CPF, telefone nem dados de outras pessoas.</p>`, `<div class="dois"><button type="button" class="contorno" id="agora-nao">${ja ? "Parar de mandar" : "Agora não"}</button><button type="button" class="botao" id="pode">${ja ? "Continuar" : "Pode mandar"}</button></div>`), ligar(t) {
  const sair = () => { guardada = ""; if (ja) falas = []; if (ja || LIGADO.ajudante) guardarConversa({ ...conversou(), pode: false }); desviar(CASA); };   // no ajudante, a pergunta que esperava é respondida pelo telefone
  ligarFechar(t, CASA);
  t.querySelector(".fechar").addEventListener("click", () => deixarPergunta(""));
  t.querySelector("#agora-nao").onclick = sair;
  t.querySelector("#pode").onclick = () => { guardarConversa({ ...conversou(), pode: true }); desviar(CASA); };
} });
const MOTIVOS = [["numero", "O número está errado"], ["outra", "Não respondeu o que perguntei"], ["ofensa", "Ofendeu alguém"], ["outro", "Outro motivo"]];
const telaDeAvisar = (f) => ({ nome: "Avisar erro", semBarra: LIGADO.ajudante, titulo: "Avisar erro", html: moldura("Avisar erro", `<h2 class="o-que">O que deu errado?</h2><p class="texto">A pergunta e a resposta vão junto com o aviso, sem o seu nome.</p>
  <ul class="perguntas menores">${MOTIVOS.map(([m, nome]) => `<li><button type="button" data-m="${m}"><b>${nome}</b>${SETA}</button></li>`).join("")}</ul><p class="nota" role="status"></p>`, `<button type="button" class="contorno" id="voltar">Voltar à resposta</button>`), ligar(t) {
  const bs = [...t.querySelectorAll("[data-m]")];
  ligarFechar(t, CASA);
  t.querySelector("#voltar").onclick = () => desviar(CASA);
  bs.forEach((b) => { b.onclick = async () => {
    bs.forEach((o) => { o.disabled = true; });
    try { await pedir("/errado", { pergunta: f.pergunta, resposta: f.resposta.texto.join(" "), motivo: b.dataset.m }); t.querySelector("[role=status]").textContent = "Recebemos o aviso."; } catch { bs.forEach((o) => { o.disabled = false; }); abrirCartao("Não deu para mandar", "<p>Confira a internet e tente de novo.</p>", b); }
  }; });
} });

export async function abrir([, parte], c, mostrar) {
  if (!temServidor) return desviar("#/participar");
  if (parte === "pode") return pintar(telaDePedir(!!conversou().pode), mostrar);
  const qual = parte?.match(/^errado-(\d+)$/)?.[1];
  if (qual) return falas[qual]?.resposta ? pintar(telaDeAvisar(falas[qual]), mostrar) : desviar(CASA);
  return CASA === "#/perguntar" ? pintar(telaDaConversa(c), mostrar) : desviar(CASA);
}
