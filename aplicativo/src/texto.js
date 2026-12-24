// Funções de texto, sem nada da tela: dá para testar sozinho (teste/texto.test.js).
const TROCA = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

export const escapar = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => TROCA[c]);
export const simples = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();

/** As cidades que começam com o que a pessoa escreveu; depois, as que têm uma palavra que começa assim. A lista já vem da maior para a menor. */
export function procurar(cidades, busca, quantas = 6) {
  const b = simples(busca);
  if (!b) return [];
  const comeco = [], meio = [];
  for (const c of cidades) {
    const n = simples(c[0]);
    if (n.startsWith(b)) comeco.push(c);
    else if (n.includes(` ${b}`)) meio.push(c);
    if (comeco.length === quantas) break;
  }
  return [...comeco, ...meio].slice(0, quantas);
}
