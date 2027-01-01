// A conta que junta os três governos sem contar o mesmo dinheiro duas vezes (juntos.mjs). Aqui só há contas: dá para testar sozinho (teste/somar.test.js).
//
// O gasto de cada governo numa área (o empenhado das contas do ano, o mesmo que o site mostra) menos o que ele recebeu de outro governo para ela. O que sobra
// é o dinheiro próprio. As linhas do SUS são as de pipeline/src/orcamento_pipeline/volta.py; aqui entram também os convênios.
//
// Fica com quem recebe: o Fundeb (cada estado e prefeitura põe e tira uma parte; o que a União põe a mais nele é dela) e o salário-educação, que não é gasto da educação
// no orçamento federal.

/** As contas do Tesouro (DCA, Anexo I-C) em {linha: valor}, de uma das colunas. */
export const coluna = (linhas, nome) => Object.fromEntries((linhas ?? []).filter((i) => i.coluna === nome).map((i) => [i.conta.split(" ")[0], i.valor]));
export const BRUTAS = "Receitas Brutas Realizadas", DEDUCOES = "Outras Deduções da Receita";

/** As linhas da receita de cada área, por quem mandou o dinheiro. A que começa com "-" sai da conta: está dentro de outra. */
export const REPASSES = {
  10: {
    uniao: ["1.7.1.3.00.0.0", "2.4.1.1.00.0.0", "1.7.1.7.50.0.0", "2.4.1.4.50.0.0"],
    estado: ["1.7.2.3.00.0.0", "2.4.2.1.00.0.0", "1.7.2.4.50.0.0", "2.4.2.2.50.0.0"],
    prefeituras: ["1.7.3.2.50.0.0", "2.4.3.2.50.0.0"],
  },
  12: {
    uniao: ["1.7.1.4.00.0.0", "-1.7.1.4.50.0.0", "1.7.1.5.00.0.0", "2.4.1.2.00.0.0", "1.7.1.7.51.0.0", "2.4.1.4.51.0.0"],
    estado: ["1.7.2.4.51.0.0", "1.7.2.9.52.0.0", "2.4.2.2.51.0.0", "2.4.2.9.51.0.0"],
    prefeituras: ["1.7.3.2.51.0.0", "2.4.3.2.51.0.0"],
  },
};
/** O que um governo recebeu para a área, de cada um dos outros. `receita`: {linha: valor}. */
export function recebeu(cod, receita) {
  const soma = (linhas) => linhas.reduce((s, l) => (l[0] === "-" ? s - (receita[l.slice(1)] ?? 0) : s + (receita[l] ?? 0)), 0);
  return Object.fromEntries(Object.entries(REPASSES[cod]).map(([de, linhas]) => [de, soma(linhas)]));
}

/** Toda cidade recebe dinheiro federal para a saúde, e quase todas mais de R$ 14 por morador por mês. Quem declara menos do que isto deixou de informar. */
const MINIMO_DO_SUS = 5;
/** Os impostos da própria prefeitura (ISS, IPTU, ITBI e o de renda que ela retém) e a parte dela nos dos outros (FPM, ITR, ICMS, IPVA e IPI). A lei manda pôr na saúde 15% disto. */
const DA_CIDADE = ["1.1.1.4.51.1.0", "1.1.1.2.50.0.0", "1.1.1.2.53.0.0"], DA_RENDA = "1.1.1.3.03.0.0";
const BASE_DA_LEI = [...DA_CIDADE, DA_RENDA, "1.7.1.1.51.0.0", "1.7.1.1.52.0.0", "1.7.2.1.50.0.0", "1.7.2.1.51.0.0", "1.7.2.1.52.0.0"];
/** Na saúde, a conta que dá menos da metade do que a lei manda não serve: quase sempre a prefeitura recebeu dinheiro do SUS e não gastou tudo no ano, e ele estaria sendo
 *  tirado do dela. Dizer que ela pôs pouco seria uma acusação, e a maioria dessas cidades declarou ter cumprido a lei. */
const daLei = (receita) => BASE_DA_LEI.reduce((s, l) => s + (receita[l] ?? 0), 0);
/** `declarou`: a parte daqueles impostos que ela disse ao Tesouro ter posto na saúde (0,22). Se a conta dá menos de 60% disso, o motivo é o mesmo: chegou dinheiro do SUS que não foi gasto no ano. */
const naoSepara = (cod, proprio, receita, declarou) => proprio <= 0 || (String(cod) === "10" && proprio < Math.max(0.15 / 2, 0.6 * (declarou ?? 0)) * daLei(receita));
/** Quem diz ter recebido muito mais do que gastou errou algum dos dois números. */
const CABE = 1.5;
/** O dinheiro próprio da prefeitura no ano, em reais, com o que ela recebeu dos outros dois, ou por que não dá para saber: {v, uniao, estado} ou {por}. `conta`: "" ou o que há com as contas do ano ("conta", não entregou;
 *  "naofecha"; "duvida", podem estar erradas; "repasse", não disse quanto arrecadou e recebeu). Quando só não dá para separar o repasse, `g` é tudo o que ela gastou, e o que os
 *  outros dois mandaram continua valendo para a parte deles (mediaOuRepasse). */
export function daPrefeitura(cod, { conta, gasto, receita, pop, declarou }) {
  if (conta && conta !== "repasse") return { por: conta };
  if (!(gasto > 0)) return { por: "gasto" };
  const { uniao, estado } = recebeu(cod, receita), mes = (v) => v / pop / 12, proprio = gasto - uniao - estado;
  if (conta || uniao <= 0 || (String(cod) === "10" && mes(uniao) < MINIMO_DO_SUS) || naoSepara(cod, proprio, receita, declarou) || mes(proprio) < .5) return { por: "repasse", g: gasto, ...(!conta && uniao + estado <= CABE * gasto ? { uniao, estado } : {}) };
  return { v: proprio, uniao, estado };
}
/** O que um dos outros governos gasta com a cidade: a média dos moradores dele ou, se foi mais do que isso, o que ele mandou para a prefeitura. Sem isto, onde chega muito
 *  dinheiro (uma cidade pequena com o hospital da região) os três governos juntos gastariam menos do que a prefeitura sozinha. */
export const mediaOuRepasse = (media, mandou) => (mandou > media ? { v: mandou, mais: true } : { v: media });
/** O dinheiro próprio do estado no ano, em reais por morador. */
export function doEstado(cod, { gasto, receita, pop }) {
  const { uniao, prefeituras } = recebeu(cod, receita), v = (gasto - uniao - prefeituras) / pop;
  if (!(v > 0)) throw new Error(`a parte do estado na área ${cod} deu ${v}`);
  return v;
}

// ---- Salários e compras: o que cada governo paga direto, sem nada a descontar ----
const DO_DIA_A_DIA = ["30", "32", "33", "34", "35", "36", "37", "39", "40"];
/** Os elementos da despesa (DCA, Anexo I-D). Salários: quem trabalha hoje, sem aposentados nem o que o governo paga à previdência. Compras: remédios, merenda, serviços,
 *  aluguéis, obras e equipamentos. O que vai para entidades e organizações sociais fica de fora: não é compra. scripts/uniao.py usa as mesmas linhas. */
export const ELEMENTOS = {
  salarios: ["04", "11", "12", "16", "17"].map((e) => `3.1.90.${e}.00`),
  compras: [...DO_DIA_A_DIA.map((e) => `3.3.90.${e}.00`), ...[...DO_DIA_A_DIA, "51", "52"].map((e) => `4.4.90.${e}.00`)],
};
/** Quanto um governo empenhou em salários ou em compras no ano. `linhas`: as de scripts/natureza.py. */
export const empenhouEm = (quais, linhas) => linhas.reduce((s, l) => s + (ELEMENTOS[quais].includes(l.conta) ? l.valor ?? 0 : 0), 0);

/** As despesas de anos anteriores (".92"): onde passam da metade do gasto, a prefeitura lançou o ano inteiro na linha errada, e salários e compras sairiam quase zerados. */
export const trocouAsLinhas = (linhas) => { const soma = (serve) => linhas.reduce((s, l) => s + (serve(l.conta) ? l.valor ?? 0 : 0), 0); return soma((c) => c.slice(7, 9) === "92") > soma((c) => c.slice(7, 9) !== "00") / 2; };   // ".00.00" é o total do grupo

// ---- Impostos: quem cobra, e não quem fica com o dinheiro ----
const ILUMINACAO = "1.2.4.0.00.0.0", TAXAS = "1.1.2.0.00.0.0";
/** As linhas da receita, as mesmas de pipeline/src/orcamento_pipeline/caminho_impostos.py. O DF cobra os impostos dos dois. */
export const TRIBUTOS = {
  prefeitura: [...DA_CIDADE, DA_RENDA, TAXAS, ILUMINACAO],
  estado: ["1.1.1.4.50.1.0", "1.1.1.4.50.2.0", "1.1.1.2.51.0.0", "1.1.1.2.52.0.0", DA_RENDA, ...DA_CIDADE, TAXAS, ILUMINACAO],
};
/** O imposto que um governo (ou uma lista de linhas) cobrou no ano, sem o que devolveu ou perdoou. Na iluminação pública o desconto é da prefeitura: quem paga a conta de luz pagou inteiro. */
export function cobrou(quem, receita, deducoes) {
  return (TRIBUTOS[quem] ?? quem).reduce((s, l) => s + (receita[l] ?? 0) - (l === ILUMINACAO ? 0 : Math.abs(deducoes[l] ?? 0)), 0);
}
/** O imposto da prefeitura no ano, em reais, ou por que não dá para saber. `antes`: o que ela cobrou em cada um dos três anos anteriores. Um valor oito vezes
 *  maior do que todos eles, três vezes menor, ou com mais da metade descontada, é quase sempre erro de quem preencheu a conta: são umas 20 cidades. */
export function impostoDaPrefeitura({ conta, receita, deducoes, antes }) {
  if (conta) return { por: conta === "repasse" ? "receita" : conta };
  const bruto = cobrou("prefeitura", receita, {}), v = cobrou("prefeitura", receita, deducoes), anos = antes.filter((a) => a > 0);
  if (!(bruto > 0)) return { por: "receita" };
  return v < bruto / 2 || (anos.length && (v < Math.min(...anos) / 3 || v > Math.max(...anos) * 8)) ? { por: "imposto" } : { v };
}

// ---- Como se escreve ----
/** De cada R$ 100, quanto é de cada um. As pessoas somam o que veem: o arredondamento sobra para quem ficou mais perto do próximo real, e dá sempre 100. */
export function em100(valores) {
  const total = valores.reduce((a, b) => a + b, 0), exatas = valores.map((v) => v / total * 100), partes = exatas.map(Math.floor);
  const falta = 100 - partes.reduce((a, b) => a + b, 0), fila = exatas.map((e, i) => [e - partes[i], i]).sort((a, b) => b[0] - a[0]);
  for (const [, i] of fila.slice(0, falta)) partes[i]++;
  return partes;
}
/** Os valores de uma lista arredondados como a tela mostra (0,1 bi ou 0,1 mi), de modo que a soma deles dê o total que está escrito em cima. */
export function queSomam(valores) {
  const casa = (v) => (v >= 1e9 ? 1e8 : 1e5), total = Math.round(valores.reduce((s, v) => s + v, 0) / 1e8), r = valores.map((v) => Math.round(v / casa(v)) * casa(v));
  for (let falta; (falta = total - Math.round(r.reduce((s, v) => s + v, 0) / 1e8)) !== 0;) {
    const sinal = Math.sign(falta), grandes = valores.map((v, i) => i).filter((i) => casa(valores[i]) === 1e8);
    if (!grandes.length) return r;
    const i = grandes.reduce((a, b) => ((valores[b] - r[b]) * sinal > (valores[a] - r[a]) * sinal ? b : a));
    r[i] += sinal * 1e8;
  }
  return r;
}
const numero = (v, casas = 0) => new Intl.NumberFormat("pt-BR", { maximumFractionDigits: casas }).format(v), E = "\u00a0";
/** Com uma casa até 9,9 e sem nenhuma dali para cima: "2,3 bilhões", "43 bilhões". */
const grande = (v, nomes) => { for (const [n, um, muitos] of nomes) if (v >= n * .9995) { const q = v / n; return `${numero(q, q < 9.95 ? 1 : 0)}${E}${q < 1.95 ? um : muitos}`; } return null; };
/** Um valor em reais, como se fala: "R$ 2,3 bilhões", "R$ 476 milhões", "R$ 85 mil". */
export const emReais = (v) => `R$${E}${grande(v, [[1e12, "trilhão", "trilhões"], [1e9, "bilhão", "bilhões"], [1e6, "milhão", "milhões"]]) ?? (v >= 1e4 ? `${numero(v / 1e3)}${E}mil` : numero(v))}`;
/** Quantos moradores, para entrar antes de "moradores": "762 mil", "11,9 milhões de", "4.109". */
export const gente = (pop) => (pop >= 999500 ? `${numero(Math.round(pop / 1e5) / 10, 1)}${E}${pop < 1.95e6 ? "milhão" : "milhões"} de` : pop >= 1e4 ? `${numero(pop / 1e3)}${E}mil` : numero(pop));
