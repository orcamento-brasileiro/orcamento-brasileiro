/**
 * A escolha do ano na página da cidade (components/cidade/partes/Detalhe.astro, com `anos`). Baixa as contas do ano
 * escolhido (lib/troca-de-ano.ts) e redesenha as perguntas que dependem dele com as mesmas funções do build. O ano vai para o
 * endereço (?ano=2018). As outras perguntas não têm escolha de ano e continuam com o dado mais recente.
 * Só é baixado quando a pessoa escolhe um ano.
 */
import { arrumar } from "./detalhe-html";
import { areasCartaoHtml, destaquesHtml, inssCartaoHtml, naturezaCartaoHtml, receitasCartaoHtml, type Contexto } from "./ficha-html";
import { cortarListas } from "./listas";
import { arquivoDoAno, type BaseDaPagina } from "./troca-de-ano";

const dentro = (cod: string, titulo: string) => (ctx: Contexto) => destaquesHtml({ ...ctx, destaques: [{ cod, titulo }] });
/** A pergunta (o id) → o HTML dela num ano. Usada também no build, em cidade/partes/Assunto.astro. */
export const DO_ANO: Record<string, (ctx: Contexto) => string> = {
  "dentro-saude": dentro("10", "Saúde"), "dentro-educacao": dentro("12", "Educação"),
  areas: areasCartaoHtml, "com-o-que": naturezaCartaoHtml, receitas: receitasCartaoHtml, beneficios: inssCartaoHtml,
};

const originais = new Map<string, [string, string]>();
let vez = 0;

export async function mostrarAno(ano: number, base: BaseDaPagina, escolha?: HTMLElement) {
  const minha = ++vez;
  const perguntas = [...document.querySelectorAll<HTMLElement>("[data-do-ano]")];
  const partes = perguntas.map((el) => ({ el, resposta: el.querySelector<HTMLElement>("[data-resposta]")!, corpo: el.querySelector<HTMLElement>(":scope > .corpo")! }));
  for (const { el, resposta, corpo } of partes) if (!originais.has(el.id)) originais.set(el.id, [resposta.innerHTML, corpo.innerHTML]);

  let ctx: Contexto | null = null, falhou = "";
  if (ano !== base.padrao) {
    const arq = await arquivoDoAno(ano, base.grupo);
    if (minha !== vez) return;   // a pessoa já escolheu outro ano
    const ficha = arq?.entes[String(base.ibge)];
    if (arq && ficha) ctx = { ...base, ano, ficha, pacote: arq };
    else { falhou = arq ? `Não temos as contas de ${ano}, por partes.` : `Não deu para carregar ${ano}. Tente de novo.`; ano = base.padrao; }
  }
  const antes = escolha?.getBoundingClientRect().top ?? 0;
  for (const { el, resposta, corpo } of partes) {
    el.classList.toggle("outro-ano", !!ctx);
    if (!ctx) [resposta.innerHTML, corpo.innerHTML] = originais.get(el.id)!;
    else {
      const x = arrumar(DO_ANO[el.id](ctx), base.nome);
      resposta.innerHTML = x.resposta || (x.corpo ? "" : `<p>Esse dado não existe para ${ano}.</p>`);
      corpo.innerHTML = x.corpo + x.metodo;
    }
    cortarListas(corpo);
    el.querySelector<HTMLSelectElement>("select")!.value = String(ano);
    const aviso = el.querySelector<HTMLElement>("[data-aviso-ano]")!;
    aviso.textContent = falhou; aviso.hidden = !falhou;
  }
  // As perguntas de cima mudaram de tamanho: a que a pessoa está lendo fica no mesmo lugar da tela.
  if (escolha) scrollBy({ top: escolha.getBoundingClientRect().top - antes, behavior: "instant" });
  const url = new URL(location.href);
  if (ano === base.padrao) url.searchParams.delete("ano"); else url.searchParams.set("ano", String(ano));
  history.replaceState(history.state, "", url);
}
