// CPF nunca vai para o aplicativo. É a regra do site (pipeline/src/orcamento_pipeline/cpf.py), e mais uma: o que está escrito no formato de CPF
// (000.000.000-00) sai mesmo quando a conta dos dois últimos dígitos não fecha, porque é o CPF de alguém digitado errado.
const O = String.raw`[^\p{L}\p{N}_]{0,3}`, NAO = String.raw`[^\p{L}\p{N}_]`, ROTULO = String.raw`(?<![\p{L}\p{N}_])cpf(?![a-z])[\s.:ºo-]*(?:n[\s.ºo°]*)?`;
// Com mais de um sinal entre os números ("123. 456.789 - 09"), só quando há sinal nos três lugares: "062025. 23085" são dois números. A vírgula
// antes dos dois últimos dígitos fica de fora: é dinheiro. O que vem depois de outro número com ponto é o meio de um código.
const SINAL = String.raw`[\s./\-\u00ad\u2010-\u2015\u2212\u200b-\u200f\ufeff]`;
const CPF = new RegExp(String.raw`[\s,;:-]*(?:${ROTULO})?(?<!\d)(?<!\d\.)(?:(\d{3})[.,\s]?(\d{3})[.,\s]?(\d{3})${SINAL}{0,3}(\d{2})|(\d{3})${SINAL}{1,3}(\d{3})${SINAL}{1,3}(\d{3})${SINAL}{1,3}(\d{2}))(?!\d)`, "giu");
// Depois da palavra "CPF", de 9 a 12 dígitos já são o de alguém, cortado ou digitado errado. O CNPJ fica, e também o pregão, o processo e o
// convênio ("certificado digital e-CPF, pregão 90001/2026").
const PAPEL = String.raw`(?<![\p{L}\p{N}_])(?:preg|proc|edital|contrat|conv[eê]n|empenho|dispensa|inexig|licita|protocolo|nota|(?:ata|arp|srp|sei|lei|nf)(?![\p{L}\p{N}_]))|r\$`;
const PERTO = new RegExp(String.raw`(?:[\s,;:-]*${ROTULO}|((?<![\p{L}\p{N}_])cpf(?![a-z])(?:(?!${PAPEL})\D){0,30}?))(?<!\d)(?!\d{2}${NAO}?\d{3}${NAO}?\d{3}${O}\d{4}${O}\d{2}(?!\d))(?![\d.\-]{1,15}/(?:19|20)\d{2}(?!\d))\d(?:${O}\d){8,11}(?!\d)`, "giu");
// Na ponta de um nome, de 9 a 11 dígitos são o CPF, inteiro ou cortado; a raiz do CNPJ do microempreendedor novo ("12.345.678 FULANO") tem 8.
const PONTA = /^[^\p{L}\p{N}]*\d(?:[\s./-]{0,3}\d){8,10}(?!\d)(?![\s./-]\d)[\s.-]*|[\s(-]*(?<!\d[\s./-]?)\d(?:[\s./-]{0,3}\d){8,10}\)?(?=(?:[\s-]*(?:mei?|epp|ltda|eireli))?[^\p{L}\p{N}]*$)/giu;
const FONE = /[\s,-]*(?<![\p{L}\p{N}])(?:(?:pix|tel(?:efone)?|fone|cel(?:ular)?|whats\p{L}*|zap)(?!\p{L})[\s:.-]*)+\(?\d[\d\s()./-]{6,}/giu;
// No meio de um texto: o celular com DDD, o telefone depois da palavra "telefone" ou "contato", e o e-mail que não é de órgão público.
const CHAMA = String.raw`(?:[\s,;.–-]*(?<![\p{L}\p{N}])(?:tel(?:efones?)?|fones?|cel(?:ular)?|whats\p{L}*|zap|contatos?|e-?mails?)(?!\p{L})(?:\s+(?:para|de)\s+contato|\s+com\s+[\p{L} ]{2,40}?(?=\s*:))?[\s:.–-]*)`;
const NUMERO = String.raw`\(?0?[1-9][1-9]\)?[\s.-]*\d{4,5}[\s.-]+\d{4}(?!\d)|\(?0?[1-9][1-9]\)?[\s.-]+9\d{8}(?!\d)`;
const CONTATO = new RegExp(String.raw`${CHAMA}+\(?(?:${NUMERO}|9?\d{4}[\s.-]?\d{4}(?!\d))|(?<![\d.,/-])(?:\(?0?[1-9][1-9]\)?[\s.-]+9[\s.]?\d{4}[\s.-]*\d{4}|[1-9][1-9]9\d{4}[\s.-]\d{4})(?![\d/])`, "giu");
const EMAIL = new RegExp(String.raw`${CHAMA}*[\w.+-]+@(?!\S*\.(?:gov|leg|jus|mp)\.br)[\w-]+(?:\.[\w-]+)+`, "giu");
export function semContato(t) {
  const s = /\d{4}|@/.test(t) ? t.replace(EMAIL, " ").replace(CONTATO, " ") : t;
  return s === t ? t : s.replace(/([([])\s*·\s*/g, "$1").replace(/\s{2,}/g, " ").replace(/ (?=[.,;)])/g, "").replace(/[\s:–-]+$/, "").trim();
}
const FORMATO = /\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)/;
const confere = (d) => new Set(d).size > 1 && [9, 10].every((n) => ((([...d.slice(0, n)].reduce((s, x, i) => s + Number(x) * (n + 1 - i), 0) * 10) % 11) % 10) === Number(d[n]));
const digitos = (x) => x.slice(0, 8).join("");   // só um dos dois jeitos de escrever preenche os seus quatro pedaços
const ehCpf = (m, d) => /cpf/i.test(m) || FORMATO.test(m) || confere(d);
export function semCpf(t) {
  for (let antes; t !== antes && /\d{3}|cpf/i.test(t);) {   // sem um número, o seguinte pode ficar perto da palavra "CPF"
    antes = t;
    t = t.replace(CPF, (m, ...x) => (ehCpf(m, digitos(x)) ? "" : m)).replace(PERTO, (_, volta) => volta ?? "").trim();
  }
  return t;
}
/** O nome de uma pessoa ou empresa: sai também o CPF cortado e o telefone. */
export const nomeSemCpf = (t) => (/\d/.test(t) ? semCpf(t).replace(FONE, " ").replace(PONTA, "").trim() : t);
/** Olha todos os textos de um dado; os endereços dos links ficam de fora, que têm números de todo tipo. */
export const temCpf = (v) => algum(v, (t) => ([...t.matchAll(CPF)].some(([m, ...x]) => ehCpf(m, digitos(x))) || t.search(PERTO) >= 0));
export const temContato = (v) => algum(v, (t) => t.search(CONTATO) >= 0 || t.search(EMAIL) >= 0);
function algum(v, olha) {
  if (typeof v !== "string") return v !== null && typeof v === "object" && Object.values(v).some((x) => algum(x, olha));
  return v.length > 8 && olha(v.replace(/<[^<>]*>|https?:\/\/\S+/g, " "));
}
