/**
 * O que ainda é estimativa no lugar das emendas de saúde pagas até 2024 (pipeline/…/comissao_destino.py e fns.py).
 * O mesmo texto está no mapa (components/emendas/mapa-emendas.html), que é HTML puro.
 */
export const SAUDE_ATE_2024 =
  "Até 2024, os dados do governo mostram parte do dinheiro da saúde como paga ao Banco do Brasil, que só repassa. " +
  "Nas emendas de comissão de 2022 a 2024, o lugar vem da lista da CGU de quem recebeu. Onde a lista não diz, e nas outras " +
  "emendas, o lugar é uma estimativa feita com as planilhas do Fundo Nacional de Saúde.";

/** A versão curta, ao lado do valor de um ano só. */
export const saudeEstimada = (ano: number) => ano > 2024 ? ""
  : "O lugar de parte do dinheiro da saúde é uma estimativa: até 2024, os dados do governo mostram só o Banco do Brasil, que repassa.";
