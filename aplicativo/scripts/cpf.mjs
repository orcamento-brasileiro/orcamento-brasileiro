// CPF nunca vai para o aplicativo. É a regra do site (pipeline/src/orcamento_pipeline/cpf.py), e mais uma: o que está escrito no formato de CPF
// (000.000.000-00) sai mesmo quando a conta dos dois últimos dígitos não fecha, porque é o CPF de alguém digitado errado.
const CPF = /[\s,;:-]*(?:\bcpf(?![a-z])[\s.:ºo-]*(?:n[\s.ºo°]*)?)?(?<!\d\.?)(\d{3})[.,\s]?(\d{3})[.,\s]?(\d{3})[\s./-]?\s?(\d{2})(?!\d)/gi;
const FORMATO = /\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)/;
const confere = (d) => new Set(d).size > 1 && [9, 10].every((n) => ((([...d.slice(0, n)].reduce((s, x, i) => s + Number(x) * (n + 1 - i), 0) * 10) % 11) % 10) === Number(d[n]));
const ehCpf = (m, d) => /cpf/i.test(m) || FORMATO.test(m) || confere(d);
export const semCpf = (t) => (/\d{3}/.test(t) ? t.replace(CPF, (m, a, b, c, d) => (ehCpf(m, a + b + c + d) ? "" : m)).trim() : t);
/** Olha todos os textos de um dado; os endereços dos links ficam de fora, que têm números de todo tipo. */
export function temCpf(v) {
  if (typeof v === "string") return v.length > 10 && [...v.replace(/<[^<>]*>|https?:\/\/\S+/g, " ").matchAll(CPF)].some(([m, a, b, c, d]) => ehCpf(m, a + b + c + d));
  return v !== null && typeof v === "object" && Object.values(v).some(temCpf);
}
