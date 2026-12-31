/**
 * O mapa das emendas no celular (até 760 px): páginas que rolam, em vez do mapa de arrastar do computador.
 *
 *   #         o Brasil: a busca, um rosto por estado e a lista dos estados
 *   #CE       o estado: as cidades pintadas pelo valor e a lista delas
 *   #2307304  a cidade: a mesma lista do computador (#mun, em mapa-emendas.js), em página inteira
 *
 * O endereço diz a tela: o "voltar" do celular volta uma tela, e o link de uma cidade pode ser mandado a alguém.
 * Os filtros (político, ano e tipo) ficam numa folha só. Quem guarda o estado e faz as contas é o mapa-emendas.js,
 * que chama esta função com o que ela usa (x).
 *
 * Regra das listas e do mapa: número ao lado de um rosto é sempre o que aquela pessoa mandou, nunca o total do lugar.
 *
 * No modo dos deputados estaduais (x.estadual) as telas são as mesmas, com o Brasil pintado pelo valor de cada estado, sem
 * rosto: um deputado só manda para o estado dele. O botão que troca de modo (x.troca) vem no alto de cada tela.
 */
window.mapaEmendasCelular = function (x) {
  const { ANOS, DF, NOME_UF, uf, mun, lugares, lugarPor, caras, escapar, brl, porExtenso, curto, semAcento, estadual, signal } = x;
  const QUEM = estadual ? "deputado" : "parlamentar";
  const cel = document.getElementById("cel"), folha = document.getElementById("filtros-cel");
  const filtroCidade = document.getElementById("mun-filtro-cel");   // o filtro da cidade vem depois do nome e do total dela
  const nb = (t) => t.replace(/ /g, "\u00a0");
  const SIGLA = {}, COD = {};
  for (const d of lugares) { SIGLA[d.ibge.slice(0, 2)] = d.u; COD[d.u] = d.ibge.slice(0, 2); }
  // "do Ceará", "da Bahia", "de São Paulo".
  const DO = new Set(["AC", "AM", "AP", "CE", "DF", "ES", "MA", "PA", "PI", "PR", "RJ", "RN", "RS", "TO"]);
  const doEstado = (cod) => `${DO.has(SIGLA[cod]) ? "do" : ["BA", "PB"].includes(SIGLA[cod]) ? "da" : "de"} ${NOME_UF[cod]}`;
  const LUPA = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"></circle><path d="M20 20l-3.5-3.5"></path></svg>`;
  const ir = (h) => `#${h}`;
  const irEstado = (sigla) => ir(estadual && sigla === "DF" ? DF : sigla);   // nos estados, o DF é Brasília: a lista de uma cidade só não diz nada

  // ---- O que está escolhido -----------------------------------------------------------------
  const PLURAL = { Individual: "Emendas individuais", Bancada: "Emendas de bancada", Relator: "Emendas de relator", "Comissão": "Emendas de comissão", Pix: "Emendas Pix" };
  const oQue = (e) => e.autor ?? PLURAL[e.tipo] ?? (estadual ? "Todos os deputados" : "Todos os políticos");
  const quando = (e) => (e.iAno === ANOS.length ? `de ${ANOS[0]} a ${ANOS.at(-1)}` : `em ${ANOS[e.iAno]}`);
  const linhaFiltro = (e) => `<button type="button" class="linha-filtro" data-filtros>
    <svg width="18" height="14" viewBox="0 0 18 14" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M0 2h18M3 7h12M6 12h6"></path></svg>
    <span>${escapar(oQue(e))}, <b>${e.iAno === ANOS.length ? quando(e) : nb(quando(e))}</b></span><u>Mudar</u></button>`;
  const naConta = (d, e) => x.valorDe(d) > 0 && !(e.semDF && d.ibge === DF);

  function estados(e) {
    if (estadual) return estadual.estados().filter((g) => g.v > 0).sort((a, b) => b.v - a.v);
    const por = new Map();
    for (const d of lugares) {
      if (!naConta(d, e)) continue;
      const cod = d.ibge.slice(0, 2), g = por.get(cod) ?? { cod, sigla: d.u, nome: NOME_UF[cod], v: 0, n: 0 };
      g.v += x.valorDe(d); g.n++; por.set(cod, g);
    }
    return [...por.values()].map((g) => ({ ...g, quem: x.rostos("uf", g.sigla)?.[0] })).sort((a, b) => b.v - a.v);
  }

  // ---- As linhas das listas -------------------------------------------------------------------
  /** O lugar com o total dele; embaixo, menor, quem mais mandou, com o valor da pessoa. */
  function linha(href, nome, v, quem, resto = "") {
    const sub = quem ? `${x.cara(quem[0], "p")}<span>${escapar(quem[0])} mandou ${nb(brl(quem[1]))}</span>` : resto;
    return `<li><a href="${href}"><span class="cima"><b>${escapar(nome)}</b><b class="v">${nb(brl(v))}</b></span>${sub ? `<span class="baixo">${sub}</span>` : ""}</a></li>`;
  }
  const cidades = (n) => `${n.toLocaleString("pt-BR")} ${n === 1 ? "cidade" : "cidades"}`;

  // ---- As cores: até cinco faixas, com cortes redondos tirados dos próprios valores -------------------
  const CORES = ["#dfe7d6", "#b5cfb0", "#7fae86", "#2f7a4b", "#0e5a33"], SEM = "#efeade";
  const REDONDOS = d3.range(0, 8).flatMap((p) => [1, 2, 5].map((m) => m * 10 ** p));
  function faixas(vals) {
    const s = [...vals].sort(d3.ascending), max = s.at(-1) ?? 0;
    const cortes = [...new Set([0.3, 0.6, 0.85, 0.96].map((q) => d3.quantileSorted(s, q) ?? 0)
      .map((v) => d3.least(REDONDOS, (r) => Math.abs(Math.log(r / Math.max(v, 1))))))].filter((c) => c < max && c > (s[0] ?? 0));
    const cores = CORES.slice(CORES.length - cortes.length - 1);
    const junto = (a, b) => { const [na, ua] = curto(a).split(" "), [, ub] = curto(b).split(" "); return `${ua === ub ? na : nb(`${na} ${ua}`)} a ${nb(curto(b))}`; };
    const nomes = cores.map((_, i) => (i === 0 ? (cortes.length ? `até ${nb(curto(cortes[0]))}` : "") : i === cortes.length ? `mais de ${nb(curto(cortes.at(-1)))}` : junto(cortes[i - 1], cortes[i])));
    return { cor: (v) => (v > 0 ? cores[d3.bisectLeft(cortes, v)] : SEM),
      escura: (v) => v > 0 && CORES.indexOf(cores[d3.bisectLeft(cortes, v)]) >= 3,
      legenda: cortes.length ? `<ol class="escala" aria-label="Cores do mapa, em reais">${cores.map((c, i) => `<li><i style="background:${c}"></i>${nomes[i]}</li>`).join("")}</ol>` : "" };
  }

  // ---- O Brasil ------------------------------------------------------------------------------------
  const largura = () => Math.max(260, cel.clientWidth - 2 * parseFloat(getComputedStyle(cel).paddingLeft));
  /** Os estados pequenos do Nordeste ficam uns sobre os outros: cada marca cede o mínimo para todas ficarem inteiras. */
  function separar(marcas, r, w, h) {
    const dentro = () => { for (const m of marcas) { m.x = Math.max(r + 2, Math.min(w - r - 2, m.x)); m.y = Math.max(r + 2, Math.min(h - r - 8, m.y)); } };
    d3.forceSimulation(marcas).force("x", d3.forceX((m) => m.x0).strength(0.2)).force("y", d3.forceY((m) => m.y0).strength(0.2))
      .force("c", d3.forceCollide(r + 3).strength(1).iterations(6)).force("dentro", dentro).stop().tick(300);
    dentro();
  }
  // As siglas vão por cima de todos os rostos: nenhuma some atrás do vizinho.
  const sigla = (g, cx, cy) => `<g transform="translate(${cx.toFixed(1)},${cy.toFixed(1)})"><rect class="selo" x="-11.5" y="-7" width="23" height="14" rx="7"></rect><text y="4">${g.sigla}</text></g>`;
  function mapaBrasil(es, e) {
    const w = largura(), proj = d3.geoMercator().fitWidth(w - 16, uf), c = d3.geoPath(proj);
    const h = Math.ceil(c.bounds(uf)[1][1]) + 8, t = proj.translate(); proj.translate([t[0] + 2, t[1] + 4]);
    const comRosto = es.some((g) => g.quem), por = new Map(es.map((g) => [g.cod, g])), f = comRosto ? null : faixas(es.map((g) => g.v));
    const r = comRosto ? Math.max(13, Math.min(18, w / 22)) : 10.5;
    const marcas = uf.features.filter((o) => por.has(String(o.properties.id))).map((o) => {
      const [px, py] = proj(d3.geoCentroid(o)); return { g: por.get(String(o.properties.id)), x: px, y: py, x0: px, y0: py };
    });
    separar(marcas, r, w, h);
    const svg = `<svg class="mapa-cel" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="group" aria-label="Mapa do Brasil: toque num estado">
      <clipPath id="cel-redondo" clipPathUnits="objectBoundingBox"><circle cx=".5" cy=".5" r=".5"></circle></clipPath>
      ${uf.features.map((o) => { const g = por.get(String(o.properties.id)), p = `<path class="uf" d="${c(o)}"${f ? ` style="fill:${f.cor(g?.v ?? 0)}"` : ""}></path>`; return g ? `<a href="${ir(g.sigla)}" tabindex="-1" aria-hidden="true">${p}</a>` : p; }).join("")}
      ${marcas.sort((a, b) => a.y - b.y).map(({ g, x: mx, y: my }) => {
        const foto = g.quem && caras[g.quem[0]]?.mini, diz = `${g.nome}: ${brl(g.v)}${g.quem ? `. Quem mais mandou: ${g.quem[0]}, ${brl(g.quem[1])}` : ""}`;
        return `<a class="marca" href="${ir(g.sigla)}" aria-label="${escapar(diz)}" transform="translate(${mx.toFixed(1)},${my.toFixed(1)})">
          ${foto ? `<circle class="aro" r="${r}"></circle><image href="${escapar(foto)}" x="${-r}" y="${-r}" width="${2 * r}" height="${2 * r}" clip-path="url(#cel-redondo)"></image>` : ""}
          ${foto ? "" : sigla(g, 0, 0)}</a>`;
      }).join("")}${comRosto ? `<g class="siglas" aria-hidden="true">${marcas.map((m) => sigla(m.g, m.x, m.y + r)).join("")}</g>` : ""}</svg>`;
    return svg + (comRosto ? `<p class="nota-mapa">O rosto é do parlamentar que mais mandou para o estado${e.iAno === ANOS.length ? "" : ` ${quando(e)}`}.</p>` : f.legenda);
  }

  // Nos estados: cada um pintado pelo valor, com a sigla escrita nele; os miúdos do litoral levam a sigla no mar.
  const NO_MAR = new Set(["RN", "PB", "PE", "AL", "SE", "ES", "RJ"]);
  const HACHURA = (id) => `<pattern id="${id}" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="5" height="5" class="h1"></rect><rect width="1.5" height="5" class="h2"></rect></pattern>`;
  function mapaDosEstados(es, faltam) {
    const w = largura(), proj = d3.geoMercator().fitWidth(w - 26, uf), c = d3.geoPath(proj);
    const h = Math.ceil(c.bounds(uf)[1][1]) + 8, t = proj.translate(); proj.translate([t[0] + 2, t[1] + 4]);
    const f = faixas(es.map((g) => g.v)), por = new Map(es.map((g) => [g.cod, g])), falta = new Set(faltam.map((g) => g.cod));
    const feicoes = uf.features.map((o) => { const cod = String(o.properties.id); return { o, cod, sigla: SIGLA[cod], g: por.get(cod), falta: falta.has(cod) }; });
    const nomes = feicoes.map(({ o, sigla: s, g }) => {
      const [[, y0], [x1, y1]] = c.bounds(o), [cx, cy] = proj(d3.geoCentroid(o)), mar = NO_MAR.has(s);
      const go = s === "GO";   // abre lugar para a sigla do DF, que fica dentro dele
      return { s, mar, x: mar ? x1 + 3 : cx - (go ? 9 : 0), y: (mar ? (y0 + y1) / 2 : cy) + (go ? 12 : 4), claro: !mar && g && f.escura(g.v) };
    });
    let antes = -99;   // as siglas do Nordeste, uma embaixo da outra
    for (const n of nomes.filter((x) => x.mar).sort((a, b) => a.y - b.y)) { n.y = Math.max(n.y, antes + 12.5); antes = n.y; }
    return `<svg class="mapa-cel" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="group" aria-label="Mapa do Brasil: toque num estado"><defs>${HACHURA("cel-sem-dados")}</defs>
      ${feicoes.map(({ o, sigla: s, g, falta: sem }) => { const p = `<path class="uf" d="${c(o)}" style="fill:${sem ? "url(#cel-sem-dados)" : f.cor(g?.v ?? 0)}"></path>`;
        return g || sem ? `<a href="${irEstado(s)}" aria-label="${escapar(g ? `${g.nome}: ${brl(g.v)}` : `${NOME_UF[COD[s]]}: sem dados`)}">${p}</a>` : p; }).join("")}
      <g class="siglas-uf" aria-hidden="true">${nomes.map((n) => `<text x="${n.x.toFixed(1)}" y="${n.y.toFixed(1)}"${n.mar ? ' text-anchor="start"' : ""}${n.claro ? ' class="claro"' : ""}>${n.s}</text>`).join("")}</g></svg>${f.legenda}`;
  }
  const LISTA = (nomes) => (nomes.length < 2 ? nomes.join("") : `${nomes.slice(0, -1).join(", ")} e ${nomes.at(-1)}`);
  function semDados(es, e) {
    const de = (falta) => es.filter((g) => g.falta === falta).map((g) => g.nome).sort((a, b) => a.localeCompare(b, "pt"));
    const linhaDe = (nomes, diz) => (nomes.length ? `<p class="nota-mapa falta"><i></i><span>${diz}: ${LISTA(nomes)}</span></p>` : "");
    return linhaDe(de("ano"), `Sem dados de ${ANOS[e.iAno]}`) + linhaDe(de("tipo"), "Não separam as emendas Pix");
  }
  function linhaEstadual(g, e) {
    const partes = [e.autor || !g.n ? "" : `${cidades(g.n)}, ${g.dep} deputados`, estadual.soIndicado(g) ? "Só o indicado: a fonte não diz quanto foi pago" : ""].filter(Boolean);
    return linha(irEstado(g.sigla), g.nome, g.v, null, partes.length ? `<span>${partes.join(". ")}</span>` : "");
  }
  function telaBrasilEstadual(e) {
    const todosEs = estadual.estados(), es = estados(e), { total, onde } = estadual.resumo(todosEs), mostra = todos ? es : es.slice(0, ESTADOS), dele = es[0]?.v ?? 0;
    return `${campo("Buscar sua cidade")}${x.troca()}
      ${linhaFiltro(e)}
      ${e.autor ? `<div class="pessoa-cel">${x.cara(e.autor, "g")}<div>` : "<div><div>"}
        <h2>${e.autor ? (dele > 0 ? `${porExtenso(dele)} em emendas` : "Nenhuma emenda nesse ano") : `${porExtenso(total)} em emendas`}</h2>
        <p class="sub">${e.autor ? `${escapar(e.autor)}${x.legenda2(e.autor) ? ` · ${escapar(x.legenda2(e.autor))}` : ""}` : `pagos ${onde.replace("no DF", "no Distrito Federal")}`}</p></div></div>
      ${mapaDosEstados(es, todosEs.filter((g) => g.falta))}
      ${semDados(todosEs, e)}
      ${e.autor ? "" : `<h3 class="cabeca">Estado por estado</h3>`}
      <ol class="lugares">${mostra.map((g) => linhaEstadual(g, e)).join("")}</ol>
      ${es.length > mostra.length ? `<button type="button" class="mais" data-todos>Mostrar os ${es.length} estados</button>` : ""}
      <h3 class="cabeca">Mais sobre emendas</h3>
      <ul class="outras"><li><a href="/emendas/">O que são as emendas</a></li><li><a href="/emendas/estados/">O que cada estado publica</a></li></ul>
      <details class="como"><summary>Como ler o mapa e de onde vêm os dados</summary>
        <p>São as emendas dos deputados estaduais e distritais, pagas com o dinheiro de cada estado. Emendas de blocos, bancadas e comissões entram no total, mas não têm rosto: são de um grupo.</p>
        ${[...document.querySelectorAll("#ajuda-caixa p")].slice(1).map((q) => q.outerHTML.replace(' id="fonte-mapa"', "")).join("")}</details>`;
  }

  const ESTADOS = 8;
  let todos = false;   // a lista inteira (de estados ou de cidades) aberta
  function telaBrasil(e) {
    const es = estados(e), total = d3.sum(es, (g) => g.v), mostra = todos ? es : es.slice(0, ESTADOS);
    const comRosto = es.some((g) => g.quem);
    return `${campo("Buscar sua cidade")}${x.troca()}
      ${linhaFiltro(e)}
      ${e.autor ? `<div class="pessoa-cel">${x.cara(e.autor, "g")}<div>` : "<div><div>"}
        <h2>${total > 0 ? `${porExtenso(total)} em emendas` : "Nenhuma emenda paga"}</h2>
        <p class="sub">${e.autor ? `${escapar(e.autor)}${x.legenda2(e.autor) ? ` · ${escapar(x.legenda2(e.autor))}` : ""}<br>` : ""}${e.semDF ? "sem contar Brasília" : "contando Brasília"}</p></div></div>
      ${mapaBrasil(es, e)}
      ${es.length ? `<h3>Estado por estado</h3><p class="sub cabeca">${comRosto ? "quanto cada um recebeu e, embaixo, o parlamentar que mais mandou" : e.autor ? "quanto mandou para cada um" : "quanto cada um recebeu"}</p>
      <ol class="lugares">${mostra.map((g) => linha(ir(g.sigla), g.nome, g.v, g.quem, `<span>${cidades(g.n)}</span>`)).join("")}</ol>
      ${es.length > mostra.length ? `<button type="button" class="mais" data-todos>Mostrar os ${es.length} estados</button>` : ""}` : ""}
      <h3 class="cabeca">Mais sobre emendas</h3>
      <ul class="outras"><li><a href="/emendas/">O que são as emendas</a></li><li><a href="/emendas/explorar/">Explorar por área, tipo e lugar</a></li><li><a href="/emendas/buscar/">Buscar emenda por emenda</a></li></ul>
      <details class="como"><summary>Como ler o mapa e de onde vêm os dados</summary>
        <p>O valor é o que foi pago a quem recebeu em cada cidade, não o endereço da obra. Emendas de bancada, de comissão e de relator entram no total, mas não têm rosto: são de um grupo.</p>
        <p><b>Brasília</b> fica fora da soma: concentra órgãos e entidades com sede lá. <button type="button" data-df>${e.semDF ? "Contar Brasília" : "Tirar Brasília"}</button></p>
        ${document.getElementById("fonte-mapa").outerHTML.replace(' id="fonte-mapa"', "")}</details>`;
  }
  const campo = (diz, inteiro = diz) => `<div class="campo-cel"><label>${LUPA}<input type="search" id="cel-busca" placeholder="${diz}" aria-label="${inteiro}" autocomplete="off"></label><ul id="cel-achadas" hidden></ul></div>`;

  // ---- O estado --------------------------------------------------------------------------------------
  const CIDADES = 10;
  let busca = "";
  const doEstadoLista = (cod, e) => lugares.filter((d) => d.ibge.startsWith(cod) && x.valorDe(d) > 0).sort((a, b) => x.valorDe(b) - x.valorDe(a));
  function mapaEstado(cod, ds) {
    const fs = mun.features.filter((o) => String(o.properties.id).startsWith(cod)), w = largura(), alto = Math.round(Math.min(w, Math.max(260, innerHeight * 0.52)));
    const proj = d3.geoMercator().fitExtent([[2, 14], [w - 2, alto - 4]], { type: "FeatureCollection", features: fs }), c = d3.geoPath(proj);
    const f = faixas(ds.map(x.valorDe));
    // O nome das cidades que mais receberam, enquanto couber sem um cobrir o outro.
    const postos = [];
    for (const d of ds.slice(0, 14)) {
      if (postos.length === 5) break;
      const [px, py] = proj(d.c), meia = d.n.length * 3.4 + 6, cx = Math.max(meia, Math.min(w - meia, px)), cy = py - 8 < 12 ? py + 18 : py - 8;
      if (postos.some((p) => Math.abs(p.cx - cx) < p.meia + meia && Math.abs(p.cy - cy) < 17) || postos.some((p) => Math.abs(p.cx - px) < p.meia + 4 && Math.abs(p.cy - 4 - py) < 9)) continue;
      postos.push({ d, px, py, cx, cy, meia });
    }
    return `<svg class="mapa-cel" viewBox="0 0 ${w} ${alto}" width="${w}" height="${alto}" role="group" aria-label="Mapa ${escapar(doEstado(cod))}: toque numa cidade">
      ${fs.map((o) => { const d = lugarPor.get(String(o.properties.id)), p = `<path class="mun-cel" d="${c(o)}" style="fill:${f.cor(d ? x.valorDe(d) : 0)}"></path>`; return d ? `<a href="${ir(d.ibge)}" tabindex="-1" aria-hidden="true">${p}</a>` : p; }).join("")}
      <g class="nomes-cel" aria-hidden="true">${postos.map((p) => `<circle cx="${p.px.toFixed(1)}" cy="${p.py.toFixed(1)}" r="2.8"></circle><text x="${p.cx.toFixed(1)}" y="${p.cy.toFixed(1)}">${escapar(p.d.n)}</text>`).join("")}</g></svg>${f.legenda}`;
  }
  function listaEstado(cod, e) {
    const t = semAcento(busca.trim()), ds = doEstadoLista(cod, e), f = t ? ds.filter((d) => x.casa(d, t)) : ds, mostra = todos ? f : f.slice(0, CIDADES);
    return f.length ? `<ol class="lugares">${mostra.map((d) => linha(ir(d.ibge), d.n, x.valorDe(d), x.rostos("mun", d.ibge)?.[0])).join("")}</ol>
      ${f.length > mostra.length ? `<button type="button" class="mais" data-todos>Mostrar as ${cidades(f.length)}</button>` : ""}` : `<p class="nada">${t ? "Nenhuma cidade com esse nome recebeu com esse filtro." : "Nenhuma cidade recebeu com esse filtro."}</p>`;
  }
  /** O alto do estado, no modo deles: o total inclui o que não diz a cidade, e a tela conta quando não há dado ou só há o indicado. */
  function resumoDoEstado(cod, e, n) {
    const g = estadual.estados().find((o) => o.cod === cod), aviso = g.falta || !g.v ? "" : estadual.aviso(g.sigla);
    if (g.falta) return `<p class="sub">${g.falta === "tipo" ? "A fonte não separa as emendas Pix das outras." : `Sem dados de ${ANOS[e.iAno]}. O estado só publica ${estadual.anosDe(g.sigla)}.`}</p>`;
    return `<p class="sub"><b>${porExtenso(g.v)}</b> ${quando(e)}, para ${cidades(n)}</p>
      ${aviso ? `<p class="sub">${aviso}</p>` : ""}${g.sem / g.v >= 0.01 ? `<p class="sub">${nb(brl(g.sem))} sem a cidade informada.</p>` : ""}`;
  }
  function telaEstado(cod, e) {
    const ds = doEstadoLista(cod, e), total = d3.sum(ds, x.valorDe);
    return `<a class="volta" href="#">← Brasil</a>
      <h2 class="lugar">${escapar(NOME_UF[cod])}</h2>
      ${estadual ? resumoDoEstado(cod, e, ds.length) : `<p class="sub"><b>${porExtenso(total)}</b> ${quando(e)}, para ${cidades(ds.length)}</p>`}
      ${x.troca()}
      ${ds.length ? mapaEstado(cod, ds) : ""}
      ${linhaFiltro(e)}
      ${estadual && !ds.length ? "" : `${campo("Buscar cidade", `Buscar cidade ${doEstado(cod)}`)}
      <p class="sub cabeca">${x.temRosto() ? `quanto cada cidade recebeu e, embaixo, o ${QUEM} que mais mandou` : e.autor ? `quanto ${escapar(e.autor)} mandou para cada cidade` : "quanto cada cidade recebeu"}</p>
      <div id="cel-lista">${listaEstado(cod, e)}</div>`}`;
  }

  // ---- A cidade: a faixa com o território dela, e a lista de mapa-emendas.js logo embaixo ------------------------
  function telaCidade(d, e) {
    const cod = d.ibge.slice(0, 2), alvo = mun.features.find((o) => String(o.properties.id) === d.ibge), w = cel.clientWidth, alto = 116;
    const proj = d3.geoMercator().fitExtent([[w * 0.2, 16], [w * 0.8, alto - 16]], alvo), c = d3.geoPath(proj);
    const [a, b] = [proj.invert([0, 0]), proj.invert([w, alto])], folga = Math.max(1.2, b[0] - a[0]);
    const perto = mun.features.filter((o) => { const p = lugarPor.get(String(o.properties.id))?.c; return p && o !== alvo && p[0] > a[0] - folga && p[0] < b[0] + folga && p[1] < a[1] + folga && p[1] > b[1] - folga; });
    return `<svg class="tira" viewBox="0 0 ${w} ${alto}" width="${w}" height="${alto}" aria-hidden="true">${perto.map((o) => `<path d="${c(o)}"></path>`).join("")}<path class="esta" d="${c(alvo)}"></path></svg>
      ${estadual && d.ibge === DF ? `<a class="volta" href="#">← Brasil</a>` : `<a class="volta" href="${ir(SIGLA[cod])}">← ${escapar(NOME_UF[cod])}</a>`}`;
  }

  // ---- Qual tela, e o caminho de volta ------------------------------------------------------------------------
  function rota() {
    const h = location.hash.slice(1).toUpperCase();
    if (lugarPor.has(h)) return { cidade: lugarPor.get(h) };
    return COD[h] ? { cod: COD[h] } : {};
  }
  let largPintada = 0;
  function pintar() {
    if (!x.noCelular()) return;
    const e = x.estado(), r = rota();
    largPintada = cel.clientWidth;
    cel.classList.toggle("cidade", !!r.cidade);
    cel.innerHTML = r.cidade ? telaCidade(r.cidade, e) : r.cod ? telaEstado(r.cod, e) : (estadual ? telaBrasilEstadual : telaBrasil)(e);
    filtroCidade.innerHTML = r.cidade ? x.troca() + linhaFiltro(e) : "";
    if (r.cod && busca) document.getElementById("cel-busca").value = busca;
  }
  /** Abre a tela do endereço: a cidade é aberta (ou fechada) no mapa-emendas.js. */
  function abrir() {
    const { cidade } = rota();
    pintar();
    if (cidade) return x.abrirMunicipio(cidade);
    x.fecharMunicipio();
  }
  const pilha = [], alturas = new Map();
  let atual = location.hash.slice(1), clicou = false;
  addEventListener("hashchange", () => {
    const novo = location.hash.slice(1);
    if (!x.noCelular() || novo === atual) return;
    const voltou = !clicou;
    if (voltou) { if (pilha.at(-1) === novo) pilha.pop(); } else pilha.push(atual);
    atual = novo; clicou = false; busca = ""; todos = voltou && alturas.get(novo)?.todos === true;
    abrir();
    scrollTo(0, voltou ? alturas.get(novo)?.y ?? 0 : 0);
  }, { signal });
  cel.addEventListener("click", (ev) => {
    const a = ev.target.closest("a");
    if (a) {
      const h = a.getAttribute("href");
      if (!h?.startsWith("#")) return;
      if (a.classList.contains("volta") && pilha.length && pilha.at(-1) === h.slice(1)) { ev.preventDefault(); history.back(); return; }
      alturas.set(atual, { y: scrollY, todos }); clicou = h.slice(1) !== atual;
      return;
    }
    const b = ev.target.closest("button"); if (!b) return;
    if (b.dataset.filtros !== undefined) abrirFiltros();
    else if (b.dataset.df !== undefined) x.alternarBrasilia();
    else if (b.dataset.todos !== undefined) {
      const n = cel.querySelectorAll(".lugares > li").length, y = scrollY, { cod } = rota();
      todos = true;
      if (cod) document.getElementById("cel-lista").innerHTML = listaEstado(cod, x.estado()); else pintar();
      scrollTo(0, y);
      cel.querySelectorAll(".lugares > li > a")[n]?.focus({ preventScroll: true });
    }
  });
  filtroCidade.addEventListener("click", (ev) => { if (ev.target.closest("[data-filtros]")) abrirFiltros(); });
  cel.addEventListener("input", (ev) => {
    if (ev.target.id !== "cel-busca") return;
    const { cod } = rota(), achadas = document.getElementById("cel-achadas");
    if (cod) { busca = ev.target.value; document.getElementById("cel-lista").innerHTML = listaEstado(cod, x.estado()); return; }
    const t = ev.target.value.trim(), ds = t ? x.acharCidades(t).slice(0, 8) : [];
    achadas.hidden = !t;
    achadas.innerHTML = ds.map((d) => { const v = x.valorDe(d); return `<li><a href="${ir(d.ibge)}"><b>${escapar(d.n)}</b> <small>${escapar(d.u)}</small><i>${v > 0 ? nb(brl(v)) : "nada pago"}</i></a></li>`; }).join("")
      || `<li class="nada">Nenhuma cidade com esse nome.</li>`;
  });
  cel.addEventListener("keydown", (ev) => {   // "Ir" no teclado do celular abre a primeira cidade achada
    if (ev.target.id === "cel-busca" && ev.key === "Enter") cel.querySelector(rota().cod ? "#cel-lista a" : "#cel-achadas a")?.click();
  });

  // ---- A folha dos filtros: escolhe-se tudo e só então o mapa muda ---------------------------------------------------
  let rascunho = null;
  function pintarFiltros() {
    const f = rascunho, op = (grupo, v, t) => `<button type="button" data-${grupo}="${escapar(v)}" aria-pressed="${String(f[grupo]) === String(v)}">${t}</button>`;
    document.getElementById("fc-autor").innerHTML = f.autor
      ? `<div class="escolhido">${x.cara(f.autor)}<span><b>${escapar(f.autor)}</b><small>${escapar(x.legenda2(f.autor))}</small></span><button type="button" data-autor="">Tirar</button></div>`
      : `<div class="campo-cel"><label>${LUPA}<input type="search" id="fc-busca" placeholder="Todos. Digite um nome" aria-label="${document.getElementById("fc-quem").textContent}" autocomplete="off"></label></div><ul id="fc-achados"></ul>`;
    document.getElementById("fc-anos").innerHTML = ANOS.map((a, i) => op("ano", i, a)).reverse().join("") + op("ano", ANOS.length, `${ANOS[0]} a ${ANOS.at(-1)}, somados`);
    document.getElementById("fc-tipos").innerHTML = (estadual ? [["", "Todos"], ["Pix", "Pix"]] : [["", "Todos"], ["Individual", "Individual"], ["Bancada", "Bancada"], ["Comissão", "Comissão"], ["Relator", "Relator"], ["Pix", "Pix"]]).map(([v, t]) => op("tipo", v, t)).join("");
    // Os dados de cada político não vêm separados por tipo: com um escolhido, o tipo sai da folha.
    document.getElementById("fc-tipo").hidden = !!f.autor;
  }
  function abrirFiltros() {
    const e = x.estado();
    rascunho = { autor: e.autor, ano: e.iAno, tipo: e.tipo };
    pintarFiltros(); folha.showModal(); folha.scrollTop = 0;
  }
  async function acharAutores(texto) {
    const lista = document.getElementById("fc-achados"), t = semAcento(texto.trim());
    if (!t) { lista.innerHTML = ""; return; }
    lista.innerHTML = `<li class="nada">Procurando…</li>`;
    const autores = await x.carregarAutores().then((p) => p.autores).catch(() => null);
    if (!document.getElementById("fc-busca") || semAcento(document.getElementById("fc-busca").value.trim()) !== t) return;   // já digitou outra coisa
    if (!autores) { lista.innerHTML = `<li class="nada">Não deu para carregar os nomes agora.</li>`; return; }
    const f = Object.entries(autores).filter(([n]) => n !== "Sem Informação" && semAcento(n).includes(t)).sort((a, b) => b[1].t - a[1].t).slice(0, 8);
    lista.innerHTML = f.map(([n]) => `<li><button type="button" data-autor="${escapar(n)}">${x.cara(n)}<span><b>${escapar(n)}</b><small>${escapar(x.legenda2(n))}</small></span></button></li>`).join("") || `<li class="nada">Ninguém com esse nome.</li>`;
  }
  folha.addEventListener("input", (ev) => { if (ev.target.id === "fc-busca") acharAutores(ev.target.value); });
  folha.addEventListener("click", async (ev) => {
    const b = ev.target.closest("button"); if (!b) return;
    const { ano, tipo, autor } = b.dataset;
    if (b.id === "fc-fechar") { folha.close(); return; }
    if (b.id === "fc-ver") { const f = rascunho; b.disabled = true; try { await x.aplicar(f); } finally { b.disabled = false; } folha.close(); return; }
    if (ano !== undefined) rascunho.ano = +ano;
    else if (tipo !== undefined) rascunho.tipo = tipo;
    else if (autor !== undefined) { rascunho.autor = autor || null; if (autor) rascunho.tipo = ""; }
    else return;
    const y = folha.scrollTop; pintarFiltros(); folha.scrollTop = y;
    folha.querySelector(ano !== undefined ? `[data-ano="${ano}"]` : tipo !== undefined ? `[data-tipo="${tipo}"]` : autor ? "[data-autor]" : "#fc-busca")?.focus({ preventScroll: true });
  });

  return {
    pintar, abrir,
    /** A barra de endereço do celular entra e sai e muda só a altura: só a largura refaz a tela. */
    redimensionar() { if (cel.clientWidth !== largPintada) pintar(); },
    /** Para o Brasil, com o filtro que acabou de ser escolhido ("Ver outras cidades" de um político). */
    aoBrasil() { alturas.set(atual, { y: scrollY, todos }); clicou = true; todos = false; location.hash = ""; },
    guardar: () => ({ y: scrollY, todos }),
    retomar(g) { todos = !!g.todos; },
  };
};
