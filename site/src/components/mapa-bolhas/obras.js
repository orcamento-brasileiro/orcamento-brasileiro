/**
 * O mapa das obras federais (/obras/mapa/, a aba "No mapa" da seção de obras): por município (uma bolha por cidade e um traço por rodovia) ou
 * por estado (um círculo por estado, repartido pelo tipo de obra), com a cor do tipo de obra e o clique
 * abrindo as obras do lugar uma a uma.
 *
 * O mapa é do MapLibre sobre o OpenStreetMap (blocos do OpenFreeMap), com uma máscara da cor do papel por
 * cima de tudo o que não é Brasil: de longe sobra o país com as divisas; de perto aparecem as estradas e
 * as cidades com nome.
 *
 * Dados: /data/mapa/obras.json (pipeline/…/obras_paradas.py: gravar_mapa) para desenhar; /data/obras/<UF>.json
 * (o mesmo arquivo do explorador /obras/todas) para a lista do lugar, baixado só quando alguém entra num
 * lugar daquele estado; /data/mapa/rodovias.json (pipeline/…/rodovias.py) para o traçado das BRs; e a malha
 * e os nomes do /mapa/ (municipios.geojson, estados.geojson, nomes.json).
 */
(async () => {
  const main = document.getElementById("main"), palco = document.getElementById("palco");
  const cartao = document.getElementById("cartao");
  const j = (u) => fetch(u).then((r) => { if (!r.ok) throw new Error(`${u}: ${r.status}`); return r.json(); });

  /** Os valores chegam em R$ mil. */
  const brl = (mil) => {
    const v = mil * 1e3;
    if (v >= 1e9) return "R$ " + (v / 1e9).toLocaleString("pt-BR", { maximumFractionDigits: 2 }) + " bi";
    if (v >= 1e6) return "R$ " + (v / 1e6).toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + " mi";
    return "R$ " + Math.round(v).toLocaleString("pt-BR");
  };
  const nf = (n) => n.toLocaleString("pt-BR");
  const plural = (n, um, varios) => `${nf(n)} ${n === 1 ? um : varios}`;
  const escapar = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const semAcento = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const slugDe = (s) => semAcento(s).replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

  const [ufs, mun, dados, nomes, malhaRod] = await Promise.all([
    j("/data/mapa/estados.geojson"), j("/data/mapa/municipios.geojson"), j("/data/mapa/obras.json"),
    j("/data/mapa/nomes.json"), j("/data/mapa/rodovias.json").catch(() => null),
  ]);

  // ---- Os tipos de obra: cor e grupo ---------------------------------------------------------
  // Os sete maiores têm cor própria; o resto do cadastro (Defesa, Cultura, Turismo…) vai em "Outros", e o
  // que veio sem tipo fica em cinza, com nome que diz o que é.
  const SEM_TIPO = "Sem tipo informado", OUTROS = "Outros";
  const CORES = { Transporte: "#1d4f91", "Educação": "#c2913a", "Saúde": "#b04a7a", Urbanismo: "#1a7f7a",
    Agricultura: "#5a8f3c", Saneamento: "#6a4fa3", "Habitação": "#a3401a", [OUTROS]: "#7a7466", [SEM_TIPO]: "#b9b3a6" };
  const GRUPOS = Object.keys(CORES);
  const grupoDe = (nome) => (nome === "Não identificado" ? SEM_TIPO : CORES[nome] ? nome : OUTROS);
  const GRUPO_POR_INDICE = dados.tipos.map(grupoDe);
  /** Os tipos do cadastro (como estão em /data/obras/indice.json) que caem num grupo. */
  const noGrupo = (nomeTipo, grupo) => grupoDe(nomeTipo ?? "Não identificado") === grupo;

  // ---- O que está escolhido no alto ----------------------------------------------------------
  let vista = "mun";        // "mun" | "uf"
  let soParadas = false;
  let tipoSel = null;       // um grupo de GRUPOS, ou null (todos)

  /** As partes de um lugar por grupo de tipo, com os filtros do alto: [[grupo, valor, n.º de obras], …]. */
  function partes(d, comTipo = true) {
    const soma = new Map();
    for (const [i, n, previsto, paradas, previstoParadas] of d[5]) {
      const g = GRUPO_POR_INDICE[i];
      if (comTipo && tipoSel && g !== tipoSel) continue;
      const v = soParadas ? previstoParadas : previsto, c = soParadas ? paradas : n;
      if (!c) continue;
      const s = soma.get(g) ?? [g, 0, 0];
      s[1] += v; s[2] += c;
      soma.set(g, s);
    }
    return [...soma.values()].sort((a, b) => b[1] - a[1]);
  }
  const valorDe = (l) => l.partes.reduce((s, p) => s + p[1], 0);
  const contaDe = (l) => l.partes.reduce((s, p) => s + p[2], 0);
  const corDe = (l) => CORES[l.partes[0]?.[0]] ?? CORES[OUTROS];

  // ---- Os lugares: cidades, rodovias e estados -----------------------------------------------
  const aneis = (g) => (g.type === "Polygon" ? [g.coordinates] : g.coordinates).map((p) => p[0]);
  const centroDe = (g) => {
    const a = aneis(g).sort((x, y) => y.length - x.length)[0];
    return [a.reduce((s, p) => s + p[0], 0) / a.length, a.reduce((s, p) => s + p[1], 0) / a.length];
  };
  const centroMun = new Map(mun.features.map((f) => [String(f.properties.id), centroDe(f.geometry)]));
  const NOME_UF = Object.fromEntries(Object.values(nomes.uf ?? {}).map(([nome, sigla]) => [sigla, nome]));
  const SIGLA_POR_CODIGO = Object.fromEntries(Object.entries(nomes.uf ?? {}).map(([cod, [, sigla]]) => [cod, sigla]));

  const cidades = Object.entries(dados.mun).filter(([ibge]) => centroMun.has(ibge)).map(([ibge, d]) => ({
    tipo: "cidade", id: ibge, ibge, d, c: centroMun.get(ibge), uf: nomes.mun[ibge]?.[1] ?? "",
    nome: nomes.mun[ibge]?.[0] ?? ibge, partes: [],
  }));
  // As obras sem cidade que dizem a rodovia no nome ("…na Rodovia BR-364/AC…") viram um traço na BR dentro
  // daquele estado. A mesma regra, do outro lado, está em pipeline/…/obras_paradas.py (RE_BR): mudou lá, muda aqui.
  const RE_BR = /\bBR[-\s]?(\d{3})\b/i;
  const geoRod = new Map((malhaRod?.features ?? []).map((f) => [`${f.properties.br}/${f.properties.uf}`, f.geometry]));
  const rodovias = Object.entries(dados.rodovias ?? {}).filter(([chave]) => geoRod.has(chave)).map(([chave, d]) => {
    const [br, uf] = chave.split("/");
    return { tipo: "rodovia", id: chave, chave, br, uf, d, geo: geoRod.get(chave), partes: [],
      nome: uf === "DF" ? `${br} no Distrito Federal` : `${br} em ${NOME_UF[uf] ?? uf}` };
  });
  // Uma BR que não passa naquele estado na malha do IBGE fica sem traçado: essas obras só aparecem por estado.
  const semTraco = Object.entries(dados.rodovias ?? {}).filter(([k]) => !geoRod.has(k)).reduce((a, [, v]) => [a[0] + v[0], a[1] + v[1]], [0, 0]);
  const estados = ufs.features.map((f) => {
    const uf = SIGLA_POR_CODIGO[String(f.properties.id)], d = dados.uf[uf];
    return d ? { tipo: "estado", id: uf, uf, d, c: centroDe(f.geometry), geo: f.geometry, nome: NOME_UF[uf] ?? uf, partes: [] } : null;
  }).filter(Boolean);
  const porId = new Map([...cidades, ...rodovias, ...estados].map((l) => [`${l.tipo}:${l.id}`, l]));

  // ---- O mapa -----------------------------------------------------------------------------------
  const mapa = new maplibregl.Map({
    container: "mapa", style: "https://tiles.openfreemap.org/styles/positron",
    bounds: [[-74.5, -34.2], [-33.5, 5.6]], fitBoundsOptions: { padding: 24 },
    minZoom: 2.5, maxZoom: 14, maxBounds: [[-95, -45], [-15, 15]],
    attributionControl: { compact: true }, dragRotate: false, pitchWithRotate: false,
  });
  mapa.touchZoomRotate.disableRotation();
  mapa.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-left");
  await new Promise((ok) => mapa.on("load", ok));

  // Do mapa de fundo ficam as estradas, a água e os nomes das cidades. Saem os nomes de países e continentes
  // e as manchas de parque e de uso do solo, que de longe competem com as bolhas.
  for (const camada of mapa.getStyle().layers) {
    if (/country|continent|park|landcover|landuse|aeroway|boundary/.test(camada.id)) mapa.setLayoutProperty(camada.id, "visibility", "none");
    if (camada.type === "background") mapa.setPaintProperty(camada.id, "background-color", "#f1ede2");
  }
  // Só o Brasil: uma máscara da cor do papel cobre o mundo inteiro, com um furo em cada estado. O MapLibre
  // separa furo de contorno pelo sentido do anel: o do mundo vai num sentido e o de cada estado tem de ir no
  // outro. O IBGE entrega os anéis no mesmo sentido do retângulo, então cada um é posto do avesso se preciso —
  // senão os estados viram preenchimento e a máscara cobre o Brasil junto (estradas e nomes somem).
  const areaComSinal = (anel) => anel.reduce((s, [x1, y1], i) => { const [x2, y2] = anel[(i + 1) % anel.length]; return s + (x1 * y2 - x2 * y1); }, 0);
  const MUNDO = [[-180, -85], [180, -85], [180, 85], [-180, 85], [-180, -85]];
  const sentidoMundo = Math.sign(areaComSinal(MUNDO));
  // O furo é o contorno do país inteiro (rodovias.py grava em "brasil"): um furo por estado deixa o polígono
  // inválido, porque os estados encostam uns nos outros, e o mapa erra o preenchimento em alguns blocos.
  // Sem o contorno, vale o furo por estado.
  const bordas = malhaRod?.brasil ? malhaRod.brasil.coordinates.map((p) => p[0]) : ufs.features.flatMap((f) => aneis(f.geometry));
  const furos = bordas.map((a) => (Math.sign(areaComSinal(a)) === sentidoMundo ? [...a].reverse() : a));
  mapa.addSource("mascara", { type: "geojson", data: { type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [MUNDO, ...furos] } } });
  mapa.addLayer({ id: "mascara", type: "fill", source: "mascara", paint: { "fill-color": "#f7f4ec" } });
  // A malha dos municípios só de perto: de longe, 5.570 contornos seriam um borrão.
  mapa.addSource("municipios", { type: "geojson", data: mun });
  mapa.addLayer({ id: "municipios", type: "line", source: "municipios", minzoom: 6,
    paint: { "line-color": "#191919", "line-opacity": ["interpolate", ["linear"], ["zoom"], 6, 0.08, 9, 0.25], "line-width": 0.6 } });
  // O território do município também responde ao mouse, como no mapa das emendas: passar por cima acende o
  // contorno e mostra o resumo; clicar entra na cidade. Uma camada invisível só para achar o polígono, e duas
  // para acender: a do mouse e a da cidade aberta.
  const SO_ID = (id) => ["==", ["get", "id"], id ?? ""];
  mapa.addLayer({ id: "municipios-toque", type: "fill", source: "municipios", minzoom: 6, paint: { "fill-color": "#000", "fill-opacity": 0 } });
  mapa.addLayer({ id: "municipio-escolhido", type: "fill", source: "municipios", filter: SO_ID(""), paint: { "fill-color": "#0e6b3b", "fill-opacity": 0.12 } });
  mapa.addLayer({ id: "municipio-aceso-fundo", type: "fill", source: "municipios", filter: SO_ID(""), paint: { "fill-color": "#0e6b3b", "fill-opacity": 0.14 } });
  mapa.addLayer({ id: "municipio-aceso", type: "line", source: "municipios", filter: SO_ID(""), paint: { "line-color": "#0e6b3b", "line-width": 1.8 } });
  let aceso = null;
  /** Acende (ou apaga, com null) o contorno de um município. */
  const acender = (ibge) => {
    if (ibge === aceso) return;
    aceso = ibge;
    mapa.setFilter("municipio-aceso-fundo", SO_ID(ibge));
    mapa.setFilter("municipio-aceso", SO_ID(ibge));
  };
  mapa.addSource("ufs", { type: "geojson", data: ufs });
  mapa.addLayer({ id: "ufs", type: "line", source: "ufs", paint: { "line-color": "#191919", "line-opacity": 0.45, "line-width": ["interpolate", ["linear"], ["zoom"], 4, 0.7, 9, 1.4] } });

  const vazio = { type: "FeatureCollection", features: [] };
  mapa.addSource("rodovias", { type: "geojson", data: vazio });
  mapa.addSource("cidades", { type: "geojson", data: vazio });
  // O tamanho vem pronto em pixels (r, w) para o Brasil inteiro e cresce um pouco ao aproximar.
  const comZoom = (prop, perto) => ["interpolate", ["linear"], ["zoom"], 3.5, ["get", prop], 9, ["*", ["get", prop], perto]];
  mapa.addLayer({ id: "rodovias", type: "line", source: "rodovias", layout: { "line-cap": "round", "line-join": "round" },
    paint: { "line-color": ["get", "cor"], "line-opacity": 0.6, "line-width": comZoom("w", 1.8) } });
  mapa.addLayer({ id: "rodovia-escolhida", type: "line", source: "rodovias", filter: ["==", ["get", "id"], ""],
    layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#0e6b3b", "line-width": comZoom("w", 1.8), "line-gap-width": 2 } });
  mapa.addLayer({ id: "cidades", type: "circle", source: "cidades",
    paint: { "circle-color": ["get", "cor"], "circle-opacity": 0.5, "circle-stroke-color": "#f7f4ec", "circle-stroke-width": 0.5,
      "circle-stroke-opacity": 0.7, "circle-radius": comZoom("r", 2.4) } });
  mapa.addLayer({ id: "cidade-escolhida", type: "circle", source: "cidades", filter: ["==", ["get", "id"], ""],
    paint: { "circle-color": ["get", "cor"], "circle-opacity": 0.9, "circle-stroke-color": "#0e6b3b", "circle-stroke-width": 3, "circle-radius": comZoom("r", 2.4) } });

  let roscas = [];   // os marcadores da vista por estado
  /** O círculo de um estado, repartido pelas partes: um SVG, porque são só 27. */
  function rosca(l, R) {
    const total = valorDe(l);
    let a = -Math.PI / 2, fatias = "";
    for (const [g, v] of l.partes) {
      const b = a + (2 * Math.PI * v) / total;
      fatias += b - a >= 2 * Math.PI - 1e-6
        ? `<circle cx="0" cy="0" r="${R}" fill="${CORES[g]}"/>`
        : `<path d="M0 0L${R * Math.cos(a)} ${R * Math.sin(a)}A${R} ${R} 0 ${b - a > Math.PI ? 1 : 0} 1 ${R * Math.cos(b)} ${R * Math.sin(b)}Z" fill="${CORES[g]}"/>`;
      a = b;
    }
    const el = document.createElement("div");
    el.className = "rosca" + (sel === l ? " escolhida" : "");
    el.innerHTML = `<svg width="${2 * R}" height="${2 * R}" viewBox="${-R} ${-R} ${2 * R} ${2 * R}" role="img" aria-label="${escapar(l.nome)}">${fatias}`
      + `<circle class="aro" cx="0" cy="0" r="${R}" fill="none" stroke="#f7f4ec" stroke-width="1.5"/>${R >= 15 ? `<text y="4">${l.uf}</text>` : ""}</svg>`;
    el.onmouseenter = el.onmousemove = (ev) => { const r = palco.getBoundingClientRect(); mostrar(l, { x: ev.clientX - r.left, y: ev.clientY - r.top }); };
    el.onmouseleave = esconder;
    el.onclick = (ev) => { ev.stopPropagation(); abrirLugar(l); };
    return el;
  }

  /** Refaz o desenho com o que está escolhido no alto. */
  function desenhar() {
    for (const l of [...cidades, ...rodovias, ...estados]) l.partes = partes(l.d);
    const porMun = vista === "mun";
    const comObra = (lista) => lista.filter((l) => valorDe(l) > 0);
    const cid = comObra(cidades).sort((a, b) => valorDe(b) - valorDe(a)), rod = comObra(rodovias), est = comObra(estados);
    const maxCid = Math.max(1, ...cid.map(valorDe)), maxRod = Math.max(1, ...rod.map(valorDe));
    mapa.getSource("cidades").setData({ type: "FeatureCollection", features: cid.map((l) => ({ type: "Feature",
      geometry: { type: "Point", coordinates: l.c },
      properties: { id: l.id, cor: corDe(l), r: Math.max(1.8, 22 * Math.sqrt(valorDe(l) / maxCid)) } })) });
    mapa.getSource("rodovias").setData({ type: "FeatureCollection", features: rod.map((l) => ({ type: "Feature", geometry: l.geo,
      properties: { id: l.id, cor: corDe(l), w: Math.max(1.2, 7 * Math.sqrt(valorDe(l) / maxRod)) } })) });
    for (const id of ["cidades", "rodovias", "cidade-escolhida", "rodovia-escolhida"]) mapa.setLayoutProperty(id, "visibility", porMun ? "visible" : "none");
    mapa.setFilter("cidade-escolhida", ["==", ["get", "id"], sel?.tipo === "cidade" ? sel.id : ""]);
    mapa.setFilter("rodovia-escolhida", ["==", ["get", "id"], sel?.tipo === "rodovia" ? sel.id : ""]);
    mapa.setFilter("municipio-escolhido", SO_ID(sel?.tipo === "cidade" ? sel.id : ""));
    for (const m of roscas) m.remove();
    roscas = [];
    if (!porMun) {
      const maxEst = Math.max(1, ...est.map(valorDe));
      for (const l of est.sort((a, b) => valorDe(b) - valorDe(a))) {
        roscas.push(new maplibregl.Marker({ element: rosca(l, Math.max(9, Math.round(44 * Math.sqrt(valorDe(l) / maxEst)))) }).setLngLat(l.c).addTo(mapa));
      }
    }
    // A conta do alto e a legenda dizem o que está na tela.
    const naTela = porMun ? [...cid, ...rod] : est;
    const soma = naTela.reduce((s, l) => [s[0] + contaDe(l), s[1] + valorDe(l)], [0, 0]);
    const oque = `${plural(soma[0], "obra", "obras")}${soParadas ? (soma[0] === 1 ? " parada" : " paradas") : " em andamento"}${tipoSel ? ` · ${tipoSel.toLowerCase()}` : ""}`;
    document.getElementById("conta").innerHTML = `${oque}<br>${brl(soma[1])} · TCU, ${dataBase}`;
    document.getElementById("legenda-tit").textContent = tipoSel
      ? `Só ${tipoSel.toLowerCase()}: o tamanho é o custo dessas obras`
      : porMun ? "Tamanho: o custo das obras. Cor: o tipo que mais pesa" : "Tamanho: o custo das obras. Fatias: os tipos de obra";
    const foraN = (dados.fora?.[0] ?? 0) + semTraco[0], foraV = (dados.fora?.[1] ?? 0) + semTraco[1];
    document.getElementById("legenda-nota").innerHTML = porMun
      ? `Os traços são rodovias. ${plural(foraN, "obra", "obras")} (${brl(foraV)}) sem cidade nem rodovia só aparecem <b>por estado</b>.`
      : "Aqui entram todas as obras do estado: as das cidades, as das rodovias e as do estado todo.";
    pintarTipos();
  }

  /** O tipo de obra: o rótulo da frase, o menu (com o valor de cada tipo no Brasil) e as cores da legenda. */
  function pintarTipos() {
    const brasil = new Map(partes(vista === "mun" ? somaMun : dados.brasil, false).map((p) => [p[0], p[1]]));
    const comValor = GRUPOS.filter((g) => brasil.get(g) > 0 || g === tipoSel);
    document.getElementById("tipo-rotulo").innerHTML = tipoSel
      ? `<span style="display:inline-flex;align-items:center;gap:7px"><i class="ponto" style="background:${CORES[tipoSel]}"></i>${escapar(tipoSel.toLowerCase())}</span>`
      : "todos os tipos";
    document.getElementById("painel-tipo").innerHTML =
      `<button type="button" role="menuitem" data-t="" aria-current="${!tipoSel}">todos os tipos<small>${brl([...brasil.values()].reduce((a, b) => a + b, 0))}</small></button><div class="sep"></div>`
      + comValor.map((g) => `<button type="button" role="menuitem" data-t="${escapar(g)}" aria-current="${g === tipoSel}">`
        + `<i style="background:${CORES[g]}"></i>${escapar(g)}<small>${brl(brasil.get(g) ?? 0)}</small></button>`).join("");
    document.getElementById("legenda-cores").innerHTML = comValor.map((g) =>
      `<li class="${tipoSel && g !== tipoSel ? "apagado" : ""}"><i style="background:${CORES[g]}"></i>${escapar(g === SEM_TIPO ? "Sem tipo" : g)}</li>`).join("");
  }
  // Por município, a fila soma o que está no mapa: as cidades e as rodovias.
  const somaMun = (() => {
    const t = new Map();
    for (const l of [...cidades, ...rodovias]) for (const [i, n, p, par, pp] of l.d[5]) {
      const s = t.get(i) ?? [i, 0, 0, 0, 0];
      s[1] += n; s[2] += p; s[3] += par; s[4] += pp;
      t.set(i, s);
    }
    return [0, 0, 0, 0, 0, [...t.values()]];
  })();

  // ---- O cartão que segue o mouse ------------------------------------------------------------
  const barraTipos = (l) => { const t = valorDe(l) || 1; return `<div class="barra-tipos">${l.partes.map(([g, v]) => `<i style="width:${(100 * v) / t}%;background:${CORES[g]}"></i>`).join("")}</div>`; };
  function mostrar(l, ponto) {
    if (sel) return;
    const n = contaDe(l);
    cartao.innerHTML = `
      <h2>${escapar(l.nome)}${l.tipo === "cidade" ? ` <span>${escapar(l.uf)}</span>` : ""}</h2>
      <p class="val">${brl(valorDe(l))}<small>em ${plural(n, "obra", "obras")}${soParadas ? (n === 1 ? " parada" : " paradas") : ""}</small></p>
      ${barraTipos(l)}
      <div class="linhas-tipo">${l.partes.slice(0, 4).map(([g, v]) => `<span><span>${escapar(g)}</span><span>${brl(v)}</span></span>`).join("")}</div>
      <p class="dica">Clique para ver as obras uma a uma</p>`;
    cartao.hidden = false;
    const r = palco.getBoundingClientRect();
    cartao.style.left = `${Math.max(10, Math.min(ponto.x + 16, r.width - cartao.offsetWidth - 10))}px`;
    cartao.style.top = `${Math.max(10, Math.min(ponto.y + 16, r.height - cartao.offsetHeight - 10))}px`;
  }
  function esconder() { cartao.hidden = true; }

  const lugarEm = (ponto) => {
    const f = mapa.queryRenderedFeatures([[ponto.x - 3, ponto.y - 3], [ponto.x + 3, ponto.y + 3]], { layers: ["cidades", "rodovias"] })[0];
    return f ? porId.get(`${f.layer.id === "cidades" ? "cidade" : "rodovia"}:${f.properties.id}`) : null;
  };
  /** O que está sob o mouse: a bolha ou o traço primeiro; de perto, também o território do município. */
  const alvoEm = (ponto) => {
    if (vista !== "mun") return { lugar: null, ibge: null };
    const l = lugarEm(ponto);
    if (l) return { lugar: l, ibge: l.tipo === "cidade" ? l.id : null };
    const f = mapa.queryRenderedFeatures(ponto, { layers: ["municipios-toque"] })[0];
    const ibge = f ? String(f.properties.id) : null;
    return { lugar: ibge ? porId.get(`cidade:${ibge}`) ?? null : null, ibge };
  };
  mapa.on("mousemove", (ev) => {
    const { lugar, ibge } = alvoEm(ev.point);
    acender(ibge);
    mapa.getCanvas().style.cursor = lugar ? "pointer" : "";
    if (lugar) mostrar(lugar, ev.point); else esconder();
  });
  mapa.on("mouseout", () => { esconder(); acender(null); });
  mapa.on("click", (ev) => {
    const { lugar } = alvoEm(ev.point);
    if (lugar) abrirLugar(lugar); else if (sel) fecharLugar();
  });

  // ---- O lugar aberto: as obras dele, uma a uma ----------------------------------------------
  const elMun = {
    nome: document.getElementById("mun-nome"), resumo: document.getElementById("mun-resumo"),
    lista: document.getElementById("mun-lista"),
    conta: document.getElementById("mun-conta"), chips: document.getElementById("mun-chips"),
    busca: document.getElementById("mun-busca"), mais: document.getElementById("mun-mais"),
  };
  let sel = null, munObras = null, munFiltro = "", munBusca = "", munLimite = 40;
  const porUf = new Map();   // UF → promessa com as obras daquele estado
  let indice = null;         // /data/obras/indice.json: as listas de tipo, quem paga e situação

  async function carregarUf(sigla) {
    if (!indice) indice = await j("/data/obras/indice.json").catch(() => null);
    if (!porUf.has(sigla)) porUf.set(sigla, j(`/data/obras/${sigla}.json`).then((d) => d.obras).catch(() => []));
    return porUf.get(sigla);
  }
  /** A obra do explorador: [nome, cidade, ibge, tipo, quem paga, situação, % feito, previsto, liberado, PAC, (esfera)] */
  const EM_ANDAMENTO = new Set([0, 1]);   // "Em execução" e "Paralisada", na ordem de indice.situacoes
  const I_PARADA = 1;
  const tipoDaObra = (o) => indice?.setores?.[o[3]];
  // A página pública da obra no sistema de onde ela veio vem na posição 14, como "<sistema>:<código>"
  // (obras_paradas.py: _pagina). A mesma tabela está em pages/obras/todas.astro: mudou aqui, muda lá.
  const PAGINAS = {
    fnde: (c) => [`https://simec.mec.gov.br/painelObras/dadosobra.php?obra=${c}`, "Painel de Obras do FNDE", "fotos, vistorias e o andamento medido"],
    mec: (c) => [`https://simec.mec.gov.br/painelObras/dadosobra.php?obra=${c}`, "Painel de Obras do MEC", "fotos, vistorias e o andamento medido"],
    sismob: (c) => [`https://sismobcidadao.saude.gov.br/obra/${c}`, "SISMOB Cidadão", "fotos, empresa contratada e as parcelas pagas"],
    tg: (c) => [`https://portaldatransparencia.gov.br/convenios/${c}`, `convênio ${c} no Portal da Transparência`, "pagamentos, vigência e o processo no Transferegov"],
    dnitm: (c) => [`https://servicos.dnit.gov.br/portalcidadao/?contrato_cgmrr=${encodeURIComponent(c)}`, "Portal Cidadão do DNIT", `o contrato ${c}: trecho, empresa, prazos e o quanto já foi medido e pago`],
    dnitc: (c) => [`https://servicos.dnit.gov.br/portalcidadao/?contrato=${encodeURIComponent(c)}`, "Portal Cidadão do DNIT", `o contrato ${c}: trecho, empresa, prazos e o quanto já foi medido e pago`],
    pncp: (c) => [`https://pncp.gov.br/app/contratos/${c}`, "PNCP", "o contrato no Portal Nacional de Contratações Públicas: objeto, empresa, vigência, valor e os arquivos"],
    cgov: (c) => [`https://contratos.comprasnet.gov.br/transparencia/contratos/${c}`, "Contratos.gov.br", "o contrato no Contratos.gov.br: empresa, objeto, vigência, valores, aditivos e o histórico"],
  };
  // O código é um número, menos no DNIT, que é o contrato como ele escreve ("08 00031/2015").
  const CODIGO = { dnitm: /^\d{2} \d{5}\/\d{4}$/, dnitc: /^\d{2} \d{5}\/\d{4}$/, pncp: /^\d{14}\/\d{4}\/\d+$/ };
  const paginaDe = (o) => {
    const texto = String(o[14] ?? ""), i = texto.indexOf(":");
    const sistema = texto.slice(0, i), codigo = texto.slice(i + 1);
    return i > 0 && PAGINAS[sistema] && (CODIGO[sistema] ?? /^\d+$/).test(codigo) ? PAGINAS[sistema](codigo) : null;
  };
  const linkPagina = (o) => {
    const p = paginaDe(o);
    return p ? `<a class="portal" href="${p[0]}" target="_blank" rel="noopener" title="${escapar(p[2])}">Ver no ${escapar(p[1])} ↗</a>` : "";
  };

  async function abrirLugar(l) {
    esconder();
    sel = l; munFiltro = soParadas ? "paradas" : ""; munBusca = ""; munLimite = 40; munObras = null;
    elMun.busca.value = "";
    main.classList.add("com-mun");
    mapa.resize();
    desenhar();
    pintarLugar();
    const obras = await carregarUf(l.uf);
    if (sel !== l) return;
    munObras = obras.filter((o) => {
      if (!EM_ANDAMENTO.has(o[5]) || (o.length > 10 && o[10])) return false;   // só federais em andamento
      if (tipoSel && !noGrupo(tipoDaObra(o), tipoSel)) return false;
      if (l.tipo === "estado") return true;
      if (l.tipo === "rodovia") {
        if (o[2]) return false;
        const m = RE_BR.exec(o[0]);
        return !!m && `BR-${m[1]}` === l.br;
      }
      return o[2] === Number(l.ibge);
    });
    pintarLugar();
  }
  function fecharLugar() {
    sel = null; munObras = null;
    main.classList.remove("com-mun");
    mapa.resize();
    desenhar();
  }

  const filtradas = () => {
    if (!munObras) return [];
    const busca = semAcento(munBusca);
    return munObras.filter((o) => {
      if (munFiltro === "paradas" && o[5] !== I_PARADA) return false;
      if (munFiltro && munFiltro !== "paradas" && tipoDaObra(o) !== munFiltro) return false;
      return !busca || semAcento(o[0]).includes(busca);
    }).sort((a, b) => (b[7] || 0) - (a[7] || 0));
  };

  function pintarLugar() {
    const l = sel;
    if (!l) return;
    const elCidade = document.getElementById("mun-cidade");
    elMun.nome.innerHTML = l.tipo === "cidade" ? `${escapar(l.nome)}<small>${escapar(l.uf)}</small>` : escapar(l.nome);
    elCidade.hidden = l.tipo !== "cidade";
    if (l.tipo === "cidade") elCidade.href = `/cidades/${l.uf.toLowerCase()}/${slugDe(l.nome)}/`;
    document.getElementById("mun-todas").href = l.tipo === "cidade" ? `/obras/todas?cidade=${l.ibge}`
      : l.tipo === "rodovia" ? `/obras/todas?uf=${l.uf}&q=${encodeURIComponent(l.br)}` : `/obras/todas?uf=${l.uf}`;
    // O resumo vale para o tipo escolhido no alto, mas conta sempre todas as situações.
    const tudo = l.d[5].filter(([i]) => !tipoSel || GRUPO_POR_INDICE[i] === tipoSel)
      .reduce((s, [, n, p, par, pp]) => [s[0] + n, s[1] + p, s[2] + par, s[3] + pp], [0, 0, 0, 0]);
    const extra = l.tipo === "rodovia" ? "O cadastro do TCU registra estas obras só com o estado, sem cidade: quase todas são da rodovia inteira aqui."
      : l.tipo === "estado" ? "Todas as obras do estado: as das cidades, as das rodovias e as que o cadastro registra só com o estado." : "";
    elMun.resumo.innerHTML = `<b class="grande">${brl(tudo[1])}</b> em ${plural(tudo[0], "obra", "obras")} em andamento${tipoSel ? ` · ${escapar(tipoSel.toLowerCase())}` : ""}`
      + `<span class="sub">${tudo[2] ? `${plural(tudo[2], "parada", "paradas")} (${brl(tudo[3])})` : "nenhuma parada"}`
      + `${tipoSel ? "" : ` · ${brl(l.d[2])} já liberados, ${Math.round((100 * l.d[2]) / Math.max(1, l.d[1]))}% do previsto`}</span>`
      + (extra ? `<span class="sub">${extra}</span>` : "");

    if (!munObras) {
      elMun.chips.innerHTML = ""; elMun.conta.textContent = "";
      elMun.lista.innerHTML = `<li class="nada">Carregando as obras…</li>`;
      elMun.mais.hidden = true;
      return;
    }
    const paradas = munObras.filter((o) => o[5] === I_PARADA).length;
    elMun.chips.innerHTML = [["", `Todas · ${nf(munObras.length)}`], ...(paradas ? [["paradas", `Paradas · ${nf(paradas)}`]] : [])]
      .map(([v, r]) => `<button type="button" data-f="${v}" aria-pressed="${v === munFiltro}">${r}</button>`).join("");
    const f = filtradas();
    elMun.conta.textContent = `${nf(Math.min(munLimite, f.length))} de ${nf(f.length)}`;
    elMun.lista.innerHTML = f.length ? f.slice(0, munLimite).map((o) => {
      const parada = o[5] === I_PARADA, paga = indice?.quem_paga?.[o[4]] ?? "", tipo = tipoDaObra(o), pct = o[6];
      const onde = l.tipo === "estado" ? (o[1] ? ` · ${escapar(o[1])}` : " · sem cidade no cadastro") : "";
      return `<li>
        <div style="min-width:0">
          <div class="nome">${escapar(o[0])}</div>
          <div class="meta">${escapar(paga)}${tipo && tipo !== "Não identificado" ? ` · ${escapar(tipo)}` : ""}${onde}
            · ${parada ? '<span class="parada">parada</span>' : "em execução"}</div>
          ${pct === null || pct === undefined ? "" : `<div class="feito"><span><i style="width:${Math.max(0, Math.min(100, pct))}%"></i></span>${pct}% feito</div>`}
          ${linkPagina(o)}
        </div>
        <div class="valor">${brl((o[7] || 0) / 1e3)}<small>${o[8] ? `${brl(o[8] / 1e3)} liberados` : "nada liberado"}</small></div>
      </li>`;
    }).join("") : `<li class="nada">Nenhuma obra com esse filtro.</li>`;
    elMun.mais.hidden = f.length <= munLimite;
    elMun.mais.textContent = `Mostrar mais ${Math.min(40, f.length - munLimite)} de ${nf(f.length - munLimite)} restantes`;
  }

  document.getElementById("mun-voltar").onclick = fecharLugar;
  elMun.busca.oninput = () => { munBusca = elMun.busca.value.trim(); munLimite = 40; pintarLugar(); };
  elMun.chips.onclick = (ev) => { const b = ev.target.closest("button"); if (!b) return; munFiltro = b.dataset.f; munLimite = 40; pintarLugar(); };
  elMun.mais.onclick = () => { munLimite += 40; pintarLugar(); };
  document.getElementById("mun-csv").onclick = () => {
    if (!sel || !munObras) return;
    const esc = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const txt = ["obra;cidade;quem_paga;tipo;situacao;feito_pct;previsto_reais;liberado_reais;pagina_da_obra",
      ...filtradas().map((o) => [o[0], o[1], indice?.quem_paga?.[o[4]] ?? "", tipoDaObra(o) ?? "", indice?.situacoes?.[o[5]] ?? "", o[6], o[7], o[8], paginaDe(o)?.[0] ?? ""].map(esc).join(";"))].join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob(["﻿" + txt], { type: "text/csv;charset=utf-8" }));
    a.download = `obras-${slugDe(sel.id)}-${slugDe(sel.nome)}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
  };

  // ---- Os controles do alto --------------------------------------------------------------------
  const grupo = (id, aoEscolher) => {
    document.getElementById(id).onclick = (ev) => {
      const b = ev.target.closest("button"); if (!b) return;
      for (const o of document.querySelectorAll(`#${id} button`)) o.setAttribute("aria-pressed", String(o === b));
      aoEscolher(b);
    };
  };
  const reabrir = () => { if (sel) abrirLugar(sel); else desenhar(); };
  grupo("vista", (b) => {
    vista = b.dataset.v; esconder();
    if (sel) fecharLugar(); else desenhar();
    // Por estado, o que interessa é o país inteiro: volta para ele se o mapa estava perto de uma cidade.
    if (vista === "uf" && mapa.getZoom() > 5) mapa.fitBounds([[-74.5, -34.2], [-33.5, 5.6]], { padding: 24, duration: 600 });
  });
  grupo("situacao", (b) => { soParadas = b.dataset.s === "paradas"; reabrir(); });
  /** Um pedaço da frase que abre um menu (o tipo de obra). */
  function menu(botaoId, painelId, fundoId) {
    const botao = document.getElementById(botaoId), painel = document.getElementById(painelId), fundo = document.getElementById(fundoId);
    const fechar = () => { botao.setAttribute("aria-expanded", "false"); painel.hidden = fundo.hidden = true; };
    botao.onclick = () => {
      const abrir = botao.getAttribute("aria-expanded") !== "true";
      botao.setAttribute("aria-expanded", String(abrir));
      painel.hidden = fundo.hidden = !abrir;
      if (abrir) {
        const r = botao.getBoundingClientRect();
        painel.style.left = `${r.left}px`;
        painel.style.top = `${r.bottom + 4}px`;
        painel.querySelector("a, button")?.focus();
      }
    };
    fundo.onclick = fechar;
    painel.addEventListener("keydown", (ev) => { if (ev.key === "Escape") { fechar(); botao.focus(); } });
    return fechar;
  }
  const fecharTipo = menu("abre-tipo", "painel-tipo", "fundo-tipo");
  document.getElementById("painel-tipo").onclick = (ev) => {
    const b = ev.target.closest("button"); if (!b) return;
    tipoSel = b.dataset.t || null;
    fecharTipo();
    reabrir();
  };


  const ajuda = document.getElementById("ajuda"), ajudaCaixa = document.getElementById("ajuda-caixa");
  ajuda.onclick = () => {
    const abrir = ajuda.getAttribute("aria-expanded") !== "true";
    ajuda.setAttribute("aria-expanded", String(abrir));
    ajudaCaixa.hidden = !abrir;
  };
  const dataBase = (() => {
    const [a, m] = dados.data_base.split("-");
    return `${["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"][Number(m) - 1]}/${a}`;
  })();
  const somaRod = rodovias.reduce((a, l) => [a[0] + l.d[0], a[1] + l.d[1]], [0, 0]);
  document.getElementById("rod-n").textContent = nf(somaRod[0]);
  document.getElementById("rod-v").textContent = brl(somaRod[1]);
  document.getElementById("fora-n").textContent = nf((dados.fora?.[0] ?? 0) + semTraco[0]);
  document.getElementById("fora-v").textContent = brl((dados.fora?.[1] ?? 0) + semTraco[1]);
  document.getElementById("fonte-data").textContent = dataBase;

  // ---- Buscar cidade ou rodovia -----------------------------------------------------------------
  const campo = document.getElementById("busca-cidade"), listaCidade = document.getElementById("lista-cidade");
  const ordenadas = [...cidades, ...rodovias].sort((a, b) => b.d[1] - a.d[1]);
  campo.oninput = () => {
    const q = semAcento(campo.value.trim());
    if (q.length < 2) { listaCidade.hidden = true; campo.setAttribute("aria-expanded", "false"); return; }
    const achadas = ordenadas.filter((l) => semAcento(l.nome).includes(q)).slice(0, 12);
    listaCidade.innerHTML = achadas.length
      ? achadas.map((l) => `<li role="option" data-chave="${escapar(`${l.tipo}:${l.id}`)}">`
        + `<b>${escapar(l.tipo === "rodovia" ? l.br : l.nome)}</b><small>${escapar(l.tipo === "rodovia" ? `rodovia · ${l.uf}` : l.uf)}</small>`
        + `<i>${brl(l.d[1])}</i></li>`).join("")
      : `<li class="nada">Nenhuma cidade ou rodovia com obra federal na lista.</li>`;
    listaCidade.hidden = false;
    campo.setAttribute("aria-expanded", "true");
  };
  listaCidade.onclick = (ev) => {
    const li = ev.target.closest("li[data-chave]"); if (!li) return;
    const l = porId.get(li.dataset.chave);
    listaCidade.hidden = true; campo.setAttribute("aria-expanded", "false"); campo.value = "";
    if (l) irPara(l);
  };

  /** Vai até o lugar e abre: a busca e o endereço (?cidade=) sempre caem na vista por município. */
  function irPara(l) {
    if (vista !== "mun") {
      vista = "mun";
      for (const o of document.querySelectorAll("#vista button")) o.setAttribute("aria-pressed", String(o.dataset.v === "mun"));
    }
    abrirLugar(l);
    if (l.tipo === "cidade") { mapa.flyTo({ center: l.c, zoom: 9, duration: 700 }); return; }
    // A rodovia é comprida: enquadra o traçado inteiro, não um ponto.
    const pontos = (l.geo.type === "LineString" ? [l.geo.coordinates] : l.geo.coordinates).flat();
    const caixa = pontos.reduce((c, [x, y]) => [[Math.min(c[0][0], x), Math.min(c[0][1], y)], [Math.max(c[1][0], x), Math.max(c[1][1], y)]], [[180, 90], [-180, -90]]);
    mapa.fitBounds(caixa, { padding: 60, duration: 700, maxZoom: 9 });
  }

  desenhar();
  new ResizeObserver(() => mapa.resize()).observe(palco);

  // Mostra o mapa de uma vez, quando o primeiro desenho com tudo no lugar terminou: o fundo já veio com a
  // máscara, sem as camadas escondidas e com as bolhas. Se a rede demorar, mostra assim mesmo em 8 s.
  const mostrarMapa = () => {
    document.getElementById("mapa").classList.add("pronto");
    palco.classList.add("pronto");
    document.getElementById("carregando")?.remove();
  };
  const reserva = setTimeout(mostrarMapa, 8000);
  mapa.once("idle", () => { clearTimeout(reserva); mostrarMapa(); });

  // Com ?cidade=<ibge> no endereço, já abre naquela cidade (é o link das páginas de obras).
  const pedida = new URLSearchParams(location.search).get("cidade");
  if (pedida && porId.has(`cidade:${pedida}`)) irPara(porId.get(`cidade:${pedida}`));
})();
