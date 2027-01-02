// O mapa do dinheiro: um mapa só, que a pessoa arrasta e aproxima, do país até a rua (terra.js). Uma folha embaixo diz o que as cores querem dizer e o número do lugar que está no meio, ou
// do que ela tocou; puxada para cima, mostra a lista. Os contornos vêm dentro do aplicativo; os números são de scripts/mapas.mjs, e os postos e as escolas, de scripts/pontos.mjs.
// Endereços: #/mapa/<assunto>/<BR, UF ou código do IBGE>; os de antes (#/mapa/<assunto>/<UF>/cidades, #/mapa/outra e #/mapa/<assunto>/estados) continuam abrindo.
import CIDADES from "./cidades.json" with { type: "json" };
import { noPonto } from "./apontar.js";
import { lugares } from "./assuntos.js";
import { figura as mandarFigura } from "./avisos.js";
import { arquivo, gosta } from "./dados.js";
import { bandeira, desenho } from "./desenhos.js";
import { abaDoInicio } from "./inicio.js";
import { deUf, emUf } from "./lugar.js";
import { clara, nomesDasFaixas } from "./malha.js";
import { abrirNota, escrita } from "./notas.js";
import { abrirCartao, botaoVoltar, desviar, emLugar, esperar, ligarVoltar, LUPA, milhar, pintar, reais, semDados, SETA } from "./telas.js";
import { CIDADE, criarTerra, mundo, nivelDe, PAIS, zoomDe } from "./terra.js";
import { buscador, emCidade, emDuasLinhas, emReais, escapar as x, paraBusca, procurar, simples, UFS } from "./texto.js";

const SITE = import.meta.env?.VITE_SITE || "https://orcamento.com.br";
const traco = (d, n = 24) => `<svg width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const RUMO = traco('<path d="M20 4L3.500 11l7 2.500L13 20.500z"/>'), ALFINETE = traco('<path d="M12 21.500s7-6.500 7-11.500a7 7 0 0 0-14 0c0 5 7 11.500 7 11.500zM12 7v4M12 13.800h.01"/>', 22);

// ---- Os assuntos ----
/** Onde está cada número na linha de uma cidade (scripts/mapas.mjs). */
const PROPRIA = 3, EMPRESTIMOS = 4, OBRAS = 7, EMENDAS = 8, NOTA = 9, POSICAO = 10;
const umReal = (v) => (v === 0 ? `menos de ${reais(1)}` : reais(v)), deCada = (tipo) => `de cada ${reais(100)} ${tipo === "uf" ? "das prefeituras" : "da prefeitura"}`;
/** `uf` e `mun`: os números em que a cor muda, no mapa dos estados e no das cidades. `ve`, o número de um lugar: recebe a linha da cidade ou o estado. */
export const TEMAS = {
  nota: { nome: "Nota", icone: ["colunas", "09"], cor: "#7c68b4", uf: [500, 600, 700], mun: [500, 600, 700], faixas: ["até 5", "5 a 6", "6 a 7", "mais de 7"], frase: "A nota da vida na cidade, de 0 a 10", ve: { uf: (e) => e.nota, mun: (l) => l[NOTA] }, mostra: escrita },
  saude: { nome: "Saúde", icone: ["maleta", "10"], cor: "#d8663f", uf: [21, 24, 27], mun: [21, 24, 28], frase: `Quanto vai para a saúde, de cada ${reais(100)}`, ve: { uf: (e) => e.saude, mun: (l) => l[5] }, mostra: umReal, pontos: ["s", "Os pontos são postos e hospitais públicos."], meio: "a saúde fica com" },
  educacao: { nome: "Educação", icone: ["livro", "12"], cor: "#3d7fc4", uf: [25, 30, 35], mun: [23, 29, 36], frase: `Quanto vai para a educação, de cada ${reais(100)}`, ve: { uf: (e) => e.educacao, mun: (l) => l[6] }, mostra: umReal, pontos: ["e", "Os pontos são escolas públicas."], meio: "a educação fica com" },
  emendas: { nome: "Emendas", icone: ["carta", "emendas"], cor: "#3f9f72", uf: [1000, 1500, 2000], mun: [1.7e6, 3.3e6, 6.4e6], faixas: { uf: ["até 1", "até 1,5", "até 2", "mais de 2"], mun: ["até 1,7", "até 3,3", "até 6,4", "mais"] }, frase: "Quanto chegou em emendas", ve: { uf: (e) => e.mi, mun: (l) => l[EMENDAS] }, mostra: (v, e) => e?.emendas ?? (v ? emReais(v) : "nada") },
  obras: { nome: "Obras", icone: ["cone", "15"], cor: "#2f8f86", uf: [60, 120, 220], mun: [0, 1, 3], faixas: { uf: ["até 60", "61 a 120", "121 a 220", "mais"], mun: ["nenhuma", "1", "2 ou 3", "4 ou mais"] }, frase: "Obras com dinheiro federal que pararam", ve: { uf: (e) => e.obras, mun: (l) => l[OBRAS] }, mostra: milhar },
  origem: { nome: "Origem", icone: ["entra", "17"], cor: "#a07c2c", uf: [60, 70, 80], mun: [60, 80, 90], frase: `Quanto vem de Brasília e do estado, de cada ${reais(100)}`, ve: { uf: (e) => e.origem, mun: (l) => (l[0] === null ? null : l[0] + l[1] + l[2]) }, mostra: umReal, meio: "são" },
};
const TONS = [0.84, 0.62, 0.38, 0.12], SEM = "#e6e2d8";
/** A cor de um número: em que faixa ele cai. */
export const corDoNumero = (t, tipo, v) => (v === null || v === undefined ? SEM : clara(t.cor, TONS[t[tipo].filter((f) => v > f).length]));
export const faixasDe = (t, tipo) => t.faixas?.[tipo] ?? (Array.isArray(t.faixas) ? t.faixas : nomesDasFaixas(t[tipo]));
const temasDaVez = () => Object.keys(TEMAS).filter((k) => k !== "nota" || gosta().notas !== false);
const nomeDaCidade = new Map(CIDADES.map((k) => [String(k[2]), k]));

/** O mapa, que continua na memória quando a pessoa vai a outra tela e volta: {el, terra, d: os números, c: a cidade escolhida, tema, sel: {tipo, id}, tocado: o lugar foi escolhido, e não é só o que está
 *  no meio, nivel, aberta: a lista está à vista, ponto: o posto ou a escola tocada, pontos: {ibge, l}, ruas, caiu}. */
let m = null, malha = null;

// ---- O que se lê na folha ----
const valor = (sel) => { const e = sel.tipo === "uf" ? m.d.uf[sel.id] : m.d.mun[sel.id], v = e ? TEMAS[m.tema].ve[sel.tipo](e) ?? null : null; return v === null ? null : { v, t: TEMAS[m.tema].mostra(v, sel.tipo === "uf" ? e : null) }; };
const nomeDe = (sel) => (sel.tipo === "mun" ? nomeDaCidade.get(sel.id)[0] : sel.id === "BR" ? "Brasil" : UFS[sel.id]);
const ufDe = (sel) => (sel.tipo === "mun" ? nomeDaCidade.get(sel.id)[1] : sel.id);
const doDf = (sel) => sel.id === "DF" || sel.id === "5300108";
/** A linha embaixo do nome: o que é o número, ou por que ele falta. */
function oQueE(sel, tem) {
  const { d, tema } = m, uf = sel.tipo === "uf";
  if (!tem) return doDf(sel) ? "Brasília não tem prefeitura" : uf ? "sem o número" : d.duvida.includes(Number(sel.id)) ? `as contas de ${d.ano} podem ter erro` : `as contas de ${d.ano} não estão completas`;
  if (tema === "nota") return uf && sel.id !== "DF" ? "a nota da cidade do meio" : `a ${milhar(d.mun[sel.id === "DF" ? "5300108" : sel.id][POSICAO])}ª de ${milhar(CIDADES.length)} cidades`;
  if (tema === "emendas") return `em emendas, em ${d.emendas}`;
  if (tema === "obras") return `${tem.v === 1 ? "obra federal parada" : "obras federais paradas"}, em ${d.obras.em}`;
  return tema === "origem" ? `de cada ${reais(100)} vêm de Brasília e do estado` : deCada(sel.tipo);
}
/** O lugar é um dos três da pessoa? */
const meuLugar = (sel) => (!m.c ? (sel.id === "BR" ? "uniao" : "") : sel.id === String(m.c.ibge) ? "cidade" : sel.id === m.c.uf && m.c.uf !== "DF" ? "estado" : sel.id === "BR" ? "uniao" : "");
const DA_CIDADE = { saude: "#/cap/saude", educacao: "#/cap/educacao", emendas: "#/cap/emendas", obras: "#/p/obras-paradas", origem: "#/cap/de-onde" };
/** A tela que o nome do lugar abre: na cidade da pessoa, o assunto; nos outros lugares, tudo sobre eles. */
function ondeAbre(sel) {
  const meu = meuLugar(sel);
  if (meu === "cidade") return m.tema === "obras" && !valor(sel)?.v ? "#/inicio" : m.c.uf === "DF" && m.tema === "origem" ? "#/p/impostos" : DA_CIDADE[m.tema] ?? "#/p/ibdm";
  if (meu) return meu === "estado" ? "#/inicio/estado" : m.c ? "#/inicio/brasil" : "#/inicio";
  return sel.tipo === "uf" && sel.id !== "DF" ? `#/uf/${sel.id}/tudo` : `#/de/${sel.id === "DF" ? "5300108" : sel.id}/tudo`;
}
function linhaDoLugar() {
  const { sel, ponto, tema } = m, t = TEMAS[tema];
  if (ponto) return `<a class="o-lugar" href="${meuLugar(sel) === "cidade" ? DA_CIDADE[tema] : `#/de/${sel.id}/cap/${tema}`}">${desenho(ponto.tipo === "s" ? "hospital" : "escola", `cor-${t.icone[1]}`)}<span class="quem"><b>${x(ponto.nome)}</b><small>Ver a ${t.nome.toLowerCase()} ${x(emCidade(nomeDe(sel)))}</small></span>${SETA}</a>`;
  const tem = valor(sel), meu = meuLugar(sel), b = meu ? bandeira(meu, m.c) : sel.tipo === "uf" ? bandeira("estado", { uf: sel.id }) : "", dentro = `${b}<span class="quem"><b>${x(nomeDe(sel))}</b><small>${oQueE(sel, tem)}</small></span>${tem ? `<span class="quanto${tem.t.length > 7 ? " longo" : ""}">${emDuasLinhas(tem.t)}</span>` : ""}${SETA}`;
  return meu === "cidade" && tema === "nota" && tem ? `<button type="button" class="o-lugar" data-nota>${dentro}</button>` : `<a class="o-lugar" href="${ondeAbre(sel)}">${dentro}</a>`;
}
/** O que as cores contam, com o ano e a unidade das emendas. */
const frase = () => `${TEMAS[m.tema].frase}${m.tema === "emendas" ? ` em ${m.d.emendas}, em ${m.nivel ? "milhões" : "bilhões"} de reais` : ""}`;
function legenda() {
  const { nivel, tema, sel, pontos } = m, t = TEMAS[tema], tipo = nivel ? "mun" : "uf";
  if (nivel === 2) return m.caiu ? "<p>Sem internet, as ruas não abrem.</p>" : t.pontos && pontos?.l[t.pontos[0]]?.length ? `<p>${t.pontos[1]} Toque num deles. Pode faltar algum ou estar fora do lugar.</p>`.replace("Toque num deles", tema === "educacao" ? "Toque numa delas" : "Toque num deles").replace("faltar algum", tema === "educacao" ? "faltar alguma" : "faltar algum") : "";
  return `<p${tema === "emendas" ? ' class="com-unidade"' : ""}>${frase()}.${!nivel && sel.id !== "BR" ? " Toque de novo no estado para ver as cidades." : ""}</p><ol>${faixasDe(t, tipo).map((n, i) => `<li><i style="background:${clara(t.cor, TONS[i])}"></i>${n}</li>`).join("")}</ol>`;
}
/** Os lugares em ordem, do maior número para o menor: os estados, no mapa do país; as cidades do estado, de perto. */
export function emOrdem(d, tema, uf) {
  const t = TEMAS[tema], tipo = uf ? "mun" : "uf", todos = uf ? CIDADES.filter((k) => k[1] === uf).map((k) => [String(k[2]), k[0], d.mun[k[2]]]) : Object.keys(UFS).map((k) => [k, UFS[k], d.uf[k]]);
  return todos.map(([id, nome, e]) => [id, nome, e ? t.ve[tipo](e) ?? null : null, uf ? null : e]).filter((l) => l[2] !== null).sort((a, b) => b[2] - a[2] || a[1].localeCompare(b[1], "pt-BR"));
}
const rosto = (fotos, nome) => `<span class="rosto">${fotos?.[nome] ? `<img src="${x(fotos[nome])}" alt="">` : x(nome.charAt(0))}</span>`;
const PRIMEIROS = 30;
function aLista() {
  const { d, tema, sel, nivel, c, fotos } = m, t = TEMAS[tema], uf = nivel ? ufDe(sel) : "", deUmUf = uf && uf !== "BR" && uf !== "DF" ? uf : "", tipo = deUmUf ? "mun" : "uf", todos = emOrdem(d, tema, deUmUf);
  const aqui = sel.tipo === tipo && sel.id !== "BR" ? sel.id : tipo === "uf" ? c?.uf : c?.uf === deUmUf ? String(c.ibge) : "", pos = todos.findIndex((l) => l[0] === aqui), ate = m.inteira || !deUmUf ? todos.length : PRIMEIROS;
  const linha = ([id, nome, v, e], i) => `<li><button type="button" data-vai="${id}"${id === aqui ? ' class="a-minha"' : ""}><small>${milhar(i + 1)}º</small><span>${x(nome)}</span><em>${t.mostra(v, e)}</em></button></li>`;
  const quem = tema === "emendas" && sel.tipo === "uf" ? d.uf[sel.id] : null, l = tema === "origem" && sel.tipo === "mun" ? d.mun[sel.id] : null;
  const partes = l && l[0] !== null ? [[`Do governo ${deUf(ufDe(sel))}`, l[0], t.cor], ["De Brasília", l[1], clara(t.cor, 0.3)], ["Do fundo das escolas", l[2], clara(t.cor, 0.55)], ["Da própria cidade", l[PROPRIA], "var(--resto)"], ["De empréstimos", l[EMPRESTIMOS], "var(--outro)"]].filter(([, n], i) => n || i === 3) : [];
  const antes = partes.length ? `<h2>De onde vêm os ${reais(100)} ${x(emCidade(nomeDe(sel)))}</h2><span class="em-partes" aria-hidden="true">${partes.map(([, n, cor]) => `<i style="flex:${n};background:${cor}"></i>`).join("")}</span><ul class="partes-do-mapa">${partes.map(([n, v, cor]) => `<li><i style="background:${cor}"></i><span>${x(n)}</span><b>${reais(v)}</b></li>`).join("")}</ul>`
    : quem?.quem.length ? `<h2>Quem mandou mais, sozinho, ${x(emUf(sel.id).replace(/^em/, "para").replace(/^n/, "para "))}</h2><ul class="quem-mandou">${quem.quem.map(([n, v]) => `<li>${rosto(fotos, n)}<span>${x(n)}</span><b>${x(v)}</b></li>`).join("")}</ul><p class="nota">O total do estado soma também as emendas de bancada e de comissão.</p>`
      : sel.id === "DF" && quem ? `<p class="nota">Brasília fica fora da lista de quem mandou mais: muitos órgãos e entidades que recebem emendas têm sede lá.</p>` : quem ? `<p class="nota">Toque num estado para ver quem mandou mais dinheiro para lá.</p>` : "";
  const meio = t.meio && deUmUf ? `<p class="nota">Em metade das cidades ${x(deUf(deUmUf))}, ${t.meio} ${reais(d.uf[deUmUf].meio[tema])} ou mais.</p>` : tema === "obras" ? `<p class="nota">Lista do TCU de ${d.obras.em}: ${milhar(d.obras.total)} no país. Em ${milhar(d.obras.semCidade)} delas falta a cidade.</p>` : "";
  return `${antes}<h2>${deUmUf ? `As cidades ${x(deUf(deUmUf))}` : "Os estados"}</h2><ol>${pos >= ate ? linha(todos[pos], pos) : ""}${todos.slice(0, ate).map(linha).join("")}</ol>${ate < todos.length ? `<button type="button" class="todas" data-todas>Ver as ${milhar(todos.length)}</button>` : ""}${meio}
    <button type="button" class="tudo" data-como>Como fizemos o mapa${SETA}</button><button type="button" class="tudo" data-envia>Mandar para alguém${SETA}</button>`;
}

// ---- A tela ----
const q = (s) => m.el.querySelector(s), alto = () => q(".topo-do-mapa").offsetHeight, baixo = () => q(".parte-fixa").offsetHeight + q(".lugares-embaixo").offsetHeight;
function montar() {
  const el = document.createElement("div");
  el.className = "a-terra";
  el.innerHTML = `<div class="ruas-de-baixo" aria-hidden="true"></div><canvas role="img"></canvas>
    <div class="topo-do-mapa"><span class="a-volta"></span></div>
    <div class="em-cima"><button type="button" class="redondo" data-eu aria-label="Ir para a minha cidade">${RUMO}</button><button type="button" class="apontar-aqui" hidden>${ALFINETE}<span>Apontar<em> um problema</em></span></button></div>
    <small class="credito" hidden>© OpenStreetMap</small>
    <section class="folha-do-mapa" aria-label="O que o mapa mostra"><div class="parte-fixa"><button type="button" class="pega" aria-expanded="false"></button><div class="filtros" role="group" aria-label="O que ver no mapa"></div><div class="do-meio" aria-live="polite"></div><div class="faixas"></div></div><div class="lista-do-mapa"></div></section>
    <div class="lugares-embaixo"><nav class="abas" aria-label="Lugares"></nav><button type="button" class="procurar" aria-label="Procurar um lugar">${LUPA}<span>Procurar um lugar</span></button></div>`;
  m = { el, tema: "", sel: { tipo: "uf", id: "BR" }, tocado: false, nivel: -1, aberta: false, inteira: false, ponto: null, pontos: null, ruas: null, caiu: false, ligando: false, aba: "", c: null, d: null, fotos: null, lista: "" };
  const baixoDele = {
    get prontas() { return !!m.ruas; },
    ligar: ligarRuas,
    andar(meio, zoom) { m.ruas.andar(meio, zoom); },
  };
  m.terra = criarTerra(el.querySelector("canvas"), { malha, cidades: CIDADES }, { corDe, pinos, ruas: baixoDele, mudou: acompanhar, tocou: tocar });
  new ResizeObserver(() => { if (el.isConnected) { m.terra.medida(); m.ruas?.medida(); medirFolha(); } }).observe(el);
  puxar();
  el.addEventListener("click", tocouEm);
}
const corDe = (tipo, id) => { const e = tipo === "uf" ? m.d.uf[id] : m.d.mun[id]; return corDoNumero(TEMAS[m.tema], tipo, e ? TEMAS[m.tema].ve[tipo](e) : null); };
const pinos = () => { const t = TEMAS[m.tema].pontos; if (!t || m.nivel !== 2 || !m.pontos || m.pontos.ibge !== m.sel.id || m.terra.v.s < 1.1) return []; if (m.pontos.de !== m.tema || m.pontos.escolhido !== m.ponto) Object.assign(m.pontos, { de: m.tema, escolhido: m.ponto, pinos: m.pontos.l[t[0]].map((p) => ({ ...p, cor: TEMAS[m.tema].cor, escolhido: p.nome === m.ponto?.nome && p.x === m.ponto?.x && p.y === m.ponto?.y })) }); return m.pontos.pinos; };
/** Os postos e as escolas da cidade em que o mapa está. */
async function buscarPontos(ibge) {
  if (m.pontos?.ibge === ibge) return m.pontos;
  const d = await arquivo("pontos", Number(ibge)), l = { s: [], e: [] };
  for (const tipo of ["s", "e"]) for (const [nome, lng, lat] of d?.[tipo] ?? []) { const [a, b] = mundo(lng, lat); l[tipo].push({ tipo, nome, x: a, y: b }); }
  const p = { ibge, l, centro: d?.c ?? null };
  if (m.sel.id === ibge || m.querPontos === ibge) m.pontos = p;
  return p;
}
/** As ruas entram na primeira vez que a pessoa chega perto. */
async function ligarRuas() {
  if (m.ruas || m.ligando || m.caiu) return;
  m.ligando = true;
  const fundo = q(".ruas-de-baixo"), onde = fundo.appendChild(document.createElement("div"));
  try {
    if (navigator.onLine === false) throw new Error("sem internet");
    const r = await (await import("./ruas.js")).abrirFundo(onde, { center: m.terra.meio(), zoom: Math.max(0, zoomDe(m.terra.v.s)) });
    if (!naTela()) { r.tirar(); onde.remove(); } else { m.ruas = r; r.medida(); }
  } catch { onde.remove(); m.caiu = true; }
  m.ligando = false;
  m.terra.redesenhar();
  if (naTela()) fixa();
}
function tirarRuas() { if (!m?.ruas) return; m.ruas.tirar(); m.ruas = null; q(".ruas-de-baixo").innerHTML = ""; m.terra.redesenhar(); }
const naTela = () => m.el.isConnected && /^#\/mapa/.test(location.hash);
let saiu = 0;
addEventListener("hashchange", () => {
  clearTimeout(saiu);
  if (!m || /^#\/mapa/.test(location.hash)) return;
  // Fora daqui as ruas fecham, para não gastar a memória do telefone; quem volta logo ainda as encontra. Em "Apontar um problema" abre outro mapa das ruas, e este sai já.
  saiu = setTimeout(tirarRuas, location.hash.startsWith("#/apontar") ? 600 : 20000);
});
addEventListener("online", () => { if (m?.caiu) { m.caiu = false; m.terra.redesenhar(); if (naTela()) fixa(); } });

function medirFolha() {
  const a = m.el.clientHeight;
  if (!a) return;
  m.el.classList.toggle("baixa", a < 590);
  const p = baixo();
  m.el.style.setProperty("--h", `${m.aberta ? a - alto() - 10 : p}px`);
  m.el.style.setProperty("--p", `${p}px`);
  m.el.style.setProperty("--pe", `${q(".lugares-embaixo").offsetHeight}px`);
  m.terra.folga(alto(), p);
}
const abaDoMapa = () => { const meu = meuLugar(m.sel); return meu || (m.nivel === 1 && m.c && m.c.uf !== "DF" && ufDe(m.sel) === m.c.uf ? "estado" : ""); };
/** Escreve de novo tudo o que depende do lugar e do assunto. */
function fixa() {
  const { c, tema, sel, nivel } = m, t = TEMAS[tema], minha = !!c && nivel === 2 && sel.id === String(c.ibge), aba = abaDoMapa(), temas = temasDaVez();
  q(".filtros").dataset.quantos = temas.length;
  if (q(".filtros").children.length !== temas.length) q(".filtros").innerHTML = temas.map((k) => `<button type="button" data-tema="${k}">${desenho(TEMAS[k].icone[0], `cor-${TEMAS[k].icone[1]}`)}<span>${TEMAS[k].nome}</span></button>`).join("");
  m.el.querySelectorAll("[data-tema]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.tema === tema));
  m.el.querySelectorAll("[data-aba]").forEach((b) => (b.dataset.aba === aba ? b.setAttribute("aria-current", "true") : b.removeAttribute("aria-current")));
  const meio = q(".do-meio"), novo = linhaDoLugar();
  if (m.escrito !== novo) { const foco = meio.contains(document.activeElement); meio.innerHTML = m.escrito = novo; if (foco) meio.firstElementChild.focus({ preventScroll: true }); }
  q(".faixas").innerHTML = legenda();
  q(".pega").setAttribute("aria-expanded", m.aberta);
  q(".pega").setAttribute("aria-label", m.aberta ? "Fechar a lista" : "Abrir a lista");
  q(".apontar-aqui").hidden = !minha;
  q("[data-eu]").hidden = !c || minha;
  q(".credito").hidden = nivel !== 2 || !m.ruas;
  q(":scope > canvas").setAttribute("aria-label", `Mapa: ${t.frase}. ${nomeDe(sel)}${valor(sel) ? `: ${valor(sel).t}` : ""}. A lista está embaixo.`);
  lista();
  m.terra.marcar(sel.tipo === "mun" ? m.terra.cidade(sel.id) : sel.id === "BR" ? null : m.terra.uf[sel.id]);
  medirFolha();
  guardarEndereco();
}
function lista() {
  const { tema, sel, nivel, inteira, aberta } = m, chave = [tema, nivel ? ufDe(sel) : "", sel.id, inteira, gosta().notas].join();
  if (!aberta || chave === m.lista) return;
  m.lista = chave;
  q(".lista-do-mapa").innerHTML = aLista();
}
let relogio = 0;
/** O endereço acompanha o mapa, para quem volta encontrar o mesmo lugar. Só quando ele para: o aparelho limita quantas vezes isso pode acontecer. */
function guardarEndereco() { clearTimeout(relogio); relogio = setTimeout(() => { if (naTela()) emLugar(`#/mapa/${m.tema}/${m.sel.id}${depois()}`); }, 500); }
const depois = () => /\?.*$/.exec(location.hash)?.[0] ?? "";

// ---- O mapa anda ----
/** O que está no meio do mapa manda na aba e na folha, a não ser que a pessoa tenha tocado num lugar que ainda está à vista. */
function acompanhar() {
  const { terra } = m, n = nivelDe(terra.v.s), trocou = n !== m.nivel, { x: cx, y: cy } = terra.v;
  m.nivel = n;
  if (trocou) m.tocado = false;
  else if (m.tocado && m.sel.id !== "BR") { const o = m.sel.tipo === "mun" ? terra.cidade(m.sel.id) : terra.uf[m.sel.id], r = n === 2 ? 0 : 150 / terra.v.s; if (o && (cx < o.b[0] - r || cx > o.b[2] + r || cy < o.b[1] - r || cy > o.b[3] + r)) m.tocado = false; }
  const novo = m.tocado ? m.sel : n === 0 ? { tipo: "uf", id: "BR" } : terra.lugarEm(cx, cy, n === 1) ?? (m.sel.id === "BR" ? { tipo: "uf", id: terra.maisPerto().uf } : m.sel);   // com o meio no mar, vale o estado mais perto
  // O posto tocado que saiu da tela deixa de ser o da vez.
  const sumiu = m.ponto && !terra.aparece(m.ponto);
  if (trocou || sumiu || novo.id !== m.sel.id) escolher(novo, m.tocado);
}
/** O lugar da vez. */
function escolher(sel, tocado, ponto = null) {
  const mudou = sel.id !== m.sel.id;
  Object.assign(m, { sel: { tipo: sel.tipo, id: sel.id }, tocado, ponto });
  if (mudou) m.inteira = false;
  if (m.nivel === 2 && sel.tipo === "mun" && m.pontos?.ibge !== sel.id) buscarPontos(sel.id).then(() => { if (naTela() && m.sel.id === sel.id) { fixa(); m.terra.redesenhar(); } });
  fixa();
}
/** Leva o mapa até um lugar. `perto`: até as ruas, no centro da cidade. */
async function levar(id, { perto = false, ms } = {}) {
  const { terra } = m, vez = m.vez = (m.vez ?? 0) + 1, cidade = !UFS[id] && id !== "BR";
  let centro = null;
  m.aberta = false;
  if (cidade && perto && navigator.onLine !== false) {
    m.querPontos = id;
    centro = (await Promise.race([buscarPontos(id), new Promise((r) => setTimeout(r, 900, null))]))?.centro;
    if (vez !== m.vez) return;
  }
  m.nivel = id === "BR" ? 0 : centro ? 2 : 1;
  escolher({ tipo: cidade ? "mun" : "uf", id }, true);   // primeiro a folha, que muda a altura do mapa
  let para;
  if (centro) {
    const [lng, lat, km] = centro, r = (km / 111.32 / Math.cos((lat * Math.PI) / 180)) * 1000, [a, b] = mundo(lng, lat);
    para = terra.caber([a - r, b - r, a + r, b + r], 1);
    para.s = Math.max(1.3, Math.min(14, para.s));
  } else if (cidade) {
    const o = terra.cidade(id);
    if (!o) return;
    para = terra.caber(o.b, 0.45);
    para.s = Math.max(PAIS * 1.3, Math.min(0.45, para.s));
  } else if (id === "BR") para = terra.caber([900, 800, 40400, 41200], 0.98);
  else { para = terra.caber(terra.uf[id].b, 0.94); para.s = Math.max(PAIS * 1.05, Math.min(CIDADE * 0.7, para.s)); }
  terra.ir(para, ms);
}
const levarNaAba = (aba, ms) => (aba === "cidade" && m.c ? levar(String(m.c.ibge), { perto: true, ms }) : levar(aba === "estado" && m.c ? m.c.uf : "BR", { ms }));
function tocar(o) {
  if (!o) { if (m.nivel === 0) escolher({ tipo: "uf", id: "BR" }, false); return; }
  if (o.tipo === "ponto") return escolher(m.sel, true, o.id), m.terra.redesenhar();
  if (o.tipo === "uf" && m.sel.id === o.id) return void levar(o.id);   // o segundo toque entra no estado
  escolher(o, true);
}

// ---- A folha sobe e desce com o dedo ----
function puxar() {
  const folha = q(".folha-do-mapa"), cima = q(".parte-fixa");
  let y0 = null, h0 = 0, andou = 0;
  cima.addEventListener("pointerdown", (e) => { y0 = e.clientY; h0 = folha.offsetHeight; andou = 0; });
  cima.addEventListener("pointermove", (e) => {
    if (y0 === null) return;
    const d = y0 - e.clientY;
    andou = Math.max(andou, Math.abs(d));
    if (andou < 8) return;
    if (!folha.classList.contains("arrasta")) { folha.classList.add("arrasta"); try { cima.setPointerCapture(e.pointerId); } catch { /* o dedo já saiu */ } if (!m.aberta) { m.aberta = true; lista(); m.aberta = false; } }
    m.el.style.setProperty("--h", `${Math.max(baixo(), Math.min(m.el.clientHeight - alto() - 10, h0 + d))}px`);
  });
  const soltou = (e) => {
    if (y0 === null) return;
    const d = y0 - e.clientY;
    y0 = null;
    folha.classList.remove("arrasta");
    if (andou < 8) return;
    m.puxou = performance.now();
    if (Math.abs(d) > 40) m.aberta = d > 0;
    fixa();
  };
  cima.addEventListener("pointerup", soltou);
  cima.addEventListener("pointercancel", soltou);
}

// ---- Os toques ----
function tocouEm(e) {
  const b = e.target.closest("button, a");
  if (!b) return;
  if (b.closest(".parte-fixa") && performance.now() - (m.puxou ?? -1e3) < 120) return e.preventDefault();   // o dedo estava puxando a folha
  const { tema, aba, vai } = b.dataset;
  if (tema) { m.ponto = null; return trocarTema(tema); }
  if (aba) return void levarNaAba(aba);
  if (vai) return void levar(vai);
  if ("eu" in b.dataset) return void levarNaAba("cidade");
  if ("todas" in b.dataset) { m.inteira = true; return lista(); }
  if ("nota" in b.dataset) return void arquivo("tudo", m.c.ibge).then((d) => { if (naTela() && !abrirNota(d, m.c, b)) location.hash = "#/p/ibdm"; });
  if ("como" in b.dataset) return void abrirCartao("Como fizemos o mapa", comoFizemos(m.tema, m.d), b);
  if ("envia" in b.dataset) return void mandar(b);
  if (b.matches(".pega")) { m.aberta = !m.aberta; return fixa(); }
  if (b.matches(".procurar")) return buscar(b);
  // De longe, o meio do mapa não diz nada: o lugar do problema só vai junto quando as ruas têm nome.
  if (b.matches(".apontar-aqui")) { if (zoomDe(m.terra.v.s) > 13.8) noPonto(m.c.ibge, m.terra.meio()); location.hash = "#/apontar"; }
}
function trocarTema(tema) {
  m.tema = tema;
  if (tema === "emendas" && !m.fotos) arquivo("rostos", "brasil").then((f) => { m.fotos = f; if (m.aberta) { m.lista = ""; lista(); } });
  m.terra.repintar();
  fixa();
}
/** Procurar uma cidade ou um estado pelo nome: o mapa vai até lá. */
function buscar(botao) {
  const d = document.createElement("dialog");
  d.className = "busca-do-mapa";
  d.setAttribute("aria-label", "Procurar um lugar");
  d.innerHTML = `<div class="linha-da-busca"><input class="busca lupa" type="search" autocomplete="off" autocapitalize="words" spellcheck="false" placeholder="Cidade ou estado" style="--largo: 16" aria-label="Cidade ou estado" enterkeyhint="search"><button type="button" class="fechar">Fechar</button></div><p class="nota" role="status"></p><ul class="cidades"></ul>`;
  document.body.append(d);
  const campo = d.querySelector("input"), ul = d.querySelector("ul"), sair = () => d.close();
  d.querySelector(".fechar").onclick = sair;
  d.onclose = () => { removeEventListener("hashchange", sair); d.remove(); botao.focus({ preventScroll: true }); };
  addEventListener("hashchange", sair);
  campo.oninput = () => {
    const tem = buscador(campo.value), escrito = simples(campo.value), linha = (id, nome, sub) => `<li><button type="button" data-acha="${id}"><span><b>${x(nome)}</b><small>${sub}</small></span>${SETA}</button></li>`;
    ul.innerHTML = tem ? [...Object.entries(UFS).filter(([uf, n]) => uf !== "DF" && (paraBusca(n).includes(` ${escrito}`) || escrito === uf.toLowerCase())).slice(0, 4).map(([uf, n]) => linha(uf, n, "estado")), ...procurar(CIDADES, campo.value, 12).map(([n, uf, ibge]) => linha(ibge, n, UFS[uf]))].join("") : "";
    d.querySelector("[role=status]").textContent = tem && !ul.children.length ? "Não achamos nenhum lugar com esse nome." : "";
  };
  ul.onclick = (e) => { const b = e.target.closest("[data-acha]"); if (b) { sair(); levar(b.dataset.acha); } };
  d.showModal();
  campo.focus();
}

// ---- Mandar para alguém ----
/** A imagem: o pedaço do mapa que está à vista, com o que as cores querem dizer e o número do lugar. */
async function mandar(botao) {
  botao.disabled = true;
  try {
    const { terra, sel, tema, el } = m, t = TEMAS[tema], W = 1080, k = W / el.clientWidth, topo = alto(), fim = el.clientHeight - baixo(), h = Math.min(1150, (fim - topo) * k), tela = q(":scope > canvas"), dpr = tela.width / el.clientWidth, n = valor(sel), ol = m.nivel < 2;
    await document.fonts.ready;
    const g = Object.assign(document.createElement("canvas"), { width: W, height: Math.round(150 + h + (ol ? 320 : 240)) }), c = g.getContext("2d"), letra = (peso, px, cor = "#1d1c1a") => { c.font = `${peso} ${px}px "Gabarito Variable", sans-serif`; c.fillStyle = cor; };
    /** O texto diminui até caber. */
    const dizer = (txt, x0, y, peso, px, largo, cor) => { for (let p = px; ; p -= 2) { letra(peso, p, cor); if (c.measureText(txt).width <= largo || p < 24) break; } c.fillText(txt, x0, y); };
    c.fillStyle = "#fff"; c.fillRect(0, 0, W, g.height);
    dizer(frase(), 48, 95, 650, 52, W - 96);
    const corta = [0, topo * dpr, el.clientWidth * dpr, (h / k) * dpr, 0, 140, W, h];
    c.save(); c.beginPath(); c.rect(0, 140, W, h); c.clip();
    if (m.ruas && m.nivel === 2) { const f = m.ruas.figura(), r = f.width / tela.width; c.drawImage(f, 0, corta[1] * r, f.width, corta[3] * r, ...corta.slice(4)); }
    c.drawImage(tela, ...corta); c.restore();
    let y = 140 + h + 28;
    if (ol) { const um = (W - 96 - 24) / 4; faixasDe(t, m.nivel ? "mun" : "uf").forEach((nome, i) => { c.fillStyle = clara(t.cor, TONS[i]); c.fillRect(48 + i * (um + 8), y, um, 22); dizer(nome, 48 + i * (um + 8), y + 58, 500, 30, um); }); y += 84; }
    const vale = n?.t ?? ""; letra(700, 64); const w = vale ? c.measureText(vale).width : 0;
    dizer(nomeDe(sel), 48, y + 52, 650, 56, W - 130 - w); letra(700, 64); c.fillText(vale, W - 48 - w, y + 54);
    dizer(oQueE(sel, n), 48, y + 98, 500, 34, W - 96, "#5f5b52");
    dizer(`Orçamento Brasileiro · orcamento.com.br${m.nivel === 2 ? " · © OpenStreetMap" : ""}`, 48, g.height - 36, 600, 32, W - 96, "#0d7a43");
    terra.redesenhar();
    await mandarFigura(g, `${frase()}.\n${nomeDe(sel)}: ${n ? n.t : oQueE(sel, n)}.\n\nMapa do dinheiro: ${SITE}/mapa/`.replaceAll("\u00a0", " "));
  } catch { abrirCartao("Não deu para fazer a imagem", "<p>Tente de novo. Se continuar, veja se o celular tem espaço livre.</p>", botao); } finally { botao.disabled = false; }
}

// ---- De onde vêm os números ----
function comoFizemos(tema, d) {
  const textos = {
    nota: [["O que é a nota", "É o IBDM, o índice do Orçamento Brasileiro. Junta 36 números públicos da vida na cidade, de três anos: da saúde, da escola, dos empregos, das casas e das ruas. Vai de 0 a 10."], ["A nota do estado", "É a da cidade do meio: metade das cidades tem nota maior, e metade, menor."]],
    origem: [["De onde vêm os números", "Cada prefeitura conta ao Tesouro Nacional o que recebeu e o que gastou. Somamos todas as de cada estado."], ["O que é o dinheiro de fora", "É o que o governo federal e o do estado passam para a prefeitura, mais o fundo das escolas, o Fundeb."]],
    saude: [["De onde vêm os números", "Cada prefeitura conta ao Tesouro Nacional quanto gastou em cada área. Somamos todas as de cada estado."], ["De onde sai esse dinheiro", "Uma parte é da prefeitura, e outra chega do governo federal e do estado. Aqui, as duas contam juntas."]],
    emendas: [["De onde vêm os números", `O Portal da Transparência e o Ministério da Saúde, do governo federal, dizem quem mandou cada emenda e quem recebeu. Somamos o que foi pago em ${d.emendas}.`], ["De quem é o rosto", "É de quem mandou mais dinheiro sozinho. As emendas de bancada e de comissão são de muitos políticos juntos, e por isso não têm rosto."], ["As fotos", "São da Câmara dos Deputados e do Senado Federal."]],
    obras: [["De onde vêm os números", `O Tribunal de Contas da União, o TCU, junta as obras paradas que recebem dinheiro do governo federal. A lista é de ${d.obras.em}.`], ["O que fica de fora", "As obras só com dinheiro da prefeitura ou do estado não estão nesta lista."]],
  };
  const pontos = { saude: [["Os postos e os hospitais", "São os do cadastro do Ministério da Saúde que pertencem à prefeitura, ao estado ou ao governo federal. O lugar no mapa é o que está no cadastro, e pode estar errado."]], educacao: [["As escolas", "São as públicas, do Catálogo de Escolas do Inep, de 2023. O lugar no mapa é o que está no catálogo, e pode estar errado."]] }[tema] ?? [];
  const contas = d.cidades[tema] ? [["Quantas cidades entraram", `${milhar(d.cidades[tema])}. As que faltam não tinham os números completos de ${d.ano}, ou eles podem ter erro.`]] : [];
  return [...(textos[tema] ?? textos.saude), ...pontos, ...contas, ["As ruas", "São do OpenStreetMap, um mapa feito por voluntários. Para desenhá-las, o aplicativo pede pela internet o pedaço que está na tela."]].map(([t, s]) => `<h3>${t}</h3><p>${x(s)}</p>`).join("");
}

// ---- Abrir ----
/** Abre o mapa. `c`, a cidade escolhida, pode não existir. */
export async function abrir([, tema = "", onde = ""], c, mostrar) {
  const aqui = location.hash, volta = /[?&](busca|volta)/.test(aqui), pediu = tema === "outra" || onde === "estados" ? "BR" : UFS[onde] || onde === "BR" || nomeDaCidade.has(onde) ? onde : "";
  const [d] = await esperar(Promise.all([arquivo("mapa", "brasil"), (async () => { malha ??= (await import("./malha.json")).default; })(), document.fonts.load('600 14px "Gabarito Variable"')]), mostrar);
  if (location.hash !== aqui) return;
  if (!d) return semDados({ de: "do mapa" }, mostrar, "Não deu para abrir o mapa");
  const novo = !m, trocouDeCidade = m && m.c?.ibge !== c?.ibge;
  if (novo) montar();
  const abaAgora = abaDoInicio() || (c ? "cidade" : "uniao");
  if (m.d !== d) { m.d = d; m.lista = m.escrito = ""; }
  m.c = c;
  m.caiu = false;
  const permitidos = temasDaVez(), querTema = permitidos.includes(tema) ? tema : permitidos.includes(m.tema) ? m.tema : "saude";
  await pintar({ nome: "Mapa", titulo: "Mapa do dinheiro", site: `${SITE}/mapa/`, html: `<main class="cheia mapa-inteiro cor-geral"><h1 class="so-leitor" tabindex="-1">Mapa do dinheiro</h1></main>`, ligar(tela) {
    tela.querySelector("main").append(m.el);
    q(".a-volta").innerHTML = volta ? botaoVoltar("#/inicio", "Início") : "";
    ligarVoltar(q(".a-volta"));
    m.el.classList.toggle("com-volta", volta);
    const tres = lugares(c, UFS);
    q(".abas").innerHTML = tres.length < 2 ? "" : tres.map((l) => `<button type="button" data-aba="${l.lugar}">${bandeira(l.lugar, c)}<span>${x(c.nome === UFS[c.uf] && l.lugar !== "uniao" ? (l.lugar === "cidade" ? "Cidade" : "Estado") : l.nome)}</span></button>`).join("");
    m.el.classList.toggle("sem-abas", tres.length < 2);
    m.lista = m.escrito = "";
    m.tema = querTema;
    trocarTema(querTema);
    m.terra.medida();
    medirFolha();
    // Quem volta encontra o mapa como deixou; quem chega pela primeira vez, ou por uma ligação, vai para o lugar pedido.
    if (pediu && (novo || pediu !== m.sel.id)) levar(pediu, { ms: 0 });
    else if (!pediu && (novo || trocouDeCidade || abaAgora !== m.aba)) levarNaAba(abaAgora, 0);
    m.aba = abaAgora;
  } }, mostrar);
}
