/**
 * Quem apoiou cada emenda de comissão (pipeline/…/emendas_apoio.py, `uv run emendas-apoio`): a lista semanal da CGU, ligada aos
 * pagamentos. A cidade mostra cada emenda com os nomes; o político, o que só ele apoiou e, à parte, o que apoiou com mais gente.
 * Com vários apoiadores, o valor nunca é dividido nem dado inteiro a um deles: o governo não diz quanto cada um pediu.
 */
import { caminhoEstado, deUf, slug, type Cidade } from "./cidades";
import { nomeDoCadastro } from "./formato";
import { caminhoIbge, caminhoPolitico, docPoliticos, type Politico } from "./politicos";

/** [emenda, comissão, ação, valor, nomes, entidade, marca] (as listas de nomes, comissões e ações vêm por índice) */
type ItemBruto = [string, number, number, number, number[], string, number[]];
/** [lugar, UF, código, ação, valor] */
type Linha = [string, string, string, number, number];
interface AnoPolitico { so: Linha[]; junto: [...Linha, number[]][]; fora?: number }
interface Doc {
  fonte: string; carga: string; pagoAte: string;
  nomes: string[]; comissoes: string[]; acoes: string[];
  /** por ano do pagamento: [pago em emendas de comissão, a parte que tem o nome de alguém] */
  cobertura: Record<string, [number, number]>;
  cidades: Record<string, Record<string, { t: number; b?: [number, number]; i: ItemBruto[] }>>;
  politicos: Record<string, Record<string, AnoPolitico>>;
}
const arquivos = import.meta.glob<Doc>("../../public/data/indicadores/emendas-apoio.json", { eager: true, import: "default" });
export const docApoio: Doc | null = Object.values(arquivos)[0] ?? null;

// ---------------------------------------------------------------- quem é quem

export interface Pessoa { nome: string; href: string | null; cargo: string; casa: "camara" | "senado" | null }

/** Nome da lista → o político federal. Quem passou pelas duas Casas: a página do cargo de hoje. Duas pessoas com o mesmo nome (Átila Lira,
 *  Mariana Carvalho): a que ficou mais meses no cargo desde 2023; se empatar, nenhuma. */
const porNome = (() => {
  const m = new Map<string, Politico[]>();
  for (const p of docPoliticos?.politicos ?? []) {
    if (p.casa !== "camara" && p.casa !== "senado") continue;
    for (const s of new Set([slug(p.nome), ...(p.autor ? [slug(p.autor)] : [])])) m.set(s, [...(m.get(s) ?? []), p]);
  }
  return m;
})();
function politicoDe(nome: string): Politico | null {
  const todos = porNome.get(slug(nome)) ?? [], atuais = todos.filter((p) => p.atual !== false);
  const meses = (p: Politico) => Object.values(p.anos).reduce((s, a) => s + (a.cota?.meses ?? 0), 0);
  const [a, b] = (atuais.length ? atuais : todos).toSorted((x, y) => meses(y) - meses(x));
  return a && (!b || meses(a) > meses(b)) ? a : null;
}
// Sem o registro do TSE, a base não sabe se é deputado ou deputada e escreve "Deputado": aqui vai a casa, sem adivinhar.
const cargoDe = (p: Politico) => (p.casa === "camara" && !p.tse && !p.feminino ? "da Câmara dos Deputados" : p.cargo.charAt(0).toLowerCase() + p.cargo.slice(1));
const PESSOAS: Pessoa[] = (docApoio?.nomes ?? []).map((nome) => {
  const p = politicoDe(nome);
  return { nome, href: p && caminhoPolitico(p), cargo: p ? cargoDe(p) : "", casa: p ? (p.casa as "camara" | "senado") : null };
});
/** chave do político → o índice dele na lista */
const DONO = new Map((docApoio?.nomes ?? []).flatMap((nome, i) => { const p = politicoDe(nome); return p ? [[p.chave, i] as [string, number]] : []; }));

/** "Deputados federais", "Senadores" ou "Deputados e senadores"; vazio se não sabemos o cargo de alguém. */
export function cargos(pessoas: Pessoa[]): string {
  if (pessoas.some((p) => !p.casa)) return "";
  const c = pessoas.some((p) => p.casa === "camara"), s = pessoas.some((p) => p.casa === "senado");
  return c && s ? "Deputados e senadores" : c ? "Deputados federais" : "Senadores";
}

/** Quem leva o pedido à comissão é o líder do partido: o nome dele pode estar no pedido de outros. Lei Complementar 210/2024, art. 5º, I. */
export const LEI_APOIO = "https://www.planalto.gov.br/ccivil_03/leis/lcp/Lcp210.htm";

// ---------------------------------------------------------------- a cidade

export interface ItemCidade {
  emenda: string; comissao: string; para: string; valor: number; pessoas: Pessoa[];
  /** a entidade que recebeu, ou "uma empresa com sede na cidade"; vazio quando foi a prefeitura */
  entidade: string;
  /** a outra parte da emenda, paga em outro ano */
  outroAno: { ano: number; valor: number } | null;
  /** apoios diferentes que a lista não separa por ano */
  misturado: boolean;
}
export interface ApoioCidade { ano: number; total: number; itens: ItemCidade[]; bancada: { valor: number; n: number } | null }

export function apoioDaCidade(c: Pick<Cidade, "ibge">, ano: number | null | undefined): ApoioCidade | null {
  const x = docApoio?.cidades[String(c.ibge)]?.[String(ano)];
  if (!x || !docApoio || x.t < 1) return null;
  return {
    ano: Number(ano), total: x.t, bancada: x.b ? { valor: x.b[0], n: x.b[1] } : null,
    itens: x.i.filter((i) => i[3] > 0).map(([emenda, com, acao, valor, nomes, entidade, marca]) => ({
      emenda, comissao: docApoio.comissoes[com], para: docApoio.acoes[acao], valor, pessoas: nomes.map((n) => PESSOAS[n]),
      entidade: entidade === "*" ? "uma empresa com sede na cidade" : entidade && nomeDoCadastro(entidade), outroAno: marca[0] === 1 ? { ano: marca[1], valor: marca[2] } : null, misturado: marca[0] === 2,
    })),
  };
}

// ---------------------------------------------------------------- o político

export interface Lugar { nome: string; href: string | null; para: string; valor: number }
export interface LugarJunto extends Lugar { outros: Pessoa[] }
export interface ApoioPolitico { ano: number; total: number; so: Lugar[]; junto: LugarJunto[]; lugaresJunto: number; fora: number; cobertura: number | null }

function lugar([nome, uf, codigo]: [string, string, string, ...unknown[]]): Pick<Lugar, "nome" | "href"> {
  if (!nome && uf) return { nome: `Governo ${deUf(uf)}`, href: caminhoEstado(uf) };
  return { nome: uf ? `${nome} (${uf})` : nome, href: caminhoIbge(codigo || null) };
}
/** ["Abertura de ruas", "Obras de turismo"] → "Abertura de ruas e obras de turismo"; com mais de três usos, os dois primeiros e quantos faltam. */
function juntarUsos(usos: string[]): string {
  const xs = usos.map((u, i) => (i ? u.charAt(0).toLowerCase() + u.slice(1) : u));
  if (xs.length > 3) return `${xs.slice(0, 2).join(", ")} e mais ${xs.length - 2} usos`;
  return xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} e ${xs.at(-1)}`;
}

/** De cada R$ 100 pagos em emendas de comissão no ano, quantos têm o nome de quem apoiou. */
export function cobertura(ano: number | string): number | null {
  const x = docApoio?.cobertura[String(ano)];
  return x && x[0] > 0 ? (100 * x[1]) / x[0] : null;
}

/** O que só ele apoiou e foi pago em anos que a página dele não tem (sem gasto no cargo). */
export function apoioForaDosAnos(p: Pick<Politico, "chave" | "anos">): { anos: string[]; total: number } | null {
  const dono = DONO.get(p.chave), x = dono === undefined ? {} : docApoio?.politicos[String(dono)] ?? {};
  const fora = Object.entries(x).filter(([a, y]) => !p.anos[a] && y.so.length);
  return fora.length ? { anos: fora.map(([a]) => a), total: fora.flatMap(([, y]) => y.so).reduce((s, l) => s + l[4], 0) } : null;
}

export function apoioDoPolitico(p: Pick<Politico, "chave">, ano: string): ApoioPolitico | null {
  if (!docApoio || !docApoio.cobertura[ano]) return null;
  const dono = DONO.get(p.chave), x = dono === undefined ? undefined : docApoio.politicos[String(dono)]?.[ano];
  // O mesmo lugar pode ter mais de um uso: um lugar por linha, com os usos embaixo.
  const lugares = new Map<string, Lugar & { usos: string[] }>();
  for (const l of x?.so ?? []) {
    const chave = l.slice(0, 3).join("|"), ja = lugares.get(chave) ?? { ...lugar(l), para: "", valor: 0, usos: [] };
    ja.valor += l[4];
    if (!ja.usos.includes(docApoio.acoes[l[3]])) ja.usos.push(docApoio.acoes[l[3]]);
    lugares.set(chave, ja);
  }
  const so = [...lugares.values()].map(({ usos, ...l }) => ({ ...l, para: juntarUsos(usos) })).sort((a, b) => b.valor - a.valor);
  const junto = (x?.junto ?? []).map((l) => ({ ...lugar(l as unknown as Linha), para: docApoio.acoes[l[3]], valor: l[4], outros: l[5].map((n) => PESSOAS[n]) }));
  return { ano: Number(ano), total: so.reduce((s, l) => s + l.valor, 0), so, junto, lugaresJunto: new Set(junto.map((l) => l.nome)).size, fora: x?.fora ?? 0, cobertura: cobertura(ano) };
}
