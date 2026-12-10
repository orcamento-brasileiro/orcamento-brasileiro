/**
 * Listas longas dentro dos assuntos das páginas de cidade e de estado: mostram as 5 primeiras linhas e um botão
 * "Ver todas…", que abre o resto (e volta com "Mostrar menos"). Sem JavaScript, a lista aparece inteira.
 *
 * Para usar, marque a lista com `data-lista-longa` e o texto do botão, com {n} no lugar do total:
 * `<ol data-lista-longa="Ver os {n} que mais devem">`. As linhas são os <li> ou as linhas de tabela
 * (`[role="row"]`, sem o cabeçalho `.cab`). Lista com menos de 9 linhas fica inteira: esconder uma ou duas não ajuda.
 * Roda no carregamento (components/Bloco.astro) e depois de redesenhar uma parte ao trocar de ano (lib/troca-de-ano.ts).
 */
const MOSTRA = 5;
const A_PARTIR_DE = 9;

export function cortarListas(raiz: ParentNode = document) {
  raiz.querySelectorAll<HTMLElement>("[data-lista-longa]").forEach((lista) => {
    if (lista.dataset.cortada) return;
    const linhas = ([...lista.children] as HTMLElement[]).filter((f) => f.matches("li, [role='row']:not(.cab)"));
    // `data-mostra` (os cartões): quantas linhas ficam à vista; corta só se sobrarem pelo menos 4.
    const mostra = Number(lista.dataset.mostra) || MOSTRA;
    if (linhas.length < (lista.dataset.mostra ? mostra + 4 : A_PARTIR_DE)) return;
    lista.dataset.cortada = "sim";
    const resto = linhas.slice(mostra);
    const rotulo = (lista.dataset.listaLonga ?? "Ver todas as {n}").replace("{n}", linhas.length.toLocaleString("pt-BR"));
    const botao = document.createElement("button");
    botao.type = "button";
    botao.className = "ver-todas";
    const mostrar = (todas: boolean) => {
      resto.forEach((l) => l.classList.toggle("lista-oculta", !todas));
      botao.textContent = todas ? "Mostrar menos" : rotulo;
      botao.setAttribute("aria-expanded", String(todas));
    };
    botao.addEventListener("click", () => mostrar(botao.getAttribute("aria-expanded") !== "true"));
    mostrar(false);
    lista.after(botao);
  });
}
