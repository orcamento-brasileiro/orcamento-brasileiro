// Os desenhos do aplicativo: traço escuro por cima de uma mancha de cor um pouco fora do lugar, como em impressão de jornal.
// Cada assunto tem a mesma cor e o mesmo desenho na cidade, no estado e no governo federal.
import { BANDEIRAS } from "./dados.js";

const COR = { amarelo: "#ffd84d", verde: "#9bd1ae", azul: "#a9cbee", coral: "#f6b79c" };
/** [cor, a forma que recebe a mancha, o resto do traço] */
const ICONES = {
  saude: ["coral", '<rect x="4" y="10" width="24" height="17" rx="2"/>', '<path d="M11.5 10V6.5h9V10M16 14.5v8M12 18.5h8"/>'],
  educacao: ["azul", '<path d="M16 9C13 6.5 9 6 4 6.5v18c5-.5 9 0 12 2.5 3-2.5 7-3 12-2.5v-18C23 6 19 6.5 16 9z"/>', '<path d="M16 9v18M8 12c1.5 0 3 .2 4.5.8M8 17c1.5 0 3 .2 4.5.8M24 12c-1.5 0-3 .2-4.5.8M24 17c-1.5 0-3 .2-4.5.8"/>'],
  obras: ["amarelo", '<path d="M13.5 5h5l5.5 21H8z"/>', '<path d="M4 26h24M11.6 12h8.8M9.9 19h12.2"/>'],
  emendas: ["verde", '<path d="M16 29s10-8.5 10-16a10 10 0 1 0-20 0c0 7.5 10 16 10 16z"/>', '<path d="M18.7 10.6c-.6-1-1.6-1.4-2.7-1.4-1.5 0-2.7.8-2.7 2s1 1.7 2.7 2 2.9.8 2.9 2.1-1.3 2-2.9 2c-1.3 0-2.3-.5-2.9-1.6M16 7.5v1.7M16 17.3V19"/>'],
  salarios: ["azul", '<rect x="6" y="9" width="20" height="19" rx="2"/>', '<path d="M13 9V4.5h6V9M10.5 24.5c.6-2.8 2.8-4.3 5.5-4.3s4.9 1.5 5.5 4.3"/><circle cx="16" cy="16" r="2.8"/>'],
  impostos: ["amarelo", '<path d="M7 4h18v24l-3-2.2-3 2.2-3-2.2-3 2.2-3-2.2L7 28z"/>', '<path d="M11.5 10h9M11.5 15h9M11.5 20h5"/>'],
  compras: ["coral", '<path d="M16 4l11.5 5.5v13L16 28 4.5 22.5v-13z"/>', '<path d="M4.5 9.5L16 15l11.5-5.5M16 15v13M10 6.9l11.5 5.5v4"/>'],
  contas: ["amarelo", '<path d="M7 9l-4.5 9h9zM25 9l-4.5 9h9z"/>', '<path d="M16 5v22M10 27h12M7 9h18"/>'],
};
const TRACO = 'fill="none" stroke="#191919" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"';

export const desenho = (assunto) => {
  const [cor, forma, resto] = ICONES[assunto];
  return `<svg class="desenho" width="36" height="36" viewBox="0 0 34 34" aria-hidden="true"><g fill="${COR[cor]}" transform="translate(2.5 2)">${forma}</g><g ${TRACO}>${forma}${resto}</g></svg>`;
};

// Os desenhos das áreas do gasto, dentro das faixas coloridas da pilha: a mancha é branca.
const AREAS = {
  10: ICONES.saude, 12: ICONES.educacao, 15: ICONES.obras,
  17: ["", '<path d="M16 4c5 6.5 8.5 11 8.5 15a8.5 8.5 0 0 1-17 0C7.5 15 11 10.5 16 4z"/>', '<path d="M12 20a4 4 0 0 0 4 4"/>'],
  "04": ["", '<path d="M5 13l11-7 11 7v13H5z"/>', '<path d="M3 13h26M10 13v13M16 13v13M22 13v13"/>'],
  "09": ["", '<circle cx="14" cy="8" r="4"/><path d="M7 28v-8a7 7 0 0 1 14 0v8z"/>', '<path d="M26 28V18a2.5 2.5 0 0 0-5 0"/>'],
  "08": ["", '<path d="M16 27S5 20 5 12.5A5.5 5.5 0 0 1 16 11a5.5 5.5 0 0 1 11 1.5C27 20 16 27 16 27z"/>', ""],
  26: ["", '<rect x="6" y="5" width="20" height="19" rx="3"/>', '<path d="M6 15h20M10 24v3.5M22 24v3.5M10.5 19.5h.01M21.5 19.5h.01"/>'],
  28: ["", '<path d="M7 4h18v24H7z"/>', '<path d="M11.5 10h9M11.5 15h9M11.5 20h5"/>'],
  "06": ["", '<path d="M16 4l10 4v7c0 6-4 10.5-10 13C10 25.5 6 21 6 15V8z"/>', '<path d="M11.5 15.5l3.200 3.200 5.800-6"/>'],
  outras: ["", '<circle cx="16" cy="16" r="11"/>', '<path d="M11 16h.01M16 16h.01M21 16h.01" stroke-width="3"/>'],
};
const branco = ([, forma, resto], classe = "desenho") => `<svg class="${classe}" width="36" height="36" viewBox="0 0 34 34" aria-hidden="true"><g fill="#fff" fill-opacity=".75" transform="translate(2.5 2)">${forma}</g><g ${TRACO}>${forma}${resto}</g></svg>`;
export const desenhoDaArea = (cod) => branco(AREAS[cod] ?? AREAS["04"]);

const LUGARES = {
  posto: ICONES.saude,
  urgencia: ["coral", '<path d="M8 27V13a8 8 0 0 1 16 0v14z"/>', '<path d="M4 27h24M16 1.5v1M4 8l1 .6M28 8l-1 .6M16 12.5v8M12 16.5h8"/>'],
  hospital: ["coral", '<path d="M6 6h20v22H6z"/>', '<path d="M16 9.5v7M12.5 13h7M13 28v-6.5h6V28"/>'],
  ambulancia: ["coral", '<path d="M3 9h16v15H3zM19 14h6l4 5v5H19z"/>', '<path d="M11 12.5v6M8 15.5h6"/><circle cx="9" cy="25" r="2.5" fill="#fff"/><circle cx="23" cy="25" r="2.5" fill="#fff"/>'],
};
export const desenhoDoLugar = (tipo) => branco(LUGARES[tipo]).replace('fill="#fff" fill-opacity=".75"', `fill="${COR.coral}"`);

/** Uma cidade pequena: casa, escola, prefeitura, posto de saúde e um ipê. Aparece nas boas-vindas. */
const mancha = (cor, formas) => `<g fill="${COR[cor]}" transform="translate(4 3)">${formas}</g>`;
const CASA = '<path d="M12 78l22-19 22 19v36H12z"/>', ESCOLA = '<path d="M68 70h62v44H68z"/>', PREFEITURA = '<path d="M146 64l37-20 37 20v50h-74z"/>',
  POSTO = '<path d="M236 72h50v42h-50z"/>', COPA = '<path d="M306 84c-9 0-14-6-13-13-5-6-1-15 6-16 2-9 14-12 20-5 9-2 16 6 13 14 5 8-1 18-10 18-4 4-11 5-16 2z"/>';
export const CIDADEZINHA = `<svg class="cidadezinha" viewBox="0 0 344 124" aria-hidden="true">
  ${mancha("coral", CASA)}${mancha("azul", ESCOLA)}${mancha("verde", PREFEITURA)}${mancha("coral", POSTO)}${mancha("amarelo", COPA)}
  <g ${TRACO}>${CASA}${ESCOLA}${PREFEITURA}${POSTO}${COPA}
    <path d="M2 114h340M22 114V92h11v22M40 90h9v9h-9zM40 94.5h9M44.5 90v9M46 65v-8h6v13"/>
    <path d="M92 114V94h14v20M76 78h8v8h-8zM114 78h8v8h-8zM76 94h8v8h-8zM114 94h8v8h-8zM93 82h12v-5H93zM64 70h70"/>
    <path d="M142 64h82M156 72v36M170 72v36M196 72v36M210 72v36M176 114V84h14v30M150 108h66M183 44V20M183 20h22v14h-22"/>
    <path d="M261 78v14M254 85h14M254 114V99h14v15M232 72h58"/><path d="M312 114V74M312 92l8-8M312 86l-7-7"/>
  </g></svg>`;

/** Sem bandeira guardada, entra uma casinha no lugar, do mesmo tamanho. */
const CASINHA = `<svg viewBox="0 0 72 50" aria-hidden="true"><g fill="${COR.verde}" transform="translate(2.5 2)"><path d="M22 22l14-11 14 11v18H22z"/></g><g ${TRACO}><path d="M22 22l14-11 14 11v18H22zM12 40h48M32 40V29h8v11"/></g></svg>`;

/** A bandeira do lugar. As dos estados e do Brasil vêm no aplicativo; a da cidade vem dos nossos dados e pode não existir. */
export const bandeira = (lugar, c) => `<span class="bandeira"><img src="${lugar === "uniao" ? "./bandeiras/br.webp" : lugar === "estado" ? `./bandeiras/${c.uf.toLowerCase()}.webp` : `${BANDEIRAS}/${c.ibge}.webp`}" alt="" decoding="async"></span>`;
addEventListener("error", (e) => { if (e.target.closest?.(".bandeira")) e.target.closest(".bandeira").outerHTML = `<span class="bandeira sem">${CASINHA}</span>`; }, true);
