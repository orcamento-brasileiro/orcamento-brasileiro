// O ajudante: a pessoa pergunta do jeito dela e o aplicativo responde com os nossos números, sem internet a mais e sem mandar a pergunta para ninguém. DESLIGADO (ligado.js).
// Três partes: entende.js escolhe um código da lista fechada (sabe.js), com o modelo pequeno que vem dentro do aplicativo (ajudante.json); responde.js monta a resposta com os dados; esta
// é a tela, com o desenho da Conversa. Com a conversa do servidor também ligada (conversa.js), quem responde é ela, se a pessoa deixou; o que o aplicativo faz, como guardar e trocar de cidade,
// continua no telefone, e é ele que responde quando não há servidor. Falar é na própria barra de baixo (escuta.js): ditar a pergunta ou conversar por voz, que é o que o botão "Conversar" abre; no telefone que não sabe ouvir, com o microfone do teclado.
import { arquivo, caminho, conversou, escolhas, guardarCidade } from "./dados.js";
import { ajudante as doAparelho, cidadeDaBarra, modelo as pedirAoModelo, renovar } from "./avisos.js";
import { resultado } from "./busca.js";
import { desenho } from "./desenhos.js";
import { abrirModelo, continua, entender } from "./entende.js";
import { fixa, gravar, guardadas } from "./guardar.js";
import { LIGADO } from "./ligado.js";
import { comModelo, CONTA, ESCOLHE } from "./modelo.js";
import { barraDaVoz, ligarEscuta, MICROFONE, ONDA } from "./escuta.js";
import { calarVoz, ouvirOuParar, sabeFalar } from "./fala.js";
import { deixarPergunta, foiFalada, pegarPergunta } from "./ouvir.js";
import { responder, telasPara } from "./responde.js";
import { COMUNS } from "./sabe.js";
import { desviar, emLugar, esquecerNomes, pintar, seguirTeclado } from "./telas.js";
import { aCidade, escapar as x, semMarcas, UFS } from "./texto.js";

const MAIOR = 300;
const icone = (d) => `<svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/></svg>`;
const FECHAR = icone("M6.500 6.500l11 11M17.500 6.500l-11 11"), ENVIAR = icone("M12 19V5M6 11l6-6 6 6"), SOM = icone("M5 9.500h3l4-3.500v12l-4-3.500H5zM15.500 9a4 4 0 0 1 0 6M18 6.500a8 8 0 0 1 0 11"), BANDEIRA = icone("M6 21V4h11l-2.500 4L17 12H6");
/** O que o aplicativo faz sozinho, mesmo com o servidor ligado. Abrir um lugar ou um político é pergunta, e vai para ele. */
const FAZ_AQUI = new Set(["f:guardar", "f:mandar", "f:trocar", "f:guardadas", "f:avisos", "f:sugerir", "f:apontar", "f:mapa", "f:comparar"]);
const soTexto = (html) => Object.assign(document.createElement("p"), { innerHTML: html }).textContent;

let pronto = null, falas = [];   // a conversa some quando o aplicativo fecha
let ia = null;   // a conversa com o servidor (conversa.js), se ligada
const podeIa = () => !!ia && !!conversou().pode;
let sabe = null;   // o que o aparelho sabe fazer: {voz, modelo}
const esperto = comModelo(pedirAoModelo);
/** Os nomes que a pessoa pode estar escrevendo: uma cidade, um estado ou um político, para tocar sem perguntar. */
const nomesPara = (texto, c, dados) => (texto.length > 2 && texto.split(/\s+/).length < 5 ? [...resultado(texto, c, dados && { politicos: dados.politicos, obras: [] }).matchAll(/<li>.*?<\/li>/gs)].slice(0, 3).map(([l]) => l).join("") : "");
/** As cidades e o modelo, abertos uma vez só, quando a tela abre. */
const abrirTudo = () => (pronto ??= Promise.all([import("./cidades.json"), import("./ajudante.json")]).then(([cidades, modelo]) => ({ cidades: cidades.default, modelo: abrirModelo(modelo.default) })).catch((e) => { pronto = null; throw e; }));

const exemplos = (c) => [[c ? `Quanto ${c.uf === "DF" ? "Brasília" : aCidade(c.nome)} gasta com saúde?` : "Quanto o Brasil gasta com saúde?", desenho("maleta", "cor-10")], ["Quem mandou emenda para cá?", desenho("carta", "cor-emendas")], ["O Brasil deve muito?", desenho("balanca", "cor-geral")]].filter(([p]) => c || !p.includes("para cá"));
const vazia = (c) => `<h2 class="o-que">O que você quer saber?</h2><p class="texto">A resposta vem dos dados do Orçamento Brasileiro.</p>
  <ul class="exemplos">${exemplos(c).map(([p, figura]) => `<li><button type="button" data-pergunta="${x(p)}">${figura}<span>${x(p)}</span></button></li>`).join("")}</ul>
  <p class="nota">${sabe?.voz ? "O microfone escreve o que você fala. A onda conversa com você em voz alta." : "Para falar, toque no microfone do teclado."} ${podeIa() ? `Quem responde é uma inteligência artificial, que pode errar. Não conte CPF, telefone nem dados de outras pessoas.` : ia && conversou().pode !== false ? "" : "A pergunta não sai do seu telefone."}</p>${ia && conversou().pode !== null ? `<p class="nota"><a href="#/perguntar/pode">${podeIa() ? "O que vai na sua pergunta, e como parar" : "Conversar com a inteligência artificial"}</a></p>` : ""}`;
const botoes = (l) => (l.length ? `<div class="dois">${l.join("")}</div>` : "");
function umaFala(f, i, ultima) {
  const pergunta = `<p class="minha">${x(f.pergunta)}</p>`, r = f.resposta;
  if (!r) return `${pergunta}<p class="texto" role="status">Procurando nos dados…</p>`;
  if (r.rede) return `${pergunta}<div class="dela"><p><b>Não deu para abrir os números.</b></p><p>Confira a internet e tente de novo.</p></div>${botoes([`<button type="button" class="contorno" data-pergunta="${x(f.pergunta)}">Tentar de novo</button>`])}`;
  const escolher = [...(r.opcoes ?? []).map(([nome, tema]) => [nome, `data-tema="${x(tema)}"`]), ...(r.cidades ?? []).map((k) => [[k.nome, UFS[k.uf]], `data-ibge="${k.ibge}"`]), ...(r.opcoes ? [[["Nenhuma dessas", ""], `data-tema="n:sem-dado"`]] : [])];
  return `${pergunta}<div class="dela">${r.texto.map((t) => `<p>${t}</p>`).join("")}${r.cartao ?? ""}
    ${r.nota ? `<p class="nota">${r.nota}</p>` : ""}${(r.p || r.aviso !== undefined) && (sabeFalar() || r.aviso !== undefined) ? `<div class="da-resposta">${sabeFalar() ? `<button type="button" data-ouvir="${i}">${SOM}<span>Ouvir</span></button>` : ""}${r.aviso !== undefined ? `<a href="#/perguntar/errado-${r.aviso}">${BANDEIRA}<span>Avisar erro</span></a>` : ""}</div>` : ""}</div>
    ${escolher.length ? `<ul class="exemplos qual-destas">${escolher.map(([[nome, lugar], dado]) => `<li><button type="button" data-de="${i}" ${dado}${ultima ? "" : " disabled"}><span>${x(nome)}${lugar ? `<small>${x(lugar)}</small>` : ""}</span></button></li>`).join("")}</ul>` : ""}
    ${r.trocar && ultima ? botoes([`<button type="button" class="contorno" data-nao="${i}">Agora não</button>`, `<button type="button" class="botao" data-trocar="${i}">Trocar</button>`]) : ""}
    ${ultima && r.mais?.length ? botoes(r.mais.map((m) => `<button type="button" class="contorno" data-pergunta="${x(m)}">${x(m)}</button>`)) : ""}`;
}
/** O que se lê em voz alta de uma resposta. Quando há o que escolher, os nomes também. */
const emVoz = (r) => (!r ? "" : r.rede ? "Não deu para abrir os números. Confira a internet e tente de novo." : [...r.texto.map(soTexto), ...(r.opcoes?.length ? [`Pode ser: ${r.opcoes.map(([n]) => [n].flat()[0]).join("; ")}.`] : [])].join(" "));
const guardar = ({ rota, p, texto, lugar }) => { const novo = { rota: fixa(rota, lugar), p, onde: lugar.assina, cor: "cor-geral", r: semMarcas(texto[0]).replace(/<[^>]*>/g, ""), quando: Date.now() }; return gravar([novo, ...guardadas().filter((g) => g.rota !== novo.rota)]); };

/** #/ajudante é a conversa; #/ajudante/ouvir, a mesma tela com a conversa por voz já começada. */
export async function abrir([, ouvindoJa], c, mostrar) {
  const adiantado = abrirTudo().catch(() => null);
  if (LIGADO.conversa) ia ??= await import("./conversa.js").then((m) => (m.temServidor ? m : null)).catch(() => null);
  let ocupado = false;
  return pintar({ nome: "Conversa", titulo: "Conversa", semBarra: true, html: `<main class="conversa" data-sem-barra><header><h1 tabindex="-1">Conversa</h1><button type="button" class="fechar" aria-label="Fechar">${FECHAR}</button></header><div class="falas"></div>
    <div class="pe-da-conversa"><ul class="perguntas menores nomes" hidden></ul><p class="recado-da-voz" role="status" hidden></p><form><input type="text" maxlength="${MAIOR}" autocomplete="off" enterkeyhint="send" aria-label="A sua pergunta"><button type="button" class="falar" aria-label="Ditar a pergunta" hidden>${MICROFONE}</button><button type="button" class="por-voz" aria-label="Conversar por voz" hidden>${ONDA}</button><button type="submit" aria-label="Perguntar">${ENVIAR}</button></form>${barraDaVoz()}</div></main>`, ligar(t) {
    const nomes = t.querySelector(".nomes"), recado = t.querySelector(".recado-da-voz"), microfone = t.querySelector(".falar"), porVoz = t.querySelector(".por-voz"), enviar = t.querySelector("[type=submit]");
    const lugar = t.querySelector(".falas"), campo = t.querySelector("input");
    /** Ditar e conversar por voz, enquanto não há nada escrito; com texto, mandar. */
    const acertar = () => { microfone.hidden = porVoz.hidden = !sabe?.voz || !!campo.value; enviar.hidden = !porVoz.hidden; };
    const ver = (rolar) => {
      if (!lugar.isConnected || !location.hash.startsWith("#/ajudante")) return;
      lugar.innerHTML = falas.length ? falas.map((f, i) => umaFala(f, i, i === falas.length - 1)).join("") : vazia(c);
      campo.placeholder = falas.length ? "Pergunte mais" : "Pergunte aqui";
      if (rolar) [...lugar.querySelectorAll(".minha")].at(-1)?.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    };
    const ultimaComNumero = () => [...falas].reverse().find((f) => f.resposta?.rota)?.resposta ?? null;
    /** `mudar`: o que a pessoa escolheu numa resposta de antes, no lugar do que o modelo achou. */
    const fazer = async (pergunta, mudar) => {
      pergunta = pergunta.trim().slice(0, MAIOR);
      if (!pergunta || ocupado) return;
      const primeiraVez = ia && conversou().pode === null;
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
        let nota = "";
        if (ia && !mudar && !(lido.faz === "abrir" && FAZ_AQUI.has(lido.tema))) {
          // A primeira pergunta espera o sim ou o não de quem perguntou; na volta, ela é feita (ouvir.js).
          if (primeiraVez) { falas.pop(); deixarPergunta(pergunta, escuta.conversando()); location.hash = "#/perguntar/pode"; return; }
          if (podeIa()) {
            const ditas = falas.slice(0, -1).filter((o) => o.resposta?.texto).slice(-2).map((o) => [o.pergunta, o.resposta.texto.map(soTexto).join(" ")]);
            try { f.resposta = await ia.perguntarAoServidor(pergunta, c, ditas, { cidades, achar }); } catch (e) { nota = e.message === "429" ? "Por hoje, acabaram as perguntas para a inteligência artificial. Quem respondeu foi o próprio telefone." : "A inteligência artificial não respondeu agora. Quem respondeu foi o próprio telefone."; }
          }
        }
        if (f.resposta) {
          // O telefone também entendeu, e a tela dele tem o mesmo número: o cartão dela, com a barra, no lugar do que só diz o nome.
          const daqui = lido.faz === "abrir" && !lido.tema.startsWith("f:") ? await responder(lido, c, ferramentas) : null, n = daqui?.cartao?.includes('class="cem"') && soTexto(daqui.texto[0]).replace(/\s/g, " ").match(/^R\$ [\d,]+ de cada R\$ 100/)?.[0];
          if (n && f.resposta.texto.some((t) => soTexto(t).replace(/\s/g, " ").includes(n))) Object.assign(f.resposta, { cartao: daqui.cartao, rota: daqui.rota, p: daqui.p, lugar: daqui.lugar });
          return;
        }
        f.resposta = await responder(lido, c, ferramentas, antes);
        if (nota) f.resposta.nota = nota;
        if (CONTA && comEle && f.resposta.fatos && !f.resposta.nao) { const t = await esperto.contar(pergunta, f.resposta.fatos); if (t) { f.resposta.texto = [x(t).replace(/R\$ ?\d[\d.,]*(?: (?:mil|mi|bi|tri|milhão|milhões|bilhão|bilhões|trilhão|trilhões)\b)?|\d[\d.,]*%/g, (n) => `<b>${n.replaceAll(" ", "\u00a0")}</b>`)]; f.resposta.doModelo = true; } }
        if (f.resposta.guardar && !guardar(f.resposta.guardar)) f.resposta = { texto: ["Não deu para guardar: o telefone está sem espaço."] };
      } catch { f.resposta = { rede: true }; } finally { ocupado = false; ver(true); }
    };
    const perguntar = async (pergunta, mudar) => { const i = falas.length; await fazer(pergunta, mudar); return falas[i]?.resposta; };
    /** Um toque numa pergunta ou numa opção: no meio da conversa por voz, a resposta também é lida. */
    const tocou = (pergunta, mudar) => { if (escuta.conversando()) return escuta.responder(async () => emVoz(await perguntar(pergunta, mudar))); escuta.fechar(); perguntar(pergunta, mudar); };
    t.querySelector("header .fechar").onclick = () => (history.length > 1 ? history.back() : desviar("#/inicio"));   // volta para onde a pessoa estava
    t.querySelector("form").onsubmit = (e) => { e.preventDefault(); perguntar(campo.value); };
    let dados = null;
    arquivo("busca", "brasil").then((d) => { dados = d; });
    campo.oninput = () => { acertar(); const l = nomesPara(campo.value.trim(), c, dados); nomes.innerHTML = l; nomes.hidden = !l; };
    const olhando = doAparelho().then((s) => { sabe = s; acertar(); if (!falas.length) ver(false); return s; });
    const formulario = t.querySelector("form");
    const escuta = ligarEscuta(t.querySelector(".escuta"), {
      escrito: (texto) => { campo.value = `${campo.value} ${texto}`.trim().slice(0, MAIOR); acertar(); },
      perguntou: async (texto) => emVoz(await perguntar(texto)),
      aberta: (sim) => { formulario.hidden = sim; if (sim) nomes.hidden = true; },
      semVoz: (texto) => { recado.textContent = texto; recado.hidden = false; },
    });
    seguirTeclado(t.querySelector(".conversa"));
    const falar = (modo) => { recado.hidden = true; escuta.abrir(modo); };
    microfone.onclick = () => falar("ditar");
    porVoz.onclick = () => falar("conversar");
    lugar.onclick = async (e) => {
      const b = e.target.closest("button"), d = b?.dataset;
      if (!d) return;
      if (d.pergunta) return tocou(d.pergunta);
      if (d.ouvir) { const fala = emVoz(falas[d.ouvir].resposta); if (escuta.conversando()) return escuta.responder(async () => fala); escuta.fechar(); return ouvirOuParar(fala); }
      if (d.nao) { const r = falas[d.nao].resposta; delete r.trocar; r.texto = [`Tudo bem. Continua ${c ? `em ${x(c.nome)}` : "como está"}.`]; return ver(false); }
      if (d.trocar) { const k = falas[d.trocar].resposta.trocar, nova = { nome: k.nome, uf: k.uf, ibge: k.ibge, caminho: caminho([k.nome, k.uf, k.ibge, (await abrirTudo()).cidades.find((o) => o[2] === k.ibge)?.[3]]) }; guardarCidade(nova); esquecerNomes(); falas = []; await cidadeDaBarra(nova.caminho); await renovar(nova, escolhas()); return desviar("#/inicio"); }
      const lido = falas[d.de]?.lido, nome = [...b.querySelector("span").childNodes].map((n) => n.textContent).filter(Boolean).join(", ").replace(/\?, .*/, "?");
      if (!lido) return;
      if (d.ibge) { const k = lido.onde.opcoes.find((o) => String(o.ibge) === d.ibge); return tocou(nome, { ...lido, onde: { ...lido.onde, lugar: k.ibge === c?.ibge ? "cidade" : "outra", cidade: k } }); }
      tocou(nome, { ...lido, tema: d.tema, faz: d.tema.startsWith("n:") ? "nao" : "abrir" });
    };
    addEventListener("hashchange", calarVoz, { once: true });
    ver(false);
    const deixada = pegarPergunta();
    if (deixada && foiFalada()) escuta.responder(async () => emVoz(await perguntar(deixada)));
    else if (deixada) perguntar(deixada);
    else if (ouvindoJa === "ouvir") { emLugar("#/ajudante"); falar("conversar"); }
  } }, mostrar);
}
