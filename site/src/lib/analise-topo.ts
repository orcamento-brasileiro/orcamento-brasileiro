/**
 * A análise "O sistema de impostos favorece alguma classe social?".
 *
 * Os números vêm de analises/imposto-topo/resultados.json, gravado por `uv run analise-imposto-topo`
 * (pipeline/…/analise_imposto_topo.py), a partir dos Grandes Números do IRPF da Receita Federal, da POF 2024-2025 do
 * IBGE e do caminho dos impostos de 2025. A parte "de onde vem o dinheiro público" (quem_financia.py) também está provada em
 * Lean (analises/imposto-topo/QuemFinancia.lean). Aqui só muda o formato: de fração para reais de cada R$ 100, e as
 * faixas de salários mínimos para reais por mês. Nenhuma conta nova.
 */
import dados from "../../../analises/imposto-topo/resultados.json";

interface Linha {
  declarantes: number; renda_mes: number; renda_bi: number; ir_declaracao: number; ir: number; ir_inss: number;
  isento: number; dividendos: number; exclusiva: number;
}
interface Faixa extends Linha {
  nome: string; de_sm: number; ate_sm: number | null; de_reais: number; ate_reais: number | null;
  empresa_15: number; empresa_34: number; com_minimo: number | null;
}
interface Mesma { nome: string; de_reais: number; ate_reais: number | null; com: Linha; sem: Linha }
interface Nomeada extends Linha { nome: string }
interface Resultados {
  ano: number;
  salario_minimo: number;
  total: Linha & { imposto_bi: number };
  faixas: Faixa[];
  pico: { nome: string; ir: number; renda_mes: number };
  topo: Faixa;
  mesma_faixa: Mesma[];
  ocupacoes: { minimo_declarantes: number; quantas_no_total: number; maiores_rendas: Nomeada[] };
  natureza: Nomeada[];
  sexo: Nomeada[];
  empresa: { baixo: number; maximo: number };
  pof: {
    consumo_faixa_de_cima: number; renda_faixa_de_cima: number; total_mais_pobre: number; ate_mais_pobre: number;
    de_faixa_de_cima: number; topo_sem_empresa: number; topo_empresa_15: number; topo_empresa_34: number;
  };
  quem_financia: QuemFinancia;
  volta: Volta;
  progressivo: Progressivo;
}
/** E se o imposto de renda continuasse subindo até o topo? Contas paradas (progressivo.py). */
interface Cenario {
  extra_bi: number; pessoas: number;
  faixas: { nome: string; hoje: number; cenario: number; extra_bi: number }[];
  perto_de: { sus: number; bolsa_familia: number; creche: number; seguranca: number };
  familias_da_base: { menos_por_mes: number; sem_imposto: { dono: number; preco: number } };
  por_pessoa_mes?: number; familias_por_pessoa?: { dono: number; preco: number };
  daria_para: { ubs: number; creches: number; vagas_creche: number; obras_paradas: number; saneamento: number; estradas: number };
}
interface Progressivo {
  ritmo_por_dobra: number; aliquota_maxima: number; seguranca_bi: number; familias_base: number;
  saneamento_bi: number; estradas_bi: number; ubs_custo: number; creche: { valor: number; criancas: number };
  obras_paradas: { obras: number; falta: number; data_base: string };
  subida: { de_sm: number; ate: string; faixas: number };
  cenarios: { regra_2026: Cenario; topo_no_pico: Cenario; todos_no_pico: Cenario; continua_subindo: Cenario; meio_ritmo: Cenario };
}
/** De cada R$ 100 (já arredondado a uma casa, como no Lean): base, meio, alto e royalties. */
interface Grupos { base: number; meio: number; alto: number; royalties: number }
interface Caso { total: Grupos; faixas: number[]; uniao: Grupos; estados: Grupos; prefeituras: Grupos; vezes: number }
type Tres = { base: number; meio: number; alto: number };
/** A volta: o que os governos gastaram em 2025 com benefícios, SUS e escola, por grupo de famílias (volta.py). */
interface Volta {
  total_bi: number;
  grupos: Tres;
  itens: ({ id: string; nome: string; bi: number } & Tres)[];
  por_familia_mes: Tres;
  ida_por_familia_mes: { dono: Tres; preco: Tres };
  educacao_sem_nivel_fora_bi: number;
}
interface QuemFinancia {
  total_bi: number;
  familias: { base: number; meio: number; alto: number };
  faixas_pof: { de_reais: number; ate_reais: number | null }[];
  governos_bi: { uniao: number; estados: number; prefeituras: number; fundos: number };
  casos: { dono: Caso; preco: Caso };
  sem_moradia: { dono: Grupos; preco: Grupos };
}

const r = dados as unknown as Resultados;

// ---------------------------------------------------------------- formato

const nf = (casas: number) => new Intl.NumberFormat("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas });
const nf0 = nf(0), nf1 = nf(1), nf2 = nf(2);

/** 0,114 → "R$ 11,40": reais de cada R$ 100. */
export const rs = (parte: number) => `R$ ${nf2.format(Math.round(parte * 1000) / 10)}`;
/** 0,775 → "R$ 77,50"; 0,39 → "R$ 39". */
export const rsCurto = (parte: number) => {
  const v = Math.round(parte * 1000) / 10;
  return `R$ ${Number.isInteger(v) ? nf0.format(v) : nf2.format(v)}`;
};
/** Reais por mês, curto: 706 → "R$ 706"; 4.236 → "R$ 4,2 mil"; 21.180 → "R$ 21 mil"; 1.685.155 → "R$ 1,7 milhão". */
export function mes(v: number): string {
  if (v < 1000) return `R$ ${nf0.format(v)}`;
  if (v < 10_000) return `R$ ${nf1.format(Math.round(v / 100) / 10)} mil`;
  if (v < 1_000_000) return `R$ ${nf0.format(Math.round(v / 1000))} mil`;
  const m = Math.round(v / 100_000) / 10;
  return `R$ ${nf1.format(m)} ${m < 2 ? "milhão" : "milhões"}`;
}
/** 44.776 → "44.776"; 1.369.171 → "1,4 milhão"; 10.908.688 → "10,9 milhões". */
export function pessoas(n: number): string {
  if (n < 1_000_000) return nf0.format(n);
  const m = Math.round(n / 100_000) / 10;
  return `${nf1.format(m)} ${m < 2 ? "milhão" : "milhões"}`;
}
/** 44.776 → "44.776 declarações"; 1.369.171 → "1,4 milhão de declarações". */
export const declaracoes = (n: number) => `${pessoas(n)}${n < 1_000_000 ? "" : " de"} declarações`;
const faixaReais = (f: { de_reais: number; ate_reais: number | null }) =>
  f.ate_reais === null ? `mais de ${mes(f.de_reais)}` : f.de_reais === 0 ? `até ${mes(f.ate_reais)}` : `de ${mes(f.de_reais)} a ${mes(f.ate_reais)}`;
/** Nome de grupo como se fala: tira abreviações da Receita. */
const NOMES: Record<string, string> = {
  "Titular de Cartório": "Dono de cartório",
  "Membro do Poder Judiciário e de Tribunal de Contas": "Juiz, desembargador, ministro e conselheiro de tribunal de contas",
  "Membro do Ministério Público (Procurador e Promotor)": "Procurador e promotor",
  "Advogado do setor público, Proc. Fazenda, Cons. Jurídico etc": "Advogado público (AGU, procuradorias)",
  "Atleta, desportista e afins": "Atleta",
  "Servidor das carreiras de auditoria fiscal e de fiscalização": "Auditor fiscal e fiscal",
  "Piloto de aeronaves, comandante de embarc., oficiais de máq.": "Piloto de avião e comandante de navio",
  "Dirigente, pres., diretor emp. indust., com. ou prest. serv.": "Dono ou diretor de empresa",
  "Produtor na exploração agropecuária": "Produtor rural",
  "Sociólogo e cientista político": "Sociólogo e cientista político",
  "Dirigente ou adm. part. político, organização patronal etc": "Dirigente de partido, sindicato patronal etc.",
  "Engenheiro, arquiteto e afins": "Engenheiro e arquiteto",
  "Servidor das carreiras do Poder Judiciário, Of. Justiça etc": "Servidor da Justiça",
  "Professor do ensino superior": "Professor universitário",
  "Ator, diretor de espetáculos": "Ator e diretor de espetáculos",
  "Empregado de empresa do setor privado, exceto de instituições financeiras": "Empregado de empresa privada",
  "Aposentado, militar da reserva ou reformado e pensionista de previdência, exceto os abrangidos pelo código 62": "Aposentado, militar da reserva e pensionista",
  "Proprietário de empresa ou de firma individual ou empregador-titular": "Dono de empresa",
  "Membro ou servidor público da administração direta municipal": "Servidor municipal",
  "Profissional liberal ou autônomo sem vínculo de emprego": "Profissional liberal ou autônomo",
  "Natureza da ocupação não especificada anteriormente": "Outros",
  "Membro ou servidor público da administração direta estadual e do Distrito Federal": "Servidor estadual",
  "Microempreendedor individual (MEI)": "Microempreendedor individual (MEI)",
  "Empregado de instituições financeiras públicas e privadas": "Bancário",
  "Servidor público de autarquia ou fundação municipal": "Servidor de autarquia municipal",
  "Servidor público de autarquia ou fundação estadual e do Distrito Federal": "Servidor de autarquia estadual",
  "Militar": "Militar",
  "Aposentado, militar reformado e pensionista de previdência oficial portador de moléstia grave": "Aposentado com doença grave (isento por lei)",
  "Servidor público de autarquia ou fundação federal": "Servidor de autarquia federal",
  "Membro ou servidor público da administração direta federal": "Servidor federal",
  "Empregado de empresa pública ou de sociedade de economia mista federal, exceto de instituições financeiras": "Empregado de estatal federal",
  "Espólio": "Espólio (declaração de quem morreu)",
  "Empregado de empresa pública ou de soc. de economia mista estadual e do Distrito Federal, exceto de instit. Financeiras": "Empregado de estatal estadual",
  "Empregado de empresa pública ou de sociedade de economia mista municipal": "Empregado de estatal municipal",
  "Capitalista, que auferiu rendimentos de capital, inclusive de aluguéis": "Vive de aplicações e aluguéis",
  "Beneficiário de pensão alimentícia": "Recebe pensão alimentícia",
  Masculino: "Homens",
  Feminino: "Mulheres",
};
const nome = (n: string) => NOMES[n] ?? n.replace(/ etc$/, " etc.");
const porNome = (lista: Nomeada[], n: string) => lista.find((x) => x.nome === n)!;

// ---------------------------------------------------------------- a análise

const t = r.topo;
const pico = r.faixas.find((f) => f.nome === r.pico.nome)!;
const maiorIr = Math.max(...r.faixas.map((f) => f.ir));
const exemplo = r.mesma_faixa.find((m) => m.nome === "De 10 a 15")!;
const topoMesma = r.mesma_faixa[r.mesma_faixa.length - 1];
const nat = (n: string) => porNome(r.natureza, n);
const empregado = nat("Empregado de empresa do setor privado, exceto de instituições financeiras");
const dono = nat("Proprietário de empresa ou de firma individual ou empregador-titular");
const federal = nat("Membro ou servidor público da administração direta federal");
const homens = porNome(r.sexo, "Masculino");
const mulheres = porNome(r.sexo, "Feminino");

export const TOPO = {
  ano: r.ano,
  sm: `R$ ${nf0.format(r.salario_minimo)}`,
  declarantes: declaracoes(r.total.declarantes),
  impostoBi: `R$ ${nf1.format(r.total.imposto_bi)} bilhões`,
  rendaTri: `R$ ${nf2.format(r.total.renda_bi / 1000)} trilhões`,
  pico: { faixa: faixaReais(pico), ir: rs(pico.ir), irInss: rs(pico.ir_inss), isento: rsCurto(pico.isento), pessoas: pessoas(pico.declarantes) },
  topo: {
    faixa: faixaReais(t), pessoas: pessoas(t.declarantes), media: mes(t.renda_mes), ir: rs(t.ir), irDecl: rs(t.ir_declaracao),
    isento: rsCurto(t.isento), dividendos: rsCurto(t.dividendos), empresa15: rs(t.empresa_15), empresa34: rs(t.empresa_34),
    minimo: t.com_minimo === null ? null : rs(t.com_minimo),
  },
  picoEmpresa34: rs(pico.empresa_34),
  picoEmpresa15: rs(pico.empresa_15),
  /** Cada faixa: a barra do imposto vai até a faixa que mais paga (largura 100). */
  faixas: r.faixas.map((f) => ({
    faixa: faixaReais(f), pessoas: declaracoes(f.declarantes), ir: rs(f.ir), largura: (100 * f.ir) / maiorIr,
    isento: rsCurto(f.isento), larguraDiv: 100 * f.dividendos, larguraOutros: 100 * (f.isento - f.dividendos),
    dividendos: rsCurto(f.dividendos), destaque: f.nome === pico.nome || f.nome === t.nome,
  })),
  mesma: {
    faixa: faixaReais(exemplo), com: rs(exemplo.com.ir), sem: rs(exemplo.sem.ir),
    comPessoas: pessoas(exemplo.com.declarantes), semPessoas: pessoas(exemplo.sem.declarantes),
    comMedia: mes(exemplo.com.renda_mes), semMedia: mes(exemplo.sem.renda_mes),
    topoCom: rs(topoMesma.com.ir), topoSem: rs(topoMesma.sem.ir),
    linhas: r.mesma_faixa.map((m) => {
      const maior = Math.max(...r.mesma_faixa.flatMap((x) => [x.com.ir, x.sem.ir]));
      return { faixa: faixaReais(m), com: rs(m.com.ir), sem: rs(m.sem.ir), lCom: (100 * m.com.ir) / maior, lSem: (100 * m.sem.ir) / maior };
    }),
  },
  natureza: {
    empregado: rs(empregado.ir), dono: rs(dono.ir), donoIsento: rsCurto(dono.isento), federal: rs(federal.ir),
    linhas: [...r.natureza]
      .sort((a, b) => b.ir - a.ir)
      .map((x) => ({ nome: nome(x.nome), pessoas: declaracoes(x.declarantes), media: mes(x.renda_mes), ir: rs(x.ir), isento: rsCurto(x.isento) })),
  },
  ocupacoes: {
    minimo: nf0.format(r.ocupacoes.minimo_declarantes), quantas: r.ocupacoes.quantas_no_total, mostradas: r.ocupacoes.maiores_rendas.length,
    linhas: r.ocupacoes.maiores_rendas.map((x) => ({
      nome: nome(x.nome), pessoas: declaracoes(x.declarantes), media: mes(x.renda_mes), ir: rs(x.ir), isento: rsCurto(x.isento), dividendos: rsCurto(x.dividendos),
    })),
    juizes: (() => {
      const j = r.ocupacoes.maiores_rendas.find((x) => x.nome === "Membro do Poder Judiciário e de Tribunal de Contas");
      return j ? { isento: rsCurto(j.isento), dividendos: rsCurto(j.dividendos) } : null;
    })(),
  },
  sexo: { homens: rs(homens.ir), mulheres: rs(mulheres.ir), homensMedia: mes(homens.renda_mes), mulheresMedia: mes(mulheres.renda_mes) },
  empresa: { baixo: `${Math.round(r.empresa.baixo * 100)}%`, maximo: `${Math.round(r.empresa.maximo * 100)}%` },
  pof: {
    consumo: rsCurto(r.pof.consumo_faixa_de_cima / 100), rendaCima: mes(r.pof.renda_faixa_de_cima), pobre: rs(r.pof.total_mais_pobre / 100),
    ateMaisPobre: `R$ ${nf0.format(r.pof.ate_mais_pobre)}`,
    topoSem: rs(r.pof.topo_sem_empresa), topo15: rs(r.pof.topo_empresa_15), topo34: rs(r.pof.topo_empresa_34),
  },
};

// ---------------------------------------------------------------- de onde vem o dinheiro público

const qf = r.quem_financia;
/** 25.9 → "R$ 25,90" (o valor já vem em reais de cada R$ 100). */
const r100 = (v: number) => `R$\u00a0${nf2.format(v)}`; // sem quebra entre "R$" e o número
/** Dois casos → "R$ 25,90 a R$ 31,20", do menor para o maior. */
const entre = (a: number, b: number) => (a === b ? r100(a) : `${r100(Math.min(a, b))} a ${r100(Math.max(a, b))}`);
const fxPof = qf.faixas_pof;
const ateBase = fxPof[3].de_reais, ateMeio = fxPof[6].de_reais;
const GRUPOS = ["base", "meio", "alto"] as const;
const cDono = qf.casos.dono, cPreco = qf.casos.preco;

export const QF = {
  total: `R$ ${nf2.format(qf.total_bi / 1000)} trilhões`,
  grupos: {
    base: { nome: "Base", renda: `até ${mes(ateBase)}`, familias: nf1.format(qf.familias.base) },
    meio: { nome: "Meio", renda: `de ${mes(ateBase)} a ${mes(ateMeio)}`, familias: nf1.format(qf.familias.meio) },
    alto: { nome: "Alto", renda: `mais de ${mes(ateMeio)}`, familias: nf1.format(qf.familias.alto) },
  },
  /** As três barras de R$ 100: famílias, imposto (empresa no dono) e imposto (empresa no preço). */
  barras: [
    { nome: "Famílias", nota: "de cada 100", v: { ...qf.familias, royalties: 0 } },
    { nome: "Impostos, com o das empresas pago pelos donos", nota: "de cada R$ 100", v: cDono.total },
    { nome: "Impostos, com o das empresas pago por quem compra", nota: "de cada R$ 100", v: cPreco.total },
  ].map((b) => ({ ...b, partes: [...GRUPOS, "royalties" as const].map((g) => ({ g, v: b.v[g], txt: nf1.format(b.v[g]) })) })),
  base: entre(cDono.total.base, cPreco.total.base),
  meio: entre(cDono.total.meio, cPreco.total.meio),
  alto: entre(cDono.total.alto, cPreco.total.alto),
  royalties: r100(cDono.total.royalties),
  vezes: `${Math.min(cDono.vezes, cPreco.vezes)} a ${Math.max(cDono.vezes, cPreco.vezes)}`,
  semMoradia: entre(qf.sem_moradia.dono.alto, qf.sem_moradia.preco.alto),
  governos: ([
    ["prefeituras", "Prefeituras", "posto de saúde, creche e escola do fundamental"],
    ["estados", "Estados", "hospitais estaduais, ensino médio, polícia"],
    ["uniao", "União", "parte do SUS, universidades federais, aposentadorias"],
  ] as const).map(([g, nome, paga]) => ({
    nome, paga, bi: `R$ ${nf2.format(qf.governos_bi[g] / 1000)} tri`,
    base: entre(cDono[g].base, cPreco[g].base), meio: entre(cDono[g].meio, cPreco[g].meio), alto: entre(cDono[g].alto, cPreco[g].alto),
  })),
};

// ---------------------------------------------------------------- e o que volta

const vt = r.volta;
const reais = (v: number) => `R$ ${nf0.format(v)}`;
/** R$ bilhões → "R$ 991 bi" ou "R$ 3,08 trilhões". */
const bi = (v: number) => (v >= 1000 ? `R$ ${nf2.format(v / 1000)} trilhões` : `R$ ${nf0.format(v)} bi`);

export const VOLTA = {
  total: bi(vt.total_bi),
  base: r100(vt.grupos.base), meio: r100(vt.grupos.meio), alto: r100(vt.grupos.alto),
  barras: [
    { nome: "Famílias", nota: "de cada 100", v: { ...qf.familias, royalties: 0 } },
    { nome: "O que volta em benefícios, SUS e escola", nota: "de cada R$ 100", v: { ...vt.grupos, royalties: 0 } },
  ].map((b) => ({ ...b, partes: GRUPOS.map((g) => ({ g, v: b.v[g], txt: nf1.format(b.v[g]) })) })),
  familia: GRUPOS.map((g) => {
    const a = vt.ida_por_familia_mes.dono[g], b = vt.ida_por_familia_mes.preco[g];
    return {
      g, nome: QF.grupos[g].nome, renda: QF.grupos[g].renda,
      entrega: a === b ? reais(a) : `${reais(Math.min(a, b))} a ${reais(Math.max(a, b))}`,
      recebe: reais(vt.por_familia_mes[g]),
      saldo: vt.por_familia_mes[g] > Math.max(a, b) ? "recebe mais" : vt.por_familia_mes[g] < Math.min(a, b) ? "entrega mais" : "empata",
    };
  }),
  itens: vt.itens.map((i) => ({ ...i, valor: bi(i.bi), b: r100(i.base), m: r100(i.meio), a: r100(i.alto) })),
  semNivel: bi(vt.educacao_sem_nivel_fora_bi),
};

export const RESPOSTA_TOPO =
  `Quem está no topo e recebe lucro de empresa entrega uma parte menor da renda. De cada R$ 100 que recebe, a família ` +
  `mais pobre entrega ${TOPO.pof.pobre} em impostos; quem ganha ${TOPO.topo.faixa} por mês, no máximo ${TOPO.pof.topoSem}. ` +
  `Com a mesma renda, quem não recebe lucro de empresa paga ${TOPO.mesma.sem} de imposto de renda; quem recebe, ${TOPO.mesma.com}. ` +
  `No total, a maior parte do dinheiro público vem do meio: de cada R$ 100 arrecadados, ${QF.meio} saem das famílias com renda ` +
  `${QF.grupos.meio.renda} por mês. E do que volta em benefícios, SUS e escola, ${VOLTA.base} de cada R$ 100 vão para ` +
  `as famílias com renda ${QF.grupos.base.renda}.`;
export const RESUMO_TOPO =
  `Juntamos as ${TOPO.declarantes} de imposto de renda de ${r.ano}, até as ${TOPO.topo.pessoas} pessoas que recebem em ` +
  `média ${TOPO.topo.media} por mês, com o imposto embutido no preço do que cada família compra, medido pelo IBGE, e ` +
  `seguimos os ${QF.total} arrecadados em 2025 até a família de onde saíram.`;

// ── E se o imposto continuasse subindo? (progressivo.py) ─────────────────────────────────────────
const pg = r.progressivo;
/** 0,64 → "64%"; 2,2 → "2,2 vezes" */
const vezes = (v: number) => (v < 1 ? `${nf0.format(v * 100)}%` : `${nf1.format(v)} vezes`);
const milhar = (n: number) => (n < 1000 ? nf0.format(n) : `${nf1.format(Math.round(n / 100) / 10)} mil`);
const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
const mesAno = (d: string) => `${MESES[Number(d.slice(5, 7)) - 1]} de ${d.slice(0, 4)}`;
const milhoes = (n: number) => `${nf1.format(n / 1e6)} milhões`;
const faixaDe = (n: string) => faixaReais(r.faixas.find((f) => f.nome === n)!);
const cen = (id: keyof Progressivo["cenarios"], nome: string, quem: string) => {
  const c = pg.cenarios[id];
  return {
    id, nome, quem, extra: bi(c.extra_bi), sus: vezes(c.perto_de.sus), seguranca: vezes(c.perto_de.seguranca),
    bolsa: vezes(c.perto_de.bolsa_familia), creche: vezes(c.perto_de.creche),
    menosPorMes: reais(c.familias_da_base.menos_por_mes),
    paradas: vezes(c.daria_para.obras_paradas), saneamento: vezes(c.daria_para.saneamento),
    estradas: vezes(c.daria_para.estradas),
    semImposto: `${milhoes(Math.min(c.familias_da_base.sem_imposto.dono, c.familias_da_base.sem_imposto.preco))} a ${milhoes(Math.max(c.familias_da_base.sem_imposto.dono, c.familias_da_base.sem_imposto.preco))}`,
  };
};
const tp = pg.cenarios.topo_no_pico, cs = pg.cenarios.continua_subindo;
export const PROG = {
  ritmo: rs(pg.ritmo_por_dobra),
  maxima: rs(pg.aliquota_maxima),
  pico: rs(r.pico.ir),
  picoFaixa: faixaDe(r.pico.nome),
  seguranca: bi(pg.seguranca_bi),
  saneamento: bi(pg.saneamento_bi),
  estradas: bi(pg.estradas_bi),
  paradas: { obras: nf0.format(pg.obras_paradas.obras), falta: `R$ ${nf1.format(pg.obras_paradas.falta / 1e9)} bi`,
    data: mesAno(pg.obras_paradas.data_base) },
  ubsCusto: `R$ ${nf1.format(pg.ubs_custo / 1e6)} milhão`,
  crecheCusto: `R$ ${nf1.format(pg.creche.valor / 1e6)} milhões`,
  crecheCriancas: pg.creche.criancas,
  sus: bi(vt.itens.find((i) => i.id === "sus")!.bi),
  familiasBase: `${nf0.format(Math.round(pg.familias_base / 1e6))} milhões`,
  cenarios: [
    cen("regra_2026", "A regra de 2026 (já é lei)", `${pessoas(pg.cenarios.regra_2026.pessoas)} pessoas`),
    cen("topo_no_pico", `O topo paga como o pico, ${rs(r.pico.ir)}`, `${pessoas(tp.pessoas)} pessoas`),
    cen("todos_no_pico", `Ninguém acima do pico paga menos que ${rs(r.pico.ir)}`, `${pessoas(pg.cenarios.todos_no_pico.pessoas)} de pessoas`),
    cen("meio_ritmo", "Continua subindo, na metade do ritmo", `${pessoas(pg.cenarios.meio_ritmo.pessoas)} de pessoas`),
    cen("continua_subindo", "Continua subindo, no mesmo ritmo", `${pessoas(cs.pessoas)} de pessoas`),
  ],
  topo: {
    pessoas: pessoas(tp.pessoas), extra: bi(tp.extra_bi), porPessoa: mes(tp.por_pessoa_mes!), media: mes(t.renda_mes),
    ubs: milhar(tp.daria_para.ubs), creches: milhar(tp.daria_para.creches), vagas: pessoas(tp.daria_para.vagas_creche),
    familias: `${Math.min(tp.familias_por_pessoa!.dono, tp.familias_por_pessoa!.preco)} a ${Math.max(tp.familias_por_pessoa!.dono, tp.familias_por_pessoa!.preco)}`,
  },
  subindo: {
    extra: bi(cs.extra_bi), menosPorMes: reais(cs.familias_da_base.menos_por_mes),
    faixas: cs.faixas.map((f) => ({ faixa: faixaDe(f.nome), hoje: rs(f.hoje), cenario: rs(f.cenario), extra: bi(f.extra_bi) })),
  },
};
