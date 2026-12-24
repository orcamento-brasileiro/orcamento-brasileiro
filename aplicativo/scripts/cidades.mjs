// A lista das cidades que vai dentro do aplicativo, para a busca funcionar na hora e sem internet: node scripts/cidades.mjs
// Cada uma: [nome, estado, código do IBGE] e, só quando o endereço no site foge da regra de caminho() (src/dados.js), o endereço.
import { writeFileSync } from "node:fs";
import { caminho } from "../src/dados.js";

const lista = await (await fetch("https://orcamentobrasileiro.com.br/cidades/lista.json")).json();
const saida = lista
  .sort((a, b) => b[3] - a[3])
  .map(([nome, uf, endereco, , ibge]) => {
    const c = [nome.replace(" (Distrito Federal)", ""), uf, ibge === 53 ? 5300108 : ibge];
    return caminho(c) === endereco ? c : [...c, endereco];
  });
writeFileSync(new URL("../src/cidades.json", import.meta.url), JSON.stringify(saida));
console.log(`${saida.length} cidades, ${saida.filter((c) => c[3]).length} com endereço próprio`);
