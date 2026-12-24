// CPF nunca vai para o aplicativo. É a regra do site (pipeline/src/orcamento_pipeline/cpf.py), e mais uma: o que está escrito no formato de CPF
// (000.000.000-00) sai mesmo quando a conta dos dois últimos dígitos não fecha, porque é o CPF de alguém digitado errado.
const O = String.raw`(?:[^\p{L}\p{N}_]{0,3})`, ROTULO = String.raw`(?<![\p{L}\p{N}])cpf(?![a-z])[\s.:ºo-]*(?:n[\s.ºo°]*)?`;
const CPF = new RegExp(String.raw`[\s,;:-]*(?:${ROTULO})?(?<!\d[./-]?)(\d{3})${O}(\d{3})${O}(\d{3})(?:[^\p{L}\p{N}_,]{0,3})(\d{2})(?!\d)`, "giu");
// Depois da palavra "CPF", de 9 a 12 dígitos já são o de alguém, cortado ou digitado errado. O CNPJ fica.
const PERTO = new RegExp(String.raw`(?:[\s,;:-]*${ROTULO}|((?<![\p{L}\p{N}])cpf(?![a-z])\D{0,30}?))(?<!\d)(?!\d{2}\D?\d{3}\D?\d{3}\D{0,3}\d{4}\D{0,3}\d{2}(?!\d))\d(?:${O}\d){8,11}(?!\d)`, "giu");
// Na ponta de um nome, de 9 a 11 dígitos são o CPF, inteiro ou cortado; a raiz do CNPJ do microempreendedor novo ("12.345.678 FULANO") tem 8.
const PONTA = /^[^\p{L}\p{N}]*\d(?:[\s./-]{0,3}\d){8,10}(?!\d)(?![\s./-]\d)[\s.-]*|[\s(-]*(?<!\d[\s./-]?)\d(?:[\s./-]{0,3}\d){8,10}\)?(?=(?:[\s-]*(?:mei?|epp|ltda|eireli))?[^\p{L}\p{N}]*$)/giu;
const FONE = /[\s,-]*(?<![\p{L}\p{N}])(?:(?:pix|tel(?:efone)?|fone|cel(?:ular)?|whats\p{L}*|zap)(?!\p{L})[\s:.-]*)+\(?\d[\d\s()./-]{6,}/giu;
const FORMATO = /\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)/;
const confere = (d) => new Set(d).size > 1 && [9, 10].every((n) => ((([...d.slice(0, n)].reduce((s, x, i) => s + Number(x) * (n + 1 - i), 0) * 10) % 11) % 10) === Number(d[n]));
const ehCpf = (m, d) => /cpf/i.test(m) || FORMATO.test(m) || confere(d);
export const semCpf = (t) => (/\d{3}|cpf/i.test(t) ? t.replace(CPF, (m, a, b, c, d) => (ehCpf(m, a + b + c + d) ? "" : m)).replace(PERTO, (_, antes) => antes ?? "").trim() : t);
/** O nome de uma pessoa ou empresa: sai também o CPF cortado e o telefone. */
export const nomeSemCpf = (t) => (/\d/.test(t) ? semCpf(t).replace(FONE, " ").replace(PONTA, "").trim() : t);
/** Olha todos os textos de um dado; os endereços dos links ficam de fora, que têm números de todo tipo. */
export function temCpf(v) {
  if (typeof v === "string") {
    const t = v.length > 8 && v.replace(/<[^<>]*>|https?:\/\/\S+/g, " ");
    return !!t && ([...t.matchAll(CPF)].some(([m, a, b, c, d]) => ehCpf(m, a + b + c + d)) || t.search(PERTO) >= 0);
  }
  return v !== null && typeof v === "object" && Object.values(v).some(temCpf);
}
