/**
 * As linhas da pergunta "Dá para ver a nota do que foi comprado?" (components/gasto/EmendasNotas.astro) em HTML. Usadas na
 * montagem da página e no navegador, quando se pede a lista inteira: por isso, sem nenhum dado importado aqui.
 */
import { moedaCurta, nomeDoCadastro } from "./formato";

/** repasse, relatório (0 = mais de um), título, autor (índice), ano da emenda, valor, valor com pagamento informado,
 *  cita nota fiscal (1/0), quantos receberam, os que mais receberam: [nome, CNPJ, valor, "nota 371"] */
export type LinhaCom = [number, number, string, number, number, number, number, number, number, [string, string, number, string][]];
/** repasse, relatório, título, autor (índice), ano da emenda, valor, motivo, mês em que foi pago ("2026-05") */
export type LinhaSem = [number, number, string, number, number, number, "vazio" | "antigo" | "elaborando" | "sem" | "prazo", string];
export type Autores = Record<number, [string, string]>;

const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!);
const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
const FORA = '<svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true"><path d="M7 3H3v14h14v-4M11 3h6v6M17 3l-8 8" fill="none" stroke="currentColor" stroke-width="2"></path></svg>';

/** A página do repasse no Transferegov, direto no relatório quando há um só. */
export const enderecoRepasse = (repasse: number, relatorio: number) =>
  `https://especiais.transferegov.sistema.gov.br/transferencia-especial/plano-acao/detalhe/${repasse}/relatorio-gestao${relatorio ? `/detalhe/${relatorio}` : ""}`;

/** "POTTENCIAL VEICULOS ESPECIAIS LTDA - EPP" → "Pottencial Veiculos Especiais". O MEI novo vem com o começo do CNPJ na frente do nome. */
export function nomeEmpresa(nome: string): string {
  const curto = nome.trim().replace(/^\d{2}\.\d{3}\.\d{3}\s+/, "")
    .replace(/(?:[\s,.-]+(?:ltda|eireli|epp|me|s[./]?\s?a|slu|em recupera[cç][aã]o judicial)\.?)+$/i, "").trim();
  if (!curto) return "Microempreendedor individual";
  if (curto !== curto.toUpperCase()) return curto;
  // "DCCO", "CRP", "B&F": sem vogal, ou com três consoantes no começo, é sigla.
  return nomeDoCadastro(curto).split(" ").map((p, i) => (i > 0 && /^(em|com|para|por|na|no)$/i.test(p) ? p.toLowerCase()
    : p.length <= 5 && (/^[^aeiouyáéíóúâêôãõà]+$/i.test(p) || /^[b-df-hj-np-tv-xz]{3}/i.test(p)) ? p.toUpperCase() : p)).join(" ");
}

const cabeca = (titulo: string, valor: number, [nome, cargo]: [string, string], ano: number) =>
  `<div class="pn-cab"><h5>${esc(titulo || "Sem descrição do que seria feito")}</h5><strong>${moedaCurta(valor)}</strong></div>`
  + `<p class="pn-quem">${nome ? `${esc(nome)}${cargo ? "," : ""} ` : ""}<span>${[cargo, ano].filter(Boolean).join(" · ")}</span></p>`;

export function linhaCom(l: LinhaCom, autores: Autores): string {
  const [repasse, relatorio, titulo, autor, ano, valor, informado, nota, quantos, quem] = l;
  const parte = valor > 0 ? Math.max(0, Math.min(1, informado / valor)) : 0, tudo = parte >= 0.995;
  const ver = nota ? "Ver notas e contratos" : "Ver documentos";
  return `<li>${cabeca(titulo, valor, autores[autor] ?? ["", ""], ano)}`
    + `<div class="pn-barra" aria-hidden="true"><i style="width:${(100 * parte).toFixed(1)}%"></i></div>`
    + `<p class="pn-parte">${tudo ? `Todo o valor já tem pagamento informado${informado > valor * 1.05 ? `. Ao todo, a prefeitura informou ${moedaCurta(informado)}, mais que o repasse` : ""}` : `${moedaCurta(informado)} com pagamento informado`}</p>`
    + `<ul class="pn-empresas">${quem.map(([n, , v, docs]) => `<li><span>${esc(nomeEmpresa(n))} <small>${esc(docs)}</small></span><strong>${moedaCurta(v)}</strong></li>`).join("")}`
    + `${quantos > quem.length ? `<li class="pn-mais">E mais ${(quantos - quem.length).toLocaleString("pt-BR")}</li>` : ""}</ul>`
    + `<p class="pn-ver"><a href="${enderecoRepasse(repasse, relatorio)}" target="_blank" rel="noopener" aria-label="${ver}: ${esc(titulo)} (abre o Transferegov)"><span>${ver}</span>${FORA}</a></p></li>`;
}

/** O relatório vence em 30 de junho do ano seguinte ao do repasse. A norma é de janeiro de 2024: o que é de antes teve até 2025. */
const anoDoPrazo = (ano: number) => Math.max(ano + 1, 2025);
function porque(motivo: LinhaSem[6], pago: string): string {
  const [ano, mes] = pago.split("-").map(Number), prazo = `30 de junho de ${anoDoPrazo(ano)}`;
  switch (motivo) {
    case "vazio": return "O relatório da prefeitura não informa nenhum pagamento.";
    case "antigo": return "O relatório é do modelo antigo, sem a lista de pagamentos.";
    case "elaborando": return `O relatório começou a ser feito, mas não está pronto. O prazo era ${prazo}.`;
    case "sem": return `A prefeitura não enviou o relatório. O prazo era ${prazo}.`;
    case "prazo": return `Pago em ${MESES[mes - 1]} de ${ano}. O relatório pode ser enviado até ${prazo}.`;
  }
}
export function linhaSem(l: LinhaSem, autores: Autores): string {
  const [, , titulo, autor, ano, valor, motivo, pago] = l;
  return `<li>${cabeca(titulo, valor, autores[autor] ?? ["", ""], ano)}<p class="pn-parte">${porque(motivo, pago)}</p></li>`;
}
