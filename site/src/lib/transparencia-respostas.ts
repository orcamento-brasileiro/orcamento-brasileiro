/**
 * As quatro perguntas do Índice de Transparência Verificada respondidas com palavras: Sim, Em parte ou Não, e o fato
 * ao lado ("10 dos últimos 12 meses"). As notas de 0 a 100 continuam por trás, só para calcular a letra.
 * Sem dados aqui dentro, para a página poder usar no navegador sem carregar o arquivo inteiro.
 * Os fatos vêm de pipeline/…/folha_municipal/indice_site.py (fatos): [meses com valor, último mês, formato, faltam, itens].
 */

export type Nivel = "sim" | "parte" | "nao";
export interface Resposta { pergunta: string; nivel: Nivel | null; fato: string }

/** [publica, emDia, formato, completo, índice do tema, "tce", fatos] */
type Notas = [number | null, number | null, number | null, number | null, number | null, string, Fatos?];
type Fatos = [number | null, string, string, string, number | null];

export const PERGUNTAS = ["Publica todo mês?", "Está em dia?", "Dá para baixar?", "Vem completo?"] as const;
export const ROTULO: Record<Nivel, string> = { sim: "Sim", parte: "Em parte", nao: "Não" };

const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
const mesPorExtenso = (am: string) => {
  const [a, m] = am.split("-").map(Number);
  return a && m ? `${MESES[m - 1]} de ${a}` : "";
};
const COLUNA: Record<string, string> = {
  bruto: "o salário bruto",
  liquido: "o salário líquido",
  lotacao: "onde a pessoa trabalha",
  vinculo: "o tipo de vínculo",
  verbas_separadas: "13º e férias à parte",
};
const juntar = (xs: string[]) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} e ${xs[xs.length - 1]}`);

export function respostas(t: Notas): Resposta[] {
  const [publica, emDia, formato, completo, , fonte, fatos] = t;
  const [meses, ultimo, fmt, faltam, itens] = fatos ?? [null, "", "", "", null];

  // Publica todo mês? Quantos dos últimos 12 meses vieram com valor.
  let r1: Resposta = { pergunta: PERGUNTAS[0], nivel: null, fato: "não medimos" };
  if (meses !== null && meses !== undefined) {
    r1 = meses >= 12 ? { pergunta: PERGUNTAS[0], nivel: "sim", fato: "os 12 últimos meses" }
      : meses >= 6 ? { pergunta: PERGUNTAS[0], nivel: "parte", fato: `${meses} dos últimos 12 meses` }
      : { pergunta: PERGUNTAS[0], nivel: "nao", fato: meses === 0 ? "nenhum dos últimos 12 meses" : `só ${meses} dos últimos 12 meses` };
  } else if (publica !== null) {
    r1 = { pergunta: PERGUNTAS[0], nivel: publica >= 100 ? "sim" : publica >= 50 ? "parte" : "nao", fato: `${Math.round((publica * 12) / 100)} dos últimos 12 meses` };
  }

  // Está em dia? Até 1 mês de atraso é em dia; 2 ou 3, atrasado; mais, parado.
  let r2: Resposta = { pergunta: PERGUNTAS[1], nivel: null, fato: "não medimos" };
  if (emDia !== null) {
    const nivel: Nivel = emDia >= 100 ? "sim" : emDia >= 50 ? "parte" : "nao";
    const quando = mesPorExtenso(ultimo);
    r2 = { pergunta: PERGUNTAS[1], nivel, fato: quando ? `o último mês publicado é ${quando}` : nivel === "sim" ? "até 1 mês de atraso" : "com atraso" };
  }

  // Dá para baixar? O formato em que o nosso programa conseguiu ler.
  let r3: Resposta = { pergunta: PERGUNTAS[2], nivel: null, fato: "não medimos" };
  if (fonte === "tce") r3 = { pergunta: PERGUNTAS[2], nivel: null, fato: "a folha que lemos vem do Tribunal de Contas, não do portal" };
  else if (fmt === "aberto") r3 = { pergunta: PERGUNTAS[2], nivel: "sim", fato: "tem arquivo ou dados abertos para baixar" };
  else if (fmt === "api") r3 = { pergunta: PERGUNTAS[2], nivel: "parte", fato: "a página carrega os dados, mas não tem botão para baixar" };
  else if (fmt === "tabela") r3 = { pergunta: PERGUNTAS[2], nivel: "parte", fato: "só uma tabela na tela, sem arquivo" };
  else if (fmt.startsWith("pdf")) r3 = { pergunta: PERGUNTAS[2], nivel: "nao", fato: fmt === "pdf-imagem" ? "só PDF escaneado" : "só em PDF" };
  else if (formato !== null) r3 = { pergunta: PERGUNTAS[2], nivel: formato >= 100 ? "sim" : formato >= 75 ? "parte" : "nao", fato: "" };

  // Vem completo? O que falta do que conferimos (bruto, líquido e, onde dá, lotação, vínculo, 13º e férias).
  let r4: Resposta = { pergunta: PERGUNTAS[3], nivel: null, fato: "não medimos" };
  if (completo !== null) {
    const falta = (faltam ?? "").split(";").filter(Boolean).map((c) => COLUNA[c] ?? c);
    if (!falta.length) r4 = { pergunta: PERGUNTAS[3], nivel: "sim", fato: itens === 2 ? "vem o salário bruto e o líquido" : "não falta nada do que conferimos" };
    else r4 = { pergunta: PERGUNTAS[3], nivel: completo >= 50 ? "parte" : "nao", fato: `falta ${juntar(falta)}` };
  }
  return [r1, r2, r3, r4];
}
