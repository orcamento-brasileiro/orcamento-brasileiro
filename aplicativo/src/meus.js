// O que a pessoa apontou: a lista com a situação de cada ponto, tirar do mapa e por que a foto não entrou. DESLIGADO junto com o mapa dos vizinhos (vizinhos.js, onde está o
// que o servidor recebe e devolve). A lista vem do servidor pelo código sorteado do aparelho; a foto, a rua e o nome da obra ficam só aqui. Quem apaga o aplicativo perde a lista.
// Endereços: #/apontar/meus, #/apontar/meu/<ponto>, #/apontar/tirar/<ponto> e #/apontar/motivo/<ponto>.
import { quem, retomar, tela } from "./apontar.js";
import { apontei, codigo, guardarApontei } from "./dados.js";
import { nomeDoCaso } from "./problemas.js";
import { botaoVoltar, desviar, esperar, milhar, pintar, semDados, SETA } from "./telas.js";
import { escapar as x } from "./texto.js";
import { ESTADO, esquecerPontos, frase, haDias, inteiros, ligarEstado, mandarEstado, pedir, SEM_REDE, viram } from "./vizinhos.js";

/** As situações que o servidor diz, e a tela que cada uma abre. Sem tela: não há mais nada para fazer. */
const SITUACOES = {
  mapa: { fala: (p) => `no mapa, ${viram(p.viram)}`, abre: "meu" },
  esperando: { fala: (p) => `esperando a conferência${p.comFoto === false ? "" : " da foto"}`, abre: "meu" },
  recusada: { fala: () => "a foto não entrou no mapa", abre: "motivo" },
  tirada: { fala: () => "saiu do mapa", abre: "motivo" },
  denovo: { fala: () => "vai ser conferido de novo", abre: "meu" },   // as regras prometem: dá para tirar a qualquer hora
  consertado: { fala: () => "3 pessoas disseram que consertaram" },
  parado: { fala: () => "saiu do mapa: 6 meses sem ninguém confirmar" },
};
/** Uma frase por motivo, sempre escrita aqui: nunca um texto livre de quem confere. */
const OUTRA_FOTO = "O combinado é mostrar o problema, sem rosto, nome nem placa. Outra foto do mesmo lugar resolve.", SO_O_PROBLEMA = "O combinado é mostrar só o problema que você viu.";
const MOTIVOS = {
  placa: ["Ela mostra a placa de um carro", OUTRA_FOTO], rosto: ["Ela mostra o rosto de uma pessoa", OUTRA_FOTO], crianca: ["Ela mostra uma criança ou um adolescente", OUTRA_FOTO],
  casa: ["Ela mostra a casa de alguém por dentro", OUTRA_FOTO], escura: ["Não dá para ver o problema", "Outra foto do mesmo lugar resolve."],
  lugar: ["Ela é de outro lugar", SO_O_PROBLEMA], ofensa: ["Ela ofende alguém", SO_O_PROBLEMA], propaganda: ["Ela faz propaganda", SO_O_PROBLEMA], outro: ["Ela não segue as regras", SO_O_PROBLEMA],
};
export const motivoDe = (m) => (Object.hasOwn(MOTIVOS, m) ? MOTIVOS[m] : MOTIVOS.outro);

// ---- A foto, no aparelho ----
// Fica num lugar só dela: o dos arquivos da cidade se apaga quando eles mudam de forma.
const banco = () => new Promise((certo, erro) => { const p = indexedDB.open("fotos", 1); p.onupgradeneeded = () => p.result.createObjectStore("f"); p.onsuccess = () => certo(p.result); p.onerror = p.onblocked = () => erro(p.error); });
async function naGaveta(modo, fazer) {
  try { const b = await banco(), p = fazer(b.transaction("f", modo).objectStore("f")); return await new Promise((certo, erro) => { p.onsuccess = () => certo(p.result); p.onerror = () => erro(p.error); }); } catch { return null; }   // sem banco: a tela aparece sem a foto
}
/** Guarda a foto (um arquivo JPEG) ou, com null, apaga. */
export const guardarFoto = async (id, arquivo) => { const dado = arquivo ? await arquivo.arrayBuffer() : null; return naGaveta("readwrite", (f) => (dado ? f.put(dado, id) : f.delete(id))); };
const fotoDe = async (id) => { const dado = await naGaveta("readonly", (f) => f.get(id)); return dado ? new Blob([dado], { type: "image/jpeg" }) : null; };

// ---- A lista ----
export const deMim = (id) => apontei().some((p) => p.id === id);
/** O que o servidor diz de cada ponto, junto com o que só o aparelho sabe. O que ele não conhece mais sai daqui também. */
export function juntar(deles, daqui) {
  const meu = new Map(daqui.map((p) => [p.id, p]));
  return inteiros(deles).filter((p) => Object.hasOwn(SITUACOES, p.situacao)).map(({ id, tipo, caso, lng, lat, ibge, dia, viram: n, situacao, motivo, conferido }) => ({ ...meu.get(id), id, tipo, caso: Number.isInteger(caso) ? caso : -1, lng, lat, ibge, dia, viram: n, situacao, motivo, conferido: conferido === true }));
}
export async function meusPontos() {
  const c = codigo(), antes = apontei();
  if (!c) return [];
  const { pontos } = await pedir("/meus", { codigo: c });
  if (!Array.isArray(pontos)) throw new Error("resposta");
  // A foto e a rua só existem aqui: some o que o servidor não tem mais, e não o que veio de um jeito que esta versão do aplicativo não entende.
  const la = new Set(pontos.map((p) => p?.id)), lidos = juntar(pontos, antes), sei = new Set(lidos.map((p) => p.id)), agora = [...lidos, ...antes.filter((p) => la.has(p.id) && !sei.has(p.id))];
  guardarApontei(agora);
  for (const p of antes) if (!la.has(p.id)) guardarFoto(p.id, null);
  return agora;
}
/** A frase pequena da linha "O que você apontou": o que precisa de atenção ou, sem nada assim, quantos são. */
export function chamada(meus) {
  const falta = (s) => meus.filter((p) => p.situacao === s && !p.conferido).length, fotos = falta("recusada"), pontos = falta("tirada");
  if (fotos) return fotos === 1 ? "uma foto não entrou no mapa" : `${milhar(fotos)} fotos não entraram no mapa`;
  if (pontos) return pontos === 1 ? "um ponto saiu do mapa" : `${milhar(pontos)} pontos saíram do mapa`;
  return meus.length === 1 ? "1 problema" : `${milhar(meus.length)} problemas`;
}
let recado = null;   // o que acabou de acontecer: aparece uma vez, no alto da lista
function telaDosMeus(meus) {
  const r = recado;
  recado = null;
  return tela("O que você apontou", "O que você apontou", botaoVoltar("#/apontar", "Mapa"), `
      <h1 tabindex="-1">O que você apontou</h1>
      ${r ? `<div class="recado" role="status"><b>${r[0]}</b><span>${r[1]}</span></div>` : ""}
      ${meus.length ? `<ul class="perguntas menores">${meus.map((p) => { const s = SITUACOES[p.situacao] ?? SITUACOES.esperando, dentro = `<b>${x(nomeDoCaso(p))}</b><small>${s.fala(p)}</small>`; return `<li>${s.abre ? `<a href="#/apontar/${s.abre}/${p.id}"><span>${dentro}</span>${SETA}</a>` : `<div>${dentro}</div>`}</li>`; }).join("")}</ul>
      <p class="nota">Esta lista aparece só no seu telefone.</p>` : `<p class="texto">Não há nada seu no mapa agora.</p>`}`);
}

// ---- Um ponto seu ----
/** A cidade do ponto pode não ser a escolhida agora. */
const naMao = (p, c, mais) => retomar({ ibge: (p.cidade ?? c).ibge, tipo: p.tipo, caso: p.caso, obra: p.obra ?? "", daLista: p.daLista ?? "", rua: p.rua ?? "", ponto: [p.lng, p.lat], cidade: p.cidade ?? c, ...mais });
/** O endereço da foto só vale enquanto a tela está aberta. */
function comFoto(foto, alt) {
  if (!foto) return "";
  const url = URL.createObjectURL(foto);
  addEventListener("hashchange", () => URL.revokeObjectURL(url), { once: true });
  return `<div class="foto"><img src="${url}" alt="${alt}"></div>`;
}
async function tirarDoMapa(p, aviso) {
  try { await pedir(`/pontos/${p.id}/tirar`, { codigo: codigo() }); } catch { aviso.textContent = SEM_REDE; return false; }
  guardarApontei(apontei().filter((k) => k.id !== p.id));
  guardarFoto(p.id, null);
  esquecerPontos();
  recado = p.situacao !== "esperando" ? ["O ponto saiu do mapa", "A foto é apagada em até 30 dias."] : p.comFoto === false ? ["O ponto não vai mais para o mapa", "Ele é apagado em até 30 dias."] : ["A foto não vai mais para o mapa", "Ela é apagada em até 30 dias."];
  desviar("#/apontar/meus");
  return true;
}
function telaDoMeu(p, c, foto) {
  const nome = nomeDoCaso(p), deNovo = p.situacao === "denovo", espera = deNovo || p.situacao === "esperando", q = quem(p.cidade ?? c);
  return tela(nome, nome, botaoVoltar("#/apontar/meus", "O que você apontou"), `
      <h1 tabindex="-1">${x(nome)}</h1>
      <p class="texto">${deNovo ? `Você apontou ${haDias(p.dia)}. O ponto vai ser conferido de novo.` : espera ? `Você mandou ${haDias(p.dia)}. ${p.comFoto === false ? "O ponto aparece para os outros depois de conferido." : "A foto aparece para os outros depois de conferida."}` : `Você apontou ${haDias(p.dia)}. ${frase(viram(p.viram))}`}</p>
      ${espera ? "" : `${comFoto(foto, "A foto que você mandou")}${ESTADO(p.id, "Como está lá?")}`}
      <ul class="perguntas menores inteiras"><li><a href="#/apontar/${p.tipo}/texto" id="do-texto"><span><b>Já mandou para a ouvidoria?</b><small>Lá, ${q.para} é ${q.para === "o governo" ? "obrigado" : "obrigada"} a responder. O texto está pronto.</small></span>${SETA}</a></li>${espera ? "" : `<li><div><b>Quando sai do mapa?</b><small>Quando 3 pessoas disserem que já consertaram, ou quando você tirar.</small></div></li>`}</ul>
      ${espera ? `<button type="button" class="contorno" id="desistir">${deNovo ? "Tirar do mapa" : "Desistir de mandar"}</button><p class="nota" role="status"></p>` : `<a class="contorno" href="#/apontar/tirar/${p.id}">Tirar do mapa</a>`}`, (onde) => {
    if (!espera) ligarEstado(onde, p.id);
    onde.querySelector("#do-texto").onclick = () => naMao(p, c, { mandado: p.id, volta: [`#/apontar/meu/${p.id}`, nome], foto: foto && { arquivo: foto, url: URL.createObjectURL(foto) } });
    const desistir = onde.querySelector("#desistir");
    if (desistir) desistir.onclick = async () => { desistir.disabled = true; if (!await tirarDoMapa(p, onde.querySelector(".contorno + .nota"))) desistir.disabled = false; };
  });
}
function telaDeTirar(p) {
  const volta = `#/apontar/meu/${p.id}`, n = p.viram;
  return tela("Tirar do mapa", "Tirar este ponto do mapa?", botaoVoltar(volta, nomeDoCaso(p)), `
      <h1 tabindex="-1">Tirar este ponto do mapa?</h1>
      <p class="texto"><b>Ele some para todo mundo${p.comFoto === false ? "" : ", junto com a foto"}${n ? `${p.comFoto === false ? ", junto com" : " e com"} o que ${n === 1 ? "1 vizinho disse" : `${milhar(n)} vizinhos disseram`}` : ""}.</b></p>
      <p class="texto">Se já consertaram, diga isso em vez de tirar. Assim, os vizinhos ficam sabendo.</p>
      <button type="button" class="botao" id="tirar">Tirar do mapa</button>
      <button type="button" class="contorno" id="consertaram">Já consertaram</button>
      <button type="button" class="contorno" id="deixar">Deixar como está</button>
      <p class="nota" role="status"></p>`, (onde) => {
    const bs = [...onde.querySelectorAll(".miolo button")], aviso = onde.querySelector("[role=status]"), travar = (sim) => bs.forEach((b) => { b.disabled = sim; });
    onde.querySelector("#deixar").onclick = () => desviar(volta);
    onde.querySelector("#tirar").onclick = async () => { travar(true); if (!await tirarDoMapa(p, aviso)) travar(false); };
    onde.querySelector("#consertaram").onclick = async () => { travar(true); if (await mandarEstado(p.id, "consertou")) desviar(volta); else { aviso.textContent = SEM_REDE; travar(false); } };
  });
}
function telaDoMotivo(p, c, foto) {
  const [por, comoFica] = motivoDe(p.motivo), saiu = p.situacao === "tirada";
  return tela("A sua foto", "Por que a foto não está no mapa", botaoVoltar("#/apontar/meus", "O que você apontou"), `
      <h1 tabindex="-1">${saiu ? "O seu ponto saiu do mapa" : "A sua foto não entrou no mapa"}</h1>
      ${comFoto(foto, "A foto que você mandou")}
      <h2>${por}</h2>
      <p class="texto">${comoFica}</p>
      <a class="botao" href="#/apontar/${p.tipo}/onde" id="outra">Mandar outra foto</a>
      ${p.conferido ? `<p class="nota">Já conferimos esta foto de novo.</p>` : `<button type="button" class="contorno" id="nao-concordo">Não concordo</button><p class="nota" role="status">Se você não concorda, a foto é conferida de novo e a resposta aparece na sua lista.</p>`}`, (onde) => {
    onde.querySelector("#outra").onclick = () => naMao(p, c, { troca: p.id });
    const nao = onde.querySelector("#nao-concordo");
    if (nao) nao.onclick = async () => {
      nao.disabled = true;
      try { await pedir(`/pontos/${p.id}/conferir`, { codigo: codigo() }); recado = ["Vamos conferir de novo", "A resposta aparece aqui."]; desviar("#/apontar/meus"); } catch { onde.querySelector("[role=status]").textContent = SEM_REDE; nao.disabled = false; }
    };
  });
}

export async function abrirMeus([parte, qual], c, mostrar) {
  const rota = location.hash;
  let meus;
  try { meus = await esperar(meusPontos(), mostrar); } catch { if (location.hash === rota) semDados({}, mostrar, "Não deu para abrir o que você apontou"); return; }
  if (location.hash !== rota) return;
  if (parte === "meus") return pintar(telaDosMeus(meus), mostrar);
  // A situação pode ter mudado desde que a lista foi desenhada: cada tela só abre para a situação dela.
  const p = meus.find((k) => k.id === qual), cabe = p && (parte === "tirar" ? p.situacao === "mapa" : SITUACOES[p.situacao].abre === parte);
  if (!cabe) return desviar("#/apontar/meus");
  if (parte === "tirar") return pintar(telaDeTirar(p), mostrar);
  const foto = await fotoDe(p.id);
  if (location.hash === rota) pintar(parte === "meu" ? telaDoMeu(p, c, foto) : telaDoMotivo(p, c, foto), mostrar);
}
