// O mapa que se navega: um desenho só, do país até a rua. Arrastar, aproximar com dois dedos, tocar. Do país às cidades, quem desenha é este arquivo, com os contornos que vêm dentro do
// aplicativo (malha.json), e por isso ele abre sem internet. De perto, as ruas (ruas.js) aparecem por baixo, no mesmo lugar e do mesmo tamanho. A medida do mundo é o milésimo de grau, em
// Mercator, que é a das ruas. As contas do lugar e da medida dão para testar sozinhas (teste/terra.test.js).
import { caixa, meio, pontos } from "./malha.js";

const RAD = Math.PI / 180, merc = (lat) => Math.log(Math.tan(Math.PI / 4 + (lat * RAD) / 2)) / RAD, NORTE = merc(6);
/** De longitude e latitude para a medida do mapa, e de volta. */
export const mundo = (lng, lat) => [(lng + 75) * 1000, (NORTE - merc(lat)) * 1000];
export const emGraus = (x, y) => [x / 1000 - 75, (2 * Math.atan(Math.exp((NORTE - y / 1000) * RAD)) - Math.PI / 2) / RAD];
/** A altura de um ponto da malha (malha.js), que conta os graus por igual, na medida do mapa. */
const daMalha = (y) => (NORTE - merc(6 - y / 1000)) * 1000;
/** A aproximação, em pontos da tela por milésimo de grau: abaixo de PAIS, o país por estado; até CIDADE, por cidade; depois, as ruas. */
export const PAIS = 0.0175, CIDADE = 0.62;
const MAIS = 400, MENOS = 0.0032, MAR = "#e9eff1";
export const nivelDe = (s) => (s < PAIS ? 0 : s < CIDADE ? 1 : 2);
/** A mesma aproximação na conta do mapa das ruas: nele, o mundo inteiro tem 512 pontos no zero e dobra a cada número. */
export const zoomDe = (s) => Math.log2((360000 * s) / 512);
export const comZoom = (z) => (512 * 2 ** z) / 360000;
/** Quanto de `a` a `b` já se andou, de 0 a 1. */
const entre = (a, b, t) => Math.max(0, Math.min(1, (t - a) / (b - a)));

/** `camadas`: {onde, baixo, cima}, o quadro e os dois desenhos. `corDe(tipo, código)` dá a cor de um lugar; `pinos()`, os pontos de perto: {tipo, x, y, cor, escolhido}; `mudou(comODedo)` é chamada
 *  quando o mapa anda, e `tocou`, com o que está debaixo do dedo. `ruas`: {ligar(), andar(meio, aproximação), prontas}, o mapa de baixo. */
export function criarTerra(tela, { malha, cidades }, { corDe, pinos, ruas, mudou, tocou }) {
  const c = tela.getContext("2d"), medir = document.createElement("canvas").getContext("2d"), uf = {}, mun = {}, grupo = {};
  function fazer(aneis, cx, cy) {
    const an = aneis.map((t) => { const p = Float64Array.from(pontos(t)); for (let i = 1; i < p.length; i += 2) p[i] = daMalha(p[i]); return p; }), d = new Path2D();
    for (const a of an) { d.moveTo(a[0], a[1]); for (let i = 2; i < a.length; i += 2) d.lineTo(a[i], a[i + 1]); d.closePath(); }
    return { d, an, b: caixa(an), m: cx === undefined ? meio(an) : [cx, daMalha(cy)] };
  }
  for (const [k, v] of Object.entries(malha.uf)) uf[k] = { ...fazer(v), uf: k };
  const doUf = {};
  for (const k of cidades) (doUf[k[1]] ??= []).push(k);   // da maior para a menor
  /** As cidades de um estado, desenhadas na primeira vez que ele aparece: o país inteiro de uma vez travaria a tela. */
  function abrirUf(sigla) {
    if (grupo[sigla]) return grupo[sigla];
    const l = [], risco = new Path2D();
    for (const [nome, , ibge] of doUf[sigla]) { const v = malha.mun[ibge]; if (!v) continue; const m = mun[ibge] = { ...fazer(v.slice(2), v[0], v[1]), nome, uf: sigla, ibge: String(ibge) }; l.push(m); risco.addPath(m.d); }
    return grupo[sigla] = { l, risco, cores: null };
  }
  const cidade = (ibge) => { const k = mun[ibge] ? null : cidades.find((o) => String(o[2]) === String(ibge)); if (k) abrirUf(k[1]); return mun[ibge] ?? null; };
  /** De longe, as cidades da mesma cor são pintadas de uma vez só: são milhares. */
  function porCor(g) { if (!g.cores) { g.cores = new Map(); for (const m of g.l) { const cor = corDe("mun", m.ibge); if (!g.cores.has(cor)) g.cores.set(cor, new Path2D()); g.cores.get(cor).addPath(m.d); } } return g.cores; }

  const v = { x: 20000, y: 20000, s: 0.0085 }, folga = { alto: 0, baixo: 0 };
  const dedos = new Map();
  let L = 0, A = 0, dpr = 1, marcado = null, pedido = 0, anda = null, indo = false, clareou = 0;
  const centroY = () => folga.alto + (A - folga.alto - folga.baixo) / 2, paraTela = (x, y) => [(x - v.x) * v.s + L / 2, (y - v.y) * v.s + centroY()], paraMundo = (x, y) => [(x - L / 2) / v.s + v.x, (y - centroY()) / v.s + v.y];
  const aVista = (b) => { const [x0, y0] = paraMundo(0, 0), [x1, y1] = paraMundo(L, A); return b[2] > x0 && b[0] < x1 && b[3] > y0 && b[1] < y1; };
  const noMundo = () => c.setTransform(v.s * dpr, 0, 0, v.s * dpr, (L / 2 - v.x * v.s) * dpr, (centroY() - v.y * v.s) * dpr), naTela = () => c.setTransform(dpr, 0, 0, dpr, 0, 0);

  const LETRA = '"Gabarito Variable", sans-serif', bate = (r, postos) => postos.some((p) => r[0] < p[2] && r[2] > p[0] && r[1] < p[3] && r[3] > p[1]);
  /** Um nome em cima do mapa, em uma ou mais linhas. Com `postos`, só entra se não encostar em outro nem passar da beirada. */
  function letreiro(txt, x, y, t, { cor = "#1d1c1a", peso = 600, halo = 3, postos } = {}) {
    const linhas = txt.length > 11 && txt.includes(" ") ? txt.split(" ").reduce((l, p) => { if (l.length && `${l.at(-1)} ${p}`.length <= 11) l[l.length - 1] += ` ${p}`; else l.push(p); return l; }, []) : [txt];
    c.font = `${peso} ${t}px ${LETRA}`;
    const w = Math.max(...linhas.map((l) => c.measureText(l).width)), h = linhas.length * t * 1.08, r = [x - w / 2 - 4, y - h / 2 - 2, x + w / 2 + 4, y + h / 2 + 2];
    if (postos) { if (r[0] < 2 || r[2] > L - 2 || r[1] < folga.alto + 2 || r[3] > A - folga.baixo - 2 || bate(r, postos)) return false; postos.push(r); }
    c.textAlign = "center"; c.textBaseline = "middle"; c.lineJoin = "round"; c.strokeStyle = "rgba(255,255,255,.92)"; c.lineWidth = halo; c.fillStyle = cor;
    linhas.forEach((l, i) => { const yy = y + (i - (linhas.length - 1) / 2) * t * 1.08; c.strokeText(l, x, yy); c.fillText(l, x, yy); });
    return true;
  }
  /** O desenho de dentro do ponto: a cruz da saúde ou a casa da escola. */
  function pino({ tipo, cor, escolhido }, a, b, r) {
    c.beginPath(); c.arc(a, b, r, 0, 7); c.fillStyle = escolhido ? "#1d1c1a" : cor; c.fill(); c.lineWidth = r > 5 ? 2 : 1.3; c.strokeStyle = "#fff"; c.stroke();
    if (r < 9) return;
    c.lineWidth = 2; c.beginPath();
    if (tipo === "s") { c.moveTo(a - 4.5, b); c.lineTo(a + 4.5, b); c.moveTo(a, b - 4.5); c.lineTo(a, b + 4.5); }
    else { c.moveTo(a - 5, b - 1); c.lineTo(a, b - 4.5); c.lineTo(a + 5, b - 1); c.moveTo(a - 3.5, b); c.lineTo(a - 3.5, b + 4); c.lineTo(a + 3.5, b + 4); c.lineTo(a + 3.5, b); }
    c.stroke();
  }
  const raio = (escolhido) => (escolhido ? 15 : v.s > 7 ? 11 : v.s > 3.5 ? 7 : 4.5);

  /** O chão: a cor dos estados ou das cidades e as divisas, no quadro `g`, com a câmera já posta. `visto(caixa)` diz o que aparece nele; `s` é a aproximação. Diz se faltou preparar algum estado. */
  function chao(g, s, visto, perto) {
    const t = (px) => px / s, nivel = nivelDe(s);
    let falta = false, gasto = 0;
    g.lineJoin = g.lineCap = "round";
    if (nivel === 0) for (const k in uf) { g.fillStyle = corDe("uf", k); g.fill(uf[k].d); }
    else {
      const aqui = marcado?.uf ?? "";
      for (const k in uf) {
        if (!visto(uf[k].b)) continue;
        g.globalAlpha = 1; g.fillStyle = "#f6f3ec"; g.fill(uf[k].d);
        // Preparar as cidades de um estado demora: poucos por desenho, e o resto entra nos próximos.
        if (!grupo[k] && gasto > 12) { falta = true; continue; }
        const antes = performance.now(), deste = abrirUf(k);
        gasto += performance.now() - antes;
        g.globalAlpha = (nivel === 1 && aqui && k !== aqui ? 0.38 : 1) * (1 - 0.72 * perto);
        if (s < 0.06) for (const [cor, d] of porCor(deste)) { g.fillStyle = cor; g.fill(d); } else for (const m of deste.l) if (visto(m.b)) { g.fillStyle = corDe("mun", m.ibge); g.fill(m.d); }
        g.globalAlpha = 1; g.strokeStyle = "rgba(255,255,255,.95)"; g.lineWidth = t(s > 0.06 ? 1.1 : 0.45);
        if (s < 0.06) g.stroke(deste.risco); else for (const m of deste.l) if (visto(m.b)) g.stroke(m.d);
      }
    }
    return falta;
  }
  // De longe são milhares de cidades, e pintá-las a cada passo do dedo travaria os telefones mais simples. O chão fica pintado num quadro à parte, maior do que a tela, que só muda de lugar e de
  // tamanho enquanto o mapa anda; quando ele para, ou quando o quadro acaba, é pintado de novo.
  const SOBRA = 0.25, guardado = { q: document.createElement("canvas"), falta: false };
  let versao = 0, acerto = 0;
  const andando = () => dedos.size > 0 || anda !== null;
  function chaoGuardado() {
    const g = guardado, r = v.s / g.s, chave = `${versao}/${nivelDe(v.s)}/${marcado?.uf ?? ""}/${L}/${A}`, [x0, y0] = paraMundo(0, 0), [x1, y1] = paraMundo(L, A), cobre = g.b && x0 >= g.b[0] && y0 >= g.b[1] && x1 <= g.b[2] && y1 <= g.b[3];
    if (g.chave !== chave || g.falta || !cobre || r < 0.6 || r > 1.8 || (!andando() && Math.abs(r - 1) > 1e-6)) {
      const d = Math.min(2, dpr) * (andando() ? 0.7 : 1), w = L * (1 + 2 * SOBRA), h = A * (1 + 2 * SOBRA), cx = v.x, cy = paraMundo(0, A / 2)[1], b = [cx - w / 2 / v.s, cy - h / 2 / v.s, cx + w / 2 / v.s, cy + h / 2 / v.s];
      if (g.q.width !== Math.round(w * d) || g.q.height !== Math.round(h * d)) { g.q.width = Math.round(w * d); g.q.height = Math.round(h * d); }
      const k = g.q.getContext("2d", { alpha: false, willReadFrequently: true });
      k.setTransform(1, 0, 0, 1, 0, 0); k.globalAlpha = 1; k.fillStyle = MAR; k.fillRect(0, 0, g.q.width, g.q.height);
      k.setTransform(v.s * d, 0, 0, v.s * d, -b[0] * v.s * d, -b[1] * v.s * d);
      g.falta = chao(k, v.s, (o) => o[2] > b[0] && o[0] < b[2] && o[3] > b[1] && o[1] < b[3], 0);
      k.strokeStyle = "#fff"; k.lineWidth = (nivelDe(v.s) ? 2.2 : 1.3) / v.s;
      for (const o in uf) k.stroke(uf[o].d);
      Object.assign(g, { chave, s: v.s, b, fino: !andando() });
    }
    const [px, py] = paraTela(g.b[0], g.b[1]), [qx, qy] = paraTela(g.b[2], g.b[3]);
    c.drawImage(g.q, px, py, qx - px, qy - py);
    clearTimeout(acerto);
    if (!g.fino || g.s !== v.s) acerto = setTimeout(() => { if (!andando()) { guardado.chave = ""; redesenhar(); } }, 140);   // com o mapa parado, na medida certa
    return g.falta;
  }

  function desenhar() {
    pedido = 0;
    if (!L) return;
    const nivel = nivelDe(v.s), t = (px) => px / v.s, postos = [], perto = entre(0.45, 0.95, v.s), comRuas = ruas.prontas, longe = v.s < 0.4;
    let falta = false;
    if (!longe) ruas.ligar();
    // As ruas clareiam aos poucos quando chegam, e somem quando a pessoa se afasta.
    if (comRuas) { clareou = Math.min(1, clareou + 0.12); if (perto > 0) ruas.andar(emGraus(...paraMundo(L / 2, A / 2)), zoomDe(v.s)); } else clareou = 0;
    const abre = perto * clareou;
    naTela(); c.globalAlpha = 1; c.clearRect(0, 0, L, A); c.lineJoin = c.lineCap = "round";
    if (abre < 1) {
      c.fillStyle = MAR; c.fillRect(0, 0, L, A);
      if (longe) falta = chaoGuardado(); else { noMundo(); falta = chao(c, v.s, aVista, perto); }
      if (abre) { naTela(); c.globalCompositeOperation = "destination-in"; c.globalAlpha = 1 - abre; c.fillRect(0, 0, L, A); c.globalCompositeOperation = "source-over"; c.globalAlpha = 1; }
    }
    noMundo();
    c.strokeStyle = nivel < 2 ? "#fff" : "#b9b2a2"; c.lineWidth = t(nivel === 0 ? 1.3 : nivel === 1 ? 2.2 : 1.4);
    if (!longe) for (const k in uf) if (aVista(uf[k].b)) c.stroke(uf[k].d);
    if (marcado?.d && v.s < 1.1) { c.strokeStyle = "#1d1c1a"; c.lineWidth = t(nivel === 2 ? 1.6 : 2.4); c.stroke(marcado.d); }
    naTela();
    if (nivel === 0) for (const k in uf) { const [x, y] = paraTela(...uf[k].m); letreiro(k, x + (k === "GO" ? -5 : 0), y + (k === "DF" ? -1 : 0), ["DF", "SE", "AL"].includes(k) ? 9.5 : 12, { halo: 2.6 }); }
    else {
      if (nivel === 2) for (const p of [...pinos()].sort((a, b) => (a.escolhido ? 1 : 0) - (b.escolhido ? 1 : 0))) { const [a, b] = paraTela(p.x, p.y), r = raio(p.escolhido); if (a > -20 && b > -20 && a < L + 20 && b < A + 20) { pino(p, a, b, r); if (r > 5) postos.push([a - r, b - r, a + r, b + r]); } }
      if (abre < 0.5) {   // de perto, os nomes são os do mapa das ruas
        if (marcado?.ibge) { const [x, y] = paraTela(...marcado.m); letreiro(marcado.nome, x, y, 15, { peso: 700, halo: 4, postos }); }
        const vistas = Object.keys(grupo).filter((k) => aVista(uf[k].b) && (!marcado?.uf || k === marcado.uf || v.s >= 0.2)), fila = vistas.length === 1 ? grupo[vistas[0]].l : vistas.flatMap((k) => grupo[k].l.slice(0, 120));
        let n = 0;
        for (const m of fila) { if (n > 26) break; if (m === marcado || !aVista(m.b)) continue; const [x, y] = paraTela(...m.m); if (letreiro(m.nome, x, y, n < 3 ? 13.5 : 12, { postos })) n++; }
      }
    }
    if (falta || (comRuas && clareou < 1)) redesenhar();
  }
  const redesenhar = () => { pedido ||= requestAnimationFrame(desenhar); };
  const limitar = () => { v.s = Math.max(MENOS, Math.min(MAIS, v.s)); v.x = Math.max(-2000, Math.min(48000, v.x)); v.y = Math.max(-2000, Math.min(42000, v.y)); };
  const avisar = (gente) => { limitar(); redesenhar(); mudou(gente); };

  // ---- Ir para um lugar ----
  /** A câmera em que o retângulo cabe no pedaço do mapa que se vê. */
  const caber = (b, cheio = 0.92) => ({ x: (b[0] + b[2]) / 2, y: (b[1] + b[3]) / 2, s: Math.max(MENOS, Math.min((L * cheio) / (b[2] - b[0]), (Math.max(80, A - folga.alto - folga.baixo) * cheio) / (b[3] - b[1]))) });
  const parar = () => { cancelAnimationFrame(anda); anda = null; indo = false; };
  function ir(para, ms = 650) {
    parar();
    const chegar = () => { Object.assign(v, para); indo = false; anda = null; avisar(false); };
    if (!ms || matchMedia("(prefers-reduced-motion: reduce)").matches) return chegar();
    indo = true;
    const de = { ...v }, t0 = performance.now(), ls = Math.log(para.s / de.s);
    const um = (t) => {
      const k = Math.max(0, Math.min(1, (t - t0) / ms)), e = 1 - (1 - k) ** 3, s = de.s * Math.exp(ls * e), f = Math.abs(ls) < 0.01 ? e : (1 / de.s - 1 / s) / (1 / de.s - 1 / para.s);
      if (k >= 1) return chegar();
      Object.assign(v, { s, x: de.x + (para.x - de.x) * f, y: de.y + (para.y - de.y) * f });
      redesenhar();
      anda = requestAnimationFrame(um);
    };
    anda = requestAnimationFrame(um);
  }

  // ---- Os dedos ----
  let ultimo = null, andou = 0, toque = 0, rastro = [], roda = 0;
  const ponto = (e) => { const r = tela.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const resumo = () => { const p = [...dedos.values()], x = p.reduce((s, q) => s + q[0], 0) / p.length, y = p.reduce((s, q) => s + q[1], 0) / p.length; return { x, y, d: p.length > 1 ? Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]) : 0 }; };
  const aproximar = (x, y, f) => { const [a, b] = paraMundo(x, y); v.s = Math.max(MENOS, Math.min(MAIS, v.s * f)); v.x = a - (x - L / 2) / v.s; v.y = b - (y - centroY()) / v.s; };
  tela.addEventListener("pointerdown", (e) => {
    parar();
    try { tela.setPointerCapture(e.pointerId); } catch { /* o dedo já saiu */ }
    if (!dedos.size) { andou = 0; rastro = []; }
    dedos.set(e.pointerId, ponto(e));
    if (dedos.size > 1) andou = 99;
    ultimo = resumo();
  });
  tela.addEventListener("pointermove", (e) => {
    if (!dedos.has(e.pointerId)) return;
    dedos.set(e.pointerId, ponto(e));
    const r = resumo();
    andou += Math.hypot(r.x - ultimo.x, r.y - ultimo.y);
    if (andou > 6) {
      if (r.d && ultimo.d) aproximar(ultimo.x, ultimo.y, r.d / ultimo.d);
      v.x -= (r.x - ultimo.x) / v.s; v.y -= (r.y - ultimo.y) / v.s;
      rastro.push([performance.now(), r.x, r.y]);
      if (rastro.length > 12) rastro.shift();
      avisar(true);
    }
    ultimo = r;
  });
  /** O ponto de divisa ou de costa mais perto do meio do mapa, e de que estado ele é. */
  function maisPerto() {
    let perto = Infinity, r = null;
    for (const k in uf) for (const a of uf[k].an) for (let i = 0; i < a.length; i += 2) { const d = (a[i] - v.x) ** 2 + (a[i + 1] - v.y) ** 2; if (d < perto) { perto = d; r = { x: a[i], y: a[i + 1], uf: k }; } }
    return r;
  }
  /** Quem arrasta ou aproxima demais acaba no mar ou num país vizinho, sem nada na tela: quando o dedo sai, o mapa volta para o pedaço do Brasil que está mais perto. */
  function assentar() {
    if (dedos.size) return;
    const [x0, y0] = paraMundo(0, folga.alto), [x1, y1] = paraMundo(L, A - folga.baixo);
    for (let i = 1; i < 8; i++) for (let j = 1; j < 8; j++) if (lugarEm(x0 + ((x1 - x0) * i) / 8, y0 + ((y1 - y0) * j) / 8, true)) return;
    const { x, y, uf: k0 } = maisPerto(), m = uf[k0].m;
    if (x > x0 && x < x1 && y > y0 && y < y1) return;
    // Um pouco para dentro da divisa, para o lugar do meio ser um estado.
    const l = Math.hypot(m[0] - x, m[1] - y) || 1, k = Math.min(1, 60 / v.s / l);
    ir({ x: x + (m[0] - x) * k, y: y + (m[1] - y) * k, s: v.s }, 450);
    return true;
  }
  const soltou = (e) => {
    if (!dedos.delete(e.pointerId)) return;
    if (dedos.size) { ultimo = resumo(); rastro = []; return; }
    if (e.type === "pointercancel") return assentar();
    const [x, y] = ponto(e), agora = performance.now();
    if (andou <= 6) {
      if (agora - toque < 300) { toque = 0; const [a, b] = paraMundo(x, y); return ir({ x: a, y: b, s: Math.min(MAIS, v.s * 2.6) }, 350); }   // dois toques seguidos aproximam
      toque = agora;
      return tocou(achar(x, y));
    }
    // O mapa ainda desliza um pouco depois que o dedo sai.
    const u = rastro.filter((p) => agora - p[0] < 90);
    if (u.length < 2 || matchMedia("(prefers-reduced-motion: reduce)").matches) return assentar();
    const dt = u.at(-1)[0] - u[0][0] || 16;
    let vx = ((u.at(-1)[1] - u[0][1]) / dt) * 16, vy = ((u.at(-1)[2] - u[0][2]) / dt) * 16;
    const um = () => { vx *= 0.93; vy *= 0.93; v.x -= vx / v.s; v.y -= vy / v.s; avisar(true); if (!lugarEm(v.x, v.y, true) && assentar()) return; if (Math.abs(vx) + Math.abs(vy) > 0.4) anda = requestAnimationFrame(um); else { anda = null; assentar(); } };
    if (Math.abs(vx) + Math.abs(vy) > 2) anda = requestAnimationFrame(um); else assentar();
  };
  tela.addEventListener("pointerup", soltou);
  tela.addEventListener("pointercancel", soltou);
  tela.addEventListener("wheel", (e) => { e.preventDefault(); parar(); aproximar(...ponto(e), Math.exp(-e.deltaY * (e.ctrlKey ? 0.012 : 0.0035))); avisar(true); clearTimeout(roda); roda = setTimeout(assentar, 250); }, { passive: false });

  const dentro = (o, x, y) => x >= o.b[0] && x <= o.b[2] && y >= o.b[1] && y <= o.b[3] && medir.isPointInPath(o.d, x, y);
  /** O estado (`porUf`) ou a cidade num ponto do mapa. Brasília vem antes de Goiás, que fica em volta. */
  function lugarEm(x, y, porUf) {
    const k = ["DF", ...Object.keys(uf)].find((s) => dentro(uf[s], x, y));
    if (porUf) return k ? { tipo: "uf", id: k } : null;
    for (const s of k ? [k, ...Object.keys(uf).filter((o) => o !== k && grupo[o])] : []) { const m = abrirUf(s).l.find((o) => dentro(o, x, y)); if (m) return { tipo: "mun", id: m.ibge, uf: m.uf }; }
    return null;
  }
  function achar(x, y) {
    if (nivelDe(v.s) === 2) {
      let perto = 24, qual = null;
      for (const p of pinos()) { const [a, b] = paraTela(p.x, p.y), d = Math.hypot(a - x, b - y); if (d < perto) [perto, qual] = [d, p]; }
      if (qual) return { tipo: "ponto", id: qual };
    }
    return lugarEm(...paraMundo(x, y), nivelDe(v.s) === 0);
  }
  return {
    v, uf, cidade, maisPerto, redesenhar, ir, caber, lugarEm,
    /** O mapa está indo sozinho para um lugar que já foi dito. */
    get indo() { return indo; },
    /** A cor de tudo mudou. */
    repintar() { for (const g of Object.values(grupo)) g.cores = null; versao++; redesenhar(); },
    medida() { const r = tela.parentElement, l = r.clientWidth, a = r.clientHeight, d = Math.min(3, Math.max(2, devicePixelRatio || 1)); if (!l || (l === L && a === A && d === dpr)) return; L = l; A = a; dpr = d; tela.width = L * dpr; tela.height = A * dpr; redesenhar(); },
    /** Quanto do mapa está coberto em cima e embaixo. O que a pessoa está vendo fica onde estava. */
    folga(alto, baixo) { if (alto === folga.alto && baixo === folga.baixo) return; const antes = centroY(); Object.assign(folga, { alto, baixo }); if (!indo) v.y += (centroY() - antes) / v.s; redesenhar(); },
    marcar(o) { marcado = o; redesenhar(); },
    meio: () => emGraus(v.x, v.y),
    /** O ponto está no pedaço do mapa que se vê? */
    aparece({ x, y }) { const [a, b] = paraTela(x, y); return a > 0 && a < L && b > folga.alto && b < A - folga.baixo; },
  };
}
