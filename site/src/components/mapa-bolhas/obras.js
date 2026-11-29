/**
 * O mapa de bolhas das obras federais (/mapa/obras/): uma bolha por cidade, área proporcional ao que as
 * obras em andamento dali custam, e o clique abrindo as obras daquela cidade uma a uma.
 *
 * Dados: /data/mapa/obras.json (resumo por cidade, gravado por pipeline/…/obras_paradas.py: gravar_mapa)
 * para desenhar, e /data/obras/<UF>.json (o mesmo arquivo do explorador /obras/todas) para a lista da
 * cidade, baixado só quando alguém entra numa cidade daquele estado. A malha e os nomes são os do
 * /mapa/ (/data/mapa/municipios.geojson, estados.geojson, nomes.json): nada de novo no pipeline.
 *
 * É irmão de components/emendas/mapa-emendas.js — mesmo gesto, mesma marcação, outra camada. As duas
 * camadas devem virar um motor só; enquanto não viram, o que muda aqui tem par lá.
 */
(async () => {
  const raiz = document.querySelector(".mapa-bolhas");
  const svg = d3.select("#mapa"), g = svg.append("g");
  const gUf = g.append("g");
  // A malha dos municípios: 5.570 polígonos, desenhados só quando o zoom chega perto (de longe seriam um
  // borrão) e só na primeira vez que chega.
  const gMalha = g.append("g").attr("class", "malha-mun");
  const gBolhas = svg.append("g").attr("class", "camada-bolhas");
  const cartao = document.getElementById("cartao");
  const ZOOM_MALHA = 3.5, ZOOM_TOQUE = 12;

  /** Os valores chegam em R$ mil. */
  const brl = (mil) => {
    const v = mil * 1e3;
    if (v >= 1e9) return "R$ " + (v / 1e9).toLocaleString("pt-BR", { maximumFractionDigits: 2 }) + " bi";
    if (v >= 1e6) return "R$ " + (v / 1e6).toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + " mi";
    return "R$ " + Math.round(v).toLocaleString("pt-BR");
  };
  const curto = (mil) => {
    const v = mil * 1e3;
    if (v >= 1e9) return (v / 1e9).toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + " bi";
    if (v >= 1e6) return Math.round(v / 1e6).toLocaleString("pt-BR") + " mi";
    return Math.round(v / 1e3).toLocaleString("pt-BR") + " mil";
  };
  const nf = (n) => n.toLocaleString("pt-BR");
  const escapar = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const slugDe = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

  const [uf, mun, dados, nomes] = await Promise.all([
    d3.json("/data/mapa/estados.geojson"),
    d3.json("/data/mapa/municipios.geojson"),
    d3.json("/data/mapa/obras.json"),
    d3.json("/data/mapa/nomes.json"),
  ]);

  // O IBGE entrega os polígonos no sentido anti-horário (padrão GeoJSON); o d3 espera o contrário e leria
  // cada um como "o globo inteiro menos o polígono". Inverte polígono a polígono, como o /mapa/.
  for (const geo of [uf, mun]) {
    for (const f of geo.features) {
      const gm = f.geometry;
      for (const p of (gm.type === "Polygon" ? [gm.coordinates] : gm.coordinates)) {
        if (d3.geoArea({ type: "Polygon", coordinates: p }) > 2 * Math.PI) for (const anel of p) anel.reverse();
      }
    }
  }

  const centro = new Map();
  for (const f of mun.features) {
    const id = String(f.properties?.id ?? "");
    if (id) centro.set(id, d3.geoCentroid(f));
  }

  // [n.º de obras, previsto (R$ mil), liberado (R$ mil), quantas paradas, previsto das paradas (R$ mil)]
  const lugares = Object.entries(dados.mun).map(([ibge, d]) => ({
    ibge, n: d[0], previsto: d[1], liberado: d[2], paradas: d[3], previstoParadas: d[4],
    nome: nomes.mun[ibge]?.[0] ?? ibge, uf: nomes.mun[ibge]?.[1] ?? "", c: centro.get(ibge),
  })).filter((d) => d.c && Number.isFinite(d.c[0]));
  const lugarPor = new Map(lugares.map((d) => [d.ibge, d]));

  let soParadas = false;
  const valorDe = (d) => (soParadas ? d.previstoParadas : d.previsto);
  const contaDe = (d) => (soParadas ? d.paradas : d.n);

  const palco = document.getElementById("palco"), main = document.getElementById("main");
  const projecao = d3.geoMercator();
  const caminho = d3.geoPath(projecao);
  // Uma escala só para tudo que está na tela: a ÁREA do círculo é o valor. O teto é baixo de propósito:
  // são 4.653 cidades, e no Sudeste elas são pequenas e grudadas — bolha grande vira mancha.
  const raio = d3.scaleSqrt().range([0, 24]);
  const R_MIN = 1.6;

  let largura = 0, altura = 0, t = d3.zoomIdentity;

  function enquadrar() {
    const r = palco.getBoundingClientRect();
    largura = Math.max(320, r.width); altura = Math.max(320, r.height);
    svg.attr("viewBox", `0 0 ${largura} ${altura}`);
    projecao.fitExtent([[16, 16], [largura - 16, altura - 16]], uf);
    gUf.selectAll("path").data(uf.features).join("path").attr("class", "uf").attr("d", caminho);
    if (malhaPronta) gMalha.selectAll("path").attr("d", caminho);
    desenhar();
  }

  let malhaPronta = false;
  function garantirMalha() {
    if (malhaPronta) return;
    gMalha.selectAll("path").data(mun.features).join("path").attr("d", caminho)
      .attr("data-ibge", (f) => f.properties.id)
      .classed("tem", (f) => lugarPor.has(String(f.properties.id)))
      .on("pointerenter", (ev, f) => { const d = lugarPor.get(String(f.properties.id)); if (d) mostrar(d, ev); })
      .on("pointermove", (ev, f) => { const d = lugarPor.get(String(f.properties.id)); if (d) mostrar(d, ev); })
      .on("pointerleave", () => esconder())
      .on("click", (ev, f) => { const d = lugarPor.get(String(f.properties.id)); if (!d) return; ev.stopPropagation(); abrirMunicipio(d); });
    malhaPronta = true;
    marcarEscolhido();
  }

  /** O território da cidade aberta fica aceso, para o painel e o mapa falarem do mesmo lugar. */
  function marcarEscolhido() {
    if (!malhaPronta) return;
    gMalha.selectAll("path").classed("escolhido", (f) => !!munSel && String(f.properties.id) === munSel.ibge);
  }

  /** As bolhas ficam fora do <g> do zoom, em coordenadas de tela: o tamanho é em pixels e o zoom só as move. */
  function desenhar() {
    const visiveis = lugares.filter((d) => valorDe(d) > 0).map((d) => {
      const p = projecao(d.c);
      return { d, x: t.applyX(p[0]), y: t.applyY(p[1]) };
    }).sort((a, b) => valorDe(b.d) - valorDe(a.d));
    raio.domain([0, d3.max(visiveis, (b) => valorDe(b.d)) || 1]);
    gBolhas.selectAll("circle").data(visiveis, (b) => b.d.ibge).join("circle")
      .attr("class", (b) => "bolha" + (munSel && munSel.ibge === b.d.ibge ? " escolhida" : ""))
      .attr("cx", (b) => b.x).attr("cy", (b) => b.y)
      .attr("r", (b) => Math.max(R_MIN, raio(valorDe(b.d))))
      .on("pointerenter", (ev, b) => mostrar(b.d, ev))
      .on("pointermove", (ev, b) => mostrar(b.d, ev))
      .on("pointerleave", () => esconder())
      .on("click", (ev, b) => { ev.stopPropagation(); abrirMunicipio(b.d); });
    legenda();
  }

  /** Três círculos de referência, nos tamanhos que o mapa está desenhando agora. */
  function legenda() {
    document.querySelector("#legenda .tit").textContent = soParadas
      ? "O que as obras paradas custariam" : "O que as obras em andamento custam";
    const max = raio.domain()[1];
    const refs = [max, max / 4, max / 16].filter((v) => v * 1e3 >= 1e5);
    const el = d3.select("#legenda-bolhas");
    const rMax = Math.max(6, raio(refs[0] ?? 0));
    const alturas = 2 * rMax + 20;
    el.attr("viewBox", `0 0 238 ${alturas}`).attr("height", alturas);
    let x = rMax + 4;
    const marcas = refs.map((v) => {
      const r = Math.max(3, raio(v));
      const m = { v, r, x };
      x += r * 2 + 26;
      return m;
    });
    el.selectAll("g").data(marcas).join((entra) => {
      const gg = entra.append("g");
      gg.append("circle");
      gg.append("text");
      return gg;
    }).each(function (m) {
      d3.select(this).select("circle").attr("cx", m.x).attr("cy", alturas - 16 - m.r).attr("r", m.r);
      d3.select(this).select("text").attr("x", m.x).attr("y", alturas - 4).text(curto(m.v));
    });
  }

  // ---- O cartão que segue o mouse ------------------------------------------------------------
  let preso = null;
  function mostrar(d, ev) {
    if (munSel) return;
    const feito = contaDe(d) ? Math.round((100 * (soParadas ? d.previstoParadas : d.liberado)) / Math.max(1, valorDe(d))) : 0;
    cartao.innerHTML = `
      <h2>${escapar(d.nome)} <span>${escapar(d.uf)}</span></h2>
      <p class="val">${brl(valorDe(d))}<small>em obras${soParadas ? " paradas" : ""}</small></p>
      <p class="sub">${nf(contaDe(d))} obra${contaDe(d) === 1 ? "" : "s"}${soParadas ? " parada" + (d.paradas === 1 ? "" : "s") : " em andamento"}${
        soParadas || !d.paradas ? "" : ` · <b>${nf(d.paradas)} parada${d.paradas === 1 ? "" : "s"}</b> (${brl(d.previstoParadas)})`}${
        soParadas ? "" : `<br>${brl(d.liberado)} já liberados, ${feito}% do previsto`}</p>
      <p class="dica">Clique para ver as obras uma a uma</p>`;
    cartao.hidden = false;
    const r = palco.getBoundingClientRect();
    const x = Math.min(ev.clientX - r.left + 16, r.width - cartao.offsetWidth - 10);
    const y = Math.min(ev.clientY - r.top + 16, r.height - cartao.offsetHeight - 10);
    cartao.style.left = `${Math.max(10, x)}px`;
    cartao.style.top = `${Math.max(10, y)}px`;
    preso = d;
  }
  function esconder() { cartao.hidden = true; preso = null; }

  // ---- A cidade aberta: as obras dela, uma a uma ----------------------------------------------
  const elMun = {
    nome: document.getElementById("mun-nome"), resumo: document.getElementById("mun-resumo"),
    lista: document.getElementById("mun-lista"), conta: document.getElementById("mun-conta"),
    chips: document.getElementById("mun-chips"), busca: document.getElementById("mun-busca"),
    mais: document.getElementById("mun-mais"),
  };
  let munSel = null, munObras = null, munFiltro = "", munBusca = "", munLimite = 40;
  const porUf = new Map();   // UF → promessa com as obras daquele estado
  let indice = null;         // /data/obras/indice.json: as listas de setor, quem paga e situação

  async function carregarUf(sigla) {
    if (!indice) indice = await d3.json("/data/obras/indice.json").catch(() => null);
    if (!porUf.has(sigla)) porUf.set(sigla, d3.json(`/data/obras/${sigla}.json`).then((d) => d.obras).catch(() => []));
    return porUf.get(sigla);
  }

  /** A obra do explorador: [nome, cidade, ibge, setor, quem paga, situação, % feito, previsto, liberado, PAC, (esfera)] */
  const EM_ANDAMENTO = new Set([0, 1]);   // "Em execução" e "Paralisada", na ordem de indice.situacoes
  const I_PARADA = 1;

  async function abrirMunicipio(d) {
    esconder();
    munSel = d; munFiltro = ""; munBusca = ""; munLimite = 40; munObras = null;
    elMun.busca.value = "";
    main.classList.add("com-mun");
    desenhar();
    marcarEscolhido();
    pintarMunicipio();
    const obras = await carregarUf(d.uf);
    if (munSel !== d) return;
    munObras = obras.filter((o) => o[2] === Number(d.ibge) && EM_ANDAMENTO.has(o[5]) && !(o.length > 10 && o[10]));
    pintarMunicipio();
  }

  function fecharMunicipio() {
    munSel = null; munObras = null;
    main.classList.remove("com-mun");
    desenhar();
    marcarEscolhido();
  }

  const filtradas = () => {
    if (!munObras) return [];
    const busca = munBusca.toLowerCase();
    return munObras.filter((o) => {
      if (munFiltro === "paradas" && o[5] !== I_PARADA) return false;
      if (munFiltro && munFiltro !== "paradas" && indice?.setores?.[o[3]] !== munFiltro) return false;
      return !busca || o[0].toLowerCase().includes(busca);
    }).sort((a, b) => (b[7] || 0) - (a[7] || 0));
  };

  function pintarMunicipio() {
    const d = munSel;
    if (!d) return;
    elMun.nome.innerHTML = `${escapar(d.nome)}<small>${escapar(d.uf)}</small>`;
    document.getElementById("mun-cidade").href = `/cidades/${d.uf.toLowerCase()}/${slugDe(d.nome)}/`;
    document.getElementById("mun-todas").href = `/obras/todas?cidade=${d.ibge}`;
    const feito = Math.round((100 * d.liberado) / Math.max(1, d.previsto));
    elMun.resumo.innerHTML = `<b class="grande">${brl(d.previsto)}</b> em ${nf(d.n)} obra${d.n === 1 ? "" : "s"} em andamento`
      + `<span class="sub">${d.paradas ? `${nf(d.paradas)} parada${d.paradas === 1 ? "" : "s"} (${brl(d.previstoParadas)}) · ` : ""}`
      + `${brl(d.liberado)} já liberados, ${feito}% do previsto</span>`;

    if (!munObras) {
      elMun.chips.innerHTML = "";
      elMun.conta.textContent = "";
      elMun.lista.innerHTML = `<li class="nada">Carregando as obras…</li>`;
      elMun.mais.hidden = true;
      return;
    }
    // chips: paradas e os tipos de obra que a cidade tem, do mais caro para o mais barato
    const porSetor = d3.rollup(munObras, (v) => d3.sum(v, (o) => o[7] || 0), (o) => indice?.setores?.[o[3]] ?? "");
    const setores = [...porSetor].filter(([k]) => k && k !== "Não identificado").sort((a, b) => b[1] - a[1]).slice(0, 4).map(([k]) => k);
    const paradas = munObras.filter((o) => o[5] === I_PARADA).length;
    elMun.chips.innerHTML = [["", `Todas · ${munObras.length}`],
      ...(paradas ? [["paradas", `Paradas · ${paradas}`]] : []),
      ...setores.map((s) => [s, s])]
      .map(([v, r]) => `<button type="button" data-f="${escapar(v)}" aria-pressed="${v === munFiltro}">${escapar(r)}</button>`).join("");

    const f = filtradas();
    elMun.conta.textContent = `${Math.min(munLimite, f.length)} de ${nf(f.length)}`;
    elMun.lista.innerHTML = f.length ? f.slice(0, munLimite).map((o) => {
      const parada = o[5] === I_PARADA;
      const paga = indice?.quem_paga?.[o[4]] ?? "";
      const setor = indice?.setores?.[o[3]] ?? "";
      const pct = o[6];
      return `<li>
        <div style="min-width:0">
          <div class="nome">${escapar(o[0])}</div>
          <div class="meta">${escapar(paga)}${setor && setor !== "Não identificado" ? ` · ${escapar(setor)}` : ""}
            · ${parada ? '<span class="parada">parada</span>' : "em execução"}</div>
          ${pct === null || pct === undefined ? "" : `<div class="feito"><span><i style="width:${Math.max(0, Math.min(100, pct))}%"></i></span>${pct}% feito</div>`}
        </div>
        <div class="valor">${brl((o[7] || 0) / 1e3)}<small>${o[8] ? `${brl((o[8] || 0) / 1e3)} liberados` : "nada liberado"}</small></div>
      </li>`;
    }).join("") : `<li class="nada">Nenhuma obra com esse filtro.</li>`;
    elMun.mais.hidden = f.length <= munLimite;
    elMun.mais.textContent = `Mostrar mais ${Math.min(40, f.length - munLimite)} de ${nf(f.length - munLimite)} restantes`;
  }

  document.getElementById("mun-voltar").onclick = fecharMunicipio;
  elMun.busca.oninput = () => { munBusca = elMun.busca.value.trim(); munLimite = 40; pintarMunicipio(); };
  elMun.chips.onclick = (ev) => { const b = ev.target.closest("button"); if (!b) return; munFiltro = b.dataset.f; munLimite = 40; pintarMunicipio(); };
  elMun.mais.onclick = () => { munLimite += 40; pintarMunicipio(); };
  document.getElementById("mun-csv").onclick = () => {
    if (!munSel || !munObras) return;
    const esc = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const txt = ["obra;quem_paga;tipo;situacao;feito_pct;previsto_reais;liberado_reais",
      ...filtradas().map((o) => [o[0], indice?.quem_paga?.[o[4]] ?? "", indice?.setores?.[o[3]] ?? "",
        indice?.situacoes?.[o[5]] ?? "", o[6], o[7], o[8]].map(esc).join(";"))].join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob(["﻿" + txt], { type: "text/csv;charset=utf-8" }));
    a.download = `obras-${munSel.ibge}-${slugDe(munSel.nome)}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
  };

  // ---- Os controles do alto --------------------------------------------------------------------
  document.getElementById("situacao").onclick = (ev) => {
    const b = ev.target.closest("button"); if (!b) return;
    soParadas = b.dataset.s === "paradas";
    for (const o of document.querySelectorAll("#situacao button")) o.setAttribute("aria-pressed", String(o === b));
    desenhar();
    if (munSel) { munFiltro = soParadas ? "paradas" : ""; pintarMunicipio(); }
  };

  const abreCamada = document.getElementById("abre-camada");
  const painelCamada = document.getElementById("painel-camada"), fundoCamada = document.getElementById("fundo-camada");
  abreCamada.onclick = () => {
    const abrir = abreCamada.getAttribute("aria-expanded") !== "true";
    abreCamada.setAttribute("aria-expanded", String(abrir));
    painelCamada.hidden = fundoCamada.hidden = !abrir;
    if (abrir) {
      const r = abreCamada.getBoundingClientRect();
      painelCamada.style.left = `${r.left}px`;
      painelCamada.style.top = `${r.bottom + 4}px`;
      painelCamada.querySelector("a")?.focus();
    }
  };
  fundoCamada.onclick = () => { abreCamada.setAttribute("aria-expanded", "false"); painelCamada.hidden = fundoCamada.hidden = true; };

  const ajuda = document.getElementById("ajuda"), ajudaCaixa = document.getElementById("ajuda-caixa");
  ajuda.onclick = () => {
    const abrir = ajuda.getAttribute("aria-expanded") !== "true";
    ajuda.setAttribute("aria-expanded", String(abrir));
    ajudaCaixa.hidden = !abrir;
  };
  document.getElementById("fora-n").textContent = nf(dados.sem_cidade[0]);
  document.getElementById("fora-v").textContent = brl(dados.sem_cidade[1]);
  document.getElementById("legenda-fora").textContent = `${brl(dados.sem_cidade[1])} em ${nf(dados.sem_cidade[0])} obras`;
  document.getElementById("fonte-data").textContent = (() => {
    const [a, m] = dados.data_base.split("-");
    const meses = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
    return `${meses[Number(m) - 1]} de ${a}`;
  })();

  // ---- Buscar cidade ---------------------------------------------------------------------------
  const campo = document.getElementById("busca-cidade"), listaCidade = document.getElementById("lista-cidade");
  const semAcento = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const ordenadas = [...lugares].sort((a, b) => b.previsto - a.previsto);
  campo.oninput = () => {
    const q = semAcento(campo.value.trim());
    if (q.length < 2) { listaCidade.hidden = true; campo.setAttribute("aria-expanded", "false"); return; }
    const achadas = ordenadas.filter((d) => semAcento(d.nome).includes(q)).slice(0, 12);
    listaCidade.innerHTML = achadas.length
      ? achadas.map((d) => `<li role="option" data-ibge="${d.ibge}"><b>${escapar(d.nome)}</b><small>${escapar(d.uf)}</small><i>${brl(d.previsto)}</i></li>`).join("")
      : `<li class="nada">Nenhuma cidade com obra federal na lista.</li>`;
    listaCidade.hidden = false;
    campo.setAttribute("aria-expanded", "true");
  };
  listaCidade.onclick = (ev) => {
    const li = ev.target.closest("li[data-ibge]"); if (!li) return;
    const d = lugarPor.get(li.dataset.ibge);
    listaCidade.hidden = true; campo.setAttribute("aria-expanded", "false"); campo.value = "";
    if (d) { aproximar(d); abrirMunicipio(d); }
  };

  function aproximar(d) {
    const p = projecao(d.c);
    const k = 9;   // perto o bastante para a malha aparecer, longe o bastante para ver os vizinhos
    zoom.transform(svg.transition().duration(600), d3.zoomIdentity.translate(largura / 2, altura / 2).scale(k).translate(-p[0], -p[1]));
  }

  // ---- Zoom -------------------------------------------------------------------------------------
  const zoom = d3.zoom().scaleExtent([1, 220])
    .on("start", () => svg.classed("arrastando", true))
    .on("zoom", (ev) => {
      t = ev.transform;
      g.attr("transform", t);
      if (t.k >= ZOOM_MALHA) garantirMalha();
      svg.classed("perto", t.k >= ZOOM_MALHA).classed("toca-mun", t.k >= ZOOM_TOQUE);
      desenhar();
    })
    .on("end", () => svg.classed("arrastando", false));
  svg.call(zoom);
  svg.on("click", () => { if (munSel) fecharMunicipio(); });

  enquadrar();
  new ResizeObserver(() => enquadrar()).observe(palco);

  // Com ?cidade=<ibge> no endereço, já abre naquela cidade (é o link das páginas de obras).
  const pedida = new URLSearchParams(location.search).get("cidade");
  if (pedida && lugarPor.has(pedida)) { const d = lugarPor.get(pedida); aproximar(d); abrirMunicipio(d); }
})();
