// Os números que o Início mostra da cidade, do estado e do país numa folha só:
//
//     node --max-old-space-size=6000 scripts/juntos.mjs <pasta>             # todas as cidades e Brasília, em meio minuto
//     node --max-old-space-size=6000 scripts/juntos.mjs <pasta> 3170206     # só estas
//
//   <pasta>/juntos/<ibge>.json = {
//     ano, gente                                                      "762 mil": os moradores da cidade
//     saude, educacao: {t, p: [prefeitura, estado, governo federal]}  só com o dinheiro próprio de cada um (somar.mjs)
//     salarios, compras: {t, p}                                       o que cada um paga direto
//     impostos: {p}                                                   o que cada um cobra; sem total, que seria a média do estado e do país, e não o que se cobra ali
//     contas: {t, v: [os três, por extenso], p}                       a dívida inteira de cada governo no fim do ano, e não só a parte da cidade; `p`, em milhões, é só para a faixa
//     emendas: {ano, v: [cidade, estado, Brasil]}, obras: {em, v}     uma parte está dentro da outra
//   }
//   `t` é o total do ano para todos os moradores, por extenso, e `p`, quanto sai de cada governo em cada R$ 100: as pessoas somam o que veem, e dá sempre 100. O estado e o
//   governo federal entram pela média dos moradores deles; na saúde e na educação, com o que mandaram para a prefeitura, se foi mais (`mais`: [o estado, o governo federal]).
//   Nada sai por morador: pareceria uma conta de cada um.
//   A parte que não dá para saber é null, fica fora do total e dos R$ 100, e `por` diz por quê (src/inicio.js). `g` é tudo o que a prefeitura gastou, com os repasses, quando
//   não dá para separar. `ultima` é o ano da última conta que fecha, se não for o mesmo. Em Brasília são dois lugares: o DF e o país.
//
// Antes, uma vez por ano: scripts/natureza.py (salários e compras; uma hora e meia) e scripts/uniao.py (o fundo do DF e a dívida federal).
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { gunzipSync } from "node:zlib";
import { naoFechaDe } from "./areas.mjs";
import { abrirSite } from "./site.mjs";
import { BRUTAS, cobrou, coluna, daPrefeitura, DEDUCOES, doEstado, em100, emReais, empenhouEm, gente, impostoDaPrefeitura, mediaOuRepasse, trocouAsLinhas } from "./somar.mjs";

const [pastaDita, ...so] = process.argv.slice(2);
if (!pastaDita) throw new Error("diga a pasta: node --max-old-space-size=6000 scripts/juntos.mjs <pasta> [códigos do IBGE]");
const pasta = resolve(pastaDita), BRASILIA = 5300108, DADOS = { saude: "10", educacao: "12" };
const raiz = (caminho) => fileURLToPath(new URL(`../../${caminho}`, import.meta.url));

const site = await abrirSite(), { lib } = site;
const { docCidades, docEstados } = await lib("cidades"), { avisosDe, percentual } = await lib("avisos"), { emendasDe } = await lib("indicadores"), { docObrasParadas, mesAno } = await lib("obras-paradas"), { dividaDe } = await lib("divida");
const naoFecha = await naoFechaDe(lib), estados = docEstados.cidades, ANO = Math.min(...estados.map((e) => e.ano));   // o ano que todos os estados já entregaram
const adiante = [...estados, ...docCidades.cidades].filter((c) => c.ano > ANO);   // o site só guarda o último ano de cada um: o gasto de um ano não se junta com a receita de outro
if (adiante.length) throw new Error(`${adiante.length} governos já entregaram a conta de ${ANO + 1}, e algum estado ainda não: espere, ou use as contas de antes (${adiante.slice(0, 5).map((c) => c.nome).join(", ")})`);

// ---- O que cada governo arrecadou e recebeu, por linha da receita, e quanto pagou em salários e compras ----
const ler = (caminho) => JSON.parse(readFileSync(raiz(caminho), "utf8")), lerGz = (caminho) => JSON.parse(gunzipSync(readFileSync(raiz(caminho))));
const brutas = lerGz(`data/raw/siconfi/dca-ic/${ANO}.json.gz`), anteriores = [1, 2, 3].map((n) => lerGz(`data/raw/siconfi/dca-ic/${ANO - n}.json.gz`)), elementos = lerGz(`data/raw/siconfi/dca-id-elementos/${ANO}.json.gz`);
const receitaDe = (ibge, de = brutas) => coluna(de[ibge], BRUTAS), deducoesDe = (ibge, de = brutas) => coluna(de[ibge], DEDUCOES);
const DIRETOS = ["salarios", "compras"], empenhou = (quais, ibge) => {
  if (!elementos[ibge]) throw new Error(`falta o Anexo I-D de ${ibge}: rode scripts/natureza.py`);
  return empenhouEm(quais, elementos[ibge]);
};

// ---- O governo federal, por morador do país no ano. Em Brasília, mais o fundo do DF, que paga parte da saúde, da educação, dos salários e das compras de lá ----
const popBrasil = estados.reduce((s, e) => s + e.pop, 0), df = estados.find((e) => e.ibge === 53), federal = ler(`site/public/data/explorer/${ANO}.json`), col = (nome) => federal.colunas.indexOf(nome);
const { fundo_df: fundo, divida: dividaFederal } = ler(`data/raw/aplicativo/uniao-${ANO}.json`), impostos = ler("site/public/data/impostos/caminho.json");
if (impostos.ano !== ANO) throw new Error(`os impostos federais são de ${impostos.ano}, e as contas, de ${ANO}`);
const gastoFederal = {
  ...Object.fromEntries(Object.entries(DADOS).map(([area, cod]) => [area, federal.linhas.filter((l) => l[col("funcao")] === cod).reduce((s, l) => s + l[col("empenhado")], 0)])),   // o fundo está noutra função
  ...Object.fromEntries(DIRETOS.map((quais) => [quais, empenhou(quais, 1) - fundo[quais]])),
};
const daUniao = {}, comFundo = {};
for (const [cod, v] of Object.entries(gastoFederal)) {
  daUniao[cod] = v / popBrasil;
  comFundo[cod] = v / popBrasil + fundo[cod] / df.pop;
}
daUniao.impostos = impostos.fluxos.filter((f) => f.para === "c-uniao" && f.chave !== "royalties").reduce((s, f) => s + f.valor, 0) * 1e9 / popBrasil;

// ---- Os estados ----
const dividaEm = (ibge, esfera) => dividaDe(ibge, esfera)?.anos.find((a) => a.ano === ANO);
const obras = await docObrasParadas(), extenso = (v) => (v > 0 ? emReais(v) : null);
const emendasDoEstado = Object.fromEntries(estados.map((e) => [e.uf, emendasDe(e, "uf")])), anoDasEmendas = emendasDoEstado.DF.ano, emendasDoPais = Object.values(emendasDoEstado).reduce((s, e) => s + e.total, 0);
// A folha leva à página das emendas, que vem de outra carga: se as duas não forem do mesmo dia, a pessoa vê dois números para o mesmo ano.
const naPagina = ler("site/public/data/emendas-explorador/resumo.json").panorama.serie.find((a) => a.ano === anoDasEmendas), { ano: _, parcial: __, meses: ___, ...tipos } = naPagina ?? {};
const daPagina = Object.values(tipos).reduce((a, b) => a + b, 0);
if (!(Math.abs(daPagina / emendasDoPais - 1) < .01)) console.log(`  ATENÇÃO: emendas de ${anoDasEmendas}: ${emReais(emendasDoPais)} aqui e ${emReais(daPagina)} em /emendas. Refaça o explorador das emendas antes de publicar`);
const doEstadoDe = Object.fromEntries(estados.map((e) => {
  const aviso = avisosDe(e.ibge, "uf").find((a) => a.tipo === "dado")?.anos.find((a) => a.ano === ANO);
  if (aviso) throw new Error(`as contas de ${ANO} do estado ${e.uf} podem estar erradas: decida o que mostrar`);
  const receita = receitaDe(e.ibge), divida = dividaEm(e.ibge, "uf");
  if (!divida) throw new Error(`falta a dívida de ${ANO} do estado ${e.uf}`);
  const partes = {
    ...Object.fromEntries(Object.entries(DADOS).map(([area, cod]) => [area, doEstado(cod, { gasto: e.f[cod][0], receita, pop: e.pop })])),
    ...Object.fromEntries(DIRETOS.map((quais) => [quais, empenhou(quais, e.ibge) / e.pop])), impostos: cobrou("estado", receita, deducoesDe(e.ibge)) / e.pop, contas: divida.liquida,
  };
  for (const [cod, v] of Object.entries(partes)) if (!(v > 0) && cod !== "contas") throw new Error(`${cod} do estado ${e.uf} deu ${v}`);
  return [e.uf, partes];
}));

// ---- As cidades ----
/** O que há com as contas do ano, se não dá para usar: o mesmo aviso da página da cidade (site/src/lib/avisos.ts). */
function problema(c) {
  if (c.ano !== ANO) return naoFecha(c.ibge) === ANO ? "naofecha" : "conta";
  const motivos = avisosDe(c.ibge, "mun").find((a) => a.tipo === "dado")?.anos.find((a) => a.ano === ANO)?.motivos ?? [];
  return !motivos.length ? "" : motivos.every((m) => m.tipo === "falta") ? "repasse" : "duvida";
}
const contas = {}, tamanhos = [], semReceita = [], semElementos = [], { [ANO]: minimos = {} } = ler("site/public/data/cidades/minimos.json").anos, { [ANO]: pessoal = {} } = ler("site/public/data/cidades/pessoal.json").anos;
/** O que ela declarou ter posto na saúde, em parte dos impostos (0,22). Há quem escreva a fração no lugar do percentual, e quem erre a conta toda. */
const declarou = (ibge) => { const p = percentual(minimos[ibge]?.[0]); return p !== null && p > 0 && p <= 100 ? p / 100 : undefined; };
/** Salários que dão menos da metade do que o relatório de pessoal diz ter custado quem trabalha lá: ela lançou uma parte como aposentadoria ou noutra linha. */
const poucoSalario = (ibge, v) => v < (pessoal[ibge]?.[2] ?? 0) / 2;
/** As partes de cada governo, em reais, prontas para a tela. */
function junta(cod, valores, porque = {}) {
  const tem = valores.filter((v) => v !== null), por100 = em100(tem), devolve = (lista) => valores.map((v) => (v === null ? null : lista.shift()));
  if (cod === "impostos") return { p: devolve(por100), ...porque };
  const t = emReais(tem.reduce((a, b) => a + b, 0));
  return cod === "contas" ? { t, v: devolve(tem.map(emReais)), p: devolve(tem.map((v) => Math.ceil(v / 1e6))), ...porque } : { t, p: devolve(por100), ...porque };
}
mkdirSync(`${pasta}/juntos`, { recursive: true });
function gravar(ibge, dado) { const texto = JSON.stringify(dado); tamanhos.push(Buffer.byteLength(texto)); writeFileSync(`${pasta}/juntos/${ibge}.json`, texto); }
const doLugar = (emendas, paradas) => ({ emendas: { ano: anoDasEmendas, v: [...emendas.map(extenso), extenso(emendasDoPais)] }, obras: { em: mesAno(obras.data_base), v: [...paradas, obras.brasil.total[0]] } });
for (const c of docCidades.cidades) {
  if (c.ibge === 53 || (so.length && !so.includes(String(c.ibge)))) continue;
  if (c.ano === ANO && !brutas[c.ibge]?.length) semReceita.push(c.nome);
  if (c.ano === ANO && !elementos[c.ibge]?.length) semElementos.push(c.nome);
  const conta = problema(c), receita = receitaDe(c.ibge), divida = dividaEm(c.ibge, "mun"), partes = {};
  for (const [area, cod] of Object.entries(DADOS)) partes[area] = daPrefeitura(cod, { conta, gasto: c.f[cod]?.[0], receita, pop: c.pop, declarou: area === "saude" ? declarou(c.ibge) : undefined });
  for (const quais of DIRETOS) {
    const v = empenhou(quais, c.ibge);
    partes[quais] = conta && conta !== "repasse" ? { por: conta } : !(v > 0) ? { por: quais } : trocouAsLinhas(elementos[c.ibge]) || (quais === "salarios" && poucoSalario(c.ibge, v)) ? { por: "duvida" } : { v };
  }
  partes.impostos = impostoDaPrefeitura({ conta, receita, deducoes: deducoesDe(c.ibge), antes: anteriores.map((a) => cobrou("prefeitura", receitaDe(c.ibge, a), deducoesDe(c.ibge, a))) });
  partes.contas = divida ? { v: Math.max(0, divida.liquida) } : { por: "divida" };   // quem tem mais dinheiro guardado do que dívida entra com zero: a sobra de um não paga a dívida do outro
  const doAno = Object.fromEntries(Object.entries(partes).map(([cod, { v = null, por, g, estado, uniao }]) => {
    if (cod === "contas") return [cod, junta(cod, [v, Math.max(0, doEstadoDe[c.uf].contas), dividaFederal], por ? { por } : {})];
    const outros = [mediaOuRepasse(doEstadoDe[c.uf][cod] * c.pop, estado ?? 0), mediaOuRepasse(daUniao[cod] * c.pop, uniao ?? 0)], mais = outros.map((o) => (o.mais ? 1 : 0));
    if (mais.includes(1)) contas[`${cod}: recebe acima da média`] = (contas[`${cod}: recebe acima da média`] ?? 0) + 1;
    return [cod, junta(cod, [v, ...outros.map((o) => o.v)], { ...(por ? { por } : {}), ...(g ? { g: emReais(g) } : {}), ...(mais.includes(1) ? { mais } : {}) })];
  }));
  for (const [cod, { por }] of Object.entries(partes)) { const k = `${cod}: ${por ?? "fecha"}`; contas[k] = (contas[k] ?? 0) + 1; }
  gravar(c.ibge, { ano: ANO, ...(c.ano && c.ano !== ANO ? { ultima: c.ano } : {}), gente: gente(c.pop), ...doAno, ...doLugar([emendasDe(c, "mun")?.total ?? 0, emendasDoEstado[c.uf].total], [obras.mun[c.ibge]?.[0] ?? 0, obras.uf[c.uf]?.total[0] ?? 0]) });
}
if (!so.length || so.includes(String(BRASILIA))) {
  const areas = Object.fromEntries(Object.entries(doEstadoDe.DF).map(([cod, v]) => [cod, junta(cod, cod === "contas" ? [Math.max(0, v), dividaFederal] : [v * df.pop, (comFundo[cod] ?? daUniao[cod]) * df.pop])]));
  gravar(BRASILIA, { ano: ANO, gente: gente(df.pop), ...areas, ...doLugar([emendasDoEstado.DF.total], [obras.mun[BRASILIA]?.[0] ?? 0]) });   // as obras que têm Brasília como lugar, como na página dela: a lista do DF tem também contratos que só foram assinados lá
}
console.log(`${tamanhos.length} lugares, ${(tamanhos.reduce((a, b) => a + b, 0) / 1e6).toFixed(1)} MB; contas de ${ANO}, emendas de ${anoDasEmendas}, obras de ${mesAno(obras.data_base)}`);
if (semReceita.length) console.log(`  ${semReceita.length} cidades com a conta de ${ANO} e sem a receita em data/raw/siconfi/dca-ic, que pode estar velho (scripts/natureza.py): ${semReceita.join(", ")}`);
if (semElementos.length) console.log(`  ${semElementos.length} cidades com a conta de ${ANO} e sem os salários e as compras: rode scripts/natureza.py de novo, ou ela não os declarou: ${semElementos.join(", ")}`);
for (const [k, n] of Object.entries(contas).sort()) console.log(`  ${k} ${n}`);
await site.fechar();
process.exit(0);
