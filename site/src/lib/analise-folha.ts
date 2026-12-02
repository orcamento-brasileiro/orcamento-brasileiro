/**
 * A análise "De cada R$ 100 da folha de cada ministério, quanto vai para quem já saiu do serviço?".
 *
 * Os números vêm de analises/folha-ministerios/resultados.json, gravado por `uv run analise-folha-ministerios`
 * (pipeline/…/analise_folha_ministerios.py). Aqui só muda o formato: de fração para reais de cada R$ 100, e os
 * nomes dos órgãos como se fala. Nenhuma conta nova.
 */
import dados from "../../../analises/folha-ministerios/resultados.json";

interface Partes { total_bi: number; apos: number; pens: number; fora: number }
interface Orgao extends Partes { cod: string; nome: string; grupo: "comparavel" | "mudou" | "pequeno"; antes?: Partes & { ano: number } }
interface Conta extends Partes { id: "central" | "ex_territorios" | "fcdf" }
interface DoPoder extends Partes { poder: string; nome: string }
interface Pessoas {
  mes: string;
  ativa: { civis: number; militares: number; sem_pagamento: number };
  aposentados: { civis: number; militares: number };
  pensionistas: { civis: number; militares: number };
  central: { aposentados: number; pensionistas: number; cargos: { cargo: string; n: number; parte: number }[] };
  ex_territorios: { ativa: number };
  exemplos: Record<"antigo" | "novo", { orgao: string; ativa: number; aposentados: number }>;
}
interface Resultados {
  ano: number;
  painel: {
    pessoal_bi: number; apos_bi: number; pens_bi: number; fora_bi: number; ativa_bi: number; apos: number; pens: number;
    fora: number; patronal_bi: number; fora_com_patronal: number; uniao_sem_divida_bi: number; peso: number;
  };
  orgaos: Orgao[];
  contas: Conta[];
  origem_da_conta_unica: { uo: string; nome: string; orgao: string; fora_antes_bi: number; fora_bi: number }[];
  serie: { ano: number; pessoal_bi: number; apos: number; pens: number; fora: number }[];
  estaveis: { cod: string; nome: string; primeiro: number; ultimo: number }[];
  cresceu: { antes: number; ativa: number; fora: number; salarios_educacao?: number; parte_da_educacao?: number };
  empresas: { orgao: string; uo: string; nome: string; total_bi: number; fora_sem_ela: number }[];
  poderes: { orgaos: DoPoder[]; poderes: DoPoder[] } | null;
  tesouro: { ano: number; servidores: number; governo: number; beneficios: number } | null;
  pessoas: Pessoas | null;
}

const r = dados as unknown as Resultados;

// ---------------------------------------------------------------- formato

const nf = (casas: number) => new Intl.NumberFormat("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas });
const nf0 = nf(0), nf1 = nf(1), nf2 = nf(2);
const lista = new Intl.ListFormat("pt-BR", { style: "long", type: "conjunction" });

/** 0,6337 → 63,4: reais de cada R$ 100, com uma casa. */
const cem = (parte: number) => Math.round(parte * 1000) / 10;
/** 0,6337 → "R$ 63,40". */
export const rs = (parte: number) => `R$ ${nf2.format(cem(parte))}`;
/** 0,4904 → "R$ 49". */
export const rsInteiro = (parte: number) => `R$ ${nf0.format(Math.round(parte * 100))}`;
/** 94,543 → "R$ 94,5 bi"; 2,676 → "R$ 2,68 bi"; 0,053 → "R$ 53 milhões". */
export function biCurto(v: number): string {
  if (v < 0.1) return `R$ ${nf0.format(Math.round(v * 1000))} milhões`;
  return `R$ ${(v >= 10 ? nf1 : nf2).format(v)} bi`;
}
/** 148,42 → "R$ 148,4 bilhões"; 17,0 → "R$ 17 bilhões". */
export const biTexto = (v: number) => `R$ ${nf1.format(v).replace(/,0$/, "")} ${v < 2 ? "bilhão" : "bilhões"}`;
/** 826098 → "826 mil"; 1070628 → "1,07 milhão". */
export function pessoas(n: number): string {
  if (n >= 1e6) return `${nf2.format(n / 1e6)} ${n < 2e6 ? "milhão" : "milhões"}`;
  return `${nf0.format(Math.round(n / 1000))} mil`;
}
/** 0,109 → "11%". */
const pct = (f: number) => `${nf0.format(Math.round(f * 100))}%`;
const EXTENSO = ["zero", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez", "onze", "doze"];
export const porExtenso = (n: number) => EXTENSO[n] ?? String(n);
const maiuscula = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

// ---------------------------------------------------------------- os nomes como se fala

/** O nome do órgão na página, quando o do orçamento é comprido ou sai cortado. */
const NOMES: Record<string, string> = {
  "20000": "Presidência da República", "24000": "Ciência, Tecnologia e Inovação", "25201": "Banco Central",
  "28000": "Desenvolvimento, Indústria e Comércio", "33000": "Previdência Social", "37000": "Controladoria-Geral da União",
  "44000": "Meio Ambiente", "46000": "Gestão e Inovação", "47000": "Planejamento e Orçamento", "49000": "Desenvolvimento Agrário",
  "53000": "Integração e Desenvolvimento Regional", "55000": "Desenvolvimento e Assistência Social",
  "63000": "Advocacia-Geral da União", "69000": "Empreendedorismo e Microempresa", "84000": "Povos Indígenas",
};
/** Uma palavra só, para o título de uma parte. */
const CURTO: Record<string, string> = { "25000": "Fazenda", "39000": "Transportes", "40000": "Trabalho", "46000": "Gestão" };
/** "na folha da Fazenda", "nos Transportes". */
const DE: Record<string, string> = { "25000": "da Fazenda", "39000": "dos Transportes", "40000": "do Trabalho", "46000": "da Gestão" };
const EM: Record<string, string> = {
  "52000": "na Defesa", "26000": "na Educação", "36000": "na Saúde", "25201": "no Banco Central", "30000": "na Justiça",
  "33000": "na Previdência", "25000": "na Fazenda", "22000": "na Agricultura",
};
/** O que há dentro do órgão, quando o nome não diz. */
const DETALHE: Record<string, string> = {
  "33000": "inclui o INSS", "47000": "inclui o IBGE e o Ipea", "84000": "inclui a Funai", "49000": "inclui o Incra e a Conab",
  "25000": "sem o fundo do Distrito Federal", "46000": "só o próprio ministério", "56000": "empresas de trens urbanos",
};
const DETALHE_PODER: Record<string, string> = {
  "Justiça do Trabalho": "24 tribunais regionais e o TST", "Justiça Eleitoral": "27 tribunais regionais e o TSE",
  "Justiça Federal": "6 tribunais regionais",
};
const NOME_PODER: Record<string, string> = { "Tribunal de Justiça do DF e Territórios": "Tribunal de Justiça do Distrito Federal" };

export interface Linha { nome: string; det: string; apos: number; pens: number; fora: string }
const linha = (nome: string, det: string, p: Partes): Linha => ({ nome, det, apos: p.apos * 100, pens: p.pens * 100, fora: rs(p.fora) });
const nome = (o: Orgao) => NOMES[o.cod] ?? o.nome;
const detalhe = (o: Orgao, total = o.total_bi) => [`${biCurto(total)} de pessoal`, DETALHE[o.cod]].filter(Boolean).join(" · ");
const doGrupo = (g: Orgao["grupo"]) => r.orgaos.filter((o) => o.grupo === g);
const orgao = (cod: string) => r.orgaos.find((o) => o.cod === cod);

// ---------------------------------------------------------------- os números da página

const p = r.painel;
const maiores = [...r.orgaos].sort((a, b) => b.total_bi - a.total_bi).slice(0, 3);
const extremos = [...maiores].sort((a, b) => b.fora - a.fora);
const mudou = doGrupo("mudou").sort((a, b) => (b.antes?.total_bi ?? 0) - (a.antes?.total_bi ?? 0));
const pequenos = doGrupo("pequeno").sort((a, b) => b.total_bi - a.total_bi);
const conta = (id: Conta["id"]) => r.contas.find((x) => x.id === id);

// A Gestão como aparece no orçamento, com as duas contas dentro: quanto iria para quem saiu.
const naGestao = [orgao("46000"), conta("central"), conta("ex_territorios")].filter((x): x is Orgao | Conta => Boolean(x));
const gestaoBruta = naGestao.reduce((s, x) => s + x.total_bi * x.fora, 0) / Math.max(naGestao.reduce((s, x) => s + x.total_bi, 0), 0.001);

const receita = r.origem_da_conta_unica.find((u) => u.uo === "25103");
const cargos = r.pessoas?.central.cargos ?? [];
const parteDosCargos = (re: RegExp) => cargos.filter((x) => re.test(x.cargo)).reduce((s, x) => s + x.parte, 0);

const TEXTO_CONTA: Record<Conta["id"], { nome: string; texto: string }> = {
  central: {
    nome: "A conta única dos aposentados",
    texto: `Aposentados e pensionistas ${lista.format([...mudou.map((o) => DE[o.cod] ?? `de ${nome(o)}`), "de órgãos menores"])}, pagos desde ${r.ano} por uma unidade do orçamento sob supervisão do Ministério da Gestão.`
      + (receita ? ` Em ${r.cresceu.antes}, só os da Receita Federal somavam ${biTexto(receita.fora_antes_bi)}.` : ""),
  },
  ex_territorios: {
    nome: "Ex-territórios e antigo Distrito Federal",
    texto: "Servidores, policiais e bombeiros do Amapá, de Roraima, de Rondônia e do Acre de quando eram territórios federais, e do Rio de Janeiro de quando era a capital. Continuam na folha da União"
      + (r.pessoas ? `, e ${pessoas(r.pessoas.ex_territorios.ativa)} deles ainda estão na ativa.` : "."),
  },
  fcdf: {
    nome: "Fundo Constitucional do Distrito Federal",
    texto: "A União paga a polícia e os bombeiros de Brasília e ajuda a pagar a saúde e a educação (Constituição, art. 21, XIV). No orçamento, o fundo fica dentro do Ministério da Fazenda.",
  },
};

const serie = r.serie.map((s) => ({ ano: s.ano, apos: s.apos * 100, pens: s.pens * 100, valor: cem(s.fora), fora: rs(s.fora) }));
const maiorDaSerie = Math.max(...serie.map((s) => s.valor));
const ultimoDaSerie = serie[serie.length - 1];
const maisSubiu = [...r.estaveis].sort((a, b) => (b.ultimo - b.primeiro) - (a.ultimo - a.primeiro))[0];
const f = r.pessoas;
const naAtiva = f ? f.ativa.civis + f.ativa.militares : 0;
const aposentados = f ? f.aposentados.civis + f.aposentados.militares : 0;
const pensionistas = f ? f.pensionistas.civis + f.pensionistas.militares : 0;
const por100 = (x: { ativa: number; aposentados: number }) => Math.round((100 * x.aposentados) / Math.max(x.ativa, 1));
const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
const doPoder = (n: string) => r.poderes?.orgaos.find((x) => x.nome === n) ?? r.poderes?.poderes.find((x) => x.poder === n);
const executivo = r.poderes?.poderes.find((x) => x.poder === "Executivo");
const empresa = (cod: string) => r.empresas.find((e) => e.orgao === cod);

export const FOLHA = {
  ano: r.ano,
  anoAntes: r.cresceu.antes,
  // O total e a resposta
  pessoal: biTexto(p.pessoal_bi),
  fora: rsInteiro(p.fora),
  ativa: rsInteiro(1 - p.fora),
  foraBi: biTexto(p.fora_bi),
  peso: rs(p.peso),
  maiores: maiores.map((o) => ({ nome: nome(o), em: EM[o.cod] ?? `em ${nome(o)}`, fora: rsInteiro(o.fora) })),
  maior: { de: (EM[extremos[0].cod] ?? nome(extremos[0])).replace(/^n/, "d"), fora: rsInteiro(extremos[0].fora) },
  menor: { de: (EM[extremos[2].cod] ?? nome(extremos[2])).replace(/^n/, "d"), fora: rsInteiro(extremos[2].fora) },
  // Órgão por órgão
  comparaveis: doGrupo("comparavel").map((o) => linha(nome(o), detalhe(o), o)),
  educacao: empresa("26000") ? { empresa: biTexto(empresa("26000")!.total_bi), semEla: rs(empresa("26000")!.fora_sem_ela) } : null,
  agricultura: empresa("22000") ? { semEla: rs(empresa("22000")!.fora_sem_ela) } : null,
  // Os que mudaram de lugar no orçamento
  mudou: mudou.map((o) => ({
    nome: nome(o), det: DETALHE[o.cod] ?? "",
    antes: { apos: (o.antes?.apos ?? 0) * 100, pens: (o.antes?.pens ?? 0) * 100, fora: rs(o.antes?.fora ?? 0) },
    agora: { apos: o.apos * 100, pens: o.pens * 100, fora: rs(o.fora) },
  })),
  mudouNomes: lista.format(mudou.map((o) => CURTO[o.cod] ?? nome(o))),
  mudouQuantos: porExtenso(mudou.length),
  mudouExemplo: mudou[0] ? { de: DE[mudou[0].cod] ?? `de ${nome(mudou[0])}`, antes: rs(mudou[0].antes?.fora ?? 0), agora: rs(mudou[0].fora) } : null,
  // Os pequenos
  pequenos: pequenos.map((o) => linha(nome(o), detalhe(o), o)),
  pequenosQuantos: maiuscula(porExtenso(pequenos.length)),
  temCidades: pequenos.some((o) => o.cod === "56000"),
  // As três contas
  contas: r.contas.map((x) => ({ ...TEXTO_CONTA[x.id], valor: biTexto(x.total_bi), apos: x.apos * 100, pens: x.pens * 100, fora: rs(x.fora) })),
  central: biTexto(conta("central")?.total_bi ?? 0),
  gestaoBruta: rsInteiro(gestaoBruta),
  gestaoPassaDaDefesa: gestaoBruta > (orgao("52000")?.fora ?? 1),
  cargos: f ? { mes: `${MESES[Number(f.mes.slice(5)) - 1]} de ${f.mes.slice(0, 4)}`, receita: rsInteiro(parteDosCargos(/RECEITA|REC FEDERAL/)),
                trabalho: rsInteiro(parteDosCargos(/AUDITOR FISCAL DO TRABALHO/)) } : null,
  // Os outros Poderes
  poderes: r.poderes && executivo ? {
    linhas: [...r.poderes.orgaos.map((x) => linha(NOME_PODER[x.nome] ?? x.nome, [biCurto(x.total_bi), DETALHE_PODER[x.nome]].filter(Boolean).join(" · "), x)),
             linha("Poder Executivo, pelo mesmo relatório", `${biCurto(executivo.total_bi)} · para comparar`, executivo)],
    senado: rs(doPoder("Senado Federal")?.fora ?? 0), camara: rs(doPoder("Câmara dos Deputados")?.fora ?? 0),
    justica: rs(doPoder("Judiciário")?.fora ?? 0), mp: rs(doPoder("Ministério Público")?.fora ?? 0),
    executivo: rs(executivo.fora), nossa: rs(p.fora),
  } : null,
  // A série
  serie,
  seriePrimeiro: { ano: serie[0].ano, fora: serie[0].fora },
  serieMaior: { fora: `R$ ${nf2.format(maiorDaSerie)}`, anos: lista.format(serie.filter((s) => s.valor === maiorDaSerie).map((s) => String(s.ano))) },
  serieUltimo: { ano: ultimoDaSerie.ano, fora: ultimoDaSerie.fora, caiu: ultimoDaSerie.valor < maiorDaSerie },
  cresceu: { ativa: pct(r.cresceu.ativa), fora: pct(r.cresceu.fora),
             educacao: (r.cresceu.parte_da_educacao ?? 0) > 0.5 ? pct(r.cresceu.salarios_educacao ?? 0) : null },
  estaveis: r.estaveis.map((e) => ({ nome: NOMES[e.cod] ?? e.nome, primeiro: rs(e.primeiro), ultimo: rs(e.ultimo) })),
  estaveisQuantos: maiuscula(porExtenso(r.estaveis.length)),
  maisSubiu: maisSubiu ? { em: EM[maisSubiu.cod] ?? `em ${maisSubiu.nome}`, de: rs(maisSubiu.primeiro), para: rs(maisSubiu.ultimo) } : null,
  // As pessoas
  pessoas: f ? {
    mes: `${MESES[Number(f.mes.slice(5)) - 1]} de ${f.mes.slice(0, 4)}`,
    ativa: pessoas(naAtiva), civis: pessoas(f.ativa.civis), militares: pessoas(f.ativa.militares),
    aposentados: pessoas(aposentados), pensionistas: pessoas(pensionistas), fora: pessoas(aposentados + pensionistas),
    foraCurto: pessoas(aposentados + pensionistas).replace(/ milh(ão|ões)$/, " mi"),
    semPagamento: pessoas(f.ativa.sem_pagamento), antigo: por100(f.exemplos.antigo), novo: por100(f.exemplos.novo),
  } : null,
  // Quem paga
  tesouro: r.tesouro ? { ano: r.tesouro.ano, servidores: biTexto(r.tesouro.servidores), governo: biTexto(r.tesouro.governo), beneficios: biTexto(r.tesouro.beneficios) } : null,
  // Os limites
  patronal: biTexto(p.patronal_bi),
  foraComPatronal: rsInteiro(p.fora_com_patronal),
};

/** A resposta em uma frase, para a lista de análises e a descrição da página. */
export const RESPOSTA_FOLHA = `${FOLHA.fora}, somando todo o Poder Executivo federal. ${lista.format(FOLHA.maiores.map((m) => `${m.fora} ${m.em}`))}.`;
export const RESUMO_FOLHA = `Separamos, órgão por órgão, os ${FOLHA.pessoal} que o governo federal pagou em ${FOLHA.ano} a servidores, militares, aposentados e pensionistas. E por que em ${FOLHA.mudouQuantos} ministérios a conta não fecha.`;
