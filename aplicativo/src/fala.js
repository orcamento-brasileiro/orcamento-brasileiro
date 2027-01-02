// A resposta lida em voz alta, com a voz do próprio telefone: nada sai dele. No iPhone, quem fala é ios/Orcamento/Fala.swift, com a melhor voz em português que a pessoa tem; no resto, a do navegador.
import { calarFala, dizerNoAparelho, falaNoAparelho } from "./avisos.js";

export const sabeFalar = () => falaNoAparelho || !!globalThis.speechSynthesis;
let dizendo = false, vez = 0;
export const estaDizendo = () => dizendo;
globalThis.addEventListener?.("voz", ({ detail }) => { if (detail.o === "falou") dizendo = false; });

const NOMES = { mi: ["milhão", "milhões"], bi: ["bilhão", "bilhões"], tri: ["trilhão", "trilhões"] };
/** O texto como se fala: "R$ 1,4 bilhão" vira "1,4 bilhão de reais", e "R$ 14,30", "14 reais e 30 centavos". */
export const paraFalar = (texto) => texto
  .replace(/R\$[\s\u00a0]?(\d[\d.]*)(?:,(\d+))?(?:[\s\u00a0](mil|mi|bi|tri|milhão|milhões|bilhão|bilhões|trilhão|trilhões)(?!\p{L}))?/gu, (_, inteiro, resto, casa) => {
    const fim = inteiro.endsWith(".") ? "." : "", n = inteiro.replaceAll(".", "");   // o ponto final da frase não é do número
    if (casa) return `${n}${resto ? `,${resto}` : ""} ${NOMES[casa]?.[Number(n) < 2 ? 0 : 1] ?? casa} ${casa === "mil" ? "reais" : "de reais"}${fim}`;
    const centavos = resto ? Number(resto.padEnd(2, "0").slice(0, 2)) : 0, moedas = centavos ? `${centavos} ${centavos === 1 ? "centavo" : "centavos"}` : "";
    return `${n === "0" && moedas ? moedas : `${n} ${n === "1" ? "real" : "reais"}${moedas && ` e ${moedas}`}`}${fim}`;
  })
  .replace(/(\d)[\s\u00a0]?%/g, "$1 por cento").replaceAll("\u00a0", " ");

/** Quando acaba de ler, chega o recado "falou" (ouvir.js). Quem manda calar não recebe recado nenhum. */
export function dizer(texto) {
  calarVoz();
  dizendo = true;
  const minha = vez, frase = paraFalar(texto);
  if (falaNoAparelho) return dizerNoAparelho(frase);
  const acabou = () => { if (minha === vez) dispatchEvent(new CustomEvent("voz", { detail: { o: "falou" } })); };
  speechSynthesis.speak(Object.assign(new SpeechSynthesisUtterance(frase), { lang: "pt-BR", onend: acabou, onerror: acabou }));
}
export function calarVoz() {
  vez += 1;
  if (!dizendo) return;
  dizendo = false;
  if (falaNoAparelho) calarFala();
  else speechSynthesis.cancel();
}
/** O botão "Ouvir" de uma resposta: o segundo toque para. */
export const ouvirOuParar = (texto) => (dizendo ? calarVoz() : dizer(texto));
