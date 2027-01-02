// A busca do Início como ela é hoje, medida com as mesmas perguntas: a primeira linha do resultado vale como "abriu", e as três primeiras como "ofereceu".
import { readFileSync } from "node:fs";
import { buscaNosAssuntos } from "../../src/perguntas.js";
import { achadosDe } from "../../src/inicio.js";
import { daCidade } from "../../src/lugar.js";
import { telaDo } from "./medir.mjs";
import { CIDADES, MINHA } from "./caminhos.mjs";

const deRota = (a) => { const m = /^#\/(estado\/|brasil\/|de\/(\d+)\/)?(.*)$/.exec(a); return m ? [m[1]?.startsWith("estado") ? "e" : m[1]?.startsWith("brasil") ? "b" : m[2] ? `outra${m[2]}` : "c", m[3]] : ["site", a]; };
export function buscaDeHoje(pasta) {
  const ler = (f) => JSON.parse(readFileSync(`${pasta}/${f}.json`, "utf8")), lugar = daCidade(MINHA), procurar = buscaNosAssuntos(ler("tudo/3170206"), lugar, ler("3170206")), dados = ler("busca/brasil");
  return (frase) => ({ linhas: [...achadosDe(frase, procurar, MINHA, dados).matchAll(/<a href="([^"]+)"/g)].map((m) => deRota(m[1])) });
}
export function julgarBusca(p, { linhas }, existe) {
  const nao = p.temas.some((t) => t.startsWith("n:"));
  if (!linhas.length) return nao ? "recusou" : "calou";
  if (nao) return "ofereceu";
  if (p.temas[0].startsWith("f:")) return p.temas[0] === "f:politico" && linhas[0][0] === "site" ? "certo" : "errado";
  const fora = /^(mun|uf|amb)/.test(p.lugar ?? ""), querem = new Set(p.temas.map((t) => telaDo(t, p.lugar === "estado" ? "estado" : p.lugar === "brasil" ? "brasil" : "cidade", existe)));
  const bate = ([k, r]) => !fora && querem.has(`${k}:${r}`);
  return bate(linhas[0]) ? "certo" : linhas.slice(0, 3).some(bate) ? "opcoes" : "opcoes sem a certa";
}
