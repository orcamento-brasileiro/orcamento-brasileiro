// Os desenhos do aplicativo: traço escuro por cima de uma mancha clara, da cor do assunto, um pouco fora do lugar, como em impressão de jornal.
// A cor vem do estilo (--claro): cada assunto tem a mesma cor e o mesmo desenho em todas as telas.
import { BANDEIRAS } from "./dados.js";

/** [a forma que recebe a mancha, o resto do traço] */
const D = {
  maleta: ['<rect x="4" y="10" width="24" height="17" rx="2"/>', '<path d="M11.5 10V6.5h9V10M16 14.5v8M12 18.5h8"/>'],
  livro: ['<path d="M16 9C13 6.5 9 6 4 6.5v18c5-.5 9 0 12 2.5 3-2.5 7-3 12-2.5v-18C23 6 19 6.5 16 9z"/>', '<path d="M16 9v18M8 12c1.5 0 3 .2 4.5.8M8 17c1.5 0 3 .2 4.5.8M24 12c-1.5 0-3 .2-4.5.8M24 17c-1.5 0-3 .2-4.5.8"/>'],
  gota: ['<path d="M16 4c5 6.5 8.5 11 8.5 15a8.5 8.5 0 0 1-17 0C7.5 15 11 10.5 16 4z"/>', '<path d="M12 20a4 4 0 0 0 4 4"/>'],
  predio: ['<path d="M5 13l11-7 11 7v13H5z"/>', '<path d="M3 13h26M10 13v13M16 13v13M22 13v13"/>'],
  pessoa: ['<circle cx="16" cy="9" r="4.5"/><path d="M7 28v-3a9 9 0 0 1 18 0v3z"/>', ""],
  pessoas: ['<circle cx="12" cy="10" r="4"/><path d="M4 27v-3a8 8 0 0 1 16 0v3z"/>', '<path d="M20.5 6.3a4 4 0 0 1 0 7.4M23.5 17a8 8 0 0 1 4.5 7v3"/>'],
  bengala: ['<circle cx="14" cy="8" r="4"/><path d="M7 28v-8a7 7 0 0 1 14 0v8z"/>', '<path d="M26 28V18a2.5 2.5 0 0 0-5 0"/>'],
  rua: ['<path d="M12 5h8l6 22H6z"/>', '<path d="M16 9v3M16 16v3M16 23v3"/>'],
  hospital: ['<path d="M6 6h20v22H6z"/>', '<path d="M16 10v7M12.5 13.5h7M13 28v-6h6v6"/>'],
  bolo: ['<path d="M5 17h22v10H5z"/>', '<path d="M5 21c2.5 2.5 5 2.5 7.3 0 2.5 2.5 5 2.5 7.4 0 2.3 2.5 4.8 2.5 7.3 0M16 17v-6M16 7.5v-2"/>'],
  bebe: ['<circle cx="16" cy="16" r="11"/>', '<path d="M12 15h.01M20 15h.01" stroke-width="3"/><path d="M12 20c2.3 2.4 5.7 2.4 8 0M16 5c-2 1.5-1 4 1 3.5"/>'],
  casa: ['<path d="M6 14l10-8 10 8v13H6z"/>', '<path d="M3 16L16 5.5 29 16M13 27v-7h6v7"/>'],
  cama: ['<path d="M4 16h24v7H4z"/>', '<path d="M4 8v19M28 16v11M4 23h24"/><circle cx="9.5" cy="12.5" r="2.2" fill="#fff"/>'],
  empresas: ['<path d="M7 28V9h11v19zM18 15h8v13h-8z"/>', '<path d="M4 28h24M11 14h3M11 19h3M22 20h.01M22 24h.01"/>'],
  nota: ['<path d="M8 4h16v24l-4-2.5-4 2.5-4-2.5L8 28z"/>', '<path d="M12 10h8M12 15h8M12 20h4"/>'],
  moedas: ['<circle cx="12" cy="13" r="8"/><circle cx="21" cy="20" r="8"/>', '<path d="M21 16.5v7"/>'],
  entra: ['<path d="M4 14h24v13H4z"/>', '<path d="M16 4v14M11.5 13.5L16 18l4.5-4.5"/>'],
  partes: ['<circle cx="16" cy="16" r="11"/>', '<path d="M16 5v11l8.5 7"/>'],
  carta: ['<path d="M4 8h24v17H4z"/>', '<path d="M4 9l12 9 12-9"/>'],
  caderno: ['<path d="M7 5h18v23H7z"/>', '<path d="M11.5 13l2 2 4-4M11.5 21l2 2 4-4M20.5 13h1M20.5 21h1"/>'],
  escudo: ['<path d="M16 4l10 4v8c0 6.5-4.5 10.5-10 12.5C10.5 26.5 6 22.5 6 16V8z"/>', '<path d="M11.5 16l3 3 6-6"/>'],
  pasta: ['<path d="M5 11h22v15H5z"/>', '<path d="M12 11V7h8v4M5 17h22M16 15.5v3.5"/>'],
  colunas: ['<path d="M6 27V17h5v10zM13.5 27V7h5v20zM21 27V12h5v15z"/>', '<path d="M3.5 27h25"/>'],
  coracao: ['<path d="M16 27S5 20 5 12.5A5.5 5.5 0 0 1 16 11a5.5 5.5 0 0 1 11 1.5C27 20 16 27 16 27z"/>', ""],
  onibus: ['<rect x="6" y="5" width="20" height="19" rx="3"/>', '<path d="M6 15h20M10 24v3.5M22 24v3.5M10.5 19.5h.01M21.5 19.5h.01"/>'],
  torneira: ['<path d="M5 24a11 11 0 0 1 22 0z"/>', '<path d="M2.5 28h27M10.5 24a5.5 5.5 0 0 1 11 0M16 13V6.5M16 6.5h5v3h-5"/>'],
  balanca: ['<path d="M7 9l-4.5 9h9zM25 9l-4.5 9h9z"/>', '<path d="M16 5v22M10 27h12M7 9h18"/>'],
  folha: ['<path d="M7 4h13l5 5v19H7z"/>', '<path d="M20 4v5h5M11 14h10M11 19h10M11 24h5"/>'],
  mundo: ['<circle cx="16" cy="16" r="11"/>', '<path d="M5 16h22M16 5c4 3.5 5 7 5 11s-1 7.5-5 11c-4-3.5-5-7-5-11s1-7.5 5-11z"/>'],
  mascara: ['<path d="M5 7h22v10a11 11 0 0 1-22 0z"/>', '<path d="M11 13h.01M21 13h.01" stroke-width="3"/><path d="M10.5 18.5c2.8 3.6 8.2 3.6 11 0"/>'],
  arvore: ['<path d="M16 3c5.5 0 9 4 9 8.5S21.5 20 16 20s-9-4-9-8.5S10.5 3 16 3z"/>', '<path d="M16 29V11M16 17.5l4-4M16 14.5L12.5 11"/>'],
  frasco: ['<path d="M13 4v8L6.2 25.5A2 2 0 0 0 8 28.5h16a2 2 0 0 0 1.8-3L19 12V4z"/>', '<path d="M11 4h10M9.5 19.5h13"/>'],
  broto: ['<path d="M16 18c0-6-4-9-11-9 0 6 4 9 11 9zM16 14c0-5.5 4-9 11-9 0 6-4 9-11 9z"/>', '<path d="M16 29V14"/>'],
  fabrica: ['<path d="M4 28V14l8 5v-5l8 5v-5l8 5v9z"/>', '<path d="M10 24h.01M16 24h.01M22 24h.01" stroke-width="3"/>'],
  loja: ['<path d="M5 13h22v15H5z"/>', '<path d="M3 13l3-8h20l3 8zM13 28v-8h6v8"/>'],
  balao: ['<path d="M4 6h24v16H14l-6 5.5V22H4z"/>', '<path d="M10 12h12M10 16.5h7"/>'],
  luz: ['<path d="M16 3a9 9 0 0 1 5 16.5V23H11v-3.5A9 9 0 0 1 16 3z"/>', '<path d="M12 27h8M14.5 30h3"/>'],
  bola: ['<circle cx="16" cy="16" r="11"/>', '<path d="M16 11.5l4.3 3.1-1.6 5h-5.4l-1.6-5zM16 5v6.5M26.5 12.7l-6.2 1.9M22.5 24.9l-3.8-5.3M9.5 24.9l3.8-5.3M5.5 12.7l6.2 1.9"/>'],
  escola: ['<path d="M4 14h24v14H4z"/>', '<path d="M9 14l7-5 7 5M16 9V3h5v3h-5M13 28v-7h6v7M8.5 20h.01M23.5 20h.01"/>'],
  sirene: ['<path d="M8 27V13a8 8 0 0 1 16 0v14z"/>', '<path d="M4 27h24M16 1.5v1M4 8l1 .6M28 8l-1 .6M16 12.5v8M12 16.5h8"/>'],
  cone: ['<path d="M13.5 5h5l5.5 21H8z"/>', '<path d="M4 26h24M11.6 12h8.8M9.9 19h12.2"/>'],
  remedio: ['<rect x="4" y="11" width="24" height="10" rx="5"/>', '<path d="M16 11v10M20 14.5h3.5"/>'],
  seringa: ['<path d="M12.5 8.5l11 11-4 4-11-11z"/>', '<path d="M8.5 12.5l4-4M4 4l6.5 6.5M2.5 7.5l5-5M21.5 21.5L29 29M15 17l2.5-2.5M18 20l2.5-2.5"/>'],
  lixo: ['<path d="M7 10h18l-2 19H9z"/>', '<path d="M4 10h24M12.5 10V5.500h7V10M13 15l.7 9M19 15l-.7 9"/>'],
  video: ['<rect x="4" y="7" width="24" height="18" rx="3"/>', '<path d="M13.5 11.5v9l7-4.5z"/>'],
  atencao: ['<circle cx="16" cy="16" r="11"/>', '<path d="M16 10v7.5M16 21.8h.01"/>'],
};

const svg = (nome, classe = "") => { const [forma, resto] = D[nome] ?? D.moedas; return `<svg class="desenho ${classe}" viewBox="0 0 34 34" aria-hidden="true"><g class="mancha" transform="translate(2.5 2)">${forma}</g><g class="traco">${forma}${resto}</g></svg>`; };
/** O desenho com este nome, na cor da tela em que está. */
export const desenho = svg;

/** As áreas do gasto, pelo código da função no orçamento. */
const AREAS = { 10: "maleta", 12: "livro", 15: "rua", 17: "gota", "04": "predio", "09": "bengala", "08": "coracao", 26: "onibus", 28: "nota", "06": "escudo", "05": "escudo", "01": "torneira", "02": "balanca", "03": "folha", "07": "mundo", 11: "pasta", 13: "mascara", 14: "pessoas", 16: "casa", 18: "arvore", 19: "frasco", 20: "broto", 21: "broto", 22: "fabrica", 23: "loja", 24: "balao", 25: "luz", 27: "bola", outras: "moedas" };
export const desenhoDaArea = (cod) => svg(AREAS[cod] ?? "predio");
/** Os assuntos do Início, cada um com a sua cor. */
const ASSUNTOS = { saude: ["maleta", "10"], educacao: ["livro", "12"], obras: ["rua", "15"], emendas: ["carta", "emendas"], salarios: ["pessoa", "servidores"], impostos: ["nota", "geral"], compras: ["caderno", "compras"], contas: ["balanca", "28"] };
export const desenhoDoAssunto = (cod) => svg(ASSUNTOS[cod][0], `cor-${ASSUNTOS[cod][1]}`);
const LUGARES = { posto: "maleta", escola: "escola", urgencia: "sirene", hospital: "hospital" };
export const desenhoDoLugar = (tipo) => svg(LUGARES[tipo] ?? "hospital");
/** Os capítulos e as perguntas do site. */
const PERGUNTAS = {
  imposto: "nota", prefeitura: "moedas", "de-onde": "entra", impostos: "nota", receitas: "moedas", "para-onde": "partes", areas: "partes", "com-o-que": "caderno",
  saude: "maleta", "dentro-saude": "partes", "vida-longa": "bolo", "pre-natal": "bebe", "parto-longe": "casa", internacoes: "cama", postos: "hospital", "destino-saude": "empresas",
  educacao: "livro", "dentro-educacao": "partes", "destino-educacao": "empresas", "serie-certa": "caderno", faculdade: "folha", ideb: "colunas", escolas: "escola",
  ruas: "rua", saneamento: "gota", casa: "casa", internet: "mundo", trajeto: "onibus", cultura: "mascara", ambiente: "arvore",
  emendas: "carta", "emendas-apoio": "pessoas", "emendas-pagou": "empresas", "emendas-notas": "nota", "emendas-estaduais": "predio",
  servidores: "pessoa", salarios: "pessoa", pessoal: "moedas", quadro: "pessoas", previdencia: "bengala", transparencia: "folha", avisos: "atencao",
  compras: "caderno", pagamentos: "empresas", precos: "remedio", contratos: "folha", origem: "entra", "sem-licitacao": "caderno",
  "cuida-bem": "balanca", "gestao-regras": "balanca", divida: "nota", capag: "colunas", "ano-atual": "partes", "teto-fpm": "moedas", "gestao-contas": "moedas", gestao: "colunas",
  "nao-e-da-prefeitura": "predio", seguranca: "escudo", transito: "rua", beneficios: "bengala", "saiu-voltou": "moedas", ir: "nota", "federal-aqui": "predio", "estado-aqui": "predio", "obras-paradas": "cone",
  trabalho: "pasta", emprego: "pasta", contas: "balanca", "seguranca-g": "escudo", uniao: "predio", empresas: "empresas", cidades: "casa", evolucao: "colunas", dentro: "partes", teto: "balanca", pobreza: "coracao", "divida-ativa": "empresas", bndes: "loja", "nota-da-cidade": "colunas", atencao: "atencao", ibdm: "colunas",
};
/** Os assuntos do governo federal. Cada pergunta deles começa com o nome do assunto ("divida-conta") e leva o desenho dele. */
const DO_BRASIL = { carga: "nota", juros: "colunas", bc: "predio", lei: "folha", regra: "balanca", previsoes: "luz", aposentados: "bengala", "bolsa-familia": "coracao", assistencia: "coracao", politicos: "pessoas", ministerios: "predio", obras: "cone", defesa: "escudo", credito: "loja", receita: "entra", gasto: "partes", repasses: "casa" };
export const desenhoDaPergunta = (id) => { const de = id.replace(/-.*/, ""); return svg(PERGUNTAS[id] ?? DO_BRASIL[id] ?? DO_BRASIL[de] ?? PERGUNTAS[de] ?? "caderno"); };

/** Uma cidade pequena: casa, escola, prefeitura, posto de saúde e um ipê. Aparece nas boas-vindas. */
const COR = { coral: "#f9cdb9", azul: "#c3dbf3", verde: "#bfe3cd", amarelo: "#f7e2a0" }, TRACO = 'fill="none" stroke="#1d1c1a" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"';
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

/** A marca do Orçamento Brasileiro. */
export const MARCA = `<svg width="34" height="34" viewBox="0 0 132 132" aria-hidden="true"><g transform="translate(4 23)" fill="#009C3B">${[5.16, 30.96, 29.24, 24.08, 17.2, 11.18, 5.16, 0].map((y, i) => `<rect x="${i * 16}" y="${y}" width="12" height="${86 - y}" rx="2.5"/>`).join("")}<polygon points="10,43 62,9 114,43 62,77" fill="#FFDF00"/><circle cx="62" cy="43" r="20" fill="#002776"/></g></svg>`;

/** Sem bandeira guardada, entra uma casinha no lugar, do mesmo tamanho. */
const CASINHA = `<svg viewBox="0 0 72 50" aria-hidden="true"><g fill="${COR.verde}" transform="translate(2.5 2)"><path d="M22 22l14-11 14 11v18H22z"/></g><g ${TRACO}><path d="M22 22l14-11 14 11v18H22zM12 40h48M32 40V29h8v11"/></g></svg>`;

/** A bandeira do lugar. As dos estados e do Brasil vêm no aplicativo; a da cidade vem dos nossos dados e pode não existir. */
export const bandeira = (lugar, c) => `<span class="bandeira"><img src="${["uniao", "brasil"].includes(lugar) ? "./bandeiras/br.webp" : lugar === "estado" ? `./bandeiras/${c.uf.toLowerCase()}.webp` : `${BANDEIRAS}/${c.ibge}.webp`}" alt="" decoding="async"></span>`;
addEventListener("error", (e) => { if (e.target.closest?.(".bandeira")) e.target.closest(".bandeira").outerHTML = `<span class="bandeira sem">${CASINHA}</span>`; }, true);

// ---- O mapa claro no fundo ----
// O contorno do lugar, bem de leve, atrás do nome dele: a cidade; o estado, com um ponto onde ela fica; o país, com o estado um pouco mais escuro. Os contornos
// (scripts/contornos.mjs) chegam logo depois da primeira tela, para não atrasar a abertura.
let contornos = null;
const mapa = (lugar, uf, ibge) => {
  const m = lugar === "cidade" ? contornos?.mun[ibge] : lugar === "estado" ? contornos?.uf[uf] : contornos?.br;
  if (!m) return "";
  const [l, a, d] = m, aqui = contornos.mun[ibge];
  return `<svg viewBox="-3 -3 ${l + 6} ${a + 6}">${["uniao", "brasil"].includes(lugar) ? Object.entries(d).map(([k, p]) => `<path${k === uf ? ' class="aqui"' : ""} d="${p}"/>`).join("") : `<path d="${d}"/>`}${lugar === "estado" && aqui ? `<circle class="aqui" cx="${aqui[3]}" cy="${aqui[4]}" r="4.500"/>` : ""}</svg>`;
};
/** `lugar`: "cidade", "estado", "uniao" ou "brasil", que é o mesmo país; `c`, a cidade escolhida, se há uma. */
export const fundo = (lugar, c) => `<span class="fundo" data-fundo="${lugar}/${c?.uf ?? ""}/${c?.ibge ?? ""}" aria-hidden="true">${mapa(lugar, c?.uf, c?.ibge)}</span>`;
import("./contornos.json").then((m) => {
  contornos = m.default;
  document.querySelectorAll("[data-fundo]").forEach((e) => { e.innerHTML = mapa(...e.dataset.fundo.split("/")); });
}).catch(() => { /* sem o mapa, a tela é a mesma */ });
