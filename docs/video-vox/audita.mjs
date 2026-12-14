// Instantes para a folha de contato de uma cidade: um quadro por momento do vídeo, tirados das marcas e dos tempos.
//   node docs/video-vox/audita.mjs <pasta da cidade>   → imprime "t1,t2,..." para o --audit do render_vertical.mjs
import fs from "node:fs";
import path from "node:path";
const P = process.argv[2];
const ler = (f, v) => { const w = {}; new Function("window", fs.readFileSync(path.join(P, f), "utf8"))(w); return w[v] ?? w; };
const T = ler("assets/tempos.js"), C = ler("assets/cidade.js", "CIDADE"), M = C.M;
const norm = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]/g, "");
const FR = Object.fromEntries(T.FRASES.map(f => [f.id, f]));
function tt(spec) {
  const m = /^([a-z])(?:(\^|\$)|\|([a-z])|:([^#>+\-]+)(?:#(\d+))?(>)?)([+-]\d*\.?\d+)?$/.exec(spec);
  const [, f, borda, g, palavra, k, , off] = m;
  let t = borda ? (borda === "^" ? FR[f].t0 : FR[f].t1) : g ? (FR[f].t1 + FR[g].t0) / 2
    : T.TEMPOS.filter(p => p.f === f && norm(p.w) === palavra)[(+k || 1) - 1].t0;
  return t + (off ? +off : 0);
}
const q = [tt("a$") - .3, tt("b:recebeu") + 1.6, tt(M.bPm) + .8, tt(M.bUma) + 1.8, tt(M.rProp) + .7, tt(M.rFederal) + 1.2,
  tt("c^") + 1.6, tt(M.cV0) + .7, tt(M.cV3) + .6, tt(M.cOutros) + .9, ...(M.cComenta ? [tt(M.cComenta) + .9] : []), tt(M.dAl) + .9, tt(M.dNota) + .8, tt(M.dIntSelo) + .4];
if (C.tem.e) q.push(tt(M.ePref) + 1, C.tem.dcl ? tt(M.eLimite) + .5 : tt(M.ePref) + 2, C.tem.capag ? tt(M.eNota) + .7 : tt(M.ePref) + 2.5);
if (C.tem.f) q.push(tt(M.fRel) + .6);
if (C.tem.g) q.push(tt(M.gDe) + 1.2);
q.push(T.DURACAO - .5);
console.log(q.map(x => x.toFixed(2)).join(","));
