// As telas que são do próprio aplicativo, porque têm de funcionar sem rede: as boas-vindas, a cidade, os assuntos, os avisos, "Para você" e
// "sem internet". Nada aqui pede conta: o que a pessoa escolhe fica guardado só no aparelho.
// A cidade inteira também é daqui (dinheiro.js e perguntas.js). O estado e o governo federal são o site, aberto pelo aparelho dentro do
// aplicativo (MainActivity.java e Tela.swift).
import "@fontsource-variable/gabarito";
import "./estilo.css";
import CIDADES from "./cidades.json";
import * as avisos from "./avisos.js";
import { ASSUNTOS, BRASILIA, COMUNS, daqui, paraVoce } from "./assuntos.js";
import { caminho, cidade, escolhas, gosta, guardarCidade, guardarEscolhas, guardarGosto, pular, pulou } from "./dados.js";
import * as dinheiro from "./dinheiro.js";
import { bandeira, CIDADEZINHA, desenhoDoAssunto, fundo } from "./desenhos.js";
import { mandar } from "./mandar.js";
import * as perguntas from "./perguntas.js";
import { esquecerNomes, semDados } from "./telas.js";
import { deCidade, escapar as x, procurar, UFS } from "./texto.js";

const tela = document.getElementById("tela");
const SITE = import.meta.env?.VITE_SITE || "https://orcamentobrasileiro.com.br";

const icone = (d, classe = "") => `<svg class="${classe}" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const DIREITA = icone('<path d="M9 5l7 7-7 7"/>', "seta");
const MARCA = `<svg width="34" height="34" viewBox="0 0 132 132" aria-hidden="true"><g transform="translate(4 23)" fill="#009C3B">${[5.16, 30.96, 29.24, 24.08, 17.2, 11.18, 5.16, 0].map((y, i) => `<rect x="${i * 16}" y="${y}" width="12" height="${86 - y}" rx="2.5"/>`).join("")}<polygon points="10,43 62,9 114,43 62,77" fill="#FFDF00"/><circle cx="62" cy="43" r="20" fill="#002776"/></g></svg>`;

/** Troca a tela. O título recebe o foco, para o leitor de tela anunciar onde a pessoa está. */
function mostrar(html, titulo) {
  tela.innerHTML = html;
  document.documentElement.dataset.site = "";   // o endereço desta tela no site, para enviar: só as da cidade têm (telas.js)
  document.title = `${titulo} · Orçamento Brasileiro`;
  scrollTo(0, 0);
  tela.querySelector("h1")?.focus({ preventScroll: true });
}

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
    <h1 class="grande" tabindex="-1">Qual é a sua cidade?</h1>
    <p class="linha">A que você quer acompanhar. Dá para trocar depois.</p>
    <label for="busca">Nome da cidade</label>
    <input id="busca" type="search" autocomplete="off" autocapitalize="words" spellcheck="false" placeholder="Escreva o nome" enterkeyhint="search">
    <ul id="achadas" class="cidades"></ul>
    <p id="nada" class="linha" role="status"></p>
    ${cidade() ? "" : `<button type="button" class="simples" id="sem-cidade">Começar pelo Brasil inteiro</button>`}
  </main>`, "Escolher a cidade");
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
    const c = CIDADES.find((k) => String(k[2]) === b.dataset.ibge), [nome, uf, ibge] = c;
    guardarCidade({ nome, uf, ibge, caminho: caminho(c) });
    esquecerNomes();
    await avisos.cidadeDaBarra(caminho(c));
    if (comeco()) return ir("avisos", true);
    if (!escolhas().passou) return ir("avisos");
    await avisos.renovar(cidade(), escolhas());
    ir("inicio");
  });
}

// --- 3. O que aparece em "Para você", para quem quiser mudar -------------------------------------------------------------------------------------
function telaAssuntos() {
  const c = cidade(), g = gosta(), marcado = g.assuntos.length ? g.assuntos : COMUNS;   // sem escolha ainda, os que já aparecem em "Para você"
  const lugares = [["cidade", c?.nome, "Sua cidade"], ["estado", c && c.uf !== "DF" ? UFS[c.uf] : null, "Seu estado"], ["uniao", "Governo federal", "O país"]].filter(([, nome]) => nome);
  mostrar(`<main class="pagina">
    <h1 tabindex="-1">O que você quer ver?</h1>
    <p class="linha">Escolha quantos quiser. Eles aparecem primeiro quando você abrir o aplicativo.</p>
    <div class="assuntos" role="group" aria-label="Assuntos">${ASSUNTOS.map(([cod, nome]) => `<label><input type="checkbox" name="assunto" value="${cod}"${marcado.includes(cod) ? " checked" : ""}>${desenhoDoAssunto(cod)}<span>${nome}</span></label>`).join("")}</div>
    ${lugares.length > 1 ? `<h2>De quem?</h2>
    <div role="group" aria-label="De quem">${lugares.map(([id, nome, sub]) => `<label class="chave"><span><b>${x(nome)}</b><small>${sub}</small></span><input type="checkbox" role="switch" name="lugar" value="${id}"${g.lugares.includes(id) ? " checked" : ""}></label>`).join("")}</div>` : ""}
    <div class="fim">
      <button type="button" class="botao" id="guardar">Guardar</button>
    </div>
  </main>`, "O que você quer ver");
  const marcados = (nome) => [...tela.querySelectorAll(`input[name="${nome}"]:checked`)].map((i) => i.value);
  document.getElementById("guardar").onclick = () => {
    guardarGosto({ assuntos: marcados("assunto"), lugares: lugares.length > 1 ? marcados("lugar") : g.lugares });
    ir("inicio");
  };
}

// --- 2. Escolher os avisos ---------------------------------------------------------------------------------------
async function telaAvisos(aindaAqui) {
  const c = cidade(), e = escolhas(), ligado = await avisos.ligados();
  if (!aindaAqui()) return;
  const chave = (id, titulo, sub) => `<label class="chave"><span><b>${titulo}</b><small>${sub}</small></span><input type="checkbox" role="switch" id="${id}"${e[id] ? " checked" : ""}></label>`;
  mostrar(`<main class="pagina">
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
    ir("inicio");
  };
  document.getElementById("agora-nao").onclick = async () => {
    guardarEscolhas(ligado ? { ...lidas(), emendas: false, contas: false } : lidas());
    if (ligado) await avisos.configurar(c, { emendas: false, contas: false });
    ir("inicio");
  };
}

// --- 4. Para você: o começo do aplicativo ------------------------------------------------------------------------------
function telaInicio() {
  const c = cidade(), QUEM = { cidade: "Sua cidade", estado: "Seu estado", uniao: "O país" };
  const partes = paraVoce(c, gosta(), UFS), endereco = (onde) => (onde.startsWith("#") ? onde : SITE + onde);
  mostrar(`<main class="pagina">
    <p class="marca-nome">${MARCA}<span>Orçamento Brasileiro</span></p>
    <h1 class="so-leitor" tabindex="-1">Para você</h1>
    ${partes.map((p) => `<section class="lugar">${fundo(p.lugar, c)}
      <a class="nome" href="${endereco(p.endereco)}">${bandeira(p.lugar, c)}<span class="texto"><small>${QUEM[p.lugar]}</small><b${/\S{12}/.test(p.nome) ? ' class="mais"' : ""}>${x(p.nome)}</b></span>${DIREITA}</a>
      <div class="botoes">${p.botoes.map(([nome, onde, cod]) => `<a href="${endereco(onde)}">${desenhoDoAssunto(cod)}<span>${nome}</span></a>`).join("")}</div>
    </section>`).join("")}
    <ul class="mudar">
      <li><a href="#/assuntos">Mudar o que aparece aqui${DIREITA}</a></li>
      <li><a href="#/cidade">${c ? "Trocar de cidade" : "Escolher uma cidade"}${DIREITA}</a></li>
      <li><a href="${SITE}/">Página inicial do site${DIREITA}</a></li>
    </ul>
  </main>`, "Para você");
}

// --- 5. Sem internet -------------------------------------------------------------------------------------------------
function telaSemRede() {
  mostrar(`<main class="pagina">
    <h1 tabindex="-1">Não deu para abrir esta página</h1>
    <p class="linha">Confira a internet e tente de novo.</p>
    <button type="button" class="botao" id="de-novo">Tentar de novo</button>
  </main>`, "Sem internet");
  document.getElementById("de-novo").onclick = () => avisos.abrirSite({ deNovo: true });
}

let vez = 0;
async function navegar() {
  // Uma tela que demora não aparece por cima da que a pessoa abriu depois.
  const minha = ++vez, aindaAqui = () => minha === vez, mostrarSe = (html, titulo) => (aindaAqui() ? mostrar(html, titulo) : false);
  const [, nome, ...resto] = location.hash.split(/[/?]/), c = cidade(), novo = !c && !pulou();
  if (nome === "sem-rede") return telaSemRede();
  if (nome === "cidade") return telaCidade();
  if (novo) return comeco() || nome === "boas-vindas" ? telaBoasVindas() : location.replace("#/boas-vindas?comeco");
  if (nome === "boas-vindas") return telaBoasVindas();
  if (nome === "assuntos") return telaAssuntos();
  if (nome === "avisos" && c) return telaAvisos(aindaAqui);
  if (nome === "inicio") return telaInicio();
  const modulo = ["dinheiro", "outras", "area"].includes(nome) ? dinheiro : ["tudo", "cap", "p", "emendas", "contratos"].includes(nome) ? perguntas : null;
  // Uma tela com defeito diz que não abriu, em vez de deixar a de antes no lugar, como se o toque não tivesse feito nada.
  const quebrou = (e) => { semDados(c, mostrarSe, "Não deu para abrir esta página"); throw e; };
  if (modulo && c) return daqui(c) ? modulo.abrir([nome, ...resto], c, mostrarSe, `${SITE}${c.caminho}/`).catch(quebrou) : location.replace(`${SITE}${c.caminho}/${BRASILIA[resto[0]] ?? ""}`);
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
// No iPhone, um toque que faz algo aparecer vale como "passar por cima", e não como toque. Depois de arrastar por cima das bolinhas do palpite, ele guardava isso e
// perdia o toque seguinte, em qualquer botão. Quando a página escuta todos os toques, a conta recomeça a cada um.
addEventListener("touchstart", () => {}, { passive: true });
addEventListener("tentar", navegar);   // "Tentar de novo" (telas.js)
tela.addEventListener("click", (e) => { const b = e.target.closest("[data-mandar]"); if (b) mandar(tela, cidade(), b); });
// A palavra explicada, na tela ou dentro de uma folha.
addEventListener("click", (e) => { const b = e.target.closest?.(".termo"); if (b) perguntas.explicar(b); });
addEventListener("keydown", (e) => { const b = e.target.closest?.(".termo"); if (b && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); b.click(); } });
navegar();
