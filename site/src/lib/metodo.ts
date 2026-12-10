/**
 * "Como lemos este número": dentro de um assunto das páginas de cidade e de estado, a explicação de como a conta
 * foi feita, o "o que esta conta não diz" e a fonte ficam recolhidos no fim do bloco, para o dado ficar à frente.
 *
 * Trabalha no HTML já montado, sem mexer nos componentes: tira os <p class="menor">, os <div class="nao-diz"> e a
 * parte "Fonte: …" dos <p class="fonte">. Um <p class="menor"> que traz dado (não explicação) leva `data-dado` e fica.
 * Usado por components/Bloco.astro (no build) e por lib/ficha-html.ts (no build e no navegador, ao trocar de ano).
 */

const ABRE = /<(p|div)\b([^>]*)>/g;

/** Onde termina o elemento que começa em `inicio` (a posição logo depois do fechamento), contando os aninhados. */
export function fim(html: string, tag: string, inicio: number): number {
  const re = new RegExp(`<(/?)${tag}\\b[^>]*>`, "g");
  re.lastIndex = inicio;
  let nivel = 0;
  for (let m = re.exec(html); m; m = re.exec(html)) {
    nivel += m[1] ? -1 : 1;
    if (nivel === 0) return re.lastIndex;
  }
  return html.length;
}

const classes = (atributos: string) => (/\bclass="([^"]*)"/.exec(atributos)?.[1] ?? "").split(/\s+/);

/** Separa do HTML os trechos de método. Devolve o HTML sem eles e os trechos, na ordem em que apareciam. */
export function separarMetodo(html: string): { html: string; metodo: string[] } {
  const metodo: string[] = [];
  let saida = "", ultimo = 0;
  ABRE.lastIndex = 0;
  for (let m = ABRE.exec(html); m; m = ABRE.exec(html)) {
    const [abertura, tag, atributos] = m;
    const c = classes(atributos);
    const explica = (tag === "p" && c.includes("menor") && !/\bdata-dado\b/.test(atributos)) || (tag === "div" && c.includes("nao-diz"));
    const fonte = tag === "p" && c.includes("fonte");
    if (!explica && !fonte) continue;
    const ate = fim(html, tag, m.index);
    const elemento = html.slice(m.index, ate);
    let fica = "";
    if (fonte) {
      // "Ver todos os contratos → · Fonte: PNCP": o link fica à vista; só a fonte vai para o fim.
      const dentro = elemento.slice(abertura.length, -"</p>".length);
      const onde = dentro.search(/Fontes?:/);
      if (onde < 0) continue;
      const antes = dentro.slice(0, onde).replace(/(\s|·|&middot;)+$/, "");
      if (antes.trim()) fica = `${abertura}${antes}</p>`;
      metodo.push(`${abertura}${dentro.slice(onde)}</p>`);
    } else {
      metodo.push(elemento);
    }
    saida += html.slice(ultimo, m.index) + fica;
    ultimo = ate;
    ABRE.lastIndex = ate;
  }
  return { html: saida + html.slice(ultimo), metodo };
}

/** O <details> recolhido com os trechos; vazio se não há nenhum. */
export function metodoHtml(trechos: string[]): string {
  if (!trechos.length) return "";
  return `<details class="metodo"><summary><span>Como lemos este número</span><svg aria-hidden="true" width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M2 4l4 4 4-4"></path></svg></summary><div class="metodo-corpo">${trechos.join("")}</div></details>`;
}

/** O HTML com os trechos de método recolhidos no fim. */
export function recolherMetodo(html: string): string {
  const { html: resto, metodo } = separarMetodo(html);
  return resto + metodoHtml(metodo);
}
