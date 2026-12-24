/**
 * O mapa das emendas no computador, e as contas que o celular usa (mapa-emendas-celular.js).
 *
 * O mesmo mapa mostra dois conjuntos de dados, nunca somados: as emendas do Congresso (dinheiro da União) e as dos
 * deputados estaduais e distritais (dinheiro de cada estado). O botão do alto troca um pelo outro sem recarregar a página:
 * o bloco volta à marcação original e montar() roda de novo. O endereço guarda a escolha (?de=estaduais).
 * O que muda no modo dos estados (ESTADUAL):
 * - o Brasil mostra quanto cada estado pagou, sem rosto: um deputado só manda para o estado dele;
 * - nem todo estado publica todo ano, e alguns só publicam o que foi indicado: o mapa e os textos dizem isso;
 * - Brasília entra: lá são os distritais, e o dinheiro é gasto lá.
 */
(() => {
const raiz = document.querySelector(".mapa-emendas");
let terras = null;   // os contornos dos estados e das cidades: baixados uma vez só, valem para os dois modos
const contornos = () => (terras ??= Promise.all([d3.json("/data/mapa/estados.geojson"), d3.json("/data/mapa/municipios.geojson")]).then((geos) => {
  // O IBGE entrega os polígonos no sentido anti-horário (padrão GeoJSON); o d3 espera o contrário e
  // leria cada um como "o globo inteiro menos o polígono" — o que estoura o contorno e joga os
  // centróides no antípoda. Inverte polígono a polígono, como faz src/mapa/pagina.html.
  for (const geo of geos) {
    for (const f of geo.features) {
      const gm = f.geometry;
      for (const p of (gm.type === "Polygon" ? [gm.coordinates] : gm.coordinates)) {
        if (d3.geoArea({ type: "Polygon", coordinates: p }) > 2 * Math.PI) for (const anel of p) anel.reverse();
      }
    }
  }
  return geos;
}));

/** Monta o mapa. `signal` desliga os ouvintes da janela quando o modo troca; `de` diz de onde se veio: a cidade aberta e o zoom. */
async function montar(ESTADUAL, signal, trocarPara, de) {
  const BASE = ESTADUAL ? raiz.dataset.baseEstadual : raiz.dataset.base;   // a pasta versionada dos dados (bucket; localmente, a cópia em /data/)
  const AUTORES = ESTADUAL ? "deputados" : "autores";
  let ondeEstou = () => ({});
  raiz.addEventListener("click", (ev) => {
    const b = ev.target.closest("button[data-de]");
    if (b && b.getAttribute("aria-pressed") !== "true") trocarPara(b.dataset.de === "estaduais", ondeEstou());
  }, { signal });
  const svg = d3.select("#mapa"), g = svg.append("g");
  // A cara do autor escolhido vira o preenchimento das bolhas. Em objectBoundingBox o mesmo
  // padrão serve a todos os círculos: cada um recorta a foto no seu próprio tamanho.
  const defs = svg.append("defs");
  if (ESTADUAL) defs.html(`<pattern id="sem-dados" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" class="h1"></rect><rect width="1.6" height="6" class="h2"></rect></pattern>`);
  const padrao = defs.append("pattern").attr("id", "cara-autor")
    .attr("patternContentUnits", "objectBoundingBox").attr("width", 1).attr("height", 1);
  const padraoImg = padrao.append("image").attr("width", 1).attr("height", 1)
    .attr("preserveAspectRatio", "xMidYMid slice");

  const gUf = g.append("g");
  // A malha dos municípios: desenhada só quando o zoom chega perto (ZOOM_MALHA), e só na primeira vez
  // que chega — são 5.570 polígonos, e de longe seriam um borrão.
  const gMalha = g.append("g").attr("class", "malha-mun");
  const ZOOM_MALHA = 3.5, ZOOM_NOMES = 6, NOMES_MAX = 40;
  // O território só responde ao mouse de perto (ZOOM_TOQUE): no nível do estado, passar por cima de
  // cada municipiozinho acendendo tudo atrapalha; ali quem fala pelo município é a bolha.
  const ZOOM_TOQUE = 12;
  let malhaPronta = false;
  function garantirMalha() {
    if (malhaPronta) return;
    // De perto, o território também é porta de entrada: passar o mouse acende o município e mostra o
    // rótulo dele; o clique entra na cidade, como o clique na bolha. Assim ninguém precisa adivinhar
    // que é no retrato que se clica (o CSS liga os eventos só com #mapa.toca-mun).
    const lugarDe = (f) => lugarPor.get(String(f.properties.id));
    gMalha.selectAll("path").data(mun.features).join("path").attr("d", caminho)
      .attr("data-ibge", (f) => f.properties.id)
      .classed("tem", (f) => !!lugarDe(f))
      // Sem raise() aqui: mover o nó no DOM entre o toque e o solta engole o clique no celular.
      .on("pointerenter", (ev, f) => { const d = lugarDe(f); if (d) mostrar(d, ev); })
      .on("pointermove", (ev, f) => { const d = lugarDe(f); if (d) mostrar(d, ev); })
      .on("pointerleave", (ev) => esconder(false, ev))
      .on("click", (ev, f) => { const d = lugarDe(f); if (!d) return; ev.stopPropagation(); abrirMunicipio(d); });
    malhaPronta = true;
  }
  // Bolhas e grupos ficam fora do <g> do zoom, em coordenadas de tela: o tamanho do marcador é em
  // pixels, e a cada passo do zoom eles só mudam de lugar; ao fim do gesto, os grupos são refeitos.
  const gBolhas = svg.append("g").attr("class", "camada-bolhas"), gGrupos = svg.append("g").attr("class", "camada-grupos");
  const gNomes = svg.append("g").attr("class", "camada-nomes");   // nomes dos maiores municípios à vista, de perto
  const gDentro = svg.append("g").attr("class", "camada-dentro"); // dentro do município: os parlamentares dele, espalhados no território
  const projecao = d3.geoMercator(), caminho = d3.geoPath(projecao);
  const cartao = document.getElementById("cartao");
  // No celular ninguém "clica": a dica do cartão usa a palavra do aparelho.
  const verbo = (ev) => (ev?.pointerType === "touch" || matchMedia("(hover: none)").matches ? "Toque" : "Clique");

  const brl = (mil) => {                      // valores chegam em R$ mil
    const v = mil * 1e3;
    if (v >= 1e9) return "R$ " + (v / 1e9).toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + " bi";
    if (v >= 1e6) return "R$ " + (v / 1e6).toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + " mi";
    return "R$ " + Math.round(v).toLocaleString("pt-BR");
  };

  /** O total da cidade, por extenso: "R$ 57,6 milhões", "R$ 642 mil". */
  const porExtenso = (mil) => {
    const [n, nome] = mil >= 1e6 ? [mil / 1e6, "bilh"] : mil >= 1e3 ? [mil / 1e3, "milh"] : [mil, ""];
    const t = n.toLocaleString("pt-BR", { maximumFractionDigits: nome ? 1 : 0 });
    return `R$\u00a0${t}${nome ? `\u00a0${nome}${parseFloat(t.replace(",", ".")) < 2 ? "ão" : "ões"}` : t === "0" ? "" : "\u00a0mil"}`;
  };

  const [[uf, mun], dados, caras, rostosUf] = await Promise.all([
    contornos(),
    d3.json(`${BASE}/municipios.json`),
    d3.json(`${BASE}/autores.json`),   // foto, partido e casa de cada parlamentar
    ESTADUAL ? null : d3.json(`${BASE}/rostos-uf.json`).catch(() => null),   // quem mais mandou para cada estado, ano a ano
  ]);
  if (signal.aborted) return;   // trocou de modo antes de os dados chegarem

  for (const a of Object.values(caras)) if (a.foto) { a.mini = `${BASE}/${a.foto.replace("fotos/", "mini/")}`; a.foto = `${BASE}/${a.foto}`; }

  /** O número do selo, curto: "3,2 bi", "642 mi", "98 mil". */
  const curto = (mil) => {
    const v = mil * 1e3;
    if (v >= 1e9) return (v / 1e9).toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + " bi";
    if (v >= 1e6) return (v / 1e6).toLocaleString("pt-BR", { maximumFractionDigits: ESTADUAL && v < 1e7 ? 1 : 0 }) + " mi";
    return Math.round(v / 1e3).toLocaleString("pt-BR") + " mil";
  };
  const escapar = (s) => String(s).replace(/[&<>"]/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  /** A cara do autor: foto quando é gente, monograma quando é bancada, comissão ou o relator. */
  function cara(nome, tam = "") {
    const p = caras[nome];
    if (p && p.foto) return `<img class="cara ${tam}" src="${escapar(p.mini)}" alt="" loading="lazy"
      onerror="this.replaceWith(Object.assign(document.createElement('span'),
        {className:'cara ${tam} vazia', textContent:${JSON.stringify(sigla(nome))}}))">`;
    return `<span class="cara ${tam} vazia">${escapar(sigla(nome))}</span>`;
  }
  function sigla(nome) {
    const limpo = nome.replace(/^(Bancada d[oae]s?|Comissão d[oae]s?|Bloco( Deputado)?)\s*/i, "").trim();
    return limpo.split(/\s+/).filter((p) => p.length > 2).slice(0, 2).map((p) => p[0]).join("").toUpperCase() || "?";
  }
  /** Linha de apoio do autor. Comissão, bancada e relator são colegiados: não têm cara, e dizer
   *  "sem foto" soaria defeito — o que falta mesmo é só a dos parlamentares que não casaram. */
  const colegiado = (nome) => (ESTADUAL ? !!caras[nome]?.col : /^(bancada|comissão|comissao|relator)/i.test(nome));
  const legenda2 = (nome) => {
    const p = caras[nome];
    if (ESTADUAL) return !p ? "" : p.col ? `Emenda coletiva · ${p.uf}` : `${p.casa} · ${partidoDe(nome) || p.uf}`;
    if (p) return `${p.casa}${p.partido ? ` · ${p.partido}` : ""}${p.uf ? `-${p.uf}` : ""}`;
    return colegiado(nome) ? "colegiado do Congresso" : "não achei no cadastro";
  };
  // De que estado é a bancada, pelo próprio nome. Só bancada: a emenda de bancada é, por lei, do
  // estado dela, então vê-la noutro estado só pode ser o endereço de quem recebeu. Um deputado de
  // outro estado mandando para uma entidade daqui é comum e legítimo — esse não se marca.
  const UF_BANCADA = new Map(Object.entries({
    "Acre": "AC", "Alagoas": "AL", "Amapá": "AP", "Amazonas": "AM", "Bahia": "BA", "Ceará": "CE",
    "Distrito Federal": "DF", "Espírito Santo": "ES", "Goiás": "GO", "Maranhão": "MA",
    "Mato Grosso": "MT", "Mato Grosso do Sul": "MS", "Minas Gerais": "MG", "Paraná": "PR",
    "Paraíba": "PB", "Pará": "PA", "Pernambuco": "PE", "Piauí": "PI", "Rio de Janeiro": "RJ",
    "Rio Grande do Norte": "RN", "Rio Grande do Sul": "RS", "Rondônia": "RO", "Roraima": "RR",
    "Santa Catarina": "SC", "Sergipe": "SE", "São Paulo": "SP", "Tocantins": "TO",
  }));
  function ufDaBancada(nome) {
    const m = /^Bancada d[aeo]s? (.+)$/i.exec(nome || "");
    return m ? UF_BANCADA.get(m[1].trim()) ?? null : null;
  }
  /** Partido e estado, curto ("PL-SP"), para ir ao lado do nome; vazio quando não há. */
  const partidoDe = (nome) => {
    const p = caras[nome];
    return p?.partido ? `${p.partido}${p.uf ? `${p.partido === "sem partido" ? ", " : "-"}${p.uf}` : ""}` : "";
  };

  // Centróide de cada município a partir da própria malha: nada de novo no pipeline.
  const centro = new Map();
  for (const f of mun.features) {
    const id = String(f.properties?.id ?? f.properties?.codarea ?? f.id ?? "");
    if (id) centro.set(id, d3.geoCentroid(f));
  }

  const ANOS = dados.anos;
  const lugares = Object.entries(dados.mun)
    .map(([ibge, d]) => ({ ibge, ...d, c: centro.get(ibge) }))
    .filter((d) => d.c && Number.isFinite(d.c[0]));
  const lugarPor = new Map(lugares.map((d) => [d.ibge, d]));
  const COD_UF = Object.fromEntries(lugares.map((d) => [d.u, d.ibge.slice(0, 2)]));
  const semCentro = Object.keys(dados.mun).length - lugares.length;
  if (semCentro) console.warn(`${semCentro} municípios sem centróide na malha`);

  // Começa no último ano (2026, em andamento); "tudo" (iAno === ANOS.length) soma todos. Nos estados, no último ano
  // fechado: no meio do ano quase nada foi pago, e os estados ficam sem comparação.
  let iAno = ESTADUAL ? Math.max(0, ANOS.indexOf(Math.min(ANOS.at(-1), new Date().getFullYear() - 1))) : ANOS.length - 1;
  let semDF = !ESTADUAL;
  let autorSel = null, serieAutor = null;   // serieAutor: Map ibge → série anual só desse autor
  let filtroTipo = "";                      // "" = todos os tipos de emenda
  // Com um autor escolhido vale a série dele; sem autor, a do tipo pedido (d.st) ou a soma (d.s).
  // Os dados por autor não têm o tipo repartido, por isso um exclui o outro.
  const valorDe = (d) => {
    const s = serieAutor ? serieAutor.get(d.ibge) : (filtroTipo ? d.st?.[filtroTipo] : d.s);
    if (!s) return 0;
    return iAno === ANOS.length ? s.reduce((a, b) => a + b, 0) : s[iAno];
  };
  // Brasília concentra uma parte grande de tudo: é a sede dos órgãos e entidades que recebem, não o lugar do gasto.
  // Com ela dentro, a bolha dela engole a escala e o resto do país vira poeira.
  const DF = "5300108";

  // ---- Os estados, no modo deles ---------------------------------------------------------------
  const anosEscolhidos = () => (iAno === ANOS.length ? d3.range(ANOS.length) : [iAno]);
  let semCidadeDoAutor = null;   // o que o deputado escolhido mandou sem que a fonte diga a cidade, ano a ano
  /** Cada estado no ano, no tipo e no deputado escolhidos: {cod, sigla, nome, v, n: cidades, dep: deputados, pago: o que a fonte
   *  diz que foi pago, sem: sem cidade, falta: por que não há dado}. O total vem do estado, e não da soma das cidades:
   *  uma parte das emendas não diz a cidade. */
  function estadosAgora() {
    const anos = anosEscolhidos(), soma = (s, vale = () => true) => d3.sum(anos, (i) => (vale(i) ? s?.[i] ?? 0 : 0));
    const cidades = d3.rollup(lugares.filter((d) => valorDe(d) > 0), (g) => g.length, (d) => d.u);
    return Object.entries(dados.uf).map(([sigla, e]) => {
      const g = { cod: COD_UF[sigla], id: COD_UF[sigla], sigla, nome: e.nome, n: cidades.get(sigla) ?? 0, falta: "", dados: e };
      if (autorSel) {
        const dele = caras[autorSel]?.uf === sigla, s = dele ? ANOS.map((_, i) => d3.sum(serieAutor.values(), (x) => x[i]) + semCidadeDoAutor[i]) : [];
        return { ...g, v: soma(s), pago: soma(s, (i) => e.pago[i]), sem: dele ? soma(semCidadeDoAutor) : 0 };
      }
      const s = filtroTipo ? e.px : e.s;
      if (filtroTipo && !e.pix) g.falta = "tipo"; else if (anos.every((i) => e.s[i] == null)) g.falta = "ano";
      return { ...g, v: g.falta ? 0 : soma(s), pago: g.falta ? 0 : soma(s, (i) => e.pago[i]), sem: g.falta ? 0 : soma(filtroTipo ? e.pxsem : e.sem),
        dep: (filtroTipo ? e.ndx : e.nd)[iAno] };
    });
  }
  /** Só o indicado: a fonte não diz quanto foi pago (ou só diz de menos da metade do valor, somando os anos). */
  const soIndicado = (g) => g.v > 0 && g.pago < g.v / 2;
  /** "O valor é o indicado…", quando algum dos anos escolhidos não tem o pago. */
  function avisoDoPago(sigla) {
    const e = dados.uf[sigla], sem = anosEscolhidos().filter((i) => e.pago[i] === 0);
    if (!sem.length) return "";
    return sem.length === anosEscolhidos().filter((i) => e.pago[i] != null).length ? "É o valor indicado: a fonte não diz quanto foi pago."
      : `De ${emLista(sem.map((i) => String(ANOS[i])))}, é o valor indicado: a fonte não diz quanto foi pago.`;
  }
  /** Os anos que o estado publica: "2026", "2025 e 2026". */
  const anosDe = (sigla) => emLista(ANOS.filter((_, i) => dados.uf[sigla].s[i] != null).map(String));
  const quandoFoi = () => (iAno === ANOS.length ? `de ${ANOS[0]} a ${ANOS.at(-1)}` : `em ${ANOS[iAno]}`);
  // Brasília também recebe de deputados de outros estados (Minas paga hospitais federais, que têm sede lá).
  const dosDeputados = (sigla) => (sigla === "DF" ? "de deputados distritais e estaduais" : "de deputados estaduais");
  /** O alto do mapa do Brasil: quanto foi pago (só o pago, e nunca o indicado) e em quantos estados. */
  function resumoDoBrasil(es) {
    const total = d3.sum(es, (g) => g.pago), pagos = es.filter((g) => g.pago > 0), df = pagos.some((g) => g.sigla === "DF"), n = pagos.length - (df ? 1 : 0);
    const onde = [n ? `em ${n} ${n === 1 ? "estado" : "estados"}` : "", df ? "no DF" : ""].filter(Boolean).join(" e ");
    return { total, onde };
  }

  // Com um autor escolhido, as bolhas dele levam o rosto dele (um só, grande o bastante).
  let modoCara = true;
  const comCara = () => !!(modoCara && autorSel && caras[autorSel]?.foto);
  let emDesenho = [];           // os municípios do desenho atual, do maior para o menor
  // Os retratos são de parlamentares. Filtrando por bancada, relator ou comissão, o dinheiro na
  // tela não é deles: os grupos ficam sem rosto, para não sugerir uma ligação que não existe.
  const caraCabe = () => !filtroTipo || filtroTipo === "Individual" || filtroTipo === "Pix";
  /** Quem mais mandou para um lugar no ano (e no tipo) escolhido: [[nome, R$ mil], …], do maior para o menor. O das cidades
   *  é um arquivo maior, que chega depois da primeira tela (rostosMun). */
  let rostosMun = null;
  function rostos(nivel, lugar) {
    const r = nivel === "uf" ? rostosUf : rostosMun;
    if (!r || autorSel || !caraCabe()) return [];
    return (r.lugares[lugar]?.[filtroTipo]?.[iAno] ?? []).map(([i, v]) => [r.autores[i], v]);
  }
  const noCelular = () => innerWidth <= 760;   // no celular a tela é outra: mapa-emendas-celular.js
  const main = document.getElementById("main"), palco = document.getElementById("palco");

  // Uma escala só para tudo que está na tela: a área do círculo é o valor, seja de um município
  // sozinho, seja de um grupo. O domínio vai até o maior grupo da escala atual.
  let raio = d3.scaleSqrt().range([0, 46]);
  const R_MIN_BOLHA = 3.5, R_MIN_GRUPO = 15;   // px

  const ligarEventos = (sel) => sel
    .on("pointerenter", (ev, d) => mostrar(d, ev))
    .on("pointermove", (ev, d) => mostrar(d, ev))
    .on("pointerleave", (ev) => esconder(false, ev))
    .on("click", (ev, d) => { ev.stopPropagation(); abrirMunicipio(d); });

  /** Um <pattern> por parlamentar, criado na hora em que o primeiro grupo precisa dele. */
  const padroes = new Map();
  function padraoDe(nome) {
    if (padroes.has(nome)) return padroes.get(nome);
    const foto = caras[nome]?.mini;
    if (!foto) { padroes.set(nome, null); return null; }
    const id = `cara-${padroes.size}`;
    defs.append("pattern").attr("id", id).attr("patternContentUnits", "objectBoundingBox").attr("width", 1).attr("height", 1)
      .append("image").attr("width", 1).attr("height", 1).attr("preserveAspectRatio", "xMidYMin slice").attr("href", foto);
    padroes.set(nome, id);
    return id;
  }

  // ---- Agrupamento: municípios vizinhos na escala atual viram um grupo ----------------------
  // A célula é fixa em pixels: ao aproximar, cabem menos municípios em cada uma e os grupos se
  // abrem, até sobrar um município por célula. Com uma cidade aberta não se agrupa nada.
  // Dois níveis, e são administrativos, não geométricos: de longe, um círculo por ESTADO — o
  // retrato é de quem mais mandou para o estado, o tamanho é o total dele; quando a malha aparece
  // (ZOOM_MALHA), cada MUNICÍPIO é o seu próprio círculo. Mover o mapa nunca refaz nada.
  const NOME_UF = { 11: "Rondônia", 12: "Acre", 13: "Amazonas", 14: "Roraima", 15: "Pará", 16: "Amapá", 17: "Tocantins",
    21: "Maranhão", 22: "Piauí", 23: "Ceará", 24: "Rio Grande do Norte", 25: "Paraíba", 26: "Pernambuco", 27: "Alagoas",
    28: "Sergipe", 29: "Bahia", 31: "Minas Gerais", 32: "Espírito Santo", 33: "Rio de Janeiro", 35: "São Paulo",
    41: "Paraná", 42: "Santa Catarina", 43: "Rio Grande do Sul", 50: "Mato Grosso do Sul", 51: "Mato Grosso",
    52: "Goiás", 53: "Distrito Federal" };
  // Centróide geográfico de cada estado (lon/lat); é projetado na hora de agrupar, porque a projeção só
  // é ajustada ao palco em dimensionar() — projetar aqui, no carregamento, empilhava tudo num canto.
  const centroUfGeo = new Map(uf.features.map((f) => [String(f.properties.id), d3.geoCentroid(f)]));
  let grupos = [], soltos = [], nivelAgrupado = null;
  const nivelDe = (k) => (k >= ZOOM_MALHA ? "mun" : "uf");
  function agrupar() {
    if (noCelular()) return;
    const t = d3.zoomTransform(svg.node());
    nivelAgrupado = nivelDe(t.k);
    grupos = []; soltos = [];
    if (nivelAgrupado === "mun") {
      soltos = emDesenho;
    } else if (ESTADUAL) {
      grupos = estadosDoMapa();
    } else {
      const porUf = new Map();
      for (const d of emDesenho) {
        const cod = d.ibge.slice(0, 2), v = valorDe(d);
        let g = porUf.get(cod);
        if (!g) porUf.set(cod, (g = { id: cod, nome: NOME_UF[cod] ?? d.u, sigla: d.u, itens: [], v: 0, maior: d }));
        g.itens.push(d); g.v += v;
        if (valorDe(g.maior) < v) g.maior = d;
      }
      for (const g of porUf.values()) {
        if (!(g.v > 0)) continue;
        [g.px, g.py] = centroUfGeo.has(g.id) ? projecao(centroUfGeo.get(g.id)) : projecao(g.maior.c);
        g.quem = autorSel ? [[autorSel, g.v]] : rostos("uf", g.sigla);
        g.dono = g.quem.find(([n]) => caras[n]?.foto)?.[0] ?? null;
        grupos.push(g);
      }
    }
    // Brasília recebe tudo o que é do DF, e é um estado inteiro numa cidade só: fora da escala, para as outras não virarem pontos.
    const maior = Math.max(d3.max(grupos, (g) => g.v) ?? 0, d3.max(soltos, (d) => (ESTADUAL && d.ibge === DF ? 0 : valorDe(d))) ?? 0, 1);
    raio.domain([0, maior]);
    if (ESTADUAL) espalharEstados();
    desenharMarcas();
  }

  // Os estados no modo deles: uma bolha com o valor. As grandes levam a sigla dentro; as pequenas, ao lado.
  function estadosDoMapa() {
    return estadosAgora().filter((g) => g.v > 0).sort((a, b) => b.v - a.v).map((g) => ({ ...g, itens: [], quem: autorSel ? [[autorSel, g.v]] : [], dono: autorSel }));
  }
  const DENTRO = 23;   // px: do tamanho em que "553 mi" cabe na bolha
  const NO_LESTE = new Set(["RN", "PB", "PE", "AL", "SE", "ES", "RJ", "CE"]);   // ao lado, o mar deixa a letra livre
  /** Afasta as bolhas que se cobrem (Goiás e o DF, o Nordeste) e acha um lugar livre para cada nome. */
  function espalharEstados() {
    for (const g of grupos) { [g.x0, g.y0] = projecao(centroUfGeo.get(g.id)); g.x = g.x0; g.y = g.y0; g.r = raioGrupo(g); }
    d3.forceSimulation(grupos).force("x", d3.forceX((g) => g.x0).strength(0.25)).force("y", d3.forceY((g) => g.y0).strength(0.25))
      .force("c", d3.forceCollide((g) => g.r + 1.5).strength(1).iterations(4)).stop().tick(200);
    const letras = grupos.filter((g) => { g.px = g.x; g.py = g.y; g.lado = null; return g.r < DENTRO; });
    // Quanto um nome entraria nas outras bolhas e nos outros nomes, em px.
    const custo = (g, [, x, y]) => {
      const x0 = g.x + x, y0 = g.y + y - 11, x1 = x0 + g.larg, y1 = y0 + 14;
      return d3.sum(grupos, (o) => {
        if (o === g) return 0;
        const bolha = Math.max(0, o.r + 1 - Math.hypot(Math.max(x0 - o.x, 0, o.x - x1), Math.max(y0 - o.y, 0, o.y - y1)));
        if (!o.lado) return bolha;
        const a = o.x + o.lado[1], b = o.y + o.lado[2] - 11;
        return bolha + Math.max(0, Math.min(Math.min(x1, a + o.larg) - Math.max(x0, a), Math.min(y1, b + 14) - Math.max(y0, b)));
      });
    };
    for (const vez of [1, 2]) for (const g of letras) {   // na segunda vez, cada nome já sabe onde os outros ficaram
      const w = g.larg = 24 + 6.2 * curto(g.v).length, r = g.r, v = 0.7 * r + 7;
      const d = ["d", r + 5, 4], e = ["e", -r - 5 - w, 4], b = ["b", -w / 2, r + 14], c = ["c", -w / 2, -r - 6];
      const cantos = [["d", 0.7 * r + 4, 4 - v], ["d", 0.7 * r + 4, 4 + v], ["e", -0.7 * r - 4 - w, 4 - v], ["e", -0.7 * r - 4 - w, 4 + v]];
      const ordem = [...(NO_LESTE.has(g.sigla) ? [d, b, c, e] : [b, d, e, c]), ...cantos];
      g.lado = ordem.find((l) => custo(g, l) === 0) ?? d3.least(ordem, (l) => custo(g, l));
      if (r >= 19 && custo(g, g.lado) > 3) g.lado = null;   // sem lugar em volta: a letra vai dentro, menor
    }
  }
  function rotuloDoEstado(sel, g, r) {
    const txt = sel.select(".uf-txt").attr("display", autorSel ? "none" : null);
    sel.classed("indicado", !autorSel && soIndicado(g)).classed("estado", !autorSel).classed("fora", !!g.lado);
    if (autorSel) return;
    const [onde, esq, y] = g.lado ?? ["b", 0, 0], ancora = { d: "start", e: "end" }[onde] ?? "middle", x = onde === "d" ? esq : onde === "e" ? esq + g.larg : 0;
    const grande = !g.lado && r >= 38;
    txt.classed("miuda", !g.lado && r < DENTRO);
    const html = (g.lado ? `<tspan x="${x}" y="${y}" class="s">${g.sigla}</tspan> ${curto(g.v)}`
      : `<tspan x="0" y="${grande ? -3 : -2}" class="s${grande ? " g" : ""}">${g.sigla}</tspan><tspan x="0" y="${grande ? 14 : 11}"${grande ? ' class="g"' : ""}>${curto(g.v)}</tspan>`);
    // Só mexe se mudou: soltar o mouse redesenha as marcas, e trocar a letra sob o ponteiro engoliria o clique.
    if (txt.node().dataset.html !== html) { txt.attr("text-anchor", ancora).html(html); txt.node().dataset.html = html; }
  }

  const raioGrupo = (g) => (ESTADUAL && !autorSel ? Math.max(6, raio(g.v)) : Math.max(R_MIN_GRUPO, raio(g.v)));
  const comRosto = () => modoCara && caraCabe();
  // De perto (ZOOM_MALHA em diante), o município sozinho vira rosto também, com o piso dos grupos:
  // senão dois municípios minúsculos juntos ganhavam um retrato e Ribeirão Preto sozinha era um ponto.
  // De perto, só os ROSTOS_MAX maiores municípios à vista ganham retrato (com um piso de tamanho);
  // os outros são pontos proporcionais ao valor — senão o Sudeste a 6× é uma parede de 2.000 rostos.
  // O zoom é o botão de "mais detalhe": em qualquer escala a tela mostra só as principais cidades à
  // vista, com retrato, e o número cresce com o zoom — a 3,5×, 12; a 7×, ~40; a 14×, ~130; nunca
  // há um degrau em que tudo aparece. Pontos "só porque o município existe" não dizem nada.
  const ROSTOS_MIN = 12, ROSTOS_MAX = 400;
  const rostosEm = (k) => Math.round(Math.min(ROSTOS_MAX, ROSTOS_MIN * Math.pow(Math.max(k, ZOOM_MALHA) / ZOOM_MALHA, 1.7)));
  let comRostoAgora = new Set();
  const raioSolto = (d) => Math.max(R_MIN_GRUPO, raio(valorDe(d)));   // tudo que aparece tem tamanho de rosto
  /** O retrato de um município sozinho: o autor escolhido, ou o maior parlamentar dele com foto. */
  const rostoDe = (d) => autorSel ? (caras[autorSel]?.foto ? "cara-autor" : null)
    : (padraoDe(rostos("mun", d.ibge)[0]?.[0] ?? "") || null);

  // Nos estados, de perto, só entram as cidades do estado que está no meio da tela, e o tamanho compara umas com as outras:
  // cada estado tem os seus deputados e o seu dinheiro.
  let foco = null;
  function focar() {
    foco = nivelAgrupado === "mun" ? estadoNaVista() : null;
    if (!foco || autorSel) return;
    raio.range([0, 38]).domain([0, d3.max(soltos, (d) => (d.u === foco ? valorDe(d) : 0)) || 1]);
  }
  /** As maiores à vista, menos as que cobririam o rosto de uma maior: essas aparecem ao aproximar. */
  function semSobrepor(ds, t) {
    const postas = [], quantas = 1.7 * rostosEm(t.k);
    for (const d of ds) {   // já vêm da maior para a menor
      if (postas.length >= quantas) break;
      const [x, y] = t.apply(projecao(d.c)), r = raioSolto(d);
      if (postas.every((q) => Math.hypot(q.x - x, q.y - y) > 0.8 * (q.r + r))) postas.push({ d, x, y, r });
    }
    return postas.map((q) => q.d);
  }

  /** Está dentro do palco (com folga)? Retratos e nomes só para esses: fora da tela seria foto baixada à toa. */
  function naVista(x, y, folga = 60) {
    const m = palco.getBoundingClientRect();
    return x > -folga && y > -folga && x < m.width + folga && y < m.height + folga;
  }

  function desenharMarcas() {
    if (noCelular()) return;
    const t = d3.zoomTransform(svg.node());
    // municípios sozinhos: a bolha de sempre, agora em px de tela
    // quem ganha rosto: com autor escolhido, todos os dele à vista; senão, os maiores à vista
    if (ESTADUAL) focar();
    const aVista = soltos.filter((d) => naVista(...t.apply(projecao(d.c)), 0));
    const principais = new Set((autorSel ? aVista : ESTADUAL ? semSobrepor(aVista.filter((d) => d.u === foco), t)
      : [...aVista].sort((a, b) => valorDe(b) - valorDe(a)).slice(0, rostosEm(t.k))).map((d) => d.ibge));
    comRostoAgora = comRosto() ? principais : new Set();
    const todosAparecem = !!autorSel;   // com um parlamentar escolhido, todo lugar dele à vista
    const bolhas = gBolhas.selectAll("circle").data(soltos, (d) => d.ibge);
    bolhas.exit().remove();
    bolhas.enter().append("circle").attr("class", "bolha").call(ligarEventos).merge(bolhas)
      .attr("data-ibge", (d) => d.ibge)
      .classed("escolhida", (d) => munSel?.ibge === d.ibge)
      .each(function (d) {
        const [x, y] = t.apply(projecao(d.c));
        const padrao = comRostoAgora.has(d.ibge) ? (comCara() ? "cara-autor" : rostoDe(d)) : null;
        d3.select(this).attr("cx", x).attr("cy", y).attr("r", raioSolto(d))
          .attr("display", todosAparecem || principais.has(d.ibge) || munSel?.ibge === d.ibge ? null : "none")
          .classed("foto", !!padrao).style("fill", padrao ? `url(#${padrao})` : null);
      });
    // os que já estavam na tela e saíram (ou entraram) do grupo dos maiores mudam de tamanho junto
    gBolhas.selectAll("circle").attr("r", raioSolto);
    desenharDentro(t);
    gBolhas.selectAll("circle").filter((d) => !!munSel && d.ibge === munSel.ibge && dentroAgora.has(d.ibge)).attr("display", "none");

    // de perto, o nome dos maiores municípios sozinhos à vista; e o município aberto pintado na malha
    const k = t.k;
    const comNome = k >= ZOOM_NOMES ? soltos.filter((d) => comRostoAgora.has(d.ibge)).slice(0, NOMES_MAX) : [];
    gNomes.selectAll("text").data(comNome, (d) => d.ibge).join("text")
      .text((d) => d.n)
      .each(function (d) { const [x, y] = t.apply(projecao(d.c)); d3.select(this).attr("x", x).attr("y", y + raioSolto(d) + 12); });
    if (malhaPronta) gMalha.selectAll("path").classed("escolhido", (f) => !!munSel && f.properties.id === munSel.ibge);

    // grupos: círculo com o retrato de quem mais mandou e o número de municípios
    const gs = gGrupos.selectAll("g.marca-grupo").data(grupos, (g) => g.id);
    gs.exit().remove();
    const novos = gs.enter().append("g").attr("class", "marca-grupo")
      .on("pointerenter", (ev, g) => mostrarGrupo(g, ev))
      .on("pointermove", (ev, g) => mostrarGrupo(g, ev))
      .on("pointerleave", () => esconder())
      .on("click", (ev, g) => { ev.stopPropagation(); esconder(true); aproximarGrupo(g); });
    novos.append("circle").attr("class", "fundo");
    novos.append("circle").attr("class", "aro");
    novos.append("rect").attr("class", "selo").attr("rx", 9).attr("height", 18);
    novos.append("text").attr("class", "selo-txt").attr("text-anchor", "middle").attr("dy", "0.35em");
    if (ESTADUAL) novos.append("text").attr("class", "uf-txt");
    novos.merge(gs).each(function (g) {
      const r = raioGrupo(g), [x, y] = t.apply([g.px, g.py]);
      const padrao = comRosto() && g.dono && naVista(x, y) ? padraoDe(g.dono) : null;
      // Sem número no grupo, em geral: ao lado de um retrato, qualquer número parecia ser do parlamentar.
      // Com um parlamentar escolhido o dinheiro é dele mesmo, e aí o selo mostra quanto.
      const sel = d3.select(this).attr("transform", `translate(${x},${y})`).classed("foto", !!padrao);
      sel.select(".fundo").attr("r", r).style("fill", padrao ? `url(#${padrao})` : null);
      sel.select(".aro").attr("r", r + 1);
      if (ESTADUAL) rotuloDoEstado(sel, g, r);
      const comSelo = !!autorSel;
      const txt = sel.select(".selo-txt").attr("display", comSelo ? null : "none").attr("x", r * 0.62).attr("y", -r * 0.62).text(comSelo ? curto(g.v) : "");
      const larg = comSelo ? Math.ceil(txt.node().getComputedTextLength()) + 12 : 0;
      sel.select(".selo").attr("display", comSelo ? null : "none").attr("x", r * 0.62 - larg / 2).attr("y", -r * 0.62 - 9).attr("width", Math.max(1, larg));
    });
  }

  /** Quantas emendas há numa lista de linhas: a mesma emenda tem uma linha para cada um que recebeu. */
  function quantasEmendas(ls) {
    const nums = new Set();
    let sem = 0;   // pagamento sem número de emenda conta um a um
    for (const l of ls) if (!l[0] || l[0] === "Sem informação") sem++; else nums.add(l[0]);
    return nums.size + sem;
  }

  // ---- Terceiro nível: dentro do município ------------------------------------------------
  // O terceiro nível é a cidade ABERTA, como o segundo é o estado em que se entrou: clicar na cidade
  // enquadra o território na parte livre da tela e o retrato único dá lugar aos parlamentares que
  // mandaram para ela, espalhados dentro do território, cada um com o tamanho do que mandou — a partir
  // da lista completa de emendas do município (mun/<ibge>.json). Nenhuma regra de tamanho em pixels:
  // município pequeno abre igual ao grande.
  const PESSOAS_DENTRO = 14;
  const feicaoMun = new Map(mun.features.map((f) => [f.properties.id, f]));
  const dentroCache = new Map();   // ibge → [{nome, v, n}] ou "carregando"
  function pessoasDentro(d) {
    const c = dentroCache.get(d.ibge);
    if (c) return c === "carregando" ? null : c;
    dentroCache.set(d.ibge, "carregando");
    d3.json(`${BASE}/mun/${d.ibge}.json`).catch(() => []).then((linhas) => {
      const soma = new Map();
      for (const l of linhas) {
        const [, autor, tipo, a0, a1, mil] = l;
        // Gente com foto, e os colegiados (bancada, comissão, relator) como monograma: o dinheiro deles
        // está no tamanho da bolha da cidade e precisa ter uma cara no pacote também.
        // Nos estados, também os deputados sem foto: suplentes e quem deixou a Assembleia.
        if (ESTADUAL ? !caras[autor] : !caras[autor]?.foto && !colegiado(autor)) continue;
        if (iAno !== ANOS.length && !(a0 <= ANOS[iAno] && ANOS[iAno] <= a1)) continue;
        if (filtroTipo && tipo !== filtroTipo) continue;
        const r = soma.get(autor) ?? { nome: autor, v: 0, ls: [] };
        r.v += mil; r.ls.push(l); soma.set(autor, r);
      }
      for (const r of soma.values()) r.n = quantasEmendas(r.ls);
      dentroCache.set(d.ibge, [...soma.values()].sort((a, b) => b.v - a.v).slice(0, PESSOAS_DENTRO));
      desenharMarcas();
    });
    return null;
  }
  // o filtro de ano/tipo muda a conta: a cache vai embora com ele
  let chaveDentro = "";
  // O pacote de rostos aparece na cidade aberta e, de passagem, na cidade sob o ponteiro: passar o
  // mouse na bolha já mostra quem mais mandou, sem clicar — a bolha é a cidade, não o deputado.
  let munHover = null;
  function largurasNaTela(t) {
    const alvos = [];
    for (const d of ESTADUAL ? [munSel] : [munSel, munHover]) {   // nos estados, passar o mouse mostra o cartão da cidade
      if (!d || alvos.some((a) => a.d.ibge === d.ibge)) continue;
      const f = feicaoMun.get(d.ibge);
      if (!f) continue;
      const b = caminho.bounds(f), larg = (b[1][0] - b[0][0]) * t.k, alt = (b[1][1] - b[0][1]) * t.k;
      alvos.push({ d, lado: Math.max(120, Math.min(larg, alt)) });
    }
    return alvos;
  }
  let dentroAgora = new Set();
  function desenharDentro(t) {
    const chave = `${iAno}|${filtroTipo}|${autorSel ?? ""}`;
    if (chave !== chaveDentro) { dentroCache.clear(); chaveDentro = chave; }
    const alvos = autorSel ? [] : largurasNaTela(t);
    dentroAgora = new Set(alvos.map((a) => a.d.ibge));
    const gs = gDentro.selectAll("g.dentro").data(alvos, (a) => a.d.ibge);
    gs.exit().remove();
    const novos = gs.enter().append("g").attr("class", "dentro");
    novos.append("text").attr("class", "titulo").attr("text-anchor", "middle");
    novos.merge(gs).each(function ({ d, lado }) {
      const pessoas = pessoasDentro(d) ?? [];
      const [cx, cy] = t.apply(projecao(d.c));
      // círculos empacotados em volta do centro, cabendo no território
      const maior = d3.max(pessoas, (p) => p.v) || 1;
      const esc = d3.scaleSqrt().domain([0, maior]).range([0, 1]);
      const nos = pessoas.map((p) => ({ ...p, r: (ESTADUAL ? 12 : 8) + 28 * esc(p.v) }));   // o selo no pé pede um respiro
      d3.packSiblings(nos);
      const env = nos.length ? d3.packEnclose(nos) : { x: 0, y: 0, r: 1 };
      const fator = Math.min(1, (lado * (ESTADUAL ? 0.52 : 0.42)) / env.r);
      const sel = d3.select(this);
      // O rótulo é centrado na cidade, mas não pode sair do palco: numa tela estreita, o nome de
      // uma cidade na beirada ficava cortado pela borda.
      const rotulo = sel.select(".titulo").text(pessoas.length ? `${d.n}: quem mandou` : `${d.n}: carregando…`);
      const meia = rotulo.node().getComputedTextLength() / 2 + 8;
      const larguraPalco = palco.clientWidth || 0;
      const ry = Math.max(14, cy - env.r * fator - 14);
      // No celular o botão de voltar fica nesse mesmo canto: o rótulo começa depois dele.
      let xMin = meia;
      if (!voltaBrasil.hidden) {
        const b = voltaBrasil.getBoundingClientRect(), m = palco.getBoundingClientRect();
        if (ry - 12 < b.bottom - m.top && ry + 4 > b.top - m.top) xMin = b.right - m.left + 8 + meia;
      }
      rotulo.attr("x", Math.max(xMin, Math.min(Math.max(xMin, larguraPalco - meia), cx))).attr("y", ry);
      const ps = sel.selectAll("g.pessoa").data(nos, (p) => p.nome);
      ps.exit().remove();
      const pn = ps.enter().append("g").attr("class", "pessoa")
        .on("pointerenter", (ev, p) => mostrarPessoa(d, p, ev))
        .on("pointermove", (ev, p) => mostrarPessoa(d, p, ev))
        .on("pointerleave", (ev) => esconder(false, ev))
        .on("click", async (ev, p) => {
          ev.stopPropagation();
          // De passagem (hover), a bolha ainda é a cidade: o clique entra nela. Só na cidade aberta
          // o clique no rosto leva ao parlamentar.
          if (munSel?.ibge !== d.ibge) { abrirMunicipio(d); return; }
          await carregarAutores(); if (porAutor.autores[p.nome]) escolher(p.nome);
        });
      pn.append("circle").attr("class", "fundo"); pn.append("circle").attr("class", "aro");
      pn.append("text").attr("class", "mono").attr("text-anchor", "middle").attr("dy", "0.35em");
      pn.append("rect").attr("class", "selo").attr("rx", 8).attr("height", 16);
      pn.append("text").attr("class", "selo-txt").attr("text-anchor", "middle").attr("dy", "0.35em");
      pn.merge(ps).each(function (p) {
        const px = cx + (p.x - env.x) * fator, py = cy + (p.y - env.y) * fator, r = Math.max(7, (p.r - (ESTADUAL ? 4 : 0)) * fator), pad = padraoDe(p.nome);
        const s = d3.select(this);
        const mono = !pad && (ESTADUAL || colegiado(p.nome));
        s.classed("foto", !!pad).classed("colegiado", mono).classed("mini", r < (ESTADUAL ? 18 : 16));   // rosto pequeno: selo só ao passar o mouse
        s.select(".fundo").attr("cx", px).attr("cy", py).attr("r", r).style("fill", pad ? `url(#${pad})` : null);
        s.select(".aro").attr("cx", px).attr("cy", py).attr("r", r + 1);
        s.select(".mono").attr("x", px).attr("y", py).style("font-size", `${Math.max(8, Math.round(r * 0.8))}px`).text(mono ? sigla(p.nome) : "");
        // O valor que cada um mandou, num selo no canto do retrato — é o que a pessoa veio ver.
        // Nos estados, no pé da própria bolha: num canto, ele caía em cima do rosto vizinho.
        const [sx, sy] = ESTADUAL ? [px, py + r - 2] : [px + r * 0.7, py - r * 0.7];
        const txt = s.select(".selo-txt").attr("x", sx).attr("y", sy).text(curto(p.v));
        const larg = Math.ceil(txt.node().getComputedTextLength()) + 10;
        s.select(".selo").attr("x", sx - larg / 2).attr("y", sy - 8).attr("width", Math.max(1, larg));
      });
    });
  }
  function mostrarPessoa(d, p, ev) {
    if (fixado) return;
    cartao.innerHTML = `
      <h2>${escapar(p.nome)} <span>${escapar(legenda2(p.nome))}</span></h2>
      <p class="sub">${brl(p.v)} para ${escapar(d.n)} em ${rotuloAno()} · ${p.n} emenda${p.n > 1 ? "s" : ""}</p>
      <p class="dica">${verbo(ev)} ${munSel?.ibge === d.ibge ? "para ver só as emendas dele, aqui e no mapa." : "para entrar na cidade."}</p>`;
    cartao.className = "cartao";
    cartao.hidden = false;
    posicionarCartao(ev);
  }

  /** Durante o gesto do zoom, só muda de lugar; os grupos são refeitos ao soltar. */
  function reposicionar() {
    const t = d3.zoomTransform(svg.node());
    gBolhas.selectAll("circle").each(function (d) { const [x, y] = t.apply(projecao(d.c)); d3.select(this).attr("cx", x).attr("cy", y); });
    gGrupos.selectAll("g.marca-grupo").attr("transform", (g) => { const [x, y] = t.apply([g.px, g.py]); return `translate(${x},${y})`; });
    gNomes.selectAll("text").each(function (d) { const [x, y] = t.apply(projecao(d.c)); d3.select(this).attr("x", x).attr("y", y + raioSolto(d) + 12); });
    if (dentroAgora.size) desenharDentro(t);
  }

  /** Clique num estado: enquadra o estado, já no nível dos municípios. */
  function aproximarGrupo(g) {
    const m = palco.getBoundingClientRect();
    if (ESTADUAL) { entrarNoEstado(g.sigla); return; }
    const ps = g.itens.map((d) => projecao(d.c));
    const [x0, x1] = d3.extent(ps, (p) => p[0]), [y0, y1] = d3.extent(ps, (p) => p[1]);
    const cabe = 0.85 / Math.max((x1 - x0) / m.width, (y1 - y0) / m.height, 1e-9);
    const k = Math.min(400, Math.max(ZOOM_MALHA, cabe));
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    svg.transition().duration(650).call(zoom.transform, d3.zoomIdentity.translate(m.width / 2 - k * cx, m.height / 2 - k * cy).scale(k));
  }

  /** Nos estados, enquadra o contorno do estado, à direita do quadro com o nome dele. O DF é uma cidade só: abre Brasília. */
  let entrou = null;   // o estado clicado: vale até a pessoa mover o mapa (o meio da tela de Roraima cai no Amazonas)
  function entrarNoEstado(sigla) {
    if (sigla === "DF" && !autorSel) { abrirMunicipio(lugarPor.get(DF)); return; }
    entrou = sigla;
    const m = palco.getBoundingClientRect(), [[x0, y0], [x1, y1]] = caminho.bounds(uf.features.find((f) => String(f.properties.id) === COD_UF[sigla]));
    const esq = m.width > 1000 ? 290 : 20, larg = m.width - esq - 20;
    const k = Math.min(400, Math.max(ZOOM_MALHA, Math.min(larg / (x1 - x0), (m.height - 40) / (y1 - y0))));
    svg.transition().duration(650).call(zoom.transform, d3.zoomIdentity.translate(esq + larg / 2 - (k * (x0 + x1)) / 2, m.height / 2 - (k * (y0 + y1)) / 2).scale(k));
  }
  /** O cartão de um estado: quanto, para quantas cidades, de quantos deputados; e o que a fonte não diz. */
  function cartaoDoEstado(g, ev) {
    if (g.falta) {
      cartao.innerHTML = `<h2>${escapar(g.nome)}</h2><p class="sub">${g.falta === "tipo" ? "A fonte não separa as emendas Pix das outras."
        : `Sem dados ${iAno === ANOS.length ? "" : `de ${ANOS[iAno]}`}. O estado só publica ${anosDe(g.sigla)}.`}</p>`;
    } else {
      const aviso = avisoDoPago(g.sigla), sem = g.sem / g.v;
      cartao.innerHTML = `
        <h2>${escapar(g.nome)}</h2>
        <p class="val">${brl(g.v)} <small>${soIndicado(g) ? "" : "pagos "}${quandoFoi()}</small></p>
        <p class="sub">${autorSel ? `de ${escapar(autorSel)}` : `${g.n === 1 ? "1 cidade" : `${g.n} cidades`}, ${g.dep} deputados`}</p>
        ${aviso ? `<p class="sub">${aviso}</p>` : ""}
        ${sem >= 0.01 ? `<p class="sub">${brl(g.sem)} sem a cidade informada.</p>` : ""}
        <p class="dica">${verbo(ev)} para entrar ${g.sigla === "DF" ? "em Brasília" : "no estado"}.</p>`;
    }
    cartao.className = "cartao";
    cartao.hidden = false;
    posicionarCartao(ev);
  }
  /** O estado sem dados não tem bolha: o cartão aparece ao passar o mouse no território. */
  function ligarEstadosSemDados() {
    gUf.selectAll("path")
      .on("pointerenter pointermove", (ev, f) => { const g = faltam.get(String(f.properties.id)); if (g && !munSel && !fixado) cartaoDoEstado(g, ev); })
      .on("pointerleave", () => { if (!fixado) cartao.hidden = true; });
  }
  let faltam = new Map();   // código → o estado sem dados com os filtros de agora

  function mostrarGrupo(g, ev) {
    if (fixado) return;
    if (ESTADUAL) { gGrupos.selectAll("g.marca-grupo").classed("acesa", (x) => x.id === g.id); cartaoDoEstado(g, ev); return; }
    gGrupos.selectAll("g.marca-grupo").classed("acesa", (x) => x.id === g.id);
    const quem = g.quem.slice(0, 3);
    cartao.innerHTML = `
      <h2>${escapar(g.nome)} <span>${g.itens.length} municípios</span></h2>
      <p class="val">${brl(g.v)} <small>em ${rotuloAno()}</small></p>
      ${quem.length ? `<p class="quem-mini">${quem.map(([nome]) => cara(nome, "p")).join("")}<span>quem mais mandou</span></p>` : ""}
      <p class="dica">${verbo(ev)} para entrar no estado.</p>`;
    cartao.classList.remove("fixo");
    cartao.hidden = false;
    posicionarCartao(ev);
  }

  function recalcular() {
    const visiveis = lugares
      .filter((d) => valorDe(d) > 0 && !(semDF && d.ibge === DF))
      .sort((a, b) => valorDe(b) - valorDe(a));
    const vals = visiveis.map(valorDe);
    const rMax = Math.min(ESTADUAL ? 50 : 46, Math.max(26, (window.innerWidth || 900) / 26));
    raio = d3.scaleSqrt().range([0, rMax]).clamp(ESTADUAL);
    emDesenho = visiveis;

    const total = d3.sum(vals);
    totalGeral = { total, n: visiveis.length };
    pintarTotal();
    const fv = document.getElementById("faixa-v");
    if (fv) fv.textContent = ESTADUAL ? totalDoAutor(total, visiveis.length) : `${brl(total)} em ${visiveis.length} municípios`;

    if (ESTADUAL && !noCelular()) {
      faltam = new Map(autorSel ? [] : estadosAgora().filter((g) => g.falta).map((g) => [g.cod, g]));
      gUf.selectAll("path").style("fill", (f) => (faltam.has(String(f.properties.id)) ? "url(#sem-dados)" : null));
    }
    if (noCelular()) cel.pintar(); else agrupar();
    pintarQuadro();
  }

  function rotuloAno() { return iAno === ANOS.length ? `${ANOS[0]}–${ANOS.at(-1)}` : String(ANOS[iAno]); }
  /** O que o deputado mandou: "R$ 12,3 mi para 40 cidades, e R$ 2 mi sem cidade informada". */
  function totalDoAutor(total, n) {
    const sem = d3.sum(anosEscolhidos(), (i) => semCidadeDoAutor?.[i] ?? 0);
    return [n ? `${brl(total)} para ${n === 1 ? "1 cidade" : `${n} cidades`}` : "", sem > 0 ? `${brl(sem)} sem cidade informada` : ""].filter(Boolean).join(", e ") || "nada nesse ano";
  }

  // ---- O quadro à esquerda, nos estados: o total e a legenda; de perto, o estado que está na tela -----------------
  const quadro = document.getElementById("quadro");
  function estadoNaVista() {
    if (entrou) return entrou;
    const t = d3.zoomTransform(svg.node()), m = palco.getBoundingClientRect(), c = projecao.invert(t.invert([m.width / 2, m.height / 2]));
    const f = uf.features.find((x) => d3.geoContains(x, c));
    return f && Object.keys(COD_UF).find((s) => COD_UF[s] === String(f.properties.id));
  }
  function pintarQuadro() {
    if (!ESTADUAL || noCelular()) return;
    const perto = nivelAgrupado === "mun", sigla = perto && !munSel && !autorSel ? estadoNaVista() : null;
    quadro.hidden = !!munSel || !!autorSel || (perto && !sigla);
    if (quadro.hidden) return;
    quadro.classList.toggle("caixa", perto);
    const es = estadosAgora();
    if (perto) {
      const g = es.find((x) => x.sigla === sigla), aviso = g.falta ? "" : avisoDoPago(sigla);
      quadro.innerHTML = `<h2>${escapar(g.nome)}</h2>` + (g.falta
        ? `<p>${g.falta === "tipo" ? "A fonte não separa as emendas Pix das outras." : `Sem dados de ${ANOS[iAno]}. O estado só publica ${anosDe(sigla)}.`}</p>`
        : `<p><b>${porExtenso(g.v)}</b> ${quandoFoi()}, para ${g.n === 1 ? "1 cidade" : `${g.n} cidades`}</p>
          ${aviso ? `<p>${aviso}</p>` : ""}${g.sem / g.v >= 0.01 ? `<p>${brl(g.sem)} ficam fora do mapa: a fonte não diz a cidade.</p>` : ""}
          <p class="pe">O rosto é do deputado que mais mandou para a cidade.</p>`);
      return;
    }
    const { total, onde } = resumoDoBrasil(es), semAno = es.filter((g) => g.falta === "ano"), semTipo = es.filter((g) => g.falta === "tipo");
    const siglas = (gs) => gs.map((g) => g.sigla).sort().join(", ");
    quadro.innerHTML = `<p class="total">${porExtenso(total)}</p>
      <p>pagos ${quandoFoi()} em emendas ${filtroTipo ? "Pix " : ""}de deputados estaduais e distritais, ${onde}</p>
      <ul class="legenda">
        <li><i class="pago"></i>valor pago${iAno === ANOS.length ? "" : " no ano"}</li>
        ${es.some(soIndicado) ? `<li><i class="indicado"></i>a fonte não diz quanto foi pago, só o que foi indicado ou reservado</li>` : ""}
        ${semAno.length ? `<li><i class="falta"></i>sem dados de ${ANOS[iAno]}: ${siglas(semAno)}</li>` : ""}
        ${semTipo.length ? `<li><i class="falta"></i>não separam as emendas Pix: ${siglas(semTipo)}</li>` : ""}
      </ul>`;
  }

  /** O cartão segue o ponteiro, dentro do palco; com uma cidade aberta no computador, só na parte livre. */
  function posicionarCartao(ev) {
    const r = cartao.getBoundingClientRect(), m = palco.getBoundingClientRect();
    const livre = main.classList.contains("com-mun") && innerWidth > 1100
      ? m.width - document.getElementById("mun").getBoundingClientRect().width : m.width;
    cartao.style.left = Math.min(livre - r.width - 10, Math.max(10, ev.clientX - m.left + 16)) + "px";
    cartao.style.top = Math.min(m.height - r.height - 10, Math.max(10, ev.clientY - m.top + 14)) + "px";
  }
  let fixado = null;   // ibge do município com o cartão preso pelo clique
  function mostrar(d, ev, prender = false) {
    if (munSel) return;   // com uma cidade aberta, só ela fica no mapa: as outras não acendem nem ao passar o mouse
    if (fixado && !prender && fixado !== d.ibge) return;   // com cartão preso, o hover não manda
    if (prender) fixado = d.ibge;
    // No toque não há hover: redesenhar as marcas entre o toque e o solta trocaria o nó sob o dedo
    // e engoliria o clique que abre a cidade.
    if (ev?.pointerType !== "touch" && munHover?.ibge !== d.ibge) { munHover = d; desenharMarcas(); }
    gBolhas.selectAll("circle").classed("acesa", (x) => x.ibge === d.ibge);
    if (malhaPronta) gMalha.selectAll("path").classed("aceso", (f) => String(f.properties.id) === d.ibge);
    // Sem rótulo: o hover da cidade é o território aceso e os rostos de quem mandou, cada um com o
    // valor no próprio selo. O nome e o total ficam para o painel, a um clique.
    gGrupos.selectAll("g.marca-grupo").classed("acesa", false);
    cartao.hidden = true;
    if (ESTADUAL) cartaoDaCidade(d, ev);
  }
  /** Nos estados, a cidade sob o mouse diz o nome, quanto recebeu e quem mais mandou. Fica preso à bolha. */
  function cartaoDaCidade(d, ev) {
    if (ev?.pointerType === "touch") return;
    const [nome, v] = rostos("mun", d.ibge)[0] ?? [];
    cartao.className = "cartao cidade";
    cartao.innerHTML = `<p class="cima"><b>${escapar(d.n)}</b><b>${brl(valorDe(d))}</b></p>
      ${autorSel ? `<p>de ${escapar(autorSel)}</p>` : nome ? `<p>${brl(v)} de ${escapar(nome)}${caras[nome]?.partido ? ` (${escapar(caras[nome].partido)})` : ""}</p>` : ""}`;
    cartao.hidden = false;
    const c = cartao.getBoundingClientRect(), m = palco.getBoundingClientRect(), [x, y] = d3.zoomTransform(svg.node()).apply(projecao(d.c)), r = raioSolto(d);
    const cx = Math.max(c.width / 2 + 8, Math.min(m.width - c.width / 2 - 8, x)), abaixo = y - r - c.height - 12 < 8;
    cartao.classList.toggle("abaixo", abaixo);
    cartao.style.setProperty("--seta", `${Math.max(14, Math.min(c.width - 14, x - cx + c.width / 2))}px`);
    cartao.style.left = `${cx - c.width / 2}px`;
    cartao.style.top = `${abaixo ? y + r + 12 : y - r - c.height - 12}px`;
  }
  /** O ponteiro continua "na cidade" se foi para a bolha, o território ou o pacote de rostos dela. */
  function aindaNaCidade(ev, ibge) {
    const el = ev?.relatedTarget;
    if (!el || !el.closest) return false;
    const pacote = el.closest("g.dentro");
    if (pacote) return pacote.__data__?.d?.ibge === ibge;
    if (el.matches("circle.bolha")) return el.__data__?.ibge === ibge;
    if (el.matches(".malha-mun path")) return el.dataset.ibge === ibge;
    return false;
  }
  function esconder(forcar = false, ev = null) {
    if (fixado && !forcar) return;
    if (munHover && !forcar && aindaNaCidade(ev, munHover.ibge)) return;
    fixado = null;
    if (munHover) { munHover = null; desenharMarcas(); }
    cartao.hidden = true;
    cartao.className = "cartao";
    gBolhas.selectAll("circle").classed("acesa", false);
    gGrupos.selectAll("g.marca-grupo").classed("acesa", false);
    if (malhaPronta) gMalha.selectAll("path").classed("aceso", false);
  }

  // No cartão preso: ✕ fecha, e um clique no autor leva o mapa para ele.
  cartao.onclick = async (ev) => {
    if (ev.target.closest(".fechar")) { esconder(true); return; }
    const alvo = ev.target.closest("[data-autor]");
    if (!alvo) return;
    const nome = alvo.dataset.autor;
    await carregarAutores();
    if (!porAutor.autores[nome]) return;    // "Sem Informação" e afins não viram seleção
    esconder(true);
    escolher(nome);
  };
  // Clicar no vazio do mapa solta o cartão.
  svg.on("click", () => esconder(true));

  // ---- Modo município: a bolha é a porta de entrada --------------------------------------
  // Clicou numa bolha: o mapa centra nela, o resto esmaece, e o painel lista as emendas do
  // município uma a uma (um arquivo por município, baixado na hora).
  // munTodos: a lista da cidade ignora, só ali, o autor/tipo escolhido no alto ("ver de todos").
  let munSel = null, munDados = null, munBusca = "", munLimite = 10, munTodos = false;
  const elMun = {
    nome: document.getElementById("mun-nome"), resumo: document.getElementById("mun-resumo"),
    filtro: document.getElementById("mun-filtro"), fora: document.getElementById("mun-fora"),
    busca: document.getElementById("mun-busca"), corpo: document.getElementById("mun-corpo"),
    nota: document.getElementById("mun-nota"), lista: document.getElementById("mun-lista"),
    mais: document.getElementById("mun-mais"), modo: document.getElementById("mun-modo"),
  };
  // Quem a prefeitura pagou com cada emenda (painel do TCU, emendas_fornecedores.py): um arquivo por cidade,
  // {"f": [[nome, cpf mascarado, grupo], …], "e": {emenda: [total, empresas, n, [[i, valor em R$], …]]}, "n": quantos
  // receberam}. Sem ele, nada aparece. Sem o "n" (carga anterior a esta versão), a chave "Quem recebeu" fica escondida.
  // Nos estados não há esse extrato: "Quem recebeu" sai das próprias emendas, onde o estado diz o nome (recebedores).
  const FORN = ESTADUAL ? "" : raiz.dataset.fornecedores || "", FORN_ATE = raiz.dataset.fornAte || "";
  let munForn = null;
  const dataBr = (iso) => (iso ? iso.split("-").reverse().slice(0, 2).join("/") : "");
  // Em reais (o arquivo do TCU), curto: "R$ 1,4 mi", "R$ 316 mil".
  const reais = (v) => v >= 1e6 ? brl(v / 1e3)
    : v >= 1e3 ? `R$ ${Math.round(v / 1e3).toLocaleString("pt-BR")} mil` : `R$ ${Math.round(v).toLocaleString("pt-BR")}`;
  // O nome como no cadastro, sem o "Ltda" do fim (cabe numa linha). O MEI vem com o nome do dono (o CPF mascarado,
  // em f[1], fica para a página da cidade e a ficha da emenda, onde há espaço).
  // O MEI novo vem com a raiz do CNPJ na frente ("64.319.090 Fulano"): sai na tela, o número está no CNPJ.
  const nomeForn = (f) => !f[0] ? "Microempreendedor individual" : /^não consta/i.test(f[0]) ? "quem não aparece no extrato"
    : f[0].replace(/^\d{2}\.\d{3}\.\d{3}\s+/, "").replace(/\s*[-–]?\s*\b(ltda|eireli|me|epp|s\.?\/?a)\.?$/i, "").trim().replace(/ (D[aeo]s?|E|Em|Para|N[ao]s?)(?= )/g, (p) => p.toLowerCase()) || f[0];
  // A emenda caiu numa conta da prefeitura (ou do fundo municipal)? Só nesses casos o extrato do TCU a acompanha.
  const daPrefeitura = (fav) => /munic[ií]pio|prefeitura|fundo municipal|secretaria municipal|distrito federal/i.test(fav ?? "");
  // emenda → a linha que leva o "pagou a …". O extrato do TCU diz a emenda e a cidade, não o favorecido. Com um só
  // favorecido, é a linha dele; se são todos da prefeitura (ela e o fundo municipal), a maior. Fora disso, nenhuma:
  // em Belo Horizonte, o que o governo do estado pagou sairia como pago pela prefeitura. A ficha da emenda mostra todos.
  let linhaDaEmenda = new Map();
  function escolherLinhas(ls) {
    linhaDaEmenda = new Map([...d3.group(ls, (l) => l[0])]   // as linhas vêm da maior para a menor
      .map(([num, g]) => [num, g.length === 1 || g.every((l) => daPrefeitura(l[6])) ? g[0] : null]));
  }
  // A lista do ano traz cópias das linhas (doAno): compara pela emenda e pelo favorecido.
  const ehALinha = (l) => { const x = linhaDaEmenda.get(l[0]); return !!x && x[6] === l[6] && x[7] === l[7] && x[3] === l[3] && x[4] === l[4]; };
  /** Para quem foi, em palavras comuns: o fundo e a secretaria do município são a prefeitura. O nome inteiro fica na ficha e na planilha. */
  function paraQuem(fav, d) {
    if (typeof fav === "number") return { nome: ["a prefeitura", "uma entidade", "o governo do estado"][fav] };   // o estado só diz o tipo
    if (!fav) return { nome: "quem recebeu não foi informado" };
    if (ESTADUAL && /^(fms|fmas|sms|prefeitura|fundo municipal|munic[ií]pio)\b/i.test(fav)) return { nome: "a prefeitura", ele: "Ela" };
    if (ESTADUAL && /^encargos gerais do estado/i.test(fav)) return { nome: "o governo do estado", ele: "Ele" };
    // Muita entidade e empresa tem "Distrito Federal" no nome: do governo, só o que começa como órgão.
    if (/distrito federal/i.test(fav)) return /^(distrito federal|governo|fundo|secretaria|pol[ií]cia|corpo de bombeiros|departamento|defensoria)/i.test(fav)
      ? { nome: "o governo do DF", ele: "Ele" } : { nome: nomeForn([fav]) };
    if (daPrefeitura(fav) && !/^(associa|cons[oó]rcio|conselho|confedera|federa|sindicato|institut|uni[aã]o)/i.test(fav)) return { nome: "a prefeitura", ele: "Ela" };
    if (/^(fundo|secretaria)\b.*\b(estad|fes\b|fundes)|^estado d/i.test(fav)) return { nome: "o governo do estado", ele: "Ele" };
    return { nome: nomeForn([fav]) };
  }
  // O extrato por emenda, do TCU, quase não tem o que foi pago até 2021: dessas, a falta de gasto não quer dizer nada.
  const EXTRATO_DESDE = 2022;
  /** O que já saiu da conta: "Ela já pagou 7 fornecedores. O que mais recebeu: X, R$ 1,9 mi." */
  function linhaPagou(l, quem) {
    if (!munForn) return "";
    const p = munForn.e[l[0]];
    if (!p) return quem.ele && daPrefeitura(l[6]) && FORN_ATE && l[4] >= EXTRATO_DESDE ? `Sem gasto no extrato até ${dataBr(FORN_ATE)}.` : "";
    if (!ehALinha(l)) return "";
    const [, , n, top] = p;
    if (!top.length) return "De lá, foi para outras contas da prefeitura.";
    const [i, v] = top[0], nome = escapar(nomeForn(munForn.f[i])), valor = reais(v).replace(/ /g, "\u00a0");
    if (n > 1) return `${quem.ele ? `${quem.ele} já pagou ${n} fornecedores` : `${n} fornecedores já foram pagos`}. O que mais recebeu: ${nome}, ${valor}.`;
    return quem.ele ? `${quem.ele} já pagou ${valor} a ${nome}.` : `Já foram pagos ${valor} a ${nome}.`;
  }

  // ---- "Quem recebeu": a lista ao contrário ----------------------------------------------
  // Cada um que a prefeitura pagou com dinheiro de emenda e, embaixo, as emendas que mais pagaram a ele.
  // As emendas aparecem ao abrir cada um. Vem de cid/<ibge>.json (o mesmo da lista inteira na página da cidade): {"a": [atividades], "e": [emendas],
  // "l": [[nome, cnpj, atividade, valor, pago pela conta, exato, ano, ano, MEI, grupo, cpf mascarado, quantas
  // emendas, [[índice em "e", valor], …]], …]}. Só é baixado ao trocar para "Quem recebeu". O CPF mascarado não
  // aparece aqui: o MEI vai pelo nome e pelo CNPJ.
  let munModo = "emendas", munRec = null;
  const abertos = new Set();   // de quem as emendas estão abertas
  const temRecebeu = () => (ESTADUAL ? (munDados ?? []).some((l) => typeof l[6] === "string") : !!(munForn && munForn.n));
  const cnpjF = (c) => c.length === 14 ? `${c.slice(0, 2)}.${c.slice(2, 5)}.${c.slice(5, 8)}/${c.slice(8, 12)}-${c.slice(12)}` : c;
  const minuscula = (t) => (t && !/^[A-Z]{2}/.test(t) ? t[0].toLowerCase() + t.slice(1) : t || "");
  async function carregarRecebeu(d) {
    if (ESTADUAL || munRec?.ibge === d.ibge) return;
    const doc = await d3.json(`${FORN}/cid/${d.ibge}.json`).catch(() => null);
    if (munSel !== d) return;
    munRec = doc && doc.e ? { ...doc, ibge: d.ibge } : { ibge: d.ibge, a: [], e: [], l: [], falhou: true };
  }
  /** A emenda da lista de quem recebeu: o autor, o tipo e o ano, pela lista de emendas da cidade (mun/<ibge>.json). */
  function linhaEmenda(num, v, porNum) {
    const l = porNum.get(num);
    const autor = l ? l[1] : "";
    return `<div class="em">${autor ? cara(autor, "p") : `<span class="cara p vazia">?</span>`}
      <div><b>${escapar(autor || `Emenda nº ${num}`)}</b>
      <small>${[l?.[2], num.slice(0, 4)].filter(Boolean).map(escapar).join(" · ")} · ${verEmenda(num)}</small></div>
      <i>${reais(v)}</i></div>`;
  }
  function filtradosRecebeu(porNum) {
    const linhas = (munRec?.l ?? []).map((l, i) => [l, i]);
    if (!munBusca) return linhas;
    const t = semAcento(munBusca.toLowerCase()), dig = munBusca.replace(/\D/g, "");
    return linhas.filter(([l]) => (dig.length >= 3 && l[1].includes(dig))
      || [l[0], munRec.a[l[2]], ...l[12].map(([i]) => porNum.get(munRec.e[i])?.[1])]
        .some((c) => c && semAcento(String(c).toLowerCase()).includes(t)));
  }
  // A atividade do CNPJ (o nome da CNAE), curta, para as mais comuns; as outras vão como estão no cadastro.
  const ATIVIDADES = [
    [/^comercio atacadista de medicamentos/, "Distribuidora de remédios"], [/^comercio varejista de produtos farmaceuticos/, "Farmácia"],
    [/^atividades de atendimento hospitalar/, "Hospital"], [/^atividades de atendimento em pronto-socorro/, "Pronto-socorro e hospital"],
    [/^laboratorios clinicos/, "Laboratório de exames"], [/^comercio atacadista de instrumentos e materiais para uso medico/, "Distribuidora de material médico"],
    [/^fornecimento de alimentos preparados/, "Refeições prontas"], [/^atividades de apoio a gestao de saude/, "Apoio à gestão de saúde"],
    [/^construcao de edificios/, "Construtora"], [/^construcao de rodovias/, "Construtora de estradas"], [/^obras de urbanizacao/, "Obras em ruas e praças"],
    [/^atividades de associacoes de defesa de direitos sociais/, "Associação de defesa de direitos"],
  ];
  const atividadeCurta = (t) => ATIVIDADES.find(([re]) => re.test(semAcento(t ?? "")))?.[1] ?? t ?? "";
  /** Nos estados: cada um que recebeu, com a soma e as emendas dele, da lista da cidade. O fundo e a secretaria são a prefeitura. */
  function recebedores(ls, d) {
    const por = new Map();
    for (const l of ls) {
      const nome = typeof l[6] === "string" ? maiuscula(paraQuem(l[6], d).nome) : "";
      const chave = nome ? slugDe(nome) : "sem-nome", r = por.get(chave) ?? { chave, nome, v: 0, ls: [] };
      r.v += l[5]; r.ls.push(l); por.set(chave, r);
    }
    return [...por.values()].sort((a, b) => !a.nome - !b.nome || b.v - a.v);   // os sem nome, no fim
  }
  function pintarRecebeuEstadual(d) {
    const rs = recebedores(munFiltradas(), d);
    elMun.lista.innerHTML = rs.slice(0, munLimite).map((r) => {
      const aberto = abertos.has(r.chave);
      return `<li class="rec">
        <button type="button" class="linha" data-cnpj="${escapar(r.chave)}" aria-expanded="${aberto}">
          <span class="txt"><span class="quem">${escapar(r.nome || "Sem o nome de quem recebeu")}</span><span class="para">${escapar(r.nome ? paraQue(r.ls) : "O estado não informou nestas emendas")}</span></span>
          <span class="valor">${reais(r.v * 1e3)}</span>${SETA}
        </button>
        ${aberto ? `<div class="dentro">${porAutorDaCidade(r.ls).map((g) => `<div class="em">${cara(autorLegivel(g.autor), "p")}
          <div><b>${escapar(autorLegivel(g.autor))}</b><small>${escapar(paraQue(g.ls))}</small></div><i>${reais(g.v * 1e3)}</i></div>`).join("")}</div>` : ""}
      </li>`;
    }).join("") || `<li class="nada">${munBusca ? "Nada com esse nome ou assunto." : "Nenhuma emenda com esse filtro."}</li>`;
    const resto = rs.length - munLimite;
    elMun.mais.hidden = resto <= 0;
    elMun.mais.textContent = resto === 1 ? "Mostrar mais um" : resto <= 60 ? `Mostrar os outros ${resto}` : `Mostrar mais 60 de ${resto}`;
  }
  function pintarRecebeu(d) {
    if (!munRec || munRec.ibge !== d.ibge) {
      elMun.nota.hidden = true;
      elMun.lista.innerHTML = `<li class="nada">Carregando quem recebeu…</li>`;
      elMun.mais.hidden = true;
      return;
    }
    const porNum = new Map((munDados ?? []).map((l) => [l[0], l]));
    const f = filtradosRecebeu(porNum);
    const anos = munRec.l.length ? [d3.min(munRec.l, (l) => l[6]), d3.max(munRec.l, (l) => l[7])] : [];
    const temExato = munRec.l.some((l) => l[5]), soExato = munRec.l.every((l) => l[5]);
    // O ano do alto não vale aqui (o arquivo soma todos): a nota diz quais, para o número não parecer do ano escolhido.
    elMun.nota.hidden = !munRec.l.length;
    elMun.nota.innerHTML = `Quem ${d.ibge === DF ? "o governo do DF" : "a prefeitura"} pagou com dinheiro de emendas, <b>${anos[0] === anos[1] ? `em ${anos[0]}` : `somando ${anos[0]} a ${anos[1]}`}</b>. ${soExato ? "" : temExato
      ? "Os valores são estimados, menos onde está escrito “valor exato”." : "Os valores são estimados."}`;
    elMun.lista.innerHTML = f.length ? f.slice(0, munLimite).map(([l]) => {
      const [nome, cnpj, ai, v, , exato, , , , , , n, ems] = l;
      const semNome = !cnpj, chave = cnpj || "sem-cnpj", aberto = abertos.has(chave);
      return `<li class="rec">
        <button type="button" class="linha" data-cnpj="${escapar(chave)}" aria-expanded="${aberto}">
          <span class="txt"><span class="quem">${escapar(semNome ? "Quem recebeu não aparece no extrato" : nomeForn([nome]))}</span>
            <span class="para">${[semNome ? "O TCU não mostra o nome nem o CNPJ" : escapar(atividadeCurta(munRec.a[ai])), exato ? "valor exato" : ""].filter(Boolean).join(" · ")}</span></span>
          <span class="valor">${reais(v)}</span>${SETA}
        </button>
        ${aberto ? `<div class="dentro">
          <div>Com o dinheiro de ${n === 1 ? "1 emenda" : `${n} emendas`}${ems.length > 1 ? ", da que mais pagou para a que menos pagou" : ""}:</div>
          ${ems.map(([ei, ve]) => linhaEmenda(munRec.e[ei], ve, porNum)).join("")}
          ${n > ems.length ? `<div>e mais ${n - ems.length} ${n - ems.length === 1 ? "emenda" : "emendas"}, com valores menores.</div>` : ""}
          ${semNome ? "" : `<div class="papel">CNPJ ${cnpjF(cnpj)}${munRec.a[ai] ? ` · ${escapar(minuscula(munRec.a[ai]))}` : ""}</div>`}</div>` : ""}
      </li>`;
    }).join("") + (soExato ? "" : `<li class="nota-rec">Estimado: a conta tinha outros repasses, e contamos a parte da emenda em cada pagamento.</li>`)
      : `<li class="nada">${munRec.falhou ? "Não deu para carregar a lista agora." : "Ninguém com esse nome, CNPJ ou político."}</li>`;
    const resto = f.length - munLimite;
    elMun.mais.hidden = resto <= 0;
    elMun.mais.textContent = resto === 1 ? "Mostrar mais um" : resto <= 60 ? `Mostrar os outros ${resto}` : `Mostrar mais 60 de ${resto}`;
  }
  elMun.modo.onclick = async (ev) => {
    const b = ev.target.closest("button[data-modo]"); if (!b || b.dataset.modo === munModo) return;
    munModo = b.dataset.modo; munBusca = ""; elMun.busca.value = ""; munLimite = PRIMEIROS; abertos.clear();
    pintarMunicipio();
    elMun.corpo.scrollTop = 0;
    if (munModo === "recebeu" && munSel) { const d = munSel; await carregarRecebeu(d); if (munSel === d) pintarMunicipio(); }
  };

  async function abrirMunicipio(d) {
    const trocou = munSel?.ibge !== d.ibge;
    munSel = d; munBusca = ""; munLimite = PRIMEIROS; munTodos = false; elMun.busca.value = ""; mostrarBaixar(false);
    esconder(true);
    // Entrar na cidade: o painel abre por cima, à direita, e o mapa enquadra o território na parte
    // livre — como clicar no estado entra no estado. Ao fechar, a vista volta a ser a de antes.
    if (!main.classList.contains("com-mun")) antesDaCidade = d3.zoomTransform(svg.node());
    main.classList.add("com-mun");
    atualizarVolta();
    // O autor ou tipo escolhido no alto vale também para a lista da cidade: os filtros ficam só lá.
    desenharMarcas();
    enquadrarCidade(d);
    if (trocou) {
      munDados = null; munForn = null; munRec = null; abertos.clear(); abertosAutor.clear(); todasDoAutor.clear(); foraAberta = false;
      elMun.corpo.scrollTop = 0; pintarMunicipio();
    }
    const [dados, forn] = await Promise.all([d3.json(`${BASE}/mun/${d.ibge}.json`).catch(() => []),
      FORN ? d3.json(`${FORN}/mun/${d.ibge}.json`).catch(() => null) : null]);
    if (munSel !== d) return;
    munDados = dados; munForn = forn;
    escolherLinhas(dados);
    if (!temRecebeu()) munModo = "emendas";
    pintarMunicipio();
    if (munModo === "recebeu") { await carregarRecebeu(d); if (munSel === d) pintarMunicipio(); }
  }
  let antesDaCidade = null;
  function enquadrarCidade(d) {
    entrou = null;
    if (noCelular()) return;
    // No computador o painel toma a direita; no celular é uma folha fixa embaixo, e o mapa sobe para
    // o alto da tela, de modo que a faixa livre acima da folha é onde a cidade cabe.
    const celular = innerWidth <= 1100;
    if (celular) main.scrollIntoView({ block: "start" });
    const m = palco.getBoundingClientRect(), munEl = document.getElementById("mun");
    const painel = munEl.getBoundingClientRect();
    // A folha ainda está quase vazia quando o clique chega (a lista de emendas vem depois): a altura
    // que vale é a máxima que o CSS lhe dá, não a de agora.
    const folha = Math.max(painel.height, parseFloat(getComputedStyle(munEl).maxHeight) || 0);
    const livreW = celular ? m.width : m.width - painel.width;
    const livreH = celular ? Math.max(160, Math.min(m.height, innerHeight - folha - m.top)) : m.height;
    const f = feicaoMun.get(d.ibge);
    const b = f ? caminho.bounds(f) : [projecao(d.c), projecao(d.c)];
    const bw = Math.max(b[1][0] - b[0][0], 1e-6), bh = Math.max(b[1][1] - b[0][1], 1e-6);
    const k = Math.min(400, 0.62 * Math.min(livreW / bw, livreH / bh));
    const cx = (b[0][0] + b[1][0]) / 2, cy = (b[0][1] + b[1][1]) / 2;
    svg.transition().duration(700).call(zoom.transform, d3.zoomIdentity.translate(livreW / 2 - k * cx, livreH / 2 - k * cy).scale(k));
  }
  /** Leva o mapa até caber um conjunto de municípios (o território de um parlamentar); sem conjunto, volta ao Brasil. */
  function enquadrar(conjunto) {
    if (noCelular()) return;
    const m = palco.getBoundingClientRect();
    if (!conjunto || !conjunto.length) { svg.transition().duration(600).call(zoom.transform, d3.zoomIdentity); return; }
    const ps = conjunto.map((d) => projecao(d.c));
    const [x0, x1] = d3.extent(ps, (p) => p[0]), [y0, y1] = d3.extent(ps, (p) => p[1]);
    // Nos estados, já no nível das cidades: as do deputado são todas do mesmo estado.
    const k = Math.max(ESTADUAL ? ZOOM_MALHA : 1, Math.min(12, 0.8 / Math.max((x1 - x0) / m.width, (y1 - y0) / m.height, 1e-9)));
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    svg.transition().duration(700).call(zoom.transform, d3.zoomIdentity.translate(m.width / 2 - k * cx, m.height / 2 - k * cy).scale(k));
  }
  function fecharMunicipio() {
    munSel = null; munDados = null; munForn = null; munRec = null;
    main.classList.remove("com-mun");
    atualizarVolta();
    desenharMarcas();
    pintarTotal();
    // Escolheu um parlamentar com a cidade aberta: ao fechar, o mapa vai ao território dele.
    if (antesDaCidade) { svg.transition().duration(600).call(zoom.transform, antesDaCidade); antesDaCidade = null; }
    else if (autorSel) enquadrar(emDesenho);
  }
  // Uma emenda paga em mais de um ano traz quanto foi em cada um (l[9]: {ano: R$ mil}): no ano escolhido entra só a
  // parte dele. Os arquivos de antes do FORMATO 3 (emendas_mapa.py) não têm essa parte: a emenda entra inteira, e a
  // nota da lista avisa (semRepartir).
  const noAno = (l) => iAno === ANOS.length || (l[9] ? ANOS[iAno] in l[9] : l[3] <= ANOS[iAno] && ANOS[iAno] <= l[4]);
  const doAno = (l) => {
    if (iAno === ANOS.length || !l[9]) return l;
    const x = l.slice(); x[5] = l[9][ANOS[iAno]]; return x;
  };
  // O filtro do alto, aplicado à cidade: com autor, só as dele (o tipo não se aplica a um autor);
  // sem autor, só as do tipo escolhido. "Ver de todos" (munTodos) desliga isso só na lista.
  const filtroAlto = () => !munTodos && (autorSel || filtroTipo);
  const doFiltroAlto = (l) => !filtroAlto() || (autorSel ? l[1] === autorSel : l[2] === filtroTipo);
  const munDoAno = () => (munDados ?? []).filter((l) => noAno(l) && doFiltroAlto(l)).map(doAno).sort((a, b) => b[5] - a[5]);
  /** O total da cidade sem o filtro do alto (para "ver de todos"): a série geral do município. */
  const valorSemFiltro = (d) => d.s ? (iAno === ANOS.length ? d.s.reduce((a, b) => a + b, 0) : d.s[iAno]) : 0;
  // O objeto é o de quem recebeu, nunca o de outro favorecido da mesma emenda: um texto, null (sem objeto informado)
  // ou [[objeto ou null, R$ mil previstos], …] quando nenhum vale sozinho para o valor da linha (emendas_mapa.py).
  const PLANOS_NA_LISTA = 3;
  const objetoTexto = (o) => (Array.isArray(o)
    ? o.map(([t, mil]) => `${t || "sem objeto informado"}${mil ? ` (previsto: ${brl(mil)})` : ""}`).join(" | ") : o ?? "");
  const encurtar = (t, n) => (t.length > n ? `${t.slice(0, n).replace(/\s+\S*$/, "")}…` : t);
  function objetoHtml(o) {   // só o que veio em lista: vários planos, ou um que não cobre o valor todo
    const resto = o.length - PLANOS_NA_LISTA;
    return `<div class="objeto">${o.length === 1 ? "Só parte deste valor tem objeto informado:" : `${o.length} planos para este dinheiro, com o valor previsto:`}
      <ul>${o.slice(0, PLANOS_NA_LISTA).map(([t, mil]) => `<li>${t ? escapar(encurtar(t, 160)) : "<i>sem objeto informado</i>"}${mil ? ` · <b>${brl(mil)}</b>` : ""}</li>`).join("")}</ul>
      ${resto > 0 ? `e mais ${resto} ${resto === 1 ? "plano" : "planos"}.` : ""}</div>`;
  }
  // Uma emenda de bancada de outro estado que aparece aqui é pagamento a quem tem endereço na
  // cidade: a obra é lá, o dinheiro passou por aqui. Quando o favorecido é a própria cidade
  // (prefeitura, fundo municipal, entidade com o nome dela), não é esse caso e nada é marcado.
  function deFora(l, d) {
    const uf = ufDaBancada(l[1]);
    if (!uf || uf === d.u) return null;
    const quem = semAcento(String(l[6] ?? ""));
    return d.chaves.some((c) => quem.includes(c)) ? null : uf;
  }
  /** O número no alto é do que está em foco: o Brasil (ou o autor), ou o município aberto. */
  let totalGeral = { total: 0, n: 0 };
  // O total saiu do cabeçalho (era um número parado tomando espaço): a cidade aberta tem o dela no
  // painel e o autor escolhido tem o dele na faixa. A função fica para o caso de o elemento voltar.
  function pintarTotal() {
    const el = document.getElementById("total"), sub = document.getElementById("total-sub");
    if (!el || !sub) return;
    el.parentElement.classList.toggle("mun", !!munSel);
    if (munSel) {
      const d = munSel;
      el.textContent = brl(valorDe(d));
      sub.textContent = `${d.n}, ${d.u} · ${munDados ? `${quantasEmendas(munDados)} emendas · ` : ""}${rotuloAno()}`;
      return;
    }
    el.textContent = brl(totalGeral.total);
    sub.textContent = `${totalGeral.n.toLocaleString("pt-BR")} municípios · ${rotuloAno()}`
      + `${filtroTipo && !autorSel ? ` · só ${filtroTipo.toLowerCase()}` : ""}`
      + `${semDF ? " · sem Brasília" : ""}`;
  }

  const slugDe = (s) => s.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  // A página do político (/politicos/<uf>/<nome>), quando existe: o mapa autor → endereço vem pronto do build.
  const paginaAutor = (() => { try { return JSON.parse(document.getElementById("politicos-autores")?.textContent || "{}"); } catch { return {}; } })();
  const paginaDe = (nome) => (ESTADUAL ? caras[nome]?.pagina : paginaAutor[slugDe(nome)]) ?? null;
  // O cadastro das fotos traz o partido da primeira legislatura da pessoa (PSC, PRB…): quem tem página no site vai com o de hoje.
  const partidoHoje = (() => { try { return JSON.parse(document.getElementById("politicos-partidos")?.textContent || "{}"); } catch { return {}; } })();
  if (!ESTADUAL) for (const [nome, p] of Object.entries(caras)) p.partido = partidoHoje[slugDe(nome)] ?? p.partido?.replace(/\*+$/, "");

  // ---- Em palavras comuns ------------------------------------------------------------------
  // O repasse da saúde e o da assistência social vêm com nome de fórmula, igual no país inteiro ("Incremento ao Piso
  // da Atenção Primária"). A lista diz para que serve; o nome oficial fica no detalhe, em "No papel". Cada fórmula:
  // [o que reconhece, na linha do político, junto de outro assunto, no detalhe]. O que não é fórmula vai como está escrito.
  const FORMULAS = [
    [/piso da atencao (primaria|basica)/, "postos de saúde", "postos de saúde", "Postos de saúde"],
    [/media e alta complexidade|assistencia hospitalar e ambulatorial/, "hospitais e exames", "hospitais", "Hospitais, exames e especialistas"],
    [/^aquisicao de equipamento.*(atencao (basica|primaria)|unidade basica)/, "equipamentos para postos de saúde", "postos de saúde", "Equipamentos para postos de saúde"],
    [/^construcao de unidade (basica|de atencao (basica|primaria))/, "construção de postos de saúde", "postos de saúde", "Construção de posto de saúde"],
    [/^(reforma|ampliacao) de unidade (basica|de atencao (basica|primaria))/, "obras em postos de saúde", "postos de saúde", "Obra em posto de saúde"],
    [/^aquisicao de equipamento.*atencao especializada/, "equipamentos para hospitais e clínicas", "hospitais", "Equipamentos para hospitais e clínicas"],
    [/^construcao de unidade de atencao especializada/, "construção de hospital ou clínica", "hospitais", "Construção de hospital ou clínica"],
    [/^(reforma|ampliacao) de unidade de atencao especializada/, "obras em hospitais e clínicas", "hospitais", "Obra em hospital ou clínica"],
    [/^aquisicao de unidade movel de saude/, "ambulâncias e veículos de saúde", "ambulâncias", "Ambulância ou outro veículo de saúde"],
    [/fundo nacional de assistencia social|rede de servicos do sistema unico de assistencia social/, "assistência social", "assistência social", "Assistência social"],
  ];
  // A área do orçamento (função), com o nome que se usa na rua: [na linha, junto de outro assunto].
  const AREAS = {
    "Encargos especiais": ["repasse direto", "repasse direto"], "Segurança pública": ["segurança", "segurança"],
    "Urbanismo": ["ruas e obras urbanas", "obras urbanas"], "Múltiplo": ["várias áreas", "várias áreas"],
    "Desporto e lazer": ["esporte e lazer", "esporte"], "Comércio e serviços": ["turismo e comércio", "turismo"],
    "Direitos da cidadania": ["direitos e cidadania", "cidadania"], "Gestão ambiental": ["meio ambiente", "meio ambiente"],
    "Ciência e Tecnologia": ["ciência e tecnologia", "ciência"], "Organização agrária": ["reforma agrária", "reforma agrária"],
    "Defesa nacional": ["defesa", "defesa"], "Essencial à justiça": ["justiça", "justiça"],
    // As que só aparecem nos estados.
    "Transferência especial": ["repasse direto (Pix)", "repasse direto (Pix)"], "Não informado": ["assunto não informado", "assunto não informado"],
    "Outros": ["outros assuntos", "outros assuntos"],
  };
  const SEM_ASSUNTO = /^(sem informacao|esse plano de trabalho possui mais de um executor)/;
  const maiuscula = (t) => (t ? t[0].toUpperCase() + t.slice(1) : t);
  const nomeDoTipo = () => (filtroTipo === "Pix" ? "Pix" : filtroTipo.toLowerCase());
  // "RECAPEAMENTO da Rua XV": só a primeira palavra gritando vira "Recapeamento". O texto todo em maiúsculas fica: não dá para saber os nomes.
  const semGrito = (t) => t.replace(/^(\p{Lu}{4,})(?=\s+\S*\p{Ll})/u, (p) => p[0] + p.slice(1).toLowerCase());
  const objetosDe = (l) => (Array.isArray(l[8]) ? l[8].map(([t]) => t) : [l[8]]).filter((t) => t && !SEM_ASSUNTO.test(semAcento(t))).map(semGrito);
  /** O assunto de uma emenda: {solo, junto, titulo, formula}. */
  function assuntoDe(l) {
    for (const t of objetosDe(l)) {
      const f = FORMULAS.find(([re]) => re.test(semAcento(t)));
      if (f) return { solo: f[1], junto: f[2], titulo: f[3], formula: true };
    }
    if (l[2] === "Pix") return { solo: "repasse direto (Pix)", junto: "repasse direto (Pix)", titulo: "Repasse direto (Pix)" };
    const [solo, junto] = AREAS[l[7]] ?? [(l[7] || "sem área informada").toLowerCase(), (l[7] || "outros").toLowerCase()];
    return { solo, junto, titulo: maiuscula(solo) };
  }
  /** Para que serve o dinheiro de um político, numa linha: "Hospitais e postos de saúde". */
  function paraQue(ls) {
    if (ls.length === 1) {
      const a = assuntoDe(ls[0]), t = Array.isArray(ls[0][8]) ? "" : objetosDe(ls[0])[0];
      return !a.formula && t && t.length <= 70 ? t : maiuscula(a.solo);
    }
    const por = new Map();   // as linhas vêm da maior para a menor; assunto repetido soma
    // Saúde sem detalhe ao lado de hospitais ou postos: fica só "saúde", que vale para tudo.
    const saudes = ls.filter((l) => l[7] === "Saúde"), geral = saudes.some((l) => !assuntoDe(l).formula) && saudes.some((l) => assuntoDe(l).formula);
    for (const l of ls) { const a = geral && l[7] === "Saúde" ? { solo: "saúde", junto: "saúde" } : assuntoDe(l), x = por.get(a.junto) ?? { ...a, v: 0, solos: new Set() }; x.v += l[5]; x.solos.add(a.solo); por.set(a.junto, x); }
    const as = [...por.values()].sort((a, b) => b.v - a.v);
    if (as.length === 1) return maiuscula(as[0].solos.size === 1 ? as[0].solo : as[0].junto);
    const n = as.length - 2;
    return maiuscula(n > 0 ? `${as[0].junto}, ${as[1].junto} e mais ${n === 1 ? "um assunto" : `${n} assuntos`}` : `${as[0].junto} e ${as[1].junto}`);
  }
  /** A frase embaixo do total: a área que levou mais, em cada R$ 100. */
  function fraseDaArea(ls) {
    const total = d3.sum(ls, (l) => l[5]); if (!(total > 0)) return "";
    const [area, v] = [...d3.rollup(ls, (g) => d3.sum(g, (l) => l[5]), (l) => l[7])].sort((a, b) => b[1] - a[1])[0];
    if (ESTADUAL && ["Não informado", "Outros"].includes(area)) return "";   // não diz nada a quem lê
    const n = Math.round((100 * v) / total);
    const PARA = { "Saúde": "para a saúde", "Encargos especiais": "por repasse direto, sem área definida", "Transferência especial": "por repasse direto (Pix), sem área definida", "Múltiplo": "para emendas de várias áreas",
      "Educação": "para a educação", "Agricultura": "para a agricultura", "Assistência social": "para a assistência social", "Segurança pública": "para a segurança",
      "Cultura": "para a cultura", "Defesa nacional": "para a defesa", "Transporte": "para o transporte" };
    const para = PARA[area] ?? `para ${(AREAS[area]?.[0] ?? area ?? "áreas não informadas").toLowerCase()}`;
    return n >= 100 ? `${v === total ? "Tudo" : "Quase tudo"} foi ${para}.` : `De cada R$ 100, R$ ${n} foram ${para}.`;
  }

  // ---- "Quem mandou": uma linha por autor, com a soma e para que foi; o clique abre as emendas dele --------------
  const PRIMEIROS = 10, POR_AUTOR = 10;
  const abertosAutor = new Set(), todasDoAutor = new Set();   // quem está aberto; e quem teve "ver as outras" clicado
  let foraAberta = false;
  const autorLegivel = (a) => (!a || a === "Sem Informação" ? "Autor não informado" : a);
  const munFiltradas = () => munDoAno().filter((l) => {
    if (!munBusca) return true;
    const t = semAcento(munBusca), a = assuntoDe(l);
    return [l[0], autorLegivel(l[1]), partidoDe(l[1]), l[2], typeof l[6] === "number" ? paraQuem(l[6]).nome : l[6], l[7], objetoTexto(l[8]), a.solo, a.titulo].some((c) => c && semAcento(String(c)).includes(t));
  });
  const porAutorDaCidade = (ls) => [...d3.group(ls, (l) => l[1])]
    .map(([autor, g]) => ({ autor, ls: g, v: d3.sum(g, (l) => l[5]) })).sort((a, b) => b.v - a.v);
  const verEmenda = (num) => `<a class="ver" href="/emendas/buscar?emenda=${encodeURIComponent(num)}" title="Emenda ${escapar(num)}: todos os pagamentos, para quem e onde">Ver a emenda\u00a0›</a>`;
  /** Uma emenda, no detalhe do político: para quê e quanto; para quem foi e o que já foi gasto; e, miúdo, o nome
      oficial e o link da ficha (o item inteiro leva a ela). Quando é a única do político, para quê e quanto já estão na linha dele (so). */
  function emendaHtml(l, d, so) {
    const [num, , , a0, a1, mil, fav, , obj] = l, a = assuntoDe(l), texto = Array.isArray(obj) ? "" : objetosDe(l)[0] ?? "";
    const titulo = !a.formula && texto ? encurtar(texto, 140) : a.titulo;
    const repetido = so && (a.formula || !texto || texto.length <= 70);
    const quem = paraQuem(fav, d), anos = a0 === a1 ? "" : iAno === ANOS.length || !l[9] ? ` O valor soma ${a0} a ${a1}.`
      : ` Somando ${a0} a ${a1}, foram ${reais(d3.sum(Object.values(l[9])) * 1e3).replace(/ /g, "\u00a0")}.`;
    const oficial = a.formula && texto && semAcento(texto) !== semAcento(a.titulo) ? encurtar(texto.replace(/\s*\(mac\)/i, "").replace(/\.$/, ""), 60) : "";
    return `<div class="emenda">
      ${repetido ? "" : `<div class="topo"><b>${escapar(titulo)}</b>${so ? "" : `<b class="v">${reais(mil * 1e3)}</b>`}</div>`}
      ${Array.isArray(obj) ? objetoHtml(obj) : ""}
      <div>${fav ? `Foi para ${escapar(quem.nome)}.` : "Não foi informado para quem foi."} ${linhaPagou(l, quem)}${anos}</div>
      <div class="papel">${oficial ? `${escapar(oficial)} · ` : ""}${num && num !== "Sem informação" ? verEmenda(num) : "Emenda sem número"}</div>
    </div>`;
  }
  /** Nos estados: quem recebeu e a área, o valor, e para quê, como o estado escreve. Sem ficha: a emenda só existe na fonte. */
  function emendaEstadualHtml(l, d, so) {
    const quem = l[6] == null ? "" : maiuscula(paraQuem(l[6], d).nome), a = assuntoDe(l), texto = objetosDe(l)[0] ?? "";
    const area = l[2] === "Pix" ? "Repasse direto (Pix)" : a.titulo === "Assunto não informado" ? "" : maiuscula((AREAS[l[7]]?.[0] ?? l[7] ?? ""));
    const titulo = quem ? `${escapar(quem)}${area ? `<small> · ${escapar(area)}</small>` : ""}` : escapar(area || "O estado não diz para quem foi nem a área");
    const repetido = so && texto && texto.length <= 70 && !a.formula;   // já está na linha do deputado
    return `<div class="emenda">
      <div class="topo"><span>${titulo}</span>${so ? "" : `<b class="v">${reais(l[5] * 1e3)}</b>`}</div>
      ${texto && !repetido ? `<div>${escapar(encurtar(texto, 160))}</div>` : ""}
    </div>`;
  }
  function autorHtml(g, d, aberto) {
    const { autor, ls, v } = g, conhecido = autor && autor !== "Sem Informação";
    const mostra = todasDoAutor.has(autor) ? ls : ls.slice(0, POR_AUTOR);
    const links = [
      conhecido && autor !== autorSel ? `<button type="button" class="so-dele" data-so="${escapar(autor)}" title="No mapa, todas as cidades para onde ${escapar(autor)} mandou">Ver outras cidades</button>` : "",
      paginaDe(autor) ? `<a href="${paginaDe(autor)}" title="A página de ${escapar(autor)}">Ver perfil</a>` : "",
    ].join("");
    return `<li class="mandou">
      <button type="button" class="linha" data-autor="${escapar(autor)}" aria-expanded="${aberto}">
        ${cara(autorLegivel(autor))}
        <span class="txt"><span class="quem">${escapar(autorLegivel(autor))}${partidoDe(autor) ? ` <small>${escapar(partidoDe(autor))}</small>` : ""}</span>
          <span class="para">${escapar(paraQue(ls))}</span></span>
        <span class="valor">${reais(v * 1e3)}</span>${SETA}
      </button>
      ${aberto ? `<div class="dentro">${mostra.map((l) => (ESTADUAL ? emendaEstadualHtml : emendaHtml)(l, d, ls.length === 1)).join("")}
        ${ls.length > mostra.length ? `<button type="button" class="mais-dele" data-mais="${escapar(autor)}">Ver as outras ${ls.length - mostra.length}</button>` : ""}
        ${links ? `<div class="links">${links}</div>` : ""}</div>` : ""}
    </li>`;
  }
  const SETA = `<svg class="seta" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><path d="M5 9l7 7 7-7"></path></svg>`;
  /** "de Alagoas, de Goiás e do Espírito Santo", dos nomes das bancadas ("Bancada do Espírito Santo"). */
  const emLista = (xs) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} e ${xs.at(-1)}`);

  function pintarMunicipio() {
    const d = munSel; if (!d) return;
    pintarTotal();
    const todas = munDoAno();
    const total = filtroAlto() || !(autorSel || filtroTipo) ? valorDe(d) : valorSemFiltro(d);
    const recebeu = munModo === "recebeu" && temRecebeu();
    // A linha que diz que a lista está filtrada pelo alto, com o caminho para ver tudo (e voltar).
    if ((autorSel || filtroTipo) && (ESTADUAL || !recebeu)) {
      const quem = autorSel
        ? `<b>${escapar(autorSel)}</b>${partidoDe(autorSel) ? ` <small>${escapar(partidoDe(autorSel))}</small>` : ""}`
        : `tipo <b>${escapar(nomeDoTipo())}</b>`;
      elMun.filtro.innerHTML = munTodos
        ? `Mostrando as emendas de todos os ${autorSel ? AUTORES : "tipos"}.<button type="button" data-filtro="volta">só ${autorSel ? `as de ${escapar(autorSel)}` : `as do tipo ${escapar(nomeDoTipo())}`}</button>`
        : `Só as emendas ${autorSel ? "de " : "do "}${quem}.<button type="button" data-filtro="todos">ver de todos os ${autorSel ? AUTORES : "tipos"}</button>`;
      elMun.filtro.hidden = false;
    } else elMun.filtro.hidden = true;
    elMun.nome.innerHTML = `${escapar(d.n)} <small>${escapar(d.u)}</small>`;
    document.getElementById("mun-ficha").href = `/cidades/${d.u.toLowerCase()}/${slugDe(d.a ?? d.n)}/`;
    // O total por extenso e uma frase: quanto de cada R$ 100 foi para a área que levou mais.
    const frase = fraseDaArea(todas);
    elMun.resumo.innerHTML = munDados
      ? `<b class="grande">${porExtenso(total)}</b> em emendas ${ESTADUAL ? `${dosDeputados(d.u)} ` : ""}${iAno === ANOS.length ? `de ${ANOS[0]} a ${ANOS.at(-1)}` : `em ${rotuloAno()}`}.`
        + (frase ? `<span class="sub">${frase}</span>` : "")
        + (ESTADUAL && total > 0 && avisoDoPago(d.u) ? `<span class="sub">${avisoDoPago(d.u)}</span>` : "")
        + (ESTADUAL && total === 0 && iAno < ANOS.length && dados.uf[d.u].s[iAno] == null ? `<span class="sub">O estado só publica as emendas de ${anosDe(d.u)}.</span>` : "")
      : `Carregando as emendas…`;
    // A chave Quem mandou | Quem recebeu: só com a lista de quem recebeu publicada para a cidade.
    elMun.modo.hidden = !temRecebeu();
    for (const b of elMun.modo.querySelectorAll("button")) b.setAttribute("aria-pressed", String(b.dataset.modo === (recebeu ? "recebeu" : "emendas")));
    elMun.busca.placeholder = ESTADUAL ? (temRecebeu() ? "Buscar deputado, entidade ou assunto" : "Buscar deputado ou assunto")
      : recebeu ? "Buscar empresa, CNPJ ou político" : "Buscar político ou assunto";
    const semRepartir = !recebeu && iAno < ANOS.length && todas.some((l) => l[3] !== l[4] && !l[9]);
    elMun.nota.hidden = !recebeu && !semRepartir;
    if (semRepartir) elMun.nota.textContent = `Emenda paga em mais de um ano aparece com o valor inteiro: a lista soma mais que o total de ${rotuloAno()}.`;
    elMun.fora.hidden = true;
    if (recebeu) { if (ESTADUAL) pintarRecebeuEstadual(d); else pintarRecebeu(d); return; }
    if (!munDados) { elMun.lista.innerHTML = ""; elMun.mais.hidden = true; return; }

    // As de bancada de outro estado ficam no fim, separadas: estão aqui só pelo endereço de quem recebeu.
    const f = munFiltradas(), fora = f.filter((l) => deFora(l, d));
    const gs = porAutorDaCidade(f.filter((l) => !deFora(l, d)));
    const sozinho = gs.length === 1;   // um só: já abre, não há o que escolher
    const abre = (g) => (sozinho ? !abertosAutor.has(g.autor) : abertosAutor.has(g.autor));
    elMun.lista.innerHTML = gs.length ? gs.slice(0, munLimite).map((g) => autorHtml(g, d, abre(g))).join("")
      : fora.length ? "" : `<li class="nada">${munBusca ? "Nada com esse nome ou assunto."
        : filtroAlto() && autorSel ? `${escapar(autorSel)} não mandou emendas para ${escapar(d.n)} em ${rotuloAno()}.` : "Nenhuma emenda com esse filtro."}</li>`;
    const resto = gs.length - munLimite;
    elMun.mais.hidden = resto <= 0;
    elMun.mais.textContent = resto === 1 ? "Mostrar mais um" : resto <= 60 ? `Mostrar os outros ${resto}` : `Mostrar mais 60 de ${resto}`;
    if (fora.length) {
      const quem = porAutorDaCidade(fora), nomes = quem.map((g) => g.autor.replace(/^Bancada\s+/i, ""));
      const quais = quem.length === 1 ? `da bancada ${nomes[0]}` : quem.length <= 3 ? `das bancadas ${emLista(nomes)}` : `das bancadas de ${quem.length} estados`;
      elMun.fora.innerHTML = `<p><b>${munBusca || semRepartir ? "" : "Desse total, "}${reais(d3.sum(fora, (l) => l[5]) * 1e3)} só passaram por aqui.</b> São emendas ${escapar(quais)}, pagas a quem tem endereço na cidade.
        <button type="button" data-fora aria-expanded="${foraAberta}">${foraAberta ? "Esconder" : "Ver quais"}</button></p>
        ${foraAberta ? `<ol class="lista-mun">${quem.map((g) => autorHtml(g, d, abertosAutor.has(g.autor))).join("")}</ol>` : ""}`;
      elMun.fora.hidden = false;
    }
  }
  const repintarDoInicio = () => { munLimite = PRIMEIROS; pintarMunicipio(); };
  document.getElementById("mun-voltar").onclick = fecharMunicipio;
  elMun.busca.oninput = () => { munBusca = elMun.busca.value.trim(); repintarDoInicio(); };
  elMun.mais.onclick = () => { munLimite += 60; pintarMunicipio(); };
  elMun.filtro.onclick = (ev) => {
    const b = ev.target.closest("button[data-filtro]"); if (!b) return;
    munTodos = b.dataset.filtro === "todos"; repintarDoInicio();
  };
  const trocar = (conjunto, x) => { if (!conjunto.delete(x)) conjunto.add(x); };
  // Um só ouvinte para a lista e para as de fora. Repintar troca os botões: o foco volta ao que foi tocado.
  elMun.corpo.addEventListener("click", async (ev) => {
    const b = ev.target.closest("button"); if (!b) return;
    const { autor, mais, so, cnpj, fora } = b.dataset;
    if (so !== undefined) {   // o mapa do político: sai da cidade e enquadra o território dele
      await carregarAutores();
      if (!porAutor.autores[so]) return;
      antesDaCidade = null; fecharMunicipio(); escolher(so);
      if (noCelular()) cel.aoBrasil();
      return;
    }
    if (autor !== undefined) trocar(abertosAutor, autor);
    else if (mais !== undefined) todasDoAutor.add(mais);
    else if (cnpj !== undefined) trocar(abertos, cnpj);
    else if (fora !== undefined) foraAberta = !foraAberta;
    else return;
    pintarMunicipio();
    const volta = autor !== undefined ? `[data-autor="${CSS.escape(autor)}"]` : cnpj !== undefined ? `[data-cnpj="${CSS.escape(cnpj)}"]` : fora !== undefined ? "[data-fora]" : "";
    if (volta) elMun.corpo.querySelector(volta)?.focus({ preventScroll: true });
  });

  // ---- Baixar a lista (planilha ou PDF): a que está na tela, inteira, com a busca e os filtros -----------------
  const baixar = document.getElementById("mun-baixar"), baixarMenu = document.getElementById("mun-baixar-menu");
  const mostrarBaixar = (sim) => { baixarMenu.hidden = !sim; baixar.setAttribute("aria-expanded", String(sim)); };
  baixar.onclick = (ev) => { ev.stopPropagation(); mostrarBaixar(baixarMenu.hidden); };
  document.addEventListener("click", () => mostrarBaixar(false), { signal });
  baixarMenu.onclick = (ev) => {
    const b = ev.target.closest("button[data-formato]"); if (!b || !munSel || !munDados) return;
    const t = tabelaDaTela(); if (!t) return;
    if (b.dataset.formato === "planilha") baixarPlanilha(t); else imprimirTabela(t);
  };
  /** {nome, titulo, nota, cab, linhas, numeros: colunas de dinheiro} do que está na tela. */
  function tabelaDaTela() {
    const d = munSel, arquivo = `${slugDe(d.n)}-${d.u.toLowerCase()}`;
    if (ESTADUAL) {
      const periodo = iAno === ANOS.length ? `${ANOS[0]} a ${ANOS.at(-1)}` : rotuloAno(), porQuem = munModo === "recebeu" && temRecebeu();
      return { nome: `emendas-estaduais-${arquivo}-${periodo.replace(" a ", "-")}`, titulo: `Emendas ${dosDeputados(d.u)} em ${d.n} (${d.u}), ${periodo}`,
        nota: `${avisoDoPago(d.u)} Fonte: ${dados.uf[d.u].fonte}.`.trim(), larguras: [32, 16, 8, 60, 16, 44, 22, 8, 16], numeros: [4],
        cab: ["Quem mandou", "Partido", "Pix", "Para quê", "Valor (R$)", "Foi para", "Área", "Ano", "Emenda"],
        linhas: (porQuem ? recebedores(munFiltradas(), d).flatMap((r) => r.ls) : munFiltradas()).map((l) => [autorLegivel(l[1]), partidoDe(l[1]), l[2] ? "sim" : "", objetoTexto(l[8]), l[5] * 1000,
          typeof l[6] === "number" ? paraQuem(l[6]).nome : l[6] ?? "", l[7] ?? "", l[3], l[0]]) };
    }
    if (munModo === "recebeu" && temRecebeu()) {
      if (munRec?.ibge !== d.ibge || munRec.falhou) return null;
      const porNum = new Map(munDados.map((l) => [l[0], l]));
      return { nome: `quem-recebeu-emendas-${arquivo}`, titulo: `Quem recebeu dinheiro de emendas em ${d.n} (${d.u})`,
        nota: `Pagamentos de todos os anos. Fonte: Tribunal de Contas da União.`, larguras: [48, 20, 50, 16, 12, 10, 10], numeros: [3],
        cab: ["Quem recebeu", "CNPJ", "Atividade", "Valor (R$)", "Valor é", "De", "Até"],
        linhas: filtradosRecebeu(porNum).map(([l]) => [l[1] ? nomeForn([l[0]]) : "Quem recebeu não aparece no extrato", l[1] ? cnpjF(l[1]) : "", munRec.a[l[2]] ?? "", l[3], l[5] ? "exato" : "estimado", l[6], l[7]]) };
    }
    return { nome: `emendas-${arquivo}-${iAno === ANOS.length ? `${ANOS[0]}-${ANOS.at(-1)}` : rotuloAno()}`,
      titulo: `Emendas parlamentares em ${d.n} (${d.u}), ${iAno === ANOS.length ? `${ANOS[0]} a ${ANOS.at(-1)}` : rotuloAno()}`,
      nota: `${munDoAno().some((l) => l[3] !== l[4] && !l[9]) && iAno < ANOS.length ? "Emenda paga em mais de um ano entra com o valor inteiro. " : ""}Fonte: Controladoria-Geral da União, Portal da Transparência.`,
      larguras: [32, 16, 12, 34, 16, 40, 22, 60, 8, 8, 16], numeros: [4],
      cab: ["Quem mandou", "Partido", "Tipo", "Para quê", "Valor (R$)", "Foi para", "Área", "Nome oficial", "De", "Até", "Emenda"],
      linhas: munFiltradas().map((l) => [autorLegivel(l[1]), partidoDe(l[1]), l[2], assuntoDe(l).titulo, l[5] * 1000, l[6] ?? "", l[7] ?? "", objetoTexto(l[8]), l[3], l[4], l[0]]) };
  }
  function salvar(partes, nome, tipo) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob(partes, { type: tipo })); a.download = nome;
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  }
  // Uma planilha .xlsx mínima, sem biblioteca: cinco XMLs num zip sem compressão. O Excel abre com as colunas na
  // largura certa e o valor como número (num CSV, o número da emenda virava 2,02644E+11).
  function baixarPlanilha({ nome, titulo, nota, cab, linhas, larguras, numeros }) {
    const x = (s) => String(s).replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
    const cel = (v, j, estilo) => (typeof v === "number" ? `<c s="${numeros.includes(j) ? 2 : 0}"><v>${v}</v></c>`
      : `<c s="${estilo}" t="inlineStr"><is><t xml:space="preserve">${x(v ?? "")}</t></is></c>`);
    const lin = (l, estilo = 0) => `<row>${l.map((v, j) => cel(v, j, estilo)).join("")}</row>`;
    const X = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>`, NS = "http://schemas.openxmlformats.org";
    const arquivos = {
      "[Content_Types].xml": `${X}<Types xmlns="${NS}/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>`,
      "_rels/.rels": `${X}<Relationships xmlns="${NS}/package/2006/relationships"><Relationship Id="rId1" Type="${NS}/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>`,
      "xl/workbook.xml": `${X}<workbook xmlns="${NS}/spreadsheetml/2006/main" xmlns:r="${NS}/officeDocument/2006/relationships"><sheets><sheet name="Emendas" sheetId="1" r:id="rId1"/></sheets></workbook>`,
      "xl/_rels/workbook.xml.rels": `${X}<Relationships xmlns="${NS}/package/2006/relationships"><Relationship Id="rId1" Type="${NS}/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="${NS}/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>`,
      "xl/styles.xml": `${X}<styleSheet xmlns="${NS}/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/><xf numFmtId="3" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`,
      "xl/worksheets/sheet1.xml": `${X}<worksheet xmlns="${NS}/spreadsheetml/2006/main"><cols>${larguras.map((w, i) => `<col min="${i + 1}" max="${i + 1}" width="${w}" customWidth="1"/>`).join("")}</cols><sheetData>${lin([titulo], 1)}${lin([`${nota} orcamentobrasileiro.com.br`])}${lin([])}${lin(cab, 1)}${linhas.map((l) => lin(l)).join("")}</sheetData></worksheet>`,
    };
    const cod = new TextEncoder(), partes = [], indice = []; let pos = 0;
    for (const [caminhoZip, texto] of Object.entries(arquivos)) {
      const n = cod.encode(caminhoZip), b = cod.encode(texto), crc = crc32(b);
      const cabeca = (assina, extra) => {   // o cabeçalho local e o do índice têm quase os mesmos campos
        const v = new DataView(new ArrayBuffer(extra ? 46 : 30)); let i = 0;
        const u2 = (z) => { v.setUint16(i, z, true); i += 2; }, u4 = (z) => { v.setUint32(i, z, true); i += 4; };
        u4(assina); if (extra) u2(20); u2(20); u2(0x0800); u2(0); u2(0); u2(0x21); u4(crc); u4(b.length); u4(b.length); u2(n.length); u2(0);
        if (extra) { u2(0); u2(0); u2(0); u4(0); u4(pos); }
        return new Uint8Array(v.buffer);
      };
      indice.push(cabeca(0x02014b50, true), n);
      partes.push(cabeca(0x04034b50, false), n, b); pos += 30 + n.length + b.length;
    }
    const tam = d3.sum(indice, (p) => p.length), fim = new DataView(new ArrayBuffer(22)), q = Object.keys(arquivos).length;
    fim.setUint32(0, 0x06054b50, true); fim.setUint16(8, q, true); fim.setUint16(10, q, true); fim.setUint32(12, tam, true); fim.setUint32(16, pos, true);
    salvar([...partes, ...indice, fim.buffer], `${nome}.xlsx`, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
  }
  function crc32(b) {
    let c = ~0;
    for (const o of b) { c ^= o; for (let k = 0; k < 8; k++) c = (c >>> 1) ^ (0xedb88320 & -(c & 1)); }
    return ~c >>> 0;
  }
  // O PDF sai da impressão do navegador ("Salvar como PDF"): uma página só com a tabela.
  function imprimirTabela({ nome, titulo, nota, cab, linhas, numeros }) {
    const w = open("", "_blank"); if (!w) return;
    // Na folha em pé cabem as colunas que se leem; o resto fica na planilha.
    const cols = cab.map((_, j) => j).filter((j) => !["Tipo", "Área", "Nome oficial", "De", "Até"].includes(cab[j]));
    const soma = d3.sum(linhas, (l) => l[numeros[0]]);
    w.document.write(`<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>${escapar(nome)}</title><style>
      body { font: 11px/1.4 Inter, system-ui, sans-serif; color: #191919; margin: 24px; }
      h1 { font: 700 20px/1.2 "Source Serif 4", Georgia, serif; margin: 0 0 4px; } p { margin: 0 0 14px; color: #3d3a33; }
      table { width: 100%; border-collapse: collapse; } th { text-align: left; border-bottom: 1px solid #191919; }
      th, td { padding: 5px 8px 5px 0; vertical-align: top; } td { border-bottom: 1px solid #ddd6c6; } tr { break-inside: avoid; }
      .n { text-align: right; white-space: nowrap; } @page { margin: 14mm; } @media print { body { margin: 0; } }</style></head><body>
      <h1>${escapar(titulo)}</h1><p>${linhas.length.toLocaleString("pt-BR")} linhas, R$ ${Math.round(soma).toLocaleString("pt-BR")}. ${escapar(nota)} orcamentobrasileiro.com.br</p>
      <table><thead><tr>${cols.map((j) => `<th${numeros.includes(j) ? ' class="n"' : ""}>${escapar(cab[j])}</th>`).join("")}</tr></thead><tbody>
      ${linhas.map((l) => `<tr>${cols.map((j) => `<td${numeros.includes(j) ? ' class="n"' : ""}>${escapar(numeros.includes(j) ? Math.round(l[j]).toLocaleString("pt-BR") : l[j] ?? "")}</td>`).join("")}</tr>`).join("")}
      </tbody></table></body></html>`);
    w.document.close(); w.focus(); setTimeout(() => w.print(), 300);
  }

  // Até 400×: um município pequeno do interior só enche a tela lá por 100–200× do Brasil inteiro.
  const zoom = d3.zoom().scaleExtent([1, 400])
    .on("start", () => svg.classed("arrastando", true))
    .on("zoom.entrou", (ev) => { if (ev.sourceEvent) entrou = null; })
    .on("end", () => {
      svg.classed("arrastando", false);
      const k = d3.zoomTransform(svg.node()).k;
      if (k < ZOOM_MALHA) entrou = null;
      if (nivelAgrupado !== nivelDe(k)) agrupar();   // passou de estados para municípios, ou o contrário
      else desenharMarcas();                         // só moveu ou mudou o zoom no mesmo nível: retratos e nomes do que está à vista
      pintarQuadro();
    })
    .on("zoom", (ev) => {
      const k = ev.transform.k;
      g.attr("transform", ev.transform);
      if (k >= ZOOM_MALHA) garantirMalha();
      svg.classed("perto", k >= ZOOM_MALHA).classed("toca-mun", k >= ZOOM_TOQUE);
      gMalha.attr("stroke-width", 0.45 / k);
      atualizarVolta();
      reposicionar();
      gUf.attr("stroke-width", 0.6 / k);
    });
  svg.call(zoom);

  // Entrar é fácil (um toque no estado, outro na cidade); sair não era: no celular não há roda do
  // mouse, e a pinça nem todo mundo descobre. O botão só aparece quando há de onde voltar.
  const voltaBrasil = document.getElementById("volta-brasil");
  const atualizarVolta = () => { if (munSel) quadro.hidden = true; voltaBrasil.hidden = d3.zoomTransform(svg.node()).k <= 1.01 && !munSel; };
  voltaBrasil.onclick = () => {
    if (munSel) { antesDaCidade = null; fecharMunicipio(); }
    esconder(true);
    svg.transition().duration(600).call(zoom.transform, d3.zoomIdentity);
  };

  const refluir = () => recalcular();
  let eraCelular = null;
  function dimensionar() {
    // Virar o celular de lado (ou estreitar a janela) troca de tela: a cidade aberta continua aberta.
    const antes = eraCelular; eraCelular = noCelular();
    if (eraCelular) {
      if (antes === false) { history.replaceState(null, "", munSel ? `#${munSel.ibge}` : location.pathname + location.search); cel.pintar(); }
      else if (antes) cel.redimensionar();
      return;
    }
    const m = palco.getBoundingClientRect();
    svg.attr("viewBox", `0 0 ${m.width} ${m.height}`);
    const folga = 18;
    projecao.fitExtent([[folga, folga], [m.width - folga, m.height - folga]], uf);
    if (ESTADUAL) {   // o total e a legenda ficam à esquerda: se o Brasil encostar neles, vai para a direita
      const fim = Math.max(parseFloat(getComputedStyle(raiz).getPropertyValue("--margem")) || 24, (m.width - 1280) / 2 + 24) + 214;
      if (caminho.bounds(uf)[0][0] < fim) projecao.fitExtent([[fim, folga + 34], [m.width - folga, m.height - folga]], uf);
    }
    gUf.selectAll("path").data(uf.features).join("path").attr("class", "uf").attr("d", caminho);
    if (ESTADUAL) ligarEstadosSemDados();
    if (malhaPronta) gMalha.selectAll("path").attr("d", caminho);
    recalcular();
    svg.call(zoom.transform, d3.zoomIdentity);
    if (antes && munSel) enquadrarCidade(munSel);
  }
  addEventListener("resize", dimensionar, { signal });

  // O "?" abre a caixinha de como ler (com a fonte e a saída para ver Brasília); fecha no ✕, fora ou com Esc.
  const ajuda = document.getElementById("ajuda"), ajudaCaixa = document.getElementById("ajuda-caixa");
  const mostrarAjuda = (sim) => { ajudaCaixa.hidden = !sim; ajuda.ariaExpanded = String(sim); };
  ajuda.onclick = (ev) => { ev.stopPropagation(); mostrarAjuda(ajudaCaixa.hidden); };
  ajudaCaixa.onclick = (ev) => ev.stopPropagation();
  document.addEventListener("click", () => { if (!ajudaCaixa.hidden) mostrarAjuda(false); }, { signal });
  document.addEventListener("keydown", (ev) => { if (ev.key === "Escape" && !ajudaCaixa.hidden) mostrarAjuda(false); }, { signal });
  // Os anos são uma linha do tempo, não um menu: um botão por ano, e "tudo" no fim.
  document.getElementById("ano").innerHTML = [
    ...ANOS.map((a, i) => `<button type="button" data-i="${i}" aria-pressed="${i === iAno}"${a === 2026 ? ' title="2026, até agora"' : ""}>${a}</button>`),
    `<button type="button" data-i="${ANOS.length}" aria-pressed="${iAno === ANOS.length}" title="${ANOS[0]}–${ANOS.at(-1)} somados">tudo</button>`].join("");
  const grupo = (sel, aplicar) => {
    for (const b of document.querySelectorAll(`${sel} button`)) b.onclick = () => {
      aplicar(b);
      for (const o of document.querySelectorAll(`${sel} button`)) o.ariaPressed = String(o === b);
      refluir(); esconder();
    };
  };
  grupo("#tipo", (b) => { filtroTipo = b.dataset.t; tipoLista.value = filtroTipo; if (porAutor) pintarLista(); if (munSel) { munTodos = false; pintarMunicipio(); } });
  grupo("#ano", (b) => { iAno = +b.dataset.i; anoLista.value = String(iAno); if (munSel) pintarMunicipio(); });
  // As listas escondidas espelham os botões: é por elas que a folha de filtros do celular muda o ano e o tipo.
  // Cada par de controles mexe no mesmo estado, e um acerta o outro.
  const tipoLista = document.getElementById("tipo-lista");
  tipoLista.innerHTML = [...document.querySelectorAll("#tipo button")]
    .map((b) => `<option value="${b.dataset.t}">${b.textContent}</option>`).join("");
  tipoLista.value = filtroTipo;
  tipoLista.onchange = () => {
    filtroTipo = tipoLista.value;
    for (const b of document.querySelectorAll("#tipo button")) b.ariaPressed = String(b.dataset.t === filtroTipo);
    if (porAutor) pintarLista();
    if (munSel) { munTodos = false; pintarMunicipio(); }
    refluir(); esconder();
  };
  const anoLista = document.getElementById("ano-lista");
  anoLista.innerHTML = [
    ...ANOS.map((a, i) => `<option value="${i}"${a === 2026 ? ' title="2026, até agora"' : ""}>${a}</option>`),
    `<option value="${ANOS.length}" title="${ANOS[0]}–${ANOS.at(-1)} somados">tudo somado</option>`].join("");
  anoLista.value = String(iAno);
  anoLista.onchange = () => {
    iAno = +anoLista.value;
    for (const b of document.querySelectorAll("#ano button")) b.ariaPressed = String(+b.dataset.i === iAno);
    if (munSel) pintarMunicipio();
    refluir(); esconder();
  };
  // Brasília não é um controle: é uma decisão de edição, explicada na nota de fonte embaixo do mapa
  // (fora deste bloco, na página), com uma saída para quem quiser ver.
  const verDf = document.getElementById("ver-df");
  if (verDf) verDf.onclick = (ev) => {
    ev.preventDefault();
    semDF = !semDF;
    verDf.textContent = semDF ? "ver com Brasília" : "esconder Brasília de novo";
    recalcular(); esconder();
  };

  // ---- Seletor de autor -------------------------------------------------------------------
  // O arquivo por autor (3,8 MB) só é baixado quando alguém abre o seletor.
  let porAutor = null;
  const abre = document.getElementById("abre-autor"), painel = document.getElementById("painel-autor");
  const fundo = document.getElementById("fundo-autor"), lista = document.getElementById("lista-autor");
  const busca = document.getElementById("busca-autor"), faixa = document.getElementById("faixa");
  async function carregarAutores() {
    if (porAutor) return porAutor;
    lista.innerHTML = `<li style="color:var(--texto-2)">Carregando os autores…</li>`;
    porAutor = await d3.json(`${BASE}/por-autor.json`);
    return porAutor;
  }

  function pintarLista() {
    if (!porAutor) return;
    const termo = busca.value.trim().toLowerCase();
    const itens = Object.entries(porAutor.autores)
      .filter(([nome, a]) => nome !== "Sem Informação"
        && (ESTADUAL || !filtroTipo || a.tipo === filtroTipo)
        && (!termo || (ESTADUAL ? semAcento(nome).includes(semAcento(termo)) : nome.toLowerCase().includes(termo))))
      .sort((a, b) => b[1].t - a[1].t).slice(0, 60);
    // Primeira linha sempre: sem ela, quem escolhe um autor fica preso nele — o ✕ da faixa
    // é o único caminho de volta e passa despercebido.
    const voltar = `<li data-autor="" aria-current="${!autorSel}">
      <span class="cara vazia">BR</span>
      <span><b>Todos os ${AUTORES}</b><small>o país inteiro, somando todo mundo</small></span></li>`;
    lista.innerHTML = voltar + (itens.length ? itens.map(([nome, a]) => `
      <li data-autor="${escapar(nome)}" aria-current="${nome === autorSel}">
        ${cara(nome)}
        <span><b>${escapar(nome)}</b><small>${escapar(legenda2(nome))}${a.tipo ? ` · ${a.tipo}` : ""}</small></span>
        <i>${brl(a.t)}</i>
      </li>`).join("") : `<li style="color:var(--texto-2)">Nada com esse nome.</li>`);
  }

  function abrirPainel(abrir) {
    abre.setAttribute("aria-expanded", String(abrir));
    painel.hidden = fundo.hidden = !abrir;
    if (!abrir) return;
    const r = abre.getBoundingClientRect();
    painel.style.left = Math.min(innerWidth - 362, r.left) + "px";
    painel.style.top = r.bottom + 4 + "px";
    busca.value = "";              // reabrir sempre começa do zero, senão o texto antigo se acumula
    carregarAutores().then(pintarLista);
    busca.focus();
  }

  function escolher(nome) {
    // Com uma cidade aberta, ela continua aberta: a lista dela passa a mostrar só o autor escolhido,
    // e o mapa atrás, o território dele. Fechar a cidade leva ao território inteiro (antesDaCidade some).
    if (munSel) { antesDaCidade = null; munTodos = false; munLimite = PRIMEIROS; }
    autorSel = nome;
    semAutorNoEndereco();
    semCidadeDoAutor = nome ? porAutor.autores[nome].sem ?? null : null;
    if (!nome) {
      serieAutor = null; faixa.hidden = true;
      document.getElementById("autor-rotulo").textContent = `todos os ${AUTORES}`;
    } else {
      const a = porAutor.autores[nome];
      serieAutor = new Map();
      for (const [iMun, iA, v] of a.p) {
        const ibge = porAutor.ibges[iMun];
        let s = serieAutor.get(ibge);
        if (!s) serieAutor.set(ibge, (s = new Array(ANOS.length).fill(0)));
        s[iA] += v;
      }
      document.getElementById("autor-rotulo").textContent = nome;
      const foto = caras[nome]?.foto;
      padraoImg.attr("href", foto || null);
      faixa.innerHTML = `${cara(nome, "g")}
        <span><h2>${escapar(nome)}</h2><small>${escapar(legenda2(nome))}${paginaDe(nome) ? ` · <a class="pagina" href="${paginaDe(nome)}">ver a página →</a>` : ""}</small>
          <span class="v" id="faixa-v"></span></span>
        ${foto ? `<button type="button" class="troca" id="troca-marca"></button>` : ""}
        <button type="button" id="limpa-autor" title="Ver todos os ${AUTORES}">✕</button>`;
      faixa.hidden = false;
      document.getElementById("limpa-autor").onclick = () => { escolher(null); pintarLista(); };
      const tm = document.getElementById("troca-marca");
      if (tm) {
        const rotular = () => { tm.textContent = modoCara ? "ver como bolha" : "ver a cara"; };
        rotular();
        tm.onclick = () => { modoCara = !modoCara; rotular(); recalcular(); };
      }
    }
    document.getElementById("tipo").closest(".cel").classList.toggle("inerte", !!nome);
    abrirPainel(false);
    refluir(); esconder();
    if (munSel) pintarMunicipio(); else enquadrar(nome ? emDesenho : null);
  }

  abre.onclick = () => abrirPainel(abre.getAttribute("aria-expanded") !== "true");
  fundo.onclick = () => abrirPainel(false);
  busca.oninput = pintarLista;
  lista.onclick = (ev) => { const li = ev.target.closest("li[data-autor]"); if (li) escolher(li.dataset.autor); };
  addEventListener("keydown", (ev) => {
    if (ev.key !== "Escape") return;
    if (!painel.hidden) abrirPainel(false);
    else if (munSel) fecharMunicipio();
    else esconder(true);
  }, { signal });

  // ---- Busca de cidade ----------------------------------------------------------------------
  // Digitar o nome e escolher abre a cidade como o clique na bolha (o painel com as emendas dela),
  // já com o autor/tipo do alto aplicado. Vale para qualquer município com emenda, mesmo que não
  // tenha nada no filtro de agora: aí o painel diz isso.
  const semAcento = (s) => s.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
  // O nome é o do IBGE; onde a página da cidade usa outro (d.a: "Açu", no IBGE "Assú"), a busca acha pelos dois.
  for (const d of lugares) d.chaves = [d.n, d.a].filter(Boolean).map(semAcento);
  const casa = (d, t) => d.chaves.some((c) => c.includes(t)), comeca = (d, t) => d.chaves.some((c) => c.startsWith(t));
  const SIGLAS = new Set(lugares.map((d) => d.u.toLowerCase()));
  const buscaCidade = document.getElementById("busca-cidade"), listaCidade = document.getElementById("lista-cidade");
  let achadas = [], iAchada = 0;
  function acharCidades(texto) {
    const termo = semAcento(texto.trim());
    // "sao paulo sp" ou "são paulo, sp": a sigla no fim filtra o estado
    const m = termo.match(/^(.*?)[\s,/-]+([a-z]{2})$/);
    const [nome, uf] = m && SIGLAS.has(m[2]) ? [m[1], m[2]] : [termo, null];
    const total = (d) => valorSemFiltro(d);
    return lugares
      .filter((d) => casa(d, nome) && (!uf || d.u.toLowerCase() === uf))
      // quem começa com o termo vem antes; entre iguais, a cidade que mais recebeu
      .sort((a, b) => (comeca(b, nome) - comeca(a, nome)) || (total(b) - total(a)))
      .slice(0, 12);
  }
  function pintarCidades() {
    if (!buscaCidade.value.trim()) { fecharCidades(); return; }
    achadas = acharCidades(buscaCidade.value);
    iAchada = 0;
    listaCidade.innerHTML = achadas.length
      ? achadas.map((d, i) => {
          const v = valorDe(d);
          return `<li role="option" id="cid-${d.ibge}" data-ibge="${d.ibge}" aria-selected="${i === iAchada}">
            <b>${escapar(d.n)}</b><small>${escapar(d.u)}</small><i>${v > 0 ? brl(v) : "—"}</i></li>`;
        }).join("")
      : `<li class="nada">Nenhuma cidade com esse nome.</li>`;
    listaCidade.hidden = false;
    buscaCidade.setAttribute("aria-expanded", "true");
    marcarAchada();
  }
  function marcarAchada() {
    for (const li of listaCidade.querySelectorAll("li[data-ibge]")) li.ariaSelected = String(li.dataset.ibge === achadas[iAchada]?.ibge);
    const atual = achadas[iAchada];
    if (atual) { buscaCidade.setAttribute("aria-activedescendant", `cid-${atual.ibge}`); document.getElementById(`cid-${atual.ibge}`)?.scrollIntoView({ block: "nearest" }); }
  }
  function fecharCidades() {
    listaCidade.hidden = true; achadas = [];
    buscaCidade.setAttribute("aria-expanded", "false"); buscaCidade.removeAttribute("aria-activedescendant");
  }
  function irParaCidade(d) {
    if (!d) return;
    fecharCidades(); buscaCidade.value = ""; buscaCidade.blur();
    abrirMunicipio(d);
  }
  buscaCidade.oninput = pintarCidades;
  buscaCidade.onfocus = () => { if (buscaCidade.value.trim()) pintarCidades(); };
  buscaCidade.onkeydown = (ev) => {
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
      if (!achadas.length) return;
      ev.preventDefault();
      iAchada = (iAchada + (ev.key === "ArrowDown" ? 1 : -1) + achadas.length) % achadas.length;
      marcarAchada();
    } else if (ev.key === "Enter") {
      ev.preventDefault(); irParaCidade(achadas[iAchada]);
    } else if (ev.key === "Escape") {
      ev.stopPropagation(); fecharCidades(); buscaCidade.value = "";
    }
  };
  // pointerdown, não click: o blur do campo viria antes e fecharia a lista
  listaCidade.onpointerdown = (ev) => {
    const li = ev.target.closest("li[data-ibge]"); if (!li) return;
    ev.preventDefault(); irParaCidade(lugarPor.get(li.dataset.ibge));
  };
  buscaCidade.onblur = () => setTimeout(fecharCidades, 120);

  // ---- A tela do celular --------------------------------------------------------------------------
  const cel = mapaEmendasCelular({
    signal, estadual: ESTADUAL ? { estados: estadosAgora, soIndicado, aviso: avisoDoPago, anosDe, resumo: resumoDoBrasil } : null, troca: () => document.getElementById("de-quem")?.outerHTML.replace(' id="de-quem"', "") ?? "",
    ANOS, DF, NOME_UF, uf, mun, lugares, lugarPor, caras, escapar, brl, porExtenso, curto, semAcento, cara, legenda2,
    noCelular, valorDe, rostos, acharCidades, casa, abrirMunicipio, carregarAutores,
    temRosto: () => !autorSel && caraCabe(),
    fecharMunicipio: () => { if (munSel) { antesDaCidade = null; fecharMunicipio(); } },
    estado: () => ({ iAno, autor: autorSel, tipo: filtroTipo, semDF }),
    alternarBrasilia: () => verDf.click(),
    aplicar,
  });
  async function aplicar({ autor, ano, tipo }) {
    if (autor) await carregarAutores();
    for (const [lista, v] of [[anoLista, ano], [tipoLista, tipo]]) if (lista.value !== String(v)) { lista.value = String(v); lista.dispatchEvent(new Event("change")); }
    if (autor !== autorSel) escolher(autor);
    cel.pintar();
  }
  /** O link da página de um político traz ele escolhido: ?autor= com o nome nos dados ou "uf/slug" da página dele, e ?ano=. */
  async function autorDoEndereco(voltou) {
    const q = new URLSearchParams(location.search), pedido = q.get("autor");
    if (!pedido || de.trocou) return;
    await carregarAutores();
    const achado = [pedido, `${pedido} (${location.hash.slice(1).toUpperCase()})`].find((n) => porAutor.autores[n])
      ?? Object.keys(caras).find((n) => caras[n].pagina === `/politicos/${pedido}` && porAutor.autores[n]);
    if (signal.aborted || !achado) return;
    const i = ANOS.indexOf(Number(q.get("ano")));
    await aplicar({ autor: achado, ano: voltou ? iAno : i >= 0 ? i : ANOS.length, tipo: "" });
    history.replaceState(history.state, "", `?${q}${location.hash}`);   // escolher() tira o pedido do endereço; este veio dele
  }

  ondeEstou = () => ({ cidade: munSel?.ibge, antes: antesDaCidade, vista: noCelular() ? null : d3.zoomTransform(svg.node()) });
  dimensionar();
  if (de.vista && !noCelular()) svg.call(zoom.transform, de.vista);   // trocou de modo: continua olhando o mesmo lugar
  // Os rostos das cidades (430 KB) só aparecem de perto: chegam depois da primeira tela.
  d3.json(`${BASE}/rostos-mun.json`).then((r) => { if (signal.aborted) return; rostosMun = r; if (noCelular()) { if (!munSel) cel.pintar(); } else desenharMarcas(); }).catch(() => {});

  // Da ficha de uma emenda, "voltar" reabre a cidade como estava: o ano, a aba, os políticos abertos e a rolagem.
  // Só na volta (back_forward): quem abre o mapa de novo começa pelo Brasil.
  const GUARDADO = ESTADUAL ? "mapa-emendas:cidade-estadual" : "mapa-emendas:cidade";
  addEventListener("pagehide", () => {
    try {
      if (!munSel && !noCelular()) return sessionStorage.removeItem(GUARDADO);
      sessionStorage.setItem(GUARDADO, JSON.stringify({ ...(noCelular() ? { hash: location.hash, tela: cel.guardar() } : {}), ibge: munSel?.ibge, ano: iAno, modo: munModo, autores: [...abertosAutor], cnpjs: [...abertos], topo: elMun.corpo.scrollTop }));
    } catch { /* sem armazenamento, a volta começa pelo Brasil */ }
  }, { signal });
  (async () => {
    const voltou = !de.vista && !de.trocou && performance.getEntriesByType("navigation")[0]?.type === "back_forward";
    let g = null; try { g = voltou ? JSON.parse(sessionStorage.getItem(GUARDADO)) : null; } catch { /* começa do zero */ }
    if (noCelular() && g?.hash !== location.hash) g = null;
    // O endereço pode trazer uma cidade (#2307304): o link que alguém mandou pelo celular abre nela também no computador.
    const d = lugarPor.get(de.trocou && !noCelular() ? de.cidade : g?.ibge ?? location.hash.slice(1));
    if (g?.tela) cel.retomar(g.tela);
    if (g && g.ano !== iAno && anoLista.querySelector(`option[value="${g.ano}"]`)) { anoLista.value = String(g.ano); anoLista.dispatchEvent(new Event("change")); }
    if (g) munModo = g.modo;
    await autorDoEndereco(!!g).catch(() => {});   // sem a lista de nomes, abre o mapa de todos
    if (noCelular()) { await cel.abrir(); if (g?.tela && !d) scrollTo(0, g.tela.y); }
    else if (d) { const p = abrirMunicipio(d); if (de.antes) antesDaCidade = de.antes; await p; }
    if (!g || !d || munSel !== d) return;
    g.autores.forEach((a) => abertosAutor.add(a)); g.cnpjs.forEach((c) => abertos.add(c));
    pintarMunicipio();
    if (g.tela) scrollTo(0, g.tela.y); else elMun.corpo.scrollTop = g.topo;
  })();
}

// ---- Congresso | Deputados estaduais ----------------------------------------------------------------------
const marcacao = raiz.innerHTML, temEstaduais = !!raiz.dataset.baseEstadual;
/** Quem troca ou tira o político não quer que ele volte ao recarregar a página. */
function semAutorNoEndereco() {
  const u = new URL(location.href);
  if (!u.searchParams.has("autor")) return;
  u.searchParams.delete("autor"); u.searchParams.delete("ano");
  history.replaceState(history.state, "", u);
}
const peloEndereco = () => temEstaduais && new URLSearchParams(location.search).get("de") === "estaduais";
let desligar = null, agora = null;
function abrir(estadual, de = {}) {
  if (desligar) { desligar.abort(); raiz.innerHTML = marcacao; }
  desligar = new AbortController();
  agora = estadual;
  raiz.classList.toggle("estadual", estadual);
  const troca = document.getElementById("de-quem");
  if (!temEstaduais) troca?.remove();
  else for (const b of troca.querySelectorAll("button")) b.setAttribute("aria-pressed", String((b.dataset.de === "estaduais") === estadual));
  if (estadual) {   // os textos que mudam: os tipos (só o Pix se separa), a ajuda com as fontes e os nomes dos campos
    document.getElementById("tipo").innerHTML = `<button type="button" data-t="" aria-pressed="true">todos</button><button type="button" data-t="Pix">Pix</button>`;
    document.getElementById("ajuda-caixa").innerHTML = document.getElementById("ajuda-estadual").innerHTML;
    document.getElementById("autor-rotulo").textContent = "todos os deputados";
    document.getElementById("busca-autor").placeholder = "Deputado, bloco ou bancada…";
    document.getElementById("fc-quem").textContent = "Deputado, bloco ou bancada";
    document.getElementById("mapa").setAttribute("aria-label", "Emendas dos deputados estaduais por estado e, de perto, por cidade");
  }
  if (de.trocou) document.querySelector(`.mapa-emendas button[data-de="${estadual ? "estaduais" : "congresso"}"]`)?.focus({ preventScroll: true });
  return montar(estadual, desligar.signal, trocarPara, de);
}
function trocarPara(estadual, de) {
  const u = new URL(location.href);
  if (estadual) u.searchParams.set("de", "estaduais"); else u.searchParams.delete("de");
  u.searchParams.delete("autor"); u.searchParams.delete("ano");
  history.replaceState(history.state, "", u);
  abrir(estadual, { ...de, trocou: true });
}
// O "voltar" do navegador pode cair numa tela do outro modo.
addEventListener("popstate", () => { if (peloEndereco() !== agora) abrir(peloEndereco()); });
abrir(peloEndereco());
})();
