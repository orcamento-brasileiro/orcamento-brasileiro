/**
 * Os números do topo da página da cidade (components/cidade/PaginaCidade.astro): na aba "A cidade", o imposto que se paga e
 * o que volta, por morador; na aba "A prefeitura", quanto recebeu, gastou e sobrou. Cada parte vem null sem o dado.
 */
import { medianaDa, type Cidade } from "./cidades";
import { contasDe, type Contas } from "./contas";
import { saiuVoltou } from "./saiu-voltou";

// ICMS por cidade: o oficial da SEFAZ (hoje só São Paulo) ou, nos outros estados, a cota-parte da prefeitura × 4
// (a prefeitura fica com 25% do ICMS arrecadado no estado, repartido pelo que se gera em cada cidade), como no mapa.
const arquivosIcms = import.meta.glob<Record<string, Record<string, number>>>("../../public/data/mapa/icms-mun.json", { import: "default" });
const arquivosAnos = import.meta.glob<{ mun: Record<string, (number | null)[]> }>("../../public/data/mapa/anos/*.json", { import: "default" });
let icmsDoc: Promise<Record<string, Record<string, number>> | null> | null = null;
const docIcms = () => (icmsDoc ??= Object.values(arquivosIcms)[0]?.() ?? Promise.resolve(null));
const COTA_ICMS = 19;

export interface Icms { valor: number; ano: number; oficial: boolean }

async function icmsDe(c: Cidade, ano: number): Promise<Icms | null> {
  const oficial = await docIcms();
  const anos = Object.keys(oficial ?? {}).map(Number).filter((a) => a <= ano && oficial![String(a)]?.[String(c.ibge)]).sort((a, b) => b - a);
  if (anos.length) return { valor: oficial![String(anos[0])][String(c.ibge)], ano: anos[0], oficial: true };
  for (const a of [ano, ano - 1]) {
    const carregar = Object.entries(arquivosAnos).find(([k]) => k.endsWith(`/${a}.json`))?.[1];
    const cota = carregar ? (await carregar()).mun[String(c.ibge)]?.[COTA_ICMS] : null;
    if (cota && cota > 0) return { valor: cota * 4, ano: a, oficial: false };
  }
  return null;
}

export interface ImpostoVolta {
  ano: number;
  /** Por morador. */
  pagou: number;
  uniao: number;
  icms: Icms & { porMorador: number };
  prefeitura: number;
  voltou: number;
  /** A diferença: o que saiu e não se viu voltar (sem o gasto do estado, que não é publicado por cidade). */
  saldo: number;
  /** O estado publica o próprio gasto por cidade? (hoje, PR e SC; ver lib/estadual.ts) */
  estadoPublica: boolean;
}

export interface Resumo {
  ano: number;
  gasto: number;
  porMorador: number;
  medianaPorMorador: number | null;
  imposto: ImpostoVolta | null;
  contas: Contas | null;
}

export async function resumoDe(c: Cidade): Promise<Resumo | null> {
  if (c.ano === null || !c.total || c.ibge === 53) return null;
  const gasto = c.total[0];
  const porMorador = gasto / c.pop;

  // Pagou × voltou, por morador. Voltou: o gasto da prefeitura (que já inclui os repasses da União e do estado)
  // mais o que a União paga direto às pessoas e às entidades daqui. Os repasses à prefeitura não entram de novo.
  const contas = await contasDe(c, "mun");
  const sv = await saiuVoltou("mun", String(c.ibge));
  let imposto: ImpostoVolta | null = null;
  if (sv && sv.saiu > 0 && contas) {
    const icms = await icmsDe(c, sv.ano);
    if (icms) {
      const parte = (nome: string) => sv.partes.find((p) => p.nome.startsWith(nome))?.valor ?? 0;
      const direto = parte("Aposentadorias") + parte("Bolsa Família") + parte("O que os órgãos") + parte("A outras entidades");
      const uniao = sv.saiu / c.pop;
      const prefeitura = (contas.iss + contas.iptu) / c.pop;
      const pagou = uniao + icms.valor / c.pop + prefeitura;
      const voltou = porMorador + direto / c.pop;
      imposto = { ano: sv.ano, pagou, uniao, icms: { ...icms, porMorador: icms.valor / c.pop }, prefeitura, voltou, saldo: voltou - pagou, estadoPublica: ["PR", "SC"].includes(c.uf) };
    }
  }

  return { ano: c.ano, gasto, porMorador, medianaPorMorador: medianaDa(c, "total"), imposto, contas };
}
