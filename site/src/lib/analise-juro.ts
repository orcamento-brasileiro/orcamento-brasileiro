/**
 * A análise "O juro alto segura a inflação?".
 *
 * Os números vêm de analises/juro-inflacao/resultados.json, gravado por `uv run analise-juro-inflacao`
 * (pipeline/…/analise_juro_inflacao.py). Aqui só muda o formato (vírgula, sinal, "R$ x de cada R$ 100") e os
 * nomes dos meses. Nenhuma conta nova.
 */
import dados from "../../../analises/juro-inflacao/resultados.json";

interface Efeito { efeito: number; margem: number; passa: boolean }
interface Resumo { meses: number; passam: number; medidas: number; menor: number; maior: number; todas_negativas: boolean }
interface Resultados {
  dados_ate: string;
  credito: {
    de: string; ate: string; repasse: Record<"total" | "familias" | "empresas" | "com_regra", number>;
    mesmo_lado_pct: Record<"total" | "familias" | "empresas" | "com_regra", number>;
    episodios: { de: string; ate: string; selic: number; familias: number; empresas: number; com_regra: number }[];
  };
  altas: {
    lista: { de: string; ate: string; selic_de: number; selic_ate: number; inflacao_inicio: number; inflacao_fim: number;
             inflacao_1_ano: number | null; inflacao_2_anos: number | null }[];
    subiu_durante: number; menor_1_ano: number; com_1_ano: number;
  };
  grupos_juro_real: {
    de: string; ate: string; cortes: [number, number];
    grupos: { grupo: "perto" | "meio" | "acima"; meses: number; juro_real: number; inflacao_mes: number; inflacao_2_anos: number; dolar_2_anos: number }[];
  };
  descontando_dolar: { preco: string; sem_dolar: number; margem_sem: number; com_dolar: number; margem_com: number; dolar_10pct: number; margem_dolar_10pct: number }[];
  altas_do_dolar: { limite_pct: number; total: number; comercializaveis_aceleraram: number; servicos_media: number };
  quanto_explica: Record<"tudo" | "sem_2003_2004", { de: string; ate: string; dolar_e_mundo: number; so_dolar: number; juro: number }>;
  surpresas: { reunioes: number; desde: string; como_esperado_pct: number; surpresas: number; para_cima: number; para_baixo: number; tamanhos: number[]; para_cima_em_2008_e_2014: number };
  teste_surpresas: { por_surpresa_de: number; efeitos: Record<string, Record<string, Record<string, Efeito>>>; resumo: Record<string, Resumo> };
  dolar_no_dia: { reunioes: number; depois_de_surpresa_para_cima: number; caiu_depois_de_surpresa_para_cima_pct: number; por_ponto_de_surpresa: number; margem: number };
  custo: { ano: number; juros_pib: number; selic_media: number }[];
  inflacao_desde_2005: { menor: number; maior: number };
  paises: { de: number; ate: number; paises: number; juro_mais_baixo: string[]; inflacao_mais_alta: string[]; brasil_posicao_juro_mais_alto: number } | null;
}

const r = dados as unknown as Resultados;

// ---------------------------------------------------------------- formato

const nf = (casas: number) => new Intl.NumberFormat("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas });
const nf0 = nf(0), nf1 = nf(1), nf2 = nf(2);
/** 6,27 → "6,3%". */
const pct = (v: number) => `${nf1.format(v)}%`;
/** −5,3 → "−5,3"; 7 → "+7,0"; 0 → "0,0". */
const sinal = (v: number) => (v > 0.04 ? "+" : v < -0.04 ? "−" : "") + nf1.format(Math.abs(v));
/** 1,9 → "1,9"; 0,34 → "0,3". */
const um = (v: number) => nf1.format(v);
/** −0,43 → "−0,4 ponto". */
const ponto = (v: number) => `${v < -0.04 ? "−" : ""}${nf1.format(Math.abs(v))} ponto`;
const ano = (mes: string) => mes.slice(0, 4);
const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
/** "2026-10" → "outubro de 2026". */
const mesPorExtenso = (m: string) => `${MESES[Number(m.slice(5)) - 1]} de ${m.slice(0, 4)}`;
/** 82 → "8 de 10". */
const deDez = (p: number) => `${Math.round(p / 10)} de 10`;
/** 96,5 → "97 de cada 100". */
const deCem = (p: number) => `${Math.round(p)} de cada 100`;
const POR_EXTENSO = ["nenhuma", "uma", "duas", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez"];
const extenso = (n: number) => POR_EXTENSO[n] ?? String(n);
const NOMES_PAISES: Record<string, string> = { AR: "a Argentina", TR: "a Turquia", RU: "a Rússia", BR: "o Brasil" };

// ---------------------------------------------------------------- os blocos da página

const cr = r.credito;
const alt = r.altas;
const g = r.grupos_juro_real;
const grupo = (k: "perto" | "meio" | "acima") => g.grupos.find((x) => x.grupo === k)!;
const desc = (k: string) => r.descontando_dolar.find((x) => x.preco === k)!;
const ts = r.teste_surpresas;
const resumo = ts.resumo;
const qe = r.quanto_explica;
const custoAno = (a: number) => r.custo.find((x) => x.ano === a);
const custoUltimo = r.custo[r.custo.length - 1];
const custoMenor = r.custo.reduce((a, b) => (b.selic_media < a.selic_media ? b : a));

/** Mais firme quando passa da margem; "sem firmeza" quando não passa e não é perto de zero. */
function semOuCom(v: number, margem: number): string {
  if (Math.abs(v) < 0.05) return "zero";
  if (Math.abs(v) <= margem && Math.abs(v) < 0.15) return "perto de zero";
  if (Math.abs(v) <= margem) return `${ponto(v)}, sem firmeza`;
  return ponto(v);
}

/** Faixa de efeitos por surpresa, em %: [-1,65, -0,59] → "de 0,6% a 1,6%". */
const faixa = (s: Resumo) => {
  const [a, b] = [Math.abs(s.maior), Math.abs(s.menor)].sort((x, y) => x - y);
  return `de ${nf1.format(a)}% a ${nf1.format(b)}%`;
};
const passa = (s: Resumo) => (s.passam === 0 ? "Não" : s.passam === s.medidas ? `Nas ${s.medidas} medidas` : `Em ${s.passam} das ${s.medidas} medidas`);

export const JURO = {
  dadosAte: mesPorExtenso(r.dados_ate),
  anoFim: ano(r.dados_ate),

  credito: {
    de: ano(cr.de),
    ate: ano(cr.ate),
    familias: um(cr.repasse.familias),
    comRegra: um(cr.repasse.com_regra),
    mesmoLado: deCem(cr.mesmo_lado_pct.total),
    episodios: cr.episodios.map((e) => ({
      quando: `${ano(e.de)} a ${ano(e.ate)}`, selic: sinal(e.selic), familias: sinal(e.familias),
      empresas: sinal(e.empresas), comRegra: sinal(e.com_regra),
    })),
  },

  altas: {
    total: alt.lista.length,
    totalExtenso: extenso(alt.lista.length),
    desde: ano(alt.lista[0].de),
    subiuDurante: alt.subiu_durante,
    menor1Ano: alt.menor_1_ano,
    com1Ano: alt.com_1_ano,
    todasSubiram: alt.subiu_durante === alt.lista.length,
    todasCairam: alt.menor_1_ano === alt.com_1_ano,
    lista: alt.lista.map((a) => ({
      quando: `${ano(a.de)} a ${ano(a.ate)}`,
      selic: `Selic de ${um(a.selic_de)}% a ${um(a.selic_ate)}%`,
      inicio: pct(a.inflacao_inicio), fim: pct(a.inflacao_fim),
      umAno: a.inflacao_1_ano === null ? "—" : pct(a.inflacao_1_ano),
    })),
    /** A alta em que a queda de um ano foi pequena e a de dois anos grande (2013–2015). */
    lenta: alt.lista
      .filter((a) => a.inflacao_1_ano !== null && a.inflacao_2_anos !== null && a.inflacao_fim - a.inflacao_1_ano < 1 && a.inflacao_fim - a.inflacao_2_anos > 3)
      .map((a) => ({ quando: `${ano(a.de)} a ${ano(a.ate)}`, doisAnos: pct(a.inflacao_2_anos!) }))[0] ?? null,
  },

  grupos: {
    de: ano(g.de),
    ate: ano(g.ate),
    corteBaixo: nf0.format(g.cortes[0]),
    corteAlto: nf0.format(g.cortes[1]),
    lista: (["perto", "meio", "acima"] as const).map((k) => {
      const x = grupo(k);
      return { grupo: k, juroReal: um(x.juro_real), mes: x.inflacao_mes, doisAnos: x.inflacao_2_anos,
               mesTxt: pct(x.inflacao_mes), doisAnosTxt: pct(x.inflacao_2_anos) };
    }),
    maior: Math.max(...g.grupos.flatMap((x) => [x.inflacao_mes, x.inflacao_2_anos])),
    dolarAcima: `${grupo("acima").dolar_2_anos < 0 ? "−" : "+"}${nf1.format(Math.abs(grupo("acima").dolar_2_anos))}%`,
    dolarPerto: `${grupo("perto").dolar_2_anos < 0 ? "−" : "+"}${nf1.format(Math.abs(grupo("perto").dolar_2_anos))}%`,
    dolarAcimaCaiu: grupo("acima").dolar_2_anos < 0,
    acimaMedio: nf0.format(grupo("acima").juro_real),
    pertoMedio: nf0.format(grupo("perto").juro_real),
  },

  descontando: {
    linhas: [
      ["geral", "Inflação geral"], ["comercializaveis", "O que se importa ou exporta"], ["livres", "Preços livres"], ["servicos", "Serviços"],
    ].map(([k, nome]) => {
      const x = desc(k);
      return { nome, sem: ponto(x.sem_dolar), com: semOuCom(x.com_dolar, x.margem_com),
               bom: x.com_dolar < 0 && Math.abs(x.com_dolar) > x.margem_com };
    }),
    servicos: ponto(desc("servicos").com_dolar),
    servicosMargem: nf1.format(desc("servicos").margem_com),
    servicosSem: ponto(desc("servicos").sem_dolar),
    servicosDolar: ponto(desc("servicos").dolar_10pct),
    geralSem: ponto(desc("geral").sem_dolar),
    geralCom: ponto(desc("geral").com_dolar),
  },

  dolar: {
    limite: nf0.format(r.altas_do_dolar.limite_pct),
    total: r.altas_do_dolar.total,
    aceleraram: r.altas_do_dolar.comercializaveis_aceleraram,
    servicosNada: Math.abs(r.altas_do_dolar.servicos_media) < 0.3,
    noDia: {
      caiuPct: nf0.format(r.dolar_no_dia.caiu_depois_de_surpresa_para_cima_pct),
      media: `${nf2.format(Math.abs(r.dolar_no_dia.depois_de_surpresa_para_cima))}%`,
      passa: Math.abs(r.dolar_no_dia.por_ponto_de_surpresa) > r.dolar_no_dia.margem,
    },
  },

  explica: {
    de: ano(qe.tudo.de),
    ate: ano(qe.tudo.ate),
    tudo: qe.tudo,
    sem: qe.sem_2003_2004,
  },

  surpresas: {
    reunioes: r.surpresas.reunioes,
    desde: r.surpresas.desde,
    comoEsperado: deDez(r.surpresas.como_esperado_pct),
    total: r.surpresas.surpresas,
    paraCima: r.surpresas.para_cima,
    em2008e2014: extenso(r.surpresas.para_cima_em_2008_e_2014),
    tamanhos: r.surpresas.tamanhos.map((t) => nf2.format(t).replace(/0$/, "")).join(" ou "),
    porSurpresa: nf2.format(ts.por_surpresa_de),
    geral: { passa: passa(resumo.geral), bom: resumo.geral.passam > 0 },
    livres: { faixa: faixa(resumo.livres), passa: passa(resumo.livres), meses: resumo.livres.meses, bom: resumo.livres.passam > 0 && resumo.livres.todas_negativas },
    servicos: { faixa: faixa(resumo.servicos), passa: passa(resumo.servicos), bom: resumo.servicos.passam > 0 && resumo.servicos.todas_negativas },
    atividade: { faixa: faixa(resumo.atividade), passa: passa(resumo.atividade), passam: resumo.atividade.passam, medidas: resumo.atividade.medidas,
                 todasNegativas: resumo.atividade.todas_negativas, bom: resumo.atividade.passam > 0 },
    dolar: { passa: passa(resumo.dolar), bom: resumo.dolar.passam > 0 },
    /** A medida do Focus é a única que vai até hoje. */
    focusServicosPassa: ts.efeitos.focus.servicos["36"].passa,
    medidas: Object.keys(ts.efeitos).length,
  },

  custo: {
    menor: custoMenor && { ano: custoMenor.ano, selic: um(custoMenor.selic_media), reais: `R$ ${nf0.format(custoMenor.juros_pib)}` },
    ultimo: { ano: custoUltimo.ano, selic: um(custoUltimo.selic_media), reais: `R$ ${nf0.format(custoUltimo.juros_pib)}` },
    barras: [custoMenor.ano, custoMenor.ano + 1, 2023, custoUltimo.ano]
      .filter((a, i, l) => l.indexOf(a) === i)
      .map(custoAno)
      .filter((x): x is NonNullable<typeof x> => !!x)
      .map((x) => ({ rotulo: `${x.ano}, Selic média de ${um(x.selic_media)}%`, valor: `R$ ${nf2.format(x.juros_pib)}`, largura: x.juros_pib * 10, alto: x.selic_media >= 10 })),
  },

  inflacao: { menor: pct(r.inflacao_desde_2005.menor), maior: pct(r.inflacao_desde_2005.maior) },

  paises: r.paises && {
    de: r.paises.de,
    ate: r.paises.ate,
    quantos: r.paises.paises,
    juroMaisBaixo: r.paises.juro_mais_baixo.map((p) => NOMES_PAISES[p] ?? p),
    mesmos: r.paises.juro_mais_baixo.join() === r.paises.inflacao_mais_alta.join(),
    brasilPrimeiro: r.paises.brasil_posicao_juro_mais_alto === 1,
  },
};

export const RESPOSTA_JURO =
  "Pouco, e sem certeza. Na inflação geral, o que parecia efeito do juro some quando se desconta o dólar. O efeito firme é no crédito.";
export const RESUMO_JURO =
  `Seguimos a Selic, os preços, o dólar e o crédito de ${ano(r.altas.lista[0].de)} a ${JURO.anoFim}, e as ${r.surpresas.reunioes} reuniões do Copom desde ${r.surpresas.desde}, para ver o que acontece depois que o juro sobe.`;
