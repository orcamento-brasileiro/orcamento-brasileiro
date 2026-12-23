// Números e frases em português, sem nada da tela: dá para testar sozinho (teste/texto.test.js).
const NBSP = "\u00a0";
const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
const TROCA = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

export const escapar = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => TROCA[c]);
export const simples = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
export const reais = (v) => `R$${NBSP}${Math.round(v).toLocaleString("pt-BR")}`;

/** "R$ 2,2 milhões", "R$ 276 mil", "R$ 534". */
export function curto(v) {
  const casa = (x) => x.toLocaleString("pt-BR", { maximumFractionDigits: x < 100 ? 1 : 0 });
  if (v >= 999_950_000) return `R$${NBSP}${casa(v / 1e9)}${NBSP}${v < 1_950_000_000 ? "bilhão" : "bilhões"}`;
  if (v >= 999_500) return `R$${NBSP}${casa(v / 1e6)}${NBSP}${v < 1_950_000 ? "milhão" : "milhões"}`;
  if (v >= 1_000) return `R$${NBSP}${Math.round(v / 1e3)}${NBSP}mil`;
  return reais(v);
}

/** "2026-12" → "dezembro"; com outro ano que não o do arquivo, "dezembro de 2025". */
export function nomeMes(m, ano) {
  const [a, n] = m.split("-").map(Number);
  return a === ano ? MESES[n - 1] : `${MESES[n - 1]} de ${a}`;
}
export const maiuscula = (s) => s.charAt(0).toUpperCase() + s.slice(1);
export const pagamentos = (n) => `${n.toLocaleString("pt-BR")} ${n === 1 ? "pagamento" : "pagamentos"}`;

/** Para que é o dinheiro, numa linha da lista. */
export function paraQue(l) {
  if (l.para) return l.para;
  if (l.pedido === "varios") return l.tipo === "Pix" ? "Emenda Pix, com vários usos planejados" : "Vários usos planejados";
  return l.area ? `Para a área de ${l.area.toLowerCase()}` : "O governo não informa para que é";
}

/** Quem recebeu, como se fala: a prefeitura, o governo do estado ou o nome. */
export function quemRecebeu(l, uf) {
  if (uf === "DF" && (l.grupo === "Prefeitura" || l.grupo === "Governo estadual")) return "o governo do Distrito Federal";
  if (l.grupo === "Prefeitura") return "a prefeitura";
  if (l.grupo === "Governo estadual") return "o governo do estado";
  return l.quem;
}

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
