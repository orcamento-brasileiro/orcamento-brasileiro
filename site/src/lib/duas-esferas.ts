/**
 * Quem teve emendas nas duas esferas (pipeline/…/duas_esferas.py): o deputado federal ou senador que antes foi deputado
 * estadual, e o governador ou deputado estadual que antes esteve no Congresso. São dois orçamentos diferentes: a página
 * mostra a outra conta numa seção à parte, sem somar com a do cargo de hoje.
 */
import { caminhoCidade, deUf, slug } from "./cidades";
import { cidadeDoIbge, docEmendasEstaduais, emendasDoDeputado, nomeAreaEstadual } from "./emendas-estaduais";
import { nomeArea } from "./emendas-panorama";
import { caminhoIbge, caminhoPolitico, docPoliticos, ehEstadual, type Politico } from "./politicos";

interface Federal {
  autor: string;
  /** "deputada federal", "deputado federal e senador" */
  cargo: string;
  /** [primeiro, último] ano com pagamento */
  anos: [number, number];
  total: number;
  pix: number;
  lugares: number;
  /** [município, UF, código IBGE, valor] */
  onde: [string, string, string | null, number][];
  area: [string, number][];
}
interface DocDuasEsferas {
  gerado: string;
  /** chave da página de hoje, no estado → as emendas federais de antes */
  federal: Record<string, Federal>;
  /** chave da página de hoje, no Congresso → [estado, nome nos dados do estado] */
  estadual: Record<string, [string, string]>;
}
const arquivos = import.meta.glob<DocDuasEsferas>("../../public/data/politicos/duas-esferas.json", { eager: true, import: "default" });
const doc: DocDuasEsferas | null = Object.values(arquivos)[0] ?? null;

export interface EmendasDeAntes {
  esfera: "estado" | "federal";
  cargo: string;
  uf: string;
  /** [primeiro, último] ano da conta */
  anos: [number, number];
  valor: number;
  /** O valor é o pago (e não só o indicado). */
  pago: boolean;
  pix: number;
  /** Quantas cidades (estado) ou lugares (federal); null quando a conta tem mais de um ano e os dados não trazem a soma. */
  lugares: number | null;
  semCidade: number;
  onde: { nome: string; href: string | null; valor: number }[];
  areas: [string, number][];
  /** Onde ver emenda por emenda. */
  link: string;
  /** Os dados do estado só começam neste ano. */
  desde?: number;
  fonte?: { nome: string; url: string };
}

const MAX = 5;
const soma = (pares: [string | number, number][]) => {
  const m = new Map<string | number, number>();
  for (const [k, v] of pares) m.set(k, (m.get(k) ?? 0) + v);
  return [...m].sort((a, b) => b[1] - a[1]);
};

/** O endereço do mapa das emendas estaduais já com o deputado escolhido (o nome nos dados ou "uf/slug" da página dele). */
export const mapaDoDeputado = (uf: string, autor: string, ano?: string) =>
  `/emendas/mapa/?de=estaduais&autor=${encodeURIComponent(autor)}${ano ? `&ano=${ano}` : ""}#${uf === "DF" ? "5300108" : uf}`;

function noEstado(p: Politico): EmendasDeAntes | null {
  // Quem tem as duas páginas (eleito no estado em 2022) traz as emendas na chave da outra; os demais, na própria.
  const outra = (p.outros ?? []).find((o) => o.chave.startsWith("tse-") && docEmendasEstaduais?.deputados[o.chave]);
  const [uf, autor] = outra ? [p.uf, `${p.uf.toLowerCase()}/${outra.slug}`] : doc?.estadual[p.chave] ?? [p.uf, ""];
  const e = autor ? emendasDoDeputado(outra?.chave ?? p.chave, uf) : null;
  if (!e) return null;
  const itens = Object.entries(e.anos).filter(([, x]) => x.v > 0).sort(([a], [b]) => a.localeCompare(b));
  if (!itens.length) return null;
  const xs = itens.map(([, x]) => x);
  const total = (f: (x: (typeof xs)[number]) => number) => xs.reduce((s, x) => s + f(x), 0);
  return {
    esfera: "estado", uf, cargo: `${p.feminino ? "deputada" : "deputado"} ${uf === "DF" ? "distrital" : "estadual"}`,
    anos: [Number(itens[0][0]), Number(itens.at(-1)![0])],
    valor: total((x) => x.v), pago: xs.every((x) => x.p !== null), pix: total((x) => x.pix ?? 0),
    lugares: uf === "DF" ? null : xs.length === 1 ? xs[0].nc : null, semCidade: uf === "DF" ? 0 : total((x) => x.est),
    onde: uf === "DF" ? [] : soma(xs.flatMap((x) => x.cid)).slice(0, MAX).flatMap(([ibge, valor]) => {
      const c = cidadeDoIbge(Number(ibge));
      return c ? [{ nome: c.nome, href: caminhoCidade(c), valor }] : [];
    }),
    areas: soma(xs.flatMap((x) => x.areas)).slice(0, 4).map(([a, v]) => [nomeAreaEstadual(String(a)), v]),
    link: mapaDoDeputado(uf, autor, itens.length === 1 ? itens[0][0] : undefined),
    desde: e.estado.anos[0], fonte: { nome: e.estado.fonte, url: e.estado.url },
  };
}

function noCongresso(p: Politico): EmendasDeAntes | null {
  const f = doc?.federal[p.chave];
  return f ? {
    esfera: "federal", uf: p.uf, cargo: f.cargo, anos: f.anos, valor: f.total, pago: true, pix: f.pix, lugares: f.lugares, semCidade: 0,
    onde: f.onde.map(([nome, uf, ibge, valor]) => ({ nome: uf ? `${nome} (${uf})` : nome, href: caminhoIbge(ibge), valor })),
    areas: f.area.map(([a, v]) => [nomeArea(a), v]), link: `/emendas/buscar?autor=${encodeURIComponent(f.autor)}`,
  } : null;
}

/** As emendas que a pessoa indicou na outra esfera, antes do cargo desta página; null se não houver. */
export function emendasDeAntes(p: Politico): EmendasDeAntes | null {
  if (ehEstadual(p)) return noCongresso(p);
  return p.atual === false ? null : noEstado(p);
}

/** "deputado estadual de São Paulo", "deputada distrital", "deputado federal" */
export const cargoDeAntes = (e: EmendasDeAntes) => (e.esfera === "estado" && e.uf !== "DF" ? `${e.cargo} ${deUf(e.uf)}` : e.cargo);

/** slug do autor nas emendas federais → a página de hoje, de quem agora está no estado. */
export function autoresQueForamParaOEstado(): Record<string, string> {
  const porChave = new Map((docPoliticos?.politicos ?? []).map((p) => [p.chave, p]));
  return Object.fromEntries(Object.entries(doc?.federal ?? {}).flatMap(([k, f]) => {
    const p = porChave.get(k);
    return p ? [[slug(f.autor), caminhoPolitico(p)]] : [];
  }));
}
