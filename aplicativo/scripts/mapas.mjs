// Os números dos mapas e o que a busca procura:
//
//     node --max-old-space-size=4000 scripts/mapas.mjs <pasta>      # depois de dados.mjs: a saúde e a educação são as das telas de cada cidade
//
//   <pasta>/mapa/brasil.json = {
//     ano, cidades: {origem, saude, educacao}, duvida: [ibge], emendas, obras: {em, total, semCidade}     o ano das contas; quantas cidades entraram em cada mapa; as que
//         ficaram de fora porque a conta entregue pode ter erro; o ano das emendas; o mês da lista do TCU
//     uf: {uf: {n, origem, saude, educacao, meio: {origem, saude, educacao}, emendas, quem: [[nome, R$]], obras, mi, nota}}     e "BR", o país; `n`, quantas cidades tem;
//         `meio`, o da cidade do meio: metade tem isso ou mais. Brasília não tem prefeitura, e só tem as emendas e as obras
//     mun: {ibge: [do estado, de Brasília, do fundo das escolas, da própria cidade, empréstimos, saúde, educação, obras paradas, emendas, nota, posição]}
//   }
//   Os cinco primeiros são de cada R$ 100 que a prefeitura recebeu e somam 100; a saúde e a educação, de cada R$ 100 que ela gastou. Sem conta que sirva, null.
//   As emendas da cidade vêm em reais (o mesmo total do Início) e, no estado, `mi` é o de `emendas`, em milhões, para a cor. A nota é a do IBDM, o índice da vida na cidade, vezes
//   cem, com o lugar dela entre todas; `nota`, no estado, é a da cidade do meio.
//   <pasta>/rostos/brasil.json = {nome: a foto de quem mandou mais emendas, para abrir sem internet}
//   <pasta>/busca/brasil.json = {politicos: [[nome, cargo, "mg/fulano"]], obras: [[ibge, [nomes]]]}
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { repartir, soma } from "./areas.mjs";
import { temContato, temCpf } from "./cpf.mjs";
import { abrirSite } from "./site.mjs";
import { emReais } from "./somar.mjs";

const [pastaDita] = process.argv.slice(2);
if (!pastaDita) throw new Error("diga a pasta: node --max-old-space-size=4000 scripts/mapas.mjs <pasta>");
const pasta = resolve(pastaDita), ler = (caminho) => JSON.parse(readFileSync(fileURLToPath(new URL(`../../${caminho}`, import.meta.url)), "utf8")), daPasta = (caminho) => JSON.parse(readFileSync(`${pasta}/${caminho}.json`, "utf8"));
const CIDADES = JSON.parse(readFileSync(new URL("../src/cidades.json", import.meta.url), "utf8")), TEMAS = ["origem", "saude", "educacao"];

const site = await abrirSite(), { lib } = site, { docCidades, docEstados } = await lib("cidades"), { avisosDe } = await lib("avisos"), { emendasDe } = await lib("indicadores"), { docObrasParadas, mesAno } = await lib("obras-paradas"), { cargoTopo, docPoliticos } = await lib("politicos");
const indice = ler("site/public/data/indice-cidades/cidades.json").cidades, notas = new Map(indice.map((c) => [String(c[0]), [Math.round(c[4] * 1000), c[5]]]));   // [ibge, nome, uf, moradores, índice, posição…]
const ANO = Math.min(...docEstados.cidades.map((e) => e.ano)), contas = ler(`site/public/data/mapa/anos/${ANO}.json`).mun, paradas = await docObrasParadas();
/** Onde está cada coisa na linha de uma cidade (site/public/data/mapa/anos). */
const GASTOU = 1, SAUDE = 2, EDUCACAO = 3, RECEBEU = 6, PROPRIA = 7, UNIAO = 8, ESTADO = 9, FUNDEB = 10, EMPRESTIMOS = 11, DE_ONDE = [ESTADO, UNIAO, FUNDEB, PROPRIA, EMPRESTIMOS];

// ---- Cada cidade ----
/** As contas do ano não servem: faltou declarar um repasse ("repasse"), e o dinheiro de fora pareceria menor, ou há valor impossível ("duvida"), e nada serve. */
function problema(ibge) {
  const motivos = avisosDe(Number(ibge), "mun").find((a) => a.tipo === "dado")?.anos.find((a) => a.ano === ANO)?.motivos ?? [];
  return !motivos.length ? "" : motivos.every((m) => m.tipo === "falta") ? "repasse" : "duvida";
}
const emendas = Object.fromEntries(docEstados.cidades.map((e) => [e.uf, emendasDe(e, "uf")])), cidadeDe = new Map(docCidades.cidades.map((c) => [c.ibge, c]));
const deFora = (p) => p[0] + p[1] + p[2], fora = { repasse: 0, duvida: 0, semConta: 0 }, mun = {}, somas = {}, doMeio = {}, duvida = [];
for (const [, uf, codigo] of CIDADES) {
  const ibge = String(codigo), v = contas[ibge], obras = paradas.mun[ibge]?.[0] ?? 0, [nota, posicao] = notas.get(ibge) ?? [null, null], emenda = Math.round((uf === "DF" ? emendas.DF : emendasDe(cidadeDe.get(codigo), "mun"))?.total ?? 0);
  const inteira = uf !== "DF" && v?.length >= 21 && v[GASTOU] > 0 && v[RECEBEU] > 0 && [SAUDE, EDUCACAO, ...DE_ONDE].every((i) => v[i] !== null), defeito = problema(ibge), ruim = inteira ? defeito : "semConta";
  if (ruim && uf !== "DF") fora[ruim]++;
  if (defeito === "duvida" && uf !== "DF") duvida.push(codigo);
  const partes = DE_ONDE.map((i) => v?.[i] ?? 0), origem = inteira && !ruim ? repartir(100, partes) : null;
  // As partes somam o que entrou; se não somam, a linha mudou de forma.
  if (origem && Math.abs(soma(partes) / v[RECEBEU] - 1) > 0.005) throw new Error(`as partes da receita de ${ibge} não somam o total`);
  const tela = uf !== "DF" && v?.[GASTOU] > 0 && v[SAUDE] !== null && v[EDUCACAO] !== null && defeito !== "duvida" ? daPasta(ibge) : null,   // só falta a receita? O gasto serve
     parte = (cod) => (tela?.ano === ANO ? tela.areas.find((a) => a.cod === cod) ?? tela.outras?.find((a) => a.cod === cod) : undefined), vale = (a) => (!a ? null : a.texto ? 0 : a.n);
  const linha = [...(origem ?? Array(5).fill(null)), vale(parte("10")), vale(parte("12")), obras, emenda, nota, posicao];
  if (linha.some((n) => n)) mun[ibge] = linha;
  for (const onde of [uf, "BR"]) {
    const s = (somas[onde] ??= { n: 0, origem: DE_ONDE.map(() => 0), gastou: 0, saude: 0, educacao: 0 }), m = (doMeio[onde] ??= { origem: [], saude: [], educacao: [] });
    if (uf !== "DF") s.n++;
    if (origem) { partes.forEach((p, i) => { s.origem[i] += p; }); m.origem.push(deFora(origem)); }
    if (linha[5] !== null && linha[6] !== null) { s.gastou += v[GASTOU]; s.saude += v[SAUDE]; s.educacao += v[EDUCACAO]; m.saude.push(linha[5]); m.educacao.push(linha[6]); }
  }
}
const doMeioDe = (l) => l.sort((a, b) => a - b)[l.length >> 1], cidades = Object.fromEntries(TEMAS.map((t) => [t, doMeio.BR[t].length]));

// ---- Cada estado, e quem mandou mais emendas para ele ----
// Os nomes e as fotos são os do mapa das emendas do site, da versão que está no ar; o total é o do Início e o das telas do estado.
const publicado = ler("site/public/data/emendas-mapa/resumo.json"), baixar = async (caminho) => { const r = await fetch(`${publicado.base}/${caminho}`); if (!r.ok) throw new Error(`${caminho}: ${r.status}`); return r; };
const rostos = await (await baixar("rostos-uf.json")).json(), autores = await (await baixar("autores.json")).json(), porAutor = new Map(docPoliticos.politicos.filter((p) => p.autor).map((p) => [p.autor, p.nome]));
const ANO_DAS_EMENDAS = emendas.MG.ano, oAno = publicado.anos.indexOf(ANO_DAS_EMENDAS);
if (oAno < 0) throw new Error(`o mapa das emendas não tem ${ANO_DAS_EMENDAS}`);
/** O que as telas do estado dizem de cada um: é outra carga dos mesmos pagamentos, e as duas telas têm de dizer o mesmo número. */
const semAcento = (t) => t.normalize("NFD").replace(/\p{M}/gu, "").toUpperCase().trim(), nasTelas = ler("site/public/data/indicadores/emendas.json").autores, codigoDa = Object.fromEntries(docEstados.cidades.map((e) => [e.uf, String(e.ibge)]));
function daTela(onde, autor, v) {
  const aqui = nasTelas[codigoDa[onde]]?.[ANO_DAS_EMENDAS]?.find(([nome]) => semAcento(nome) === semAcento(autor))?.[1];
  if (aqui && Math.abs(v / aqui - 1) > 0.01) console.log(`ATENÇÃO: ${onde}, ${autor}: ${emReais(v)} no mapa das emendas e ${emReais(aqui)} nas telas do estado; fica o das telas`);
  return aqui ?? v;
}
const nomeDe = (autor) => porAutor.get(autor) ?? autor, fotos = {}, uf = {}, semNome = new Set();
for (const onde of [...docEstados.cidades.map((e) => e.uf).sort(), "BR"]) {
  const s = somas[onde], m = doMeio[onde], quem = onde === "BR" ? [] : (rostos.lugares[onde]?.[""]?.[oAno] ?? []).slice(0, 3).map(([i, mil]) => [rostos.autores[i], daTela(onde, rostos.autores[i], mil * 1000)]).sort((a, b) => b[1] - a[1]);
  for (const [autor] of quem) {
    if (!porAutor.has(autor)) semNome.add(autor);
    const foto = autores[autor]?.foto;
    if (foto && !fotos[nomeDe(autor)]) fotos[nomeDe(autor)] = `data:image/jpeg;base64,${Buffer.from(await (await baixar(foto.replace("fotos/", "mini/"))).arrayBuffer()).toString("base64")}`;
  }
  const temConta = onde !== "DF" && m.origem.length > 0, recebeu = onde === "BR" ? soma(Object.values(emendas).map((e) => e.total)) : emendas[onde].total;
  uf[onde] = {
    n: s.n, ...(temConta ? { origem: Math.round((100 * deFora(s.origem)) / soma(s.origem)), saude: Math.round((100 * s.saude) / s.gastou), educacao: Math.round((100 * s.educacao) / s.gastou), meio: Object.fromEntries(TEMAS.map((t) => [t, doMeioDe(m[t])])) } : {}),
    emendas: emReais(recebeu), mi: Math.round(recebeu / 1e6), nota: doMeioDe(indice.filter((c) => onde === "BR" || c[2] === onde).map((c) => Math.round(c[4] * 1000))), quem: quem.map(([autor, v]) => [nomeDe(autor), emReais(v)]), obras: onde === "DF" ? paradas.mun["5300108"]?.[0] ?? 0 : (onde === "BR" ? paradas.brasil : paradas.uf[onde]).total[0],   // o DF tem na lista também contratos que só foram assinados lá
  };
}
const comCidade = soma(Object.values(mun).map((l) => l[7]));
const mapa = { ano: ANO, cidades, duvida, emendas: ANO_DAS_EMENDAS, obras: { em: mesAno(paradas.data_base), total: paradas.brasil.total[0], semCidade: paradas.brasil.total[0] - comCidade }, uf, mun };

// ---- O que a busca procura ----
// O nome de cada obra é o da tela da cidade, já sem telefone nem CPF.
// Quem mudou de cargo tem uma página para cada um: fica a de agora. Quem deixou o governo do estado aparece como eleito, e não como governador.
const politicos = docPoliticos.politicos.filter((p) => p.atual !== false).map((p) => [p.nome, `${cargoTopo(p)}, ${p.uf}`, `${p.uf.toLowerCase()}/${p.slug}`]).sort((a, b) => a[0].localeCompare(b[0], "pt-BR"));
const obras = CIDADES.filter(([, , ibge]) => paradas.mun[ibge]?.[0]).map(([, , ibge]) => {
  const q = daPasta(`tudo/${ibge}`).perguntas["obras-paradas"], lista = q?.b.findLast((b) => b.t === "lista")?.l.filter((l) => !/^[A-Z]{2} · /.test(l.s ?? "")).map((l) => l.n) ?? [];   // a última: em Brasília, a primeira é de quem paga, e nesta há obra de outro lugar, sem cidade
  return [ibge, [...new Set(lista)]];
}).filter(([, l]) => l.length);
const busca = { politicos, obras };
if (temCpf(busca) || temContato(busca)) throw new Error("há CPF ou telefone no que a busca procura");

for (const [nome, dado] of Object.entries({ mapa, rostos: fotos, busca })) {
  mkdirSync(`${pasta}/${nome}`, { recursive: true });
  const texto = JSON.stringify(dado);
  writeFileSync(`${pasta}/${nome}/brasil.json`, texto);
  console.log(`${nome}: ${(Buffer.byteLength(texto) / 1e3).toFixed(0)} KB`);
}
console.log(`contas de ${ANO}: ${TEMAS.map((t) => `${cidades[t]} cidades em ${t}`).join(", ")} (fora: ${fora.semConta} sem a conta inteira, ${fora.repasse} sem um repasse, ${fora.duvida} com valor impossível); emendas de ${ANO_DAS_EMENDAS}; ${mapa.obras.total} obras, ${mapa.obras.semCidade} sem cidade; ${Object.keys(fotos).length} fotos; ${politicos.length} políticos; obras com nome em ${obras.length} cidades`);
if (semNome.size) console.log(`  com o nome como vem nas emendas, sem acento: ${[...semNome].join(", ")}`);
await site.fechar();
process.exit(0);
