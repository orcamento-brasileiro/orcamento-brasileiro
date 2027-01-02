/**
 * A seção Análises: a lista das análises publicadas e os números da análise emendas × votos.
 *
 * Os números vêm de analises/emendas-votos/resultados.json, que é a cópia, no repositório, do que o comando
 * `uv run analise-emendas-votos` gravou e publicou no espelho (pipeline/…/analise_emendas_votos.py). A página não
 * refaz conta nenhuma: só troca o formato, de coeficiente para reais ("se uma cidade recebe R$ 100…").
 */
import resultados from "../../../analises/emendas-votos/resultados.json";
import os from "../../../analises/os-saude/resultados.json";
import es from "../../../analises/emendas-saude/resultados.json";
import { RESPOSTA_IMPACTO, RESUMO_IMPACTO } from "./analise-emendas-impacto";
import { RESPOSTA_REPASSES, RESUMO_REPASSES } from "./analise-emendas-repasses";
import { RESPOSTA_FOLHA, RESUMO_FOLHA } from "./analise-folha";
import { RESPOSTA_JURO, RESUMO_JURO } from "./analise-juro";
import { RESPOSTA_PEC, RESUMO_PEC } from "./analise-pec";
import { RESPOSTA_STREAMING, RESUMO_STREAMING } from "./analise-streaming";
import { RESPOSTA_TOPO, RESUMO_TOPO } from "./analise-topo";
import { RESPOSTA_TRAVA, RESUMO_TRAVA } from "./analise-trava";

const REPO = "https://github.com/orcamento-brasileiro/orcamento-brasileiro/tree/main/analises";

export interface Analise {
  slug: string;
  titulo: string;
  /** A resposta em uma frase, em negrito na lista e no alto da página. */
  resposta: string;
  resumo: string;
  data: string;          // AAAA-MM-DD
  temas: string[];
  fontes: string;
  github: string;
}

export const GITHUB_ANALISES = REPO;

export const ANALISES: Analise[] = [
  {
    slug: "emendas-impacto",
    titulo: "As emendas parlamentares deram certo?",
    resposta: RESPOSTA_IMPACTO,
    resumo: RESUMO_IMPACTO,
    data: "2027-01-02",
    temas: ["Emendas", "Cidades", "História"],
    fontes: "SIOP, Portal da Transparência, IBGE, DATASUS, Inep, leis e relatórios do Congresso",
    github: `${REPO}/emendas-impacto`,
  },
  {
    slug: "emendas-repasses",
    titulo: "As emendas chegam às cidades pobres? E o dinheiro que o governo escolhe mandar?",
    resposta: RESPOSTA_REPASSES,
    resumo: RESUMO_REPASSES,
    data: "2026-12-31",
    temas: ["Emendas", "Cidades", "Desigualdade"],
    fontes: "TCU (painel de transferências e emendas), IBGE (Censo 2022), Transferegov, Portal da Transparência",
    github: `${REPO}/emendas-repasses`,
  },
  {
    slug: "streaming",
    titulo: "Lei do streaming: de cada R$ 100 da nova cobrança, para onde vai o dinheiro?",
    resposta: RESPOSTA_STREAMING,
    resumo: RESUMO_STREAMING,
    data: "2026-12-31",
    temas: ["Impostos", "Cultura", "Streaming"],
    fontes: "Lei 15.616/2026 e vetos, Constituição, Ancine, Portal da Transparência",
    github: `${REPO}/streaming`,
  },
  {
    slug: "imposto-topo",
    titulo: "O sistema de impostos favorece alguma classe social?",
    resposta: RESPOSTA_TOPO,
    resumo: RESUMO_TOPO,
    data: "2026-12-16",
    temas: ["Impostos", "Imposto de renda", "Desigualdade"],
    fontes: "Receita Federal (Grandes Números do IRPF 2025, arrecadação de 2025), IBGE (POF 2024–2025), Tesouro Nacional (arrecadação e repasses de 2025)",
    github: `${REPO}/imposto-topo`,
  },
  {
    slug: "trava-beneficios",
    titulo: "Com déficit nas contas, o Congresso ainda pode dar benefício de imposto?",
    resposta: RESPOSTA_TRAVA,
    resumo: RESUMO_TRAVA,
    data: "2026-12-16",
    temas: ["Regra fiscal", "Impostos"],
    fontes: "Lei Complementar 200, Banco Central, Ministério do Planejamento, consultorias de orçamento, Câmara e Senado",
    github: `${REPO}/trava-beneficios`,
  },
  {
    slug: "pec-ajuste-fiscal",
    titulo: "Pacote fiscal aprovado: o que entrou, o que saiu e quem fica com o dinheiro?",
    resposta: RESPOSTA_PEC,
    resumo: RESUMO_PEC,
    data: "2026-12-11",
    temas: ["Regra fiscal", "Emendas", "Campanhas", "BPC"],
    fontes: "Emenda Constitucional 143, Lei 15.588, Câmara, projeto de orçamento de 2027, Tesouro Nacional, Previdência, Banco Central, TSE",
    github: `${REPO}/pec-ajuste-fiscal`,
  },
  {
    slug: "juro-inflacao",
    titulo: "O juro alto segura a inflação?",
    resposta: RESPOSTA_JURO,
    resumo: RESUMO_JURO,
    data: "2026-12-05",
    temas: ["Juros", "Inflação", "Banco Central"],
    fontes: "Banco Central (SGS, Focus e Copom), BIS",
    github: `${REPO}/juro-inflacao`,
  },
  {
    slug: "folha-ministerios",
    titulo: "De cada R$ 100 da folha de cada ministério, quanto vai para quem já saiu do serviço?",
    resposta: RESPOSTA_FOLHA,
    resumo: RESUMO_FOLHA,
    data: "2026-12-02",
    temas: ["Servidores", "Previdência"],
    fontes: "Portal da Transparência, Tesouro Nacional (SICONFI)",
    github: `${REPO}/folha-ministerios`,
  },
  {
    slug: "emendas-saude",
    titulo: "O dinheiro das emendas de saúde constrói posto novo ou mantém o que já existe?",
    resposta: `Mantém o que já existe: R$ ${Math.round(es.painel.custeio_ultimo * 100)} de cada R$ 100, em ${es.painel.ultimo_ano}. Em ${es.painel.primeiro_ano} eram R$ ${Math.round(es.painel.custeio_primeiro * 100)}.`,
    resumo: `Olhamos, uma a uma, as emendas de saúde pagas de ${es.painel.primeiro_ano} a ${es.painel.ultimo_ano}: R$ ${Math.round(es.painel.total_bi)} bilhões para ${es.painel.cidades.toLocaleString("pt-BR")} cidades. Quem recebeu, para quê e quanto pesa na saúde de cada prefeitura.`,
    data: "2026-11-30",
    temas: ["Emendas parlamentares", "Saúde"],
    fontes: "Fundo Nacional de Saúde, Tesouro Nacional (SICONFI), IBGE",
    github: `${REPO}/emendas-saude`,
  },
  {
    slug: "os-saude",
    titulo: "Quanto da saúde das prefeituras vai para OS e Santas Casas?",
    resposta: `R$ ${Math.round(os.painel.privado * 100)} de cada R$ 100. Quase tudo em São Paulo, no Rio e nas cidades grandes: na maioria das cidades, quase nada.`,
    resumo: `Somamos, cidade por cidade, o que ${os.painel.cidades.toLocaleString("pt-BR")} prefeituras passaram em ${os.painel.ano} a organizações sociais, Santas Casas e outras entidades privadas, e quem recebeu.`,
    data: "2026-11-29",
    temas: ["Saúde", "Prefeituras"],
    fontes: "Tesouro Nacional (SICONFI), tribunais de contas, CNES, IBGE",
    github: `${REPO}/os-saude`,
  },
  {
    slug: "emendas-votos",
    titulo: "Emenda parlamentar: para todas as cidades ou só para as que deram voto?",
    resposta: "Para as que deram mais voto. A cidade onde o deputado não teve voto quase nunca vê emenda dele.",
    resumo: `Cruzamos R$ ${Math.round(resultados.painel.emendas_bi)} bilhões em emendas pagas de 2023 a 2026 com os votos de ${resultados.painel.deputados} deputados em cada cidade. O tamanho da cidade quase não conta.`,
    data: "2026-11-25",
    temas: ["Emendas parlamentares", "Eleições"],
    fontes: "Portal da Transparência, FNS, TSE, IBGE",
    github: `${REPO}/emendas-votos`,
  },
];

const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
/** "2026-11-25" → "25 de novembro de 2026". */
export function dataPorExtenso(iso: string): string {
  const [a, m, d] = iso.split("-").map(Number);
  return `${d} de ${MESES[m - 1]} de ${a}`;
}

// ---------------------------------------------------------------- formato

/** Um coeficiente de elasticidade → quanto recebe a cidade com o dobro (de votos, de moradores), se a outra recebe R$ 100. */
const comODobro = (coef: number) => Math.round(100 * 2 ** coef);
/** Uma diferença em fração (0,65 = +65%) → reais para cada R$ 100. */
const para100 = (fracao: number) => Math.round(100 * (1 + fracao));
/** 0,047 → "5%". */
export const porcento = (fracao: number) => `${Math.round(fracao * 100)}%`;
/** 6.5 → "6,5". */
export const decimal = (v: number, casas = 1) => v.toFixed(casas).replace(".", ",");
/** 30,77 → "31"; 4,83 → "4,8"; 0,19 → "0,2". */
export const vezes = (v: number) => (v >= 10 ? String(Math.round(v)) : v === 1 ? "1" : decimal(v));

// ---------------------------------------------------------------- emendas × votos

const r = resultados;
const dono = r.dono_do_municipio;
const anosPagamento = Object.keys(r.robustez.veteranos_por_ano_de_pagamento) as (keyof typeof r.robustez.veteranos_por_ano_de_pagamento)[];
const pref = r.prefeitos_2024;
const situacoes = [
  { chave: "prefeito_do_partido", nome: "O prefeito eleito é do partido do deputado" },
  { chave: "partido_na_coligacao", nome: "O partido do deputado apoiou o prefeito eleito" },
  { chave: "partido_disputou_e_perdeu", nome: "O partido do deputado disputou e perdeu" },
] as const;

export const EMENDAS_VOTOS = {
  bilhoes: Math.round(r.painel.emendas_bi),
  deputados: r.painel.deputados,
  /** Se uma cidade recebe R$ 100: a que deu o dobro de votos, e a que tem o dobro de moradores. */
  dobroDeVotos: comODobro(r.elasticidades.votos_e_populacao.votos.coef),
  dobroDeMoradores: comODobro(r.elasticidades.votos_e_populacao.populacao.coef),
  chanceSemVoto: dono[0].chance_receber,
  chanceMaisDaMetade: dono[dono.length - 1].chance_receber,
  vezesDono: Math.round(dono[dono.length - 1].multiplicador),
  /** O "dono" da cidade: uma linha por faixa da fatia dos votos da cidade que foi do deputado. */
  dono: dono.map((f, i) => ({
    faixa: f.fatia_local === "zero voto" ? "nenhum voto" : f.fatia_local,
    vezes: f.multiplicador,
    chance: f.chance_receber,
    semVoto: i === 0,
  })),
  /** Por ano de pagamento, entre os veteranos: quanto recebe a cidade com o dobro de votos, para cada R$ 100. */
  porAno: anosPagamento.map((ano) => ({ ano, reais: comODobro(r.robustez.veteranos_por_ano_de_pagamento[ano].votos.coef) })),
  /** Prefeitos de 2024: para cada R$ 100 na cidade onde o partido ficou de fora, antes e depois da posse. */
  prefeitos: situacoes.map((s) => ({
    nome: s.nome,
    antes: para100(pref.destino_da_emenda_2023_24[s.chave].em_porcentagem),
    depois: para100(pref.destino_da_emenda_2025_26[s.chave].em_porcentagem),
  })),
  ganharAPrefeitura: pref.ganhar_a_prefeitura_depois_x_antes.em_porcentagem,
  /** Votos de 2026. */
  votos: {
    deputados: r.votos_2026.deputados,
    comEmenda: r.votos_2026.associacao.recebeu_em_porcentagem,
    porAno: Object.entries(r.votos_2026.associacao_por_ano_de_pagamento).map(([ano, v]) => ({ ano, diferenca: v.em_porcentagem })),
    cresceuComEmenda: r.votos_2026.variacao_com_emenda,
    cresceuSemEmenda: r.votos_2026.variacao_sem_emenda,
  },
  /** As três tentativas de tirar o aliado da conta: a diferença sem e com o controle. */
  aliado: [
    {
      nome: "a base antiga do deputado: os votos dele em 2018",
      de: r.votos_2018.votos_2026_sem_controlar_2018.recebeu.em_porcentagem,
      para: r.votos_2018.votos_2026_controlando_2018.recebeu.em_porcentagem,
    },
    {
      nome: "o prefeito do partido dele, eleito em 2024",
      de: pref.votos_2026.so_emenda.recebeu.em_porcentagem,
      para: pref.votos_2026.emenda_e_prefeito.recebeu.em_porcentagem,
    },
    {
      nome: "o grupo local: o deputado estadual que faz campanha junto com ele*",
      de: r.dobradinhas.votos_2026.so_emenda.recebeu.em_porcentagem,
      para: r.dobradinhas.votos_2026.controlando_parceiros_em_2022_e_2026.recebeu.em_porcentagem,
    },
  ],
  dobradinhas: {
    deputadosNaConta: r.dobradinhas.votos_2026.so_emenda.deputados,
    deputadosComParceiro: r.dobradinhas.deputados_com_parceiro,
    ganhoDoDeputado: r.dobradinhas.votos_2026.so_emenda.recebeu.em_porcentagem,
    ganhoDoParceiro: r.dobradinhas.votos_dos_parceiros_2026.recebeu.em_porcentagem,
  },
  estadualBi: r.painel.pagas_a_governo_estadual_bi,
};

// ---------------------------------------------------------------- OS e Santas Casas na saúde das prefeituras

const SIGLAS_OS = /^(SPDM|ABC|CEJAM|INTS|IABAS|IBGH|ISG|SSA|APAE|SUS|SP|BH|II|III|IV|S\/A|SA|SECONCI)$/;
const PEQUENAS = new Set(["de", "da", "do", "das", "dos", "e", "para", "em", "o", "a", "os", "as", "no", "na"]);
/** "SPDM - ASSOCIAÇÃO PAULISTA PARA O DESENVOLVIMENTO" → "SPDM - Associação Paulista para o Desenvolvimento". */
export function nomeProprio(s: string): string {
  // "DESAO BERNARDO": erro de digitação na fonte.
  return s.replace(/\bDESAO\b/g, "DE SAO").toLowerCase().split(/\s+/).map((p, i) => {
    if (SIGLAS_OS.test(p.toUpperCase().replace(/[.,]/g, ""))) return p.toUpperCase();
    return i > 0 && PEQUENAS.has(p) ? p : p.charAt(0).toUpperCase() + p.slice(1);
  }).join(" ");
}

const NOMES_UF: Record<string, string> = {
  AC: "Acre", AL: "Alagoas", AM: "Amazonas", AP: "Amapá", BA: "Bahia", CE: "Ceará", ES: "Espírito Santo", GO: "Goiás",
  MA: "Maranhão", MG: "Minas Gerais", MS: "Mato Grosso do Sul", MT: "Mato Grosso", PA: "Pará", PB: "Paraíba",
  PE: "Pernambuco", PI: "Piauí", PR: "Paraná", RJ: "Rio de Janeiro", RN: "Rio Grande do Norte", RO: "Rondônia",
  RR: "Roraima", RS: "Rio Grande do Sul", SC: "Santa Catarina", SE: "Sergipe", SP: "São Paulo", TO: "Tocantins",
};

/** 0,1932 → 19 (reais de cada R$ 100). */
const de100 = (f: number) => Math.round(f * 100);
const p = os.painel;
type AnoSerie = { ano: number; privado: number | null; servicos_contratados?: number | null; mais_da_metade: number };
// Enquanto a série não foi baixada, "privado" vem null em todos os anos e a página esconde a parte.
const serieOk = (os.serie.anos as AnoSerie[]).filter((a): a is AnoSerie & { privado: number; servicos_contratados: number } =>
  a.privado !== null && a.servicos_contratados != null);
type Exemplo = { nome: string; uf: string; servicos_2019: number; privado_2019: number; servicos_ultimo: number; privado_ultimo: number };
const exemplo = (os.serie as { exemplo_troca_de_conta?: Exemplo | null }).exemplo_troca_de_conta ?? null;

export const OS_SAUDE = {
  ano: p.ano,
  cidades: p.cidades,
  saudeBi: Math.round(p.saude_bi),
  privadoBi: Math.round(p.privado_bi),
  osBi: Math.round(p.os_bi),
  entidadesBi: Math.round(p.entidades_bi),
  de100: de100(p.privado),
  servidores100: de100(p.servidores_bi / p.saude_bi),
  nenhum: p.nenhum,
  maisDaMetade: p.mais_da_metade,
  maisDeUmQuarto: p.mais_de_um_quarto,
  porPorte: os.por_porte.map((f) => ({ faixa: f.faixa, cidades: f.cidades, de100: de100(f.parte_do_dinheiro), maisDaMetade: f.mais_da_metade })),
  porUf: os.por_uf.map((u) => ({ uf: u.uf, nome: NOMES_UF[u.uf] ?? u.uf, de100: de100(u.privado), bi: u.privado_bi })),
  cidadesMaisDaMetade: os.mais_da_metade.map((x) => ({ nome: x.nome, uf: x.uf, pop: x.pop, de100: de100(x.privado), mi: Math.round((x.os + x.entidades + x.empresas) / 1e6) })),
  /** A série 2019–2025 não mede crescimento: mostra o "privado" subindo e o "serviço contratado" caindo (troca de conta). */
  serie: serieOk.length === os.serie.anos.length && exemplo
    ? {
        cidades: os.serie.cidades,
        anos: serieOk.map((a) => ({ ano: a.ano, privado: de100(a.privado), servicos: de100(a.servicos_contratados) })),
        exemplo: { nome: exemplo.nome, uf: exemplo.uf, servicos2019Mi: Math.round(exemplo.servicos_2019 / 1e6), privadoUltimoMi: Math.round(exemplo.privado_ultimo / 1e6),
                   privado2019Mi: Math.round(exemplo.privado_2019 / 1e6), servicosUltimoMi: Math.round(exemplo.servicos_ultimo / 1e6) },
      }
    : null,
  quem: {
    ufs: os.quem_recebe.ufs.length,
    cidades: os.quem_recebe.cidades,
    entidades: os.quem_recebe.entidades.slice(0, 12).map((e) => ({
      nome: nomeProprio(e.nome), os: e.tipo === "os", cidades: e.cidades, bi: e.pago / 1e9,
      onde: e.onde.slice(0, 3).join(", ") + (e.cidades > 3 ? " e outras" : ""),
    })),
    /** Entidades que recebem de 5 prefeituras ou mais (só aparece depois de rodar a versão que grava em_varias). */
    emVarias: ((os.quem_recebe as { em_varias?: { nome: string; cidades: number; ufs: string[]; pago: number; onde: string[] }[] }).em_varias ?? [])
      // Na página, as Santas Casas e hospitais que viraram gestores; as OS grandes já estão na tabela.
      .filter((e) => /santa casa|benefic|hospital/i.test(e.nome))
      .slice(0, 6).map((e) => ({ nome: nomeProprio(e.nome), cidades: e.cidades, ufs: e.ufs.length, bi: e.pago / 1e9, onde: e.onde })),
  },
};

// ---------------------------------------------------------------- emendas de saúde: para quê e quanto pesam

const ep = es.painel;
const peso = es.peso;
const corte = (k: number) => peso.cortes.find((c) => c.corte === k)?.cidades ?? 0;
/** 0,0822 → 8; 0,0351 → 3,5 (reais para cada R$ 100, com meia casa abaixo de 5). */
const reais100 = (f: number) => (f * 100 < 5 ? Math.round(f * 200) / 2 : Math.round(f * 100));
const ultimoAno = es.para_que[es.para_que.length - 1];
const primeiroAno = es.para_que[0];

export const EMENDAS_SAUDE = {
  primeiroAno: ep.primeiro_ano,
  ultimoAno: ep.ultimo_ano,
  totalBi: Math.round(ep.total_bi),
  cidades: ep.cidades,
  vezes: Math.round(ep.total_ultimo_bi / ep.total_primeiro_bi),
  custeioPrimeiro: de100(ep.custeio_primeiro),
  custeioUltimo: de100(ep.custeio_ultimo),
  obraPrimeiro: de100(ep.obra_primeiro),
  /** Em 2024 a obra é menos de R$ 1: fica com centavos. */
  obraUltimo: Math.round(ep.obra_ultimo * 1000) / 10,
  municipal: de100(ep.municipal),
  estadual: de100(ep.estadual),
  /** Em reais, não em parte: o que foi para cada coisa no primeiro e no último ano (R$ bilhões). */
  emReais: {
    totalPrimeiro: ep.total_primeiro_bi, totalUltimo: ep.total_ultimo_bi,
    custeioPrimeiro: primeiroAno.total_bi * primeiroAno.custeio, custeioUltimo: ultimoAno.total_bi * ultimoAno.custeio,
    equipamentoPrimeiro: primeiroAno.total_bi * primeiroAno.equipamento, equipamentoUltimo: ultimoAno.total_bi * ultimoAno.equipamento,
    obraPrimeiroMi: Math.round(primeiroAno.total_bi * primeiroAno.obra * 100) * 10, obraUltimoMi: Math.round(ultimoAno.total_bi * ultimoAno.obra * 100) * 10,
  },
  comissaoBi: ultimoAno.comissao_bi,
  anos: es.para_que.map((a) => ({
    ano: a.ano, totalBi: a.total_bi, custeio: de100(a.custeio), equipamento: de100(a.equipamento),
    resto: 100 - de100(a.custeio) - de100(a.equipamento),
  })),
  peso: {
    ano: peso.ano, cidades: peso.cidades, mediana: reais100(peso.mediana),
    dezOuMais: corte(0.1), vinteOuMais: corte(0.2), maisDaMetade: corte(0.5),
    porPorte: peso.por_porte.map((f) => ({ faixa: f.faixa.replace(/ (habitantes|moradores)$/, ""), cidades: f.cidades, porMorador: f.por_morador })),
    porUf: peso.por_uf.map((u) => ({ uf: u.uf, nome: NOMES_UF[u.uf] ?? u.uf, de100: reais100(u.mediana) })),
    corteHabitantes: peso.corte_habitantes,
    ondeMaisPesa: peso.onde_mais_pesa.slice(0, 10).map((c) => ({
      ibge: c.ibge, nome: c.nome, uf: c.uf, pop: c.pop, de100: de100(c.fatia), porMorador: Math.round(c.por_morador),
    })),
  },  /** Para cada R$ 100 a mais de emenda, quanto a mais a prefeitura gastou com saúde (cidades do mesmo estado e porte). */
  soma: {
    antes: `${es.soma_ou_substitui.antes[0]} a ${es.soma_ou_substitui.antes.at(-1)}`,
    depois: `${es.soma_ou_substitui.depois[0]} a ${es.soma_ou_substitui.depois.at(-1)}`,
    cidades: es.soma_ou_substitui.cidades,
    de100: Math.round(es.soma_ou_substitui.mesmo_estado_e_porte.coef * 100),
    de100Porte: Math.round(es.soma_ou_substitui.mesmo_porte.coef * 100),
    saudeAntes: es.soma_ou_substitui.saude_por_morador_antes,
    saudeDepois: es.soma_ou_substitui.saude_por_morador_depois,
    quintos: es.soma_ou_substitui.quintos.map((q) => ({ emenda: q.emenda_a_mais, saude: q.saude_a_mais, cidades: q.cidades })),
  },
  /** O dinheiro federal do SUS às prefeituras: quanto veio por emenda, e se o repasse normal encolheu onde a emenda cresceu. */
  repasse: {
    serie: es.repasse_regular.serie.map((x) => ({ ano: x.ano, susBi: x.sus_bi, emendaBi: x.emenda_bi, de100: Math.round(x.parte_emenda * 100) })),
    antes: `${es.repasse_regular.antes[0]} e ${es.repasse_regular.antes.at(-1)}`,
    depois: `${es.repasse_regular.depois[0]} a ${es.repasse_regular.depois.at(-1)}`,
    cidades: es.repasse_regular.cidades,
    /** "2016–17" e "2022–24". */
    periodo0: `${es.repasse_regular.antes[0]}–${String(es.repasse_regular.antes.at(-1)).slice(2)}`,
    periodo1: `${es.repasse_regular.depois[0]}–${String(es.repasse_regular.depois.at(-1)).slice(2)}`,
    /** Para cada R$ 100 a mais de emenda: quanto mudou o repasse normal e o dinheiro federal da saúde (mesmo estado e porte). */
    regular100: Math.round(es.repasse_regular.regular.mesmo_estado_e_porte.coef * 100),
    total100: Math.round(es.repasse_regular.total_sus.mesmo_estado_e_porte.coef * 100),
    quintos: es.repasse_regular.quintos.map((q) => ({ emenda: q.emenda_a_mais, regular: q.regular_a_mais, total: q.sus_a_mais, cidades: q.cidades })),
  },
  /** Três indicadores: a melhora nos grupos pela emenda, e a mesma comparação entre cidades que partiam do mesmo nível. */
  indicadores: (["internacoes_evitaveis", "pre_natal_7_consultas", "pre_natal_1o_trimestre", "mortalidade_infantil"] as const)
    .filter((chave) => chave in es.indicadores).map((chave) => {
    const ind = (es.indicadores as Record<string, (typeof es.indicadores)["mortalidade_infantil"]>)[chave];
    const mp = ind.mesmo_ponto_de_partida;
    const q = ind.quintos;
    const pre = ind.antes_da_pandemia.quintos;
    return {
      chave,
      nome: { pre_natal_7_consultas: "Grávidas com 7 consultas de pré-natal ou mais", pre_natal_1o_trimestre: "Pré-natal começado nos 3 primeiros meses",
              mortalidade_infantil: "Bebês que morreram antes de 1 ano", internacoes_evitaveis: "Internações que o posto de saúde evitaria" }[chave],
      /** O número como pergunta, como na tabela da página. */
      pergunta: { pre_natal_7_consultas: "De cada 100 grávidas, quantas fizeram 7 consultas de pré-natal ou mais?",
                  pre_natal_1o_trimestre: "De cada 100 grávidas, quantas começaram o pré-natal nos 3 primeiros meses?",
                  mortalidade_infantil: "De cada mil bebês, quantos morreram antes de 1 ano?",
                  internacoes_evitaveis: "De cada mil moradores, quantos foram internados por um problema que o posto de saúde poderia ter cuidado?" }[chave],
      casas: chave === "mortalidade_infantil" || chave === "internacoes_evitaveis" ? 1 : 0,
      unidade: chave === "mortalidade_infantil" ? "a cada mil nascidos" : chave === "internacoes_evitaveis" ? "a cada mil moradores" : "de cada 100 grávidas",
      melhor: ind.melhor,
      cru: { menos: { antes: q[0].antes, depois: q[0].depois }, mais: { antes: q[q.length - 1].antes, depois: q[q.length - 1].depois } },
      mesmo: { menos: mp.menos, mais: mp.mais, emendaMenos: mp.menos.emenda_por_morador, emendaMais: mp.mais.emenda_por_morador },
      antesDaPandemia: { menos: pre[0].diferenca, mais: pre[pre.length - 1].diferenca },
    };
  }),
  periodos: { antes: `${es.indicadores.mortalidade_infantil.antes[0]} a ${es.indicadores.mortalidade_infantil.antes.at(-1)}`,
              depois: `${es.indicadores.mortalidade_infantil.depois[0]} a ${es.indicadores.mortalidade_infantil.depois.at(-1)}` },
};
