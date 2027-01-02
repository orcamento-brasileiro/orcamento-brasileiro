// Os postos, os hospitais e as escolas públicas de cada cidade, para o mapa visto de perto:
//
//     node scripts/pontos.mjs <pasta> <cnes_estabelecimentos_csv.zip> <schools_2023.gpkg> <BR_localidades_2022.gpkg>     # todas as cidades, em meio minuto
//
//   <pasta>/pontos/<ibge>.json = {
//     c: [longitude, latitude, km]     a sede, onde a cidade está (o meio do município costuma cair no mato), e até onde vai quase tudo o que há em volta dela
//     s: [[nome, longitude, latitude]]     saúde: postos, pronto-socorros e hospitais de órgão público
//     e: [[nome, longitude, latitude]]     escolas públicas abertas
//   }
//
// De onde vêm: o cadastro de estabelecimentos de saúde, do Ministério da Saúde (CNES, o mesmo arquivo de pipeline/src/orcamento_pipeline/unidades_saude.py), e o catálogo de
// escolas do Inep, com o lugar de cada uma, organizado pelo Ipea (https://www.ipea.gov.br/geobr/data_gpkg/schools/2023/schools_2023.gpkg). A sede é a das Localidades de 2022, do IBGE.
// O lugar é o que cada prefeitura escreveu no cadastro, e pode estar errado: o que cai longe da cidade dela fica de fora, e o que não cabe no mapa também.
import { spawn } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { createInterface } from "node:readline";
import { DatabaseSync } from "node:sqlite";
import { caixa, foraDe, pontos } from "../src/malha.js";
import { temContato, temCpf } from "./cpf.mjs";
import { nomeDoLugar } from "./nomes.mjs";

const [pastaDita, zip, escolas, localidades] = process.argv.slice(2);
if (!localidades) throw new Error("diga: node scripts/pontos.mjs <pasta> <cnes_estabelecimentos_csv.zip> <schools_2023.gpkg> <BR_localidades_2022.gpkg>");
const pasta = `${resolve(pastaDita)}/pontos`, daqui = (nome) => JSON.parse(readFileSync(new URL(`../src/${nome}.json`, import.meta.url), "utf8")), CIDADES = daqui("cidades"), malha = daqui("malha");
const porCodigo = new Map(), porNome = new Map(), chave = (uf, nome) => `${uf} ${nome.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replace(/[^a-z]/g, "")}`;
for (const [nome, uf, ibge] of CIDADES) {
  const aneis = malha.mun[ibge]?.slice(2).map(pontos), c = { nome, ibge, aneis, b: aneis && caixa(aneis), s: [], e: [] };
  porCodigo.set(String(ibge).slice(0, 6), c);   // o CNES não traz o último número
  porNome.set(chave(uf, nome), c);
}
let longe = 0, semLugar = 0;
const grau5 = (n) => Math.round(n * 1e5) / 1e5, LONGE = 30;   // milésimos de grau, uns 3 km: o contorno é simples, e há distrito na divisa
function por(c, tipo, nome, lng, lat) {
  const x = (lng + 75) * 1000, y = (6 - lat) * 1000;
  if (!Number.isFinite(x + y) || (c.b && (x < c.b[0] - LONGE || x > c.b[2] + LONGE || y < c.b[1] - LONGE || y > c.b[3] + LONGE || foraDe(c.aneis, [x, y], LONGE)))) return void (Number.isFinite(x + y) ? longe++ : semLugar++);
  c[tipo].push([nomeDoLugar(nome, c.nome), grau5(lng), grau5(lat)]);
}

// ---- A saúde ----
const TIPOS = new Set(["1", "2", "71", "72", "20", "21", "73", "5", "7", "15", "62"]);   // posto e unidade básica, pronto-socorro e pronto atendimento, hospital
const NAO_SE_VAI = /^SAMU\b|MELHOR EM CASA|PENITENC|PRES[IÍ]DIO|CADEIA P|PRISIONAL|PENAL\b|DETEN[CÇ]|RESSOCIALIZA|CUST[OÓ]DIA|S[OÓ]CIO ?-?EDUCA|\bCASE\b/i;
const abrir = spawn("unzip", ["-p", resolve(zip)]), linhas = createInterface({ input: abrir.stdout.setEncoding("latin1") });
let col = null, semCidade = 0;
for await (const linha of linhas) {
  const v = linha.split(";").map((t) => t.replace(/^"|"$/g, "").trim());
  if (!col) { col = Object.fromEntries(v.map((n, i) => [n, i])); for (const n of ["CO_IBGE", "NO_FANTASIA", "TP_UNIDADE", "NU_LATITUDE", "NU_LONGITUDE", "CO_NATUREZA_JUR", "CO_MOTIVO_DESAB"]) if (col[n] === undefined) throw new Error(`o CNES mudou de forma: falta ${n}`); continue; }
  // Natureza 1…: órgão ou entidade pública. O motivo de desativação vazio: está aberto. O SAMU, o atendimento em casa e o posto dentro do presídio não são lugares aonde a pessoa vai.
  if (!TIPOS.has(v[col.TP_UNIDADE]) || !v[col.CO_NATUREZA_JUR].startsWith("1") || v[col.CO_MOTIVO_DESAB] || NAO_SE_VAI.test(v[col.NO_FANTASIA])) continue;
  const c = porCodigo.get(v[col.CO_IBGE]);
  if (c) por(c, "s", v[col.NO_FANTASIA], Number(v[col.NU_LONGITUDE] || NaN), Number(v[col.NU_LATITUDE] || NaN)); else semCidade++;
}

// ---- As escolas ----
const banco = new DatabaseSync(resolve(escolas), { readOnly: true });
for (const e of banco.prepare(`select geom, abbrev_state uf, name_muni cidade, name_school nome from schools_2023 where admin_category = 'Pública' and service_restriction <> 'ESCOLA PARALISADA'`).iterate()) {
  const c = porNome.get(chave(e.uf, e.cidade)), g = Buffer.from(e.geom), aqui = 8 + [0, 32, 48, 48, 64][(g[3] >> 1) & 7] + 5;   // o cabeçalho do GeoPackage, a caixa, e o do ponto
  if (!c) { semCidade++; continue; }
  if (g.length >= aqui + 16) por(c, "e", e.nome, g.readDoubleLE(aqui), g.readDoubleLE(aqui + 8)); else semLugar++;
}

// ---- A sede ----
const sedes = new Map(new DatabaseSync(resolve(localidades), { readOnly: true }).prepare("select CD_MUN ibge, LAT_LOCALIDADE lat, LONG_LOCALIDADE lng from BR_localidades_2022 where SCT_LOCALIDADE = 'Sede Municipal'").all().map((s) => [Number(s.ibge), [s.lng, s.lat]]));
/** A sede e a distância em que cabem quatro de cada cinco dos lugares em volta dela. Fernando de Noronha não tem sede na lista: vale o meio dos lugares. */
function centro(c, todos) {
  const [lng, lat] = sedes.get(c.ibge) ?? [1, 2].map((i) => todos.reduce((s, p) => s + p[i], 0) / todos.length), lado = Math.cos((lat * Math.PI) / 180);
  const perto = todos.map((p) => 111.32 * Math.hypot((p[1] - lng) * lado, p[2] - lat)).filter((d) => d < 15).sort((a, b) => a - b);
  return [grau5(lng), grau5(lat), Math.round(10 * Math.max(0.8, perto[Math.floor(perto.length * 0.8)] ?? 0)) / 10];
}
mkdirSync(pasta, { recursive: true });
let bytes = 0, s = 0, e = 0;
const vazias = [];
for (const c of porCodigo.values()) {
  const todos = [...c.s, ...c.e], porOrdem = (l) => l.sort((a, b) => a[0].localeCompare(b[0], "pt-BR"));
  if (!todos.length) vazias.push(c.nome);
  if (!todos.length && !sedes.has(c.ibge)) continue;
  const dado = { c: centro(c, todos), s: porOrdem(c.s), e: porOrdem(c.e) }, texto = JSON.stringify(dado);
  if (temCpf(dado) || temContato(dado)) throw new Error(`há CPF ou telefone nos pontos de ${c.ibge}`);
  writeFileSync(`${pasta}/${c.ibge}.json`, texto);
  bytes += Buffer.byteLength(texto); s += c.s.length; e += c.e.length;
}
console.log(`${porCodigo.size - vazias.length} cidades, ${(bytes / 1e6).toFixed(1)} MB: ${s} lugares da saúde e ${e} escolas; ${semLugar} sem o lugar no cadastro e ${longe} fora da cidade deles; ${semCidade} sem cidade; sem nenhum: ${vazias.join(", ") || "nenhuma"}`);
