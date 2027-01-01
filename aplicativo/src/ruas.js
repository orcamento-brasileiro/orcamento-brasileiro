// O mapa das ruas, para a pessoa marcar um lugar: o desenho é do OpenStreetMap, entregue pelo OpenFreeMap, como na página /obras/mapa do site. Precisa de internet.
// Quem entrega o desenho recebe o pedido da região que está na tela, como em qualquer mapa; o ponto marcado, a foto e quem é a pessoa não vão junto.
import "maplibre-gl/dist/maplibre-gl.css";
import maplibregl from "maplibre-gl";
import { caixa, foraDe, pontos, ruaPerto } from "./malha.js";
import malha from "./malha.json";
import { simples } from "./texto.js";

const ESTILO = import.meta.env?.VITE_RUAS || "https://tiles.openfreemap.org/styles/positron";
/** De milésimos de grau (malha.js) para longitude e latitude. */
const grau = (x, y) => [x / 1000 - 75, 6 - y / 1000], milesimos = ([lng, lat]) => [(lng + 75) * 1000, (6 - lat) * 1000];

/** Bairros em ilhas que o desenho do mapa, mais simples, deixou de fora: um ponto no meio de cada uma, na medida da malha. Paquetá, no Rio de Janeiro. */
const ILHAS = { 3304557: [[31893, 28762]] };

/** As cores do papel do site: o chão, a água e o verde; o que é prédio, divisa e estrada de ferro sai. */
function pintarRuas(mapa) {
  for (const { id, type } of mapa.getStyle().layers) {
    if (/building|boundary|railway|aeroway|shield|country/.test(id)) mapa.setLayoutProperty(id, "visibility", "none");
    else if (/^label_(city|town)/.test(id)) mapa.setLayerZoomRange(id, 0, 13);   // de perto, o nome da cidade fica embaixo do ponto
    else if (type === "background") mapa.setPaintProperty(id, "background-color", "#f1ede4");
    else if (id === "water") mapa.setPaintProperty(id, "fill-color", "#bfdcea");
    else if (/^(park|landcover_wood)$/.test(id)) mapa.setPaintProperty(id, "fill-color", "#dfe8d3");
    // As ruas em branco e as avenidas em amarelo claro: de perto, a pessoa procura a rua dela.
    else if (id === "highway_minor") { mapa.setPaintProperty(id, "line-color", "#fff"); mapa.setPaintProperty(id, "line-opacity", 1); mapa.setPaintProperty(id, "line-width", ["interpolate", ["exponential", 1.55], ["zoom"], 12, 1, 15, 4.5, 17, 11, 20, 34]); }
    else if (id === "highway_path") mapa.setPaintProperty(id, "line-color", "#faf8f3");
    else if (/^highway_.*_casing$/.test(id)) mapa.setPaintProperty(id, "line-color", "#e6d5a6");
    else if (/^highway_.*_inner$/.test(id)) mapa.setPaintProperty(id, "line-color", "#f8e9bf");
    else if (/^highway-name-(minor|major)$/.test(id)) { mapa.setPaintProperty(id, "text-color", "#4b473f"); mapa.setPaintProperty(id, "text-halo-color", "#fff"); mapa.setLayoutProperty(id, "text-size", 14); }
  }
}
const abriu = (mapa) => new Promise((certo, erro) => {
  const relogio = setTimeout(() => erro(new Error("demorou")), 15000);
  mapa.once("load", () => { clearTimeout(relogio); certo(); });
  mapa.once("error", (e) => { if (!mapa.isStyleLoaded()) { clearTimeout(relogio); erro(e.error); } });
}).catch((erro) => { mapa.remove(); throw erro; });
/** Abre o mapa dentro de `onde`, com a cidade no meio. Devolve {mapa, marcar, ir, meio, fora, rua}; `mexeu` é chamada quando a pessoa arrasta ou aproxima, e `parou`, depois. */
export async function abrirRuas(onde, { cidade, ponto, mexeu, parou = () => {} }) {
  const aneis = (malha.mun[cidade.ibge]?.slice(2) ?? malha.uf[cidade.uf]).map(pontos), [x0, y0, x1, y1] = caixa(aneis);
  const mapa = new maplibregl.Map({
    container: onde, style: ESTILO, ...(ponto ? { center: ponto, zoom: 17 } : { bounds: [grau(x0, y1), grau(x1, y0)] }), minZoom: 5, maxZoom: 19,
    attributionControl: false, dragRotate: false, pitchWithRotate: false, touchPitch: false,
    locale: { "Map.Title": "Mapa das ruas" },
  });
  mapa.touchZoomRotate.disableRotation();
  await abriu(mapa);
  pintarRuas(mapa);
  if (!ponto) await centro(mapa, cidade);
  mapa.on("movestart", (e) => { if (e.originalEvent) mexeu(); });
  mapa.on("moveend", parou);
  return {
    mapa, marcar: (p, html, anchor = "bottom") => new maplibregl.Marker({ element: Object.assign(document.createElement("div"), { innerHTML: html }), anchor }).setLngLat(p).addTo(mapa), ir: (p, zoom = 17) => mapa.jumpTo({ center: p, zoom }), fora: (p = mapa.getCenter().toArray()) => foraDe([...aneis, ...(ILHAS[cidade.ibge] ?? [])], milesimos(p)), meio: () => mapa.getCenter().toArray(),
    rua: () => ruaPerto(mapa.getZoom() < 14 ? [] : mapa.querySourceFeatures("openmaptiles", { sourceLayer: "transportation_name" }).flatMap(({ geometry: g, properties: p }) => (g.type === "LineString" ? [g.coordinates] : g.type === "MultiLineString" ? g.coordinates : []).map((l) => ({ nome: p.name, l }))), mapa.getCenter().toArray()),
  };
}
/** O centro da cidade é onde o mapa escreve o nome dela: o meio do município costuma cair no mato. */
async function centro(mapa, { nome }) {
  const achar = () => mapa.querySourceFeatures("openmaptiles", { sourceLayer: "place" }).find(({ properties: p }) => /^(city|town|village)$/.test(p.class) && simples(p.name ?? "") === simples(nome));
  for (const zoom of [null, 9, 11]) {
    if (zoom && zoom > mapa.getZoom()) mapa.jumpTo({ zoom });
    await Promise.race([new Promise((r) => mapa.once("idle", r)), new Promise((r) => setTimeout(r, 4000))]);
    const achado = achar();
    if (achado) return void mapa.jumpTo({ center: achado.geometry.coordinates, zoom: 15 });
  }
}
/** As ruas por baixo do mapa do dinheiro (terra.js), que é quem manda: aqui ninguém arrasta. Devolve {andar(meio, aproximação), tirar}. */
export async function abrirFundo(onde, { center, zoom }) {
  const mapa = new maplibregl.Map({ container: onde, style: ESTILO, center, zoom, minZoom: 0, maxZoom: 20, interactive: false, attributionControl: false, fadeDuration: 0, locale: { "Map.Title": "Mapa das ruas" } });
  await abriu(mapa);
  pintarRuas(mapa);
  for (const { id } of mapa.getStyle().layers) if (/^label_(city|town)/.test(id)) mapa.setLayerZoomRange(id, 0, 24);   // aqui não há ponto no meio para o nome atrapalhar
  return {
    // As duas figuras mudam no mesmo instante: um quadro de atraso faria as ruas escorregarem debaixo dos pontos.
    andar(meio, z) { mapa.jumpTo({ center: meio, zoom: z }); mapa.redraw(); },
    medida: () => mapa.resize(), figura: () => { mapa.redraw(); return mapa.getCanvas(); }, tirar: () => mapa.remove(),
  };
}
