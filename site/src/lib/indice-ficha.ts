/**
 * A ficha de uma cidade no IBDM, em HTML: as seis notas com os indicadores de cada uma, o aviso da região e o gráfico
 * da série. Usada no navegador pela página do ranking (pages/onde-se-vive-melhor.astro, ao abrir uma cidade) e no
 * build pela página de cada cidade (components/gasto/IndiceCidade.astro). Não importa os dados: recebe tudo pronto,
 * para não levar o arquivo das 5.570 cidades ao navegador. O desenho está em styles/indice-ficha.css (classe .ibdm).
 */
import { deCidade } from "./formato";
import type { Indicador } from "./indice-cidades";

/** Os indicadores de uma cidade (public/data/indice-cidades/uf/{UF}.json), na ordem de doc.indicadores. */
export interface Detalhe {
  indicadores: (number | null)[];
  serie_dimensoes: (number[] | null)[];
  /** a faixa de 90% da esperança de vida */
  e0_faixa: [number | null, number | null] | null;
  /** a cobertura do registro de óbitos da região, quando é fraca */
  aviso: string | null;
  /** o arranjo populacional onde se mede emprego e salário */
  arranjo: string | null;
  /** biblioteca, museu, teatro, centro cultural e cinema no último ano: [na cidade, a até 30 km], 1 sim, 0 não,
   *  null sem resposta da prefeitura */
  cultura?: [(number | null)[], (number | null)[]] | null;
  /** contexto, fora do índice (MapBiomas): [área em km², desmatamento da vegetação primária por ano na última janela
   *  e nos três anos antes dela, área queimada por ano nos mesmos dois períodos], os quatro em hectares */
  ambiente?: [number, number, number, number, number] | null;
}

const nf = (c: number) => new Intl.NumberFormat("pt-BR", { minimumFractionDigits: c, maximumFractionDigits: c });
export const nf0 = nf(0), nf1 = nf(1), nf2 = nf(2), nf3 = nf(3);
/** O site mostra as notas de 0 a 10, como na escola (decisão de 21/12/2026); a conta e os arquivos de dados ficam de
 * 0 a 1. O índice leva duas casas (9,15) e a nota de cada parte, uma (7,4): a mesma precisão de antes. */
export const ESCALA = 10;
export const notaIndice = (v: number) => nf2.format(v * ESCALA);
export const notaParte = (v: number) => nf1.format(v * ESCALA);
export const posicao = (n: number) => `${nf0.format(n)}ª`;
export const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!);
/** "2022-2024" → "2022–2024" */
export const jt = (j: string) => j.replace("-", "–");
const COVID = ["2019-2021", "2020-2022", "2021-2023"];

/** A nota de um indicador, entre o piso e a meta, de 0 a 1 (na tela, de 0 a 10). */
export const notaIndicador = (i: Indicador, v: number) => Math.min(1, Math.max(0, (v - i.piso) / (i.meta - i.piso)));

/** O valor com a unidade: "78,0 anos", "6,6 por 100 mil", "99%". */
export function valorIndicador(i: Indicador, v: number | null, comUnidade = true) {
  if (v === null) return "sem dado";
  // "de 5" (a cultura por perto) só tem decimal quando um cinema abriu ou fechou no meio da janela: "4 de 5".
  const n = i.unidade === "R$ por mês" ? `R$ ${nf0.format(v)}` : nf(i.unidade === "de 5" && Number.isInteger(v) ? 0 : i.casas).format(v);
  if (i.unidade === "%") return `${n}%`;
  if (i.unidade === "anos") return `${n} anos`;
  if (i.unidade === "nota" || i.unidade === "R$ por mês" || !comUnidade) return n;
  return `${n} <small>${i.unidade}</small>`;
}

/** A barra da nota (v de 0 a 1), com o traço da cidade do meio do Brasil. */
export function barraHtml(v: number, ref?: number) {
  const traco = ref === undefined ? "" : `<span class="ref" style="left:${(ref * 100).toFixed(1)}%" title="cidade do meio: ${notaParte(ref)}"></span>`;
  return `<span class="tr"><span class="b" style="width:${(v * 100).toFixed(1)}%"></span>${traco}</span>`;
}

const PAIS: Record<string, string> = { Argentina: "na Argentina", Bolívia: "na Bolívia", Colômbia: "na Colômbia", Guiana: "na Guiana", Paraguai: "no Paraguai", Uruguai: "no Uruguai" };
/** As cidades de um arranjo na fronteira: "Internacional de Cobija/Bolívia - Brasiléia/Brasil" → "Cobija, na Bolívia, e Brasiléia".
 *  "" quando o IBGE só diz uma delas; null no arranjo que fica todo no Brasil. */
export function naFronteira(arranjo: string): string | null {
  const m = /^Internacional (?:de )?(.+)$/.exec(arranjo);
  if (!m) return null;
  const cidades = m[1].replace("Cerqueira-Barracão", "Cerqueira/Brasil - Barracão").split(" - ")
    .map((x) => { const [nome, pais = "Brasil"] = x.split("/"); return pais === "Brasil" ? nome : `${nome}, ${PAIS[pais] ?? pais}`; });
  return cidades.length < 2 ? "" : `${cidades.slice(0, -1).join(", ")}${cidades.at(-2)!.includes(",") ? "," : ""} e ${cidades.at(-1)}`;
}

/** As seis notas, cada uma um <details> com os indicadores dentro. */
export function dimensoesHtml(o: {
  dimensoes: { id: string; nome: string }[];
  indicadores: Indicador[];
  dims: number[];
  medianas: number[];
  det: Detalhe | undefined;
  regiao: boolean;
}) {
  return o.dimensoes.map((dim, i) => {
    const linhas = o.indicadores
      .map((ind, k) => ({ ind, v: o.det?.indicadores[k] ?? null }))
      .filter((x) => x.ind.dimensao === dim.id)
      .map(({ ind, v }) => `<li><span class="no">${esc(ind.nome)}</span><span class="va">${valorIndicador(ind, v)}</span>${v === null ? '<span class="tr vazio"></span>' : barraHtml(notaIndicador(ind, v))}<span class="pm">piso ${valorIndicador(ind, ind.piso, false)} · meta ${valorIndicador(ind, ind.meta, false)}</span></li>`)
      .join("");
    const faixa = o.det?.e0_faixa, fronteira = o.det?.arranjo ? naFronteira(o.det.arranjo) : null;
    const extra = dim.id === "vida_longa" && faixa?.[0] != null && faixa[1] != null
      ? `<p class="nota-fd" data-dado>Esperança de vida, faixa de 90%: ${nf1.format(faixa[0])} a ${nf1.format(faixa[1])} anos.${o.regiao ? " Vem da região imediata (veja abaixo)." : ""}</p>`
      : dim.id === "renda" && o.det?.arranjo
        ? `<p class="nota-fd" data-dado>Emprego e salários medidos ${fronteira === null ? `no arranjo populacional ${esc(deCidade(o.det.arranjo))}` : `no lado brasileiro de um grupo de cidades na fronteira${fronteira && ` (${esc(fronteira)})`}`}, que trabalha junto todo dia.</p>`
        : "";
    return `<details class="fd"><summary><span class="no">${esc(dim.nome)}</span>${barraHtml(o.dims[i], o.medianas[i])}<strong class="num">${notaParte(o.dims[i])}</strong></summary><ul class="ind">${linhas}</ul>${extra}</details>`;
  }).join("");
}

/** O aviso das cidades cuja vida longa vem da região imediata (registro de óbitos fraco). */
export const avisoRegiaoHtml = (det: Detalhe | undefined) =>
  `<p class="aviso" data-dado>◆ O registro de óbitos da região é fraco${det?.aviso ? ` (${esc(det.aviso)})` : ""}: a vida longa e a mortalidade infantil vêm da região imediata, e não da cidade.</p>`;

/** O índice da cidade em cada janela de três anos, contra a cidade do meio do Brasil (e, na página da cidade, a das
 * cidades parecidas), com a faixa da covid. */
export function serieSvg(o: { nome: string; serie: (number | null)[]; mediana: (number | null)[]; janelas: string[]; parecidas?: (number | null)[] }) {
  // Desenhado na largura em que aparece (a coluna da ficha tem uns 400 px), para o texto ficar legível.
  const par = o.parecidas ?? null;
  const w = 400, h = 160, esq = 34, dir = par ? 74 : 62, topo = 14, base = 26;
  const vals = [...o.serie, ...o.mediana, ...(par ?? [])].filter((x): x is number => x !== null);
  const lo = Math.max(0, Math.min(...vals) - 0.04), hi = Math.min(1, Math.max(...vals) + 0.04);
  const x = (i: number) => esq + (i * (w - esq - dir)) / Math.max(1, o.janelas.length - 1);
  const y = (v: number) => topo + ((hi - v) * (h - topo - base)) / (hi - lo);
  const pts = (s: (number | null)[]) => s.map((v, i) => (v === null ? null : `${x(i)},${y(v)}`)).filter(Boolean).join(" ");
  const ultimo = (s: (number | null)[]) => { for (let i = s.length - 1; i >= 0; i--) if (s[i] !== null) return [i, s[i]!] as const; return null; };
  const covid = o.janelas.map((j, i) => [i, j] as const).filter(([, j]) => COVID.includes(j)).map(([i]) => i);
  // Os rótulos no fim de cada linha, afastados para não se encostarem (14 px entre um e outro).
  const rotulos = [
    { s: o.serie, cls: "rot", txt: o.nome.length > 12 ? "A cidade" : o.nome },
    ...(par ? [{ s: par, cls: "rot-par", txt: "Parecidas" }] : []),
    { s: o.mediana, cls: "rot-br", txt: "Brasil" },
  ].map((r) => ({ ...r, u: ultimo(r.s) })).filter((r) => r.u).map((r) => ({ ...r, ly: y(r.u![1]) }));
  rotulos.sort((a, b) => a.ly - b.ly);
  for (let i = 1; i < rotulos.length; i++) rotulos[i].ly = Math.max(rotulos[i].ly, rotulos[i - 1].ly + 14);
  const sobra = rotulos.length ? rotulos.at(-1)!.ly - (h - base) : 0;
  if (sobra > 0) for (const r of rotulos) r.ly -= sobra;
  return `<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(o.nome)}: ${o.serie.map((v, i) => `${jt(o.janelas[i])} ${v === null ? "sem dado" : notaIndice(v)}`).join("; ")}">
    ${covid.length ? `<rect class="covid" x="${x(covid[0]) - 12}" y="${topo - 4}" width="${x(covid.at(-1)!) - x(covid[0]) + 24}" height="${h - topo - base + 8}"/><text class="covid-t" x="${(x(covid[0]) + x(covid.at(-1)!)) / 2}" y="${topo + 8}" text-anchor="middle">covid</text>` : ""}
    ${[lo, (lo + hi) / 2, hi].map((v) => `<line class="grade" x1="${esq}" x2="${w - dir}" y1="${y(v)}" y2="${y(v)}"/><text class="eixo" x="${esq - 6}" y="${y(v) + 4}" text-anchor="end">${notaParte(v)}</text>`).join("")}
    <polyline class="linha-br" points="${pts(o.mediana)}"/>
    ${par ? `<polyline class="linha-par" points="${pts(par)}"/>` : ""}
    <polyline class="linha" points="${pts(o.serie)}"/>
    ${o.serie.map((v, i) => (v === null ? "" : `<circle class="ponto" cx="${x(i)}" cy="${y(v)}" r="4.5"><title>${jt(o.janelas[i])}: ${notaIndice(v)}</title></circle>`)).join("")}
    ${o.janelas.map((j, i) => `<text class="eixo" x="${x(i)}" y="${h - 8}" text-anchor="middle">${j.slice(2, 4)}–${j.slice(7, 9)}</text>`).join("")}
    ${rotulos.map((r) => `<text class="${r.cls}" x="${x(r.u![0]) + 8}" y="${r.ly + 4}">${esc(r.txt)}</text>`).join("")}
  </svg>`;
}
