// "Entrar no dinheiro": a tela é uma pilha de R$ 100, cada faixa com a altura do que vale. Tocar numa faixa entra nela, e ela se divide de novo, sem
// trocar de conta. Depois vêm as mesmas perguntas em toda área, uma resposta por tela. As frases e os números vêm prontos de scripts/areas.mjs.
import { arquivo } from "./dados.js";
import { bandeira, desenhoDaArea, desenhoDoLugar } from "./desenhos.js";
import { barra } from "./pecas.js";
import { corpoDaPergunta, ligarPergunta } from "./perguntas.js";
import { botaoVoltar, colunas, desviar, esperar, milhar, pintar, proxima, reais, semDados, SETA } from "./telas.js";
import { aCidade, buscador, emCidade, escapar as x, moeda, paraBusca } from "./texto.js";

const TAMANHO = (n) => (n >= 24 ? "g" : n >= 14 ? "m" : "p");
const partes = (lista) => `<ul class="partes">${lista.map((p, i) => `<li class="${TAMANHO(p.n)} tom${Math.min(i, 3)}" style="flex-grow:${p.n}"><span>${x(p.nome)}</span><b>${reais(p.n)}</b></li>`).join("")}</ul>`;
const deCem = (a) => (a.texto ? `<span class="menos">menos de</span> ${reais(1)}` : reais(a.n));
/** A área por onde a pessoa entrou, para a faixa certa crescer e encolher. */
let entrou = "";
const faixa = (a, vai) => `<a class="faixa area-${a.cod} ${TAMANHO(a.n)}${/\S{14}/.test(a.nome) ? " comprido" : ""}${a.id === vai ? " vai" : ""}" style="flex-grow:${Math.max(a.n, 1)}" href="#/${a.id === "outras" ? "outras" : `area/${a.id}`}">
      ${desenhoDaArea(a.cod)}<span class="nome">${x(a.nome)}${a.sub && (a.n >= 14 || a.id === "outras") ? `<small>${x(a.sub)}</small>` : ""}</span><b>${deCem(a)}</b></a>`;

function telaPilha(d, c) {
  const vai = !entrou || d.areas.some((a) => a.id === entrou) ? entrou : "outras";
  const minusculo = (n) => (/^Câmara/.test(n) ? n : n.charAt(0).toLowerCase() + n.slice(1)), [a, b, ...mais] = (d.outras ?? []).map((o) => minusculo(o.nome));
  const nomes = b ? (mais.length ? `${a}, ${b} e mais ${mais.length}` : `${a} e ${b}`) : a;
  return { nome: c.nome, titulo: c.nome, html: `<main class="cheia">
    <div class="topo-pilha">
      <p class="de-quem">${bandeira("cidade", c)}<b>${x(c.nome)}</b></p>
      <h1 tabindex="-1">De cada ${reais(100)} que a prefeitura gastou em ${d.ano}</h1>
      ${d.aviso ? `<p class="atencao">${x(d.aviso)}</p>` : ""}
    </div>
    <div class="pilha">${d.areas.map((a) => faixa(a.id === "outras" ? { ...a, sub: nomes } : a, vai)).join("")}</div>
    <a class="tudo" href="#/tudo">Tudo sobre ${x(aCidade(c.nome))}${SETA}</a>
  </main>` };
}

function telaOutras(d, c) {
  const soma = d.areas.find((a) => a.id === "outras").n;
  return { nome: "Outras áreas", titulo: `Outras áreas ${emCidade(c.nome)}`, html: `<main class="cheia assunto">
    <div class="topo-assunto area-outras">${botaoVoltar("#/dinheiro", c.nome)}
      <div class="titulo">${desenhoDaArea("outras")}<h1 tabindex="-1">Outras áreas</h1><b><small>de ${reais(100)}</small>${reais(soma)}</b></div>
    </div>
    <div class="outras">${d.outras.map((a) => faixa({ ...a, n: Math.min(a.n, 13), sub: "" }, entrou)).join("")}</div>
  </main>` };
}

function telaArea(d, c, id) {
  const a = d.abertas[id], miuda = a.partes.length > 0 && a.partes[0].n === undefined, valor = a.partes.map((p) => p.p);
  return { nome: a.nome, titulo: `${a.nome} ${emCidade(c.nome)}`, html: `<main class="cheia assunto cor-${a.cod}">
    <div class="topo-assunto">${botaoVoltar(d.outras?.some((o) => o.id === id) ? "#/outras" : "#/dinheiro", d.outras?.some((o) => o.id === id) ? "Outras áreas" : c.nome)}
      <div class="titulo">${desenhoDaArea(a.cod)}<h1 tabindex="-1"${/\S{10}/.test(a.nome) ? ' class="comprido"' : ""}>${x(a.nome)}</h1><b><small>${a.texto ? "" : `de ${reais(100)}`}</small>${deCem(a)}</b></div>
      <p class="no-ano">${x(a.v)} em ${d.ano}</p>
    </div>
    ${d.aviso ? `<p class="atencao">${x(d.aviso)}</p>` : ""}
    ${miuda ? `<ul class="partes-miudas">${a.partes.map((p, i) => `<li><p><span>${x(p.nome)}</span><b>${x(p.v)}</b></p><i style="width:${Math.max(1, (100 * valor[i]) / Math.max(...valor))}%"></i></li>`).join("")}</ul>` : a.partes.length > 1 ? partes(a.partes) : ""}
    <ul class="perguntas">${a.perguntas.map((q) => `<li><a href="#/area/${id}/${q.id}"><span><b>${x(q.p)}</b><small>${x(q.curta)}</small></span>${SETA}</a></li>`).join("")}</ul>
    ${a.cap ? `<a class="tudo" href="#/cap/${a.cap}">${TODOS(a)}${SETA}</a>` : ""}
  </main>` };
}
/** O capítulo é da área ("Todos os números da saúde") ou de um assunto maior, que a inclui. */
const DO_CAPITULO = { servidores: "Mais sobre servidores e eleitos", ruas: "Mais sobre a cidade: casas, ruas, água", trabalho: "Mais sobre trabalho e empresas", "cuida-bem": "Mais sobre as contas da prefeitura", "nao-e-da-prefeitura": "O que não é da prefeitura" };
const TODOS = (a) => (["10", "12"].includes(a.cod) ? `Todos os números ${x(a.de)}` : DO_CAPITULO[a.cap] ?? "Mais números");

// ---- As respostas ----
const RESPOSTAS = {
  muito(m, c, d) {
    const maior = Math.max(m.aqui, m.par ?? 0), vale = [0.05, 0.1, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000].find((v) => maior / v <= 24) ?? 5000, n = (v) => (v > 0 ? Math.max(1, Math.round(v / vale)) : 0), topo = n(maior);
    const monte = (nome, v, cheia) => `<div><div class="moedas${cheia ? " cheias" : ""}" style="height:${(100 * n(v)) / topo}%;max-height:${n(v) * 16}px">${"<i></i>".repeat(n(v))}</div><p>${x(nome)}<b>${reais(milhar(v))}</b></p></div>`;
    return `<h1 tabindex="-1">${x(m.frase)}</h1>
      <div class="montes">${monte(/\S{12}/.test(c.nome) ? "Aqui" : c.nome, m.aqui, true)}${m.par ? monte("Parecidas", m.par, false) : ""}</div>
      <p class="nota">Cada moeda vale ${vale < 1 ? `${Math.round(100 * vale)} centavos` : reais(milhar(vale))}. ${x(m.nota)}</p>${d.aviso ? `<p class="atencao">${x(d.aviso)}</p>` : ""}`;
  },
  resultado(r) {
    return `<h1 tabindex="-1" id="frase" aria-live="polite">${x(r.sinais[0].frase)}</h1>
      <div class="sinais" role="group" aria-label="Escolha o sinal">${r.sinais.map((s, i) => `<button type="button" data-sinal="${i}">${x(s.nome)}</button>`).join("")}</div>
      <div class="desenhado" id="desenhado"></div>
      <div class="junto"><p id="outras"></p><span class="selo" id="selo"></span></div>
      <p class="nota" id="aviso"></p>`;
  },
  quem(q, c, d) {
    return `<h1 tabindex="-1">${x(q.frase)}</h1>
      ${d.aviso ? `<p class="atencao">${x(d.aviso)}</p>` : ""}
      ${partes(q.partes)}
      ${q.lista ? `<h2>${x(q.lista.titulo)}</h2>
      <ul class="lista">${q.lista.itens.map((i) => `<li><p><span>${x(i.nome)}</span><b>${moeda(i.v)}</b></p></li>`).join("")}</ul>${q.lista.nota ? `<p class="nota">${x(q.lista.nota)}</p>` : ""}` : ""}`;
  },
  onde(o, c, d, id) {
    return `<h1 tabindex="-1">${x(o.frase)}</h1>
      <ul class="lugares">${o.tipos.map((t) => `<li>${desenhoDoLugar(t.tipo)}<b>${milhar(t.n)}</b><span>${x(t.nome)}</span></li>`).join("")}</ul>
      ${o.outros ? `<p class="nota">${x(o.outros)}</p>` : ""}
      <a class="procurar" href="#/area/${id}/lugares">Procurar no meu bairro${SETA}</a>`;
  },
  mudou(m) {
    return `<h1 tabindex="-1">${x(m.frase)}</h1>
      ${colunas(m.anos.map(([ano, v, t, s]) => [ano, t, v, s]), `A parte ${m.de} de cada R$ 100, ano a ano`)}
      <p class="nota">É a parte ${x(m.de)} em cada ${reais(100)} daquele ano. O gasto total também muda de um ano para o outro. ${x(m.nota)}</p>`;
  },
};

/** Bolinhas, as primeiras pintadas; ou as duas barras, para o que não é "de cada 100". */
function desenharSinal(s) {
  if (s.de <= 0 || s.v > s.de) {
    const maior = s.de < 0 ? -s.de : Math.max(s.v, s.par ?? 0);
    const linha = (nome, v, texto, classe) => `<div class="barra"><p>${nome}<b>${x(texto)}</b></p>${barra((100 * v) / maior, null, classe, s.de >= 0)}</div>`;
    return `<div class="barras${s.de < 0 ? " regua" : ""}">${linha("Aqui", s.v, s.t[0], "cheia-barra")}${s.par !== null ? linha("Parecidas", s.par, s.t[1]) : ""}</div>`;
  }
  const colunas = s.de === 1000 ? 40 : Math.min(10, s.de), linhas = Math.ceil(s.de / colunas), passo = 10, raio = s.de === 1000 ? 3.6 : 3.9, pintadas = Math.round(s.v);
  const bolas = (de, ate) => Array.from({ length: ate - de }, (_, k) => { const i = de + k; return `<circle cx="${(i % colunas) * passo + 5}" cy="${Math.floor(i / colunas) * passo + 5}" r="${raio}"/>`; }).join("");
  return `<svg class="bolas${s.de === 1000 ? " mil" : ""}" viewBox="0 0 ${colunas * passo} ${linhas * passo}" aria-hidden="true"><g class="pintada">${bolas(0, pintadas)}</g><g class="vazia">${bolas(pintadas, s.de)}</g></svg>`;
}
function ligarSinais(tela, r) {
  const botoes = [...tela.querySelectorAll("[data-sinal]")];
  const mostrar = (i) => {
    const s = r.sinais[i];
    botoes.forEach((b, k) => b.setAttribute("aria-pressed", k === i));
    if (tela.querySelector("#frase").textContent !== s.frase) tela.querySelector("#frase").textContent = s.frase;
    tela.querySelector("#desenhado").innerHTML = desenharSinal(s);
    tela.querySelector("#outras").textContent = s.nota;
    tela.querySelector("#aviso").textContent = s.nome === "Bebês" || r.sinais.every((k) => k.nome !== "Bebês") ? r.aviso : "";
    const selo = tela.querySelector("#selo");
    selo.textContent = s.lado ?? "";
    selo.hidden = !s.lado;
    tela.querySelector(".resposta").dataset.lado = s.lado ?? "";
  };
  botoes.forEach((b, i) => { b.onclick = () => mostrar(i); });
  mostrar(0);
}

async function telaPergunta(d, c, area, id) {
  const a = d.abertas[area], lista = a.perguntas, i = lista.findIndex((q) => q.id === id), q = lista[i], depois = lista[i + 1], volta = `#/area/${area}`;
  const daPagina = q.tipo === "pagina" ? await corpoDaPergunta(c, id) : null;
  if (q.tipo === "pagina" && !daPagina) return null;
  return { nome: q.p, titulo: `${q.p} ${a.nome} ${emCidade(c.nome)}`, html: `<main class="cheia assunto resposta cor-${a.cod}">
    <div class="topo-assunto fino">${botaoVoltar(volta, a.nome)}<span class="passos" role="img" aria-label="Pergunta ${i + 1} de ${lista.length}">${lista.map((_, k) => `<i${k === i ? ' class="aqui"' : ""}></i>`).join("")}</span></div>
    <div class="miolo">${daPagina ? "" : `<p class="pergunta">${x(q.p)}</p>`}${daPagina ?? RESPOSTAS[q.tipo](q, c, d, area)}</div>
    ${proxima(depois && { tela: `${volta}/${depois.id}`, nome: depois.prox }, a.fala, volta)}
  </main>`, ligar: q.tipo === "resultado" ? (tela) => ligarSinais(tela, q) : daPagina ? (tela) => ligarPergunta(tela, c, id) : undefined };
}

function telaLugares(d, c, area) {
  const q = d.abertas[area].perguntas.find((p) => p.id === "onde");
  return { nome: "Procurar", titulo: `${q.p} ${c.nome}`, html: `<main class="cheia assunto cor-${d.abertas[area].cod}">
    <div class="topo-assunto fino">${botaoVoltar(`#/area/${area}/onde`, q.p)}</div>
    <div class="miolo">
      <h1 tabindex="-1">Qual é o seu bairro?</h1>
      <input class="busca" type="search" autocomplete="off" autocapitalize="words" spellcheck="false" placeholder="${x(q.busca)}" aria-label="${x(q.busca)}" enterkeyhint="search">
      <ul class="lista-lugares"></ul>
      <p class="nota" role="status"></p>
    </div>
  </main>`, ligar: (tela) => ligarBusca(tela, q.lista) };
}
const VISTOS = 40;
function ligarBusca(tela, lista) {
  const campo = tela.querySelector(".busca"), certos = lista.map((l) => [paraBusca(`${l[2]} ${l[0]}`), l]).sort((a, b) => a[1][2].localeCompare(b[1][2], "pt-BR"));
  const listar = () => {
    const tem = buscador(campo.value), achados = tem ? certos.filter(([t]) => tem(t)) : certos;
    tela.querySelector(".lista-lugares").innerHTML = achados.slice(0, VISTOS).map(([, [nome, tipo, bairro]]) => `<li><b>${x(nome)}</b><small>${x([tipo, bairro].filter(Boolean).join(" · "))}</small></li>`).join("");
    tela.querySelector(".nota").textContent = !achados.length ? "Não achamos esse nome. Tente só o começo, ou o bairro vizinho." : achados.length > VISTOS ? `E mais ${milhar(achados.length - VISTOS)}. Escreva o bairro para achar o seu.` : "";
  };
  campo.oninput = listar;
  listar();
}

/** Os assuntos de "Para você" que não têm faixa nesta cidade abrem no capítulo. */
const SEM_FAIXA = { ruas: "ruas", saude: "saude", educacao: "educacao" };
/** Abre a pilha (dinheiro), as outras áreas (outras), uma área (area/saude) ou uma pergunta dela (area/saude/quem). */
export async function abrir([nome, area, id], c, mostrar, site) {
  const aqui = location.hash, pilha = arquivo("", c.ibge), outros = arquivo("tudo", c.ibge), d = await esperar(pilha, mostrar);   // os dois juntos: com a rede parada, a espera é uma só
  if (location.hash !== aqui) return;   // a pessoa já foi para outra tela
  if (!d) {
    const tudo = await esperar(outros, mostrar);
    if (location.hash !== aqui) return;
    // A cidade que não entregou as contas tem os outros números; sem internet, a tela diz isso.
    return tudo?.sempilha ? desviar(nome === "area" && SEM_FAIXA[area] ? `#/cap/${SEM_FAIXA[area]}` : "#/tudo") : semDados(c, mostrar);
  }
  if (nome === "outras" && !d.outras) return desviar("#/dinheiro");
  const a = nome === "area" ? d.abertas[area] : null;
  if (nome === "area" && !a) return desviar(SEM_FAIXA[area] ? `#/cap/${SEM_FAIXA[area]}` : "#/dinheiro");
  if (id && !a.perguntas.some((q) => q.id === (id === "lugares" ? "onde" : id))) return desviar(`#/area/${area}`);
  const t = nome === "dinheiro" ? telaPilha(d, c) : nome === "outras" ? telaOutras(d, c) : !id ? telaArea(d, c, area) : id === "lugares" ? telaLugares(d, c, area) : await esperar(telaPergunta(d, c, area, id), mostrar);
  if (location.hash !== aqui) return;
  if (!t) return semDados(c, mostrar);
  if (nome !== "dinheiro") {
    entrou = area ?? "outras";
    document.querySelectorAll(".faixa").forEach((f) => f.classList.toggle("vai", f.getAttribute("href") === (area ? `#/area/${area}` : "#/outras")));
  }
  pintar({ ...t, site: `${site}${area ? `#${a.cap ?? "para-onde"}` : ""}` }, mostrar);
}
