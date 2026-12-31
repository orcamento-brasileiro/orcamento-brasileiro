/** Achar um lugar pelo que a pessoa escreveu: "Joinville", "bom jesus/pi", "estado de SP", "4209102". */

/** Linha de dados/lugares.json: [ibge, nome, uf, tipo, moradores, faixa de população (−1 nos estados), nome para a busca] */
export type Linha = [number, string, string, "cidade" | "estado", number, number, string];
export type Tipo = Linha[3];

export const UFS = new Set("AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO".split(" "));
export const normal = (s: string) => s.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
export const rotulo = (l: Linha) => (l[3] === "estado" ? `${l[1]} (${l[0] === 53 ? "DF" : "estado"})` : `${l[1]}/${l[2]}`);

/** A página do lugar no site. */
export const pagina = (l: Linha) => `https://orcamento.com.br/${l[3] === "estado" ? `estados/${l[2].toLowerCase()}` : `cidades/${l[2].toLowerCase()}/${l[6].replaceAll(" ", "-")}`}`;

/** "Brasil", "União", "governo federal": não é um lugar daqui, e "Brasil Novo/PA" não é o que a pessoa quer. */
export const ehBrasil = (texto: string) => /^(o )?(brasil|uniao|pais|governo federal|governo do brasil|governo central)$/.test(normal(texto));

export type Achado = { lugar: Linha } | { candidatos: Linha[]; exatos: boolean };

/** Distância de edição, parando quando passa do limite. */
export function distancia(a: string, b: string, limite: number): number {
  if (Math.abs(a.length - b.length) > limite) return limite + 1;
  let antes = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const linha = [i];
    let menor = i;
    for (let j = 1; j <= b.length; j++) {
      linha[j] = Math.min(antes[j] + 1, linha[j - 1] + 1, antes[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      menor = Math.min(menor, linha[j]);
    }
    if (menor > limite) return limite + 1;
    antes = linha;
  }
  return antes[b.length];
}

export function achar(lista: Linha[], texto: string, tipo?: Tipo): Achado {
  const t = texto.trim();
  if (/^\d{2}$|^\d{7}$/.test(t)) {
    const l = lista.find((x) => x[0] === Number(t));
    return l ? { lugar: l } : { candidatos: [], exatos: false };
  }
  let n = normal(t);
  // "SP", "estado de São Paulo", "governo do Ceará"
  const deEstado = n.match(/^(?:estado|governo)(?: d[oea])? (.+)$/);
  if (deEstado) { tipo = "estado"; n = deEstado[1]; }
  if (UFS.has(n.toUpperCase())) return { lugar: lista.find((l) => l[3] === "estado" && l[2] === n.toUpperCase())! };
  if (n === "brasilia" || n === "distrito federal" || n === "brasilia df" || n === "distrito federal df") return { lugar: lista.find((l) => l[0] === 53)! };
  // "bom jesus pi", "bom jesus/PI", "Bom Jesus (PI)"
  let uf: string | null = null;
  const comUf = n.match(/^(.+) ([a-z]{2})$/);
  if (comUf && UFS.has(comUf[2].toUpperCase()) && !lista.some((l) => l[6] === n)) { uf = comUf[2].toUpperCase(); n = comUf[1]; tipo ??= "cidade"; }
  const serve = (l: Linha) => (!uf || l[2] === uf) && (!tipo || l[3] === tipo);
  const filtrar = (f: (nome: string) => boolean) => lista.filter((l) => serve(l) && f(l[6]));

  const exatos = filtrar((x) => x === n);
  if (exatos.length === 1) return { lugar: exatos[0] };
  if (exatos.length) return { candidatos: exatos, exatos: true };
  if (n.length < 3) return { candidatos: [], exatos: false };
  const partes = [...filtrar((x) => x.startsWith(n)), ...filtrar((x) => !x.startsWith(n) && x.includes(n))];
  if (partes.length) return { candidatos: partes.slice(0, 15), exatos: false };
  const limite = n.length <= 6 ? 1 : 2;
  return { candidatos: filtrar((x) => distancia(x, n, limite) <= limite).slice(0, 15), exatos: false };
}
