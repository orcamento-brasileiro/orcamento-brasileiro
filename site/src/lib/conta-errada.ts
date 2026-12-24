/**
 * A conta que a prefeitura ou o governo entregou ao Tesouro com cara de erro: a página não compara o que entrou com o
 * que saiu. Vale na página da cidade (lib/ficha-html.ts) e em /comparar (lib/comparar.ts), nas duas no navegador também.
 */

/** Um total mais de 5 vezes acima ou abaixo do outro é erro de declaração: o corte de DADO_ESCALA (lib/avisos.ts, pesado demais para vir junto). */
export const longe = (a: number, b: number) => a > 5 * b || b > 5 * a;

/** Por morador, menos de um quinto da cidade do meio das parecidas; `mediana` null quando não há com quem comparar. */
export const muitoPouco = (total: number, pop: number, mediana: number | null) => mediana !== null && total / pop < mediana / 5;

/** A receita é pouca demais, ou está longe do gasto. */
export const contaErrada = (receita: number, despesa: number, pop: number, mediana: number | null) =>
  muitoPouco(receita, pop, mediana) || longe(despesa, receita);
