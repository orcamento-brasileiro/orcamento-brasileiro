/**
 * Os números de uma cidade ao lado das parecidas, e os assuntos curtos (a lei, os eleitos, os fornecedores, a União).
 * lib/cidade-historia.ts junta isto com as contas e monta a página principal (components/cidade/PaginaCidade.astro).
 * O resto (listas, séries, método) fica em /cidades/{uf}/{cidade}/detalhes/.
 *
 * Todo assunto sem dado vem null e não aparece. Não importar no navegador: lê os indicadores das 5.570 cidades.
 */
import { type Cidade } from "./cidades";
import { inssDe } from "./contas";
import { moedaCurta, moedaExtenso, nomeDoCadastro } from "./formato";
import { gastoFederalEm } from "./gasto-federal";
import { homicidiosDe, idebDe, mortalidadeDe, saneamentoDe } from "./indicadores";
import { gestaoDe, docGestao } from "./indice-gestao";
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
export interface Ligacao { href: string; texto: string }
/** Um assunto da página. `resposta` e `notas` são HTML. */
export interface Assunto {
  id: string;
  pergunta: string;
  resposta: string;
  itens?: Item[];
  notas?: string[];
  link?: Ligacao;
}
export interface CidadeSimples {
  imposto: ImpostoVolta | null;
  /** Escola, saúde, segurança, trabalho, rua e casa: a cidade ao lado das parecidas. */
  linhas: Linha[];
  /** a ressalva dos números de segurança */
  notaSeguro: string;
  uniao: Assunto | null;
  lei: Assunto | null;
  eleitos: Assunto | null;
  fornecedores: Assunto | null;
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
}
function ladoDe(aqui: number, par: number | null, r: Regra): Lado | null {
  if (par === null) return null;
  // O que a pessoa lê como igual é parecido, mesmo que a conta por trás diga outra coisa.
  if (r.texto(aqui) === r.texto(par)) return "i";
  const d = aqui - par, tam = Math.abs(d);
  if (r.fixa !== undefined ? tam < r.fixa : tam < 0.1 * Math.abs(par) || tam < (r.minimo ?? 0)) return "i";
  return d > 0 === r.cima ? "m" : "p";
}

/**
 * @param comparadas "43 cidades com mais de 500 mil moradores" sem o número: "cidades com mais de 500 mil moradores"
 */
export async function cidadeSimples(c: Cidade, detalhes: string): Promise<CidadeSimples> {
  const x = await indicadoresDaCidade(c);
  const [ano1, ano3] = x?.doc.janela.split("-") ?? ["", ""];
  const ver = (id: string, texto: string): Ligacao => ({ href: `${detalhes}#${id}`, texto });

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
    ibdm("distorcao_fun", pct(false), { nome: "Alunos atrasados 2 anos ou mais", sub: "de cada 100 do ensino fundamental", curto: "atraso na escola", bom: "menos alunos atrasados", ruim: "mais alunos atrasados" }),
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
  const notaSeguro = hom && hom.indeterminadas >= 5 && hom.indeterminadas >= 0.1 * hom.homicidios
    ? `Outras ${nf0.format(hom.indeterminadas)} mortes violentas ficaram sem causa definida em ${hom.ano}. O número de homicídios pode ser maior.`
    // as taxas do IBDM são puxadas para a da região nas cidades pequenas (docs/indice-desenvolvimento/metodologia.md)
    : c.pop < 50000 ? "Em cidade pequena, um ano de azar pesa muito na conta. Por isso estes números também levam em conta a região." : "";

  // ---- Tem trabalho e renda?
  const trabalho = com([
    ibdm("emprego_formal_pct", pct(true), { nome: "Empregos com carteira", sub: `para cada 100 adultos${x?.det.arranjo ? ", contando as cidades vizinhas" : ""}`, curto: "emprego com carteira", bom: "mais empregos com carteira", ruim: "menos empregos com carteira" }),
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

  // ---- O que o governo federal faz aqui?
  const [inss, federal, obras, gastoLocal] = [await inssDe(c, "mun"), await gastoFederalEm(c), await obrasNaCidade(c), c.total?.[0] ?? 0];
  const itensUniao: Item[] = [];
  if (inss) itensUniao.push({ nome: "Aposentadorias e benefícios do INSS", sub: String(inss.ano), valor: moedaCurta(inss.total) });
  if (federal) itensUniao.push(federal.total > 0
    ? { nome: "Gasto direto na cidade", sub: `${juntar(federal.orgaos.slice(0, 2).map((o) => o.nome))}${federal.orgaos.length > 2 ? ", entre outros" : ""}, ${federal.ano}`, valor: moedaCurta(federal.total) }
    : { nome: "Gasto direto na cidade", sub: "nenhum órgão federal tem endereço aqui", valor: "R$ 0" });
  if (obras) itensUniao.push({ nome: "Obras federais paradas", sub: obras.ativas > 0 ? `de ${nf0.format(obras.ativas)} não terminadas, ${mesAno(obras.dataBase)}` : `na lista do Tribunal de Contas da União, ${mesAno(obras.dataBase)}`, valor: nf0.format(obras.n) });
  const razaoInss = inss && gastoLocal > 0 ? inss.total / gastoLocal : null;
  const uniao: Assunto | null = itensUniao.length ? {
    id: "governo-federal", pergunta: "O que o governo federal faz aqui?",
    resposta: razaoInss !== null
      ? `As agências do ${forte("INSS")} daqui pagam ${razaoInss >= 1.05 ? `mais do que todo o gasto da prefeitura: ${reais(razaoInss * 100)} para cada R$ 100 que ela gasta` : `o equivalente a ${razaoInss < 0.01 ? "menos de R$ 1" : reais(razaoInss * 100)} para cada R$ 100 que a prefeitura gasta`}.`
      : "Além dos repasses à prefeitura, o governo federal gasta direto na cidade.",
    itens: itensUniao, notas: inss ? ["O morador que recebe do INSS numa agência de outra cidade conta lá."] : [], link: obras && obras.n > 0 ? ver("obras-paradas", obras.n === 1 ? "Ver a obra parada" : "Ver as obras paradas") : ver("uniao", "Ver o que a União faz aqui"),
  } : null;

  return {
    imposto: (await resumoDe(c))?.imposto ?? null, linhas: [...escola, ...saude, ...seguro, ...trabalho, ...rua], notaSeguro, uniao,
    lei: leiManda(c, ver), eleitos: quantoGanham(c, ver), fornecedores: quemRecebe(c, ver),
  };
}

type Ver = (id: string, texto: string) => Ligacao;

const BARREIRA: Record<string, string> = {
  cpf: "pede o CPF de quem consulta", login: "pede login", captcha: "pede para provar que não é robô", "anti-robo": "bloqueia programas",
  token: "pede chave de acesso", robots: "proíbe a leitura por programas",
};

function leiManda(c: Cidade, ver: Ver): Assunto | null {
  const { linha, det } = gestaoDe(c.ibge);
  const g = det?.regras;
  if (!linha || !det || !g) return null;
  const ano = docGestao!.anoContas;
  /** "R$ 25" ou, perto do limite, "R$ 24,7": arredondar ali esconderia de que lado ficou. */
  const rs = (v: number, limite: number) => `R$ ${(Math.abs(v - limite) < 1 && v !== limite ? nf1 : nf0).format(v)}`;
  const cumpriu: string[] = [], nao: string[] = [], semDado: string[] = [];
  const itens: Item[] = [];
  const minimo = (v: number | null, limite: number, area: string) => {
    if (v === null) { semDado.push(area); itens.push({ nome: `Mínimo em ${area}`, sub: `a lei manda pelo menos ${limite}% dos impostos`, valor: "Não declarou" }); return; }
    const ok = v >= limite;
    (ok ? cumpriu : nao).push(`o mínimo em ${area}`);
    itens.push({ nome: `Mínimo em ${area}`, sub: `${rs(v, limite)} de cada R$ 100 dos impostos; a lei manda pelo menos R$ ${limite}`, valor: ok ? "Cumpriu" : "Não cumpriu" });
  };
  if (g[2] !== null) {
    const ok = g[2] <= 54;
    (ok ? cumpriu : nao).push("o limite de salários");
    itens.push({ nome: "Gasto com salários", sub: `${rs(g[2], 54)} de cada R$ 100 de receita; a lei permite até R$ 54`, valor: ok ? "Cumpriu" : "Não cumpriu" });
  } else itens.push({ nome: "Gasto com salários", sub: "a lei permite até R$ 54 de cada R$ 100 de receita", valor: "Não declarou" });
  minimo(g[0], 25, "educação");
  minimo(g[1], 15, "saúde");
  if (g[4] !== "nao-entregue" && g[4] !== "inconsistente" && g[6] === 1) cumpriu.push("o prazo das contas");
  itens.push({ nome: "Entregar as contas no prazo", ...(g[4] === "nao-entregue" ? { sub: `não entregou as de ${ano}`, valor: "Não cumpriu" }
    : g[4] === "inconsistente" ? { sub: `entregou as de ${ano}, mas elas não fecham`, valor: "Em parte" }
    : g[6] === 0 ? { sub: "entregou depois de 30 de abril", valor: "Em parte" } : { sub: "até 30 de abril", valor: "Cumpriu" }) });
  const p = linha[8], barreiras = det.barreiras.map((b) => BARREIRA[b] ?? b);
  itens.push({ nome: "Portal de transparência", ...(p === null ? { sub: "ainda não conseguimos conferir quanto ganham os políticos", valor: "Sem nota" }
    : barreiras.length ? { sub: juntar(barreiras), valor: "Em parte" }
    : p >= 90 ? { sub: "mostra quanto ganham os políticos", valor: "Cumpriu" }
    : p === 0 ? { sub: "não achamos quanto ganham os políticos", valor: "Não mostra" }
    : { sub: "mostra só parte de quanto ganham os políticos", valor: "Em parte" }) });
  const partes: string[] = [];
  if (cumpriu.length) partes.push(`Cumpriu ${juntar(cumpriu)}.`);
  if (nao.length) partes.push(`${forte(`Não cumpriu ${juntar(nao)}`)}.`);
  if (g[4] === "nao-entregue") partes.push(`${forte(`Não entregou as contas de ${ano}`)} ao Tesouro.`);
  if (g[2] === null) partes.push(`${forte("Não declarou")} quanto gasta com salários.`);
  if (semDado.length) partes.push(`${forte("Não declarou")} se gastou o mínimo em ${juntar(semDado)}.`);
  if (linha[4]) partes.push(`Fica com ${linha[4]} na nota do Orçamento Brasileiro.`);
  return {
    id: "lei", pergunta: "A prefeitura cumpre o que a lei manda?", resposta: partes.join(" "), itens,
    notas: [`São os números de ${ano} que a prefeitura declarou ao Tesouro. O Tribunal de Contas pode ter feito a conta de outro jeito.`],
    link: ver("gestao", "Ver a nota da prefeitura, item por item"),
  };
}

function quantoGanham(c: Cidade, ver: Ver): Assunto | null {
  const { p, c: cam } = salariosDe(c);
  if (!p && !cam) return null;
  const prefeita = p?.pessoas?.some((x) => x[1] === "pa") ?? false;
  const cargo = prefeita ? "prefeita" : "prefeito", o = prefeita ? "a" : "o";
  const pessoa = (...rotulos: string[]) => { const n = p?.pessoas?.find((x) => rotulos.includes(x[1]))?.[0]; return n ? nomeDoCadastro(n) : null; };
  const cmpP = p && !p.liquido ? compararSalario(c, "prefeito", p.prefeito) : null;
  const cmpC = cam && !cam.liquido ? compararSalario(c, "vereador", cam.vereador) : null;
  const nas = (k: typeof cmpP) => (k ? `nas parecidas, ${reais(k.mediana)}` : null);
  const sub = (...xs: (string | null | undefined | false)[]) => xs.filter(Boolean).join("; ") || undefined;
  const itens: Item[] = [];
  if (p) {
    itens.push({ nome: maiuscula(cargo), sub: sub(pessoa("p", "pa"), nas(cmpP), p.liquido && "já com os descontos"), valor: reais(p.prefeito) });
    if (p.vice) itens.push({ nome: "Vice", sub: sub(pessoa("v"), p.liquido && "já com os descontos"), valor: reais(p.vice) });
  }
  if (cam) itens.push({ nome: cam.vereadores > 1 ? `Cada um dos ${cam.vereadores} vereadores` : "Cada vereador", sub: sub(nas(cmpC), cam.liquido && "já com os descontos"), valor: reais(cam.vereador) });
  const lado = (v: number, m: number) => (v > m * 1.05 ? "mais" : v < m * 0.95 ? "menos" : "quase o mesmo");
  const lp = p && cmpP ? lado(p.prefeito, cmpP.mediana) : null, lc = cam && cmpC ? lado(cam.vereador, cmpC.mediana) : null;
  const resposta = lp && lc
    ? lp === lc ? `${maiuscula(o)} ${cargo} e os vereadores ganham ${forte(lp)} que o comum nas cidades parecidas.`
      : `${maiuscula(o)} ${cargo} ganha ${forte(lp)} que o comum nas cidades parecidas. Os vereadores, ${forte(lc)}.`
    : lp ? `${maiuscula(o)} ${cargo} ganha ${forte(lp)} que o comum nas cidades parecidas.`
    : lc ? `Os vereadores ganham ${forte(lc)} que o comum nas cidades parecidas.`
    : p ? `${maiuscula(o)} ${cargo} ganha ${forte(reais(p.prefeito))} por mês.` : `Cada vereador ganha ${forte(reais(cam!.vereador))} por mês.`;
  const liquido = p?.liquido || cam?.liquido;
  const n = (p?.pessoas?.length ?? 0) + (cam?.pessoas?.length ?? 0);
  const falta = !p ? ` Ainda não conseguimos o salário do prefeito.` : !cam ? " Ainda não conseguimos o salário dos vereadores." : "";
  return {
    id: "eleitos", pergunta: "Quanto ganham o prefeito e os vereadores?", resposta: resposta + falta, itens,
    notas: [liquido ? "Por mês. Onde está escrito “já com os descontos”, o portal só mostra o que sobra depois deles." : "Por mês, antes dos descontos."],
    link: ver("salarios", p && cam && n > 1 ? `Ver os ${n} eleitos` : "Ver os salários, mês a mês"),
  };
}


const SIGLAS = new Set(["me", "epp", "eireli", "s/a", "s.a.", "sa", "cnpj", "sus", "ti"]);
const PEQUENAS = new Set(["de", "da", "do", "das", "dos", "e", "em", "para", "a", "o", "as", "os", "com", "no", "na", "nos", "nas"]);
/** "CONSTRUTORA BOA OBRA LTDA" → "Construtora Boa Obra Ltda" (como em gasto/PagamentosCidade.astro). */
const empresa = (s: string) => (s === s.toUpperCase() && /[A-ZÀ-Ú]{4}/.test(s)
  ? s.toLowerCase().split(" ").map((x, i) => (SIGLAS.has(x) ? x.toUpperCase() : i > 0 && PEQUENAS.has(x) ? x : maiuscula(x))).join(" ") : s);

function quemRecebe(c: Cidade, ver: Ver): Assunto | null {
  const p = pagamentosDe(c);
  if (!p || !p.credores.length || p.fornecedores <= 0) return null;
  const itens = p.credores.slice(0, 5).map((x) => ({ nome: empresa(x.nome), valor: moedaCurta(x.pago) }));
  return {
    id: "fornecedores", pergunta: "Quem mais recebe da prefeitura?",
    resposta: `${um(p.nFornecedores, "fornecedor recebeu", "fornecedores receberam")} ${moedaExtenso(p.fornecedores)} em ${p.ano}.${p.credores.length >= 5 && p.nFornecedores > 5 ? ` ${forte(`Os cinco maiores ficaram com ${deCada100(p.cinco)} de cada R$ 100.`)}` : ""}`,
    itens, link: ver("pagamentos", "Ver os maiores fornecedores"),
  };
}

