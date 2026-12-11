#!/usr/bin/env node
/**
 * Render vertical (1080×1920) da cena Vox. Adaptado de scripts/render_video.mjs da skill finn-vox-maps:
 * mesmo servidor HTTP local (nada de file://), mesmo Chrome com WebGL (ANGLE/Metal no Mac), mesmo ffmpeg.
 *
 *   # folha de 8 quadros (um por corte), rápida:
 *   node docs/video-vox/render_vertical.mjs --html docs/video-vox/cena/sp-vox.html --audit 0.9,2.6,5.2,9.9,12.5,16.6,18.6,20.4 --out saida/audit.jpg
 *   # vídeo:
 *   node docs/video-vox/render_vertical.mjs --html docs/video-vox/cena/sp-vox.html --audio mix.wav --out saida/x.mp4
 *   # duração e eventos da trilha que a cena calcula dos tempos da fala (window.INFO_RENDER):
 *   node docs/video-vox/render_vertical.mjs --html docs/video-vox/cena/sp-vox.html --info saida/info.json
 * Sem --duration, usa a duração da cena (INFO_RENDER.duracao).
 *
 * Linux sem GPU: --gl swiftshader troca o ANGLE/Metal pelo WebGL em software do Chrome.
 */
import http from "http";
import fs from "fs";
import os from "os";
import path from "path";
import { spawn } from "child_process";
import { createRequire } from "module";
import { fileURLToPath } from "url";

const AQUI = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(path.join(AQUI, "skill/package.json"));
const puppeteer = require("puppeteer-core");
const W = 1080, H = 1920;

function parseArgs(argv) {
  const out = {};
  for (let i = 2; i < argv.length; i++) if (argv[i].startsWith("--")) {
    const k = argv[i].slice(2);
    out[k] = (argv[i + 1] && !argv[i + 1].startsWith("--")) ? argv[++i] : true;
  }
  return out;
}
const MIME = { ".html": "text/html", ".js": "application/javascript", ".jpg": "image/jpeg", ".png": "image/png", ".json": "application/json", ".svg": "image/svg+xml" };
function servidor(raiz) {
  return new Promise(res => {
    const srv = http.createServer((req, resp) => {
      const fp = path.join(raiz, decodeURIComponent((req.url || "/").split("?")[0]));
      if (fp.startsWith(raiz) && fs.existsSync(fp) && fs.statSync(fp).isFile()) {
        resp.writeHead(200, { "Content-Type": MIME[path.extname(fp).toLowerCase()] || "application/octet-stream" });
        fs.createReadStream(fp).pipe(resp);
      } else { resp.writeHead(404); resp.end(); }
    });
    srv.listen(0, "127.0.0.1", () => res({ srv, port: srv.address().port }));
  });
}
function chrome() {
  for (const c of [process.env.CHROME_PATH, "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/usr/bin/google-chrome", "/usr/bin/chromium"].filter(Boolean))
    if (fs.existsSync(c)) return c;
  throw new Error("Chrome não encontrado; defina CHROME_PATH");
}
const run = (cmd, a) => new Promise((res, rej) => spawn(cmd, a, { stdio: "inherit" }).on("close", c => c === 0 ? res() : rej(new Error(`${cmd} saiu com ${c}`))));

const args = parseArgs(process.argv);
const html = path.resolve(args.html);
const { srv, port } = await servidor(path.dirname(html));
// sem placa de vídeo: WebGL no SwiftShader e o resto da página composto pela CPU (2 s → 0,65 s por quadro na caixa mao, 11/12)
const gl = args.gl === "swiftshader" ? ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--disable-gpu-compositing"]
  : ["--use-gl=angle", "--use-angle=metal"];
const browser = await puppeteer.launch({
  executablePath: chrome(), headless: "new",
  args: ["--no-sandbox", ...gl, ...(process.env.VOX_CHROME_ARGS ? process.env.VOX_CHROME_ARGS.split(" ") : []), "--enable-webgl", "--ignore-gpu-blocklist", `--window-size=${W},${H}`],
});
const page = await browser.newPage();
await page.setViewport({ width: W, height: H, deviceScaleFactor: 1 });
let erro = false;
page.on("pageerror", e => { erro = true; console.error("ERRO DA PÁGINA:", e); });
await page.goto(`http://127.0.0.1:${port}/${path.basename(html)}`, { waitUntil: "load" });
await page.evaluate(() => window.__ASSETS_READY);
console.log("WebGL:", await page.evaluate(() => {
  const g = document.createElement("canvas").getContext("webgl"); const d = g && g.getExtension("WEBGL_debug_renderer_info");
  return d ? g.getParameter(d.UNMASKED_RENDERER_WEBGL) : "?";
}));

const info = await page.evaluate(() => window.INFO_RENDER || {});
if (args.info) { fs.writeFileSync(path.resolve(args.info), JSON.stringify(info, null, 1)); console.log("info ->", path.resolve(args.info)); }
if (!args.duration && info.duracao) args.duration = info.duracao;

if (args.perfil) {
  // quanto leva cada parte de um quadro: a cena (camadas, WebGL) e a captura da tela
  const tempos = String(args.perfil).split(",").map(Number);
  if (args.sem) await page.addStyleTag({ content: args.sem + " { display: none !important }" });  // para medir o que um elemento custa
  let cena = 0, foto = 0;
  for (const t of tempos) {
    let a = Date.now(); await page.evaluate(t => window.renderAtTime(t), t); cena += Date.now() - a;
    a = Date.now(); await page.screenshot({ type: "jpeg", quality: 94, optimizeForSpeed: !!args.rapido, captureBeyondViewport: !args.rapido }); foto += Date.now() - a;
  }
  const P = await page.evaluate(() => window.__PERF);
  const n = tempos.length, ms = v => (v / n).toFixed(0) + " ms";
  console.log(`por quadro: cena ${ms(cena)} (camadas ${ms(P.camadas)}, ${(P.refeitas / n).toFixed(1)} refeitas, gl ${ms(P.gl)}), captura ${ms(foto)}`);
} else if (args.info && !args.audit && !args.out) {
  // só as informações (duração e eventos da trilha)
} else if (args.audit) {
  const tempos = String(args.audit).split(",").map(Number);
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "vox-audit-"));
  for (let i = 0; i < tempos.length; i++) {
    await page.evaluate(t => window.renderAtTime(t), tempos[i]);
    await page.screenshot({ path: path.join(tmp, `c${i}.jpg`), type: "jpeg", quality: 90 });
    if (args.quadros) fs.copyFileSync(path.join(tmp, `c${i}.jpg`), path.join(path.resolve(args.quadros), `q-${tempos[i]}s.jpg`));
  }
  const cols = Math.min(4, tempos.length), rows = Math.ceil(tempos.length / cols);
  await run("ffmpeg", ["-y", "-v", "error", "-framerate", "1", "-i", path.join(tmp, "c%d.jpg"), "-vf", `scale=405:720,tile=${cols}x${rows}:padding=6:color=white`, "-frames:v", "1", path.resolve(args.out)]);
  console.log("folha ->", path.resolve(args.out));
} else {
  const fps = Number(args.fps || 30), total = Math.round(fps * Number(args.duration));
  const out = path.resolve(args.out);
  fs.mkdirSync(path.dirname(out), { recursive: true });
  const ff = spawn("ffmpeg", ["-y", "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", String(fps), "-i", "pipe:0",
    ...(args.audio ? ["-i", path.resolve(args.audio)] : []),
    "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
    ...(args.audio ? ["-c:a", "aac", "-b:a", "192k", "-shortest"] : []), "-movflags", "+faststart", out], { stdio: ["pipe", "inherit", "pipe"] });
  let ferr = ""; ff.stderr.on("data", d => { ferr += d; });
  const t0 = Date.now();
  for (let i = 0; i < total; i++) {
    await page.evaluate(t => window.renderAtTime(t), i / fps);
    const buf = await page.screenshot({ type: "jpeg", quality: 94 });
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once("drain", r));
    if (i % 150 === 0 || i === total - 1) console.log(`quadro ${i + 1}/${total} (${((Date.now() - t0) / 1000).toFixed(1)} s)`);
  }
  ff.stdin.end();
  const code = await new Promise(r => ff.on("close", r));
  if (code !== 0) { console.error(ferr.slice(-1500)); process.exit(1); }
  const s = (Date.now() - t0) / 1000;
  console.log(`pronto -> ${out} em ${s.toFixed(1)} s (${(s / total).toFixed(3)} s por quadro)`);
}
await browser.close();
srv.close();
if (erro) process.exit(1);
