// O que o aplicativo mostra de cada estado e de Brasília, sem abrir o site:
//
//     node --max-old-space-size=6000 scripts/estados.mjs <pasta>           # os 26 estados e o DF, em menos de um minuto
//     node --max-old-space-size=6000 scripts/estados.mjs <pasta> SP DF     # só estes
//
// Os arquivos são os mesmos da cidade (dados.mjs), com o código do estado no IBGE: <pasta>/35.json, <pasta>/tudo/35.json e <pasta>/anos/35.json.
// Brasília é cidade e estado: o arquivo dela tem o código da cidade e junta as duas páginas do site. Ela não é comparada com ninguém.
//
// Para se um pedaço da página não foi reconhecido ou se um texto ficou para trás: o que o site mostra, o aplicativo mostra.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { gunzipSync } from "node:zlib";
import { FALAS } from "../src/lugar.js";
import { curta } from "../src/texto.js";
import { AREAS as DA_CIDADE, contasDaArea, juntar, maiuscula, parte as parteDaCidade, repartir, soma } from "./areas.mjs";
import { converter, faltando } from "./converter.mjs";
import { temContato, temCpf } from "./cpf.mjs";
import { emTudo, igualar, lapidar } from "./lapidar.mjs";
import { abrirSite } from "./site.mjs";
import { BRUTAS, cobrou, coluna, DEDUCOES, queSomam, TRIBUTOS } from "./somar.mjs";

const [pastaDita, ...so] = process.argv.slice(2);
if (!pastaDita) throw new Error("diga a pasta: node --max-old-space-size=6000 scripts/estados.mjs <pasta> [siglas dos estados]");
const pasta = resolve(pastaDita), BRASILIA = 5300108;

// ---- As palavras ----
/** O que muda em relação às áreas da cidade (areas.mjs): [endereço, como se fala dela, "da…", mais de uma coisa?, o capítulo com outros números, o nome]. */
const AREAS = {
  ...DA_CIDADE,
  "01": ["assembleia", "a Assembleia e o Tribunal de Contas", "da Assembleia e do Tribunal de Contas", 1, "servidores", "Assembleia e Tribunal de Contas"],
  "02": ["justica", "a Justiça", "da Justiça", 0, "servidores", "Justiça"],
  "03": ["promotores", "o Ministério Público e a Defensoria", "do Ministério Público e da Defensoria", 1, "servidores", "Ministério Público e Defensoria"],
  "04": ["administracao", "a administração", "da administração", 0, "servidores", "Administração"],
  15: ["ruas", "obras nas cidades", "de obras nas cidades", 1, null, "Obras nas cidades"],
  26: ["transporte", "estradas e transporte", "de estradas e transporte", 1, null, "Estradas e transporte"],
  28: ["dividas", "dívidas e repasses", "de dívidas e repasses", 1, "contas", "Dívidas e repasses"],
};
const AREAS_DF = { ...AREAS, "01": ["assembleia", "a Câmara Legislativa e o Tribunal de Contas", "da Câmara Legislativa e do Tribunal de Contas", 1, "servidores", "Câmara Legislativa e Tribunal de Contas"], 15: [...DA_CIDADE[15].slice(0, 4), null, "Ruas, praças e obras"] };
const SUB = {   // duas ou três palavras: a linha é estreita
  "09": "aposentados e pensionistas", 10: "hospitais e remédios", 12: "escolas e universidades", "06": "polícias e bombeiros", 28: "juros e empréstimos", "02": "juízes e fóruns", "03": "promotores e defensores",
  "04": "funcionamento do governo", "01": "deputados e quem fiscaliza", 26: "estradas, trens e metrô", 14: "presídios e direitos", 15: "asfalto e praças",
};
/** As perguntas da página que abrem dentro de uma área. */
const DA_PAGINA = { "01": ["emendas-estaduais"], "02": ["teto"], "03": ["teto"], "04": ["pessoal", "transparencia"], "06": ["seguranca"], "09": ["previdencia"], 10: ["saude", "precos"], 12: ["educacao"], 17: ["saneamento"], 28: ["divida", "capag"] };
/** Os pedaços de uma área que na conta do estado são outra coisa. */
const PARTES = {
  "01.031": ["Trabalho dos deputados", "trabalho dos deputados"], "01.032": ["Tribunal de Contas", "Tribunal de Contas"], "02.062": ["Defesa do estado nos processos", "defesa nos processos"], "03.092": ["Defesa do estado nos processos", "defesa nos processos"],
  "04.122": ["Funcionamento do governo", "funcionamento"], "06.181": ["Policiamento", "policiamento"], "06.183": ["Investigação e informação", "informação"], "14.421": ["Presídios", "presídios"],
};
const parte = (cod) => PARTES[cod] ?? parteDaCidade(cod);

/** Os assuntos, na ordem do aplicativo, e as perguntas da página de cada um. */
const CAPITULOS = [
  ["para-onde", "Para onde vai o dinheiro", "Para onde vai", "Cada área, com o que se gasta e o que mudou com os anos", ["areas", "com-o-que", "dentro", "evolucao"]],
  ["contas", "As contas fecham?", "Contas e dívida", "O que entrou, o que sobrou ou faltou e a dívida", ["receitas", "impostos", "divida", "capag", "ano-atual"]],
  ["emendas", "Emendas dos políticos", "Emendas", "O dinheiro que deputados e senadores mandam", ["emendas", "emendas-estaduais"]],
  ["servidores", "Servidores", "Servidores", "Os salários, as aposentadorias, o teto e o portal", ["pessoal", "previdencia", "teto", "transparencia"]],
  ["compras", "Compras e contratos", "Compras e contratos", "Os contratos e o preço dos remédios", ["contratos", "precos"]],
  ["saude", "Saúde", "Saúde", "", ["saude"]],
  ["educacao", "Educação", "Educação", "", ["educacao"]],
  ["seguranca-g", "Segurança, água e esgoto", "Segurança e água", "Homicídios e saneamento", ["seguranca", "saneamento"]],
  ["uniao", "O governo federal aqui", "Governo federal aqui", "O imposto que sai, o que volta e as obras paradas", ["saiu-voltou", "beneficios", "ir", "federal-aqui", "obras-paradas"]],
  ["empresas", "As empresas", "As empresas", "Quem deve à União e quem pegou empréstimo", ["divida-ativa", "bndes"]],
  ["cidades", "As cidades", "As cidades", "", ["cidades"]],
  ["nota-da-cidade", "A nota da cidade", "Nota da cidade", "", ["ibdm"]],
  ["avisos", "Avisos", "Avisos", "", ["avisos"]],
];

/** As perguntas que todo estado tem. Sem uma delas, a página do site mudou de forma e o que falta passaria despercebido. */
const SEMPRE = ["areas", "com-o-que", "evolucao", "receitas", "impostos", "divida", "capag", "emendas", "pessoal", "previdencia", "transparencia", "contratos", "saude", "educacao", "seguranca", "saneamento", "saiu-voltou", "obras-paradas"];

/** As frases da página em palavras comuns, com o número na frente (os moldes de src/texto.js). Os números não mudam. */
const FRASES = [
  [/^(\d{4}), num mês típico · acima do teto: ([\d,]+%)/, "Num mês típico de $1, $2 receberam acima do teto"], [/^somou$/, "no ano"],
  [/([a-zà-ú])\((?=\d)/g, "$1 ("], [/([a-zà-ú])\.(?=O valor por morador)/g, "$1. "], ["não inclui despesas intraorçamentárias", "não inclui o que um órgão do governo paga a outro"], [/A Assembleia Proíbe/g, "A Assembleia proíbe"],
  [/\b([Aa]) (<g mediana>)?mediana(<\/g>)? dos estados é (?=R\$)/g, (_, a, g = "", f = "") => `${a === "A" ? "No" : "no"} ${g}estado do meio${f}, são `], [/\ba (<g mediana>)?mediana(<\/g>)? dos estados com fundo próprio/g, "o $1estado do meio$2 entre os que têm fundo próprio"],
  [/Mediana calculada entre os (\d+) estados/g, "O estado do meio sai da conta com os $1 estados"], [/entre os estados, quantas têm/g, "entre os estados, quantos têm"], [/^O limite, \d+%\. – Sem dívida líquida: o caixa/, "Nos anos sem número, não havia dívida líquida: o caixa"],
  [/\bda (<g mediana>)?mediana(<\/g>)? dos estados/g, "do $1estado do meio$2"], [/\ba (<g mediana>)?mediana(<\/g>)? dos estados/g, "o $1estado do meio$2"],
  [/do que chega aos estados/g, "do que chega ao estado do meio"],
  [/^Em (\d{4}), o (?:governo d[eoa]|Governo do) .+? gastou <b>(R\$\s[\d.,]+) por aluno<\/b> (das escolas .+?) \(([\d.]+ alunos)\)\.(.*)$/, "<b>$2 por aluno</b> $3 em $1.$5 As escolas têm $4."],
  [/^Em (\d{4}), (o [Gg]overno .+?) (<g empenho>comprometeu<\/g>) <b>([^<]+)<\/b> em gastos, <b>([^<]+)<\/b>\./, "<b>$4</b> foi o que $2 $3 em gastos em $1, $5."],
  [/^Em (\d{4} e \d{4}), morreram <b>([\d.]+ bebês)<\/b> (de mães que moram .+?): <b>([\d.,]+) a cada mil nascidos<\/b>(?:, (.+?))?\.$/, (_, anos, total, maes, taxa, lado) => `<b>${taxa} bebês</b> morreram a cada mil nascidos em ${anos}.${lado ? ` É ${lado}.` : ""} No total, foram ${total} ${maes}.`],
  [/^Em (\d{4}), <b>([\d.]+ moradores)<\/b> foram vítimas de homicídio: <b>([\d.,]+) a cada 100\smil<\/b>(?:, (.+?))?\.$/, (_, ano, total, taxa, lado) => `<b>${taxa} moradores</b> de cada 100 mil foram vítimas de homicídio em ${ano}.${lado ? ` É ${lado}.` : ""} No total, foram ${total}.`],
  [/(o gasto caiu <b>[^<]+<\/b>) acima da inflação\./, "$1, já descontada a inflação."],
  [/^Sim: (<b>[\d.]+ obras?<\/b>)/, "$1"], [/^(Em \d{4}), até agora, (.+?) (pagou|indicaram) <b>/, "$1, $2 já $3 <b>"], [/^(No fim de \d{4}), devia /, "$1, o governo devia "],
];
/** Brasília não tem prefeitura, Assembleia nem governo estadual: tem o governo do DF e a Câmara Legislativa. As frases que só valem para um estado vêm primeiro. */
const NO_DF = [
  [" também é paga pelas prefeituras e pela União", " também é paga pela União"], [/Foram R\$\s0 para as prefeituras do estado, (.+?) para o governo estadual/, "Foram $1 para o governo do DF"], ["de quem mora em cada cidade do estado", "de quem mora no DF"], [", somando as cidades do estado", ""],
  ["que a prefeitura declara", "que o governo do DF declara"], ["Quanto chega de Brasília em emendas?", "Quanto chega em emendas do Congresso?"],
  [/\bgoverno do (?:estado|Distrito Federal)\b/g, "governo do DF"], [/(?<=o )Governo do (?:estado|Distrito Federal)\b/g, "governo do DF"], [/\bGoverno do (?:estado|Distrito Federal)\b/g, "Governo do DF"],
  [/\bgoverno estadual\b/g, "governo do DF"], ["pelo próprio estado", "pelo próprio governo do DF"], [/\bdeputados estaduais\b/g, "deputados distritais"], ["outros órgãos estaduais", "outros órgãos do DF"], [/\bAssembleia(?: Legislativa)?\b/g, "Câmara Legislativa"],
  [/\bno estado do Distrito Federal\b/g, "no DF"], [/\bno estado\b(?! d[aeo]\b)/g, "no DF"], [/\bdo estado\b(?! d[aeo]\b)/g, "do DF"], [/\bo estado (?=teria|gasta)/g, "o governo do DF "],
];
const SO_DE_ESTADO = /Assembleia|[Pp]refeitura|governo estadual|no DF d[aeo]\b|\bcidades? do DF|\b[dn]?o estado\b(?! d[aeo]\b)/;
/** As trocas de Brasília em tudo, menos no nome das linhas de uma lista: o da obra e o do contrato são texto do órgão. */
const noDF = (v) => (Array.isArray(v) ? v.map(noDF) : v?.t === "lista" ? { ...v, l: v.l.map(({ n, ...l }) => ({ n, ...noDF(l) })) } : v && typeof v === "object" ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, noDF(x)])) : typeof v === "string" ? NO_DF.reduce((s, [de, para]) => s.replace(de, para), v) : v);
function conferirDF(v, onde) {
  if (typeof v === "string") { if (SO_DE_ESTADO.test(v)) throw new Error(`Brasília fala como estado em ${onde}: ${v.slice(0, 300)}`); return; }
  if (v && typeof v === "object") for (const [k, x] of Object.entries(v)) if (!(v.v !== undefined && k === "n") && k !== "id") conferirDF(x, `${onde}.${k}`);
}
/** O que a página chama pelo nome do orçamento. Nas emendas federais, "encargos especiais" é a emenda Pix, e não dívida. */
const DAS_EMENDAS = { emendas: { "Encargos especiais": "Sem área definida (emenda Pix)" }, "emendas-estaduais": { "Encargos especiais": "Repasse direto" } }, NAS_DUAS = { "Desporto e lazer": "Esporte e lazer", "Múltiplo": "Várias áreas" };
const LEGENDA = /^O limite, \d+%\.$|^por morador, e o total ao lado$/;   // o que explicava uma linha ou uma coluna do desenho do site

const site = await abrirSite(), { lib, peca } = site;
const { docCidades, docEstados, medianaDa, NOMES_UF, porPessoa } = await lib("cidades"), { anosDe, fichaDe, pacoteDe } = await lib("ficha"), html = await lib("ficha-html"), { avisosDe } = await lib("avisos"), { moedaCurta, moedaExtenso } = await lib("formato"), { GLOSSARIO } = await lib("glossario");
const nf = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 }), reais = (v) => `R$\u00a0${nf.format(v)}`;

function ler(pagina, onde) {
  const { estranhos, fora, solto, glossario, ...dados } = converter(pagina, "cartoes");
  if (estranhos.length) throw new Error(`${onde}: não reconheci na página\n${estranhos.slice(0, 5).join("\n")}`);
  for (const slug of Object.keys(glossario)) if (!GLOSSARIO.some((g) => g.id === slug)) throw new Error(`${onde}: "${slug}" não está no glossário`);
  return { dados, fora };
}
/** A página inteira, sem nada para trás. */
async function pagina(qual, props, onde) {
  const inteira = await peca(qual, props), comeco = inteira.search(/<div class="(?:[^"]* )?parte[ "]/);
  if (comeco < 0) throw new Error(`${onde}: não achei onde as perguntas começam`);
  const { dados, fora } = ler(inteira, onde), faltam = faltando(inteira.slice(comeco), dados, fora);
  if (faltam.length) throw new Error(`${onde}: ficou para trás\n${faltam.slice(0, 5).join("\n")}`);
  return dados;
}

/** Entrou, saiu e o que sobrou, com o tamanho da diferença em cada R$ 100. Vale para todos os anos; no mais novo, tem de dar igual aos três números do alto da página. */
function contaDe({ contas: k, pop }, q) {
  if (!k || /parece errada|declarou que recebeu só/.test(q.r[0])) return null;
  const dif = Math.abs(k.saldo), n = Math.round((100 * dif) / k.receita), sobrou = k.saldo >= 0;
  return { t: "conta", l: [
    { n: `Recebeu em ${k.ano}`, v: moedaCurta(k.receita), s: `${reais(k.receita / pop)} por morador`, cor: "entrou" }, { n: "Gastou", v: moedaCurta(k.despesa), s: `${reais(k.despesa / pop)} por morador`, cor: "saiu" },
    { n: sobrou ? "Sobrou" : "Faltou", v: moedaCurta(dif), s: `${n < 1 ? "menos de R$\u00a01" : reais(n)} ${sobrou ? "de" : "para"} cada R$\u00a0100 que entraram`, cor: "resto" },
  ] };
}

/** Os impostos que o governo do estado cobra, que a página do site só mostra juntos: as linhas da receita (DCA, Anexo I-C) e onde a pessoa paga cada um. O DF cobra também os
 *  de prefeitura. */
const IMPOSTOS = [
  ["ICMS", "nos preços do que se compra", ["1.1.1.4.50.1.0", "1.1.1.4.50.2.0"]], ["IPVA", "sobre carros e motos", ["1.1.1.2.51.0.0"]], ["ITCMD", "sobre heranças e doações", ["1.1.1.2.52.0.0"]],
  ["Imposto de renda", "descontado do salário dos servidores", ["1.1.1.3.03.0.0"]], ["Taxas", "Detran, Justiça e outras", ["1.1.2.0.00.0.0"]],
  ["ISS", "sobre serviços", ["1.1.1.4.51.1.0"]], ["IPTU", "sobre casas e terrenos", ["1.1.1.2.50.0.0"]], ["ITBI", "na compra de imóveis", ["1.1.1.2.53.0.0"]], ["Iluminação pública", "na conta de luz", ["1.2.4.0.00.0.0"]],
];
if (IMPOSTOS.flatMap(([, , linhas]) => linhas).sort().join() !== [...TRIBUTOS.estado].sort().join()) throw new Error("os impostos daqui não são os de scripts/somar.mjs");
const receitasBrutas = {}, receitaDe = (ano, ibge) => (receitasBrutas[ano] ??= JSON.parse(gunzipSync(readFileSync(new URL(`../../data/raw/siconfi/dca-ic/${ano}.json.gz`, import.meta.url)))))[ibge];
function impostosDe(c) {
  const brutas = coluna(receitaDe(c.ano, c.ibge), BRUTAS), deducoes = coluna(receitaDe(c.ano, c.ibge), DEDUCOES), linhas = IMPOSTOS.map(([n, s, l]) => ({ n, s: n === "Taxas" && c.ibge === 53 ? "Detran, lixo e outras" : s, v: cobrou(l, brutas, deducoes) })).filter((l) => l.v > 0).sort((a, b) => b.v - a.v);
  if (linhas[0]?.n !== "ICMS") throw new Error(`o ICMS não é o maior imposto do estado ${c.uf}`);
  const mostrados = queSomam(linhas.map((l) => l.v));   // a pessoa soma o que vê
  return {
    id: "impostos", p: `Que impostos ${c.ibge === 53 ? "o governo do DF" : "o governo do estado"} cobra?`, r: [`O que moradores e empresas pagaram direto a ele em ${c.ano}: <b>${moedaExtenso(soma(linhas.map((l) => l.v)))}</b>.`],
    b: [{ t: "lista", todas: 1, l: linhas.map(({ n, s, v }, i) => ({ n, v: moedaCurta(mostrados[i]), s, p: Math.round((v / linhas[0].v) * 1000) / 10 })) }, ...(c.ibge === 53 ? [] : [{ t: "p", x: "A Constituição manda o estado passar às cidades 25% do ICMS e 50% do IPVA. Por isso, o que ele cobra é mais do que o que fica com ele." }])],
    f: "Fonte: contas declaradas ao Tesouro Nacional (DCA, Anexo I-C).",
  };
}

/** O texto da página nas palavras daqui. `c`: o estado; `ficha`, as contas do ano mostrado. */
function polir(dados, c, ficha, nomeDe, dono) {
  const ehDF = c.ibge === 53, trocar = (t) => FRASES.reduce((s, [de, para]) => s.replace(de, para), t);
  const d = emTudo(dados, trocar);
  if (ehDF) { d.perguntas = noDF(d.perguntas); d.como = noDF(d.como); }
  for (const q of Object.values(d.perguntas)) {
    q.b = q.b.filter((b) => b.t !== "p" || !LEGENDA.test(b.x));
    if (!JSON.stringify(q).includes("<g mediana>")) { const i = q.r.findIndex((t) => t.includes("estado do meio")); if (i >= 0) q.r[i] = q.r[i].replace("estado do meio", "<g mediana>estado do meio</g>"); }
    for (const b of q.b) if (b.t === "portal") b.juntos = [ehDF ? "O DF" : "O estado", b.letra === "—" ? "ainda sem nota" : "a média do que já tem nota"];
  }
  const { areas, receitas, dentro, educacao } = d.perguntas;
  for (const [id, nomes] of Object.entries(DAS_EMENDAS)) for (const b of d.perguntas[id]?.b ?? []) if (b.t === "lista") for (const l of b.l) l.n = nomes[l.n] ?? NAS_DUAS[l.n] ?? (l.n === docEstados.funcoes[15] ? nomeDe(l.n) : l.n);
  if (dentro) {   // só Brasília tem: os nomes são os das telas da área
    const deQue = { "Saúde": "10", "Educação": "12" }, nomeDaParte = (cod, n) => { const k = Object.keys(docEstados.subfuncoes).find((s) => s.startsWith(`${cod}.`) && docEstados.subfuncoes[s].toLowerCase() === n.toLowerCase()); return parte(k ?? "")?.[0] ?? "Outros gastos"; };
    const nomesDe = (cod) => (b) => { for (const l of b.l) l.n = nomeDaParte(cod, l.n); return b.l[0].n.toLowerCase(); }, maiores = dentro.b.flatMap((b, i) => (b.t === "lista" ? [nomesDe(deQue[dentro.b[i - 1].x])(b)] : []));
    dentro.r = dentro.r.map((t) => t.replace(/(maior parte vai para )[^.]+\./, `$1${juntar(maiores)}.`));
  }
  if (areas) {
    areas.f ??= receitas?.f;   // são as mesmas contas, e a página só diz a fonte uma vez
    areas.m = areas.m?.map((t) => t.replace("incluindo a Câmara;", ehDF ? "incluindo a Câmara Legislativa;" : "incluindo a Assembleia, a Justiça e o Ministério Público;"));
    areas.m = areas.m?.map((t) => t.replace(/“Encargos especiais” são /, `“${nomeDe(docEstados.funcoes[28])}” são os encargos especiais: `));
    for (const b of areas.b) if (b.t === "riscos") { if (!ehDF) b.risco = "O risco preto é o estado do meio."; for (const l of b.l) { l.n = nomeDe(l.n); if (l.par) l.par = l.par.replace(/^parecidas/, "Outros estados:"); } }
  }
  if (receitas) {
    const daPagina = receitas.b.find((b) => b.t === "conta"), conta = contaDe(ficha, receitas);
    if (daPagina && conta?.l.some((l, i) => [l.n, l.v].join().replace(/\s/g, " ") !== [daPagina.l[i].n, daPagina.l[i].v].join().replace(/\s/g, " "))) throw new Error(`${c.nome}: a conta do ano não é a da página`);
    receitas.b = [...(conta ? [conta] : []), ...receitas.b.filter((b) => b !== daPagina)];
  }
  return lapidar(d);
}

/** As perguntas nos assuntos do aplicativo. As seis maiores áreas da página são as primeiras de `areas`: aqui a pilha já mostra. */
function arrumar(d, onde) {
  const seis = d.perguntas["areas-seis"]?.b.find((b) => b.t === "riscos"), todas = d.perguntas.areas?.b.find((b) => b.t === "riscos");
  const numeros = (l) => [l.v, l.par?.replace(/^\D+/, "")].join();
  if (seis && !seis.l.every((l) => todas?.l.some((t) => numeros(t) === numeros(l)))) throw new Error(`${onde}: "areas-seis" tem um número que "areas" não tem`);
  delete d.perguntas["areas-seis"];
  // Brasília não é comparada com ninguém: a barra sozinha, sempre cheia, não diz nada. Fica só o valor.
  for (const q of Object.values(d.perguntas)) for (const b of q.b) if (b.t === "medida" && b.l?.length === 1 && !b.tr && b.l[0][2] === 100) { b.so = b.l[0][1]; delete b.l; }
  const capitulos = CAPITULOS.map(([id, n, k, s, q]) => ({ id, n, k, s, q: q.filter((k) => d.perguntas[k]) })).filter((k) => k.q.length).map((k) => ({ ...k, a: `${d.perguntas[k.q[0]].no ?? ""}#${k.q[0]}` })), postas = new Set(capitulos.flatMap((k) => k.q)), soltas = Object.keys(d.perguntas).filter((k) => !postas.has(k));
  if (soltas.length) throw new Error(`${onde}: diga em que assunto ficam as perguntas ${soltas.join(", ")}`);
  const faltam = SEMPRE.filter((id) => !d.perguntas[id]);
  if (faltam.length) throw new Error(`${onde}: a página veio sem ${faltam.join(", ")}`);
  return { capitulos, perguntas: Object.fromEntries(capitulos.flatMap((k) => k.q.map((id) => [id, d.perguntas[id]]))), como: d.como };
}

// ---- Os outros anos ----
const DO_ANO = { areas: "areasCartaoHtml", "com-o-que": "naturezaCartaoHtml", receitas: "receitasCartaoHtml", beneficios: "inssCartaoHtml" };
const cartao = (id, corpo) => `<section class="bloco cartao" id="${id}"><h3 class="pergunta">${id}</h3><div class="corpo">${corpo}</div></section>`, folha = (cartoes) => `<main><div class="parte"><h2 class="grupo-pagina" id="ano"><span>1 · ano</span></h2>${cartoes}</div></main>`;
async function contexto(c, ano, nome, destaques = []) {
  const ehDF = c.ibge === 53, prep = ehDF ? "do" : /^(do|da|de) /.exec((await lib("cidades")).deUf(c.uf))[1];
  return { ano, esfera: "uf", ibge: c.ibge, nome, uf: c.uf, quem: ehDF ? "o Governo do Distrito Federal" : `o governo ${prep} ${nome}`, onde: ehDF ? "no Distrito Federal" : "no estado", destaques, ficha: await fichaDe(c, "uf", ano), pacote: await pacoteDe("uf", ano) };
}
async function outrosAnos(c, nome, perguntas, nomeDe, dono) {
  const saida = {}, quais = { ...DO_ANO, ...(perguntas.dentro ? { dentro: "destaquesHtml" } : {}) };
  for (const ano of anosDe(c).filter((a) => a !== c.ano).sort((a, b) => a - b)) {
    const ctx = await contexto(c, ano, nome, DESTAQUES);
    if (!ctx.ficha || !ctx.pacote) continue;
    const cartoes = Object.entries(quais).map(([id, f]) => [id, html[f](ctx)]).filter(([id, x]) => x && perguntas[id]).map(([id, x]) => cartao(id, x)).join(""), d = polir(ler(folha(cartoes), `${nome} ${ano}`).dados, c, ctx.ficha, nomeDe, dono);
    // O método quase sempre é o do ano mais novo: só fica quando muda.
    saida[ano] = Object.fromEntries(Object.values(d.perguntas).map((q) => [q.id, { r: q.r, b: q.b, ...Object.fromEntries(["m", "f", "nd"].filter((k) => JSON.stringify(q[k]) !== JSON.stringify(perguntas[q.id][k])).map((k) => [k, q[k] ?? null])) }]));
  }
  return saida;
}
const DESTAQUES = [{ cod: "10", titulo: "Saúde" }, { cod: "12", titulo: "Educação" }];

// ---- A pilha de R$ 100 e as áreas ----
const porAno = {};
for (const ano of docEstados.anos) { porAno[ano] = {}; for (const c of docEstados.cidades) { const f = c.hist?.[ano] !== undefined ? await fichaDe(c, "uf", ano) : null; if (f?.total?.[0] > 0) porAno[ano][c.ibge] = [f.total[0], Object.fromEntries(Object.entries(f.f).map(([cod, [v]]) => [cod, v]))]; } }
const VISTAS = 8;
/** As maiores áreas e o resto junto, em reais inteiros que somam 100. */
function pilha(c, d, areas, nomeDa, dono) {
  const { dentro, muito, mudou } = contasDaArea({ dono, AREAS: areas, parte: c.ibge === 53 ? (cod) => noDF(parte(cod)) : parte, moedaCurta, porAno, meioDe: (e, cod) => medianaDa(e, cod, docEstados) }), suspeitos = new Set(avisosDe(c.ibge, "uf").flatMap((a) => (a.tipo === "dado" ? a.anos.map((x) => x.ano) : [])));
  const todas = Object.entries(c.f).filter(([, [v]]) => v > 0).sort((a, b) => b[1][0] - a[1][0]), vistas = todas.slice(0, VISTAS), resto = todas.slice(VISTAS), ns = repartir(100, [...vistas.map(([, [v]]) => v), soma(resto.map(([, [v]]) => v))]), nsDoResto = repartir(ns.at(-1), resto.map(([, [v]]) => v));
  const linha = ([cod, [v]], n) => ({ cod, id: areas[cod][0], nome: nomeDa(cod), n, ...(n ? {} : { texto: "menos de R$\u00a01" }), v }), semValor = ({ v, ...a }) => a, medidos = docEstados.medianas[c.ano][c.faixa].n;
  const naPilha = vistas.map((a, i) => ({ ...linha(a, ns[i]), sub: SUB[a[0]] ?? "" })), outras = resto.map((a, i) => linha(a, nsDoResto[i]));
  const nota = dono.compara ? `O número dos outros estados é o do estado do meio: metade gasta mais por morador e metade gasta menos. São os ${medidos} estados que entregaram as contas de ${c.ano}, sem o Distrito Federal, que também faz o que cabe às prefeituras.` : "";
  const doc = { ibge: c.ibge === 53 ? BRASILIA : c.ibge, ano: c.ano, areas: [...naPilha.map(semValor), { cod: "outras", id: "outras", nome: `Outras ${outras.length} áreas`, sub: "", n: ns.at(-1) }], outras: outras.map((a) => ({ ...semValor(a), v: moedaCurta(a.v) })), abertas: {} };
  if (soma(doc.areas.map((a) => a.n)) !== 100 || soma(outras.map((a) => a.n)) !== ns.at(-1)) throw new Error(`${c.nome}: as áreas não somam 100`);
  for (const a of [...naPilha, ...outras]) {
    const [id, fala, de, , cap] = areas[a.cod], partes = dentro(c, a.cod, a.n), perguntas = [], por = (k, p, prox, tipo, r) => { if (r) perguntas.push({ id: k, p, prox, tipo, ...r }); };
    if (a.n >= 6 && partes.length && soma(partes.map((p) => p.n)) !== a.n) throw new Error(`${c.nome}: as partes ${de} não somam ${a.n}`);
    por("muito", ...(dono.compara ? ["É muito ou pouco?", "é muito ou pouco?"] : ["Quanto é por morador?", "quanto é por morador?"]), "muito", muito(c, a.cod, nota, suspeitos.has(c.ano)));
    for (const k of DA_PAGINA[a.cod] ?? []) if (d.perguntas[k]) { const { p } = d.perguntas[k]; por(k, p, p.charAt(0).toLowerCase() + p.slice(1), "pagina", { curta: curta(d.perguntas[k]) }); }
    por("mudou", "Mudou com os anos?", "mudou com os anos?", "mudou", mudou(c, a.cod, a.n, suspeitos));
    doc.abertas[id] = { cod: a.cod, nome: a.nome, fala, de, n: a.n, v: moedaCurta(a.v), ...(a.texto ? { texto: a.texto } : {}), partes, perguntas, a: (d.capitulos.find((k) => k.id === cap) ?? d.capitulos[0]).a, ...(cap && d.capitulos.find((k) => k.id === cap)?.q.some((k) => !DA_PAGINA[a.cod]?.includes(k)) ? { cap, mais: { servidores: "Mais sobre os servidores", contas: "Mais sobre as contas" }[cap] } : {}) };
  }
  return doc;
}

/** Brasília: o governo federal paga direto parte da saúde e da educação, e esse dinheiro não está nas contas do DF (site/src/lib/fundo-df.ts). Fica ao lado, sem somar. */
function comOFundo({ abertas, ano }, f, pop, nosAnos) {
  const quais = nosAnos?.replace(/ Por isso o gasto parece maior nesses? anos?\.$/, " Por isso não dá para comparar esses anos com os outros.");
  if (!f || f.dentro || !quais || quais === nosAnos) throw new Error(`o fundo do DF mudou de jeito na conta de ${ano}: reveja os avisos da saúde e da educação`);
  for (const id of ["saude", "educacao"]) {
    const v = f[id] - (f.aposentados?.[id] ?? 0), sem = f.aposentados ? "sem contar aposentados" : "contando aposentados", q = (k) => abertas[id].perguntas.find((p) => p.id === k);
    if (!(v > 0)) throw new Error(`o fundo do DF não tem o valor ${abertas[id].de}`);
    abertas[id].nota = `Não entra aqui o que o governo federal paga direto, por um fundo que só o DF tem: mais ${moedaExtenso(v)} em ${ano}, ${sem}.`;
    if (f.aposentados) q("muito").nota = `O governo federal paga direto mais ${porPessoa(v / pop)} por morador, sem contar aposentados. Esse dinheiro não está nesta conta.`;
    q("mudou").nota = [q("mudou").nota, quais].filter(Boolean).join(" ");
  }
}

// ---- Um lugar de cada vez ----
for (const p of ["tudo", "anos", "geral"]) mkdirSync(`${pasta}/${p}`, { recursive: true });
let bytes = 0, feitos = 0;
function gravar(onde, ibge, dado) {
  if (temCpf(dado)) throw new Error("sobrou um CPF");
  if (temContato(dado)) throw new Error("sobrou o telefone ou o e-mail de alguém");
  const texto = JSON.stringify(dado);
  bytes += Buffer.byteLength(texto);
  writeFileSync(`${pasta}/${onde ? `${onde}/` : ""}${ibge}.json`, texto);
}
async function lugar(c) {
  const ehDF = c.ibge === 53, nome = NOMES_UF[c.uf], dono = ehDF ? FALAS.df : FALAS.estado, areas = ehDF ? AREAS_DF : AREAS, ibge = ehDF ? BRASILIA : c.ibge, ficha = await fichaDe(c, "uf", c.ano);
  const nomeDa = (cod) => areas[cod]?.[5] ?? html.NOME_AREA[cod] ?? docEstados.funcoes[cod], daArea = new Map(Object.keys(docEstados.funcoes).flatMap((cod) => [[docEstados.funcoes[cod], cod], [html.NOME_AREA[cod], cod]])), nomeDe = (n) => (daArea.has(n) ? nomeDa(daArea.get(n)) : n);
  const lida = await pagina("PaginaEstado", { e: c, aba: ehDF ? "tudo" : "estado" }, nome);
  if (ehDF) {   // a página da cidade tem as que a do estado não tem; nas outras, as duas dizem o mesmo
    const { perguntas } = await pagina("PaginaDistritoFederal", { c: docCidades.cidades.find((k) => k.ibge === 53) }, "Brasília");
    for (const [id, q] of Object.entries(lida.perguntas)) if (!perguntas[id]) q.no = "/estados/df/";   // o endereço dela no site, para mandar
    for (const [id, q] of Object.entries(perguntas)) lida.perguntas[id] ??= q;
  }
  lida.perguntas.impostos = impostosDe(c);
  const d = arrumar(polir(lida, c, ficha, nomeDe, dono), nome), doAlto = pilha(c, d, areas, nomeDa, dono);
  igualar(d.perguntas, (doAlto.abertas.saude?.n ?? 0) + (doAlto.abertas.educacao?.n ?? 0));
  const cidades = d.perguntas.cidades?.b.find((b) => b.t === "lista")?.l.length, sao = docCidades.cidades.filter((k) => k.uf === c.uf).length;
  if (cidades !== undefined && cidades !== sao) throw new Error(`${nome}: ${cidades} cidades na lista, e são ${sao}`);
  if (ehDF) { comOFundo(doAlto, ficha.fundo, c.pop, d.perguntas.evolucao?.b.find((b) => b.t === "p" && b.x.includes("Fundo Constitucional"))?.x); conferirDF(d, "tudo"); conferirDF(doAlto, "pilha"); }
  gravar("", ibge, doAlto);
  gravar("anos", ibge, await outrosAnos(c, nome, d.perguntas, nomeDe, dono));
  gravar("tudo", ibge, { ibge, ano: c.ano, pop: c.pop, n: { emendas: 0, empresas: 0, com: 0, sem: 0, contratos: 0 }, ...d });
}
const erros = [];   // os outros saem mesmo assim: os problemas aparecem todos de uma vez
for (const c of docEstados.cidades.filter((k) => !so.length || so.includes(k.uf))) try { await lugar(c); feitos++; } catch (e) { erros.push(c.uf); console.error(`${c.uf} ${e.stack.split("\n").slice(0, 6).join("\n")}`); }
writeFileSync(`${pasta}/geral/glossario.json`, JSON.stringify(Object.fromEntries(GLOSSARIO.map((g) => [g.id, { t: g.termo, x: g.definicao }]))));
console.log(`${feitos} lugares, ${(bytes / 1e6).toFixed(1)} MB`);
if (erros.length) console.error(`com problema: ${juntar(erros)}`);
process.exit(erros.length ? 1 : 0);
