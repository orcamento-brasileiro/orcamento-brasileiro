// A resposta do ajudante, feita pelo programa com os mesmos dados das telas: a frase da pergunta (ou da área), o ano pedido e a tela que mostra tudo. Nenhum texto daqui vem de uma
// inteligência artificial, e número nenhum é escrito à mão: o modelo só escolheu o código (entende.js). Quem chama dá `arquivo` (dados.js) e `achar` (uma cidade do código do IBGE, ou uma do
// estado, pela sigla); dá para testar sozinho (teste/responde.test.js).
import { desenhoDaPergunta } from "./desenhos.js";
import { ondeAbre } from "./entende.js";
import { deUf, lugarDe, oBrasil } from "./lugar.js";
import { COMUNS } from "./sabe.js";
import { aCidade, escapar as x, primeiraFrase, rico, semMarcas, UFS } from "./texto.js";

const SITE = import.meta.env?.VITE_SITE || "https://orcamento.com.br";
const SETA = `<svg class="seta" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>`;
const r$ = (n) => `R$\u00a0${n}`;
/** As telas de um lugar: `k` é "c" (cidade), "e" (estado) ou "b" (o país). Brasília não tem governo de estado à parte. */
export function lugarDaResposta(k, onde, c, achar) {
  if (k === "b") return oBrasil;
  if (k === "c") return onde.lugar === "outra" ? lugarDe(`#/de/${onde.cidade.ibge}/tudo`, c, achar)[0] : lugarDe("#/inicio", c, achar)[0];
  return onde.lugar === "uf" ? lugarDe(`#/uf/${onde.uf}/tudo`, c, achar)[0] : lugarDe("#/estado/tudo", c, achar)[0];
}
const DONO = { c: (l) => (l.uf === "DF" ? "do governo do DF" : "da prefeitura"), e: () => "do governo do estado", b: () => "do governo federal" };
const nomeDe = (l) => (l.lugar === "estado" ? `o estado ${deUf(l.uf)}` : l.lugar === "brasil" ? "o governo federal" : aCidade(l.nome)), maiuscula = (t) => t[0].toUpperCase() + t.slice(1);
const cartao = (rota, nome, lugar, em_cima = "", id = "", cor = "geral") => `<a class="cartao-da-conversa cor-${cor}" href="${x(rota)}">${em_cima}<span class="abrir">${id === null ? "" : desenhoDaPergunta(id)}<b>${x(nome)}${lugar ? `<small>${x(lugar)}</small>` : ""}</b>${SETA}</span></a>`;
const barra = (n, de) => `<p class="grande"><span class="num p">${r$(n)}</span><span class="ao-lado">de cada ${r$(100)} ${de}</span></p><span class="cem"><i style="width:${n}%"></i></span>`;

/** A coluna de um ano do gráfico, dita com o nome dela: o que vem escrito no próprio gráfico ou no título logo acima. */
function daColuna(q, i, ano) {
  const b = q.b[i], v = `<b>${b.l.find(([a]) => Number(a) === ano)[1]}</b>`, antes = q.b.slice(0, i), [, porQuantos] = /^Ano a ano, (a cada .+)$/.exec(b.n ?? "") ?? [];
  const medida = porQuantos && antes.findLast((k) => k.t === "medida")?.n.replace(/, \d{4}$/, "");
  if (medida) return [`${medida} em ${ano}: ${v} ${porQuantos}.`];
  const nome = semMarcas([b.n, b.s].filter(Boolean).join(", ") || (antes.at(-1)?.t === "h" ? antes.at(-1).x : "")).replace(/,? ?ano a ano/i, "").replace(/,? \(em %\)$/, "");
  const tudo = JSON.stringify(q), sem = /sem descontar a inflação/.test(tudo), com = /descontada a inflação|inflação já descontada|corrigido pelo IPCA/.test(tudo);
  const inflacao = !/R\$/.test(v) || /infla|(?:dinheiro|reais) de 20/.test(nome) || sem === com ? "" : com ? "Já descontada a inflação." : "Em dinheiro da época, sem descontar a inflação.";
  return [`Em ${ano}: ${v}.`, [nome && `${nome}.`, inflacao].filter(Boolean).join(" ")];
}
/** O número de um ano, tirado do que a tela já mostra: a própria pergunta daquele ano (`anos`, o arquivo dos anos de antes) ou a coluna do ano no gráfico. null: não temos. */
export function noAnoPedido(q, ano, doArquivo, anos) {
  if (!ano || ano === doArquivo) return [q.r, ""];
  if (q.anos?.includes(ano) && anos?.[ano]?.[q.id]?.r?.length) return [anos[ano][q.id].r, `Em ${ano}. `];
  const i = (q.b ?? []).findIndex((k) => k.t === "anos" && k.l?.some(([a]) => Number(a) === ano));
  return i < 0 ? null : [daColuna(q, i, ano), ""];
}
/** Uma ou duas frases: a segunda só quando a primeira é curta demais para dizer alguma coisa. */
function emFrases(r) {
  // Como na tela: a frase que tem o número vem primeiro.
  const cheias = r.filter(Boolean), com = cheias.slice(0, 3).findIndex((t) => /\d/.test(semMarcas(primeiraFrase(t)))), [a, ...resto] = com > 0 ? [cheias[com], ...cheias.filter((_, i) => i !== com)] : cheias, t = a ? primeiraFrase(a) : "", sobra = a ? a.slice(t.length).trim() : "", mais = sobra || resto[0] || "";
  return [t, ...(semMarcas(t).length < 70 && mais ? [primeiraFrase(mais)] : [])].filter(Boolean).map((f) => rico(f, () => false));
}
/** As perguntas que moram dentro da de emendas: os três primeiros da lista certa dela. `soma`: a lista de quem mandou diz o cargo (`s`); a de para que serve, não. */
const DA_LISTA = { "emendas-quem": ["Quem mais mandou", (l) => l.s], "emendas-para-que": ["O dinheiro foi mais para", (l) => !l.s] };
function daLista(q, tema) {
  const [abre, serve] = DA_LISTA[tema] ?? [], l = serve && (q.b ?? []).find((b) => b.t === "lista" && b.l?.length && b.l.every((o) => o.n && o.v && !!serve(o)))?.l.slice(0, 3);
  return l && [`${abre}: ${l.map((o) => `${rico(semMarcas(o.n))} (<b>${x(o.v)}</b>)`).join(", ").replace(/, ([^,]*(?:,\d[^,]*)?)$/, " e $1")}.`];
}
/** A barra só entra quando a resposta fala dela: ao lado de uma taxa de homicídios, a parte do gasto seria outra conta. */
const daBarra = (frases, n) => new RegExp(`R\\$\\s${n}\\D+R\\$\\s100`).test(frases.join(" ").replace(/<[^>]*>/g, "").replaceAll("&nbsp;", " "));
/** Quando o lugar não tem o número pedido e a tela mostra outro, parecido: diz isso antes. */
const PARECIDO = { "ideb/e": "A nota das escolas do estado eu não tenho. Tenho quanto ele gasta por aluno:" };
/** A resposta de um tema num lugar: {texto, cartao, rota, p, nome}; null se ali não há esse número. */
async function doLugar(k, rotas, { onde, ano, tema }, c, { arquivo, achar }) {
  const l = lugarDaResposta(k, onde, c, achar);
  if (!l) return null;
  const [d, pilha] = await Promise.all([arquivo("tudo", l.ibge), arquivo("", l.ibge)]);
  if (!d && !pilha) return { rede: true };
  for (const rota of rotas) {
    const [tipo, id] = rota.split("/"), aberta = `${l.raiz}${rota}`;
    if (tipo === "area" && pilha?.abertas?.[id]) {
      const a = pilha.abertas[id], dentro = ano && ano !== pilha.ano ? (await arquivo("anos", l.ibge))?.[ano]?.[`dentro-${id}`]?.r : null;
      if (dentro?.length) return { texto: emFrases(dentro).map((t, i) => (i ? t : `Em ${ano}. ${t}`)), cartao: cartao(`${l.raiz}p/dentro-${id}`, `${a.nome}, ano a ano`, l.assina, "", id, a.cod), rota: `${l.raiz}p/dentro-${id}`, p: a.nome, lugar: l };
      return { texto: [`<b>${r$(a.n)}</b> de cada ${r$(100)} ${DONO[k](l)} vão para ${x(a.fala)}. Foram ${x(a.v)} em ${pilha.ano}.`, ...(ano && ano !== pilha.ano ? [`Para ${ano}, esse número eu não tenho.`] : [])], cartao: cartao(aberta, a.nome, l.assina, barra(a.n, DONO[k](l)), id, a.cod), rota: aberta, p: a.nome, diz: `Quanto vai para ${a.fala}`, lugar: l, fatos: [`${l.assina}. De cada R$ 100 ${DONO[k](l)}, R$ ${a.n} vão para ${a.fala}. Foram ${a.v} em ${pilha.ano}.`, d?.perguntas[`dentro-${id}`] && fatosDe(d.perguntas[`dentro-${id}`], l.assina, pilha.ano)].filter(Boolean).join("\n") };
    }
    const qual = tipo === "p" ? id : tipo === "cap" ? d?.capitulos.find((o) => o.id === id)?.q[0] : tipo === "emendas" ? "emendas" : null, q = qual && d?.perguntas[qual];
    if (q) {
      const ja = noAnoPedido(q, ano, d.ano, ano && q.anos?.includes(ano) ? await arquivo("anos", l.ibge) : null), solta = (q.b ?? []).find((b) => b.t === "p")?.x, r = q.r?.length ? q.r : solta ? [solta] : [];
      const area = pilha?.abertas?.[qual], lista = !ano && daLista(q, tema), frases = lista ? lista : ja && ja[0]?.length ? emFrases(ja[0]).map((t, i) => (i ? t : ja[1] + t)) : emFrases(r);
      return { texto: [...(PARECIDO[`${tema}/${k}`] ? [PARECIDO[`${tema}/${k}`]] : []), ...(ja ? [] : [`De ${ano}, esse número eu não tenho. O mais novo é este:`]), ...(frases.length ? frases : ["A resposta está nesta tela:"])], cartao: cartao(aberta, q.p, l.assina, area?.n && daBarra(frases, area.n) ? barra(area.n, DONO[k](l)) : "", qual, area?.cod), rota: aberta, p: q.p, lugar: l, fatos: ano && ano !== d.ano ? frases.map(semMarcas).join(" ").replace(/<[^>]*>/g, "") : fatosDe(q, l.assina, d.ano) };
    }
    if (tipo === "dinheiro" && pilha?.areas) {
      const tres = pilha.areas.filter((a) => a.id !== "outras").slice(0, 3);
      return { texto: [`De cada ${r$(100)} ${DONO[k](l)} em ${pilha.ano}, as maiores partes foram: ${tres.map((a) => `<b>${r$(a.n)}</b> em ${x(a.nome.toLowerCase())}`).join(", ").replace(/, ([^,]*)$/, " e $1")}.`], cartao: cartao(aberta, `Para onde vão os ${r$(100)}`, l.assina, "", "para-onde"), rota: aberta, p: "Para onde vai o dinheiro?", lugar: l, fatos: `${l.assina}, ${pilha.ano}. De cada R$ 100 ${DONO[k](l)}: ${pilha.areas.map((a) => `R$ ${a.n} em ${a.nome.toLowerCase()}`).join(", ")}.` };
    }
  }
  return null;
}
const rotasDe = (tema, k) => (tema.startsWith("b:") ? (k === "b" ? [`p/${tema.slice(2)}`] : []) : COMUNS[tema]?.[k] ?? []);
/** O que a tela de uma pergunta diz, em texto corrido, para o modelo de linguagem contar (modelo.js): a resposta inteira e os cinco primeiros de cada lista. */
function fatosDe(q, lugar, ano) {
  const l = (q.b ?? []).filter((b) => b.t === "lista" && b.l?.length).slice(0, 2).map((b) => `${semMarcas(b.n ?? b.s ?? "Lista")}: ${b.l.slice(0, 5).filter((o) => o.n && o.v).map((o) => `${semMarcas(o.n)}, ${o.v}`).join("; ")}.`);
  return [`${lugar}, ${ano}. ${q.p}`, ...(q.r ?? []), ...l].map(semMarcas).join("\n").slice(0, 1800);
}
/** O nome de um tema, para "Você quis dizer": o da pergunta que ele abre, com o lugar. null se não existe nesse lugar. */
export async function nomeDoTema(tema, onde, c, ferramentas) {
  if (/^n:/.test(tema)) return null;
  if (tema.startsWith("f:")) return FAZ[tema] ? [FAZ[tema][0], ""] : null;
  for (const k of ondeAbre(tema, onde.lugar, COMUNS)) { const o = await doLugar(k, rotasDe(tema, k), { onde }, c, ferramentas); if (o?.p) return [o.p, o.lugar.assina, o.diz]; }
  return null;
}
/** As telas entre as quais o modelo de linguagem escolhe (modelo.js), da mais à menos provável: [[nome, tema]…]. O modelo do aparelho lê pouco de cada vez, e a lista inteira não cabe. */
export async function telasPara(r, c, ferramentas, quantas = 14) {
  const achadas = [];
  for (const [tema] of [...r.temas.filter(([t]) => !t.startsWith("n:")).slice(0, quantas), ["para-onde"], ["f:ajuda"]]) {
    const n = await nomeDoTema(tema, { ...r.onde, lugar: r.onde.lugar === "duvida" ? "cidade" : r.onde.lugar }, c, ferramentas), nome = n && (n[2] ?? n[0]);
    if (nome && !achadas.some(([o, t]) => o === nome || t === tema)) achadas.push([nome, tema]);
  }
  return achadas;
}

// ---- O que ele faz ----
const MAPAS = ["saude", "educacao", "emendas", "obras"];
const FAZ = {
  "f:comparar": ["Comparar os lugares", (r) => [["Dá para comparar a sua cidade, o estado e o país neste assunto."], `#/comparar/${r.compara ?? "contas"}`, "Ver a comparação"]],
  "f:mapa": ["Abrir o mapa do Brasil", (r) => [["O mapa mostra o país, cada estado e cada cidade."], `#/mapa${MAPAS.includes(r.compara) ? `/${r.compara}` : ""}`, "Abrir o mapa"]],
  "f:guardadas": ["O que você guardou", () => [["As perguntas que você guardou ficam só no seu telefone."], "#/guardadas", "Ver o que guardei"]],
  "f:sugerir": ["Sugerir o orçamento", () => [[`Você divide os ${r$(100)} da prefeitura do seu jeito e manda para quem quiser.`], "#/sugerir", "Sugerir o orçamento"]],
  "f:apontar": ["Apontar um problema", () => [["O aplicativo deixa o texto pronto para você mandar à ouvidoria."], "#/apontar", "Apontar um problema"]],
  "f:avisos": ["Os avisos", () => [["Você escolhe se quer aviso de emenda nova e das contas do ano."], "#/avisos", "Mudar os avisos"]],
  "f:trocar": ["Trocar de cidade", () => [["Escolha a cidade que você quer acompanhar."], "#/cidade", "Escolher a cidade"]],
  "f:mandar": ["Mandar para alguém", () => null], "f:guardar": ["Guardar", () => null], "f:politico": ["Um político", () => null], "f:lugar": ["Um lugar", () => null], "f:ajuda": ["O que dá para perguntar", () => null],
};
const NAO_SEI = {
  "n:voto": ["<b>Eu não digo em quem votar.</b>", "Nem quem é melhor ou pior. Mostro o que cada político fez com as emendas, e você decide."],
  "n:pessoa": ["<b>Isso eu não respondo.</b>", "Não falo da vida de pessoas comuns. Só mostro dinheiro público e quem ocupa um cargo eleito."],
  "n:papo": ["<b>Oi! Pode perguntar.</b>", "Eu conto para onde vai o dinheiro público na sua cidade, no seu estado e no Brasil."],
  "n:fora": ["<b>Isso eu não sei.</b>", "Só sei de dinheiro público: o que entra, para onde vai e o que dá resultado."],
  "n:sem-dado": ["<b>Isso eu não sei.</b>", "Não tenho esse dado, e não vou inventar."],
};
export const AJUDA = ["Pergunte do seu jeito sobre a sua cidade, o estado, o Brasil ou outra cidade: saúde, escola, obra, dívida, salário, emenda.", "Também abro o mapa, comparo lugares, troco a cidade e guardo uma resposta."];
/** O que mostrar para o que foi entendido. `antes`: a última resposta com número, para "guarda isso" e "manda para alguém".
 *  Devolve {texto: [HTML], cartao, mais: [[nome, pergunta pronta]], opcoes: [[[nome, lugar], tema]], cidades: [cidade], trocar: cidade, guardar: resposta, rota, p, lugar}. */
export async function responder(r, c, ferramentas, antes = null) {
  const { arquivo, achar } = ferramentas, { onde } = r;
  if (r.faz === "nao") return { texto: NAO_SEI[r.tema] ?? NAO_SEI["n:sem-dado"], nao: true };
  if (onde.lugar === "duvida") return { texto: [`Qual ${x(onde.opcoes[0].nome)}? Há ${onde.opcoes.length === 2 ? "duas cidades" : "mais de uma cidade"} com esse nome.`], cidades: onde.opcoes.slice(0, 6) };
  if (r.faz === "opcoes") {
    const nomes = [];
    for (const [t] of r.temas.filter(([k]) => !k.startsWith("n:")).slice(0, 3)) { const n = await nomeDoTema(t, onde, c, ferramentas); if (n && !nomes.some(([o]) => o.join() === n.join())) nomes.push([n, t]); }
    return nomes.length ? { texto: ["Não tenho certeza do que você quis dizer. É uma destas?"], opcoes: nomes } : { texto: NAO_SEI["n:sem-dado"], nao: true };
  }
  const { tema } = r;
  if (tema === "f:ajuda") return { texto: AJUDA.map(x) };
  if (tema === "f:politico") return r.politico ? { texto: [`${x(r.politico.nome)}, ${x(r.politico.cargo.toLowerCase())}. A página mostra as emendas e para onde elas foram.`], cartao: cartao(`${SITE}/politicos/${r.politico.onde}/`, r.politico.nome, "Abre no site", "", "emendas", "emendas") } : { texto: ["De qual político? Escreva o nome inteiro."] };
  if (tema === "f:guardar") return antes ? { texto: [`Guardei: ${x(antes.p)}`], guardar: antes, cartao: cartao("#/guardadas", "O que você guardou", "", "", null) } : { texto: ["Ainda não há resposta para guardar. Pergunte primeiro."] };
  if (tema === "f:mandar") return antes ? { texto: ["Abra a resposta e toque em Mandar, no alto da tela."], cartao: cartao(antes.rota, antes.p, antes.lugar.assina) } : { texto: ["Ainda não há resposta para mandar. Pergunte primeiro."] };
  if (tema === "f:lugar") { const k = { estado: "e", uf: "e", brasil: "b" }[onde.lugar] ?? "c", l = lugarDaResposta(k, onde, c, achar); return l ? { texto: [`Tudo sobre ${x(nomeDe(l))} está aqui:`], cartao: cartao(l.indice, l.tudo, "", "", "para-onde") } : { texto: ["De que cidade? Escreva o nome dela."] }; }
  if (tema === "f:trocar" && onde.cidade && onde.lugar === "outra") return { texto: [`Quer acompanhar ${x(aCidade(onde.cidade.nome))} (${onde.cidade.uf}) no lugar ${c ? `de ${x(c.nome)}` : "do Brasil"}?`], trocar: onde.cidade };
  if (tema.startsWith("f:")) { const [texto, rota, nome] = FAZ[tema][1](r); return { texto, cartao: cartao(rota, nome, "", "", null) }; }
  // Um assunto. Sem o número no lugar pedido, diz isso antes de mostrar o de outro lugar.
  const lugares = ondeAbre(tema, onde.lugar, COMUNS), pedido = { cidade: "c", outra: "c", estado: "e", uf: "e", brasil: "b" }[onde.lugar];
  let achou = null, k = null;
  for (k of lugares) { achou = await doLugar(k, rotasDe(tema, k), r, c, ferramentas); if (achou) break; }
  if (achou?.rede) return { rede: true };
  if (!achou) return !c && lugares.includes("c") ? { texto: ["De que cidade? Escreva junto o nome dela, ou escolha a sua."], cartao: cartao("#/cidade", "Escolher a minha cidade", "") } : { texto: NAO_SEI["n:sem-dado"], nao: true };
  const outro = pedido && k !== pedido ? [`Esse número eu não tenho ${{ c: "da cidade", e: "do estado", b: "do país" }[pedido]}. Tenho o ${{ c: "da cidade", e: "do estado", b: "do governo federal" }[k]}:`] : [];
  const mais = [["c", "E na minha cidade?", !!c], ["e", "E no estado?", c && c.uf !== "DF"], ["b", "E no Brasil?", true]].filter(([o, , pode]) => pode && o !== k && rotasDe(tema, o).length).map(([, t]) => t);
  return { ...achou, texto: [...outro, ...achou.texto], mais: mais.slice(0, 2), tema };
}
