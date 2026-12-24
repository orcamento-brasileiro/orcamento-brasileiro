// "Todos os números": as mesmas perguntas da página da cidade no site, uma por tela, feitas aqui dentro. Também a busca em todas elas, as listas
// inteiras, as emendas e os contratos um por um. Os textos e os números vêm de scripts/dados.mjs; o desenho de cada pedaço está em pecas.js.
import { arquivo } from "./dados.js";
import { cartaoDoRepasse, desenhar, linhaDaLista, medidas } from "./pecas.js";
import { botaoVoltar, desviar, esperar, FORA, ligarColunas, milhar, pintar, proxima, semDados, SETA } from "./telas.js";
import { aCidade, buscador, curta, escapar as x, moeda, paraBusca, primeiraFrase, rico, semMarcas, simples, visivel } from "./texto.js";

const COR = { saude: "10", educacao: "12", ruas: "15", emendas: "emendas", servidores: "04", compras: "compras", "cuida-bem": "28", "nao-e-da-prefeitura": "06", trabalho: "08", "nota-da-cidade": "17", "de-onde": "26" };
/** O capítulo sem pergunta (a prefeitura não declarou quanto recebeu) só tem o aviso, e nem o nome vem. */
const nomeDo = (d, cap) => cap.n || (d.perguntas[cap.q[0]]?.p ?? "Sobrou ou faltou dinheiro?");
const capituloDa = (d, id) => d.capitulos.find((k) => k.q.includes(id));
/** A pergunta que abre o capítulo tem o nome dele: na lista, ela é o resumo. */
const nomeNaLista = (d, cap, id) => (!cap.n && id === cap.q[0] ? "Em resumo" : d.perguntas[id].p);
const tudoDa = (c) => arquivo("tudo", c.ibge);
const comPerguntas = (d) => d.capitulos.filter((k) => k.q.length);
const temTela = (d) => (rota) => { const [, tipo, id] = rota.split("/"); return tipo === "p" ? !!d.perguntas[id] : tipo === "emendas" ? d.n[id || "emendas"] > 0 : tipo === "contratos" && d.n.contratos > 0; };
/** As listas que são outra tela, na pergunta e no assunto a que pertencem. */
const LISTAS = { emendas: ["#/emendas", (n) => `Ver as ${milhar(n)} emendas, uma por uma`, "Ver a emenda"], contratos: ["#/contratos", (n) => `Ver os ${milhar(n)} contratos, um por um`, "Ver o contrato"] };
const linkDaLista = (d, id, classe) => (LISTAS[id] && d.n[id] ? `<a class="${classe}" href="${LISTAS[id][0]}">${d.n[id] === 1 ? LISTAS[id][2] : LISTAS[id][1](d.n[id])}${SETA}</a>` : "");

// ---- Uma pergunta ----
/** A resposta curta vira o título da tela; a comprida fica embaixo da pergunta, em letra maior. */
function resposta(p, blocos, respostas, tem) {
  const solta = !respostas.length && ["p", "portal"].includes(blocos[0]?.t), r = solta ? [blocos[0].x] : respostas, de = solta && blocos[0].t === "p" ? 1 : 0;   // sem resposta escrita, vale a primeira frase
  const frase = r.length ? primeiraFrase(r[0]) : "", nome = simples(semMarcas(frase)) === simples(p);
  if (!frase || nome || semMarcas(frase).length > 120) return { topo: `<h1 tabindex="-1">${x(p)}</h1>${r.map((t) => `<p class="texto maior">${rico(t, tem)}</p>`).join("")}`, de };
  const resto = [r[0].slice(frase.length).trim(), ...r.slice(1)].filter(Boolean);
  return { topo: `<p class="pergunta">${x(p)}</p><h1 tabindex="-1"${semMarcas(frase).length > 70 ? ' class="longa"' : ""}>${rico(frase, tem)}</h1>${resto.map((t) => `<p class="texto">${rico(t, tem)}</p>`).join("")}`, de };
}
const listaDe = (l) => (l.length > 1 ? `<ul class="pontos">${l.map((t) => `<li>${t}</li>`).join("")}</ul>` : `<p>${l[0]}</p>`);
function corpo(d, q, ano) {
  const tem = temTela(d), { topo, de } = resposta(q.p, q.b, q.r, tem), r = (t) => rico(t, tem);
  return `${q.anos ? `<label class="ano">Ano <select id="ano">${q.anos.map((a) => `<option${a === ano ? " selected" : ""}>${a}</option>`).join("")}</select></label>` : ""}<div id="corpo">${topo}${desenhar(q.b, tem, `#/p/${q.id}`, de)}</div>
    ${linkDaLista(d, q.id, "procurar")}
    <div id="metodo">${q.m || q.f || q.nd ? `<details class="metodo"><summary>De onde vem este número</summary>${(q.m ?? []).map((t) => `<p>${r(t)}</p>`).join("")}${q.nd ? `<h2>O que este número não diz</h2>${listaDe(q.nd.map(r))}` : ""}${q.f ? `<p class="fonte">${r(q.f)}</p>` : ""}</details>` : ""}</div>`;
}
/** O miolo de uma pergunta do site, para ela aparecer também dentro de uma área (dinheiro.js); null se a cidade não tem. */
export async function corpoDaPergunta(c, id) {
  const d = await tudoDa(c);
  return d?.perguntas[id] ? corpo(d, d.perguntas[id], d.ano) : null;
}
export function ligarPergunta(tela, c, id) {
  ligarTermos(tela);
  const ano = tela.querySelector("#ano"), onde = tela.querySelector("#corpo");
  if (ano) ano.onchange = async () => {
    const pedido = ano.value, relogio = setTimeout(() => { if (ano.value === pedido) onde.innerHTML = `<p class="texto" role="status">Abrindo…</p>`; }, 300);
    const d = await tudoDa(c), q = d.perguntas[id], anos = Number(pedido) === d.ano ? null : await arquivo("anos", c.ibge);
    clearTimeout(relogio);
    if (!onde.isConnected || ano.value !== pedido) return;   // a pessoa já saiu daqui, ou já escolheu outro ano
    const do_ = Number(pedido) === d.ano ? q : anos?.[pedido]?.[id];
    if (!do_) { onde.innerHTML = `<h1 tabindex="-1">${x(q.p)}</h1><p class="texto">${anos ? `A cidade não tem este número para ${x(pedido)}.` : "Não deu para abrir este ano. Confira a internet e tente de novo."}</p>`; return; }
    const novo = document.createElement("div");
    novo.innerHTML = corpo(d, { ...q, ...do_ }, Number(pedido));
    onde.replaceChildren(...novo.querySelector("#corpo").childNodes);
    tela.querySelector("#metodo").replaceChildren(...novo.querySelector("#metodo").childNodes);
    onde.querySelectorAll('.procurar[href*="/lista/"]').forEach((a) => { a.href = `${a.getAttribute("href")}/${pedido}`; });
    ligarColunas(onde);
    ligarTermos(tela);
  };
}
/** A palavra explicada abre um cartão embaixo da tela. */
function ligarTermos(tela) {
  const termos = tela.querySelectorAll(".termo");
  if (termos.length) arquivo("geral", "glossario");   // já fica à mão
  termos.forEach((b) => {
    b.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); b.click(); } };
    b.onclick = async () => {
      const g = (await arquivo("geral", "glossario"))?.[b.dataset.termo] ?? { t: b.textContent, x: "Não deu para abrir a explicação. Confira a internet e tente de novo." };
      if (document.querySelector(".cartao") || !b.isConnected) return;
      const cartao = document.createElement("dialog");
      cartao.className = "cartao";
      cartao.setAttribute("aria-labelledby", "do-cartao");
      cartao.innerHTML = `<h2 id="do-cartao">${x(g.t)}</h2><p>${x(g.x)}</p><button type="button" class="botao">Fechar</button>`;
      document.body.append(cartao);
      const sair = () => cartao.close();
      cartao.onclick = (e) => { if (e.target === cartao || e.target.closest("button")) sair(); };
      cartao.onclose = () => { removeEventListener("hashchange", sair); cartao.remove(); b.focus({ preventScroll: true }); };
      addEventListener("hashchange", sair);
      cartao.showModal();
    };
  });
}
/** O que a página avisa sobre o assunto inteiro ("A prefeitura não entregou as contas de 2025"). */
const avisosDe = (d, cap) => (cap.av ?? []).map((t) => `<p class="aviso">${rico(t, temTela(d))}</p>`).join("");

function telaPergunta(d, c, id) {
  const cap = capituloDa(d, id), q = d.perguntas[id], i = cap.q.indexOf(id), depois = cap.q[i + 1], so = cap.q.length === 1, volta = so ? "#/tudo" : `#/cap/${cap.id}`, nome = so ? `Tudo sobre ${aCidade(c.nome)}` : nomeDo(d, cap);
  return { nome: q.p, titulo: `${q.p} ${c.nome}`, site: `#${id}`, html: `<main class="cheia assunto resposta cor-${COR[cap.id] ?? "geral"}">
    <div class="topo-assunto fino">${botaoVoltar(volta, nome)}${so ? "" : `<span class="quantas">${i + 1} de ${cap.q.length}</span>`}</div>
    ${so ? avisosDe(d, cap) : ""}
    <div class="miolo">${corpo(d, q, d.ano)}</div>
    ${proxima(depois && { tela: `#/p/${depois}`, nome: d.perguntas[depois].p }, so ? null : `“${nome}”`, volta)}
  </main>`, ligar: (tela) => ligarPergunta(tela, c, id) };
}

// ---- Um assunto e o índice ----
const linhaDePergunta = (d, cap, id) => `<li><a href="#/p/${id}"><span><b>${x(nomeNaLista(d, cap, id))}</b><small>${x(curta(d.perguntas[id]))}</small></span>${SETA}</a></li>`;
function telaCapitulo(d, c, cap) {
  return { nome: nomeDo(d, cap), titulo: `${nomeDo(d, cap)} ${c.nome}`, site: `#${cap.id}`, html: `<main class="cheia assunto cor-${COR[cap.id] ?? "geral"}">
    <div class="topo-assunto">${botaoVoltar("#/tudo", `Tudo sobre ${aCidade(c.nome)}`)}
      <div class="titulo"><h1 tabindex="-1">${x(nomeDo(d, cap))}</h1></div>
      ${cap.s ? `<p class="no-ano">${rico(cap.s, temTela(d))}</p>` : ""}
    </div>
    ${avisosDe(d, cap)}
    <ul class="perguntas curtas">${cap.q.map((id) => linhaDePergunta(d, cap, id)).join("")}</ul>
    ${linkDaLista(d, { emendas: "emendas", compras: "contratos" }[cap.id], "tudo")}
  </main>` };
}
/** Palavras que as pessoas usam e a pergunta não diz. */
const TAMBEM = {
  ruas: "asfalto buraco calçada poste luz iluminação praça lixo coleta limpeza obra", trajeto: "ônibus metrô trânsito trem condução", saneamento: "água esgoto torneira banheiro", casa: "moradia aluguel", internet: "wifi celular computador",
  postos: "UBS UPA SAMU médico hospital remédio ambulância", saude: "SUS médico hospital remédio", "pre-natal": "grávida gravidez vacina", "parto-longe": "maternidade bebê", internacoes: "vacina leito", escolas: "creche colégio vaga", ideb: "nota da escola ensino",
  educacao: "creche colégio professor merenda vaga", "dentro-educacao": "transporte ônibus escolar", salarios: "salário prefeito vereador secretário quanto ganha", pessoal: "funcionário servidor folha", previdencia: "aposentado aposentadoria", transparencia: "portal", impostos: "IPTU ISS taxa", receitas: "FPM ICMS IPVA repasse",
  emendas: "deputado senador Pix", contratos: "licitação compra empresa fornecedor", pagamentos: "fornecedor empresa quem recebeu", precos: "remédio preço", divida: "empréstimo devendo", seguranca: "polícia roubo assassinato homicídio crime", transito: "acidente moto carro", beneficios: "Bolsa Família BPC", emprego: "trabalho vaga carteira", pobreza: "pobre renda",
};
/** `pilha`: as faixas, que entram na busca; `depois`, a promessa delas, quando ainda não chegaram. */
function telaTudo(d, c, pilha, depois) {
  const nome = `Tudo sobre ${aCidade(c.nome)}`;
  return { nome, titulo: nome, html: `<main class="cheia assunto cor-geral">
    <div class="topo-assunto">${botaoVoltar("#/inicio", "Início")}
      <div class="titulo"><h1 tabindex="-1">${x(nome)}</h1></div>
      <p class="no-ano">${milhar(d.pop)} moradores</p>
    </div>
    ${d.capitulos.filter((k) => !k.q.length).map((k) => avisosDe(d, k)).join("")}
    <div class="miolo">
      ${d.video ? `<a class="procurar" href="${x(d.video)}">Ver em vídeo${FORA}</a>` : ""}
      <input class="busca" type="search" autocomplete="off" spellcheck="false" placeholder="Vacina, asfalto…" aria-label="Procurar um assunto" enterkeyhint="search">
      <p class="nota" role="status"></p>
    </div>
    <ul class="perguntas curtas" id="lista"></ul>
    <details class="metodo"><summary>Como lemos as contas</summary>${d.como.map((t) => `<p>${rico(t, temTela(d))}</p>`).join("")}</details>
  </main>`, ligar(tela) {
    const campo = tela.querySelector(".busca"), lista = tela.querySelector("#lista"), aviso = tela.querySelector(".nota");
    const indice = lista.innerHTML = comPerguntas(d).map((k) => (k.q.length === 1 ? linhaDoIndice(`#/p/${k.q[0]}`, nomeDo(d, k), "") : linhaDoIndice(`#/cap/${k.id}`, nomeDo(d, k), `${k.q.length} respostas`))).join("");
    const naResposta = (q) => (q ? [q.r.map(semMarcas).join(" "), visivel(q.b)] : ["", ""]);
    // As faixas da pilha, pelo nome; depois as perguntas: onde a palavra está no nome, na resposta e, por fim, nos números e nas listas.
    let textos;
    const juntar = (pilha) => {
      const areas = Object.entries(pilha?.abertas ?? {}).flatMap(([id, a]) => [{ onde: `#/area/${id}`, nome: a.nome, sub: `${a.texto ?? `R$\u00a0${a.n}`} de cada R$\u00a0100 da prefeitura`, t: [`${a.nome} ${TAMBEM[id] ?? ""}`, ...naResposta(d.perguntas[id])] },
      ...a.perguntas.filter((q) => q.sinais).map((q) => { const nomes = q.sinais.map((s) => s.nome).join(", "); return { onde: `#/area/${id}/${q.id}`, nome: `${a.nome}: ${q.prox}`, sub: nomes, t: [nomes, "", ""] }; })]);
      textos = [...areas, ...d.capitulos.flatMap((cap) => cap.q.filter((id) => !pilha?.abertas[id]).map((id) => { const q = d.perguntas[id]; return { onde: `#/p/${id}`, nome: q.p, sub: curta(q), t: [`${nomeDo(d, cap)} ${q.p} ${TAMBEM[id] ?? ""}`, ...naResposta(q)] }; }))].map((o) => ({ ...o, t: o.t.map((_, k) => paraBusca(o.t.slice(0, k + 1).join(" "))) }));
    };
    campo.oninput = () => {
      const tem = buscador(campo.value);
      if (!tem) { lista.innerHTML = indice; aviso.textContent = ""; return; }
      const onde = textos.map(({ t }) => t.findIndex(tem)), achadas = [0, 1, 2].flatMap((k) => textos.filter((_, i) => onde[i] === k));
      lista.innerHTML = achadas.map((o) => linhaDoIndice(o.onde, o.nome, x(o.sub))).join("");
      aviso.textContent = achadas.length ? "" : / \S/.test(campo.value.trim()) ? "Não achamos. Tente uma palavra só." : "Não achamos essa palavra. Tente só o começo dela.";
    };
    juntar(pilha);
    if (!pilha) depois.then((p) => { if (p && campo.isConnected) { juntar(p); if (campo.value) campo.oninput(); } });
  } };
}
const linhaDoIndice = (onde, nome, sub) => `<li><a href="${onde}"><span><b>${x(nome)}</b>${sub ? `<small>${sub}</small>` : ""}</span>${SETA}</a></li>`;

// ---- As listas inteiras ----
const PASSO = 40;
/** Uma lista comprida, com busca, quarenta de cada vez. `itens`: [texto para procurar, HTML], ou uma função que os dá para cada escolha de
 *  `filtro` ({nome, opcoes: [[valor, texto]]}); `topo`, o que vem antes da lista em cada escolha. */
function telaLista({ nome, titulo, volta, nomeDaVolta, cor, itens, dica, filtro, topo, fim = "", classe = "lista", site }) {
  const de = typeof itens === "function" ? itens : () => itens, primeiros = de(filtro?.opcoes[0][0]);
  return { nome, titulo, site, html: `<main class="cheia assunto cor-${cor}">
    <div class="topo-assunto fino">${botaoVoltar(volta, nomeDaVolta)}</div>
    <div class="miolo">
      ${filtro && filtro.opcoes.length > 1 ? `<label class="ano">${filtro.nome} <select id="filtro">${filtro.opcoes.map(([v, t]) => `<option value="${x(v)}">${x(t)}</option>`).join("")}</select></label>` : ""}
      <h1 tabindex="-1">${x(nome)}</h1>
      <div id="resumo"></div>
      ${primeiros.length > 12 ? `<input class="busca" type="search" autocomplete="off" spellcheck="false" placeholder="${x(dica)}" aria-label="${x(dica)}" enterkeyhint="search">` : ""}
      <p class="nota" role="status"></p>
      <ul class="${classe}" id="lista"></ul>
      <button type="button" class="procurar" id="mais">Mostrar mais${SETA}</button>
      ${fim ? `<p class="nota">${x(fim)}</p>` : ""}
    </div>
  </main>`, ligar(tela) {
    const campo = tela.querySelector(".busca"), escolha = tela.querySelector("#filtro"), lista = tela.querySelector("#lista"), mais = tela.querySelector("#mais");
    let todos = [], textos = [], achados = [], ja = 0;
    const juntar = () => { lista.insertAdjacentHTML("beforeend", achados.slice(ja, ja + PASSO).map((i) => todos[i][1]()).join("")); ja += PASSO; mais.hidden = ja >= achados.length; };
    const procurar = () => {
      const tem = buscador(campo?.value ?? "");
      achados = textos.flatMap((t, i) => (!tem || tem(t) ? [i] : []));
      lista.innerHTML = ""; ja = 0; juntar();
      tela.querySelector(".nota").textContent = !achados.length ? "Não achamos esse nome. Tente só o começo dele." : tem ? (achados.length === 1 ? "1 encontrado." : `${milhar(achados.length)} encontrados.`) : "";
    };
    const escolher = () => {
      const qual = escolha?.value ?? filtro?.opcoes[0][0];
      todos = qual === filtro?.opcoes[0][0] ? primeiros : de(qual);
      textos = todos.map(([t]) => paraBusca(t));
      tela.querySelector("#resumo").innerHTML = topo?.(qual) ?? "";
      procurar();
    };
    if (campo) campo.oninput = procurar;
    if (escolha) escolha.onchange = escolher;
    mais.onclick = juntar;
    escolher();
  } };
}
async function telaListaDaPergunta(d, c, id, k, ano) {
  const q = ano ? (await arquivo("anos", c.ibge))?.[ano]?.[id] : d.perguntas[id], b = q?.b[k];
  if (b?.t !== "lista") return null;
  const antes = q.b.slice(0, k).reverse().find((o) => o.t === "h"), tem = temTela(d), p = d.perguntas[id].p, nome = antes?.x ?? p;
  return telaLista({ nome, titulo: `${nome} ${c.nome}`, volta: `#/p/${id}`, nomeDaVolta: p, cor: COR[capituloDa(d, id).id] ?? "geral", dica: "Escreva um nome", site: `#${id}`,
    itens: medidas(b.l).map((l) => [semMarcas([l.n, l.s, ...(l.x ?? [])].filter(Boolean).join(" ")), () => linhaDaLista(l, (t) => rico(t, tem))]) });
}
/** Para que é a emenda. A que tem vários fins vem com quanto foi para cada um. */
const paraQue = (t) => (Array.isArray(t) ? `<details><summary>${milhar(t.length)} usos diferentes</summary><ul>${t.map(([p, v]) => `<li><b>${x(v)}</b> ${x(p)}</li>`).join("")}</ul></details>`
  : t.length > 140 ? `<details><summary>${x(t.slice(0, 110).replace(/[\s,.;]+\S*$/, ""))}…</summary><p>${x(t)}</p></details>` : t ? `<small>${x(t)}</small>` : "");
const soma = (v) => v.reduce((s, x) => s + x, 0);
/** De [nome, R$] para as linhas com a barra. */
const maiores = (l, quantos) => { const por = new Map(); for (const [n, v] of l) por.set(n, (por.get(n) ?? 0) + v); const m = [...por].sort((a, b) => b[1] - a[1]).slice(0, quantos); return m.map(([n, v]) => linhaDaLista({ n, v: moeda(v), p: (100 * v) / m[0][1] }, x)).join(""); };
/** O valor de cada emenda no ano escolhido, ou em todos. */
const noAno = (e, ano) => e.l.flatMap((l) => { const v = 1000 * (ano === "todos" ? soma(Object.values(l[3])) : l[3][ano] ?? 0); return v > 0 ? [[l, v]] : []; }).sort((a, b) => b[1] - a[1]);
const quemMandou = (n) => (/^sem informa/i.test(n) ? "Autor não informado" : n);
const periodo = (anos) => { const k = Object.keys(anos); return k.length > 1 ? `${k[0]}–${k.at(-1)}` : k[0]; };
const EMENDAS = {
  "": { nome: "Emenda por emenda", dica: "Deputado, área, empresa",
    filtro: (e) => { const anos = [...new Set(e.l.flatMap((l) => Object.keys(l[3])))].sort().reverse(); return { nome: "Ano", opcoes: [["todos", "Todos"], ...anos.map((a) => [a, a])] }; },
    topo: (e) => (ano) => { const l = noAno(e, ano), quem = new Set(l.map(([k]) => k[1])).size, anos = e.l.flatMap((k) => Object.keys(k[3])).sort(); return `<p class="texto"><b>${moeda(soma(l.map(([, v]) => v)))}</b> ${ano === "todos" ? `de ${anos[0]} a ${anos.at(-1)}` : `em ${ano}`}.</p>${quem > 3 ? `<h2>Quem mais mandou</h2><ul class="lista">${maiores(l.map(([k, v]) => [quemMandou(k[1]), v]), 5)}</ul><h2>Uma por uma</h2>` : ""}`; },
    de: (e) => (ano) => noAno(e, ano).map(([[n, autor, tipo, anos, quem, area, texto], v]) => [[autor, tipo, Object.keys(anos).join(" "), quem, area, visivel(texto), n].join(" "), () => `<li class="emenda"><p><span>${x(quemMandou(autor))}</span><b>${moeda(v)}</b></p><small>${x([tipo, periodo(anos), area].filter(Boolean).join(" · "))}</small><small>Para: ${x(quem)}</small>${paraQue(texto)}${/^\d+$/.test(n) ? `<small>Número ${n}</small>` : ""}</li>`]) },
  empresas: { nome: "Quem recebeu das emendas", volta: "emendas-pagou", dica: "Nome da empresa ou CNPJ", de: (e) => e.empresas.map((l) => [`${l.n} ${l.s} ${l.s.replace(/\D/g, "")}`, () => linhaDaLista(l, x)]) },
  com: { nome: "Emendas Pix com nota ou contrato", volta: "emendas-notas", dica: "Deputado, obra ou empresa", classe: "repasses", de: (e) => e.com.map(doRepasse) },
  sem: { nome: "Emendas Pix sem nota", volta: "emendas-notas", dica: "Deputado ou obra", classe: "repasses", de: (e) => e.sem.map(doRepasse) },
};
const doRepasse = (l) => [[l.n, l.q, ...(l.l ?? []).map(([n]) => n)].join(" "), () => cartaoDoRepasse(l)];
async function telaEmendas(d, c, qual) {
  const t = EMENDAS[qual], e = await arquivo("emendas", c.ibge), cap = capituloDa(d, "emendas") ?? capituloDa(d, "emendas-pagou") ?? capituloDa(d, "emendas-notas"), volta = d.perguntas[t.volta];
  return e && telaLista({ ...t, filtro: t.filtro?.(e), topo: t.topo?.(e), titulo: `${t.nome} ${c.nome}`, volta: volta ? `#/p/${t.volta}` : cap ? `#/cap/${cap.id}` : "#/tudo", nomeDaVolta: volta ? volta.p : cap ? nomeDo(d, cap) : `Tudo sobre ${aCidade(c.nome)}`, cor: "emendas", itens: t.de(e), site: "#emendas" });
}

/** Os contratos: [o que foi comprado, de quem, R$, mês, tipo, endereço no portal, ressalva (scripts/contratos.py)]. */
const TETO = 1, PESSOA = 2, ERRADO = 4, MESES = ["", "jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
async function telaContratos(d, c) {
  const e = await arquivo("contratos", c.ibge), q = d.perguntas.contratos;
  if (!e) return null;
  const doTipo = (k) => (k === "todos" ? e.l : e.l.filter((l) => l[4] === Number(k))), certos = (l) => l.filter((k) => !(k[6] & ERRADO)), quando = (m) => { const [mes, ano] = m.split("/"); return m ? `${MESES[mes]}/${ano}` : ""; };
  return telaLista({ nome: "Contrato por contrato", titulo: `Contratos ${c.nome}`, volta: q ? "#/p/contratos" : "#/tudo", nomeDaVolta: q ? q.p : `Tudo sobre ${aCidade(c.nome)}`, cor: "compras", dica: "Obra, remédio, empresa", site: "#contratos",
    filtro: { nome: "Tipo", opcoes: [["todos", "Todos"], ...e.tipos.map((t, i) => [String(i), t])] },
    topo: (k) => { const l = doTipo(k), bons = certos(l), fora = l.length - bons.length, empresas = bons.filter((i) => i[1] && !(i[6] & PESSOA)).map((i) => [i[1], i[2]]); return `<p class="texto"><b>${moeda(soma(bons.map((i) => i[2])))}</b> em ${bons.length === 1 ? "1 contrato assinado" : `${milhar(bons.length)} contratos assinados`} em ${e.ano}.${fora ? ` ${fora === 1 ? "Outro ficou" : `Outros ${fora} ficaram`} fora da soma, no fim da lista, porque o valor publicado não pode estar certo.` : ""}</p>${new Set(empresas.map(([n]) => n)).size > 5 ? `<h2>Quem tem os maiores valores</h2><ul class="lista">${maiores(empresas, 5)}</ul><h2>Um por um</h2>` : ""}`; },
    itens: (k) => doTipo(k).map(([oque, quem, v, mes, tipo, url, r]) => [`${oque} ${quem} ${e.tipos[tipo]}`, () => `<li class="emenda"><p><span>${x(quem || (r & PESSOA ? "Uma pessoa" : "Sem nome"))}${quem && r & PESSOA ? "<small>pessoa física</small>" : ""}</span><b>${moeda(v)}</b></p>${paraQue(oque || "Sem descrição")}<small>${x([quando(mes), e.tipos[tipo]].filter(Boolean).join(" · "))}</small>${r & TETO ? "<small>Valor máximo estimado</small>" : ""}${r & ERRADO ? "<small>O valor publicado não pode estar certo: fica fora da soma.</small>" : ""}${/^\d{14}\/\d{4}\/\d+$/.test(url) ? `<a class="fora" href="https://pncp.gov.br/app/contratos/${url}">Ver o contrato${FORA}</a>` : ""}</li>`]),
    fim: "Fonte: Portal Nacional de Contratações Públicas (PNCP). O valor é o do contrato inteiro, não o que já foi pago." });
}

/** Abre o índice (tudo), um assunto (cap/saude), uma pergunta (p/postos), uma lista dela (p/postos/lista/4), as emendas (emendas/empresas) ou os contratos. */
export async function abrir([nome, id, , k, ano], c, mostrar, site) {
  const aqui = location.hash, d = await esperar(tudoDa(c), mostrar);
  if (location.hash !== aqui) return;
  if (!d) return semDados(c, mostrar);
  // A pergunta que a cidade não tem (a que não entregou as contas) abre no assunto dela, que diz por quê.
  const cap = nome === "cap" || (nome === "p" && !d.perguntas[id]) ? d.capitulos.find((q) => q.id === id && (q.q.length || q.av?.length)) : null, lista = nome === "emendas" || nome === "contratos";
  if (cap?.q.length === 1) return desviar(`#/p/${cap.q[0]}`);
  if (lista && !temTela(d)(id ? `#/${nome}/${id}` : `#/${nome}`)) return desviar(cap ? `#/cap/${cap.id}` : "#/tudo");
  const pilha = nome === "tudo" ? arquivo("", c.ibge) : null, ja = await Promise.race([pilha, new Promise((r) => setTimeout(r))]);   // a pilha já aberta vem na hora
  const t = await esperar(pilha ? telaTudo(d, c, ja, pilha) : cap ? telaCapitulo(d, c, cap) : nome === "emendas" ? telaEmendas(d, c, id ?? "") : nome === "contratos" ? telaContratos(d, c)
    : nome === "p" && d.perguntas[id] ? (k !== undefined ? telaListaDaPergunta(d, c, id, Number(k), ano) : telaPergunta(d, c, id)) : null, mostrar);
  if (location.hash !== aqui) return;
  if (!t) return lista ? semDados(c, mostrar, "Não deu para abrir a lista") : desviar("#/tudo");
  pintar({ ...t, site: `${site}${t.site ?? ""}` }, mostrar);
}
