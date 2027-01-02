// Tudo o que o aplicativo mostra de cada cidade, sem abrir o site:
//
//     node scripts/dados.mjs <pasta>             # todas, em uns 15 minutos
//     node scripts/dados.mjs <pasta> 3170206     # só estas
//
//   <pasta>/<ibge>.json            a pilha de R$ 100 e as áreas abertas (areas.mjs)
//   <pasta>/tudo/<ibge>.json       todas as perguntas da página da cidade, com as respostas, os números e o método (converter.mjs)
//   <pasta>/anos/<ibge>.json       as perguntas que têm escolha de ano, nos outros anos (e o método, quando é outro)
//   <pasta>/emendas/<ibge>.json    cada emenda, cada empresa paga e cada repasse com nota (com EXTRAS, a pasta com os arquivos por cidade)
//   <pasta>/geral/glossario.json   as palavras explicadas
//
// A lista de contratos de cada cidade (<pasta>/contratos/<ibge>.json) sai antes, de scripts/contratos.py.
//
// Para se um pedaço da página não foi reconhecido ou se um texto ficou para trás: o que o site mostra, o aplicativo mostra.
import { fork } from "node:child_process";
import { createReadStream, createWriteStream, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { once } from "node:events";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import { areas, avisosDasContas, naoFechaDe, noPresidio, SO_PRESOS } from "./areas.mjs";
import { converter, faltando } from "./converter.mjs";
import { nomeSemCpf, semContato, semCpf, temContato, temCpf } from "./cpf.mjs";
import { duvidar, igualar, lapidar } from "./lapidar.mjs";
import { acentuar } from "./nomes.mjs";
import { abrirSite } from "./site.mjs";

const [pastaDita, ...so] = process.argv.slice(2);
if (!pastaDita) throw new Error("diga a pasta: node scripts/dados.mjs <pasta> [códigos do IBGE]");
const pasta = resolve(pastaDita), OBRA = `${pasta}/.obra`, EXTRAS = process.env.EXTRAS && resolve(process.env.EXTRAS), PARTE = process.env.PARTE, JUNTOS = Number(process.env.JUNTOS ?? 2);

// ---- Quem reparte o trabalho. Os dados do site inteiro ocupam 4 GB de memória: um processo por ano e as cidades
// em duas partes, dois de cada vez; com pouca memória ou pouco disco livre, JUNTOS=1 faz um de cada vez. ----
if (!PARTE) {
  const filho = (parte) => new Promise((pronto, erro) => {
    const p = fork(fileURLToPath(import.meta.url), [pasta, ...so], { env: { ...process.env, PARTE: parte }, execArgv: ["--max-old-space-size=6000"] });
    let conta = null;
    p.on("message", (m) => { conta = m; });
    p.on("exit", (codigo) => (codigo || !conta ? erro(new Error(`parou em "${parte}": veja a mensagem acima`)) : pronto(conta)));
  });
  const aosPoucos = async (lista, faz) => { const fila = [...lista.entries()], r = []; await Promise.all(Array.from({ length: JUNTOS }, async () => { while (fila.length) { const [i, x] = fila.shift(); r[i] = await faz(x); } })); return r; };
  mkdirSync(OBRA, { recursive: true });
  const pula = process.env.ANOS_PRONTOS, ANOS = JSON.parse(readFileSync(new URL("../../site/public/data/cidades/municipios.json", import.meta.url), "utf8")).anos.map(Number);
  if (!pula) {
    await aosPoucos(ANOS, async (ano) => { const { n } = await filho(`ano ${ano}`); console.log(`${ano}: ${n} cidades`); });
  }
  const partes = so.length ? ["0/1"] : ["0/2", "1/2"], feitos = await aosPoucos(partes, filho);
  mkdirSync(`${pasta}/geral`, { recursive: true });
  writeFileSync(`${pasta}/geral/glossario.json`, JSON.stringify(feitos[0].glossario));
  // Os outros anos de cada cidade, que cada processo escreveu numa linha por cidade.
  const anosKB = [];
  mkdirSync(`${pasta}/anos`, { recursive: true });
  const leitores = ANOS.map((ano) => [ano, createInterface({ input: createReadStream(`${OBRA}/${ano}.jsonl`) })[Symbol.asyncIterator]()]);
  for (;;) {   // as cidades vêm na mesma ordem em todos os anos
    const linhas = await Promise.all(leitores.map(async ([ano, l]) => [ano, (await l.next()).value]));
    if (linhas.every(([, l]) => l === undefined)) break;
    const ibge = linhas[0][1].split("\t")[0];
    if (linhas.some(([, l]) => l?.split("\t")[0] !== ibge)) throw new Error(`os anos saíram de ordem em ${ibge}`);
    // O método ("De onde vem este número") quase sempre é o do ano mais novo: só fica quando muda.
    const doAno = existsSync(`${pasta}/tudo/${ibge}.json`) ? JSON.parse(readFileSync(`${pasta}/tudo/${ibge}.json`, "utf8")).perguntas : {}, anos = {};
    for (const [ano, l] of linhas) {
      const d = l.slice(ibge.length + 1);
      if (!d) continue;
      anos[ano] = JSON.parse(d);
      for (const [id, q] of Object.entries(anos[ano])) for (const k of ["m", "f", "nd"]) { if (JSON.stringify(q[k]) === JSON.stringify(doAno[id]?.[k])) delete q[k]; else q[k] ??= null; }
    }
    const texto = JSON.stringify(anos);
    writeFileSync(`${pasta}/anos/${ibge}.json`, texto);
    anosKB.push(Buffer.byteLength(texto));
  }
  const tudo = { anos: anosKB };
  for (const { tamanhos } of feitos) for (const [k, v] of Object.entries(tamanhos)) (tudo[k] ??= []).push(...v);
  for (const [k, v] of Object.entries(tudo)) { v.sort((a, b) => a - b); console.log(`${k}: ${v.length} cidades, ${(v.reduce((s, x) => s + x, 0) / 1e6).toFixed(0)} MB; a do meio tem ${(v[v.length >> 1] / 1e3).toFixed(0)} KB, a maior ${(v.at(-1) / 1e3).toFixed(0)} KB`); }
  process.exit(0);
}

const site = await abrirSite(), { lib } = site;
const { docCidades } = await lib("cidades"), { fichaDe, pacoteDe } = await lib("ficha"), { DO_ANO } = await lib("detalhe-ano"), { arrumar } = await lib("detalhe-html"), { emendasPorAno } = await lib("indicadores");
const { linhaCom, linhaSem } = await lib("emendas-pix-linhas"), { avisosDe } = await lib("avisos"), { deCidade, emCidade, moedaCurta } = await lib("formato"), { nomeAutor } = await lib("autores-emendas"), { autoresDe } = await lib("emendas-pix-notas");
const { GLOSSARIO } = await lib("glossario"), glossario = Object.fromEntries(GLOSSARIO.map((g) => [g.id, { t: g.termo, x: g.definicao }])), tamanhos = {};
function gravar(onde, ibge, dado) {
  if (temCpf(dado)) throw new Error("sobrou um CPF");
  if (onde && temContato(dado)) throw new Error("sobrou o telefone ou o e-mail de alguém");   // o arquivo da área tem o telefone dos postos
  const texto = JSON.stringify(dado);
  (tamanhos[onde || "pilha"] ??= []).push(Buffer.byteLength(texto));
  writeFileSync(`${pasta}/${onde ? `${onde}/` : ""}${ibge}.json`, texto);
}
/** Lê um pedaço de página e não deixa passar nada que não tenha reconhecido. */
function ler(html, c, pedaco) {
  const { estranhos, fora, solto, glossario: usadas, ...dados } = converter(html, pedaco);
  if (estranhos.length) throw new Error(`${c.nome}: não reconheci na página\n${estranhos.slice(0, 5).join("\n")}`);
  if (JSON.stringify([dados, solto]).includes("Glossário →")) throw new Error(`${c.nome}: a explicação de uma palavra do glossário ficou colada no texto`);
  for (const slug of Object.keys(usadas)) if (!glossario[slug]) throw new Error(`${c.nome}: "${slug}" não está no glossário`);
  return { dados, fora, solto };
}

/** Os textos dos maiores contratos já sem o nome de quem é atendido (scripts/contratos.py), no lugar dos publicados. Sem eles, a cidade não sai. */
const DO_SITE = JSON.parse(readFileSync(`${pasta}/do-site.json`, "utf8")), { contratosDe } = await site.lib("indicadores");
function limparContratos(c) {
  const k = contratosDe(c), l = DO_SITE[c.ibge];
  if (!k) return;
  if (["maiores", "foraMaiores", "empresas"].some((q) => (k[q]?.length ?? 0) !== (l?.[q].length ?? 0))) throw new Error(`${c.nome}: faltam os textos limpos dos contratos; rode scripts/contratos.py antes`);
  k.maiores.forEach((m, i) => { [m[0], m[2]] = l.maiores[i]; });
  k.foraMaiores?.forEach((m, i) => { m[0] = l.foraMaiores[i]; });
  k.empresas.forEach((m, i) => { m[0] = l.empresas[i]; });
}

async function pagina(c) {
  limparContratos(c);
  const inteira = await site.peca("cidade/PaginaCidade", { c }), html = inteira.slice(inteira.indexOf('id="cidade"') - 20), { dados, fora } = ler(html, c);
  const faltam = faltando(html, dados, fora);
  if (faltam.length) throw new Error(`${c.nome}: ficou para trás\n${faltam.slice(0, 5).join("\n")}`);
  // Os maiores contratos e as empresas, que a página da cidade deixa para a página dos contratos.
  if (dados.perguntas.contratos) dados.perguntas.contratos.b.push(...ler(await site.peca("gasto/ContratosResultado", { cidade: c, quem: `a prefeitura ${deCidade(c.nome)}` }), c, "listas").solto);
  // O cadastro das escolas e dos postos vem sem acento.
  for (const id of ["postos", "escolas"]) for (const b of dados.perguntas[id]?.b ?? []) if (b.t === "lista") for (const l of b.l) { l.n = acentuar(l.n, c.nome); if (l.s) l.s = acentuar(l.s, c.nome); if (id === "postos" && !l.v && noPresidio(l.n)) l.s = l.s?.replace(/^[^·]+?(?= ·|$)/, SO_PRESOS); }
  return lapidar(dados);
}

const quais = docCidades.cidades.filter((c) => c.ibge !== 53 && (!so.length || so.includes(String(c.ibge))));
const avisar = (conta) => new Promise((pronto) => process.send(conta, pronto));
// ---- Um ano: as perguntas com escolha de ano; e quanto foi para cada área. ----
if (PARTE.startsWith("ano ")) {
  const ano = Number(PARTE.slice(4)), saida = createWriteStream(`${OBRA}/${ano}.jsonl`), partes = {}, pacote = await pacoteDe("mun", ano);
  let n = 0;
  for (const c of quais) {
    const ficha = c.hist?.[ano] !== undefined || c.ano === ano ? await fichaDe(c, "mun", ano) : null;
    if (ficha?.total?.[0] > 0) partes[c.ibge] = [ficha.total[0], Object.fromEntries(Object.entries(ficha.f).map(([cod, [v]]) => [cod, v]))];
    let texto = "";
    if (ficha && pacote && ano !== c.ano && c.hist?.[ano] !== undefined) {
      const ctx = { ano, esfera: "mun", ibge: c.ibge, nome: c.nome, uf: c.uf, quem: `a prefeitura ${deCidade(c.nome)}`, onde: emCidade(c.nome), destaques: [], emendas: emendasPorAno(c), ficha, pacote };
      const html = Object.keys(DO_ANO).map((id) => { const x = arrumar(DO_ANO[id](ctx), c.nome); return x.resposta || x.corpo ? `<section id="${id}" class="ch-parte dt"><div class="ch-lado"><h3>${id}</h3><div data-resposta>${x.resposta}</div></div><div class="corpo">${x.corpo}${x.metodo}</div></section>` : ""; }).join("");
      if (html) { texto = JSON.stringify(Object.fromEntries(Object.values(duvidar(lapidar(ler(`<header class="un-titulo" id="ano"><h2>ano</h2></header>${html}`, c).dados).perguntas, ano, avisosDasContas(avisosDe, c).suspeitos)).map(({ id, r, b, m, f, nd }) => [id, { r, b, m, f, nd }]))); n++; }
    }
    if (!saida.write(`${c.ibge}\t${texto}\n`)) await once(saida, "drain");
  }
  saida.end();
  await once(saida, "finish");
  writeFileSync(`${OBRA}/partes-${ano}.json`, JSON.stringify(partes));
  await avisar({ n });
  process.exit(0);
}

// ---- As cidades ----
const porAno = Object.fromEntries(docCidades.anos.map((ano) => [ano, JSON.parse(readFileSync(`${OBRA}/partes-${ano}.json`, "utf8"))])), ENDERECOS = `${EXTRAS}/enderecos.json`, dasAreas = await areas(site, porAno, EXTRAS && existsSync(ENDERECOS) ? JSON.parse(readFileSync(ENDERECOS, "utf8")) : {});
const extra = (qual, ibge) => { const f = `${EXTRAS}/${qual}/${ibge}.json`; return existsSync(f) ? JSON.parse(readFileSync(f, "utf8")) : null; };
const cnpj = (x) => (x.length === 14 ? `${x.slice(0, 2)}.${x.slice(2, 5)}.${x.slice(5, 8)}/${x.slice(8, 12)}-${x.slice(12)}` : x);
const empresa = (n) => (/^não consta/i.test(n) ? "Quem recebeu não aparece no extrato" : n.replace(/^\d{2}\.\d{3}\.\d{3}\s+/, "") || "Microempreendedor individual");
const texto1 = (t) => semContato(semCpf(t ?? ""));
/** Nas capitais, a lista tem também o que foi para órgãos do estado e do governo federal que ficam na cidade (o quarto valor do ano), e o total dela não conta esse dinheiro. */
const doMunicipio = JSON.parse(readFileSync(new URL("../../site/public/data/indicadores/emendas.json", import.meta.url), "utf8")).mun;
const temSede = (ibge) => { const anos = Object.values(doMunicipio[ibge] ?? {}), soma = (i) => anos.reduce((s, a) => s + a[i], 0); return soma(3) > soma(0) / 100; };
/** Cada emenda e, inteiras, as duas listas que a página da cidade corta: as empresas pagas e os repasses com nota ou sem. */
function emendas(c) {
  const todas = extra("mun", c.ibge) ?? [], pagas = extra("forn", c.ibge), notas = extra("notas", c.ibge), autores = notas ? autoresDe([...notas.com, ...notas.sem].map((l) => l[3])) : {};
  const repasses = (l, linha) => (l?.length ? ler(l.map((x) => linha(x, autores)).join(""), c, "repasses").solto : []);
  return {
    // [número, quem mandou, tipo, {ano: R$ mil}, quem recebeu, área, para quê]. "Encargos especiais" é só como a conta oficial chama a emenda Pix.
    l: todas.map(([n, autor, tipo, de, , valor, quem, area, texto, anos]) => [n, nomeAutor(autor), tipo, anos ?? { [de]: valor }, acentuar(nomeSemCpf(quem), c.nome), !area || area === "Encargos especiais" ? "" : area, !Array.isArray(texto) ? texto1(texto) : texto.length === 1 ? texto1(texto[0][0]) : texto.map(([t, v]) => [texto1(t), moedaCurta(1000 * v)])]),
    empresas: (pagas?.l ?? []).map((l) => ({ n: empresa(nomeSemCpf(l[0])), v: moedaCurta(l[3]), vs: l[5] ? "exato" : "estimado", s: [(pagas.a[l[2]] ?? "").replace(/^./, (x) => x.toLowerCase()), l[10] ? `CPF\u00a0${l[10]}` : "", l[1] ? `CNPJ\u00a0${cnpj(l[1])}` : "pagamentos sem nome nem CNPJ no extrato", l[6] === l[7] ? l[6] : `${l[6]}–${l[7]}`].filter(Boolean).join(" · ") })),
    com: repasses(notas?.com, linhaCom), sem: repasses(notas?.sem, linhaSem), ...(temSede(c.ibge) ? { sede: 1 } : {}),
  };
}

const VIDEOS = JSON.parse(readFileSync(new URL("../../site/public/data/cidades/videos.json", import.meta.url), "utf8")).cidades;
const [vez, deQuantos] = PARTE.split("/").map(Number), minhas = quais.filter((_, i) => i % deQuantos === vez);
for (const p of ["tudo", ...(EXTRAS ? ["emendas"] : [])]) mkdirSync(`${pasta}/${p}`, { recursive: true });
let feitas = 0;
const naoFecha = await naoFechaDe(lib);
const erros = [];   // as outras cidades saem mesmo assim: os problemas aparecem todos de uma vez
for (const c of minhas) {
  try {
    const dados = await pagina(c), pilha = await dasAreas(c, dados), video = VIDEOS[c.ibge];
    // A parte da área em cada R$ 100 é a da pilha, também na pergunta que vem da página (em 94 cidades, a página arredondava ruas de outro jeito).
    for (const id of ["saude", "educacao", "ruas"]) { const a = pilha?.abertas[id], r = dados.perguntas[id]?.r; if (a && r?.[0]) r[0] = r[0].replace(/^<b>(?:menos de )?R\$\u00a0\d+<\/b>(?= de cada R\$\u00a0100)/, `<b>${a.texto ?? `R$\u00a0${a.n}`}</b>`); }
    igualar(dados.perguntas, pilha ? ["saude", "educacao"].reduce((s, id) => s + (pilha.abertas[id]?.n ?? 0), 0) : undefined);
    const { suspeitos, semEntregar } = avisosDasContas(avisosDe, c, naoFecha(c.ibge));
    duvidar(dados.perguntas, c.ano, suspeitos, semEntregar);
    if (pilha) gravar("", c.ibge, pilha);
    const lista = EXTRAS && emendas(c), fContratos = `${pasta}/contratos/${c.ibge}.json`;
    // `n`: quantas linhas têm as listas que são outro arquivo, para a tela só oferecer as que existem. `sempilha`: a cidade não entregou as contas.
    const n = { emendas: lista ? lista.l.length : 0, empresas: lista ? lista.empresas.length : 0, com: lista ? lista.com.length : 0, sem: lista ? lista.sem.length : 0, contratos: existsSync(fContratos) ? JSON.parse(readFileSync(fContratos, "utf8")).l.length : 0 };
    gravar("tudo", c.ibge, { ibge: c.ibge, ano: c.ano, pop: c.pop, n, ...(pilha ? {} : { sempilha: 1 }), ...(video ? { video: video.youtube ? `https://www.youtube.com/shorts/${video.youtube}` : video.instagram } : {}), ...dados });
    if (lista) gravar("emendas", c.ibge, lista);
  } catch (e) { erros.push(`${c.ibge} ${e.message}`); if (erros.length <= 20) console.error(`${c.ibge} ${e.stack.split("\n").slice(0, 4).join("\n")}`); }
  if (++feitas % 250 === 0 && vez === 0) console.log(`${feitas * deQuantos} de ${quais.length}`);
}
if (erros.length) { console.error(`${erros.length} cidades com problema`); process.exit(1); }
await avisar({ glossario, tamanhos });
process.exit(0);
