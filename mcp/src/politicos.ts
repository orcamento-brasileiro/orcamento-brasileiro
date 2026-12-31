/** Achar um deputado federal ou senador pelo que a pessoa escreveu: "Nikolas Ferreira", "senadora Damares", "Átila Lira/PI". */
import { distancia, normal, UFS } from "./lugares";

type Casa = "C" | "S";
/** Linha de dados/emendas/politicos.json (pipeline/…/mcp_emendas.py): [id, nome, uf, casa, partido, página no site, nomes
 *  na CGU, nomes para a busca separados por "|", total pago]. A casa é uma lista [ano, casa] para quem mudou de Casa. */
export type Politico = [string, string, string | null, Casa | [number, Casa][] | null, string | null, string | null, string[], string, number];

/** A Casa em que a pessoa estava naquele ano; para quem já tinha saído do Congresso, a última. */
export function casaEm(p: Politico, ano: number): Casa | null {
  if (!Array.isArray(p[3])) return p[3];
  let c = p[3][0][1];
  for (const [de, casa] of p[3]) if (ano >= de) c = casa;
  return c;
}
const NOME_CASA = { C: "Câmara", S: "Senado" } as const;
export const nomeCasa = (c: Casa | null) => (c ? NOME_CASA[c] : undefined);
/** "Senado desde 2023; antes, Câmara" */
export function carreira(p: Politico): string | undefined {
  if (!Array.isArray(p[3])) return nomeCasa(p[3]);
  return p[3].map(([de, c], i) => (i ? `${NOME_CASA[c]} desde ${de}` : NOME_CASA[c])).reverse().join("; antes, ");
}
export const rotuloPolitico = (p: Politico) => (p[2] ? `${p[1]}/${p[2]}` : p[1]);

export type AchadoPolitico = { politico: Politico } | { candidatos: Politico[] };

/** O nome sem o cargo na frente nem o partido e o estado no fim: "Dep. Fulano de Tal (PT/SP)" → ["fulano de tal", "SP"]. */
export function separar(texto: string): [nome: string, uf: string | null] {
  let uf: string | null = null;
  const m = texto.trim().match(/^(.*?)[\s,]*[(/\-–][\s(]*(?:[\p{L}]+\s*[/\-–]\s*)?([A-Za-z]{2})\)?$/u);
  let nome = texto;
  if (m && UFS.has(m[2].toUpperCase())) { nome = m[1]; uf = m[2].toUpperCase(); }
  return [normal(nome).replace(/^(?:o |a )?(?:ex )?(?:deputad[oa]|dep|senador[a]?|sen)(?: federal)? (?=\S)/, ""), uf];
}

export function acharPolitico(lista: Politico[], texto: string): AchadoPolitico {
  // O código que as mensagens de nome repetido dão ("atila-lira-pi-2")
  const id = texto.trim().toLowerCase();
  if (id.includes("-")) { const p = lista.find((x) => x[0] === id); if (p) return { politico: p }; }
  const [n, uf] = separar(texto);
  if (n.length < 3) return { candidatos: [] };
  const daqui = uf ? lista.filter((p) => p[2] === uf) : lista;
  const nomes = (p: Politico) => p[7].split("|");
  const palavras = n.split(" ");
  const tem = (nome: string) => { const t = ` ${nome} `; return palavras.every((w) => t.includes(` ${w} `)); };

  const exatos = daqui.filter((p) => nomes(p).includes(n));
  // Uma palavra só ("Ismael") pode ser o nome de um e um pedaço do nome de outro: melhor perguntar.
  if (exatos.length && palavras.length === 1 && !uf) {
    const outros = daqui.filter((p) => !exatos.includes(p) && tem(normal(p[1])));
    if (outros.length) return { candidatos: [...exatos, ...outros].slice(0, 15) };
  }
  if (exatos.length === 1) return { politico: exatos[0] };
  if (exatos.length) return { candidatos: exatos };
  // Todas as palavras no nome parlamentar de uma pessoa só: é ela. Só no nome completo, é um candidato.
  const parciais = daqui.filter((p) => tem(normal(p[1])));
  const completos = daqui.filter((p) => !parciais.includes(p) && nomes(p).some(tem));
  if (parciais.length === 1 && !completos.length) return { politico: parciais[0] };
  if (parciais.length || completos.length) return { candidatos: [...parciais, ...completos].slice(0, 15) };
  const limite = n.length <= 6 ? 1 : 2;
  return { candidatos: daqui.filter((p) => nomes(p).some((x) => distancia(x, n, limite) <= limite)).slice(0, 15) };
}
