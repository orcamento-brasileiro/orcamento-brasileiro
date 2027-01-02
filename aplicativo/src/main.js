// As telas que são do próprio aplicativo, porque têm de funcionar sem rede: as boas-vindas, a cidade, os assuntos, os avisos e "sem internet". O Início,
// o mapa, Participar e os Ajustes têm um arquivo cada. Nada aqui pede conta: o que a pessoa escolhe fica guardado só no aparelho.
// A cidade, o estado e o governo federal inteiros também são daqui (dinheiro.js e perguntas.js). Os políticos, o mapa e as buscas são o site, aberto pelo
// aparelho dentro do aplicativo (MainActivity.java e Tela.swift).
import "@fontsource-variable/gabarito";
import "./estilo.css";
import CIDADES from "./cidades.json";
import * as ajustes from "./ajustes.js";
import * as apontar from "./apontar.js";
import * as avisos from "./avisos.js";
import { ASSUNTOS } from "./assuntos.js";
import * as comparar from "./comparar.js";
import { caminho, cidade, escolhas, gosta, guardarCidade, guardarEscolhas, guardarGosto, pular, pulou } from "./dados.js";
import * as dinheiro from "./dinheiro.js";
import { CIDADEZINHA, desenhoDoAssunto, MARCA } from "./desenhos.js";
import * as guardadas from "./guardadas.js";
import * as inicio from "./inicio.js";
import { LIGADO } from "./ligado.js";
import { lugarDe, oBrasil } from "./lugar.js";
import { mandar } from "./mandar.js";
import * as mapas from "./mapas.js";
import * as participar from "./participar.js";
import * as sugerir from "./sugerir.js";
import * as perguntas from "./perguntas.js";
import { barraDoAlto, botaoVoltar, daVez, desviar, esquecerNomes, ligarVoltar, semDados, veioDe } from "./telas.js";
import { deCidade, escapar as x, procurar, UFS } from "./texto.js";

const tela = document.getElementById("tela");
const SITE = import.meta.env?.VITE_SITE || "https://orcamento.com.br";

const icone = (d, classe = "") => `<svg class="${classe}" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const DIREITA = icone('<path d="M9 5l7 7-7 7"/>', "seta");

/** Troca a tela. O título recebe o foco, para o leitor de tela anunciar onde a pessoa está. */
function mostrar(html, titulo) {
  tela.innerHTML = html;
  avisos.barraDeBaixo(!tela.querySelector(".leitura, .tela-do-mapa, [data-sem-barra]"));   // nas perguntas, no mapa de apontar e na conversa, as ações delas ficam no lugar da barra
  document.documentElement.dataset.site = "";   // o endereço desta tela no site, para enviar: só as da cidade e do estado têm (telas.js)
  document.title = `${titulo} · Orçamento Brasileiro`;
  scrollTo(0, 0);
  tela.querySelector("h1")?.focus({ preventScroll: true });
}

/** A letra maior, escolhida no telefone Android, aumenta o texto sem mudar as medidas da tela: --z diz quanto, e o estilo dá a tela por estreita mais cedo. */
function medirLetra() {
  const r = document.createElement("span");
  r.style.cssText = "position: absolute; visibility: hidden; font: 100px/1 sans-serif";
  r.textContent = "M";
  document.body.append(r);
  document.documentElement.style.setProperty("--z", r.offsetHeight / 100 || 1);
  r.remove();
}
medirLetra();
document.addEventListener("visibilitychange", () => { if (!document.hidden) medirLetra(); });

/** As telas que os Ajustes abrem têm um voltar no alto. Na primeira vez, ou quando se chega nelas por outro caminho, não. */
const voltarAosAjustes = () => (veioDe("#/ajustes") ? barraDoAlto(botaoVoltar("#/ajustes", "Ajustes")) : "");
/** Na primeira vez, as telas vêm uma depois da outra e a barra de baixo fica escondida (MainActivity.java olha o "?comeco"). */
const comeco = () => location.hash.endsWith("?comeco");
const ir = (nome, seguido = false) => { location.hash = `#/${nome}${seguido ? "?comeco" : ""}`; };

// --- 0. Boas-vindas -----------------------------------------------------------------------------------------------
function telaBoasVindas() {
  mostrar(`<main class="pagina">
    <p class="marca-nome">${MARCA}<span>Orçamento Brasileiro</span></p>
    <h1 class="grande" tabindex="-1">Dinheiro público é de todos.</h1>
    <p class="linha maior">A gente mostra para onde ele vai: na sua cidade, no seu estado e no país.</p>
    ${CIDADEZINHA}
    <div class="fim">
      <button type="button" class="botao" id="comecar">Começar</button>
    </div>
  </main>`, "Boas-vindas");
  document.getElementById("comecar").onclick = () => ir("cidade", true);
}

// --- 1. Escolher a cidade ----------------------------------------------------------------------------------------
function telaCidade() {
  mostrar(`<main class="pagina">
    ${voltarAosAjustes()}
    <h1 class="grande" tabindex="-1">Qual é a sua cidade?</h1>
    <p class="linha">A que você quer acompanhar. Dá para trocar depois.</p>
    <label for="busca">Nome da cidade</label>
    <input id="busca" type="search" autocomplete="off" autocapitalize="words" spellcheck="false" placeholder="Escreva o nome" enterkeyhint="search">
    <ul id="achadas" class="cidades"></ul>
    <p id="nada" class="linha" role="status"></p>
    ${cidade() ? "" : `<button type="button" class="simples" id="sem-cidade">Começar pelo Brasil inteiro</button>`}
  </main>`, "Escolher a cidade");
  ligarVoltar(tela);
  const campo = document.getElementById("busca"), lista = document.getElementById("achadas"), nada = document.getElementById("nada");
  const listar = () => {
    const achadas = procurar(CIDADES, campo.value);
    lista.innerHTML = achadas.map(([nome, uf, ibge]) => `<li><button type="button" data-ibge="${ibge}"><span><b>${x(nome)}</b><small>${UFS[uf]}</small></span>${DIREITA}</button></li>`).join("");
    nada.textContent = campo.value.trim() && !achadas.length ? "Não achamos essa cidade. Confira se o nome está escrito certo." : "";
    // O teclado cobre metade da tela: o campo sobe para as cidades achadas aparecerem.
    if (document.activeElement === campo) document.querySelector('label[for="busca"]').scrollIntoView({ block: "start" });
  };
  campo.addEventListener("input", listar);
  document.getElementById("sem-cidade")?.addEventListener("click", () => { pular(); ir("inicio"); });
  lista.addEventListener("click", async (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const c = CIDADES.find((k) => String(k[2]) === b.dataset.ibge), [nome, uf, ibge] = c, doProblema = location.hash.endsWith("?problema");
    guardarCidade({ nome, uf, ibge, caminho: caminho(c) });
    esquecerNomes();
    await avisos.cidadeDaBarra(caminho(c));
    if (comeco()) return ir("avisos", true);
    if (!escolhas().passou) return ir("avisos");
    await avisos.renovar(cidade(), escolhas());
    ir(doProblema ? apontar.emOutraCidade(cidade()) : "inicio");
  });
}

// --- 3. O que vem primeiro no Início -----------------------------------------------------------------------------------
function telaAssuntos() {
  const marcado = gosta().assuntos;
  mostrar(`<main class="pagina">
    ${voltarAosAjustes()}
    <h1 tabindex="-1">O que você quer ver primeiro?</h1>
    <p class="linha">No Início aparecem todos os assuntos. Os que você marcar vêm antes.</p>
    <div class="assuntos" role="group" aria-label="Assuntos">${ASSUNTOS.map(([cod, nome]) => `<label><input type="checkbox" name="assunto" value="${cod}"${marcado.includes(cod) ? " checked" : ""}>${desenhoDoAssunto(cod)}<span>${nome}</span></label>`).join("")}</div>
    <div class="fim">
      <button type="button" class="botao" id="guardar">Guardar</button>
    </div>
  </main>`, "O que você quer ver primeiro");
  ligarVoltar(tela);
  document.getElementById("guardar").onclick = () => { guardarGosto({ ...gosta(), assuntos: [...tela.querySelectorAll('input[name="assunto"]:checked')].map((i) => i.value) }); ir("inicio"); };
}

// --- 2. Escolher os avisos ---------------------------------------------------------------------------------------
async function telaAvisos(aindaAqui) {
  const c = cidade(), e = escolhas(), ligado = await avisos.ligados();
  if (!aindaAqui()) return;
  const chave = (id, titulo, sub) => `<label class="chave"><span><b>${titulo}</b><small>${sub}</small></span><input type="checkbox" role="switch" id="${id}"${e[id] ? " checked" : ""}></label>`;
  const sair = () => (veioDe("#/ajustes") ? desviar("#/ajustes") : ir("inicio"));
  mostrar(`<main class="pagina">
    ${voltarAosAjustes()}
    <h1 tabindex="-1"${/\S{12}/.test(c.nome) ? ' class="comprido"' : ""}>Quer receber avisos ${x(deCidade(c.nome))}?</h1>
    ${chave("emendas", "Chegou emenda", "Dinheiro que deputados e senadores mandam para as cidades")}
    ${c.uf === "DF" ? "" : chave("contas", "Saíram as contas do ano", "Quanto a prefeitura gastou, e com quê")}
    <p class="linha">No máximo um por semana.</p>
    <p id="recado" class="recado" role="status"></p>
    <div class="fim">
      <button type="button" class="botao" id="ligar">${ligado ? "Guardar" : "Ligar os avisos"}</button>
      <button type="button" class="simples" id="agora-nao">${ligado ? "Desligar os avisos" : "Agora não"}</button>
    </div>
  </main>`, "Avisos");
  ligarVoltar(tela);
  const lidas = () => ({ emendas: document.getElementById("emendas").checked, contas: document.getElementById("contas")?.checked ?? false, passou: true });
  document.getElementById("ligar").onclick = async () => {
    const novas = lidas();
    guardarEscolhas(novas);
    if (!(await avisos.pedirPermissao())) {
      document.getElementById("recado").textContent = "O celular não deixou mostrar avisos. Para mudar, abra as configurações do aparelho, em Notificações. Você pode usar o aplicativo assim mesmo.";
      document.getElementById("agora-nao").textContent = "Continuar sem avisos";
      return;
    }
    await avisos.configurar(c, novas);
    sair();
  };
  document.getElementById("agora-nao").onclick = async () => {
    guardarEscolhas(ligado ? { ...lidas(), emendas: false, contas: false } : lidas());
    if (ligado) await avisos.configurar(c, { emendas: false, contas: false });
    sair();
  };
}

// --- 4. Sem internet -------------------------------------------------------------------------------------------------
function telaSemRede() {
  mostrar(`<main class="pagina">
    <h1 tabindex="-1">Não deu para abrir esta página</h1>
    <p class="linha">Confira a internet e tente de novo.</p>
    <button type="button" class="botao" id="de-novo">Tentar de novo</button>
  </main>`, "Sem internet");
  document.getElementById("de-novo").onclick = () => avisos.abrirSite({ deNovo: true });
}

/** A cidade de um código do IBGE, com o endereço dela no site, para abrir outra além da escolhida; ou uma do estado, pela sigla dele. */
const achar = (qual) => { const k = CIDADES.find((o) => o[1] === qual || String(o[2]) === qual); return k && { nome: k[0], uf: k[1], ibge: k[2], caminho: caminho(k) }; };
let vez = 0;
async function navegar() {
  // Uma tela que demora não aparece por cima da que a pessoa abriu depois.
  const minha = ++vez, aindaAqui = () => minha === vez, mostrarSe = (html, titulo) => (aindaAqui() ? mostrar(html, titulo) : false);
  const c = cidade(), novo = !c && !pulou(), [lugar, [nome, ...resto]] = lugarDe(location.hash, c, achar);
  if (nome === "sem-rede") return telaSemRede();
  if (nome === "cidade") return telaCidade();
  if (novo) return comeco() || nome === "boas-vindas" ? telaBoasVindas() : location.replace("#/boas-vindas?comeco");
  if (nome === "boas-vindas") return telaBoasVindas();
  if (nome === "assuntos") return telaAssuntos();
  if (nome === "avisos" && c) return telaAvisos(aindaAqui);
  const modulo = ["dinheiro", "outras", "area"].includes(nome) ? dinheiro : ["cap", "p", "emendas", "contratos"].includes(nome) ? perguntas : null;
  // Uma tela com defeito diz que não abriu, em vez de deixar a de antes no lugar, como se o toque não tivesse feito nada.
  const quebrou = (e) => { semDados(lugar, mostrarSe, "Não deu para abrir esta página"); throw e; };
  if (nome === "perguntar" && LIGADO.conversa) return (await import("./conversa.js")).abrir([nome, ...resto], c, mostrarSe).catch(quebrou);
  if (nome === "ajudante" && LIGADO.ajudante) return (await import("./ajudante.js")).abrir([nome, ...resto], c, mostrarSe).catch(quebrou);
  if (nome === "menu") return desviar("#/inicio");   // o endereço de antes
  if (nome === "tudo" && lugar) return inicio.abrirTudo(lugar, c, mostrarSe)?.catch(quebrou);
  const solta = { inicio, guardadas, comparar, mapa: mapas, participar, sugerir, apontar, ajustes }[nome];
  if (solta) return solta.abrir([nome, ...resto], c, mostrarSe).catch(quebrou);
  if (modulo && lugar) return modulo.abrir([nome, ...resto], lugar, mostrarSe, `${SITE}${lugar.caminho}/`, c).catch(quebrou);
  // A abertura: a cidade e o endereço dos dados podem ter mudado com uma versão nova do aplicativo.
  if (c) {
    const achada = CIDADES.find((k) => String(k[2]) === String(c.ibge));
    if (achada) {
      guardarCidade({ ...c, caminho: caminho(achada) });
      await avisos.cidadeDaBarra(caminho(achada));
    }
    await avisos.renovar(c, escolhas());
  }
  const porAviso = await avisos.abertoPorAviso();
  if (!aindaAqui()) return;
  if (porAviso) avisos.abrirSite();
  else location.replace("#/inicio");
}
addEventListener("hashchange", navegar);
if (LIGADO.ajudante) avisos.ajudante();   // o botão "Conversar", no centro da barra
if (avisos.comConversar) document.documentElement.dataset.conversar = "";
const medir = import.meta.env?.VITE_MEDIR && new URLSearchParams(location.search).get("medir")?.split(",");   // só na cópia de medir, e só quando o computador abre o aplicativo com "-medir"
if (medir) import("../teste/ajudante/aparelho.js").then(async (m) => m.medir((await (medir[0] === "reservada" ? import("../teste/ajudante/reservada.jsonl?raw") : import("../teste/ajudante/ajuste.jsonl?raw"))).default.trim().split("\n").map(JSON.parse), Number(medir[1]), Number(medir[2])));
// No iPhone, um toque que faz algo aparecer vale como "passar por cima", e não como toque. Depois de arrastar por cima das bolinhas do palpite, ele guardava isso e
// perdia o toque seguinte, em qualquer botão. Quando a página escuta todos os toques, a conta recomeça a cada um.
addEventListener("touchstart", () => {}, { passive: true });
addEventListener("tentar", navegar);   // "Tentar de novo" (telas.js)
tela.addEventListener("click", (e) => { const b = e.target.closest("[data-mandar]"); if (b) mandar(tela, { ...(lugarDe(location.hash, cidade(), achar)[0] ?? oBrasil), ...daVez()?.assina }, b); });
// Tocar numa ligação para a própria tela, ou de novo no botão de baixo em que já se está (MainActivity.java e Tela.swift): a busca se esvazia e a tela volta ao começo.
const aoComeco = () => { const campo = tela.querySelector(".busca"); if (campo?.value) { campo.value = ""; campo.oninput?.(); } (tela.querySelector(".quadro.vez") ?? document.documentElement).scrollTop = 0; };
addEventListener("alto", aoComeco);
tela.addEventListener("click", (e) => { if (!e.defaultPrevented && e.target.closest('a[href^="#"]')?.getAttribute("href") === location.hash) { e.preventDefault(); aoComeco(); } });
// A palavra explicada, na tela ou dentro de uma folha.
addEventListener("click", (e) => { const b = e.target.closest?.(".termo"); if (b) perguntas.explicar(b); });
addEventListener("keydown", (e) => { const b = e.target.closest?.(".termo"); if (b && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); b.click(); } });
navegar();
