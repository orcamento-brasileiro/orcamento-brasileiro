// O modelo de linguagem que já vem no iPhone (ios/Orcamento/Modelo.swift) ajuda em duas coisas: escolher a tela que responde à pergunta e contar o que há nela. Ele nunca dá um número por
// conta própria: recebe o texto da tela, feito pelo programa com os nossos dados, e a frase dele só aparece se cada número, e cada "subiu" ou "caiu", estiver nesse texto. Senão, fica a
// resposta do programa. Contar está desligado (CONTA): conferir os números não basta. Um modelo pequeno, medido em 01/01/2027, escreveu frases com os números certos e o sentido errado
// ("sim, a cidade é perigosa"), e elas passaram. Sem o modelo, ou se ele demora, tudo segue como antes (entende.js e responde.js). Não sabe nada da tela, para dar para testar sozinho (teste/modelo.test.js).
import { semMarcas, simples } from "./texto.js";

const limpo = (t) => semMarcas(String(t ?? "")).replace(/<[^>]*>/g, "").replaceAll("&nbsp;", " ").replace(/\u00a0/g, " ").replace(/\s+/g, " ").trim();
const ESPERA = 7000;
const antes = (p, ms = ESPERA) => Promise.race([p, new Promise((r) => setTimeout(r, ms, null))]);

// ---- Escolher a tela ----
/** Só liga depois de medir o modelo do aparelho. Um aberto de 0,5 GB (Qwen3.5-0.8B), nas 38 perguntas reservadas em que o nosso ficou em dúvida, acertou 12 e errou 24: melhor mostrar as opções. */
export const ESCOLHE = false;
export const NENHUMA = "nenhuma destas", PAPO = "só está conversando";
const ESCOLHER = `Você ajuda num aplicativo brasileiro que mostra para onde vai o dinheiro público. Leia o que a pessoa disse e escolha, na lista, a tela que responde.
Regras:
- A pessoa pode falar errado, com gíria, ou ter a fala transcrita com erro. Entenda o sentido.
- Se ela continua o assunto de antes ("e no estado?", "e em 2022?", "por quê?"), leve em conta a conversa.
- Se nenhuma tela responde, ou se ela pede um dado que a lista não tem, escolha "${NENHUMA}".
- Se ela só cumprimenta, agradece ou puxa conversa, escolha "${PAPO}".`;
const LUGARES = { cidade: "a cidade da pessoa", estado: "o estado", brasil: "o Brasil", nada: "não disse" };
/** O pedido para o modelo escolher. `telas`: [[nome, tema]…], sem repetir nome; `conversa`: [[pergunta, resposta]…], as últimas. */
export function pedidoDeEscolha(pergunta, telas, conversa = []) {
  const falas = conversa.slice(-2).map(([p, r]) => `Pessoa: ${limpo(p)}\nAplicativo: ${limpo(r).slice(0, 200)}`).join("\n");
  return { instrucoes: ESCOLHER, texto: `${falas ? `A conversa até agora:\n${falas}\n\n` : ""}A pessoa disse agora: "${limpo(pergunta)}"\n\nAs telas:\n${telas.map(([n]) => `- ${n}`).join("\n")}\n- ${NENHUMA}\n- ${PAPO}`, campos: [["tela", [...telas.map(([n]) => n), NENHUMA, PAPO]], ["lugar", Object.values(LUGARES)]] };
}
/** O que o modelo escolheu, no formato do entende.js. O lugar que a pessoa disse com todas as letras vale mais do que o que o modelo achou. */
export function escolhido(r, telas, lido, anterior) {
  if (!r?.tela) return null;
  if (r.tela === PAPO) return { ...lido, faz: "nao", tema: "n:papo" };
  if (r.tela === NENHUMA) return { ...lido, faz: "nao", tema: lido.tema.startsWith("n:") ? lido.tema : "n:sem-dado" };
  const tema = telas.find(([n]) => n === r.tela)?.[1];
  if (!tema) return null;
  const lugar = Object.keys(LUGARES).find((k) => LUGARES[k] === r.lugar), onde = lido.onde.dito ? lido.onde : lugar && lugar !== "nada" ? { ...lido.onde, lugar } : anterior && !/^[fn]:/.test(anterior.tema) ? anterior.onde : lido.onde;
  return { ...lido, faz: "abrir", tema, onde };
}

// ---- Contar a resposta ----
/** Só liga depois de medir, lendo as frases uma a uma. */
export const CONTA = false;
const CONTAR = `Você conta, em português do Brasil, o que um aplicativo de dinheiro público sabe. Responda à pergunta usando só os fatos dados.
Regras:
- Uma a três frases curtas, com palavras de conversa. Comece pela resposta.
- Copie os números exatamente como estão nos fatos, com a unidade. Não faça contas. Não use nenhum número que não esteja neles.
- Diga o ano quando ele estiver nos fatos.
- Não dê opinião, não elogie, não acuse e não diga em quem votar.
- Se os fatos não respondem à pergunta, diga o que eles mostram e que o resto você não sabe.`;
export const pedidoDeConto = (pergunta, fatos) => ({ instrucoes: CONTAR, texto: `Os fatos:\n${fatos}\n\nA pergunta: "${limpo(pergunta)}"`, campos: [] });

const UNIDADE = { mil: "mil", mi: "mi", milhao: "mi", milhoes: "mi", bi: "bi", bilhao: "bi", bilhoes: "bi", tri: "tri", trilhao: "tri", trilhoes: "tri", "%": "%" };
/** Os números de um texto, cada um com a unidade dele: "R$ 1,4 bilhão" e "1,4 bi" são o mesmo; "1,4 mi" não. */
export function numeros(texto) {
  const t = limpo(texto).replace(/por cento/g, "%"), fora = [];
  for (const m of t.matchAll(/\d+(?:[.,]\d+)*/g)) fora.push(`${m[0].replace(/\./g, "").replace(/,0+$/, "")} ${UNIDADE[simples(/^\s?([\p{L}%]+)/u.exec(t.slice(m.index + m[0].length))?.[1] ?? "") || /^\s?(%)/.exec(t.slice(m.index + m[0].length))?.[1]] ?? ""}`.trim());
  return fora;
}
/** O que muda o sentido sem ser número: só pode ser dito se os fatos também dizem. */
const SO_COM_FATO = [/\b(?:aument|cresc|subi|mais que|maior que)/, /\b(?:diminu|cai[ur]|caiu|reduz|menos que|menor que)/, /\b(?:metade|dobro|triplo|terco|quarto|quinto|vezes)\b/, /\b(?:melhor|pior)/, /\b(?:corrup|roub|desvi|ladr|culpa|incompet|escandal|irregular|ilegal|fraude)/, /\b(?:vot[aeo]r?|candidat|eleic)/, /\b(?:primeir|ultim|lider|campe)/];
/** Número por extenso ("dois", "cem milhões") só se os dados também dizem; depois de um algarismo, é a unidade dele. */
const POR_EXTENSO = /(?<!\d )\b(?:dois|duas|tres|quatro|cinco|seis|sete|oito|nove|dez|vinte|trinta|cem|cento|mil|milhao|milhoes|bilhao|bilhoes|trilhao|trilhoes)\b/g;
/** A frase do modelo pode aparecer? Cada número tem de estar nos fatos, com a mesma unidade. */
export function confere(frase, fatos) {
  const f = limpo(frase), tem = new Set(numeros(fatos)), s = simples(f), dos = simples(limpo(fatos));
  if (!f || f.length > 420 || /https?:|www\./.test(f)) return false;
  return numeros(f).every((n) => tem.has(n)) && SO_COM_FATO.every((r) => !r.test(s) || r.test(dos)) && (s.match(POR_EXTENSO) ?? []).every((w) => (dos.match(POR_EXTENSO) ?? []).includes(w)) && !/\b(?:fatos|instruc|modelo de linguagem)\b/.test(s);
}

/** O modelo inteiro, em cima de um `chamar(pedido)` que devolve {tela, lugar} ou {texto}, ou {erro}. */
export const comModelo = (chamar) => ({
  async escolher(pergunta, telas, lido, conversa, anterior) { const r = await antes(chamar(pedidoDeEscolha(pergunta, telas, conversa)).catch(() => null)); return r && !r.erro ? escolhido(r, telas, lido, anterior) : null; },
  async contar(pergunta, fatos) { const r = await antes(chamar(pedidoDeConto(pergunta, fatos)).catch(() => null)), t = r?.texto && limpo(r.texto.replace(/[*_#]+/g, "")); return t && confere(t, fatos) ? t : null; },
});
