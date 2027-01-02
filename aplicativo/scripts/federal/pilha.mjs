// As contas da pilha de R$ 100 do governo federal, separadas de scripts/federal.mjs para os testes as conferirem com um ano qualquer: há ano em que o Banco Central
// não recebe nada, e ano em que uma parte dá menos de R$ 1.
import { soma } from "../areas.mjs";

/** Os reais inteiros de cada parte, perto do valor exato dela em R$ 100, somando n: as pessoas somam o que veem. */
export function inteiros(n, valores, total) {
  const exatos = valores.map((v) => (100 * v) / total), r = exatos.map(Math.floor), falta = n - soma(r);
  if (!(falta >= 0 && falta <= r.length)) throw new Error(`não dá para repartir ${n} em ${exatos.map((e) => e.toFixed(2))}`);   // também quando um valor está vazio
  exatos.map((e, i) => [e - r[i], i]).sort((a, b) => b[0] - a[0]).slice(0, falta).forEach(([, i]) => r[i]++);
  return r;
}

/** As partes de uma área de n reais. `linhas`: as do orçamento dela; `partes`: [nome, serve para esta linha?], a primeira que serve leva; o que sobra é `outros`.
 *  Da área que leva menos de R$ 10, em dinheiro do ano: em R$ 6, cada parte erraria muito. A que dá menos de R$ 1 diz isso. */
export function partesDe({ linhas, partes, outros, n, total, moedaCurta }) {
  const valor = partes.map(() => 0);
  let sobra = 0;
  for (const l of linhas) { const i = partes.findIndex(([, serve]) => serve(l)); if (i < 0) sobra += l.v; else valor[i] += l.v; }
  const vazia = partes.find((_, i) => !(valor[i] > 0));
  if (vazia) throw new Error(`"${vazia[0]}" não tem gasto no ano`);
  const todas = [...partes.map(([nome], i) => ({ nome, v: valor[i] })), ...(sobra > 0 ? [{ nome: outros, v: sobra }] : [])].sort((a, b) => b.v - a.v);
  if (todas.length < 2) return [];
  if (n < 10) return todas.map((p) => ({ nome: p.nome, v: moedaCurta(p.v), p: Math.round((1000 * p.v) / soma(todas.map((x) => x.v))) / 10 }));
  const em = inteiros(n, todas.map((p) => p.v), total);
  return todas.map((p, i) => ({ nome: p.nome, n: em[i], ...(em[i] ? {} : { texto: "menos de R$\u00a01" }) })).sort((a, b) => b.n - a.n);
}

/** As frases de uma resposta que a tela da área mostra, pelo número delas: a primeira às vezes é só "Não toda". Se uma não está mais lá, para. */
export function frasesDe(resposta, quais) {
  const frases = resposta.split(/(?<=[a-zà-ú\d%]\.)\s+(?=[A-ZÀ-Ú])/), ks = [quais].flat();
  return ks.every((k) => frases[k - 1]) ? ks.map((k) => frases[k - 1]).join(" ") : "";
}
