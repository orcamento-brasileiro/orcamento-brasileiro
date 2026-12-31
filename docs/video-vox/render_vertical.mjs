#!/usr/bin/env node
/**
 * Filma uma cena vertical (1080×1920) feita em HTML: abre a página num Chrome sem janela, pede um instante de cada
 * vez e junta os quadros. Como o tempo é pedido, e não medido, uma máquina lenta demora mais, mas o vídeo não engasga.
 *
 * A cena oferece três coisas em `window`:
 *   renderAtTime(t)   desenha o instante t, em segundos
 *   __ASSETS_READY    promessa que se cumpre quando fotos, mapas e fontes estão prontos (opcional)
 *   INFO_RENDER       { duracao, eventos }: a duração e os sons da trilha, calculados dos tempos da fala (opcional)
 *
 * O que dá para pedir (a pasta do HTML é servida em 127.0.0.1, porque o WebGL não lê imagem de file://):
 *   node render_vertical.mjs --html cena/sp-vox.html --info saida/info.json                     # só o INFO_RENDER
 *   node render_vertical.mjs --html cena/sp-vox.html --audit 0.9,2.6,5.2 --out saida/folha.jpg  # folha para conferir
 *   node render_vertical.mjs --html cena/sp-vox.html --audio mix.wav --out saida/video.mp4      # o vídeo
 *   node render_vertical.mjs --html cena/sp-vox.html --perfil 6,20.5,41                         # quanto cada quadro custa
 *
 * Outras opções:
 *   --duration 3       filma só os 3 primeiros segundos (sem ela, vale INFO_RENDER.duracao)
 *   --fps 24           quadros por segundo (30)
 *   --quadros pasta    com --audit: guarda também cada quadro inteiro, como q-0.9s.jpg
 *   --sem '.mapa'      com --perfil: esconde o que casa com o seletor, para medir o que ele custa
 *   --rapido           com --perfil: mede a captura rápida do Chrome
 *   --gl swiftshader   WebGL por software, para Linux sem placa de vídeo (sem ela: Metal no Mac)
 *
 * Variáveis: CHROME_PATH (onde está o Chrome) e VOX_CHROME_ARGS (opções a mais para ele, separadas por espaço).
 * Sai com 1 se algo falhar. Erro de JavaScript da cena aparece no stderr como "ERRO DA PÁGINA", mesmo que o arquivo saia.
 */
import { spawn } from "node:child_process";
import { once } from "node:events";
import fs from "node:fs";
import http from "node:http";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

const LARGURA = 1080, ALTURA = 1920, QUALIDADE = 94;
const FOLHA = { colunas: 4, largura: 405, vao: 6 };
const AQUI = path.dirname(fileURLToPath(import.meta.url));

const texto = { type: "string" }, chave = { type: "boolean" };
const OPCOES = {
  html: texto, out: texto, info: texto, audit: texto, quadros: texto, audio: texto, duration: texto, fps: texto,
  perfil: texto, sem: texto, rapido: chave, gl: texto,
};

/** Um erro que se explica sozinho: sai a frase, sem a pilha de chamadas. */
class Aviso extends Error {}

function lerPedido() {
  let o;
  try { o = parseArgs({ options: OPCOES }).values; } catch (e) { throw new Aviso(e.message); }
  if (!o.html) throw new Aviso("falta --html (a cena). As opções estão no começo deste arquivo.");
  if (!fs.existsSync(o.html)) throw new Aviso(`a cena não existe: ${o.html}`);
  if (!o.info && !o.perfil && !o.out) throw new Aviso("diga o que quer: --out, --info ou --perfil");
  if (o.audit && !o.out) throw new Aviso("--audit precisa de --out (o arquivo da folha)");
  if (o.audio && !fs.existsSync(o.audio)) throw new Aviso(`o áudio não existe: ${o.audio}`);
  for (const f of [o.out, o.info]) if (f && !fs.existsSync(path.dirname(f))) throw new Aviso(`a pasta não existe: ${path.dirname(f)}`);
  return {
    ...o,
    audit: o.audit && instantes("--audit", o.audit),
    perfil: o.perfil && instantes("--perfil", o.perfil),
    duration: o.duration && positivo("--duration", o.duration),
    fps: o.fps ? positivo("--fps", o.fps) : 30,
  };
}

function positivo(nome, valor) {
  const n = Number(valor);
  if (!(n > 0 && Number.isFinite(n))) throw new Aviso(`${nome} pede um número maior que zero: ${valor}`);
  return n;
}

function instantes(nome, lista) {
  const ts = lista.split(",").map(s => s.trim() === "" ? NaN : Number(s));
  if (ts.some(t => !(t >= 0))) throw new Aviso(`${nome} pede segundos separados por vírgula: ${lista}`);
  return ts;
}

// ---------- a pasta da cena, por HTTP ----------

const TIPOS = {
  ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8", ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png",
  ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".woff2": "font/woff2", ".woff": "font/woff",
  ".ttf": "font/ttf", ".otf": "font/otf",
};

async function servir(pasta) {
  const servidor = http.createServer((pedido, resposta) => {
    let nome;
    try { nome = decodeURIComponent(new URL(pedido.url, "http://cena").pathname); } catch { return resposta.writeHead(400).end(); }
    const arquivo = path.join(pasta, nome);   // o URL já resolveu os "..", então nada sai da pasta
    if (!arquivo.startsWith(pasta + path.sep) || !fs.statSync(arquivo, { throwIfNoEntry: false })?.isFile()) {
      if (nome !== "/favicon.ico") console.error(`a cena pediu um arquivo que não existe: ${nome}`);
      return resposta.writeHead(404).end();
    }
    resposta.writeHead(200, { "content-type": TIPOS[path.extname(arquivo).toLowerCase()] ?? "application/octet-stream" });
    fs.createReadStream(arquivo).on("error", () => resposta.destroy()).pipe(resposta);
  });
  servidor.listen(0, "127.0.0.1");
  await once(servidor, "listening");
  return servidor;
}

// ---------- o Chrome ----------

/** O puppeteer-core instalado ao lado deste arquivo ou, como nas máquinas que já filmam, dentro de skill/. */
function puppeteer() {
  for (const pasta of [AQUI, path.join(AQUI, "skill")]) {
    try { return createRequire(path.join(pasta, "_"))("puppeteer-core"); } catch (e) { if (e.code !== "MODULE_NOT_FOUND") throw e; }
  }
  throw new Aviso(`falta o puppeteer-core: rode "npm install puppeteer-core" em ${AQUI}`);
}

function acharChrome() {
  const lugares = [
    process.env.CHROME_PATH,
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium", "/usr/bin/chromium-browser",
  ];
  const chrome = lugares.find(l => l && fs.existsSync(l));
  if (!chrome) throw new Aviso("não achei o Chrome; diga onde ele está em CHROME_PATH");
  return chrome;
}

function opcoesDeVideo(gl) {
  const motor = gl ?? (process.platform === "darwin" ? "metal" : null);
  if (!motor) return [];
  const o = ["--use-gl=angle", `--use-angle=${motor}`];
  return motor === "swiftshader" ? [...o, "--enable-unsafe-swiftshader", "--disable-gpu-compositing"] : o;
}

/** A cena aberta e pronta para desenhar. `falhou` vira verdadeiro se a página der erro de JavaScript. */
async function abrirCena(navegador, endereco) {
  const pagina = await navegador.newPage();
  const cena = { pagina, falhou: false };
  pagina.on("pageerror", e => {
    cena.falhou = true;
    console.error("ERRO DA PÁGINA:", e?.stack ?? e);
  });
  await pagina.setViewport({ width: LARGURA, height: ALTURA, deviceScaleFactor: 1 });
  await pagina.goto(endereco, { waitUntil: "load", timeout: 120_000 });
  const { desenha, placa } = await pagina.evaluate(async () => {
    await window.__ASSETS_READY;
    const gl = document.createElement("canvas").getContext("webgl");
    const nome = gl?.getExtension("WEBGL_debug_renderer_info")?.UNMASKED_RENDERER_WEBGL;
    return { desenha: typeof window.renderAtTime === "function", placa: gl ? gl.getParameter(nome ?? gl.RENDERER) : "não tem" };
  });
  if (!desenha) throw new Aviso("a cena não tem window.renderAtTime");
  console.log("WebGL:", placa);
  cena.info = await pagina.evaluate(() => window.INFO_RENDER ?? null);
  return cena;
}

const desenhar = (cena, t) => cena.pagina.evaluate(async s => { await window.renderAtTime(s); }, t);
const fotografar = (cena, mais) => cena.pagina.screenshot({ type: "jpeg", quality: QUALIDADE, ...mais });

async function quadro(cena, t) {
  await desenhar(cena, t);
  return fotografar(cena);
}

// ---------- o ffmpeg, que recebe os quadros por um cano ----------

function montador(argumentos) {
  const ffmpeg = spawn("ffmpeg", ["-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg", ...argumentos], { stdio: ["pipe", "inherit", "inherit"] });
  let quebra = null;
  const fim = new Promise(ok => {
    ffmpeg.on("error", e => ok(quebra = new Aviso(`o ffmpeg não abriu: ${e.message}`)));
    ffmpeg.on("close", codigo => ok(quebra ??= codigo ? new Aviso(`o ffmpeg parou com o código ${codigo}`) : null));
  });
  ffmpeg.stdin.on("error", () => {});   // o cano fecha quando o ffmpeg cai; quem explica é o código de saída, em `fim`
  return {
    async por(imagem) {
      if (quebra) throw quebra;
      if (!ffmpeg.stdin.write(imagem)) await Promise.race([once(ffmpeg.stdin, "drain").catch(() => {}), fim]);
    },
    async fechar() {
      ffmpeg.stdin.end();
      const erro = await fim;
      if (erro) throw erro;
    },
    /** Desiste no meio. Com SIGTERM, o ffmpeg ficaria esperando o próximo quadro. */
    largar() { ffmpeg.stdin.destroy(); ffmpeg.kill("SIGKILL"); },
  };
}

/** Passa cada instante pela cena e entrega o quadro ao ffmpeg. */
async function filmar(cena, ts, argumentos, aoSair = () => {}) {
  const saida = montador(argumentos);
  try {
    for (const [i, t] of ts.entries()) {
      const imagem = await quadro(cena, t);
      await saida.por(imagem);
      aoSair(i, t, imagem);
    }
    await saida.fechar();
  } catch (e) {
    saida.largar();
    throw e;
  }
}

// ---------- os pedidos ----------

async function fazerFolha(cena, { audit, out, quadros }) {
  if (quadros) fs.mkdirSync(quadros, { recursive: true });
  const { colunas, largura, vao } = FOLHA, linhas = Math.ceil(audit.length / colunas);
  const grade = `scale=${largura}:-2,tile=${colunas}x${linhas}:padding=${vao}:color=white`;
  await filmar(cena, audit, ["-i", "pipe:0", "-vf", grade, "-frames:v", "1", "-q:v", "3", out],
    (i, t, imagem) => { if (quadros) fs.writeFileSync(path.join(quadros, `q-${t}s.jpg`), imagem); });
  console.log("folha ->", path.resolve(out));
}

async function fazerVideo(cena, { audio, duration, fps, out }) {
  const duracao = duration ?? cena.info?.duracao;
  if (!(duracao > 0)) throw new Aviso("a cena não diz a duração (INFO_RENDER.duracao); passe --duration");
  const total = Math.max(1, Math.round(duracao * fps)), comeco = Date.now();
  const segundos = () => (Date.now() - comeco) / 1000;
  const som = audio ? ["-i", audio, "-c:a", "aac", "-b:a", "192k", "-shortest"] : [];
  await filmar(cena, Array.from({ length: total }, (_, i) => i / fps), [
    "-framerate", String(fps), "-i", "pipe:0", ...som,
    "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out,
  ], i => {
    if (i === 0 || i === total - 1 || (i + 1) % 150 === 0) console.log(`quadro ${i + 1}/${total} (${segundos().toFixed(1)} s)`);
  });
  console.log(`pronto -> ${path.resolve(out)} em ${segundos().toFixed(1)} s (${(segundos() / total).toFixed(3)} s por quadro)`);
}

/** Quanto tempo leva desenhar e fotografar. Se a cena conta as próprias partes em window.__PERF, mostra também. */
async function medir(cena, { perfil, sem, rapido }) {
  if (sem) await cena.pagina.addStyleTag({ content: `${sem} { display: none !important }` });
  const contas = () => cena.pagina.evaluate(() => window.__PERF ? { ...window.__PERF } : null);
  const captura = rapido ? { optimizeForSpeed: true, captureBeyondViewport: false } : {};
  const antes = await contas();
  let desenho = 0, foto = 0;
  for (const t of perfil) {
    const a = performance.now();
    await desenhar(cena, t);
    const b = performance.now();
    await fotografar(cena, captura);
    desenho += b - a;
    foto += performance.now() - b;
  }
  const depois = await contas(), n = perfil.length;
  const parte = k => (depois[k] - antes[k]) / n;
  const partes = depois ? ` (camadas ${parte("camadas").toFixed(0)} ms, ${parte("refeitas").toFixed(1)} refeitas, gl ${parte("gl").toFixed(0)} ms)` : "";
  console.log(`por quadro: cena ${(desenho / n).toFixed(0)} ms${partes}, captura ${(foto / n).toFixed(0)} ms`);
}

async function principal() {
  const pedido = lerPedido();
  const html = fs.realpathSync(pedido.html);
  const { launch } = puppeteer();
  const servidor = await servir(path.dirname(html));
  let navegador;
  try {
    navegador = await launch({
      executablePath: acharChrome(),
      headless: true,
      protocolTimeout: 600_000,   // por software, um quadro leva segundos, e as imagens do começo, mais ainda
      args: [
        `--window-size=${LARGURA},${ALTURA}`, "--no-sandbox", "--enable-webgl", "--ignore-gpu-blocklist",
        ...opcoesDeVideo(pedido.gl), ...(process.env.VOX_CHROME_ARGS ?? "").split(/\s+/).filter(Boolean),
      ],
    });
    const cena = await abrirCena(navegador, `http://127.0.0.1:${servidor.address().port}/${encodeURIComponent(path.basename(html))}`);
    if (pedido.info) {
      if (!cena.info) throw new Aviso("a cena não tem window.INFO_RENDER");
      fs.writeFileSync(pedido.info, JSON.stringify(cena.info, null, 1));
      console.log("info ->", path.resolve(pedido.info));
    }
    if (pedido.perfil) await medir(cena, pedido);
    else if (pedido.audit) await fazerFolha(cena, pedido);
    else if (pedido.out) await fazerVideo(cena, pedido);
    if (cena.falhou) process.exitCode = 1;
  } finally {
    await navegador?.close();
    servidor.close();
    servidor.closeAllConnections();
  }
}

principal().catch(e => {
  console.error(e instanceof Aviso ? `erro: ${e.message}` : e);
  process.exitCode = 1;
});
