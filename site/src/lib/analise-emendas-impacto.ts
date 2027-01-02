/**
 * As emendas deram certo? Os números da página /analises/emendas-impacto.
 *
 * Vêm de analises/emendas-impacto/resultados.json, gravado por `uv run analise-emendas-impacto`
 * (pipeline/…/analise_emendas_impacto.py). A página não refaz conta nenhuma: só troca o formato.
 * O teste pipeline/tests/test_analise_emendas_impacto.py falha se o resultado deixar de sustentar o que a página diz.
 */
import r from "../../../analises/emendas-impacto/resultados.json";

/** "R$" com espaço que não quebra: no celular, a linha não pode terminar em "R$" e deixar o número para a outra. */
const RS = "R$\u00a0";
const int = (v: number) => Math.round(v).toLocaleString("pt-BR");
const dec = (v: number, casas = 1) => v.toLocaleString("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas });
const mil = (v: number) => `${RS}${int(v / 1000)}\u00a0mil`;

const anos = r.orcamento.anos;
const de = (ano: number) => anos.find((a) => a.ano === ano)!;
const repasse = (ano: number) => {
  const x = r.orcamento.repasses_a_prefeituras.find((a) => a.ano === ano)!;
  return { ano, governo: Math.round(x.governo), emendas: Math.round(x.emendas), soma: Math.round(x.soma), parte: Math.round(x.emendas_de_cada_100) };
};
const teto = Math.max(...anos.map((a) => a.de_cada_100));
const pequenas = r.ruas.grupos_ate_20_mil;
const entre = r.ruas.do_menor_ao_maior_ate_20_mil;

export const RESPOSTA_IMPACTO =
  "Em parte. O dinheiro passou a sair e chegou a quase todas as cidades. Nas pequenas, onde chegou mais emenda de obra, mais gente passou a viver em rua pavimentada. Em saúde, escola, emprego e tamanho da economia, não achamos melhora que dê para ligar às emendas.";
export const RESUMO_IMPACTO =
  "Contamos como as emendas nasceram, conferimos o que se prometeu quando o governo foi obrigado a pagar e comparamos cidades parecidas, antes e depois do dinheiro.";

/** O que olhamos: o que aconteceu onde chegou mais emenda, e o que sobrou depois de tentar derrubar a diferença. */
const medidas: { nome: string; mais: string; conferindo: string; conclusao: string; resiste?: boolean }[] = [
  { nome: "Rua pavimentada", mais: "Melhorou mais", conferindo: "Continua em todas as tentativas", conclusao: "Resiste, nas cidades pequenas", resiste: true },
  { nome: "Mortalidade infantil", mais: "Igual", conferindo: "Igual", conclusao: "Não achamos melhora" },
  { nome: "Internações que o posto de saúde evita", mais: "Igual", conferindo: "Igual", conclusao: "Não achamos melhora" },
  { nome: "Grávidas com 7 consultas ou mais", mais: "Melhorou um pouco mais", conferindo: "Já vinha assim antes do dinheiro", conclusao: "Não dá para ligar às emendas" },
  { nome: "Nota da escola, 1º ao 5º ano", mais: "Subiu um pouco mais", conferindo: "Parte começou antes do dinheiro", conclusao: "Dúvida" },
  { nome: "Nota da escola, 6º ao 9º ano", mais: "Subiu um pouco mais", conferindo: "Já vinha assim antes do dinheiro", conclusao: "Não dá para ligar às emendas" },
  { nome: "Pessoas trabalhando", mais: "Cresceu mais", conferindo: "Já vinha assim antes do dinheiro", conclusao: "Não dá para ligar às emendas" },
  { nome: "Tamanho da economia (PIB)", mais: "Igual", conferindo: "Igual", conclusao: "Não achamos melhora" },
  { nome: "Água encanada", mais: "Igual", conferindo: "Igual", conclusao: "Não achamos melhora" },
  { nome: "Esgoto", mais: "Melhorou um pouco mais", conferindo: "Some entre cidades da mesma região", conclusao: "Não dá para ligar às emendas" },
];

const p = r.pais;
export const IMPACTO = {
  peso: anos.map((a) => ({
    ano: a.ano, total: Math.round(a.de_cada_100), individuais: Math.round(a.individuais_de_cada_100),
    alturaTotal: (100 * a.de_cada_100) / teto, alturaIndividuais: (100 * a.individuais_de_cada_100) / teto,
  })),
  individuais: { de: Math.round(de(2014).individuais_de_cada_100), para: Math.round(de(2025).individuais_de_cada_100) },
  paraEscolher: { de: int(r.orcamento.para_escolher_bi["2014"]), para: int(r.orcamento.para_escolher_bi["2025"]) },
  total: int(r.orcamento.total_bi),
  repasses: [repasse(2017), repasse(2025)],
  maiorRepasse: repasse(2025).soma,
  pagoNoAno: { de: Math.round(de(2014).individuais_pago_no_ano), para: Math.round(de(2025).individuais_pago_no_ano) },
  reservado: Math.round(de(2025).individuais_reservado),
  obra: { de: Math.round(de(2014).individuais_obra), para: Math.round(de(2025).individuais_obra) },
  cidades: { de: int(r.cidades_com_emenda["2016"]), para: int(r.cidades_com_emenda["2025"]) },
  metade: int(r.emenda_por_morador_por_ano.metade),
  mortalidadeVisivel: int(2.8 * r.medidas.mortalidade.margem * 10),
  medidas,
  aMais: `${Math.floor(entre.diferenca)} a ${Math.ceil(entre.diferenca)}`,
  margem: `de ${int(entre.faixa95[0]!)} a ${int(entre.faixa95[1]!)}`,
  partida: Math.round(pequenas[0]!.antes),
  grupos: pequenas.map((g, i) => ({
    nome: ["Receberam menos", "2º grupo", "3º grupo", "4º grupo", "Receberam mais"][i]!,
    emenda: `${RS}${int(g.emenda)}`, ganho: dec(g.ganho), largura: (100 * g.ganho) / pequenas[4]!.ganho, destaque: i === 4,
  })),
  custo: { menos: mil(r.ruas.custo_por_morador_ate_20_mil.menos), mais: mil(r.ruas.custo_por_morador_ate_20_mil.mais) },
  pais: [
    { nome: "Mortalidade infantil, por mil nascidos", v: [dec(p.mortalidade["2004"]), dec(p.mortalidade["2014"]), dec(p.mortalidade["2024"])], anos: [2004, 2014, 2024] },
    { nome: "Nota da escola municipal, 1º ao 5º ano", v: [dec(p.nota_1a5["2005"]), dec(p.nota_1a5["2015"]), dec(p.nota_1a5["2025"])], anos: [2005, 2015, 2025] },
    { nome: "Grávidas com 7 consultas ou mais, de cada 100", v: [int(p.consultas["2004"]), int(p.consultas["2014"]), int(p.consultas["2024"])], anos: [2004, 2014, 2024] },
  ],
};
