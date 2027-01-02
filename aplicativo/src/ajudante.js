// O ajudante: a pessoa pergunta do jeito dela e o aplicativo responde com os nossos números, sem internet a mais e sem mandar a pergunta para ninguém. DESLIGADO (ligado.js).
// Três partes: entende.js escolhe um código da lista fechada (sabe.js), com o modelo pequeno que vem dentro do aplicativo (ajudante.json); responde.js monta a resposta com os dados; esta
// é a tela, com o desenho da Conversa. Falar é com a tela de escuta.js, que o botão "Conversar" abre por cima desta; no telefone que não sabe ouvir, com o microfone do teclado.
import { arquivo, caminho, escolhas, guardarCidade } from "./dados.js";
import { ajudante as doAparelho, cidadeDaBarra, modelo as pedirAoModelo, renovar } from "./avisos.js";
import { resultado } from "./busca.js";
import { desenho } from "./desenhos.js";
import { abrirModelo, continua, entender } from "./entende.js";
import { fixa, gravar, guardadas } from "./guardar.js";
import { comModelo, CONTA, ESCOLHE } from "./modelo.js";
import { ligarEscuta, MICROFONE, telaDeEscuta } from "./escuta.js";
import { pegarPergunta } from "./ouvir.js";
import { responder, telasPara } from "./responde.js";
import { COMUNS } from "./sabe.js";
import { desviar, emLugar, esquecerNomes, pintar } from "./telas.js";
import { aCidade, escapar as x, semMarcas, UFS } from "./texto.js";

const MAIOR = 300;
const icone = (d) => `<svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/></svg>`;
const FECHAR = icone("M6.500 6.500l11 11M17.500 6.500l-11 11"), ENVIAR = icone("M12 19V5M6 11l6-6 6 6"), SOM = icone("M5 9.500h3l4-3.500v12l-4-3.500H5zM15.500 9a4 4 0 0 1 0 6M18 6.500a8 8 0 0 1 0 11");

let pronto = null, falas = [];   // a conversa some quando o aplicativo fecha
let sabe = null;   // o que o aparelho sabe fazer: {voz, modelo}
const esperto = comModelo(pedirAoModelo);
/** Os nomes que a pessoa pode estar escrevendo: uma cidade, um estado ou um político, para tocar sem perguntar. */
const nomesPara = (texto, c, dados) => (texto.length > 2 && texto.split(/\s+/).length < 5 ? [...resultado(texto, c, dados && { politicos: dados.politicos, obras: [] }).matchAll(/<li>.*?<\/li>/gs)].slice(0, 3).map(([l]) => l).join("") : "");
/** As cidades e o modelo, abertos uma vez só, quando a tela abre. */
const abrirTudo = () => (pronto ??= Promise.all([import("./cidades.json"), import("./ajudante.json")]).then(([cidades, modelo]) => ({ cidades: cidades.default, modelo: abrirModelo(modelo.default) })).catch((e) => { pronto = null; throw e; }));

const exemplos = (c) => [[c ? `Quanto ${c.uf === "DF" ? "Brasília" : aCidade(c.nome)} gasta com saúde?` : "Quanto o Brasil gasta com saúde?", desenho("maleta", "cor-10")], ["Quem mandou emenda para cá?", desenho("carta", "cor-emendas")], ["O Brasil deve muito?", desenho("balanca", "cor-geral")]].filter(([p]) => c || !p.includes("para cá"));
const vazia = (c) => `<h2 class="o-que">O que você quer saber?</h2><p class="texto">A resposta vem dos dados do Orçamento Brasileiro.</p>
  <ul class="exemplos">${exemplos(c).map(([p, figura]) => `<li><button type="button" data-pergunta="${x(p)}">${figura}<span>${x(p)}</span></button></li>`).join("")}</ul>
  <p class="nota">${sabe?.voz ? "Para falar, toque no microfone." : "Para falar, toque no microfone do teclado."} A pergunta não sai do seu telefone.</p>`;
const botoes = (l) => (l.length ? `<div class="dois">${l.join("")}</div>` : "");
function umaFala(f, i, ultima) {
  const pergunta = `<p class="minha">${x(f.pergunta)}</p>`, r = f.resposta;
  if (!r) return `${pergunta}<p class="texto" role="status">Procurando nos dados…</p>`;
  if (r.rede) return `${pergunta}<div class="dela"><p><b>Não deu para abrir os números.</b></p><p>Confira a internet e tente de novo.</p></div>${botoes([`<button type="button" class="contorno" data-pergunta="${x(f.pergunta)}">Tentar de novo</button>`])}`;
  const escolher = [...(r.opcoes ?? []).map(([nome, tema]) => [nome, `data-tema="${x(tema)}"`]), ...(r.cidades ?? []).map((k) => [[k.nome, UFS[k.uf]], `data-ibge="${k.ibge}"`]), ...(r.opcoes ? [[["Nenhuma dessas", ""], `data-tema="n:sem-dado"`]] : [])];
  return `${pergunta}<div class="dela">${r.texto.map((t) => `<p>${t}</p>`).join("")}${r.cartao ?? ""}
    ${r.p && globalThis.speechSynthesis ? `<div class="da-resposta"><button type="button" data-ouvir="${i}">${SOM}<span>Ouvir</span></button></div>` : ""}</div>
    ${escolher.length ? `<ul class="exemplos qual-destas">${escolher.map(([[nome, lugar], dado]) => `<li><button type="button" data-de="${i}" ${dado}${ultima ? "" : " disabled"}><span>${x(nome)}${lugar ? `<small>${x(lugar)}</small>` : ""}</span></button></li>`).join("")}</ul>` : ""}
    ${r.trocar && ultima ? botoes([`<button type="button" class="contorno" data-nao="${i}">Agora não</button>`, `<button type="button" class="botao" data-trocar="${i}">Trocar</button>`]) : ""}
    ${ultima && r.mais?.length ? botoes(r.mais.map((m) => `<button type="button" class="contorno" data-pergunta="${x(m)}">${x(m)}</button>`)) : ""}`;
}
/** O segundo toque para. */
function falar(r) {
  const voz = globalThis.speechSynthesis;
  if (voz.speaking) return voz.cancel();
  voz.speak(Object.assign(new SpeechSynthesisUtterance(r.texto.map((t) => t.replace(/<[^>]*>/g, "")).join(" ")), { lang: "pt-BR" }));
}
const guardar = ({ rota, p, texto, lugar }) => { const novo = { rota: fixa(rota, lugar), p, onde: lugar.assina, cor: "cor-geral", r: semMarcas(texto[0]).replace(/<[^>]*>/g, ""), quando: Date.now() }; return gravar([novo, ...guardadas().filter((g) => g.rota !== novo.rota)]); };

/** #/ajudante é a conversa; #/ajudante/ouvir, a mesma tela já ouvindo. */
export async function abrir([, ouvindoJa], c, mostrar) {
  const adiantado = abrirTudo().catch(() => null);
  let ocupado = false;
  return pintar({ nome: "Conversa", titulo: "Conversa", semBarra: true, html: `<main class="conversa" data-sem-barra><header><h1 tabindex="-1">Conversa</h1><button type="button" class="fechar" aria-label="Fechar">${FECHAR}</button></header><div class="falas"></div>
    <div class="pe-da-conversa"><ul class="perguntas menores nomes" hidden></ul><p class="recado-da-voz" role="status" hidden></p><form><input type="text" maxlength="${MAIOR}" autocomplete="off" enterkeyhint="send" aria-label="A sua pergunta"><button type="button" class="falar" aria-label="Falar" hidden>${MICROFONE}</button><button type="submit" aria-label="Perguntar">${ENVIAR}</button></form></div>${telaDeEscuta()}</main>`, ligar(t) {
    const nomes = t.querySelector(".nomes"), recado = t.querySelector(".recado-da-voz"), microfone = t.querySelector(".falar"), enviar = t.querySelector("[type=submit]");
    const lugar = t.querySelector(".falas"), campo = t.querySelector("input");
    /** O mesmo lugar do campo: o microfone, enquanto não há nada escrito, ou mandar. */
    const acertar = () => { microfone.hidden = !sabe?.voz || !!campo.value; enviar.hidden = !microfone.hidden; };
    const ver = (rolar) => {
      if (!lugar.isConnected || !location.hash.startsWith("#/ajudante")) return;
      lugar.innerHTML = falas.length ? falas.map((f, i) => umaFala(f, i, i === falas.length - 1)).join("") : vazia(c);
      campo.placeholder = falas.length ? "Pergunte mais" : "Escreva a sua pergunta";
      if (rolar) [...lugar.querySelectorAll(".minha")].at(-1)?.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    };
    const ultimaComNumero = () => [...falas].reverse().find((f) => f.resposta?.rota)?.resposta ?? null;
    /** `mudar`: o que a pessoa escolheu numa resposta de antes, no lugar do que o modelo achou. */
    const perguntar = async (pergunta, mudar) => {
      pergunta = pergunta.trim().slice(0, MAIOR);
      if (!pergunta || ocupado) return;
      const antes = ultimaComNumero(), anterior = [...falas].reverse().find((f) => f.lido)?.lido, f = { pergunta };
      ocupado = true;
      falas.push(f);
      campo.value = "";
      nomes.hidden = recado.hidden = true;
      acertar();
      ver(true);
      try {
        const { cidades, modelo } = (await adiantado) ?? (await abrirTudo()), politicos = (await Promise.race([arquivo("busca", "brasil"), new Promise((r) => setTimeout(r, 1500, null))]))?.politicos ?? [];
        const achar = (qual) => { const k = cidades.find((o) => o[1] === qual || String(o[2]) === String(qual)); return k && { nome: k[0], uf: k[1], ibge: k[2], caminho: caminho(k) }; };
        const ferramentas = { arquivo, achar }, comEle = (sabe ?? (await olhando))?.modelo === "sim";
        let lido = mudar ?? continua(entender(pergunta, { cidades, c, modelo, comuns: COMUNS, politicos }), anterior);
        // O modelo de linguagem só desempata quando o nosso está em dúvida. Um voto, um nome de político, um lugar com xará, uma ação e uma recusa não passam por ele.
        if (ESCOLHE && comEle && !mudar && lido.faz === "opcoes" && !lido.politico && lido.onde.lugar !== "duvida") {
          const conversa = falas.slice(0, -1).filter((o) => o.resposta?.texto).map((o) => [o.pergunta, o.resposta.texto.join(" ")]);
          lido = (await esperto.escolher(pergunta, await telasPara(lido, c, ferramentas), lido, conversa, anterior)) ?? lido;
        }
        f.lido = lido;
        f.resposta = await responder(lido, c, ferramentas, antes);
        if (CONTA && comEle && f.resposta.fatos && !f.resposta.nao) { const t = await esperto.contar(pergunta, f.resposta.fatos); if (t) { f.resposta.texto = [x(t).replace(/R\$ ?\d[\d.,]*(?: (?:mil|mi|bi|tri|milhão|milhões|bilhão|bilhões|trilhão|trilhões)\b)?|\d[\d.,]*%/g, (n) => `<b>${n.replaceAll(" ", "\u00a0")}</b>`)]; f.resposta.doModelo = true; } }
        if (f.resposta.guardar && !guardar(f.resposta.guardar)) f.resposta = { texto: ["Não deu para guardar: o telefone está sem espaço."] };
      } catch { f.resposta = { rede: true }; } finally { ocupado = false; }
      ver(true);
    };
    t.querySelector("header .fechar").onclick = () => (history.length > 1 ? history.back() : desviar("#/inicio"));   // volta para onde a pessoa estava
    t.querySelector("form").onsubmit = (e) => { e.preventDefault(); perguntar(campo.value); };
    let dados = null;
    arquivo("busca", "brasil").then((d) => { dados = d; });
    campo.oninput = () => { acertar(); const l = nomesPara(campo.value.trim(), c, dados); nomes.innerHTML = l; nomes.hidden = !l; };
    const olhando = doAparelho().then((s) => { sabe = s; acertar(); if (!falas.length) ver(false); return s; });
    // Falar: a tela de ouvir cobre esta. Ao fechar, o endereço volta a ser o da conversa.
    const embaixo = [...t.querySelector(".conversa").children].filter((e) => !e.matches(".escuta"));
    const cobrir = (sim) => { embaixo.forEach((e) => { e.inert = sim; }); if (!sim && location.hash === "#/ajudante/ouvir") emLugar("#/ajudante"); };
    const escuta = ligarEscuta(t.querySelector(".escuta"), {
      ouviu: (texto) => { cobrir(false); perguntar(texto); },
      escrever: () => { cobrir(false); campo.focus(); },
      sair: () => (location.hash === "#/ajudante/ouvir" && history.length > 1 ? history.back() : cobrir(false)),
      semVoz: (texto) => { cobrir(false); recado.textContent = texto; recado.hidden = false; },
    });
    const ouvirAgora = () => { recado.hidden = true; cobrir(true); escuta.abrir(); };
    microfone.onclick = ouvirAgora;
    lugar.onclick = async (e) => {
      const b = e.target.closest("button"), d = b?.dataset;
      if (!d) return;
      if (d.pergunta) return perguntar(d.pergunta);
      if (d.ouvir) return falar(falas[d.ouvir].resposta);
      if (d.nao) { const r = falas[d.nao].resposta; delete r.trocar; r.texto = [`Tudo bem. Continua ${c ? `em ${x(c.nome)}` : "como está"}.`]; return ver(false); }
      if (d.trocar) { const k = falas[d.trocar].resposta.trocar, nova = { nome: k.nome, uf: k.uf, ibge: k.ibge, caminho: caminho([k.nome, k.uf, k.ibge, (await abrirTudo()).cidades.find((o) => o[2] === k.ibge)?.[3]]) }; guardarCidade(nova); esquecerNomes(); falas = []; await cidadeDaBarra(nova.caminho); await renovar(nova, escolhas()); return desviar("#/inicio"); }
      const lido = falas[d.de]?.lido, nome = [...b.querySelector("span").childNodes].map((n) => n.textContent).filter(Boolean).join(", ").replace(/\?, .*/, "?");
      if (!lido) return;
      if (d.ibge) { const k = lido.onde.opcoes.find((o) => String(o.ibge) === d.ibge); return perguntar(nome, { ...lido, onde: { ...lido.onde, lugar: k.ibge === c?.ibge ? "cidade" : "outra", cidade: k } }); }
      perguntar(nome, { ...lido, tema: d.tema, faz: d.tema.startsWith("n:") ? "nao" : "abrir" });
    };
    addEventListener("hashchange", () => globalThis.speechSynthesis?.cancel(), { once: true });
    ver(false);
    const deixada = pegarPergunta();
    if (deixada) perguntar(deixada);
    else if (ouvindoJa === "ouvir") ouvirAgora();
  } }, mostrar);
}
