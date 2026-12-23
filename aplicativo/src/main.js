// As telas do aplicativo. Rascunho aprovado em 23/12/2026: escolher a cidade, escolher os avisos, o que chegou, uma emenda, a prefeitura.
import "@fontsource-variable/inter";
import "@fontsource-variable/source-serif-4";
import "./estilo.css";
import { Share } from "@capacitor/share";
import CIDADES from "./cidades.json";
import * as avisos from "./avisos.js";
import { SITE, buscar, cidade, escolhas, guardarCidade, guardarEscolhas } from "./dados.js";
import { curto, escapar as x, maiuscula, nomeMes, pagamentos, paraQue, procurar, quemRecebeu, reais } from "./texto.js";

const tela = document.getElementById("tela");
const UFS = { AC: "Acre", AL: "Alagoas", AM: "Amazonas", AP: "Amapá", BA: "Bahia", CE: "Ceará", DF: "Distrito Federal", ES: "Espírito Santo", GO: "Goiás", MA: "Maranhão", MG: "Minas Gerais", MS: "Mato Grosso do Sul", MT: "Mato Grosso", PA: "Pará", PB: "Paraíba", PE: "Pernambuco", PI: "Piauí", PR: "Paraná", RJ: "Rio de Janeiro", RN: "Rio Grande do Norte", RO: "Rondônia", RR: "Roraima", RS: "Rio Grande do Sul", SC: "Santa Catarina", SE: "Sergipe", SP: "São Paulo", TO: "Tocantins" };

const icone = (d, classe = "") => `<svg class="${classe}" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const DIREITA = icone('<path d="M9 5l7 7-7 7"/>', "seta");
const ESQUERDA = icone('<path d="M15 5l-7 7 7 7"/>');
const BAIXO = icone('<path d="M5 9l7 7 7-7"/>');
const SINO = icone('<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z"/><path d="M10 21h4"/>');
const MARCA = `<svg width="34" height="34" viewBox="0 0 132 132" aria-hidden="true"><g transform="translate(4 23)" fill="#009C3B">${[5.16, 30.96, 29.24, 24.08, 17.2, 11.18, 5.16, 0].map((y, i) => `<rect x="${i * 16}" y="${y}" width="12" height="${86 - y}" rx="2.5"/>`).join("")}<polygon points="10,43 62,9 114,43 62,77" fill="#FFDF00"/><circle cx="62" cy="43" r="20" fill="#002776"/></g></svg>`;

const altura = {};     // até onde cada tela tinha descido: ao voltar de uma emenda, a lista está onde a pessoa deixou
let voltando = false, anterior = "";
let atual = null;   // {doc, baixado, velho} da cidade escolhida

/** Troca a tela. O título recebe o foco, para o leitor de tela anunciar onde a pessoa está. */
function mostrar(html, titulo) {
  tela.innerHTML = html;
  document.title = titulo ? `${titulo} · Orçamento Brasileiro` : "Orçamento Brasileiro";
  scrollTo(0, voltando ? (altura[location.hash] ?? 0) : 0);
  tela.querySelector("h1")?.focus({ preventScroll: true });
}

// --- 1. Escolher a cidade ----------------------------------------------------------------------------------------
function telaCidade() {
  mostrar(`<main class="pagina">
    <p class="marca-nome">${MARCA}<span>Orçamento Brasileiro</span></p>
    <h1 class="grande" tabindex="-1">Qual é a sua cidade?</h1>
    <p class="linha">A gente avisa quando chegar dinheiro de emenda nela.</p>
    <label for="busca">Nome da cidade</label>
    <input id="busca" type="search" autocomplete="off" autocapitalize="words" spellcheck="false" placeholder="Escreva o nome" enterkeyhint="search">
    <ul id="achadas" class="cidades"></ul>
    <p id="nada" class="linha" role="status"></p>
    <p class="mote">Dinheiro público é de todos. A gente mostra para onde ele vai.</p>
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
  lista.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const [nome, uf, ibge] = CIDADES.find((c) => String(c[2]) === b.dataset.ibge);
    guardarCidade({ nome, uf, ibge });
    atual = null;
    ir(escolhas().passou ? "#/chegou" : "#/avisos");
    if (escolhas().passou) avisos.renovar(cidade(), escolhas());
  });
}

// --- 2. Escolher os avisos ---------------------------------------------------------------------------------------
async function telaAvisos() {
  const c = cidade(), e = escolhas(), ligado = await avisos.ligados();
  const chave = (id, titulo, sub) => `<label class="chave"><span><b>${titulo}</b><small>${sub}</small></span><input type="checkbox" role="switch" id="${id}"${e[id] ? " checked" : ""}></label>`;
  mostrar(`<main class="pagina">
    <a class="voltar" href="${e.passou ? "#/chegou" : "#/cidade"}">${ESQUERDA}${e.passou ? "O que chegou" : "Trocar de cidade"}</a>
    <h1 tabindex="-1">O que você quer saber de ${x(c.nome)}?</h1>
    ${chave("emendas", "Chegou emenda", "Dinheiro que deputados e senadores mandam para as cidades")}
    ${c.uf === "DF" ? "" : chave("contas", "Saíram as contas do ano", "Quanto a prefeitura gastou, e com quê")}
    <p class="linha"><b>No máximo um aviso por semana.</b> Sem novidade, sem aviso. Não pedimos nome, <span class="junto">e-mail</span> nem telefone.</p>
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
    ir("#/chegou");
  };
  document.getElementById("agora-nao").onclick = async () => {
    guardarEscolhas(ligado ? { ...lidas(), emendas: false, contas: false } : lidas());
    if (ligado) await avisos.configurar(c, { emendas: false, contas: false });
    ir("#/chegou");
  };
}

// --- As partes comuns das telas com dados ------------------------------------------------------------------------
const topo = (c) => `<header class="topo"><a href="#/cidade" aria-label="${x(c.nome)}, trocar de cidade"><span>${x(c.nome)}</span>${BAIXO}</a><a class="sino" href="#/avisos" aria-label="Escolher os avisos">${SINO}</a></header>`;
const abas = (qual, doc) => (doc && !doc.prefeitura ? "" : `<nav class="abas" aria-label="Partes do aplicativo">${[["chegou", "O que chegou"], ["prefeitura", "A prefeitura"]].map(([id, t]) => `<a href="#/${id}"${id === qual ? ' aria-current="page"' : ""}>${t}</a>`).join("")}</nav>`);
const rosto = (l) => (l.foto ? `<img class="rosto" src="${x(l.foto)}" alt="" loading="lazy">` : `<span class="rosto" aria-hidden="true">${x(l.autor.replace(/^(Bancada|Comissão) (d[aeo]s? )?/i, "").charAt(0).toUpperCase())}</span>`);
const dia = (iso) => { const [a, m, d] = iso.split("-"); return `${Number(d)}/${m}/${a}`; };
const semRede = () => (atual?.velho ? `<p class="recado" role="status">Não deu para atualizar agora. Estes dados são de ${dia(atual.baixado)}.</p>` : "");

/** Os dados da cidade, uma vez por abertura; null quando não há nem rede nem cópia (e a tela já mostra o porquê). */
async function dados(aba) {
  const c = cidade();
  if (atual && !atual.velho && String(atual.doc.ibge) === String(c.ibge)) return atual.doc;
  const rota = location.hash;
  mostrar(`${topo(c)}<main class="pagina com-topo"><p class="linha" role="status">Buscando os dados de ${x(c.nome)}…</p></main>${abas(aba)}`);
  try {
    atual = await buscar(c.ibge);
  } catch {
    if (location.hash !== rota) return null;
    mostrar(`${topo(c)}<main class="pagina com-topo"><h1 tabindex="-1">Não deu para buscar os dados</h1><p class="linha">Confira a internet e tente de novo.</p><button type="button" class="botao" id="de-novo">Tentar de novo</button></main>${abas(aba)}`);
    document.getElementById("de-novo").onclick = navegar;
    return null;
  }
  if (!atual.velho) avisos.visto(atual.doc);
  return location.hash === rota ? atual.doc : null;
}

// --- 3. O que chegou ---------------------------------------------------------------------------------------------
async function telaChegou() {
  const doc = await dados("chegou");
  if (!doc) return;
  const [m] = doc.meses;
  const linha = (l, mes, i) => `<li><a href="#/emenda/${mes}/${i}">${rosto(l)}<span class="texto"><b>${reais(l.v)}</b><span class="para">${x(paraQue(l))}</span><small>${x(l.autor)}, para ${x(quemRecebeu(l, doc.uf))}</small></span>${DIREITA}</a></li>`;
  const bloco = (k) => {
    const resto = k.resto ? `<p class="resto">${k.linhas.length ? "E mais " : ""}${pagamentos(k.resto.n)}${k.linhas.length ? (k.resto.n === 1 ? ", de " : ", que somam ") : ": "}${reais(k.resto.v)}.</p>` : "";
    return `<section><div class="mes"><h2>${maiuscula(nomeMes(k.mes, doc.ano))}</h2><span>${curto(k.v)}</span></div><ul class="linhas">${k.linhas.map((l, i) => linha(l, k.mes, i)).join("")}</ul>${resto}</section>`;
  };
  mostrar(`${topo(doc)}<main class="pagina com-topo">${semRede()}
    ${m ? `<h1 tabindex="-1">Chegaram <mark>${curto(m.v)}</mark> em ${nomeMes(m.mes, doc.ano)}</h1>
    <p class="linha">${m.n === 1 ? "É uma emenda" : "São emendas"}: dinheiro do governo federal que deputados e senadores escolhem para onde vai.</p>`
    : `<h1 tabindex="-1">Nenhuma emenda chegou nos últimos 12 meses</h1><p class="linha">Emenda é dinheiro do governo federal que deputados e senadores escolhem para onde vai.</p>`}
    ${doc.meses.map(bloco).join("")}
    ${doc.totalAno > 0 ? `<p class="total">Em ${doc.ano}, já chegaram <b>${curto(doc.totalAno)}</b> de emendas em ${x(doc.nome)}.</p>` : ""}
    <p class="fonte">Fonte: Portal da Transparência. O governo informa o mês do pagamento, não o dia.</p>
  </main>${abas("chegou", doc)}`, "O que chegou");
}

// --- 4. Uma emenda -----------------------------------------------------------------------------------------------
async function telaEmenda(mes, i) {
  const doc = await dados("chegou");
  if (!doc) return;
  const l = doc.meses.find((k) => k.mes === mes)?.linhas[Number(i)];
  if (!l) return ir("#/chegou");
  const quem = quemRecebeu(l, doc.uf), publico = l.grupo === "Prefeitura" || l.grupo === "Governo estadual";
  const varios = l.pedido === "varios";
  const curtoPara = l.para && l.para.length <= 60 ? `${l.para.charAt(0).toLowerCase()}${l.para.slice(1)}` : "";
  mostrar(`<main class="pagina">
    <a class="voltar" href="#/chegou">${ESQUERDA}O que chegou</a>
    <h1 tabindex="-1"><mark>${reais(l.v)}</mark> para ${x(curtoPara || quem)}</h1>
    <dl>
      <dt>Quem mandou</dt><dd class="pessoa">${rosto(l)}<span><b>${x(l.autor)}</b>${l.cargo ? `<small>${x(l.cargo)}</small>` : ""}</span></dd>
      <dt>Quem recebeu</dt><dd><b>${x(maiuscula(publico ? quem.replace(/^a prefeitura$/, `prefeitura de ${doc.nome}`).replace(/^o governo/, "governo") : quem))}</b><small>${publico && !/^munic/i.test(l.quem) ? `Na conta: ${x(l.quem)}. ` : ""}${maiuscula(nomeMes(l.mes ?? mes, 0))}${l.n > 1 ? `, em ${l.n} pagamentos` : ""}</small></dd>
      <dt>Para quê</dt><dd>${varios ? `<b>Vários usos planejados</b><small>O governo não diz qual deles este pagamento cobre.</small>`
        : l.pedido ? `<b>${x(l.pedido)}</b><small>É o que está escrito no pedido.</small>`
        : `<b>${l.area ? `Área de ${x(l.area.toLowerCase())}` : "Não informado"}</b><small>O governo não publica o texto do pedido.</small>`}</dd>
    </dl>
    <section class="aviso"><h2>Já foi usado?</h2><p>Aqui ainda não dá para saber. O dinheiro chegou na conta. Quem tem de mostrar o gasto é ${publico ? x(quem) : "quem recebeu"}.</p></section>
    <button type="button" class="botao" id="mandar">Mandar para alguém</button>
    <a class="simples" href="${SITE}/emendas/buscar/?emenda=${encodeURIComponent(l.e)}" target="_blank" rel="noopener">Ver a emenda inteira no site</a>
    <a class="simples" href="https://portaldatransparencia.gov.br/emendas/detalhe?codigoEmenda=${encodeURIComponent(l.e)}&ano=${x(l.e.slice(0, 4))}" target="_blank" rel="noopener">Conferir no Portal da Transparência</a>
    <p class="fonte meio">Emenda número ${x(l.e)}</p>
  </main>`, "Uma emenda");
  document.getElementById("mandar").onclick = () => Share.share({
    text: `Chegaram ${reais(l.v)} em ${doc.nome} para ${curtoPara || quem}. Quem mandou: ${l.autor}.`,
    url: `${SITE}${doc.caminho}/#emendas`,
    dialogTitle: "Mandar para alguém",
  }).catch(() => { /* a pessoa fechou sem mandar */ });
}

// --- 5. A prefeitura ---------------------------------------------------------------------------------------------
async function telaPrefeitura() {
  const doc = await dados("prefeitura");
  if (!doc) return;
  const p = doc.prefeitura;
  if (!p) return ir("#/chegou");
  const maior = Math.max(...p.areas.map((a) => a[2]), 1);
  mostrar(`${topo(doc)}<main class="pagina com-topo">${semRede()}
    <h1 tabindex="-1">De cada <mark>R$&nbsp;100</mark> que a prefeitura gasta</h1>
    <p class="linha">Em ${p.ano}, foram ${reais(p.porMes)} por mês para cada morador de ${x(doc.nome)}.</p>
    <ul class="areas">${p.areas.map(([nome, sub, v]) => `<li><span class="nome"><b>${x(nome)}</b><b>${v ? `R$&nbsp;${v}` : "menos de R$&nbsp;1"}</b></span><span class="barra" aria-hidden="true"><i style="width:${(v / maior) * 100}%"></i></span>${sub ? `<small>${x(sub)}</small>` : ""}</li>`).join("")}</ul>
    <a class="botao" href="${SITE}${doc.caminho}/" target="_blank" rel="noopener">Ver tudo no site</a>
    <p class="fonte">Fonte: contas da prefeitura declaradas ao Tesouro Nacional, ${p.ano}.</p>
  </main>${abas("prefeitura", doc)}`, "A prefeitura");
}

// --- Caminho entre as telas ----------------------------------------------------------------------------------------
function ir(rota) {
  if (location.hash === rota) navegar();
  else location.hash = rota;
}
function navegar() {
  if (!location.hash) history.replaceState(null, "", "#/chegou");
  altura[anterior] = scrollY;
  voltando = anterior.startsWith("#/emenda") && location.hash === "#/chegou";
  anterior = location.hash;
  const [, nome, ...resto] = location.hash.split("/");
  if (!cidade() || nome === "cidade") return telaCidade();
  if (nome === "avisos") return telaAvisos();
  if (nome === "emenda") return telaEmenda(...resto);
  if (nome === "prefeitura") return telaPrefeitura();
  return telaChegou();
}
addEventListener("hashchange", navegar);

/** O botão "voltar" do aparelho (MainActivity.java). Devolve false na primeira tela, para o aplicativo ir para trás. */
window.voltar = () => {
  const nome = location.hash.split("/")[1] || "chegou";
  if (!cidade() || nome === "chegou") return false;
  ir(nome === "avisos" && !escolhas().passou ? "#/cidade" : "#/chegou");
  return true;
};
/** Um toque no aviso: abre a tela dele com os dados de agora. */
function abrirAviso(rota) {
  if (!rota || !cidade()) return;
  atual = null;
  ir(rota);
}
avisos.aoAbrir(abrirAviso);
// De volta ao aplicativo depois de horas: os dados podem ter mudado.
let saiu = 0;
document.addEventListener("visibilitychange", () => {
  if (document.hidden) saiu = Date.now();
  else if (saiu && Date.now() - saiu > 3 * 3600e3 && cidade()) { atual = null; navegar(); }
});
if (cidade() && !escolhas().passou) location.replace("#/avisos");
if (cidade() && escolhas().passou) avisos.renovar(cidade(), escolhas());   // uma versão nova pode ter mudado o endereço dos dados
navegar();
