/**
 * O que a prefeitura já mostrou que pagou com cada emenda Pix (pipeline/…/emendas_pix_notas.py, `uv run emendas-pix-notas`):
 * os relatórios que ela mesma manda no Transferegov. O resumo de cada cidade vem no JSON do site; a lista inteira fica num
 * arquivo por cidade no espelho dos dados. As linhas em HTML são de lib/emendas-pix-linhas.ts, que o navegador também usa.
 */
import type { LinhaCom, LinhaSem } from "./emendas-pix-linhas";
import { ehColetivo, nomeAutor } from "./autores-emendas";
import { caminhoPolitico, docPoliticos, politicoDoAutor } from "./politicos";

export interface NotasCidade {
  /** repasses que chegaram, o valor deles e a parte com pagamento informado */
  n: number; v: number; m: number;
  /** quantos: já mostram o pagamento, relatório sem pagamento, sem relatório pronto, ainda no prazo */
  s: [number, number, number, number];
  /** ano do primeiro repasse */
  a: number;
  /** os autores (índices) de todos os repasses da cidade */
  q: number[];
  /** os maiores com pagamento informado, e os maiores sem */
  com: LinhaCom[];
  sem: LinhaSem[];
}
interface Doc { carga: string; fichas: string; autores: string[]; brasil: { n: number; v: number; m: number; s: number[] }; cidades: Record<string, NotasCidade> }

const arquivos = import.meta.glob<Doc>("../../public/data/indicadores/emendas-pix-notas.json", { eager: true, import: "default" });
export const docNotas: Doc | null = Object.values(arquivos)[0] ?? null;
export const notasDe = (ibge: number | string): NotasCidade | null => docNotas?.cidades[String(ibge)] ?? null;

// Sem o registro do TSE, a base não sabe se é deputado ou deputada e escreve "Deputado": aqui vai a casa, sem adivinhar.
const CARGO = new Map((docPoliticos?.politicos ?? []).map((p) => [caminhoPolitico(p),
  p.casa === "camara" && !p.tse && !p.feminino ? "Câmara dos Deputados" : p.cargo.charAt(0).toLowerCase() + p.cargo.slice(1)]));

/** Quem mandou: [nome, cargo], pelo índice. O cargo só aparece para quem tem página no site. */
export function autoresDe(indices: number[]): Record<number, [string, string]> {
  return Object.fromEntries(indices.map((i) => {
    const bruto = docNotas?.autores[i] ?? "", nome = nomeAutor(bruto), href = politicoDoAutor(nome);
    return [i, [nome, ehColetivo(bruto) ? "emenda coletiva" : (href && CARGO.get(href)) || ""]];
  }));
}
