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
  "01": ["", '<path d="M5 24a11 11 0 0 1 22 0z"/>', '<path d="M2.5 28h27M10.5 24a5.500 5.500 0 0 1 11 0M16 13V6.500M16 6.500h5v3h-5"/>'],
  "02": ICONES.contas,
  "03": ["", '<path d="M7 4h13l5 5v19H7z"/>', '<path d="M20 4v5h5M11 14h10M11 19h10M11 24h5"/>'],
  "07": ["", '<circle cx="16" cy="16" r="11"/>', '<path d="M5 16h22M16 5c4 3.500 5 7 5 11s-1 7.500-5 11c-4-3.500-5-7-5-11s1-7.500 5-11z"/>'],
  11: ["", '<rect x="4" y="11" width="24" height="16" rx="2"/>', '<path d="M12 11V7h8v4M4 18h24M16 16.500v3"/>'],
  13: ["", '<path d="M5 7h22v10a11 11 0 0 1-22 0z"/>', '<path d="M11 13h.01M21 13h.01" stroke-width="3"/><path d="M10.500 18.500c2.800 3.600 8.200 3.600 11 0"/>'],
  14: ["", '<circle cx="12" cy="10" r="4"/><path d="M4 27v-3a8 8 0 0 1 16 0v3z"/>', '<path d="M20.500 6.300a4 4 0 0 1 0 7.400M23.500 17a8 8 0 0 1 4.500 7v3"/>'],
  16: ["", '<path d="M6 15l10-9 10 9v13H6z"/>', '<path d="M3 17.500L16 6l13 11.500M13 28v-8h6v8"/>'],
  18: ["", '<path d="M16 3c5.500 0 9 4 9 8.500S21.500 20 16 20s-9-4-9-8.500S10.500 3 16 3z"/>', '<path d="M16 29V11M16 17.500l4-4M16 14.500L12.500 11"/>'],
  19: ["", '<path d="M13 4v8L6.200 25.500A2 2 0 0 0 8 28.500h16a2 2 0 0 0 1.800-3L19 12V4z"/>', '<path d="M11 4h10M9.500 19.500h13"/>'],
  20: ["", '<path d="M16 18c0-6-4-9-11-9 0 6 4 9 11 9zM16 14c0-5.500 4-9 11-9 0 6-4 9-11 9z"/>', '<path d="M16 29V14"/>'],
  22: ["", '<path d="M4 28V14l8 5v-5l8 5v-5l8 5v9z"/>', '<path d="M10 24h.01M16 24h.01M22 24h.01" stroke-width="3"/>'],
  23: ["", '<path d="M5 13h22v15H5z"/>', '<path d="M3 13l3-8h20l3 8zM13 28v-8h6v8"/>'],
  24: ["", '<path d="M4 6h24v16H14l-6 5.500V22H4z"/>', '<path d="M10 12h12M10 16.500h7"/>'],
  25: ["", '<path d="M16 3a9 9 0 0 1 5 16.500V23H11v-3.500A9 9 0 0 1 16 3z"/>', '<path d="M12 27h8M14.500 30h3"/>'],
  27: ["", '<circle cx="16" cy="16" r="11"/>', '<path d="M16 11.500l4.300 3.100-1.600 5h-5.400l-1.600-5zM16 5v6.500M26.500 12.700l-6.200 1.900M22.500 24.900l-3.800-5.300M9.500 24.900l3.800-5.300M5.500 12.700l6.200 1.900"/>'],
  outras: ["", '<circle cx="16" cy="16" r="11"/>', '<path d="M11 16h.01M16 16h.01M21 16h.01" stroke-width="3"/>'],
};
const branco = ([, forma, resto], classe = "desenho") => `<svg class="${classe}" width="36" height="36" viewBox="0 0 34 34" aria-hidden="true"><g fill="#fff" fill-opacity=".75" transform="translate(2.5 2)">${forma}</g><g ${TRACO}>${forma}${resto}</g></svg>`;
const IGUAIS = { "05": "06", 21: "20" };
export const desenhoDaArea = (cod) => branco(AREAS[IGUAIS[cod] ?? cod] ?? AREAS["04"]);

const LUGARES = {
  posto: ICONES.saude,
  escola: ["azul", '<path d="M4 14h24v14H4z"/>', '<path d="M9 14l7-5 7 5M16 9V3h5v3h-5M13 28v-7h6v7M8.500 20h.01M23.500 20h.01"/>'],
  urgencia: ["coral", '<path d="M8 27V13a8 8 0 0 1 16 0v14z"/>', '<path d="M4 27h24M16 1.5v1M4 8l1 .6M28 8l-1 .6M16 12.5v8M12 16.5h8"/>'],
  hospital: ["coral", '<path d="M6 6h20v22H6z"/>', '<path d="M16 9.5v7M12.5 13h7M13 28v-6.5h6V28"/>'],
  ambulancia: ["coral", '<path d="M3 9h16v15H3zM19 14h6l4 5v5H19z"/>', '<path d="M11 12.5v6M8 15.5h6"/><circle cx="9" cy="25" r="2.5" fill="#fff"/><circle cx="23" cy="25" r="2.5" fill="#fff"/>'],
};
export const desenhoDoLugar = (tipo) => branco(LUGARES[tipo]).replace('fill="#fff" fill-opacity=".75"', `fill="${COR[LUGARES[tipo][0]]}"`);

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
