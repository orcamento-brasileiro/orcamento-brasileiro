// Os contornos dos estados e das cidades, que os mapas usam (terra.js, ruas.js). Vêm dentro do aplicativo (src/malha.json, feito por
// scripts/contornos.mjs), e por isso abrem sem internet. Nada da tela aqui: dá para testar sozinho (teste/mapas.test.js).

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
/** O meio do pedaço maior, onde fica o nome. */
export function meio(aneis) {
  let maior = 0, r = [0, 0];
  for (const p of aneis) {
    let a = 0, x = 0, y = 0;
    for (let i = 0, j = p.length - 2; i < p.length; j = i, i += 2) { const c = p[j] * p[i + 1] - p[i] * p[j + 1]; a += c; x += (p[j] + p[i]) * c; y += (p[j + 1] + p[i + 1]) * c; }
    if (Math.abs(a) > maior) { maior = Math.abs(a); r = [x / (3 * a), y / (3 * a)]; }
  }
  return r;
}
// ---- As cores ----
/** A cor do tema misturada com branco: 0 é ela inteira, 1 é branco. */
export const clara = (cor, quanto) => `#${[1, 3, 5].map((i) => Math.round(parseInt(cor.slice(i, i + 2), 16) * (1 - quanto) + 255 * quanto).toString(16).padStart(2, "0")).join("")}`;
/** O nome das quatro faixas de cor: `f` são os três números em que ela muda. */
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
