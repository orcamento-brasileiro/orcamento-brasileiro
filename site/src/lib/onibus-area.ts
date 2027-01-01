/**
 * O ônibus dentro de uma área em que as outras cidades não costumam pôr (pipeline/…/onibus_area.py). Em Cuiabá, R$ 4 dos
 * R$ 14 da Administração são transporte coletivo: sem dizer isso, a comparação com as cidades parecidas engana.
 * O valor oficial da área não muda; a página só avisa.
 */
import type { Cidade } from "./cidades";

interface DocOnibus { fonte: string; ano: number; mun: Record<string, Record<string, number>> }
const arquivos = import.meta.glob<DocOnibus>("../../public/data/indicadores/onibus-area.json", { eager: true, import: "default" });
const doc: DocOnibus | null = Object.values(arquivos)[0] ?? null;

/** Na saúde e na educação, levar o paciente e o aluno faz parte do serviço, e as outras cidades também contam ali. */
const SEM_AVISO = new Set(["10", "12"]);

/**
 * De cada R$ 100 da cidade, quantos são do ônibus nesta área e quantos ficam nela sem ele. `n` é o que a página mostra para a
 * área. null quando não há, quando não chega a R$ 1 (pouco para mudar a comparação) ou quando a área é quase toda dele.
 */
export function onibusNaArea(c: Cidade, cod: string, n: number): { n: number; sem: number } | null {
  const v = doc && doc.ano === c.ano && !SEM_AVISO.has(cod) ? doc.mun[String(c.ibge)]?.[cod] : undefined;
  if (!v || !c.total || v < 0.01 * c.total[0]) return null;
  const onibus = Math.round((100 * v) / c.total[0]);
  return onibus < n ? { n: onibus, sem: n - onibus } : null;
}
