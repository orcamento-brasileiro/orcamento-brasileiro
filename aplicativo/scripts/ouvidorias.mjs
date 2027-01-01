// Os contatos da ouvidoria de cada prefeitura, um arquivo por cidade: node scripts/ouvidorias.mjs <pasta> [códigos do IBGE]. Leva um segundo.
// Vêm de pipeline/referencia/ouvidorias.csv, feito por `uv run ouvidorias` com o que cada prefeitura publica no próprio site (docs/ouvidorias.md).
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

/** Uma linha de CSV, com ou sem aspas. */
const celulas = (linha) => [...linha.matchAll(/(?:^|,)(?:"((?:[^"]|"")*)"|([^,]*))/g)].map(([, a, b]) => (a ?? b ?? "").replaceAll('""', '"').trim());
/** {ibge: {p: a página, t: o telefone, e: o e-mail, tg e eg: os gerais da prefeitura, d: o dia da visita}}; só as cidades com algum contato. Os gerais só vão quando falta o da ouvidoria. */
export function contatos(csv) {
  const [cabeca, ...linhas] = csv.replace(/^\uFEFF/, "").split(/\r?\n/).filter(Boolean).map(celulas), fora = {};
  for (const l of linhas) {
    const o = Object.fromEntries(cabeca.map((k, i) => [k, l[i] ?? ""]));
    const c = { p: /^https?:\/\//.test(o.pagina) && o.pagina, t: o.telefone, e: o.email, tg: !o.telefone && o.telefone_geral, eg: !o.email && o.email_geral };
    if (Object.values(c).some(Boolean)) fora[o.ibge] = { ...Object.fromEntries(Object.entries(c).filter(([, v]) => v)), d: o.data };
  }
  return fora;
}
if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const [pasta, ...so] = process.argv.slice(2);
  if (!pasta) throw new Error("diga a pasta: node scripts/ouvidorias.mjs <pasta> [códigos do IBGE]");
  const todos = Object.entries(contatos(readFileSync(new URL("../../pipeline/referencia/ouvidorias.csv", import.meta.url), "utf8"))).filter(([ibge]) => !so.length || so.includes(ibge));
  mkdirSync(`${pasta}/ouvidorias`, { recursive: true });
  for (const [ibge, c] of todos) writeFileSync(`${pasta}/ouvidorias/${ibge}.json`, JSON.stringify(c));
  console.log(`${todos.length} cidades com contato`);
}
