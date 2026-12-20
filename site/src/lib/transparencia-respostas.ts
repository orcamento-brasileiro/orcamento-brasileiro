/**
 * As quatro perguntas do Índice de Transparência Verificada respondidas com palavras: Sim, Em parte ou Não, com o fato
 * curto ao lado ("10 de 12 meses") e, para o Não, a frase do resumo ("publicou só 1 dos últimos 12 meses"). As notas
 * de 0 a 100 continuam por trás, só para calcular a letra. Também as letras e as cores.
 * Sem dados aqui dentro, para a página poder usar no navegador sem carregar o arquivo inteiro.
 * Os fatos vêm de pipeline/…/folha_municipal/indice_site.py (fatos): [meses com valor, último mês, formato, faltam, itens].
 */

export type Nivel = "sim" | "parte" | "nao";
/** fato: curto, para a tabela; resumo: o que o órgão faz de errado, para a frase de cima (só no Não) */
export interface Resposta { pergunta: string; nivel: Nivel | null; fato: string; resumo?: string }

/** [publica, emDia, formato, completo, índice do tema, "tce", fatos] */
export type Notas = [number | null, number | null, number | null, number | null, number | null, string, Fatos?];
type Fatos = [number | null, string, string, string, number | null];

export const PERGUNTAS = ["Publica todo mês?", "Está em dia?", "Dá para baixar?", "Vem completo?"] as const;
export const ROTULO: Record<Nivel, string> = { sim: "Sim", parte: "Em parte", nao: "Não" };

/** As letras: a mesma regra de indice_site.py (letra), com a cor do mapa. */
export const LETRAS = [
  { l: "A", de: 90, nome: "90 a 100 pontos", cor: "#0a4a29", tx: "#ffffff" },
  { l: "B", de: 75, nome: "75 a 89", cor: "#3d8f5f", tx: "#ffffff" },
  { l: "C", de: 50, nome: "50 a 74", cor: "#9fd0b0", tx: "#191919" },
  { l: "D", de: 0, nome: "abaixo de 50", cor: "#d8ecdd", tx: "#191919" },
] as const;
export const MENOS = "−";
export const COR_BARREIRA = "#a8461f";
export const COR_SEM_NOTA = "#d9d1bf";
/** A letra de um índice: qualquer barreira põe o "−"; pedir o CPF também desce uma letra. "" sem índice. */
export function letraDe(indice: number | null, barreiras: string[]): string {
  if (indice === null) return "";
  let i = LETRAS.findIndex((f) => indice >= f.de);
  if (barreiras.includes("cpf")) i = Math.min(i + 1, LETRAS.length - 1);
  return LETRAS[i].l + (barreiras.length ? MENOS : "");
}
/** A cor e a cor do texto do selo de uma letra ("B−" usa a de "B"). */
export function estiloLetra(letra: string): string {
  const f = LETRAS.find((x) => x.l === letra.replace(MENOS, ""));
  return f ? `--cor:${f.cor};--tx:${f.tx}` : `--cor:${COR_SEM_NOTA};--tx:#191919`;
}

const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const mesCurto = (am: string) => {
  const [a, m] = am.split("-").map(Number);
  return a && m ? `${MESES[m - 1]}/${a}` : "";
};
const COLUNA: Record<string, string> = {
  bruto: "o bruto",
  liquido: "o líquido",
  lotacao: "a lotação",
  vinculo: "o vínculo",
  verbas_separadas: "o 13º à parte",
};
const COLUNA_LONGA: Record<string, string> = {
  bruto: "o salário bruto",
  liquido: "o salário líquido",
  lotacao: "onde a pessoa trabalha",
  vinculo: "o tipo de vínculo",
  verbas_separadas: "o 13º e as férias à parte",
};
export const juntar = (xs: string[]) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} e ${xs[xs.length - 1]}`);

export function respostas(t: Notas): Resposta[] {
  const [publica, emDia, formato, completo, , fonte, fatos] = t;
  const [meses, ultimo, fmt, faltam, itens] = fatos ?? [null, "", "", "", null];
  const q = PERGUNTAS;

  // Publica todo mês? Quantos dos últimos 12 meses vieram com valor.
  let r1: Resposta = { pergunta: q[0], nivel: null, fato: "não medimos" };
  const m = meses ?? (publica !== null ? Math.round((publica * 12) / 100) : null);
  if (m !== null) {
    r1 = m >= 12 ? { pergunta: q[0], nivel: "sim", fato: "12 de 12 meses" }
      : m >= 6 ? { pergunta: q[0], nivel: "parte", fato: `${m} de 12 meses` }
      : { pergunta: q[0], nivel: "nao", fato: `${m} de 12 meses`, resumo: m === 0 ? "não publicou nenhum dos últimos 12 meses" : `publicou só ${m} dos últimos 12 meses` };
  }

  // Está em dia? Até 1 mês de atraso é em dia; 2 ou 3, atrasado; mais, parado.
  let r2: Resposta = { pergunta: q[1], nivel: null, fato: "não medimos" };
  if (emDia !== null) {
    const nivel: Nivel = emDia >= 100 ? "sim" : emDia >= 50 ? "parte" : "nao";
    const quando = mesCurto(ultimo);
    r2 = { pergunta: q[1], nivel, fato: quando ? `até ${quando}` : "" };
    if (nivel === "nao") r2.resumo = quando ? `parou de publicar em ${quando}` : "está atrasada";
  }

  // Dá para baixar? O formato em que o nosso programa conseguiu ler.
  let r3: Resposta = { pergunta: q[2], nivel: null, fato: "não medimos" };
  if (fonte === "tce") r3 = { pergunta: q[2], nivel: null, fato: "lemos a do Tribunal de Contas" };
  else if (fmt === "aberto") r3 = { pergunta: q[2], nivel: "sim", fato: "tem arquivo" };
  else if (fmt === "api") r3 = { pergunta: q[2], nivel: "parte", fato: "sem botão de baixar" };
  else if (fmt === "tabela") r3 = { pergunta: q[2], nivel: "parte", fato: "só tabela na tela" };
  else if (fmt.startsWith("pdf")) r3 = { pergunta: q[2], nivel: "nao", fato: fmt === "pdf-imagem" ? "PDF escaneado" : "só PDF", resumo: "só publica em PDF" };
  else if (formato !== null) r3 = { pergunta: q[2], nivel: formato >= 100 ? "sim" : formato >= 75 ? "parte" : "nao", fato: "" };

  // Vem completo? O que falta do que conferimos (bruto, líquido e, onde dá, lotação, vínculo, 13º e férias).
  let r4: Resposta = { pergunta: q[3], nivel: null, fato: "não medimos" };
  if (completo !== null) {
    const falta = (faltam ?? "").split(";").filter(Boolean);
    if (!falta.length) r4 = { pergunta: q[3], nivel: "sim", fato: itens === 2 ? "bruto e líquido" : "tudo o que conferimos" };
    else {
      const nivel: Nivel = completo >= 50 ? "parte" : "nao";
      r4 = { pergunta: q[3], nivel, fato: `falta ${juntar(falta.map((c) => COLUNA[c] ?? c))}` };
      if (nivel === "nao") r4.resumo = `não traz ${juntar(falta.map((c) => COLUNA_LONGA[c] ?? c))}`;
    }
  }
  return [r1, r2, r3, r4];
}
