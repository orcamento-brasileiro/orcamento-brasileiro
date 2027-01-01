// Os mapas que se tocam: o país por estado, o estado por cidade e a cidade com as vizinhas. Os contornos vêm dentro do aplicativo (src/malha.json, feito por
// scripts/contornos.mjs), e por isso abrem sem internet. Nada da tela aqui: dá para testar sozinho (teste/malha.test.js).

/** O desenho tem quatro medidas para cada ponto da tela, e assim o caminho fica só com números inteiros. A largura é a da tela de 375 sem as margens. */
export const MEDIDA = 4, LARGURA = 335;

/** Os passos de um anel ("20642 7084 28 22-16 42") viram os pontos dele: [x, y, x, y…], em milésimos de grau. */
export function pontos(passos) {
  const n = passos.match(/-?\d+/g), p = new Int32Array(n.length);
  for (let i = 0, x = 0, y = 0; i < n.length; i += 2) { p[i] = x += Number(n[i]); p[i + 1] = y += Number(n[i + 1]); }
  return p;
}
/** [x0, y0, x1, y1] do retângulo que cabe todos os anéis. */
export function caixa(aneis) {
  const c = [Infinity, Infinity, -Infinity, -Infinity];
  for (const a of aneis) for (let i = 0; i < a.length; i += 2) {
    if (a[i] < c[0]) c[0] = a[i];
    if (a[i] > c[2]) c[2] = a[i];
    if (a[i + 1] < c[1]) c[1] = a[i + 1];
    if (a[i + 1] > c[3]) c[3] = a[i + 1];
  }
  return c;
}
/** O meio do pedaço maior, onde fica o rosto ou o nome. */
export function meio(aneis) {
  let maior = 0, r = [0, 0];
  for (const p of aneis) {
    let a = 0, x = 0, y = 0;
    for (let i = 0, j = p.length - 2; i < p.length; j = i, i += 2) { const c = p[j] * p[i + 1] - p[i] * p[j + 1]; a += c; x += (p[j] + p[i]) * c; y += (p[j + 1] + p[i + 1]) * c; }
    if (Math.abs(a) > maior) { maior = Math.abs(a); r = [x / (3 * a), y / (3 * a)]; }
  }
  return r;
}
/** Onde cada ponto cai no desenho: a longitude encolhe com a latitude. `cheio`, quanto do desenho o lugar ocupa; `alto`, a altura dele; sem ela, a que o lugar pedir, até `teto`. */
export function moldura([x0, y0, x1, y1], { cheio = 1, alto = 0, teto = 340 } = {}) {
  const k = Math.cos((((y0 + y1) / 2 / 1000 - 6) * Math.PI) / 180), dx = Math.max(1, (x1 - x0) * k), dy = Math.max(1, y1 - y0), L = LARGURA * MEDIDA, folga = 2 * MEDIDA;   // a folga é para o risco da beirada
  const escala = Math.min((L * cheio - 2 * folga) / dx, ((alto || teto) * MEDIDA * cheio - 2 * folga) / dy), A = alto ? alto * MEDIDA : Math.ceil(dy * escala + 2 * folga), mx = (x0 + x1) / 2, my = (y0 + y1) / 2;
  return { largura: L, altura: A, ponto: (x, y) => [Math.round((x - mx) * k * escala + L / 2), Math.round((y - my) * escala + A / 2)] };
}
/** O caminho de SVG dos anéis numa moldura. O que fica todo de fora não entra, e os pontos que caem no mesmo lugar viram um só. */
export function caminho(aneis, { largura, altura, ponto }) {
  let d = "";
  for (const a of aneis) {
    let s = "", px = 0, py = 0, x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity, n = 0;
    for (let i = 0; i < a.length; i += 2) {
      const [x, y] = ponto(a[i], a[i + 1]);
      if (x < x0) x0 = x;
      if (x > x1) x1 = x;
      if (y < y0) y0 = y;
      if (y > y1) y1 = y;
      if (!n) s = `M${x} ${y}l`;
      else if (x === px && y === py) continue;
      else s += `${n > 1 && x - px >= 0 ? " " : ""}${x - px}${y - py < 0 ? "" : " "}${y - py}`;
      n++;
      [px, py] = [x, y];
    }
    if (n > 2 && x1 > 0 && x0 < largura && y1 > 0 && y0 < altura) d += `${s}z`;
  }
  return d;
}

// ---- Os nomes em cima do mapa ----
/** Os nomes que cabem sem encostar um no outro, na ordem em que vêm: [nome, x, y, letra]. Cada um é escrito em uma ou duas linhas. Devolve {x, y, letra, linhas}. */
export function nomesQueCabem(lista, { largura, altura }) {
  const postos = [], margem = 4 * MEDIDA;
  for (const [nome, x, y, letra] of lista) {
    const medir = (linhas) => ({ w: Math.max(...linhas.map((l) => l.length)) * letra * 0.56 * MEDIDA, h: linhas.length * letra * 1.1 * MEDIDA });
    const meio = nome.length > 12 ? [...nome.matchAll(/ /g)].map((m) => m.index).sort((a, b) => Math.abs(a - nome.length / 2) - Math.abs(b - nome.length / 2))[0] : undefined, linhas = meio === undefined ? [nome] : [nome.slice(0, meio), nome.slice(meio + 1)], { w, h } = medir(linhas);
    const r = [x - w / 2, y - h / 2, x + w / 2, y + h / 2];
    if (r[0] < margem || r[1] < margem || r[2] > largura - margem || r[3] > altura - margem || postos.some((p) => r[0] < p.r[2] + margem && r[2] > p.r[0] - margem && r[1] < p.r[3] + margem / 2 && r[3] > p.r[1] - margem / 2)) continue;
    postos.push({ x, y, letra, linhas, r });
  }
  return postos.map(({ r, ...p }) => p);
}

// ---- As cores ----
/** A cor do tema misturada com branco: 0 é ela inteira, 1 é branco. */
export const clara = (cor, quanto) => `#${[1, 3, 5].map((i) => Math.round(parseInt(cor.slice(i, i + 2), 16) * (1 - quanto) + 255 * quanto).toString(16).padStart(2, "0")).join("")}`;
const TONS = [0.8, 0.55, 0.28, 0];
export const SEM_COR = "#ece8df";
/** As quatro cores do tema, da mais clara à cheia, e a de um número: `faixas` são os três números em que a cor muda ("até 60", "61 a 70"…). */
export const cores = (cor) => TONS.map((t) => clara(cor, t));
export const corDe = (cor, v, faixas) => (v === null || v === undefined ? SEM_COR : clara(cor, TONS[faixas.filter((f) => v > f).length]));
export const nomesDasFaixas = (f) => [`até ${f[0]}`, `${f[0] + 1} a ${f[1]}`, `${f[1] + 1} a ${f[2]}`, `${f[2] + 1} ou mais`];

/** A rua com nome mais perto do ponto, entre as que estão no mapa: o nome dela, ou "" se nenhuma está a menos de `ate` metros. */
export function ruaPerto(linhas, [lng, lat], ate = 40) {
  const metro = 111320, lado = metro * Math.cos((lat * Math.PI) / 180);
  let perto = ate, nome = "";
  for (const { nome: n, l } of linhas) {
    for (let i = 1; n && i < l.length; i++) {
      const [ax, ay, bx, by] = [(l[i - 1][0] - lng) * lado, (l[i - 1][1] - lat) * metro, (l[i][0] - lng) * lado, (l[i][1] - lat) * metro], dx = bx - ax, dy = by - ay, tudo = dx * dx + dy * dy;
      const t = tudo ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / tudo)) : 0, d = Math.hypot(ax + t * dx, ay + t * dy);
      if (d < perto) [perto, nome] = [d, n];
    }
  }
  return nome;
}
/** O ponto está fora destes anéis, e longe da beirada? O contorno é simples demais para decidir de perto: `folga` são uns 2 quilômetros (a medida é o milésimo de grau). */
export function foraDe(aneis, [px, py], folga = 20) {
  let dentro = false, perto = Infinity;
  for (const a of aneis) for (let i = 0, j = a.length - 2; i < a.length; j = i, i += 2) {
    const [x0, y0, x1, y1] = [a[j], a[j + 1], a[i], a[i + 1]], dx = x1 - x0, dy = y1 - y0, k = dx || dy ? Math.max(0, Math.min(1, ((px - x0) * dx + (py - y0) * dy) / (dx * dx + dy * dy))) : 0;
    if ((y0 > py) !== (y1 > py) && px < x0 + ((py - y0) * dx) / dy) dentro = !dentro;
    perto = Math.min(perto, Math.hypot(px - x0 - k * dx, py - y0 - k * dy));
  }
  return !dentro && perto > folga;
}
