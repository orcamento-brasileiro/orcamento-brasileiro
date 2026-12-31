/**
 * Listas longas dentro dos assuntos das páginas de cidade e de estado: mostram as 5 primeiras linhas e um botão
 * "Ver todas…", que abre o resto (e volta com "Mostrar menos"). Sem JavaScript, a lista aparece inteira.
 *
 * Com mais de 40 linhas (São Paulo tem 1.606 escolas), abrir tudo de uma vez faria uma página sem fim: o botão mostra mais 20
 * de cada vez, diz quantas já aparecem e um campo procura pelo nome.
 *
 * Para usar, marque a lista com `data-lista-longa` e o texto do botão, com {n} no lugar do total:
 * `<ol data-lista-longa="Ver os {n} que mais devem">`. As linhas são os <li> ou as linhas de tabela
 * (`[role="row"]`, sem o cabeçalho `.cab`). Lista com menos de 9 linhas fica inteira: esconder uma ou duas não ajuda.
 * Roda no carregamento (components/Bloco.astro e cidade/partes/Detalhe.astro) e depois de redesenhar uma parte ao trocar de ano
 * (lib/troca-de-ano.ts). Para mostrar uma linha escondida (components/BuscaNomes.astro), dispare `mostrar-linha` nela.
 */
const MOSTRA = 5;
const A_PARTIR_DE = 9;
const GRANDE = 40;
const POR_VEZ = 20;
const semAcento = (t: string) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
const conta = (n: number) => n.toLocaleString("pt-BR");

export function cortarListas(raiz: ParentNode = document) {
  raiz.querySelectorAll<HTMLElement>("[data-lista-longa]").forEach((lista) => {
    if (lista.dataset.cortada) return;
    const linhas = ([...lista.children] as HTMLElement[]).filter((f) => f.matches("li, [role='row']:not(.cab)"));
    // `data-mostra` (os cartões): quantas linhas ficam à vista; corta só se sobrarem pelo menos 4.
    const mostra = Number(lista.dataset.mostra) || MOSTRA;
    if (linhas.length < (lista.dataset.mostra ? mostra + 4 : A_PARTIR_DE)) return;
    lista.dataset.cortada = "sim";
    const grande = linhas.length > GRANDE, total = conta(linhas.length);
    const rotulo = (lista.dataset.listaLonga ?? "Ver todas as {n}").replace("{n}", total);
    let limite = mostra, termo = "";
    const pedidas = new Set<HTMLElement>();   // as que a busca da página pediu para ver

    const novo = (texto = "") => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "ver-todas";
      b.textContent = texto;
      return b;
    };
    const mais = novo(), menos = novo("Mostrar menos");
    const pe = document.createElement("div"), aviso = document.createElement("p");
    pe.className = "lista-pe";
    aviso.className = "lista-conta";
    aviso.setAttribute("aria-live", "polite");
    pe.append(...(grande ? [aviso] : []), mais, menos);
    lista.after(pe);

    const desenhar = () => {
      const servem = termo ? linhas.filter((l) => semAcento(l.textContent ?? "").includes(termo)) : linhas;
      const vistas = new Set(servem.slice(0, limite));
      if (!termo) pedidas.forEach((l) => vistas.add(l));
      linhas.forEach((l) => l.classList.toggle("lista-oculta", !vistas.has(l)));
      const faltam = servem.length - Math.min(limite, servem.length);
      mais.hidden = faltam <= 0;
      mais.textContent = grande ? `Mostrar mais ${Math.min(POR_VEZ, faltam)}` : rotulo;
      menos.hidden = !!termo || limite <= mostra;
      aviso.textContent = !servem.length ? "Nenhum nome encontrado nesta lista."
        : termo ? `${conta(servem.length)} ${servem.length === 1 ? "encontrado" : "encontrados"} de ${total}.` : `Aparecem ${conta(vistas.size)} de ${total}.`;
    };
    mais.addEventListener("click", () => { limite = grande ? limite + POR_VEZ : linhas.length; desenhar(); });
    menos.addEventListener("click", () => {
      // Quem estava no fim da lista aberta continua vendo o botão, e não o assunto seguinte.
      const antes = pe.getBoundingClientRect().top;
      limite = mostra;
      pedidas.clear();
      desenhar();
      scrollBy({ top: pe.getBoundingClientRect().top - antes, behavior: "instant" });
      mais.focus({ preventScroll: true });
    });
    lista.addEventListener("mostrar-linha", (e) => {
      pedidas.add(e.target as HTMLElement);
      if (campo) campo.value = "";
      termo = "";
      desenhar();
    });
    let campo: HTMLInputElement | undefined;
    if (grande) {
      const caixa = document.createElement("label"), nome = document.createElement("span");
      caixa.className = "lista-busca";
      nome.textContent = `Procure entre os ${total} nomes`;
      campo = document.createElement("input");
      campo.type = "search";
      campo.autocomplete = "off";
      campo.addEventListener("input", () => {
        termo = semAcento(campo!.value.trim());
        limite = termo ? POR_VEZ : mostra;
        desenhar();
      });
      caixa.append(nome, campo);
      lista.before(caixa);
    }
    desenhar();
  });
}
