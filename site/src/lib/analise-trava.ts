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
const data = (d: string) => `${Number(d.slice(8, 10))} de ${MESES[Number(d.slice(5, 7)) - 1]} de ${d.slice(0, 4)}`;
const EXTENSO = ["nenhuma", "uma", "duas", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez"];
/** 2 → "duas" (feminino: leis); acima de 10, o número. */
const extenso = (n: number) => EXTENSO[n] ?? String(n);
const anos = (l: number[]) => (l.length === 1 ? `${l[0]}` : `${l.slice(0, -1).join(", ")} e ${l[l.length - 1]}`);

const res = (ano: number) => r.resultados.find((x) => x.ano === ano)!;
const r25 = res(2025);
const r26 = res(2026);
const leis = r.leis_2026.lista;
const reiq = r.exemplo_reiq;
const f = r.freio;
const b = r.beneficios_2027;
const p = r.projetos;

export const RESPOSTA_TRAVA =
  "A lei diz que não. Mas ela não deixa claro desde quando a trava vale. Por uma leitura, duas leis com benefício novo saíram com ela ligada em 2026. Pelas duas, ela pega os três projetos de benefício que já passaram pela Câmara, se virarem lei em 2027.";
export const RESUMO_TRAVA =
  "Uma regra de 2024 proíbe lei nova que dê, aumente ou estique benefício de imposto depois de um ano com déficit. O governo teve déficit em 2025. Lemos a regra, as leis de 2026 e os projetos que vêm aí, e fizemos as contas.";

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
  leisFonte: r.leis_2026.url,
  decretos: r.leis_2026.decretos,
  reiq: { cheio: reais(reiq.cheio), antes: reais(reiq.antes), depois: reais(reiq.depois) },
  projetos: p.lista.map((x) => ({ ...x, valor: x.renuncia_2027 === null ? "sem estimativa" : mi(x.renuncia_2027) })),
  projetosN: p.lista.length,
  projetosTotal: mi(p.com_estimativa),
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
