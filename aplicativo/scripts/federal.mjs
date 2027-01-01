// O que o aplicativo mostra do governo federal, sem abrir o site:
//
//     node --max-old-space-size=4000 scripts/federal.mjs <pasta>      # em menos de meio minuto
//
// Os arquivos são os mesmos da cidade (dados.mjs) e do estado (estados.mjs), com o nome "brasil": <pasta>/brasil.json, a pilha de R$ 100 e as áreas, e
// <pasta>/tudo/brasil.json, as perguntas. De onde elas vêm:
//   scripts/paginas.mjs      as páginas do site que já são feitas de perguntas (/divida, /juros, /defesa…), com os textos e os números delas;
//   scripts/federal/*.mjs    os assuntos que no site são uma busca, um mapa ou uma tabela grande (emendas, obras, salários…), um arquivo cada. E, para os dois, os nomes e
//                            a ordem (assuntos.mjs) e o que cada pergunta das páginas precisa para se explicar sozinha (ajustes.mjs).
//
// A medida é a das telas da cidade e do estado: o empenhado, sem a dívida trocada por dívida nova. Os dados são os do Explorer (site/public/data/explorer), que não têm
// o Congresso nem a Justiça. Para se um pedaço de página não foi reconhecido, se uma pergunta ficou sem assunto ou se uma soma não fecha.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { FALAS } from "../src/lugar.js";
import { curta, semMarcas } from "../src/texto.js";
import { contasDaArea, soma } from "./areas.mjs";
import { temContato, temCpf } from "./cpf.mjs";
import ajustesDe from "./federal/ajustes.mjs";
import { AREAS, CAPITULOS, CONTAS, DA_PAGINA, NOMES, O_RESTO, PAGINAS, POR_TIPO, ROTAS, TROCAS } from "./federal/assuntos.mjs";
import { lerPaginas } from "./paginas.mjs";
import { abrirSite } from "./site.mjs";

const [pastaDita] = process.argv.slice(2);
if (!pastaDita) throw new Error("diga a pasta: node --max-old-space-size=4000 scripts/federal.mjs <pasta>");
const pasta = resolve(pastaDita), raiz = (caminho) => fileURLToPath(new URL(`../../${caminho}`, import.meta.url)), ler = (caminho) => JSON.parse(readFileSync(raiz(caminho), "utf8"));
const site = await abrirSite(), { lib } = site, { moedaCurta, moedaExtenso } = await lib("formato"), { GLOSSARIO } = await lib("glossario"), { docEstados } = await lib("cidades");
const ANO = Math.min(...docEstados.cidades.map((e) => e.ano)), nf = (casas) => new Intl.NumberFormat("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas });

// ---- O gasto de cada ano, por área ----
/** A área de uma linha do orçamento. A função 28 ("Encargos especiais") junta coisas que não têm nada a ver: a dívida, o que vai para estados e cidades, o prejuízo do
 *  Banco Central, empréstimos. Aqui cada uma é uma. */
function areaDe({ funcao, subfuncao, acao, gnd }) {
  if (["841", "842"].includes(subfuncao)) return null;   // a dívida trocada por dívida nova
  if (["01", "02"].includes(funcao)) return "04";   // o pouco que o Executivo registra como Congresso e Justiça: não são eles, que não estão nesta conta
  if (funcao !== "28") return funcao;
  if (acao === "00RX") return "repasses";   // a parte de estados e cidades nos leilões do petróleo, que o orçamento pôs junto das indenizações
  if (["843", "844"].includes(subfuncao)) return "divida";
  if (acao === "0669") return "bc";
  if (acao === "0179") return "09";   // a pensão dos militares
  if (["845", "847"].includes(subfuncao) && !["00AF", "00NY"].includes(acao)) return "repasses";   // menos o fundo da habitação e a conta de luz
  return gnd === "5" ? "emprestimos" : "encargos";
}
function linhasDe(ano) {
  const d = ler(`site/public/data/explorer/${ano}.json`), i = Object.fromEntries(d.colunas.map((n, k) => [n, k]));
  return d.linhas.map((l) => ({ orgao: l[i.orgao], funcao: l[i.funcao], subfuncao: l[i.subfuncao], acao: l[i.acao], gnd: l[i.gnd], v: l[i.empenhado] })).map((l) => ({ ...l, area: areaDe(l) })).filter((l) => l.area && l.v);
}
const porAno = {}, emprestado = {}, linhas = linhasDe(ANO);
for (let ano = 2014; ano <= ANO; ano++) {
  const areas = {}, e = emprestado[ano] = {};
  for (const l of ano === ANO ? linhas : linhasDe(ano)) { areas[l.area] = (areas[l.area] ?? 0) + l.v; if (l.gnd === "5") e[l.area] = (e[l.area] ?? 0) + l.v; }
  porAno[ano] = { brasil: [soma(Object.values(areas)), areas] };
}
const [total, gasto] = porAno[ANO].brasil;

// ---- A pilha de R$ 100 ----
/** Os reais inteiros de cada parte, perto do valor exato dela em R$ 100, somando n: as pessoas somam o que veem. */
function inteiros(n, valores) {
  const exatos = valores.map((v) => (100 * v) / total), r = exatos.map(Math.floor), falta = n - soma(r);
  if (falta < 0 || falta > r.length) throw new Error(`não dá para repartir ${n} em ${exatos.map((e) => e.toFixed(2))}`);
  exatos.map((e, i) => [e - r[i], i]).sort((a, b) => b[0] - a[0]).slice(0, falta).forEach(([, i]) => r[i]++);
  return r;
}
const semArea = Object.keys(gasto).filter((cod) => !AREAS[cod]);
if (semArea.length) throw new Error(`diga o nome das áreas ${semArea.join(", ")} em scripts/federal/assuntos.mjs`);
const naPilha = Object.keys(AREAS).filter((cod) => AREAS[cod].pilha), resto = Object.keys(gasto).filter((cod) => !AREAS[cod].pilha && gasto[cod] > 0).sort((a, b) => gasto[b] - gasto[a]);
const reais = inteiros(100, [...naPilha.map((cod) => gasto[cod]), soma(resto.map((cod) => gasto[cod]))]), doResto = inteiros(reais.at(-1), resto.map((cod) => gasto[cod]));
const ordem = naPilha.map((cod, i) => [cod, reais[i]]).sort((a, b) => gasto[b[0]] - gasto[a[0]]);

const c = { ibge: "brasil", ano: ANO, hist: {} }, nomes = Object.fromEntries(Object.entries(AREAS).map(([cod, a]) => [cod, [a.id, a.fala, a.de, a.varios, a.cap, a.nome]]));
/** Mudou com os anos? A conta das cidades (areas.mjs), a partir do primeiro ano que dá para comparar, com o que esta área precisa dizer. */
function mudou(cod, n) {
  const a = AREAS[cod], contas = contasDaArea({ dono: FALAS.brasil, AREAS: nomes, parte: () => null, meioDe: () => null, moedaCurta, porAno: Object.fromEntries(Object.entries(porAno).filter(([ano]) => ano >= (a.desde ?? 0))), minimo: 0 }), r = a.semAnos ? null : contas.mudou(c, cod, n, new Set());
  if (!r) return null;
  const semEles = (ano) => (100 * ((porAno[ano].brasil[1][cod] ?? 0) - (emprestado[ano][cod] ?? 0))) / porAno[ano].brasil[0], [de, ate] = [semEles(2014), semEles(ANO)], real = (v) => `R$\u00a0${nf(2).format(v)}`;
  const notas = [r.nota, a.dosAnos, a.comEmprestimos && `Conta também os empréstimos, que têm de ser pagos de volta. Sem eles, foi de ${real(de)} em 2014 para ${real(ate)} em ${ANO}.`];
  return { ...r, ...(a.frase ? { frase: a.frase[0], curta: a.frase[1] } : {}), nota: notas.filter(Boolean).join(" ") };
}
/** Em que gasta: as partes de scripts/federal/assuntos.mjs, e o que sobrou junto. Da área que leva menos de R$ 10, em reais do ano: em R$ 6, cada parte erraria muito. */
function partesDe(cod, n) {
  const dela = linhas.filter((l) => l.area === cod), suas = AREAS[cod].partes, partes = suas ?? POR_TIPO.filter(([, serve]) => dela.some(serve)), { outros = suas ? "Outros gastos" : O_RESTO } = AREAS[cod], valor = partes.map(() => 0);
  let sobra = 0;
  for (const l of dela) { const i = partes.findIndex(([, serve]) => serve(l)); if (i < 0) sobra += l.v; else valor[i] += l.v; }
  const vazia = partes.find((_, i) => !(valor[i] > 0));
  if (vazia) throw new Error(`"${vazia[0]}" não tem gasto em ${ANO}`);
  const todas = [...partes.map(([nome], i) => ({ nome, v: valor[i] })), ...(sobra > 0 ? [{ nome: outros, v: sobra }] : [])];
  if (todas.length < 2) return [];
  if (n < 10) return todas.sort((a, b) => b.v - a.v).map((p) => ({ nome: p.nome, v: moedaCurta(p.v), p: Math.round((1000 * p.v) / soma(valor.concat(sobra))) / 10 }));
  const em = inteiros(n, todas.map((p) => p.v));
  if (em.includes(0)) throw new Error(`"${todas[em.indexOf(0)].nome}" dá menos de R$ 1: junte com outra parte`);
  return todas.map((p, i) => ({ nome: p.nome, n: em[i] })).sort((a, b) => b.n - a.n);
}

// ---- As perguntas ----
const { docJuros } = await lib("juros"), { mesCurto, mesExtenso } = await lib("divida-federal");
/** A Selic e a inflação: no site, um gráfico com um ponto por mês. Aqui, o fim de cada ano, e os extremos que ficam no meio deles. */
function selicEInflacao() {
  const { meses, selic, ipca12 } = docJuros, ultimo = ipca12.findLastIndex((v) => v !== null), ditos = ipca12.slice(0, ultimo + 1), por = (v) => `${nf(1).format(v)}% em ${mesExtenso(meses[ditos.indexOf(v)])}`;
  return [
    { t: "tabela", c: ["Fim do ano", "Selic", "Inflação"], l: meses.flatMap((m, i) => (i <= ultimo && (m.endsWith("-12") || i === ultimo) ? [[m.endsWith("-12") ? m.slice(0, 4) : mesCurto(m), `${nf(2).format(selic[i])}%`, `${nf(1).format(ipca12[i])}%`]] : [])) },
    { t: "nota", x: `No meio dos anos, a inflação foi de ${por(Math.min(...ditos))} a ${por(Math.max(...ditos))}.` },
  ];
}
const paginas = [];
for (const [pre, caminho] of PAGINAS) paginas.push({ pre, caminho: `/${caminho}/`, html: await site.pagina(caminho) });
const lidas = lerPaginas(paginas, { rotas: ROTAS, figuras: { "juros-acompanha": selicEInflacao() }, trocas: TROCAS, ajustes: ajustesDe({ ano: ANO, total, defesa: gasto["05"], ler, moedaCurta, moedaExtenso }) });
if (lidas.estranhos.length) throw new Error(`não reconheci nas páginas do governo federal\n${lidas.estranhos.slice(0, 12).join("\n")}`);
const perguntas = { ...lidas.perguntas }, deArquivo = {}, faltam = [];
for (const [id, p] of Object.entries(NOMES)) { if (!perguntas[id]) throw new Error(`a pergunta ${id} não existe mais: tire de NOMES`); perguntas[id] = { ...perguntas[id], p }; }
for (const [pre, { q, fontes, contas }] of Object.entries(lidas.paginas)) {
  // O que foi calculado por nós, como a página diz no fim. As regras de cada dinheiro do crédito são de uma pergunta só.
  const nossas = contas.filter((t) => { const regras = t.startsWith("As regras de onde vem o dinheiro: "); if (regras) (perguntas["credito-de-onde"].m ??= []).push(t); return !regras; }).join(" ");
  const ditas = (CONTAS[pre] ?? []).reduce((t, [de, para]) => { if (!t.includes(de)) throw new Error(`/${pre}: o fim da página não diz mais "${de}": reveja CONTAS`); return t.replace(de, para); }, nossas);
  for (const id of q) perguntas[id] = { ...perguntas[id], f: [`Fonte: ${fontes.map((t) => t.replace(/[.;]$/, "")).join("; ")}.`, ditas].filter(Boolean).join(" ") };
}
for (const nome of new Set(CAPITULOS.flatMap((k) => k.de ?? []))) {
  const arquivo = new URL(`./federal/${nome}.mjs`, import.meta.url);
  if (!existsSync(arquivo)) { faltam.push(nome); continue; }
  deArquivo[nome] = await (await import(arquivo)).default({ lib, ler, moedaCurta, moedaExtenso, nf, ano: ANO, linhas, gasto, total, porAno });
  for (const q of deArquivo[nome]) { if (perguntas[q.id]) throw new Error(`duas perguntas com o nome ${q.id}`); perguntas[q.id] = q; }
}
const capitulos = CAPITULOS.map(({ id, n, k, s, paginas: ps = [], de = [], q = [], a }) => {
  const daqui = [...q, ...ps.flatMap((p) => lidas.paginas[p].q), ...de.flatMap((nome) => (deArquivo[nome] ?? []).filter((x) => (x.cap ?? id) === id).map((x) => x.id))];
  return { id, n, k, s, q: [...new Set(daqui)].filter((x) => perguntas[x]), a };
}).filter((k) => k.q.length);
const postas = new Set(capitulos.flatMap((k) => k.q)), soltas = Object.keys(perguntas).filter((id) => !postas.has(id));
if (soltas.length) throw new Error(`diga em que assunto ficam as perguntas ${soltas.join(", ")}`);
// "PIB" tem explicação: na primeira vez que aparece, a palavra abre o que ela quer dizer.
for (const q of Object.values(perguntas)) {
  if (JSON.stringify(q).includes("<g pib>")) continue;
  const marcar = (t) => t.replace(/(?<![\w<>])PIB(?![\w<])/, "<g pib>PIB</g>"), i = q.r.findIndex((t) => marcar(t) !== t), b = q.b.find((k) => ["p", "nota"].includes(k.t) && marcar(k.x) !== k.x);
  if (i >= 0) q.r = q.r.with(i, marcar(q.r[i])); else if (b) b.x = marcar(b.x);
}

// ---- As telas das áreas ----
/** Uma frase da resposta, a segunda ou a terceira: a primeira às vezes é só "Não toda". */
function daFrase(q, qual) {
  const frases = semMarcas(q.r.join(" ")).split(/(?<=[a-zà-ú\d%]\.)\s+(?=[A-ZÀ-Ú])/), f = typeof qual === "function" ? qual(q) : [qual].flat().map((k) => frases[k - 1] ?? "").filter(Boolean).join(" ");
  if (!f) throw new Error(`${q.id} não tem a frase ${qual}`);
  return semMarcas(f).replace(/\.$/, "");
}
function abrirArea(cod, n) {
  const a = AREAS[cod], lista = [], por = (id, p, tipo, r) => r && lista.push({ id, p, prox: p.charAt(0).toLowerCase() + p.slice(1), tipo, ...r });
  for (const [id, p, frase] of DA_PAGINA[cod] ?? []) {
    if (typeof p === "object") { por(id, p.p, "lugar", p); continue; }   // abre na cidade ou no estado de quem usa
    if (!perguntas[id]) { if (!faltam.length) throw new Error(`a área ${a.nome} aponta para ${id}, que não existe`); continue; }
    por(id, p ?? perguntas[id].p, "pagina", { curta: frase ? daFrase(perguntas[id], frase) : curta(perguntas[id]) });
  }
  por("mudou", "Mudou com os anos?", "mudou", mudou(cod, n));
  const k = capitulos.find((x) => x.id === a.cap);
  return { cod: a.cor ?? cod, nome: a.nome, fala: a.fala, de: a.de, n, v: `R$\u00a0${moedaExtenso(gasto[cod]).replace(/^R\$\s/, "")}`, ...(n ? {} : { texto: "menos de R$\u00a01" }), partes: partesDe(cod, n), ...(a.nota ? { nota: a.nota } : {}), perguntas: lista, a: k?.a ?? "/explorer/", ...(k?.q.some((id) => !(DA_PAGINA[cod] ?? []).some(([q]) => q === id)) ? { cap: a.cap, mais: a.mais ?? `Mais sobre ${a.fala}` } : {}) };
}
const linha = (cod, n) => ({ cod: AREAS[cod].cor ?? cod, id: AREAS[cod].id, nome: AREAS[cod].nome, n, ...(n ? {} : { texto: "menos de R$\u00a01" }) });
const doc = {
  ibge: "brasil", ano: ANO,
  areas: [...ordem.map(([cod, n]) => ({ ...linha(cod, n), sub: AREAS[cod].sub })), { cod: "outras", id: "outras", nome: "Outras áreas", sub: "", n: reais.at(-1) }],
  outras: resto.map((cod, i) => ({ ...linha(cod, doResto[i]), v: moedaCurta(gasto[cod]) })),
  semConta: "O Congresso, a Justiça e o Ministério Público não estão nesta conta.",
  abertas: Object.fromEntries([...ordem, ...resto.map((cod, i) => [cod, doResto[i]])].map(([cod, n]) => [AREAS[cod].id, abrirArea(cod, n)])),
};
if (soma(doc.areas.map((a) => a.n)) !== 100 || soma(doc.outras.map((a) => a.n)) !== doc.areas.at(-1).n) throw new Error("as áreas não somam 100");

// ---- Conferir e gravar ----
globalThis.location ??= { hash: "" };   // pecas.js é da tela
globalThis.addEventListener ??= () => {};
const TIPOS = new Set((await import("../src/pecas.js")).TIPOS), termos = new Set(GLOSSARIO.map((g) => g.id)), telas = new Set(["/", ...Object.keys(perguntas).map((id) => `#/p/${id}`), ...capitulos.map((k) => `#/cap/${k.id}`)]);
/** Um número que não deu certo vira "null" no arquivo, e um campo que falta some: por isso a conferência é antes de virar texto. */
function inteira(x, onde) {
  if (x === undefined || Number.isNaN(x) || x === Infinity || x === -Infinity) throw new Error(`${onde}: sobrou um valor vazio`);
  if (Array.isArray(x)) x.forEach((v, i) => inteira(v, `${onde}[${i}]`));
  else if (x && typeof x === "object") for (const [k, v] of Object.entries(x)) { inteira(v, `${onde}.${k}`); if (k === "p" && typeof v === "number" && !(v >= 0 && v <= 100)) throw new Error(`${onde}: a barra passa do tamanho (${v})`); }
}
inteira(doc, "brasil");
for (const q of Object.values(perguntas)) {
  inteira(q, q.id);
  const texto = JSON.stringify(q);
  if (!q.p || !Array.isArray(q.r) || !Array.isArray(q.b) || !(q.r.length || q.b.length)) throw new Error(`${q.id}: falta a pergunta ou a resposta`);
  for (const b of q.b) if (!TIPOS.has(b.t)) throw new Error(`${q.id}: o aplicativo não conhece a peça "${b.t}"`);
  for (const b of q.b) if (["lista", "partes"].includes(b.t)) for (const l of b.l) if (!l.n || !(l.v || l.s)) throw new Error(`${q.id}: uma linha sem nome ou sem valor: ${JSON.stringify(l)}`);
  const colado = /[a-zà-ú]{2}(?:R\$|\d{2},)|%[a-zà-ú]/.exec(texto.replace(/<[^>]+>/g, " "));
  if (colado) throw new Error(`${q.id}: um número colado numa palavra: ${colado[0]}`);
  for (const [, slug] of texto.matchAll(/<g ([\w-]+)>/g)) if (!termos.has(slug)) throw new Error(`${q.id}: "${slug}" não está no glossário`);
  for (const [, onde] of texto.matchAll(/<r (#\/[^>]+)>/g)) if (!telas.has(onde) && !(faltam.length && onde.startsWith("#/cap/"))) throw new Error(`${q.id}: a tela ${onde} não existe`);
  if (/undefined|NaN|\[object/.test(texto)) throw new Error(`${q.id}: sobrou um valor vazio: ${/.{60}(?:undefined|NaN|\[object).{20}/.exec(texto)?.[0]}`);
}
const como = [
  `As contas são as do governo federal em ${ANO}: o dinheiro já reservado para pagar cada gasto, a mesma medida usada para as cidades e os estados.`,
  "Não entra a dívida antiga trocada por dívida nova, que só muda de data.",
  "O Congresso, a Justiça e o Ministério Público não estão nesta conta: os dados são os do Portal da Transparência, que só mostra o Executivo.",
  "O que ele repassa aparece de novo na conta do estado e da cidade. Por isso os três não se somam.",
];
mkdirSync(`${pasta}/tudo`, { recursive: true });
let bytes = 0;
for (const [onde, dado] of [["brasil", doc], ["tudo/brasil", { ibge: "brasil", ano: ANO, pop: docEstados.cidades.reduce((s, e) => s + e.pop, 0), n: { emendas: 0, empresas: 0, com: 0, sem: 0, contratos: 0 }, capitulos, perguntas, como }]]) {
  if (temCpf(dado)) throw new Error(`sobrou um CPF em ${onde}`);
  if (temContato(dado)) throw new Error(`sobrou o telefone ou o e-mail de alguém em ${onde}`);
  const texto = JSON.stringify(dado);
  bytes += Buffer.byteLength(texto);
  writeFileSync(`${pasta}/${onde}.json`, texto);
}
console.log(`${doc.areas.map((a) => `${a.nome} ${a.n}`).join(" · ")}`);
console.log(`${Object.keys(perguntas).length} perguntas em ${capitulos.length} assuntos, ${(bytes / 1e6).toFixed(1)} MB; ${lidas.fora.filter((t) => semMarcas(t) !== "…" && !t.includes("…")).length} ligações para páginas que não estão no aplicativo`);
if (faltam.length) console.log(`  ATENÇÃO: faltam scripts/federal/${faltam.join(".mjs, scripts/federal/")}.mjs`);
await site.fechar();
process.exit(0);
