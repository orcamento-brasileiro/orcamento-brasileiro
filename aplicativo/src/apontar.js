// Apontar um problema: o que a pessoa viu, onde é, quem cuida e o texto pronto para a ouvidoria da prefeitura. Funciona sem servidor nenhum: a foto e o lugar ficam na
// memória do telefone até a pessoa enviar, e somem quando ela fecha o aplicativo. Endereços: #/apontar, #/apontar/obra (qual das paradas), #/apontar/<tipo>/onde,
// #/apontar/<tipo>/quem e #/apontar/<tipo>/texto; #/apontar/tipo é o mesmo que #/apontar quando o mapa dos vizinhos está ligado. O mapa dos vizinhos (vizinhos.js) é outra parte, e está desligado (ligado.js).
// A lista de obras do TCU diz a cidade, e não o lugar: por isso não há mapa com as obras dentro da cidade.
import { apagarOriginal, mandarFoto, posicao, sabeOnde } from "./avisos.js";
import { arquivo } from "./dados.js";
import { desenho } from "./desenhos.js";
import { LIGADO } from "./ligado.js";
import { contatosDaOuvidoria } from "./ouvidoria.js";
import { dinheiroDaArea, falta, gastoDaArea, nomeDoCaso, textoPronto, TIPOS } from "./problemas.js";
import { abrirCartao, barraDoAlto, botaoVoltar, desviar, esperar, pintar, SETA } from "./telas.js";
import { deCidade, emCidade, escapar as x } from "./texto.js";

/** O que a pessoa está apontando agora: {ibge, tipo, caso, obra, foto: {arquivo, url}, ponto: [longitude, latitude], rua}. Com o mapa dos vizinhos ligado, também: `mandado`, o
 *  ponto que já foi; `troca`, o que ganha outra foto; `cidade`, a dele; `volta`, para onde o texto pronto volta; `envio`, `mandando` e `falhou`, do pedido. */
let agora = {}, daLista = false;   // `daLista`: a pessoa passou por "Qual obra?"
const LADO = 1600;   // a foto menor: abre em qualquer formulário, e ainda se vê o problema
export const figura = ([nome, cor], classe = "") => desenho(nome, `cor-${cor} ${classe}`.trim());
/** Quem responde pela cidade: em Brasília não há prefeitura. */
export const quem = (c) => (c.uf === "DF" ? { a: "o governo do Distrito Federal", A: "O governo do Distrito Federal", da: "do governo do Distrito Federal", para: "o governo", inteiro: "o governo do Distrito Federal" } : { a: "a prefeitura", A: "A prefeitura", da: "da prefeitura", para: "a prefeitura", inteiro: `a prefeitura ${deCidade(c.nome)}` });
export const tela = (nome, titulo, voltar, html, ligar) => ({ nome, titulo, ligar, html: `<main class="cheia assunto cor-geral apontar">
    ${barraDoAlto(voltar)}
    <div class="miolo">${html}</div>
  </main>` });

// ---- 1. O que você viu? ----
const ESCOLHA = LIGADO.vizinhos ? "#/apontar/tipo" : "#/apontar";
const telaDoTipo = () => tela("O que você viu?", "Apontar um problema", LIGADO.vizinhos ? botaoVoltar("#/apontar", "Mapa") : botaoVoltar("#/participar", "Participar"), `
      <h1 tabindex="-1">O que você viu?</h1>
      <div class="botoes altos">${Object.entries(TIPOS).map(([tipo, { nome, icone }]) => `<a href="#/apontar/${tipo === "obra" ? "obra" : `${tipo}/onde`}">${figura(icone)}<span>${nome}</span></a>`).join("")}</div>
      <p class="nota">Perigo agora? Ligue <a href="tel:193">193</a>, bombeiros, ou <a href="tel:190">190</a>, polícia.</p>`);

/** Só quando a cidade tem obra na lista do TCU: qual delas é. */
const obrasDe = (d) => d?.perguntas?.["obras-paradas"]?.b.findLast((k) => k.t === "lista")?.l.filter((o) => o.n && !/^[A-Z]{2} · /.test(o.s ?? "")) ?? [];   // a última lista: em Brasília, a primeira é de quem paga, e nesta há obra de outro lugar, sem cidade
const telaDaObra = (c, obras) => tela("Qual obra?", "Qual obra?", botaoVoltar(ESCOLHA, "O que você viu?"), `
      <h1 tabindex="-1">Qual obra?</h1>
      <p class="texto">${obras.length === 1 ? "Esta está parada" : "Estas estão paradas"} ${x(emCidade(c.nome))}, segundo a lista do TCU de obras com dinheiro federal.</p>
      <ul class="perguntas menores">${obras.map((o, i) => `<li><a href="#/apontar/obra/onde" data-obra="${i}"><span><b>${x(o.n)}</b>${o.s ? `<small>${x(o.s)}</small>` : ""}</span>${SETA}</a></li>`).join("")}<li><a href="#/apontar/obra/onde" data-obra="-1"><span><b>Outra obra</b></span>${SETA}</a></li></ul>`,
(t) => { t.querySelectorAll("[data-obra]").forEach((a) => { a.onclick = () => {
  const qual = Number(a.dataset.obra), o = obras[qual];   // pelo lugar na lista: há cidades com duas obras do mesmo nome
  if ((agora.qual !== undefined && agora.qual !== qual) || agora.pronto) retomar({ ibge: c.ibge, tipo: "obra" });
  comecar(c, "obra");
  Object.assign(agora, { qual, obra: o?.n ?? "", daLista: o?.s ?? "" });
}; }); });

/** Outro problema, outra cidade ou um que já foi mandado começa do zero; voltar para conferir o mesmo, não. */
function comecar(c, tipo) { if (agora.ibge !== c.ibge || agora.tipo !== tipo || agora.mandado) retomar({ ibge: c.ibge, tipo }); }
/** Quem viu que o lugar é de outra cidade, e trocou de cidade por isso ("#/cidade?problema"), não perde a foto nem o ponto. A obra era da lista da cidade de antes.
 *  Devolve a tela para onde voltar. */
export function emOutraCidade({ ibge }) {
  if (!agora.tipo) return "apontar";
  if (agora.ibge === ibge) return `apontar/${agora.tipo}/onde`;
  Object.assign(agora, { ibge, qual: undefined, obra: "", daLista: "", pronto: false });
  return `apontar/${agora.tipo === "obra" ? "obra" : `${agora.tipo}/onde`}`;
}
/** Um ponto que a pessoa já mandou volta para a mão: para fazer o texto da ouvidoria ou para mandar outra foto (meus.js). */
export function retomar(p) {
  if (agora.foto) URL.revokeObjectURL(agora.foto.url);
  agora = { caso: -1, obra: "", daLista: "", foto: null, ponto: null, rua: "", ...p };
}

// ---- 2. Onde é? ----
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
const PINO = (icone) => `<span class="pino" aria-hidden="true"><svg viewBox="0 0 42 50"><path d="M21 49C12 38 2 31 2 20.500a19 19 0 0 1 38 0C40 31 30 38 21 49z" fill="#fff" stroke="currentColor" stroke-width="1.800"/></svg>${figura(icone)}</span>`;
function telaDoLugar(c, tipo) {
  const t = TIPOS[tipo];
  return tela("Onde é?", "Onde é?", agora.troca ? botaoVoltar(`#/apontar/motivo/${agora.troca}`, "A sua foto") : daLista && tipo === "obra" ? botaoVoltar("#/apontar/obra", "Qual obra?") : botaoVoltar(ESCOLHA, "O que você viu?"), `
      <h1 tabindex="-1">Onde é?</h1>
      <p class="texto" id="diga" aria-live="polite">Abrindo o mapa…</p>
      <div class="ruas"><div id="ruas"></div>${PINO(t.icone)}<span class="mais-e-menos"><button type="button" data-zoom="1" aria-label="Aproximar o mapa">+</button><button type="button" data-zoom="-1" aria-label="Afastar o mapa">−</button></span><small>© OpenStreetMap</small></div>
      <div class="lado-a-lado" id="do-mapa">${sabeOnde ? `<button type="button" class="contorno" id="aqui">Usar onde estou</button>` : ""}<button type="button" class="contorno" id="sem-mapa">Continuar sem o mapa</button></div>
      <p class="nota" role="status"></p>
      <p class="nota" id="outra-cidade" aria-live="polite"></p>
      <h2>A foto</h2>
      <div id="a-foto"></div>
      <p class="nota">Não mostre o rosto de ninguém nem placa de carro.</p>
      <button type="button" class="botao" id="continuar"></button>`, (onde) => {
    const aviso = onde.querySelector("[role=status]"), continuar = onde.querySelector("#continuar"), foto = onde.querySelector("#a-foto"), quadro = onde.querySelector(".ruas"), outra = onde.querySelector("#outra-cidade"), diga = onde.querySelector("#diga"), rota = location.hash;
    let ruas = null, marcou = !!agora.ponto, semMapa = false;
    const mostrar = () => {
      const pronto = marcou || semMapa;
      continuar.textContent = pronto ? (agora.foto ? "Continuar" : "Continuar sem foto") : "Arraste o mapa até o lugar";
      continuar.setAttribute("aria-disabled", String(!pronto));
      foto.innerHTML = agora.foto ? `<div class="foto"><img src="${agora.foto.url}" alt="A sua foto"></div><button type="button" class="simples" id="tirar">Tirar esta foto daqui</button>`
        : `<div class="dois"><label class="contorno">Tirar uma foto<input type="file" accept="image/*" capture="environment"></label><label class="contorno">Escolher uma foto<input type="file" accept="image/*"></label></div>`;
      foto.querySelectorAll("input").forEach((i) => { i.onchange = async () => {
        if (!i.files[0]) return;
        aviso.textContent = "";
        try { agora.foto = await refazer(i.files[0]); aviso.textContent = "Foto escolhida."; } catch { aviso.textContent = "Não deu para abrir essa foto. Tente outra."; }
        if (!onde.contains(foto)) return;
        mostrar();
        foto.querySelector("#tirar, input").focus({ preventScroll: true });
      }; });
      const tirar = foto.querySelector("#tirar");
      if (tirar) tirar.onclick = () => { URL.revokeObjectURL(agora.foto.url); agora.foto = null; aviso.textContent = ""; mostrar(); foto.querySelector("input").focus({ preventScroll: true }); };
    };
    /** Segue sem o mapa. O lugar já marcado só se perde quando é a pessoa que escolhe escrever o endereço. */
    const sem = (porque) => {
      const fica = agora.ponto && (porque || agora.troca);
      semMapa = true;
      marcou = false;
      ruas?.mapa.remove();
      ruas = null;
      if (!fica) Object.assign(agora, { ponto: null, rua: "" });
      quadro.hidden = true;
      const botoes = onde.querySelector("#do-mapa"), ESCREVE = "Você escreve o endereço no fim, na hora de mandar o texto.";
      if (fica && !agora.troca) {   // sem o mapa, não dá para arrastar: quem marcou o lugar errado ainda pode desistir dele
        botoes.innerHTML = `<button type="button" class="contorno">Escrever o endereço</button>`;
        botoes.firstChild.onclick = () => { Object.assign(agora, { ponto: null, rua: "" }); botoes.remove(); diga.textContent = ESCREVE; continuar.focus({ preventScroll: true }); };
      } else botoes.remove();
      aviso.textContent = outra.textContent = "";
      diga.textContent = `${porque}${fica ? "O lugar que você já marcou continua valendo." : ESCREVE}`;
      mostrar();
    };
    const SEM_REDE = "O mapa das ruas precisa de internet. ";
    /** O texto vai para quem cuida da cidade escolhida: um ponto em outra cidade só avisa, porque o contorno do mapa é simples. */
    const conferirCidade = () => { const fora = ruas && marcou && ruas.fora(); outra.innerHTML = fora ? `Este lugar parece ficar fora ${x(deCidade(c.nome))}. O texto é para ${x(quem(c).inteiro)}. <a href="#/cidade?problema">Mudar de cidade</a>` : ""; };
    mostrar();
    const abriu = navigator.onLine === false ? sem(SEM_REDE) : import("./ruas.js").then((m) => m.abrirRuas(onde.querySelector("#ruas"), { cidade: c, ponto: agora.ponto, mexeu: () => { marcou = true; mostrar(); }, parou: () => conferirCidade() })).then((r) => {
      if (location.hash !== rota || !quadro.isConnected || semMapa) return r.mapa.remove();
      ruas = r;
      quadro.classList.add("pronto");
      diga.textContent = `Arraste o mapa ${deCidade(c.nome)} até o ponto ficar no lugar.`;
      conferirCidade();
    }, () => { if (quadro.isConnected && !semMapa) sem(SEM_REDE); });
    onde.querySelector("#sem-mapa")?.addEventListener("click", () => { sem(""); continuar.focus({ preventScroll: true }); });
    const guardar = () => { if (ruas && marcou) { agora.ponto = ruas.meio(); agora.rua = ruas.rua(); } };
    // Ao sair da tela o mapa fecha, para não gastar a memória do telefone; o ponto fica.
    addEventListener("hashchange", () => { guardar(); ruas?.mapa.remove(); ruas = null; }, { once: true });
    onde.querySelectorAll("[data-zoom]").forEach((b) => { b.onclick = () => { if (!ruas) return; ruas.mapa.zoomTo(ruas.mapa.getZoom() + Number(b.dataset.zoom)); }; });
    const aqui = onde.querySelector("#aqui");
    if (aqui) aqui.onclick = async () => {
      aqui.disabled = true;
      aviso.textContent = "Procurando…";
      const [p] = await Promise.all([posicao(), abriu]);   // o lugar pode chegar antes de o mapa abrir
      aqui.disabled = false;
      if (!ruas) return;
      if (p.lat === undefined) { aviso.textContent = p.negado ? "O telefone não deixou ver onde você está. Arraste o mapa." : p.desligado ? "A localização do telefone está desligada. Arraste o mapa." : "Não deu para achar onde você está. Arraste o mapa."; return; }
      // Com a localização aproximada, o telefone erra por quarteirões ou por quilômetros: o mapa vai até lá, e quem marca o lugar é a pessoa.
      const certo = !(p.erro > 100);
      marcou = certo;
      ruas.ir([p.lng, p.lat], certo ? 17 : 15);
      mostrar();
      conferirCidade();
      aviso.textContent = certo ? "Confira se o ponto ficou no lugar certo." : "O telefone só disse a região. Arraste o mapa até o lugar.";
    };
    continuar.onclick = () => { if (continuar.getAttribute("aria-disabled") === "false") { guardar(); location.hash = `#/apontar/${tipo}/quem`; } };
  });
}

// ---- 3. Quem cuida, e quanto gastou ----
function telaDeQuem(c, tipo, d) {
  const t = TIPOS[tipo], q = quem(c), g = gastoDaArea(tipo, d), [n, frase] = g ? dinheiroDaArea(g, q.da) : [];
  return tela("Quem cuida", "Quem cuida disso", botaoVoltar(`#/apontar/${tipo}/onde`, "Onde é?"), `
      <h1 tabindex="-1">${t.dela ? `${t.dela} ${q.a}` : `${q.A} sabe dizer quem cuida`}</h1>
      ${t.nota && !(c.uf === "DF" && /prefeitura/.test(t.nota)) ? `<p class="texto">${t.nota}</p>` : ""}
      ${agora.daLista ? `<p class="texto">O que a lista do TCU diz dela: ${x(agora.daLista)}.</p>` : ""}
      ${g ? `<div class="gasto-da-area cor-${t.area}"><p class="grande"><span class="num p">${n}</span><span class="ao-lado">${x(frase)}</span></p><span class="cem"><i style="width:${g.n}%"></i></span><p class="nota">${g.v ? `${x(g.v)} em ${g.ano}` : `Em ${g.ano}`}</p>${d.aviso ? `<p class="atencao">${x(d.aviso)}</p>` : ""}</div>` : ""}
      ${t.casos.length ? `<h2>O que aconteceu?</h2><div class="escolher" role="group" aria-label="O que aconteceu?">${t.casos.map(([nome], i) => `<button type="button" data-i="${i}">${nome}</button>`).join("")}</div>` : ""}
      <h2>${LIGADO.vizinhos && agora.ponto ? "O que vai aparecer no mapa" : "O que vai no texto"}</h2>
      <div class="no-texto">${figura(t.icone)}<span><b></b><small>${[agora.ponto ? "o lugar" : "", agora.foto ? "a foto" : ""].filter(Boolean).join(" e ") || "o que você viu"}, sem o seu nome</small></span></div>
      ${LIGADO.vizinhos && agora.ponto ? `<button type="button" class="botao" id="mandar-ponto">Mandar</button><p class="nota">A foto é conferida antes de aparecer para os outros.</p><a class="contorno" id="sem-mandar" href="#/apontar/${tipo}/texto" hidden>Fazer o texto para a ouvidoria</a>` : `<a class="botao" href="#/apontar/${tipo}/texto">Fazer o texto</a>`}`, (onde) => {
    const mandar = onde.querySelector("#mandar-ponto"), meu = agora, rota = location.hash;
    // Mandar demora, e a pessoa pode sair desta tela e voltar: o que está acontecendo fica no problema, e não no botão.
    const mostrarEnvio = () => { const b = document.querySelector("#mandar-ponto"); if (!b || agora !== meu) return; b.disabled = !!meu.mandando; b.textContent = meu.mandando ? "Mandando…" : "Mandar"; document.querySelector("#sem-mandar").hidden = !meu.falhou; };
    if (mandar) mandar.onclick = async () => {
      if (meu.mandando) return;
      Object.assign(meu, { mandando: true, falhou: false });
      mostrarEnvio();
      const id = await (await import("./vizinhos.js")).mandarPonto(c, meu, () => { meu.mandando = false; mostrarEnvio(); return document.querySelector("#mandar-ponto") ?? document.querySelector("#tela h1"); });
      Object.assign(meu, { mandando: false, falhou: !id }, id ? { mandado: id, troca: "", cidade: c, volta: [`#/apontar/anotado/${tipo}`, "Anotado"] } : {});
      mostrarEnvio();
      if (id && agora === meu && location.hash === rota) desviar(`#/apontar/anotado/${tipo}`);
    };
    if (mandar) mostrarEnvio();
    const grupo = onde.querySelector(".escolher"), nome = onde.querySelector(".no-texto b");
    const mostrar = () => { nome.textContent = nomeDoCaso(agora); grupo?.querySelectorAll("button").forEach((b, i) => b.setAttribute("aria-pressed", String(i === agora.caso))); };
    if (grupo) grupo.onclick = (e) => { const b = e.target.closest("button"); if (!b) return; const i = Number(b.dataset.i); agora.caso = agora.caso === i ? -1 : i; mostrar(); };
    mostrar();
  });
}

// ---- 4. O texto pronto ----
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
/** `contato`: o da ouvidoria da cidade (ouvidoria.js), ou null. */
function telaDoTexto(c, tipo, contato) {
  agora.pronto = true;
  const q = quem(c), texto = textoPronto(agora), incompleto = falta(agora), para = contatosDaOuvidoria(contato, { c, q, texto, assunto: `${nomeDoCaso(agora)}, ${c.nome}`, foto: !!agora.foto });
  return tela("O texto pronto", "O texto está pronto", botaoVoltar(...(agora.volta ?? [`#/apontar/${tipo}/quem`, "Quem cuida"])), `
      <h1 tabindex="-1">${incompleto.length ? `Falta você escrever ${incompleto.join(" e ")}` : `O texto para ${x(q.inteiro)} está pronto`}</h1>
      ${incompleto.length ? `<p class="texto">O texto é para ${x(q.inteiro)}. Complete onde está “escreva aqui” na hora de mandar.</p>` : ""}
      <div class="texto-pronto">${texto.split("\n\n").map((p) => `<p>${x(p)}</p>`).join("")}</div>
      <button type="button" class="botao" id="copiar">Copiar o texto</button>
      <button type="button" class="contorno" id="enviar">${agora.foto ? "Enviar com a foto" : "Enviar"}</button>
      <p class="nota" role="status"></p>
      <ul class="perguntas menores">
        ${para.lista}
        <li><div><b>Quanto tempo ela tem?</b><small>30 dias, que podem virar 60. É o artigo 16 da Lei 13.460, de 2017.</small></div></li>
      </ul>${para.nota}
      ${agora.mandado || !(agora.ponto || agora.foto) ? "" : `<p class="nota">${agora.ponto && agora.foto ? "A foto e o ponto marcado ficam" : agora.foto ? "A foto fica" : "O ponto marcado fica"} só no seu telefone até você enviar.${agora.ponto ? " O desenho das ruas vem da internet, e quem o entrega fica sabendo a região que você olhou." : ""}</p>`}`, (onde) => {
    const aviso = onde.querySelector("[role=status]"), bCopiar = onde.querySelector("#copiar"), enviar = onde.querySelector("#enviar");
    bCopiar.onclick = async () => { const foi = await copiar(texto); bCopiar.textContent = foi ? "Copiado" : "Copiar o texto"; aviso.textContent = foi ? (agora.foto ? "O texto está copiado. A foto vai à parte." : "O texto está copiado.") : "Não deu para copiar. Toque e segure no texto para copiar."; };
    enviar.onclick = async () => {
      enviar.disabled = true;
      try { if (await mandarFoto(agora.foto?.arquivo, texto) === false) bCopiar.click(); } catch { abrirCartao("Não deu para enviar", "<p>Copie o texto e mande a foto pela sua galeria.</p>", enviar); } finally { enviar.disabled = false; }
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
  if (!tipo || tipo === "tipo") { if (agora.pronto || agora.mandado || agora.troca || agora.mandando) retomar({}); return pintar(telaDoTipo(), mostrar); }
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
  if (passo === "onde") { comecar(c, tipo); return pintar(telaDoLugar(c, tipo), mostrar); }
  // Quem chega no meio do caminho (o aplicativo fechou e abriu de novo) recomeça: a foto e o lugar não ficaram guardados.
  if (agora.tipo !== tipo || agora.ibge !== c.ibge) return desviar(`#/apontar/${tipo}/onde`);
  const contato = arquivo("ouvidorias", c.ibge);   // já vem vindo enquanto a pessoa lê quem cuida
  if (passo === "texto") {
    const o = await esperar(Promise.race([contato, new Promise((r) => setTimeout(r, 3000, null))]), mostrar);   // internet lenta: o texto não espera por isso
    if (location.hash === rota) pintar(telaDoTexto(c, tipo, o), mostrar);
    return;
  }
  if (agora.mandado) return desviar("#/apontar");   // já foi: o botão de mandar não aparece de novo
  const d = TIPOS[tipo].area ? await esperar(arquivo("", c.ibge), mostrar) : null;
  if (location.hash === rota) pintar(telaDeQuem(c, tipo, d), mostrar);
}
