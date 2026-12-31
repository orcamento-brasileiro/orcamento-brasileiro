/**
 * Emendas × repasses que o governo escolhe: os números da página /analises/emendas-repasses.
 *
 * Vêm de analises/emendas-repasses/resultados.json, gravado por `uv run analise-emendas-repasses`
 * (pipeline/…/analise_emendas_repasses.py). A página não refaz conta nenhuma: só troca o formato.
 */
import r from "../../../analises/emendas-repasses/resultados.json";

/** "R$" com espaço que não quebra: no celular, a linha não pode terminar em "R$" e deixar o número para a outra. */
const RS = "R$\u00a0";
const int = (v: number) => Math.round(v).toLocaleString("pt-BR");
const rs = (v: number) => `${RS}${int(v)}`;
const bi = (v: number) => `${RS}${int(v)} bilhões`;
const pobre = (x: { fatia: number[] }) => Math.round(x.fatia[0]!);
const rico = (x: { fatia: number[] }) => Math.round(x.fatia[4]!);

const em = r.emendas;
const es = r.escolha;
const t = r.testes;
const peso = r.peso_2025.de_cada_100;

export const RESPOSTA_REPASSES =
  `Os dois chegam, e na mesma medida. De cada ${RS}100 que foram para prefeituras, ${rs(em.fatia[0]!)} das emendas e ${rs(es.fatia[0]!)} das obras e convênios escolhidos pelo governo federal ficaram com as cidades mais pobres, onde mora um em cada cinco brasileiros.`;
export const RESUMO_REPASSES =
  "Seguimos o dinheiro federal que chegou às prefeituras de janeiro de 2022 a novembro de 2026. Separamos o que deputados e senadores indicam, o que o governo escolhe e o que segue uma regra, e comparamos pela renda de cada cidade.";

/** Os tipos de repasse, do que mais vai às cidades pobres para o que menos vai. */
const NOMES: Record<string, [string, string]> = {
  "bancada": ["Emenda de bancada", "deputados e senadores de um estado, juntos"],
  "convênios": ["Convênios do governo", "o governo aprova o projeto da prefeitura"],
  "Pix": ["Emenda Pix", "um deputado ou senador, direto na conta da prefeitura"],
  "relator": ["Emenda de relator", "até 2022; o que ficou para pagar saiu depois"],
  "comissão": ["Emenda de comissão", "uma comissão da Câmara ou do Senado"],
  "obras e equipamentos": ["Obras e equipamentos do governo", "PAC, creches, ônibus escolares, postos"],
  "individual (sem Pix)": ["Emenda individual", "um deputado ou senador, com destino definido; sem as Pix"],
};
const doGoverno = new Set(["convênios", "obras e equipamentos"]);

const referencia = [
  { nome: "Fundeb: o que a União põe", dica: "vai para as redes com menos dinheiro por aluno", v: pobre(r.fundeb), tipo: "regra" },
  { nome: "Tudo o que segue regra", dica: "com o Fundeb, sem o FPM", v: pobre(r.regra_sem_fpm), tipo: "regra" },
  { nome: "Emendas", dica: "", v: pobre(em), tipo: "emendas" },
  { nome: "Escolha do governo", dica: "obras e convênios", v: pobre(es), tipo: "escolha" },
  { nome: "FPM, só 2025", dica: "segue principalmente o tamanho da população", v: pobre(r.fpm_2025), tipo: "regra" },
  { nome: "Hospitais e especialistas do SUS", dica: "não dá para separar regra de escolha", v: pobre(r.mac), tipo: "mac" },
];

export const REPASSES = {
  grupos: r.grupos.map((g) => ({ cidades: int(g.cidades), renda: rs(g.renda) })),
  barras: [
    { quem: "Emendas", total: bi(em.total_bi), partes: em.fatia.map((v) => Math.round(v)) },
    { quem: "Escolha do governo", total: bi(es.total_bi), partes: es.fatia.map((v) => Math.round(v)) },
  ],
  em: { pobre: pobre(em), rico: rico(em), total: bi(em.total_bi), moradorPobre: rs(em.por_morador[0]!), moradorRico: rs(em.por_morador[4]!) },
  es: { pobre: pobre(es), rico: rico(es), total: bi(es.total_bi), moradorPobre: rs(es.por_morador[0]!), moradorRico: rs(es.por_morador[4]!) },
  vezes: int(em.total_bi / es.total_bi),
  parecidas: { em: r.parecidas.emendas.valor, es: r.parecidas.escolha.valor },
  margem: { menos: Math.round(Math.abs(r.faixa95.diferenca[0]!)), mais: Math.round(r.faixa95.diferenca[1]!) },
  degraus: [
    { quem: "Como foi", em: Math.round(r.degraus.emendas[0]!), es: Math.round(r.degraus.escolha[0]!) },
    { quem: "Se cada estado recebesse o mesmo por morador", em: Math.round(r.degraus.emendas[1]!), es: Math.round(r.degraus.escolha[1]!) },
    { quem: "Se, além disso, cada tamanho de cidade recebesse o mesmo por morador", em: Math.round(r.degraus.emendas[2]!), es: Math.round(r.degraus.escolha[2]!) },
  ],
  tipos: Object.entries(r.tipos)
    .map(([k, x]) => ({ nome: NOMES[k]![0], dica: NOMES[k]![1], governo: doGoverno.has(k), ordem: x.fatia[0]!, pobre: pobre(x), rico: rico(x), total: `${rs(x.total_bi)}\u00a0bi` }))
    .sort((a, b) => b.ordem - a.ordem),
  anos: r.anos.map((a) => ({ ano: a.ano === 2026 ? "2026, até novembro" : String(a.ano), em: Math.round(a.emendas), es: Math.round(a.escolha), emBi: int(a.emendas_bi), esBi: int(a.escolha_bi) })),
  referencia,
  peso: [
    { chave: "fpm", nome: "FPM, o fundo dividido entre todas as cidades", v: Math.round(peso.fpm) },
    { chave: "regra", nome: "Outros repasses com regra", v: Math.round(peso.regra) },
    { chave: "mac", nome: "Hospitais e especialistas do SUS", v: Math.round(peso.mac) },
    { chave: "emendas", nome: "Emendas", v: Math.round(peso.emendas) },
    { chave: "escolha", nome: "Escolha do governo", v: Math.round(peso.escolha) },
  ],
  pesoTotal: bi(r.peso_2025.total_bi),
  mac: { total: bi(r.mac.total_bi), pobre: pobre(r.mac), rico: rico(r.mac), seContar: Math.round(r.mac.escolha_se_contar) },
  soConvenios: { pobre: Math.round(t["só convênios"].escolha), parecidas: t["só convênios"].escolha_parecidas },
  entidades: { em: Math.round(t["com o dinheiro que vai para entidades"].emendas), es: Math.round(t["com o dinheiro que vai para entidades"].escolha) },
};
