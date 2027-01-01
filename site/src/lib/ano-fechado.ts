/**
 * O último ano fechado de um conjunto de dados, pela data em que ele foi lido (`gerado`, "AAAA-MM-DD…"), e não pela data de hoje: em 1º de
 * janeiro o ano que acabou continua incompleto até os dados serem lidos de novo. Fecha em março, como no pipeline (ANO_FECHADO, em dados.sh).
 */
export function anoFechadoEm(gerado: string): number {
  const [ano, mes] = gerado.split("-").map(Number);
  return mes >= 3 ? ano - 1 : ano - 2;
}
