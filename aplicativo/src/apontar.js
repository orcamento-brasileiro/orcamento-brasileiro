// Apontar um problema, pelo mapa: o que a pessoa viu, o que aconteceu, onde é, a foto e o texto pronto para a ouvidoria da prefeitura. Funciona sem servidor nenhum: a foto, o lugar
// e o que ela escreveu ficam na memória do telefone até ela enviar, e somem quando ela fecha o aplicativo. O mapa e a folha são de folha.js.
// Endereços: #/apontar, #/apontar/obra (qual das paradas) e #/apontar/<tipo>/ com caso, onde, endereco, fora (o lugar é de outra cidade), foto e texto. Com o mapa dos vizinhos ligado,
// #/apontar é ele, #/apontar/tipo é o começo, e antes do texto vem quem. O mapa dos vizinhos (vizinhos.js) é outra parte, e está desligado (ligado.js).
// A lista de obras do TCU diz a cidade, e não o lugar: por isso não há mapa com as obras dentro da cidade.
import { apagarOriginal, mandarFoto } from "./avisos.js";
import { arquivo } from "./dados.js";
import { figura } from "./figura-do-caso.js";
import { CAMERA, mapaDe, naFolha, numaLinha, pino, retratoDoMapa, vazio } from "./folha.js";
import { LIGADO } from "./ligado.js";
import { contatosDaOuvidoria } from "./ouvidoria.js";
import { dinheiroDaArea, falta, gastoDaArea, nomeDoCaso, textoPronto, TIPOS } from "./problemas.js";
import { abrirCartao, barraDoAlto, botaoVoltar, desviar, esperar, pintar, SETA, veioDe } from "./telas.js";
import { deCidade, emCidade, escapar as x } from "./texto.js";

/** O que a pessoa está apontando agora: {ibge, tipo, caso, obra, foto: {arquivo, url}, ponto: [longitude, latitude], rua, mapinha: o desenho em volta do
 *  ponto, endereco e escrito: o que ela escreveu, conserta: voltou do fim para mudar uma coisa só}. Com o mapa dos vizinhos ligado, também: `mandado`, o ponto que já foi; `troca`, o que ganha outra foto; `cidade`, a dele; `volta`, para onde o texto pronto volta; `envio`, `mandando` e `falhou`, do pedido. */
let agora = {}, daLista = false;   // `daLista`: a pessoa passou por "Qual obra?"
let doMapa = null;   // o lugar em que o mapa do dinheiro estava quando a pessoa tocou em "Apontar um problema" (mapas.js)
export const noPonto = (ibge, ponto) => { doMapa = { ibge, ponto }; };
const LADO = 1600;   // a foto menor: abre em qualquer formulário, e ainda se vê o problema
export { figura };
/** Quem responde pela cidade: em Brasília não há prefeitura. */
export const quem = (c) => (c.uf === "DF" ? { a: "o governo do Distrito Federal", A: "O governo do Distrito Federal", da: "do governo do Distrito Federal", para: "o governo", inteiro: "o governo do Distrito Federal" } : { a: "a prefeitura", A: "A prefeitura", da: "da prefeitura", para: "a prefeitura", inteiro: `a prefeitura ${deCidade(c.nome)}` });
export const tela = (nome, titulo, voltar, html, ligar) => ({ nome, titulo, ligar, html: `<main class="cheia assunto cor-geral apontar">
    ${barraDoAlto(voltar)}
    <div class="miolo">${html}</div>
  </main>` });

// ---- 1. O que você viu? ----
const ESCOLHA = LIGADO.vizinhos ? "#/apontar/tipo" : "#/apontar";
const PRIMEIRO = (tipo) => `#/apontar/${tipo === "obra" ? "obra" : `${tipo}/caso`}`;
const telaDoTipo = (c, ponto) => naFolha({ nome: "O que você viu?", titulo: "Apontar um problema", c, ponto, deNovo: true, voltar: LIGADO.vizinhos ? botaoVoltar("#/apontar", "Mapa") : botaoVoltar("#/participar", "Participar"), html: `
      <h1 tabindex="-1">O que você viu?</h1>
      <div class="nove">${Object.entries(TIPOS).map(([tipo, { nome, icone }]) => `<a href="${PRIMEIRO(tipo)}"><i>${figura(icone)}</i><span>${nome}</span></a>`).join("")}</div>
      <p class="nota">Perigo agora? Ligue <a href="tel:193">193</a>, bombeiros, ou <a href="tel:190">190</a>, polícia.</p>` });

/** Só quando a cidade tem obra na lista do TCU: qual delas é. */
const obrasDe = (d) => d?.perguntas?.["obras-paradas"]?.b.findLast((k) => k.t === "lista")?.l.filter((o) => o.n && !/^[A-Z]{2} · /.test(o.s ?? "")) ?? [];   // a última lista: em Brasília, a primeira é de quem paga, e nesta há obra de outro lugar, sem cidade
const telaDaObra = (c, obras) => naFolha({ nome: "Qual obra?", c, ponto: agora.ponto, voltar: botaoVoltar(ESCOLHA, "O que você viu?"), html: `
      <h1 tabindex="-1">Qual obra?</h1>
      <p class="orienta">${obras.length === 1 ? "Esta está parada" : "Estas estão paradas"}, segundo a lista do TCU de obras com dinheiro federal.</p>
      <ul class="perguntas menores">${obras.map((o, i) => `<li><a href="#/apontar/obra/onde" data-obra="${i}"><span><b>${x(o.n)}</b>${o.s ? `<small>${x(o.s)}</small>` : ""}</span>${SETA}</a></li>`).join("")}<li><a href="#/apontar/obra/onde" data-obra="-1"><span><b>Outra obra</b></span>${SETA}</a></li></ul>`,
ligar: (t) => { t.querySelectorAll("[data-obra]").forEach((a) => { a.onclick = () => {
  const qual = Number(a.dataset.obra), o = obras[qual];   // pelo lugar na lista: há cidades com duas obras do mesmo nome
  if ((agora.qual !== undefined && agora.qual !== qual) || agora.pronto) retomar({ ibge: c.ibge, tipo: "obra" });
  comecar(c, "obra");
  Object.assign(agora, { qual, obra: o?.n ?? "", daLista: o?.s ?? "" });
}; }); } });

/** Outro problema, outra cidade ou um que já foi mandado começa do zero; voltar para conferir o mesmo, não. */
function comecar(c, tipo) { if (agora.ibge !== c.ibge || agora.tipo !== tipo || agora.mandado) retomar({ ibge: c.ibge, tipo }); }
/** Quem viu que o lugar é de outra cidade, e trocou de cidade por isso ("#/cidade?problema"), não perde a foto nem o ponto. A obra era da lista da cidade de antes.
 *  Devolve a tela para onde voltar. */
export function emOutraCidade({ ibge }) {
  if (!agora.tipo) return "apontar";
  if (agora.ibge === ibge) return `apontar/${agora.tipo}/onde`;
  Object.assign(agora, { ibge, qual: undefined, obra: "", daLista: "", pronto: false });
  return agora.tipo === "obra" ? "apontar/obra" : `apontar/${agora.tipo}/onde`;
}
/** Um ponto que a pessoa já mandou volta para a mão: para fazer o texto da ouvidoria ou para mandar outra foto (meus.js). */
export function retomar(p) {
  if (agora.foto) URL.revokeObjectURL(agora.foto.url);
  agora = { caso: -1, obra: "", daLista: "", foto: null, ponto: null, rua: "", mapinha: "", endereco: "", escrito: "", ...p };
}

// ---- 2. O que aconteceu? ----
/** Depois de cada passo: o seguinte ou, se a pessoa só veio mudar uma coisa, de volta ao texto. */
const seguir = (tipo, passo) => { if (agora.conserta) desviar(`#/apontar/${tipo}/texto`); else location.hash = `#/apontar/${tipo}/${passo}`; };
/** Um campo para escrever, com um botão só. O que se escreve fica na memória do telefone, e vai no texto. */
const campoEBotao = (rotulo, campo) => `<form>${campo.replace(" ", ` id="escreva" aria-label="${rotulo}" maxlength="220" `)}<button type="submit" class="botao">Continuar</button></form>`;
function ligarCampo(t, guardar) {
  const f = t.querySelector("form"), campo = f.querySelector("#escreva"), b = f.querySelector(".botao"), ver = () => b.setAttribute("aria-disabled", String(vazio(campo.value)));
  campo.oninput = ver;
  b.onmousedown = (e) => e.preventDefault();   // o campo fica com o teclado até o toque valer: se ele fechasse antes, a folha desceria, e o toque cairia fora do botão
  // A rua já vem escrita, e falta o número: quem toca no campo começa a escrever no fim.
  campo.addEventListener("focus", () => setTimeout(() => campo.setSelectionRange(campo.value.length, campo.value.length)), { once: true });
  f.onsubmit = (e) => { e.preventDefault(); if (vazio(campo.value)) return campo.focus(); campo.blur(); guardar(numaLinha(campo.value)); };
  ver();
}
function telaDoCaso(c, tipo) {
  const t = TIPOS[tipo], voltar = botaoVoltar(ESCOLHA, "O que você viu?");
  if (tipo === "outra") return naFolha({ nome: "Conte o que você viu", titulo: "O que você viu?", c, ponto: agora.ponto, voltar, html: `
      <h1 tabindex="-1">O que você viu?</h1>
      <p class="orienta">Conte em poucas palavras, sem nome de ninguém.</p>
      ${campoEBotao("O que você viu", `<textarea rows="2">${x(agora.escrito)}</textarea>`)}`, ligar: (onde) => ligarCampo(onde, (escrito) => { agora.escrito = escrito; seguir(tipo, "onde"); }) });
  return naFolha({ nome: "O que aconteceu?", c, ponto: agora.ponto, icone: t.icone, voltar, html: `
      <div class="com-figura">${figura(t.icone)}<h1 tabindex="-1">O que aconteceu?</h1></div>
      <div class="escolher">${t.casos.map(([nome], i) => `<button type="button" data-i="${i}" aria-pressed="${agora.escolheu && agora.caso === i}">${nome}</button>`).join("")}</div>
      <button type="button" class="simples" data-i="-1">Não é nenhum destes</button>`,
    ligar: (onde) => onde.querySelectorAll("[data-i]").forEach((b) => { b.onclick = () => { Object.assign(agora, { caso: Number(b.dataset.i), escolheu: true }); seguir(tipo, "onde"); }; }) });
}

// ---- 3. Onde é? ----
const semRede = () => (navigator.onLine === false ? "Sem internet, o mapa não abre." : "O mapa não abriu.");
function telaDoLugar(c, tipo) {
  const voltar = agora.troca ? botaoVoltar(`#/apontar/motivo/${agora.troca}`, "A sua foto") : tipo === "obra" ? (daLista ? botaoVoltar("#/apontar/obra", "Qual obra?") : botaoVoltar(ESCOLHA, "O que você viu?")) : botaoVoltar(`#/apontar/${tipo}/caso`, "O que aconteceu?");
  return naFolha({ nome: "Onde é?", c, ponto: agora.ponto, icone: TIPOS[tipo].icone, voltar, html: `
      <h1 tabindex="-1">Onde é?</h1>
      <p class="orienta" id="diga" aria-live="polite">Abrindo o mapa…</p>
      <button type="button" class="o-endereco" id="corrigir" aria-describedby="a-rua" hidden><span id="a-rua" aria-live="polite"><small>Perto de</small><b></b></span><u>Corrigir</u></button>
      <button type="button" class="suave" id="escrever">Escrever o endereço</button>
      <button type="button" class="botao" id="e-aqui" aria-disabled="true">É aqui</button>`, ligar: (onde, v) => {
    onde.querySelector("#corrigir").onclick = onde.querySelector("#escrever").onclick = () => { location.hash = `#/apontar/${tipo}/endereco`; };
    onde.querySelector("#e-aqui").onclick = async (e) => {
      if (e.currentTarget.getAttribute("aria-disabled") === "true") return;
      if (v.ruas) {
        Object.assign(agora, { ponto: v.ruas.meio(), rua: v.ruas.rua(), endereco: "" });
        const meu = agora, rota = location.hash, mapinha = await retratoDoMapa(v);
        meu.mapinha = mapinha;
        if (location.hash !== rota) return;
        if (v.ruas.fora()) { location.hash = `#/apontar/${tipo}/fora`; return; }
      }
      seguir(tipo, "foto");
    };
  }, mudou: (v) => {
    const t = document.querySelector(".folha"), diga = t.querySelector("#diga"), pronto = v.ruas ? v.marcou : v.caiu && !!agora.ponto, l = v.lugar, escrever = (q, texto) => { if (q.textContent !== texto) q.textContent = texto; };   // o leitor de tela só fala o que mudou
    if (v.caiu && !agora.ponto) return desviar(`#/apontar/${tipo}/endereco`);
    t.querySelector("#corrigir").hidden = !(v.ruas && pronto);
    t.querySelector("#escrever").hidden = !!v.ruas && pronto;
    t.querySelector("#e-aqui").setAttribute("aria-disabled", String(!pronto));
    escrever(t.querySelector("#e-aqui"), v.caiu ? "Continuar" : "É aqui");
    if (v.ruas && pronto) {
      const rua = v.ruas.rua();
      escrever(t.querySelector("#a-rua small"), rua ? "Perto de" : "O lugar");
      escrever(t.querySelector("#a-rua b"), rua || "Marcado no mapa");
    }
    escrever(diga, v.caiu ? `${semRede()} O lugar que você já marcou continua valendo.` : !v.ruas ? "Abrindo o mapa…"
      : pronto ? "Arraste o mapa até o ponto ficar no lugar."
      : l?.desligado ? "A localização do telefone está desligada. Arraste o mapa ou toque no lugar."
      : l && !l.semPermissao && l.lat === undefined ? "O telefone não disse onde você está. Arraste o mapa ou toque no lugar."
      : l?.lat !== undefined ? "O telefone só disse a região. Arraste o mapa ou toque no lugar." : "Arraste o mapa ou toque no lugar.");
  } });
}
/** A rua do lugar que já está marcado, para a pessoa só completar. Sem lugar marcado, o campo começa vazio: a rua do meio do mapa não é a dela. */
const ruaDoPonto = (c) => { const v = mapaDe(c, agora.ponto); return v.ruas && v.marcou ? v.ruas.rua() : agora.rua; };
/** O endereço escrito vale no lugar do ponto: o texto leva um ou outro. */
function telaDoEndereco(c, tipo) {
  return naFolha({ nome: "Qual é o endereço?", c, ponto: agora.ponto, onde: false, voltar: veioDe(`#/apontar/${tipo}/onde`) ? botaoVoltar(`#/apontar/${tipo}/onde`, "Onde é?").replace(/<span>.*?<\/span>/, "<span>Voltar ao mapa</span>") : tipo === "obra" ? botaoVoltar(ESCOLHA, "O que você viu?") : botaoVoltar(`#/apontar/${tipo}/caso`, "O que aconteceu?"), html: `
      <h1 tabindex="-1">Qual é o endereço?</h1>
      <p class="orienta" id="diga">Rua e número, ou um lugar conhecido perto.</p>
      ${campoEBotao("O endereço", `<input type="text" autocomplete="street-address" enterkeyhint="next" value="${x(agora.endereco || ruaDoPonto(c))}">`)}`,
    ligar: (onde) => ligarCampo(onde, (endereco) => { Object.assign(agora, { endereco, ponto: null, rua: "", mapinha: "" }); seguir(tipo, "foto"); }),
    mudou: (v) => { if (v.caiu) document.querySelector("#diga").textContent = `${semRede()} Escreva a rua e o número, ou um lugar conhecido perto.`; } });
}
/** O contorno do mapa é simples, e a divisa pode passar por ali: a tela avisa, e quem sabe é a pessoa. */
const telaDeFora = (c, tipo) => naFolha({ nome: "Outra cidade", c, ponto: agora.ponto, icone: TIPOS[tipo].icone, onde: false, voltar: botaoVoltar(`#/apontar/${tipo}/onde`, "Onde é?"), html: `
      <h1 tabindex="-1">Este lugar parece ficar fora ${x(deCidade(c.nome))}</h1>
      <p class="orienta">O texto vai para ${x(quem(c).inteiro)}.</p>
      <a class="botao" href="#/cidade?problema">Mudar de cidade</a>
      <button type="button" class="suave" id="mesmo">É ${x(emCidade(c.nome))} mesmo</button>`, ligar: (onde) => { onde.querySelector("#mesmo").onclick = () => seguir(tipo, "foto"); } });

// ---- 4. Tem uma foto? ----
/** A foto menor e refeita: o lugar, a hora e o aparelho, que a câmera esconde dentro do arquivo, ficam para trás. */
async function refazer(arquivoDaFoto) {
  const url = URL.createObjectURL(arquivoDaFoto);
  try {
    const i = new Image();
    i.src = url;
    await i.decode();
    const k = Math.min(1, LADO / Math.max(i.naturalWidth, i.naturalHeight)), q = Object.assign(document.createElement("canvas"), { width: Math.round(i.naturalWidth * k), height: Math.round(i.naturalHeight * k) });
    q.getContext("2d").drawImage(i, 0, 0, q.width, q.height);
    const nova = await new Promise((r) => q.toBlob(r, "image/jpeg", 0.86));
    if (!nova) throw new Error("sem foto");
    return { arquivo: nova, url: URL.createObjectURL(nova) };
  } finally { URL.revokeObjectURL(url); apagarOriginal(); }
}
function telaDaFoto(c, tipo) {
  const depois = LIGADO.vizinhos && agora.ponto && !agora.mandado ? "quem" : "texto";
  return naFolha({ nome: "Tem uma foto?", c, ponto: agora.ponto, icone: agora.ponto ? TIPOS[tipo].icone : null, onde: false, voltar: botaoVoltar(`#/apontar/${tipo}/${agora.endereco ? "endereco" : "onde"}`, agora.endereco ? "Qual é o endereço?" : "Onde é?"), html: `
      <h1 tabindex="-1">Tem uma foto?</h1>
      <p class="orienta">Não mostre o rosto de ninguém nem placa de carro.</p>
      <label class="botao da-foto">${CAMERA}<span>Tirar uma foto</span><input type="file" accept="image/*" capture="environment"></label>
      <div class="dois"><label class="suave da-foto"><span>Da galeria</span><input type="file" accept="image/*"></label><button type="button" class="suave" id="sem-foto">Sem foto</button></div>
      <p class="nota" role="status"></p>`, ligar: (onde) => {
    const aviso = onde.querySelector("[role=status]"), meu = agora, rota = location.hash, entrada = [...onde.querySelectorAll("input")];
    const por = (foto) => { if (meu.foto && meu.foto !== foto) URL.revokeObjectURL(meu.foto.url); meu.foto = foto; };
    entrada.forEach((i) => { i.onchange = async () => {
      if (!i.files[0]) return;
      aviso.textContent = "Abrindo a foto…";
      try { por(await refazer(i.files[0])); } catch { aviso.textContent = "Não deu para abrir essa foto. Tente outra."; i.value = ""; return; }
      if (agora === meu && location.hash === rota) seguir(tipo, depois);
    }; });
    onde.querySelector("#sem-foto").onclick = () => { por(null); seguir(tipo, depois); };
  } });
}

// ---- Quem cuida: só com o mapa dos vizinhos ligado, antes de mandar o ponto ----
function telaDeQuem(c, tipo, d) {
  const t = TIPOS[tipo], q = quem(c), g = gastoDaArea(tipo, d), [n, frase] = g ? dinheiroDaArea(g, q.da) : [];
  return tela("Quem cuida", "Quem cuida disso", botaoVoltar(`#/apontar/${tipo}/foto`, "Tem uma foto?"), `
      <h1 tabindex="-1">${t.dela ? `${t.dela} ${q.a}` : `${q.A} sabe dizer quem cuida`}</h1>
      ${t.nota && !(c.uf === "DF" && /prefeitura/.test(t.nota)) ? `<p class="texto">${t.nota}</p>` : ""}
      ${agora.daLista ? `<p class="texto">O que a lista do TCU diz dela: ${x(agora.daLista)}.</p>` : ""}
      ${g ? `<div class="gasto-da-area cor-${t.area}"><p class="grande"><span class="num p">${n}</span><span class="ao-lado">${x(frase)}</span></p><span class="cem"><i style="width:${g.n}%"></i></span><p class="nota">${g.v ? `${x(g.v)} em ${g.ano}` : `Em ${g.ano}`}</p>${d.aviso ? `<p class="atencao">${x(d.aviso)}</p>` : ""}</div>` : ""}
      <h2>O que vai aparecer no mapa</h2>
      <div class="no-texto">${figura(t.icone)}<span><b>${x(nomeDoCaso(agora))}</b><small>${agora.foto ? "o lugar e a foto" : "o lugar"}, sem o seu nome</small></span></div>
      <button type="button" class="botao" id="mandar-ponto">Mandar</button><p class="nota">A foto é conferida antes de aparecer para os outros.</p><a class="contorno" id="sem-mandar" href="#/apontar/${tipo}/texto" hidden>Fazer o texto para a ouvidoria</a>`, (onde) => {
    const mandar = onde.querySelector("#mandar-ponto"), meu = agora, rota = location.hash;
    // Mandar demora, e a pessoa pode sair desta tela e voltar: o que está acontecendo fica no problema, e não no botão.
    const mostrarEnvio = () => { const b = document.querySelector("#mandar-ponto"); if (!b || agora !== meu) return; b.disabled = !!meu.mandando; b.textContent = meu.mandando ? "Mandando…" : "Mandar"; document.querySelector("#sem-mandar").hidden = !meu.falhou; };
    mandar.onclick = async () => {
      if (meu.mandando) return;
      Object.assign(meu, { mandando: true, falhou: false });
      mostrarEnvio();
      const id = await (await import("./vizinhos.js")).mandarPonto(c, meu, () => { meu.mandando = false; mostrarEnvio(); return document.querySelector("#mandar-ponto") ?? document.querySelector("#tela h1"); });
      Object.assign(meu, { mandando: false, falhou: !id }, id ? { mandado: id, troca: "", cidade: c, volta: [`#/apontar/anotado/${tipo}`, "Anotado"] } : {});
      mostrarEnvio();
      if (id && agora === meu && location.hash === rota) desviar(`#/apontar/anotado/${tipo}`);
    };
    mostrarEnvio();
  });
}

// ---- 5. Quem cuida e o texto pronto ----
/** O iPhone só deixa a página copiar sozinha em endereço da internet; aqui dentro, o texto é copiado de um campo, como a pessoa faria. */
async function copiar(texto) {
  try { await navigator.clipboard.writeText(texto); return true; } catch { /* tenta do outro jeito */ }
  const campo = Object.assign(document.createElement("textarea"), { value: texto, readOnly: true });
  campo.style.cssText = "position:fixed;top:0;left:0;opacity:0;font-size:16px";
  document.body.append(campo);
  campo.select();
  campo.setSelectionRange(0, texto.length);
  try { return document.execCommand("copy"); } finally { campo.remove(); }
}
/** Um quadrinho do fim: o que vai junto, e o toque para mudar. */
const quadrinho = (id, passo, nome, dentro) => `<a href="${passo}" id="${id}"><span>${dentro}</span><b>${nome}</b></a>`;
/** `contato`: o arquivo com os contatos da ouvidoria da cidade, que ainda pode estar vindo. */
function telaDoTexto(c, tipo, d, contato) {
  Object.assign(agora, { pronto: true, conserta: false });
  const t = TIPOS[tipo], q = quem(c), df = c.uf === "DF", g = gastoDaArea(tipo, d), [n, frase] = g ? dinheiroDaArea(g, df ? "dele" : "dela") : [], texto = textoPronto(agora), incompleto = falta(agora), nota = t.nota && !(df && /prefeitura/.test(t.nota)) ? t.nota : "";
  const { ponto, foto, endereco } = agora;
  const fica = ["O texto", ponto || endereco ? "o lugar" : "", foto ? "a foto" : ""].filter(Boolean), junto = fica.length > 1 ? `${fica.slice(0, -1).join(", ")} e ${fica.at(-1)} ficam` : "O texto fica";
  return tela("O texto pronto", "O texto está pronto", botaoVoltar(...(agora.volta ?? [`#/apontar/${tipo}/foto`, "Tem uma foto?"])), `
      <h1 tabindex="-1">${t.dela ? `${t.dela} ${q.a}` : `${q.A} sabe dizer quem cuida`}</h1>
      ${nota ? `<p class="texto">${nota}</p>` : ""}
      ${agora.daLista ? `<p class="texto">O que a lista do TCU diz da obra: ${x(agora.daLista)}.</p>` : ""}
      ${g ? `<div class="o-gasto cor-${t.area}"><p><b>${n}</b><span>${x(frase)} em ${g.ano}</span></p><span class="cem"><i style="width:${g.n}%"></i></span>${d.aviso ? `<p class="atencao">${x(d.aviso)}</p>` : ""}</div>` : ""}
      <h2>${incompleto.length ? `Falta você escrever ${incompleto.join(" e ")}` : "O seu texto está pronto"}</h2>
      ${agora.mandado ? "" : `<div class="quadrinhos">${endereco || !ponto ? quadrinho("mudar-lugar", `#/apontar/${tipo}/${endereco ? "endereco" : "onde"}`, endereco ? "Mudar o endereço" : "Pôr o lugar", endereco ? `<em>${x(endereco)}</em>` : "") : quadrinho("mudar-lugar", `#/apontar/${tipo}/onde`, "Mudar o lugar", `${agora.mapinha ? `<img src="${agora.mapinha}" alt="">` : ""}${pino(t.icone)}`)}${quadrinho("mudar-foto", `#/apontar/${tipo}/foto`, foto ? "Trocar a foto" : "Pôr uma foto", foto ? `<img src="${foto.url}" alt="">` : CAMERA)}</div>`}
      <div class="texto-pronto">${texto.split("\n\n").map((p) => `<p>${x(p)}</p>`).join("")}</div>
      ${incompleto.length ? `<p class="nota">Complete onde está “escreva aqui” na hora de mandar.</p>` : ""}
      <button type="button" class="botao" id="copiar">Copiar o texto</button>
      ${agora.mandado ? "" : `<p class="nota">${junto} só no seu telefone até você mandar.${ponto ? " O desenho das ruas vem da internet, e quem o entrega fica sabendo a região que você olhou." : ""}</p>`}`, (onde) => {
    const bCopiar = onde.querySelector("#copiar");
    onde.querySelectorAll(".quadrinhos a").forEach((a) => { a.onclick = () => { agora.conserta = true; }; });
    bCopiar.onclick = async () => {
      const foi = await copiar(texto);
      // Internet lenta: depois de um segundo e meio, fica a procura.
      const para = contatosDaOuvidoria(await Promise.race([contato, new Promise((r) => setTimeout(r, 1500, null))]), { c, q, texto, assunto: `${nomeDoCaso(agora)}, ${c.nome}`, foto: !!foto });
      const cartao = abrirCartao(foi ? "Texto copiado. Agora mande para a ouvidoria" : "Mande para a ouvidoria", `${foi ? "" : "<p>Não deu para copiar sozinho. Veja o texto de novo e toque e segure nele para copiar.</p>"}<p>É onde ${q.para} recebe pedidos e reclamações. A lei dá 30 dias para a resposta, que podem virar 60.</p>`, bCopiar,
        `<div class="pe-do-cartao">${para.principal}<button type="button" class="suave" id="enviar">${foto ? "Mandar com a foto" : "Mandar de outro jeito"}</button>${para.outros}<button type="button" class="simples" data-fechar>Ver o texto de novo</button>${para.nota}<p class="nota" role="status"></p></div>`);
      const enviar = cartao?.querySelector("#enviar");
      if (enviar) enviar.onclick = async () => {
        enviar.disabled = true;
        let deu = true;
        try { deu = await mandarFoto(foto?.arquivo, texto) !== false; } catch { deu = false; }
        enviar.disabled = false;
        cartao.querySelector("[role=status]").textContent = deu ? "" : "Não deu para mandar daqui. Cole o texto no lugar onde você vai mandar.";
      };
    };
  });
}

export async function abrir([, tipo, passo], c, mostrar) {
  if (!c) return desviar("#/participar");
  if (LIGADO.vizinhos) {
    const vizinhos = await import("./vizinhos.js");
    if (vizinhos.sua(tipo)) return vizinhos.abrir([tipo, passo], c, mostrar);
    if (!vizinhos.aceitou()) return desviar("#/apontar/combinado");
  }
  if (!tipo || tipo === "tipo") { if (agora.pronto || agora.mandado || agora.troca || agora.mandando) retomar({}); const ponto = doMapa?.ibge === c.ibge ? doMapa.ponto : undefined; doMapa = null; return pintar(telaDoTipo(c, ponto), mostrar); }
  if (!TIPOS[tipo]) return desviar("#/apontar");
  const rota = location.hash;
  if (tipo === "obra" && !passo) {
    const obras = obrasDe(await esperar(arquivo("tudo", c.ibge), mostrar));
    if (location.hash !== rota) return;
    daLista = obras.length > 0;
    if (!obras.length) { comecar(c, "obra"); return desviar("#/apontar/obra/onde"); }
    return pintar(telaDaObra(c, obras), mostrar);
  }
  if (agora.cidade && agora.tipo === tipo) c = agora.cidade;   // o ponto já mandado pode ser de outra cidade
  // A página pode ter sido carregada de novo no meio do caminho: sem a escolha, o texto perderia o nome da obra sem avisar.
  if (tipo === "obra" && (agora.tipo !== "obra" || agora.ibge !== c.ibge)) return desviar("#/apontar/obra");
  if (passo === "caso" && tipo === "obra") return desviar("#/apontar/obra");
  if (passo === "caso" || passo === "onde") { comecar(c, tipo); return pintar((passo === "caso" ? telaDoCaso : telaDoLugar)(c, tipo), mostrar); }
  // Quem chega no meio do caminho (o aplicativo fechou e abriu de novo) recomeça: a foto e o lugar não ficaram guardados.
  if (agora.tipo !== tipo || agora.ibge !== c.ibge) return desviar(PRIMEIRO(tipo));
  const contato = arquivo("ouvidorias", c.ibge);   // já vem vindo enquanto a pessoa marca o lugar
  const daFolha = { endereco: telaDoEndereco, fora: telaDeFora, foto: telaDaFoto }[passo];
  if (agora.mandado && passo !== "texto") return desviar("#/apontar");   // já foi: o botão de mandar não aparece de novo
  if (daFolha) return pintar(daFolha(c, tipo), mostrar);
  if (passo !== "texto" && !(LIGADO.vizinhos && agora.ponto)) return desviar(`#/apontar/${tipo}/texto`);
  const d = TIPOS[tipo].area ? await esperar(arquivo("", c.ibge), mostrar).catch(() => null) : null;   // sem os números, o texto sai do mesmo jeito
  if (location.hash === rota) pintar((passo === "texto" ? telaDoTexto : telaDeQuem)(c, tipo, d, contato), mostrar);
}
