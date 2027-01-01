/**
 * O pacote fiscal de dezembro de 2026 (Emenda Constitucional 143 e Lei 15.588): os números da página /analises/pec-ajuste-fiscal.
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
const placar = (v: number[]) => `${v[0]} a ${v[1]}`;

const g = r.gatilho;
const l = r.limite;
const es = r.emendas_e_saude;
const f = r.fundeb;
const b = r.bpc;
const a = r.anunciado;
const cf = r.conta_final;
const ap = r.aprovado;
const o27 = r.orcamento_2027;
/** "2026-12-15" → "15 de dezembro". */
const diaMes = (d: string) => `${Number(d.slice(8, 10))} de ${MESES[Number(d.slice(5, 7)) - 1]}`;
const anosDivida = Object.entries(g.dezembro).map(([ano, pct]) => ({ ano, pct }));
const maxBpc = Math.max(...b.gasto.map((x) => x.bi));
const benef = Object.entries(b.beneficios).map(([quando, n]) => ({ quando, n }));
const gasto = (ano: number) => b.gasto.find((x) => x.ano === ano)!.bi;

/** Como cada medida aparece na tabela "anúncio × texto aprovado". */
const COMO: Record<string, { txt: string; cor: "bom" | "meio" | "ruim" }> = {
  ficou: { txt: "ficou", cor: "meio" },
  mudou: { txt: "mudou", cor: "ruim" },
  saiu: { txt: "saiu", cor: "ruim" },
  entrou: { txt: "entrou", cor: "ruim" },
};

export const PEC = {
  situacao: r.situacao,
  atualizado: r.atualizado_em,
  coletiva: r.coletiva,

  aprovado: {
    emenda: { nome: ap.promulgada.norma, url: ap.promulgada.url, quando: diaMes(ap.promulgada.data) },
    lei: { nome: ap.impostos.lei, url: ap.impostos.lei_url, quando: diaMes(ap.impostos.lei_data) },
    textoSenado: ap.texto_senado,
    tramitacao: ap.tramitacao_camara,
    senado: `${placar(ap.votos.senado_1_turno)} e ${placar(ap.votos.senado_2_turno)}`,
    camara: `${placar(ap.votos.camara_1_turno)} e ${placar(ap.votos.camara_2_turno)}`,
    tirado: ap.tirado_na_camara,
    medidas: ap.medidas.map((m) => ({ ...m, ...COMO[m.como] })),
    impostos: ap.impostos.itens,
    impostosBi: bi(ap.impostos.governo_bi, 0),
  },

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
    livre: bi(l.gasto_livre_bi),
    /** De cada R$ 100 do gasto do governo, quantos são livres (contando as emendas): "10". */
    livre100: num(l.parte_livre_pct),
    obrigatorio100: num(Math.round((100 - l.parte_livre_pct) * 10) / 10),
    cortePct: num(l.corte_no_gasto_livre_pct),
  },

  /** O orçamento que o Congresso aprovou, à espera da sanção. As contas da página usam o projeto. */
  orcamento: {
    quando: diaMes(o27.aprovado_em),
    tramitacao: o27.tramitacao,
    relatorio: o27.relatorio,
    crescimento: num(o27.crescimento_real_pct),
    saude: bi(o27.saude),
    saudeMinimo: bi(o27.saude_minimo),
  },
  custeio: { lei: r.custeio_administrativo.lei, url: r.custeio_administrativo.url, quando: diaMes(r.custeio_administrativo.data) },

  anunciado: {
    despesa: bi(a.despesa_bi, 0),
    receita: bi(a.receita_bi, 0),
    total: bi(a.total_bi, 0),
  },

  conta: {
    antes: bi(cf.anuncio_detalhado_bi),
    agora: bi(cf.governo_agora_bi, 0),
    caiu: bi(cf.governo_diz_que_caiu_bi),
    saiu: bi(cf.saiu_total_bi),
    saiuEmendas: bi(cf.saiu_bi.emendas),
    saiuMerenda: bi(cf.saiu_bi.merenda, 0),
    saiuPartidario: bi(cf.saiu_bi.fundo_partidario),
    diferenca: bi(cf.diferenca_bi),
    comImpostos: bi(cf.com_impostos_bi, 0),
    fonte: cf.url,
    /** Barras da conta: tudo na mesma escala (o anúncio é a barra cheia). */
    barras: [
      { rot: "No anúncio (7/12)", sub: "gasto a menos em 2027", v: cf.anuncio_detalhado_bi, cls: "neutra" },
      { rot: "Depois das mudanças", sub: "o governo diz (11/12)", v: cf.governo_agora_bi, cls: "claro" },
      { rot: "Se descontasse só o que saiu", sub: "nossa conta, com os números do anúncio", v: Math.round((cf.anuncio_detalhado_bi - cf.saiu_total_bi) * 10) / 10, cls: "ruim" },
    ].map((x) => ({ ...x, txt: num(x.v), largura: (x.v / cf.anuncio_detalhado_bi) * 100 })),
  },

  emendas: {
    total: bi(es.emendas_bi),
    corteAnuncio: bi(es.corte_anuncio_bi),
    corte: bi(es.corte_bi),
    mantem: bi(es.parlamentares_mantem_bi),
    naSaude: bi(es.dos_quais_na_saude_bi),
    foraSaude: bi(es.dos_quais_fora_da_saude_bi, 0),
    saude: bi(es.saude_emendas_bi),
    corteSaude: bi(es.corte_na_saude_bi),
    sobra: bi(es.economia_se_repuser_bi),
  },

  fundoEleitoral: {
    dotacao: bi(r.fundo_eleitoral.dotacao_2026_bi, 2),
    corte: bi(r.fundo_eleitoral.corte_bi),
    fonte: r.fundo_eleitoral.fonte,
  },

  saude: {
    folga2025: `R$ ${num(es.saude.folga_2025_bi[0])} a ${num(es.saude.folga_2025_bi[1])} bilhões`,
    minimo2027: bi(es.saude.minimo_2027_bi),
    programado2027: bi(es.saude.programado_2027_bi),
  },
  educacao: {
    folga2025: bi(es.educacao.folga_2025_bi),
    minimo2027: bi(es.educacao.minimo_2027_bi),
    folga2027: bi(es.educacao.folga_2027_bi),
  },

  fundeb: {
    complementacao2027: bi(f.complementacao_2027_bi, 0),
    merenda: bi(f.merenda_e_onibus_bi, 0),
    pnaeAno: f.pnae_ano,
    pnae: bi(f.pnae_bi),
    maximo100: Math.round(f.parcela_maxima_pct),
    integral: f.tempo_integral_para_pct,
    integralBi: `R$ ${f.tempo_integral_bi[0]} a ${f.tempo_integral_bi[1]} bilhões`,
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
  },

  precatorios: {
    projeto: bi(r.precatorios.projeto_2027_bi),
    prometido: bi(r.precatorios.prometido_bi, 0),
    de100: r.precatorios.parte_pct,
  },

  pessoal: {
    ipca: num(r.pessoal_2027.ipca_pct, 2),
    de100: num(100 + r.pessoal_2027.ipca_pct, 2),
    acima: r.pessoal_2027.acima_total >= 1000 ? bi(r.pessoal_2027.acima_total / 1000, 2) : `R$ ${num(r.pessoal_2027.acima_total, 0)} milhões`,
    acimaN: r.pessoal_2027.acima_n,
    /** Em R$ bilhões, sem o "R$" e o "bilhões" em cada casa (vão no título da tabela): 2 casas abaixo de 10. */
    poderes: r.pessoal_2027.poderes.map((x) => {
      const n = (mi: number) => num(mi / 1000, Math.abs(mi) < 10000 ? 2 : 1);
      return {
        nome: x.nome,
        loa: n(x.loa_2026),
        ploa: n(x.ploa_2027),
        teto: n(x.teto),
        dif: `${x.acima > 0 ? "+" : "−"}${n(Math.abs(x.acima))}`,
        acima: x.acima > 0,
      };
    }),
    fonte: r.pessoal_2027.fonte,
  },

  pentes: r.pentes_finos,
  juros: r.juros_2027_bi >= 1000 ? `R$ ${num(r.juros_2027_bi / 1000, 2)} trilhão` : bi(r.juros_2027_bi, 0),
  fontes: r.fontes,
};

export const RESPOSTA_PEC =
  `O freio passou: com a dívida subindo, o limite de gasto de 2027 cai ${PEC.limite.corte}. A economia que deveria pagar por ele encolheu: o governo diz que caiu ${PEC.conta.caiu}, mas só o que saiu do texto somava ${PEC.conta.saiu}.`;
export const RESUMO_PEC =
  `Lemos o texto que o Congresso aprovou e promulgou em 11/12/2026 e fizemos as contas com o projeto de orçamento de 2027: o que entrou, o que saiu, quem fica com o dinheiro das emendas e quem aperta se a economia não vier.`;
