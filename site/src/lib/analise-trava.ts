/**
 * A trava dos benefícios de imposto (LC 200, art. 6º-A): os números da página /analises/trava-beneficios.
 *
 * Vêm de analises/trava-beneficios/resultados.json, gravado por `uv run analise-trava-beneficios`
 * (pipeline/…/analise_trava_beneficios.py). A página não refaz conta nenhuma: só troca o formato.
 */
import r from "../../../analises/trava-beneficios/resultados.json";

const num = (v: number, casas = 1) => v.toLocaleString("pt-BR", { minimumFractionDigits: 0, maximumFractionDigits: casas });
const reais = (v: number) => v.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
/** R$ milhões → "R$ 800 milhões" ou "R$ 3,1 bilhões". */
const mi = (v: number) => (v >= 1000 ? `R$ ${num(v / 1000)} ${v < 2000 ? "bilhão" : "bilhões"}` : `R$ ${num(v, 2)} milhões`);
const bi = (v: number) => `R$ ${num(v)} ${v < 2 ? "bilhão" : "bilhões"}`;
const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
/** "2026-02-13" → "13 de fevereiro de 2026". */
const data = (d: string) => `${Number(d.slice(8, 10))}${d.endsWith("-01") ? "º" : ""} de ${MESES[Number(d.slice(5, 7)) - 1]} de ${d.slice(0, 4)}`;
const EXTENSO = ["nenhuma", "uma", "duas", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez"];
/** 2 → "duas" (feminino: leis); acima de 10, o número. */
const extenso = (n: number) => EXTENSO[n] ?? String(n);
const maiuscula = (t: string) => t[0].toUpperCase() + t.slice(1);
const anos = (l: number[]) => (l.length === 1 ? `${l[0]}` : `${l.slice(0, -1).join(", ")} e ${l[l.length - 1]}`);

const res = (ano: number) => r.resultados.find((x) => x.ano === ano)!;
const r25 = res(2025);
const r26 = res(2026);
const leis = r.leis_2026.lista;
const reiq = r.exemplo_reiq;
const f = r.freio;
const b = r.beneficios_2027;
const p = r.projetos;
const n = r.contagem;
const nossas = r.leis_2026_nossa;
const lidas = nossas.lidas.comuns + nossas.lidas.complementares;
/** As leis que dizem que a trava não vale para elas. */
const falam = nossas.lista.filter((l) => l.cita_6a);

export const RESPOSTA_TRAVA =
  `A lei diz que não. Mas ela não deixa claro desde quando a trava vale. Por uma leitura, as ${n.total} leis de 2026 que deram, aumentaram ou esticaram benefício saíram com ela ligada. Por outra, ela só começa em 2027. ${maiuscula(extenso(falam.length))} dessas leis dizem que a trava não vale para elas.`;
export const RESUMO_TRAVA =
  "Uma regra de 2024 proíbe lei nova que dê, aumente ou estique benefício de imposto depois de um ano com déficit. O governo teve déficit em 2025. Lemos a regra, procuramos benefício novo em todas as leis federais de 2026 e fizemos as contas.";

export const TRAVA = {
  atualizado: data(r.atualizado_em),
  lei: r.lei,
  bc: { ...r.banco_central, quando: data(r.banco_central.divulgado_em) },
  consultorias: r.consultorias,
  deficit2025: bi(-r25.bi),
  deficit2024: bi(-res(2024).bi),
  previsao2026: bi(-r26.bi),
  resultados: r.resultados.map((x) => ({
    ano: x.ano,
    txt: `${x.bi < 0 ? "déficit de " : "sobra de "}${bi(Math.abs(x.bi))}`,
    previsao: x.situacao !== "fechado",
    largura: Math.abs(x.bi),
  })),
  maxResultado: Math.max(...r.resultados.map((x) => Math.abs(x.bi))),
  leitura1: anos(r.trava.com_previsao_leitura_1),
  leitura2: anos(r.trava.com_previsao_leitura_2),
  leis: leis.map((l) => ({
    ...l,
    quando: data(l.data),
    valor: mi(l.renuncia),
  })),
  leisN: leis.length,
  leisNTexto: extenso(leis.length),
  leisTotal: mi(r.leis_2026.renuncia_total),
  leisAte: "abril de 2026",
  contagem: n,
  nossas: nossas.lista.map((l) => ({
    ...l,
    o_que: maiuscula(l.o_que),
    quando: data(l.data),
    valor: l.renuncia_2027 === undefined ? null : mi(l.renuncia_2027),
  })),
  falam: falam.map((l) => ({ ...l, quando: data(l.data) })),
  falamTexto: extenso(falam.length),
  lidas: { total: lidas, ...nossas.lidas, indice: nossas.indice },
  diretrizes: {
    de2026: { ...r.diretrizes.de_2026, quando: data(r.diretrizes.de_2026.data) },
    de2027: { ...r.diretrizes.de_2027, quando: data(r.diretrizes.de_2027.data) },
  },
  leisFonte: r.leis_2026.url,
  decretos: r.leis_2026.decretos,
  reiq: { cheio: reais(reiq.cheio), antes: reais(reiq.antes), depois: reais(reiq.depois) },
  /** O projeto que passou pelas duas Casas e espera a sanção. */
  projeto: { ...p.lista[0], recebido: data(p.lista[0].recebido_em), conferido: data(p.lista[0].conferido_em) },
  aoContrario: { ...p.ao_contrario, valor: mi(p.ao_contrario.renuncia_a_menos_2027) },
  beneficios: { total: bi(b.total_bi), de100: reais(b.de_cada_100_arrecadados), url: b.url },
  freio: {
    ...f,
    corte: bi(f.corte_bi),
    corteSem: bi(f.corte_sem_excecao_bi),
    daConstituicao: bi(f.da_constituicao_bi),
    resto: bi(f.resto_bi),
    itens: f.itens.map((i) => ({ ...i, txt: bi(i.bi) })),
  },
};
