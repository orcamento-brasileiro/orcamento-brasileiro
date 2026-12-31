/**
 * Os números de uma cidade ao lado das parecidas, o imposto que saiu e voltou e o que a lei manda.
 * lib/cidade-historia.ts junta isto com as contas e monta os resumos da página (components/cidade/PaginaCidade.astro).
 * O resto (listas, séries, método) vem dos componentes de components/gasto/, em cidade/partes/Assunto.astro.
 *
 * Todo assunto sem dado vem null e não aparece. Não importar no navegador: lê os indicadores das 5.570 cidades.
 */
import { type Cidade } from "./cidades";
import { inssDe } from "./contas";
import { moedaCurta, moedaExtenso, nomeDoCadastro } from "./formato";
import { gastoFederalEm } from "./gasto-federal";
import { homicidiosDe, idebDe, mortalidadeDe, saneamentoDe } from "./indicadores";
import { gestaoDe, docGestao, semSentido } from "./indice-gestao";
import { naFronteira } from "./indice-ficha";
import { indicadoresDaCidade } from "./indice-parecidas";
import { mesAno, obrasNaCidade } from "./obras-paradas";
import { deCada100, pagamentosDe } from "./pagamentos";
import { resumoDe, type ImpostoVolta } from "./resumo-cidade";
import { comparar as compararSalario, salariosDe } from "./salario-eleitos";

/** melhor, parecido (menos de 10% de diferença) ou pior que a cidade do meio das parecidas */
export type Lado = "m" | "i" | "p";
export const NOME_LADO: Record<Lado, string> = { m: "Melhor", i: "Parecido", p: "Pior" };

/** Uma linha das tabelas "a cidade ao lado das parecidas". */
export interface Linha {
  nome: string;
  sub?: string;
  aqui: string;
  parecidas: string | null;
  lado: Lado | null;
  /** o assunto em uma ou duas palavras, para o quadro "Vai melhor em / Vai pior em" */
  curto: string;
  /** o que a cidade "tem" quando vai melhor e quando vai pior: "mais crianças na creche" */
  bom: string;
  ruim: string;
  /** o tamanho da diferença, para a frase citar primeiro as maiores */
  dif: number;
}
export interface Item { nome: string; sub?: string; valor: string; href?: string | null }
export interface CidadeSimples {
  imposto: ImpostoVolta | null;
  /** Escola, saúde, segurança, trabalho, rua e casa: a cidade ao lado das parecidas. */
  linhas: Linha[];
  /** O que a lei manda e a prefeitura fez, regra por regra. */
  lei: Item[] | null;
}

const nf = (c: number) => new Intl.NumberFormat("pt-BR", { minimumFractionDigits: c, maximumFractionDigits: c });
const nf0 = nf(0), nf1 = nf(1), nf2 = nf(2);
const forte = (t: string) => `<strong>${t}</strong>`;
const juntar = (xs: string[]) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} e ${xs.at(-1)}`);
const maiuscula = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);
const reais = (v: number) => `R$ ${nf0.format(Math.round(v))}`;
const um = (n: number, sing: string, plur: string) => `${nf0.format(n)} ${n === 1 ? sing : plur}`;

/** "60", mas "0,4" abaixo de 1: um "0" diria que não existe. */
const inteiro = (v: number) => (v > 0 && v < 0.95 ? nf1 : nf0).format(v);
/** % da área da cidade, por ano: quase sempre muito pequena. */
const daArea = (v: number) => (v === 0 ? "0" : v < 0.01 ? "< 0,01" : (v < 1 ? nf2 : v < 10 ? nf1 : nf0).format(v));

interface Regra {
  /** o número maior é o melhor? */
  cima: boolean;
  texto: (v: number) => string;
  /** diferença mínima, na unidade do número, além dos 10% */
  minimo?: number;
  /** no lugar dos 10%, uma diferença fixa (a esperança de vida, que nunca varia 10%) */
  fixa?: number;
  /** diferença mínima entre os números já arredondados: a regra da pergunta do mesmo assunto (components/cidade/partes/IndicadorDetalhe.astro) */
  pontos?: number;
}
function ladoDe(aqui: number, par: number | null, r: Regra): Lado | null {
  if (par === null) return null;
  // O que a pessoa lê como igual é parecido, mesmo que a conta por trás diga outra coisa.
  if (r.texto(aqui) === r.texto(par)) return "i";
  const d = aqui - par, tam = Math.abs(d);
  if (r.pontos && Math.abs(Math.round(aqui) - Math.round(par)) < r.pontos) return "i";
  if (r.fixa !== undefined ? tam < r.fixa : tam < 0.1 * Math.abs(par) || tam < (r.minimo ?? 0)) return "i";
  return d > 0 === r.cima ? "m" : "p";
}

/**
 * @param comparadas "43 cidades com mais de 500 mil moradores" sem o número: "cidades com mais de 500 mil moradores"
 */
export async function cidadeSimples(c: Cidade): Promise<CidadeSimples> {
  const x = await indicadoresDaCidade(c);
  const [ano1, ano3] = x?.doc.janela.split("-") ?? ["", ""];

  const linha = (aqui: number | null | undefined, par: number | null | undefined, r: Regra, t: Pick<Linha, "nome" | "sub" | "curto" | "bom" | "ruim">): Linha | null => {
    if (aqui === null || aqui === undefined) return null;
    const p = par ?? null;
    return { ...t, aqui: r.texto(aqui), parecidas: p === null ? null : r.texto(p), lado: ladoDe(aqui, p, r), dif: p === null ? 0 : Math.abs(aqui - p) / Math.max(Math.abs(p), 0.001) };
  };
  /** Uma linha com um indicador do IBDM; `inverso` mostra o que falta para 100 ("82 com as consultas", e não "18 sem"). */
  const ibdm = (id: string, r: Regra, t: Pick<Linha, "nome" | "sub" | "curto" | "bom" | "ruim">, inverso = false) => {
    const v = x?.v(id);
    const f = (n: number | null | undefined) => (n === null || n === undefined ? null : inverso ? 100 - n : n);
    return linha(f(v?.aqui), f(v?.parecidas), r, t);
  };
  const pct = (cima: boolean): Regra => ({ cima, texto: inteiro, minimo: 1 });
  const com = (ls: (Linha | null)[]) => ls.filter((l): l is Linha => l !== null);
  const media = `${ano1} a ${ano3}`;

  // ---- As crianças estão na escola, e aprendem?
  const ideb = idebDe(c);
  const etapa = (mun: "mi" | "mf", est: "ei" | "ef", anos: string) => {
    const m = ideb?.[mun], e = ideb?.[est];
    const daPrefeitura = m?.nota != null;
    const n = daPrefeitura ? m : e;
    return linha(n?.nota, daPrefeitura ? m!.mediana : null, { cima: true, texto: (v) => nf1.format(v) }, {
      nome: `Nota da escola, ${anos}`, sub: `Ideb ${ideb?.edicao}, de 0 a 10, escolas ${daPrefeitura ? "da prefeitura" : "do governo do estado"}`,
      curto: `nota do ${anos}`, bom: `nota maior do ${anos}`, ruim: `nota menor do ${anos}`,
    });
  };
  const escola = com([
    ibdm("creche_pct", pct(true), { nome: "Crianças de 0 a 3 anos na creche", sub: "de cada 100; a meta do país é 50", curto: "creche", bom: "mais crianças na creche", ruim: "menos crianças na creche" }),
    etapa("mi", "ei", "1º ao 5º ano"), etapa("mf", "ef", "6º ao 9º ano"),
    ibdm("distorcao_fun", { ...pct(false), pontos: 2 }, { nome: "Alunos atrasados 2 anos ou mais", sub: "de cada 100 do ensino fundamental", curto: "atraso na escola", bom: "menos alunos atrasados", ruim: "mais alunos atrasados" }),
    ibdm("superior_pct", pct(true), { nome: "Adultos com faculdade", sub: "de cada 100 com 25 anos ou mais", curto: "faculdade", bom: "mais adultos com faculdade", ruim: "menos adultos com faculdade" }),
  ]);

  // ---- A saúde funciona?
  // Com menos de mil nascimentos em dois anos, uma morte a mais muda muito a taxa: vale a média do IBDM, de três anos.
  const mort = mortalidadeDe(c, "mun");
  const morteTexto = { nome: "Bebês que morrem antes de 1 ano", curto: "morte de bebês", bom: "menos mortes de bebês", ruim: "mais mortes de bebês" };
  const morteRegra: Regra = { cima: false, texto: (v) => nf1.format(v) };
  const naRegiao = x?.regiao ? ", na região da cidade" : "";
  const saude = com([
    ibdm("e0", { cima: true, texto: (v) => nf1.format(v), fixa: 2 }, { nome: "Quanto se vive, em média", sub: `anos, ${media}${naRegiao}`, curto: "duração da vida", bom: "uma vida mais longa", ruim: "uma vida mais curta" }),
    mort && mort.nascidos >= 1000
      ? linha(mort.taxa, mort.mediana, morteRegra, { ...morteTexto, sub: `de cada mil nascidos, ${mort.anos.join(" e ")}` })
      : ibdm("mort_infantil_mil", morteRegra, { ...morteTexto, sub: `de cada mil nascidos, ${media}${naRegiao}` }),
    ibdm("vacinas_pct", pct(true), { nome: "Bebês com as vacinas em dia", sub: "de cada 100; a meta do país é 95", curto: "vacinas", bom: "mais bebês vacinados", ruim: "menos bebês vacinados" }),
    ibdm("prenatal_inadequado_pct", pct(true), { nome: "Grávidas com 7 consultas ou mais", sub: "de cada 100 nascimentos", curto: "pré-natal", bom: "mais grávidas com todas as consultas", ruim: "menos grávidas com todas as consultas" }, true),
    ibdm("parto_longe_pct", pct(true), { nome: "Bebês que nascem perto de casa", sub: "de cada 100, a menos de 50 km", curto: "parto perto de casa", bom: "mais bebês que nascem perto de casa", ruim: "menos bebês que nascem perto de casa" }, true),
    ibdm("icsap_pct", pct(false), { nome: "Internações que o posto poderia evitar", sub: "de cada 100 internações pelo SUS", curto: "internações que o posto poderia ter evitado", bom: "menos internações que o posto de saúde poderia ter evitado", ruim: "mais internações que o posto de saúde poderia ter evitado" }),
  ]);
  // ---- É seguro viver aqui?
  // A partir de 100 mil moradores, os homicídios do último ano; nas menores, a média de três anos do IBDM.
  const hom = homicidiosDe(c, "mun");
  const homTexto = { nome: "Homicídios", curto: "homicídios", bom: "menos homicídios", ruim: "mais homicídios" };
  const taxa: Regra = { cima: false, texto: (v) => nf1.format(v) };
  const seguro = com([
    hom ? linha(hom.taxa, hom.mediana, taxa, { ...homTexto, sub: `de cada 100 mil moradores, ${hom.ano}` })
      : ibdm("homicidio_100mil", taxa, { ...homTexto, sub: `de cada 100 mil moradores, por ano, ${media}` }),
    ibdm("transito_100mil", taxa, { nome: "Mortes no trânsito", sub: `de cada 100 mil moradores, por ano, ${media}`, curto: "mortes no trânsito", bom: "menos mortes no trânsito", ruim: "mais mortes no trânsito" }),
  ]);
  // ---- Tem trabalho e renda?
  const trabalho = com([
    ibdm("emprego_formal_pct", pct(true), { nome: "Empregos com carteira", sub: `para cada 100 adultos${!x?.det.arranjo ? "" : naFronteira(x.det.arranjo) === null ? ", contando as cidades vizinhas" : ", no lado brasileiro da fronteira"}`, curto: "emprego com carteira", bom: "mais empregos com carteira", ruim: "menos empregos com carteira" }),
    ibdm("pobreza_pct", pct(false), { nome: "Moradores que vivem com pouco", sub: "de cada 100, no Cadastro Único", curto: "moradores vivendo com pouco", bom: "menos moradores vivendo com pouco", ruim: "mais moradores vivendo com pouco" }),
    ibdm("trajeto_longo_pct", pct(false), { nome: "Levam mais de 1 hora até o trabalho", sub: "de cada 100 trabalhadores", curto: "tempo até o trabalho", bom: "menos gente que demora para chegar ao trabalho", ruim: "mais gente que demora para chegar ao trabalho" }),
  ]);
  // ---- Como são a rua, a casa e o que tem perto?
  const san = saneamentoDe(c, "mun");
  const cem = (v: number | null | undefined) => (v === null || v === undefined ? null : v * 100);
  const moradores = "de cada 100 moradores";
  const area = (d: { ambiente?: (number | null)[] | null }) => d.ambiente?.[0];
  const desm = x?.razao("desmatamento", (d) => d.ambiente?.[1], area);
  const fogo = x?.razao("queimada", (d) => d.ambiente?.[3], area);
  const rua = com([
    linha(cem(san?.agua), cem(san?.medianaAgua), pct(true), { nome: "Água da rede", sub: moradores, curto: "água da rede", bom: "mais moradores com água da rede", ruim: "menos moradores com água da rede" }),
    linha(cem(san?.esgoto), cem(san?.medianaEsgoto), pct(true), { nome: "Esgoto ligado à rede", sub: moradores, curto: "esgoto", bom: "mais moradores com esgoto", ruim: "menos moradores com esgoto" }),
    ibdm("pavimento_pct", pct(true), { nome: "Rua asfaltada ou pavimentada", sub: moradores, curto: "asfalto", bom: "mais ruas pavimentadas", ruim: "menos ruas pavimentadas" }),
    ibdm("calcada_pct", pct(true), { nome: "Calçada na rua", sub: moradores, curto: "calçada", bom: "mais calçadas", ruim: "menos calçadas" }),
    ibdm("bueiro_pct", pct(true), { nome: "Bueiro na rua", sub: moradores, curto: "bueiro", bom: "mais ruas com bueiro", ruim: "menos ruas com bueiro" }),
    ibdm("arvore_pct", pct(true), { nome: "Árvore na quadra", sub: moradores, curto: "árvore na rua", bom: "mais árvores nas ruas", ruim: "menos árvores nas ruas" }),
    ibdm("aperto_pct", pct(false), { nome: "Casas apertadas", sub: "de cada 100, com mais de 3 pessoas por quarto", curto: "casas apertadas", bom: "menos casas apertadas", ruim: "mais casas apertadas" }),
    ibdm("banda_larga_pct", pct(true), { nome: "Acessos de internet fixa", sub: "para cada 100 casas", curto: "internet", bom: "mais internet nas casas", ruim: "menos internet nas casas" }),
    ibdm("cultura_alcance", { cima: true, texto: inteiro, minimo: 1 }, { nome: "Lugares de cultura por perto", sub: "de 5: biblioteca, museu, teatro, centro cultural e cinema", curto: "lugares de cultura", bom: "mais lugares de cultura por perto", ruim: "menos lugares de cultura por perto" }),
    linha(desm?.aqui, desm?.parecidas, { cima: false, texto: daArea, minimo: 0.01 }, { nome: "Vegetação nativa perdida", sub: "% da área da cidade, por ano", curto: "vegetação perdida", bom: "menos vegetação perdida", ruim: "mais vegetação perdida" }),
    linha(fogo?.aqui, fogo?.parecidas, { cima: false, texto: daArea, minimo: 0.05 }, { nome: "Área queimada", sub: "% da área da cidade, por ano", curto: "área queimada", bom: "menos área queimada", ruim: "mais área queimada" }),
  ]);

  return { imposto: (await resumoDe(c))?.imposto ?? null, linhas: [...escola, ...saude, ...seguro, ...trabalho, ...rua], lei: leiManda(c) };
}

const BARREIRA: Record<string, string> = {
  cpf: "pede o CPF de quem consulta", login: "pede login", captcha: "pede para provar que não é robô", "anti-robo": "bloqueia programas",
  token: "pede chave de acesso", robots: "proíbe a leitura por programas",
};

/** O que a lei manda e a prefeitura fez, regra por regra; null sem nota. */
function leiManda(c: Cidade): Item[] | null {
  const { linha, det } = gestaoDe(c.ibge);
  const g = det?.regras;
  if (!linha || !det || !g) return null;
  const ano = docGestao!.anoContas;
  /** "R$ 25" ou, perto do limite, "R$ 24,7": arredondar ali esconderia de que lado ficou. */
  const rs = (v: number, limite: number) => `R$ ${(Math.abs(v - limite) < 1 && v !== limite ? nf1 : nf0).format(v)}`;
  const itens: Item[] = [];
  const minimo = (v: number | null, limite: number, area: string) => {
    if (v === null) { itens.push({ nome: `Mínimo em ${area}`, sub: `a lei manda pelo menos ${limite}% dos impostos`, valor: "Não declarou" }); return; }
    if (semSentido(v)) { itens.push({ nome: `Mínimo em ${area}`, sub: "o número que ela declarou não faz sentido", valor: "Sem resposta" }); return; }
    const ok = v >= limite;
    itens.push({ nome: `Mínimo em ${area}`, sub: `${rs(v, limite)} de cada R$ 100 dos impostos; a lei manda pelo menos R$ ${limite}`, valor: ok ? "Cumpriu" : "Não cumpriu" });
  };
  if (g[2] !== null) {
    const ok = g[2] <= 54;
    itens.push({ nome: "Gasto com salários", sub: `${rs(g[2], 54)} de cada R$ 100 de receita; a lei permite até R$ 54`, valor: ok ? "Cumpriu" : "Não cumpriu" });
  } else itens.push({ nome: "Gasto com salários", sub: "a lei permite até R$ 54 de cada R$ 100 de receita", valor: "Não declarou" });
  minimo(g[0], 25, "educação");
  minimo(g[1], 15, "saúde");
  itens.push({ nome: "Entregar as contas no prazo", ...(g[4] === "nao-entregue" ? { sub: `não entregou as de ${ano}`, valor: "Não cumpriu" }
    : g[4] === "inconsistente" ? { sub: `entregou as de ${ano}, mas elas não fecham`, valor: "Em parte" }
    : g[6] === 0 ? { sub: "entregou depois de 30 de abril", valor: "Em parte" } : { sub: "até 30 de abril", valor: "Cumpriu" }) });
  const p = linha[8], barreiras = det.barreiras.map((b) => BARREIRA[b] ?? b);
  itens.push({ nome: "Portal de transparência", ...(p === null ? { sub: "ainda não conseguimos conferir quanto ganham os políticos", valor: "Sem nota" }
    : barreiras.length ? { sub: juntar(barreiras), valor: "Em parte" }
    : p >= 90 ? { sub: "mostra quanto ganham os políticos", valor: "Cumpriu" }
    : p === 0 ? { sub: "não achamos quanto ganham os políticos", valor: "Não mostra" }
    : { sub: "mostra só parte de quanto ganham os políticos", valor: "Em parte" }) });
  return itens;
}
