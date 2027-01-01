/**
 * As emendas dos deputados estaduais (pipeline/…/emendas_estaduais.py): o que cada um indicou no orçamento do estado,
 * para qual cidade e quanto o governo do estado pagou. Cada estado publica de um jeito; onde ainda não dá para ler, a
 * página diz que ainda não temos.
 */
import { anoFechadoEm } from "./ano-fechado";
import { deUf, docCidades, docEstados, NOMES_UF, type Cidade } from "./cidades";
import { caminhoPolitico, docPoliticos } from "./politicos";
import type { PontoSerie } from "./indicadores";

export interface ItemEstadual {
  /** O valor que a página mostra: o pago, onde o estado publica, ou o indicado. */
  v: number;
  i: number;
  /** O pago, ou null onde o estado (ou o ano) não publica. */
  p: number | null;
  n: number;
  pix?: number;
  /** [prefeitura, entidades, estado e outros]; ausente onde o estado não diz quem recebe. */
  g?: [number, number, number];
  areas: [string, number][];
}
export interface ItemCidade extends ItemEstadual {
  /** [nome como o estado escreve, valor, chave do eleito no TSE]; "coletiva" junta blocos, bancadas e emendas em grupo. */
  aut: [string, number, string | null][];
  nAut: number;
}
export interface ItemDeputado extends ItemEstadual {
  /** O que foi para o estado inteiro, sem uma cidade. */
  est: number;
  cid: [number, number][];
  nc: number;
}
export interface ItemUf extends ItemEstadual {
  /** O que foi para o estado inteiro ou sem dizer a cidade. */
  semCidade: number;
  /** Os deputados que mais mandaram (sem as emendas em grupo). */
  aut?: [string, number, string | null][];
  nAut?: number;
  /** O que veio de emendas em grupo: blocos, bancadas e comissões. */
  col?: number;
}
export interface EstadoEmendas {
  nome: string;
  fonte: string;
  url: string;
  anos: number[];
  pago: boolean;
  pix: boolean;
  nota: string | null;
}
interface DocEmendasEstaduais {
  gerado: string;
  anos: number[];
  estados: Record<string, EstadoEmendas>;
  mun: Record<string, Record<string, ItemCidade>>;
  uf: Record<string, Record<string, ItemUf>>;
  deputados: Record<string, Record<string, ItemDeputado>>;
}

const arquivos = import.meta.glob<DocEmendasEstaduais>("../../public/data/indicadores/emendas-estaduais.json", { eager: true, import: "default" });
export const docEmendasEstaduais: DocEmendasEstaduais | null = Object.values(arquivos)[0] ?? null;

/** O ano ainda estava em andamento quando as emendas dos estados foram lidas? */
const fechado = anoFechadoEm(docEmendasEstaduais?.gerado ?? new Date().toISOString());
export const emendasEmAberto = (ano: string | number) => Number(ano) > fechado;

/** A página de /politicos de um eleito, pela chave do TSE. */
const porChave = new Map((docPoliticos?.politicos ?? []).map((p) => [p.chave, p]));
export function politicoDaChave(chave: string | null): { nome: string; href: string } | null {
  const p = chave ? porChave.get(chave) : undefined;
  return p ? { nome: p.nome, href: caminhoPolitico(p) } : null;
}

/** "ZÉ GUILHERME" → "Zé Guilherme"; nomes em caixa mista ficam como estão. */
export function nomeLegivel(s: string): string {
  if (s !== s.toUpperCase()) return s;
  const pequenas = new Set(["de", "da", "do", "das", "dos", "e"]);
  return s.toLowerCase().split(/\s+/).map((w, i) => (i && pequenas.has(w) ? w : w.charAt(0).toUpperCase() + w.slice(1))).join(" ");
}

function mediana(v: number[]): number | null {
  if (!v.length) return null;
  const s = [...v].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

export interface EmendasEstaduaisCidade {
  uf: string;
  estado: EstadoEmendas;
  ano: number;
  /** O ano mostrado é o corrente, ainda em andamento (o estado não publica os anos fechados). */
  andamento: boolean;
  item: ItemCidade;
  /** O valor mostrado é o pago (e não só o indicado). */
  pago: boolean;
  porHab: number;
  /** Mediana por morador das cidades do mesmo estado que receberam alguma emenda no ano. */
  mediana: number | null;
  autores: { nome: string; href: string | null; valor: number; coletiva: boolean }[];
  serie: PontoSerie[];
}

/**
 * As emendas estaduais que chegaram à cidade no último ano fechado. null quando o estado ainda não está na conta
 * (a página mostra só uma linha) ou quando a cidade não recebeu nada.
 */
export function emendasEstaduaisDe(c: Cidade): EmendasEstaduaisCidade | null {
  const d = docEmendasEstaduais;
  const estado = d?.estados[c.uf];
  if (!d || !estado || !c.pop) return null;
  const porAno = d.mun[String(c.ibge)];
  // O último ano fechado; nos estados que só publicam o ano corrente (PE, AL e MA só têm 2026), o ano em andamento.
  const ano = anoDaConta(estado);
  const item = ano ? porAno?.[String(ano)] : undefined;
  if (!ano || !item || item.v <= 0) return null;
  // Comparação: as cidades do mesmo estado e da mesma faixa de população (cada estado tem regras e cotas próprias),
  // contando as que não receberam nada. Com menos de 5 cidades na faixa, não compara.
  const parecidas = (docCidades?.cidades ?? []).filter((x) => x.uf === c.uf && x.pop && x.faixa === c.faixa);
  const valores = parecidas.map((x) => (d.mun[String(x.ibge)]?.[String(ano)]?.v ?? 0) / x.pop);
  return {
    uf: c.uf, estado, ano, andamento: emendasEmAberto(ano), item, pago: item.p !== null, porHab: item.v / c.pop,
    mediana: c.ibge === 53 || valores.length < 5 ? null : mediana(valores),
    autores: item.aut.map(([nome, valor, chave]) => {
      const p = politicoDaChave(chave);
      return { nome: nome === "coletiva" ? "Emendas em grupo" : p?.nome ?? nomeLegivel(nome), href: p?.href ?? null, valor, coletiva: nome === "coletiva" };
    }),
    // Onde o estado publica o pago, um ano sem o pago completo (SE em 2025) mostra o indicado: a barra leva a marca †.
    serie: estado.anos.map((a) => {
      const x = porAno?.[String(a)];
      return { ano: a, valor: (x?.v ?? 0) / 1e6, preliminar: emendasEmAberto(a), marca: estado.pago && !!x && x.p === null };
    }),
  };
}

/** O ano que a conta mostra: o último fechado ou, se o estado só publica o corrente, o corrente. */
export const anoDaConta = (estado: EstadoEmendas): number | undefined =>
  estado.anos.filter((a) => !emendasEmAberto(a)).at(-1) ?? estado.anos.at(-1);

/** Os estados que já estão na conta, para a frase "ainda não temos". */
export const estadosComEmendas = (): string[] => Object.keys(docEmendasEstaduais?.estados ?? {});

const lista = (xs: string[]) => (xs.length > 1 ? `${xs.slice(0, -1).join(", ")} e ${xs.at(-1)}` : xs[0] ?? "");
/** Os estados que ainda faltam, em ordem alfabética. */
export const estadosSemEmendas = (): string[] =>
  Object.keys(NOMES_UF).filter((u) => !docEmendasEstaduais?.estados[u]).sort((a, b) => NOMES_UF[a].localeCompare(NOMES_UF[b], "pt-BR"));
/** "Por enquanto a conta tem Acre, Alagoas e…" ou, quando faltam poucos, "Na conta estão todos, menos o Ceará". */
export function fraseCobertura(): string {
  const tem = estadosComEmendas().map((u) => NOMES_UF[u] ?? u).sort((a, b) => a.localeCompare(b, "pt-BR"));
  // "do Ceará" → "o Ceará", "de Goiás" → "Goiás"
  const falta = estadosSemEmendas().map((u) => deUf(u).replace(/^(de |d)/, ""));
  if (!falta.length) return "Os 26 estados e o Distrito Federal estão na conta.";
  if (falta.length <= 5) return `Na conta estão todos os estados e o Distrito Federal, menos ${lista(falta)}.`;
  return `Por enquanto a conta tem ${lista(tem)}.`;
}

export interface EmendasDoEstado {
  uf: string;
  nome: string;
  estado: EstadoEmendas;
  ano: number;
  andamento: boolean;
  item: ItemUf;
  pago: boolean;
  porHab: number;
  autores: { nome: string; href: string | null; valor: number }[];
  /** As cidades que mais receberam, e a quantas chegou alguma emenda. */
  cidades: { cidade: Cidade; valor: number }[];
  nCidades: number;
  serie: PontoSerie[];
}
const porUf = new Map((docEstados?.cidades ?? []).map((e) => [e.uf, e]));
const cidadesDaUf = (uf: string) => (docCidades?.cidades ?? []).filter((c) => c.uf === uf);

/**
 * O estado só publica os pagamentos desse ano (Goiás, de 2024 em diante): o "indicado" dos dados é o próprio pago, e a
 * página não deve dizer que foi isso que o deputado indicou.
 */
export function soPagamentos(uf: string, ano: number | string): boolean {
  const x = docEmendasEstaduais?.uf[uf]?.[String(ano)];
  return !!x && x.p !== null && x.p === x.i;
}

/** As emendas dos deputados do estado inteiro, no ano que a conta mostra. */
export function emendasDoEstado(uf: string): EmendasDoEstado | null {
  const d = docEmendasEstaduais;
  const estado = d?.estados[uf];
  const pop = porUf.get(uf)?.pop;
  const ano = estado && anoDaConta(estado);
  const item = ano ? d?.uf[uf]?.[String(ano)] : undefined;
  if (!d || !estado || !pop || !ano || !item || item.v <= 0) return null;
  const receberam = uf === "DF" ? [] : cidadesDaUf(uf)
    .map((cidade) => ({ cidade, valor: d.mun[String(cidade.ibge)]?.[String(ano)]?.v ?? 0 }))
    .filter((x) => x.valor > 0)
    .sort((a, b) => b.valor - a.valor);
  return {
    uf, nome: NOMES_UF[uf] ?? uf, estado, ano, andamento: emendasEmAberto(ano), item, pago: item.p !== null, porHab: item.v / pop,
    autores: (item.aut ?? []).map(([nome, valor, chave]) => {
      const p = politicoDaChave(chave);
      return { nome: p?.nome ?? nomeLegivel(nome), href: p?.href ?? null, valor };
    }),
    cidades: receberam.slice(0, 10), nCidades: receberam.length,
    serie: estado.anos.map((a) => {
      const x = d.uf[uf]?.[String(a)];
      return { ano: a, valor: (x?.v ?? 0) / 1e6, preliminar: emendasEmAberto(a), marca: estado.pago && !!x && x.p === null };
    }),
  };
}

/** As emendas de um deputado estadual por ano, e o estado de onde vêm. */
export function emendasDoDeputado(chave: string, uf: string): { estado: EstadoEmendas; anos: Record<string, ItemDeputado> } | null {
  const d = docEmendasEstaduais;
  const estado = d?.estados[uf];
  const anos = d?.deputados[chave];
  return estado && anos ? { estado, anos } : null;
}

/** A área como a página escreve: "encargos especiais" (SP) é o repasse direto à prefeitura, com o nome que o mapa usa. */
export const nomeAreaEstadual = (a: string) => (a === "Encargos especiais" ? "Repasse direto" : a);

/** Nome de cidade pelo código IBGE (para a lista de cidades do deputado). */
const cidadesPorIbge = new Map((docCidades?.cidades ?? []).map((x) => [x.ibge, x]));
/** Brasília (5300108) é a página do DF (53): uma emenda de MG para uma entidade em Brasília aparece assim. */
export const cidadeDoIbge = (ibge: number): Cidade | undefined => cidadesPorIbge.get(ibge === 5300108 ? 53 : ibge);

/** A cota de cada deputado do estado no ano: a mediana do indicado e se quase todos têm o mesmo valor. */
export function cotaDoEstado(uf: string, ano: string): { mediana: number; n: number; igual: boolean } | null {
  const d = docEmendasEstaduais;
  if (!d) return null;
  // Só quem é deputado estadual hoje: os dados trazem também quem saiu para o Congresso (lib/duas-esferas.ts).
  const vs = Object.entries(d.deputados).filter(([k]) => porChave.get(k)?.uf === uf && porChave.get(k)?.casa === "assembleia").map(([, a]) => a[ano]?.i ?? 0).filter((x) => x > 0);
  const m = mediana(vs);
  if (!m || vs.length < 5) return null;
  const perto = vs.filter((x) => Math.abs(x / m - 1) <= 0.1).length;
  return { mediana: m, n: vs.length, igual: perto / vs.length >= 0.75 };
}
