/**
 * Análise preliminar do pacote fiscal de 07/12/2026: os números da página /analises/pec-ajuste-fiscal.
 *
 * Vêm de analises/pec-ajuste-fiscal/resultados.json, gravado por `uv run analise-pec-ajuste-fiscal`
 * (pipeline/…/analise_pec_ajuste_fiscal.py). A página não refaz conta nenhuma: só troca o formato, de bilhões e
 * porcentagens para reais ("de cada R$ 100…").
 */
import r from "../../../analises/pec-ajuste-fiscal/resultados.json";

/** 17.6 → "17,6"; 2576.5 → "2.576,5"; 16 → "16". */
export const num = (v: number, casas = 1) => v.toLocaleString("pt-BR", { maximumFractionDigits: casas });
/** 17.6 → "R$ 17,6 bilhões". */
export const bi = (v: number, casas = 1) => `R$ ${num(v, casas)} ${v < 2 ? "bilhão" : "bilhões"}`;
/** "2026-10" → "outubro de 2026". */
const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
const mes = (am: string) => `${MESES[Number(am.slice(5, 7)) - 1]} de ${am.slice(0, 4)}`;

const g = r.gatilho;
const l = r.limite;
const es = r.emendas_e_saude;
const f = r.fundeb;
const b = r.bpc;
const a = r.anunciado;
const despesa = a.despesa_bi;
const anosDivida = Object.entries(g.dezembro).map(([ano, pct]) => ({ ano, pct }));
const maxBpc = Math.max(...b.gasto.map((x) => x.bi));
const benef = Object.entries(b.beneficios).map(([quando, n]) => ({ quando, n }));
const gasto = (ano: number) => b.gasto.find((x) => x.ano === ano)!.bi;

/** Como cada situação da conferência aparece na tabela: verde, cinza ou laranja. */
const COR: Record<string, "bom" | "meio" | "ruim"> = {
  confere: "bom",
  plausível: "meio",
  "depende do Congresso": "meio",
  "confere, mas é troca de bolso": "meio",
  "estimativa do governo": "ruim",
  "sem como conferir": "ruim",
};

export const PEC = {
  situacao: r.situacao,
  atualizado: r.atualizado_em,
  coletiva: r.coletiva,

  gatilho: {
    anos: anosDivida,
    ultimo: num(g.ultimo),
    ultimoMes: mes(g.ultimo_mes),
    de2024: num(g.dezembro["2024"]),
    de2025: num(g.dezembro["2025"]),
    ligado: g.ligado_em_2027,
    continua: g.subindo_em_2026,
  },

  limite: {
    projeto: bi(l.projeto_bi),
    comPec: bi(l.com_pec_bi),
    corte: bi(l.corte_bi),
    corteNum: l.corte_bi,
    comLc239: bi(l.corte_com_lc239_bi),
    livre: bi(l.gasto_livre_bi),
    /** De cada R$ 100 do gasto do governo, quantos são livres (contando as emendas): "10". */
    livre100: num(l.parte_livre_pct),
    obrigatorio100: num(Math.round((100 - l.parte_livre_pct) * 10) / 10),
    cortePct: num(l.corte_no_gasto_livre_pct),
  },

  anunciado: {
    despesa: bi(despesa, 0),
    receita: bi(a.receita_bi, 0),
    total: bi(a.total_bi, 0),
    despesa4anos: bi(a.despesa_2027_2030_bi, 0),
    receita4anos: bi(a.receita_2027_2030_bi, 0),
    minimo: bi(a.efeito_minimo_bi, 0),
    maximo: bi(a.efeito_maximo_bi, 0),
    /** Quanto da economia prometida depende de estimativa do governo ou de voto do Congresso. */
    incerto: bi(r.estimativa_ou_congresso_bi, 0),
    incerto100: Math.round((r.estimativa_ou_congresso_bi / despesa) * 100),
    /** INSS e BPC, benefícios dados pela Justiça e precatórios: números do governo sem conta publicada. */
    semConta: bi(r.medidas.filter((m) => ["inss_bpc", "justica", "precatorios"].includes(m.id)).reduce((t, m) => t + (m.bi ?? 0), 0)),
  },

  medidas: r.medidas.map((m) => ({
    nome: m.nome,
    governo: m.bi === null ? "não disse" : bi(m.bi),
    dados: m.oficial_bi === null ? "—" : bi(m.oficial_bi, 2),
    situacao: m.situacao,
    cor: COR[m.situacao] ?? "meio",
    nota: m.nota.replace(/R\$ (\d+)\.(\d)/g, "R$ $1,$2").replace(/ bi\b/g, " bilhões"),
    gatilho: m.gatilho,
  })),

  emendas: {
    total: bi(es.emendas_bi),
    corte: bi(es.corte_bi, 2),
    saude: bi(es.saude_emendas_bi),
    corteSaude: bi(es.corte_na_saude_bi),
    sobra: bi(es.economia_se_repuser_bi),
  },

  saude: {
    folga2025: `R$ ${num(es.saude.folga_2025_bi[0])} a ${num(es.saude.folga_2025_bi[1])} bilhões`,
    minimo2025: bi(es.saude.minimo_2025_bi),
    minimo2027: bi(es.saude.minimo_2027_bi),
    programado2027: bi(es.saude.programado_2027_bi),
    folga2027: es.saude.folga_2027_bi,
  },
  educacao: {
    folga2025: bi(es.educacao.folga_2025_bi),
    minimo2027: bi(es.educacao.minimo_2027_bi),
    folga2027: bi(es.educacao.folga_2027_bi),
  },

  fundeb: {
    ano: f.complementacao_ano,
    complementacao: bi(f.complementacao_bi),
    complementacao2027: bi(f.complementacao_2027_bi, 0),
    merenda: bi(f.merenda_e_onibus_bi, 0),
    pnaeAno: f.pnae_ano,
    pnae: bi(f.pnae_bi),
    parte100: Math.round(f.parte_da_complementacao_pct),
    maximo100: Math.round(f.parcela_maxima_pct),
    integralDe: f.tempo_integral_de_pct,
    integralPara: f.tempo_integral_para_pct,
    integral: `R$ ${f.tempo_integral_bi[0]} a ${f.tempo_integral_bi[1]} bilhões`,
    fixo: bi(f.destino_fixo_bi, 0),
  },

  bpc: {
    serie: b.gasto.map((x) => ({ ano: x.ano, bi: x.bi, txt: num(x.bi), largura: (x.bi / maxBpc) * 100 })),
    de2021: bi(gasto(2021)),
    ate2025: bi(gasto(2025)),
    vezes: num(gasto(2025) / gasto(2021)),
    beneficios: benef.map((x) => ({ quando: mes(x.quando), milhoes: num(x.n / 1e6, 2) })),
    cresceu2124: num(b.cresceu_2021_2024_pct, 0),
    cresceu2025: num(b.cresceu_2025_pct),
    cresceu2026: num(b.cresceu_2026_ate_agora_pct),
    ultimoMes: mes(b.ultimo_mes),
    valor: num(b.valor_mensal_2027, 0),
    meta: bi(b.meta_bi, 0),
    metaBeneficios: num(Math.round(b.meta_equivale_beneficios / 1e4) * 1e4, 0),
    umEm: b.meta_um_em_cada,
    parteInss: num(b.meta_parte_do_inss_pct),
    economia2026: bi(b.economia_2026_dita_bi, 0),
  },

  precatorios: {
    projeto: bi(r.precatorios.projeto_2027_bi),
    rpv: bi(r.precatorios.rpv_2027_bi),
    prometido: bi(r.precatorios.prometido_bi, 0),
    de100: r.precatorios.parte_pct,
  },

  pentes: r.pentes_finos,
  juros: r.juros_2027_bi >= 1000 ? `R$ ${num(r.juros_2027_bi / 1000, 2)} trilhão` : bi(r.juros_2027_bi, 0),
  fontes: r.fontes,
};

export const RESPOSTA_PEC =
  `O limite de gasto cai ${PEC.limite.corte} em 2027, isso é certo. Já R$ ${PEC.anunciado.incerto100} de cada R$ 100 da economia prometida dependem de estimativa do governo ou de voto do Congresso.`;
export const RESUMO_PEC =
  `Análise preliminar. Conferimos o que o governo anunciou em ${PEC.coletiva.data.split("-").reverse().join("/")} com o projeto de orçamento de 2027, o Tesouro e a Previdência: quem aperta se a economia não vier, o que muda no FUNDEB e o que os pentes-finos do BPC já fizeram antes.`;
