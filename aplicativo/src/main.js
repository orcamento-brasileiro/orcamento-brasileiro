// As telas que são do próprio aplicativo, porque têm de funcionar sem rede: as boas-vindas, a cidade, os assuntos, os avisos, "Para você" e
// "sem internet". Nada aqui pede conta: o que a pessoa escolhe fica guardado só no aparelho.
// Todo o resto é o site, aberto pelo Android dentro do aplicativo (MainActivity.java).
import "@fontsource-variable/inter";
import "@fontsource-variable/source-serif-4";
import "./estilo.css";
import CIDADES from "./cidades.json";
import * as avisos from "./avisos.js";
import { ASSUNTOS, paraVoce } from "./assuntos.js";
import { caminho, cidade, escolhas, gosta, guardarCidade, guardarEscolhas, guardarGosto, pular, pulou } from "./dados.js";
import { escapar as x, procurar } from "./texto.js";

const tela = document.getElementById("tela");
const SITE = import.meta.env?.VITE_SITE || "https://orcamentobrasileiro.com.br";
const UFS = { AC: "Acre", AL: "Alagoas", AM: "Amazonas", AP: "Amapá", BA: "Bahia", CE: "Ceará", DF: "Distrito Federal", ES: "Espírito Santo", GO: "Goiás", MA: "Maranhão", MG: "Minas Gerais", MS: "Mato Grosso do Sul", MT: "Mato Grosso", PA: "Pará", PB: "Paraíba", PE: "Pernambuco", PI: "Piauí", PR: "Paraná", RJ: "Rio de Janeiro", RN: "Rio Grande do Norte", RO: "Rondônia", RR: "Roraima", RS: "Rio Grande do Sul", SC: "Santa Catarina", SE: "Sergipe", SP: "São Paulo", TO: "Tocantins" };

const icone = (d, classe = "") => `<svg class="${classe}" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const DIREITA = icone('<path d="M9 5l7 7-7 7"/>', "seta");
const MARCA = `<svg width="34" height="34" viewBox="0 0 132 132" aria-hidden="true"><g transform="translate(4 23)" fill="#009C3B">${[5.16, 30.96, 29.24, 24.08, 17.2, 11.18, 5.16, 0].map((y, i) => `<rect x="${i * 16}" y="${y}" width="12" height="${86 - y}" rx="2.5"/>`).join("")}<polygon points="10,43 62,9 114,43 62,77" fill="#FFDF00"/><circle cx="62" cy="43" r="20" fill="#002776"/></g></svg>`;

/** Troca a tela. O título recebe o foco, para o leitor de tela anunciar onde a pessoa está. */
function mostrar(html, titulo) {
  tela.innerHTML = html;
  document.title = `${titulo} · Orçamento Brasileiro`;
  scrollTo(0, 0);
  tela.querySelector("h1")?.focus({ preventScroll: true });
}

/** Na primeira vez, as telas vêm uma depois da outra e a barra de baixo fica escondida (MainActivity.java olha o "?comeco"). */
const comeco = () => location.hash.endsWith("?comeco");
const ir = (nome, seguido = false) => { location.hash = `#/${nome}${seguido ? "?comeco" : ""}`; };
const passo = (n) => (comeco() ? `<p class="passo"><span class="passos" aria-hidden="true">${[1, 2, 3].map((k) => `<i${k <= n ? ' class="ja"' : ""}></i>`).join("")}</span>${n} de 3</p>` : "");

// --- 0. Boas-vindas -----------------------------------------------------------------------------------------------
function telaBoasVindas() {
  mostrar(`<main class="pagina">
    <p class="marca-nome">${MARCA}<span>Orçamento Brasileiro</span></p>
    <h1 class="grande" tabindex="-1">Dinheiro público é de todos.</h1>
    <p class="linha maior">A gente mostra para onde ele vai: na sua cidade, no seu estado e no país.</p>
    <div class="fim">
      <p class="linha">São três perguntas rápidas, para mostrar o que interessa a você.</p>
      <p class="linha"><b>Sem conta e sem senha.</b> O que você escolher fica guardado só neste celular.</p>
      <button type="button" class="botao" id="comecar">Começar</button>
    </div>
  </main>`, "Boas-vindas");
  document.getElementById("comecar").onclick = () => ir("cidade", true);
}

// --- 1. Escolher a cidade ----------------------------------------------------------------------------------------
function telaCidade() {
  mostrar(`<main class="pagina">
    ${passo(1)}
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
  document.getElementById("sem-cidade")?.addEventListener("click", () => { pular(); ir(comeco() ? "assuntos" : "inicio", comeco()); });
  lista.addEventListener("click", async (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const c = CIDADES.find((k) => String(k[2]) === b.dataset.ibge), [nome, uf, ibge] = c;
    guardarCidade({ nome, uf, ibge, caminho: caminho(c) });
    await avisos.cidadeDaBarra(caminho(c));
    if (comeco()) return ir("assuntos", true);
    if (!escolhas().passou) return ir("avisos");
    await avisos.renovar(cidade(), escolhas());
    ir("inicio");
  });
}

// --- 2. O que a pessoa quer ver -------------------------------------------------------------------------------------
function telaAssuntos() {
  const c = cidade(), g = gosta();
  const lugares = [["cidade", c?.nome, "Sua cidade"], ["estado", c && c.uf !== "DF" ? UFS[c.uf] : null, "Seu estado"], ["uniao", "Governo federal", "O país"]].filter(([, nome]) => nome);
  mostrar(`<main class="pagina">
    ${passo(2)}
    <h1 tabindex="-1">O que você quer ver?</h1>
    <p class="linha">Escolha quantos quiser. Eles aparecem primeiro quando você abrir o aplicativo.</p>
    <div class="assuntos" role="group" aria-label="Assuntos">${ASSUNTOS.map(([cod, nome]) => `<label><input type="checkbox" name="assunto" value="${cod}"${g.assuntos.includes(cod) ? " checked" : ""}><span>${nome}</span></label>`).join("")}</div>
    ${lugares.length > 1 ? `<h2>De quem?</h2>
    <div role="group" aria-label="De quem">${lugares.map(([id, nome, sub]) => `<label class="chave"><span><b>${x(nome)}</b><small>${sub}</small></span><input type="checkbox" role="switch" name="lugar" value="${id}"${g.lugares.includes(id) ? " checked" : ""}></label>`).join("")}</div>` : ""}
    <div class="fim">
      <button type="button" class="botao" id="guardar">${comeco() ? "Continuar" : "Guardar"}</button>
    </div>
  </main>`, "O que você quer ver");
  const marcados = (nome) => [...tela.querySelectorAll(`input[name="${nome}"]:checked`)].map((i) => i.value);
  document.getElementById("guardar").onclick = () => {
    guardarGosto({ assuntos: marcados("assunto"), lugares: lugares.length > 1 ? marcados("lugar") : g.lugares });
    if (comeco() && c) ir("avisos", true);
    else ir("inicio");
  };
}

// --- 3. Escolher os avisos ---------------------------------------------------------------------------------------
async function telaAvisos() {
  const c = cidade(), e = escolhas(), ligado = await avisos.ligados();
  const chave = (id, titulo, sub) => `<label class="chave"><span><b>${titulo}</b><small>${sub}</small></span><input type="checkbox" role="switch" id="${id}"${e[id] ? " checked" : ""}></label>`;
  mostrar(`<main class="pagina">
    ${passo(3)}
    <h1 tabindex="-1">Quer um aviso quando algo mudar em ${x(c.nome)}?</h1>
    ${chave("emendas", "Chegou emenda", "Dinheiro que deputados e senadores mandam para as cidades")}
    ${c.uf === "DF" ? "" : chave("contas", "Saíram as contas do ano", "Quanto a prefeitura gastou, e com quê")}
    <p class="linha"><b>No máximo um aviso por semana.</b> Sem novidade, sem aviso. Não pedimos nome, <span class="junto">e-mail</span> nem telefone.</p>
    <p class="linha">Avisos do estado e do governo federal ainda não existem. Quando existirem, você escolhe aqui.</p>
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
  const partes = paraVoce(c, gosta(), UFS);
  mostrar(`<main class="pagina">
    <p class="marca-nome">${MARCA}<span>Orçamento Brasileiro</span></p>
    <h1 class="so-leitor" tabindex="-1">Para você</h1>
    ${partes.map((p) => `<section class="lugar">
      <a class="nome" href="${SITE}${p.endereco}"><span><small>${QUEM[p.lugar]}</small><b>${x(p.nome)}</b></span>${DIREITA}</a>
      <div class="botoes">${p.botoes.map(([nome, onde]) => `<a href="${SITE}${onde}">${nome}</a>`).join("")}</div>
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

async function navegar() {
  const nome = location.hash.split(/[/?]/)[1], c = cidade(), novo = !c && !pulou();
  if (nome === "sem-rede") return telaSemRede();
  if (nome === "cidade") return telaCidade();
  if (novo) return comeco() || nome === "boas-vindas" ? telaBoasVindas() : location.replace("#/boas-vindas?comeco");
  if (nome === "boas-vindas") return telaBoasVindas();
  if (nome === "assuntos") return telaAssuntos();
  if (nome === "avisos" && c) return telaAvisos();
  if (nome === "inicio") return telaInicio();
  // A abertura: a cidade e o endereço dos dados podem ter mudado com uma versão nova do aplicativo.
  if (c) {
    const achada = CIDADES.find((k) => String(k[2]) === String(c.ibge));
    if (achada) {
      guardarCidade({ ...c, caminho: caminho(achada) });
      await avisos.cidadeDaBarra(caminho(achada));
    }
    await avisos.renovar(c, escolhas());
  }
  if (await avisos.abertoPorAviso()) avisos.abrirSite();
  else location.replace("#/inicio");
}
addEventListener("hashchange", navegar);
navegar();
