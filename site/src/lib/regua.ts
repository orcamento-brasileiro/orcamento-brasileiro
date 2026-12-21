/**
 * A régua dos cartões do IBDM (components/gasto/IndicadorCartao.astro): onde a cidade fica entre as parecidas. Cada
 * ponto é uma cidade parecida, empilhado com as de valor perto do seu, como no estilo 2 do mock MWDenJVv1a2XTxtvX8MGeJ;
 * a cidade, a do meio e a meta são traços por cima.
 *
 * Cada coluna de pontos é um elemento só, com as bolinhas desenhadas pelo CSS (styles/cartoes.css, .cc-rg-pts), e não
 * um elemento por cidade: são 17 réguas em cada uma das 5.570 páginas de cidade, e a faixa das menores tem mais de
 * mil cidades.
 */
const COLUNAS = 80;
/** pontos na coluna mais alta; acima disso, cada ponto vale algumas cidades */
const ALTURA = 20;
/** a distância de um ponto ao de cima, em px (o mesmo em .cc-rg-pts) */
const PASSO_PX = 5.5;

export interface Rotulo { x: number; texto: string; lado: "c" | "e" | "d" }

export interface Regua {
  /** as colunas de pontos, em HTML */
  pontos: string;
  /** onde fica um valor, de 0 a 100, da esquerda para a direita */
  x: (v: number) => number;
  eixo: Rotulo[];
  /** quantas cidades, mais ou menos, cada ponto vale */
  porPonto: number;
}

/** 1, 2 ou 5 vezes uma potência de 10, o primeiro que não é menor que `bruto` */
function passoRedondo(bruto: number) {
  const mag = 10 ** Math.floor(Math.log10(bruto));
  return Number(([1, 2, 5, 10].map((m) => m * mag).find((p) => p >= bruto - 1e-12) ?? 10 * mag).toPrecision(3));
}

const pc = (x: number) => `${Number(x.toFixed(2))}%`;

/** A largura de um rótulo, em % da régua: a conta supõe a régua do celular de 320 px, de 230 px, e 7 px por letra. */
const largura = (chars: number) => ((chars * 7) / 230) * 100;
const extensao = (r: Rotulo, chars = r.texto.length): [number, number] => {
  const w = largura(chars);
  return r.lado === "e" ? [r.x, r.x + w] : r.lado === "d" ? [r.x - w, r.x] : [r.x - w / 2, r.x + w / 2];
};

/**
 * Para que lado um rótulo cresce a partir do traço: do meio ("c") ou, perto das bordas, para dentro ("e" começa no
 * traço, "d" termina nele).
 */
export function lado(x: number, chars: number): Rotulo["lado"] {
  const meio = Math.min(45, largura(chars) / 2);
  return x < meio ? "e" : x > 100 - meio ? "d" : "c";
}

/**
 * Dois rótulos na mesma linha: escolhe para que lado cada um cresce para não se encostarem nem saírem da régua,
 * mexendo o mínimo. Devolve false quando não há jeito; aí o segundo sai da régua.
 */
export function separar(a: Rotulo, b: Rotulo): boolean {
  const cabe = (r: Rotulo) => { const [i, f] = extensao(r); return i >= -1 && f <= 101; };
  const longe = () => { const [ai, af] = extensao(a), [bi, bf] = extensao(b); return af + 2 <= bi || bf + 2 <= ai; };
  if (longe()) return true;
  const lados: Rotulo["lado"][] = ["c", "e", "d"];
  const antes = [a.lado, b.lado];
  let melhor: [Rotulo["lado"], Rotulo["lado"]] | null = null, custo = 9;
  for (const la of lados) for (const lb of lados) {
    a.lado = la; b.lado = lb;
    const c = Number(la !== antes[0]) + Number(lb !== antes[1]);
    if (cabe(a) && cabe(b) && longe() && c < custo) { melhor = [la, lb]; custo = c; }
  }
  [a.lado, b.lado] = melhor ?? (antes as [Rotulo["lado"], Rotulo["lado"]]);
  return melhor !== null;
}

export function montarRegua(o: {
  /** os valores das parecidas, em ordem */
  valores: number[];
  /** o que tem de caber na régua além das parecidas: a cidade, a meta */
  marcas: number[];
  /** o menor e o maior valor possível, como 0 e 100 numa porcentagem */
  limites?: [number, number];
  /** uma escala fixa, no lugar da calculada (a cultura, de 0 a 5) */
  escala?: { de: number; ate: number; passo: number };
  /** o rótulo do eixo: "70", "40%" */
  rotulo: (v: number, casas: number) => string;
}): Regua | null {
  const vs = o.valores;
  if (vs.length < 2) return null;
  // Do 1% ao 99% das parecidas, para uma cidade muito fora da curva não espremer as outras num canto; as de fora
  // ficam na primeira ou na última coluna.
  const q = (p: number) => vs[Math.round(p * (vs.length - 1))];
  let lo: number, hi: number, passo: number;
  if (o.escala) {
    ({ de: lo, ate: hi, passo } = o.escala);
  } else {
    const min = Math.min(q(0.01), ...o.marcas);
    let max = Math.max(q(0.99), ...o.marcas);
    if (max - min < 1e-9) max = min + 1;
    // No máximo 6 intervalos no eixo, para os números caberem no celular.
    passo = passoRedondo((max - min) / 5);
    for (;;) {
      lo = Math.floor(min / passo + 1e-9) * passo;
      hi = Math.ceil(max / passo - 1e-9) * passo;
      if ((hi - lo) / passo <= 6 + 1e-9) break;
      passo = passoRedondo(passo * 1.01);
    }
    if (o.limites) {
      lo = Math.max(lo, o.limites[0]);
      hi = Math.min(hi, o.limites[1]);
    }
  }
  const t = (v: number) => Math.min(1, Math.max(0, (v - lo) / (hi - lo)));
  const x = (v: number) => t(v) * 100;

  const n = new Array<number>(COLUNAS).fill(0);
  for (const v of vs) n[Math.round(t(v) * (COLUNAS - 1))]++;
  const porPonto = Math.max(1, Math.ceil(Math.max(...n) / ALTURA));
  let pontos = "";
  n.forEach((c, i) => {
    if (!c) return;
    const k = Math.max(1, Math.round(c / porPonto));
    pontos += `<i style="left:${pc((i / (COLUNAS - 1)) * 100)};height:${Number((k * PASSO_PX).toFixed(1))}px"></i>`;
  });

  const casas = (String(passo).split(".")[1] ?? "").length;
  const ticks: number[] = [];
  for (let k = 0; ; k++) {
    const v = Number((Math.ceil(lo / passo - 1e-9) * passo + k * passo).toPrecision(12));
    if (v > hi + 1e-9) break;
    ticks.push(v);
  }
  const eixo = ticks.map((v) => {
    // "0%" e "1%", e não "0,0%": as casas só onde o número tem.
    const texto = o.rotulo(v, Number.isInteger(v) ? 0 : casas);
    // Sempre do meio: nas pontas, o número pode passar um pouco da régua, que o cartão tem margem.
    return { x: x(v), texto, lado: "c" as const };
  });
  return { pontos, x, eixo, porPonto };
}
