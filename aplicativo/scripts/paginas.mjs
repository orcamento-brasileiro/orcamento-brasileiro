// As páginas do governo federal no site (/divida, /juros, /defesa…) em dados, para o aplicativo desenhar do jeito dele (src/perguntas.js). Cada pergunta da
// página vira uma: a frase que responde, a figura, a explicação e o que fica em "De onde vem este número". Os números são os da página, montada aqui.
//
// Nada some calado: uma figura que este arquivo não conhece vai para `estranhos`, e scripts/federal.mjs para quando acha uma.
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { atr, classes, colar, cru, largura, leitorDoTexto, limpo, tags, tem, texto, todos, um } from "./converter.mjs";

const { parseFragment } = createRequire(fileURLToPath(new URL("../../site/package.json", import.meta.url)))("parse5");
const semAcento = (t) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
/** "2014", "set. 2026", "maio 2025", "nov/2026", "mar/24", "hoje", "+1 ano", "2026 (projeção)": uma linha do tempo vira colunas. */
const MES = "(?:jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)[a-zç]*", TEMPO = new RegExp(`^(?:(?:${MES}(?:[./]\\s?|\\s(?:de\\s)?))?(?:19|20)\\d\\d|${MES}/\\d\\d|hoje|\\+\\d+ anos?|ano \\d)(?: \\((?:projeção|extra)\\))?$`, "i");
/** As frases que mandam tocar num botão da página. */
const MANDA_TOCAR = /(?:^|(?<=[.!?]\s))(?:Escolha outr|Os botões|Passe o mouse|Mexa n)[^.]*\.\s*/g;
const maiuscula = (x) => x.charAt(0).toUpperCase() + x.slice(1), minuscula = (x) => x.charAt(0).toLowerCase() + x.slice(1);

/**
 * As perguntas de várias páginas, com as ligações entre elas.
 * `paginas`: [{ pre: "divida", caminho: "/divida/", html }]; o endereço de cada pergunta no aplicativo é `pre` e a âncora dela no site.
 * `rotas`: { "/emendas": "#/cap/emendas" }, as telas que não vêm de uma página daqui.
 * `figuras`: { "juros-acompanha": [peças] }, o lugar de um gráfico que só se lê na tela grande.
 * `trocas`: [[id, trecho, no lugar]], os trechos que falam do desenho da página ("Passe o mouse…"). O que não é mais encontrado vai para `estranhos`.
 * `ajustes`: { id: (pergunta, dicas) => … }, o que só uma pergunta precisa: um título que no site está no desenho, um aviso que tem de ficar à vista. `dicas` são
 * os textos que no site aparecem quando se para em cima de cada barra.
 */
export function lerPaginas(paginas, { rotas = {}, figuras = {}, trocas = [], ajustes = {} } = {}) {
  const estranhos = [], semCor = [], fora = [], glossario = {}, perguntas = {}, dicas = {}, ancoras = new Map();
  let aqui = "", daVez = "";
  const estranho = (n, porque) => estranhos.push(`${aqui}: ${porque} <${n.tagName}${classes(n).length ? ` class="${classes(n).join(" ")}"` : ""}> ${limpo(cru(n)).slice(0, 80)}`);

  // Primeiro, o endereço de cada pergunta: uma página aponta para a outra. A âncora de um grupo abre a primeira pergunta dele.
  const lidas = paginas.map(({ pre, caminho, html }) => {
    const raiz = parseFragment(html), base = caminho.replace(/\/$/, ""), secoes = [];
    const andar = (n, grupo) => tags(n).forEach((x) => {
      const ancora = atr(x, "id"), g = tem(x, "grupo") ? { ancora } : grupo;
      if (x.tagName === "section" && tem(x, "q")) {
        const p = texto(um(x, "span.q-p")), id = `${pre}-${ancora ?? semAcento(p)}`;
        for (const a of [ancora, g?.ancora, ...todos(x, "").flatMap(function dentro(k) { return [atr(k, "id"), ...tags(k).flatMap(dentro)]; })]) if (a && !ancoras.has(`${base}#${a}`)) ancoras.set(`${base}#${a}`, `#/p/${id}`);
        secoes.push({ id, p, no: `${caminho}#${ancora ?? g?.ancora ?? ""}`, secao: x });
      } else andar(x, g);
    });
    andar(raiz, null);
    for (const s of todos(raiz, "section.fecho")) if (atr(s, "id")) ancoras.set(`${base}#${atr(s, "id")}`, `#/p/${pre}-fecho`);
    ancoras.set(base, `#/cap/${pre}`);
    return { pre, caminho, base, raiz, secoes };
  });

  for (const { base, secoes } of lidas) {
    const rota = (h) => { const e = h.startsWith("#") ? `${base}${h}` : h.replace(/^https?:\/\/(?:www\.)?orcamento\.com\.br/, "").replace(/\/(?=#|$)/, ""); return ancoras.get(e) ?? rotas[e] ?? rotas[e.split("#")[0]] ?? null; };
    const rico = leitorDoTexto({ rota, fora, glossario, estranho }), p = (n, t = "p") => ({ t, x: rico(n) });

    // ---- As figuras ----
    /** A legenda de um grupo: [classe, texto]. */
    const legendaDe = (n) => todos(n, "ul.leg").flatMap((ul) => tags(ul)).map((li) => [classes(tags(li).find((x) => x.tagName === "i") ?? li).map((c) => c.replace(/^l-/, "")).at(0) ?? "", texto(li)]);
    /** Os valores de uma linha: o principal e os outros. */
    const valores = (v) => { const t = tags(v).filter((x) => ["strong", "span", "b", "small"].includes(x.tagName)); return (t.length > 1 || (t.length && limpo(cru(v)) === limpo(cru(t[0]))) ? t.map(texto) : texto(v).split(" · ")).filter(Boolean); };
    const barra = (li) => { const t = todos(li, "span.tr")[0], bs = t ? todos(t, "span.b") : []; return bs.map(largura); };
    /** No site, uma barra pode ter duas cores ou vir com outra embaixo. Aqui há uma só, e ela tem de ter o tamanho do número escrito: fica o pedaço que bate
     *  com ele; senão, o outro número da linha passa para a frente; senão, a barra sai do próprio número. */
    function acertarBarras(l) {
      if (l.length < 2 || l.some((i) => i.p === null || !/\d/.test(i.v))) return l;
      const em100 = (ns) => { const maior = Math.max(...ns); return ns.map((n) => (maior ? (100 * n) / maior : 0)); }, bate = (ps, ns) => { const a = em100(ps), b = em100(ns); return a.every((x, i) => Math.abs(x - b[i]) < 3.5); };
      const v = l.map((i) => quanto(i.v)), pedacos = [l.map((i) => i.p), ...l[0].ps.map((_, k) => l.map((i) => i.ps[k] ?? 0)), l.map((i) => i.ps.reduce((s, x) => s + (x ?? 0), 0))];
      const serve = pedacos.find((ps) => bate(ps, v));
      if (serve) return l.map((i, k) => ({ ...i, p: serve[k] }));
      if (l.every((i) => i.bi) && bate(pedacos[0], l.map((i) => quanto(i.bi)))) return l.map((i) => ({ ...i, v: i.bi, bi: i.v, virou: 1 }));
      return l.map((i, k) => ({ ...i, p: Math.round(10 * em100(v)[k]) / 10 }));
    }
    /** O nome da linha sem a explicação pequena dele: <span>Consumo<small>o que se compra</small></span>. */
    const semMiudo = (n) => ({ ...n, childNodes: (n.childNodes ?? []).filter((x) => x.tagName !== "small").map((x) => (x.tagName ? semMiudo(x) : x)) });
    /** O que é a cor de uma barra, pela legenda. Com duas cores na mesma barra, o número de cada uma vem da fonte (`ajustes`): a largura dela é arredondada. */
    function cores(i, leg) {
      if (!i.seg || leg.length !== i.seg.length || i.resto.length) return "";
      const quais = leg.filter((_, k) => i.seg[k] > 0);
      if (quais.length > 1) semCor.push([daVez, aqui, i.nome]);
      return quais.length === 1 ? minuscula(quais[0][1].replace(/:.*$/, "")) : "";
    }
    /** Linhas com nome, barra e valor: anos viram colunas; o resto, uma lista. `cab`: o que é cada número. */
    function linhas(lis, leg, cab = []) {
      const l = acertarBarras(lis.filter((li) => !tem(li, "pausa")).map((li) => {
        const nome = um(li, "span.ro") ?? um(li, "a.ro") ?? um(li, "span.no") ?? tags(li)[0], va = ["span.va", "span.ce", "strong.num", "span.num", "strong"].map((k) => todos(li, k).filter((x) => x !== nome && !tem(x, "ro") && !tem(x, "no"))[0]).find(Boolean), bi = um(li, "span.bi");
        const bs = todos(li, "span.tr")[0] ? todos(todos(li, "span.tr")[0], "span.b") : [], ps = bs.map(largura), dup = todos(li, "span.dup").length > 0, duas = todos(li, "span.seg").length > 0 || todos(li, "span.duas").length > 0, ditos = va ? valores(va) : [""];
        // Duas contas no mesmo ano: a que está em negrito é a da resposta, e vem na frente.
        const forte = dup ? Math.max(0, tags(va).findIndex((x) => x.tagName === "strong")) : 0, naFrente = (xs) => (dup ? [xs[forte], ...xs.filter((_, k) => k !== forte)] : xs), [v, ...resto] = naFrente(ditos), larguras = naFrente(ps);
        return { nome: anoDe(semMiudo(nome)) + (bs.length === 1 && tem(bs[0], "pj") ? " (projeção)" : ""), v, resto, forte, ps: larguras.map((x) => x ?? 0), bi: bi && texto(bi), p: ps.length ? (duas && !dup ? ps.reduce((s, x) => s + (x ?? 0), 0) : larguras[0]) : null, dup, at: tem(li, "at"), seg: duas ? ps : null, abaixo: bs.length === 1 && tem(bs[0], "vm"), sub: todos(nome, "small").map(texto).join(" ") };
      }));
      const notas = lis.filter((li) => tem(li, "pausa")).map((li) => p(li, "nota")), tempo = l.length > 2 && l.every((i) => TEMPO.test(i.nome));
      // Duas contas no mesmo ano ("dívida federal" e "dívida bruta"): o nome vem da legenda.
      const daLegenda = leg.map(([, x]) => x), nomes = l.some((i) => i.dup) ? [daLegenda[l[0].forte], ...daLegenda.filter((_, k) => k !== l[0].forte)] : [], [c1, c2] = l.some((i) => i.virou) ? [cab[1], ""] : cab;
      // Sobra para cima e falta para baixo: no site são duas cores. "+1,4%" vira "sobrou 1,4%".
      const desce = tempo && l.some((i) => i.abaixo) && !l.every((i) => i.abaixo), [acima, abaixo] = desce && leg.length === 2 ? [leg.find(([c]) => c !== "vm")?.[1], leg.find(([c]) => c === "vm")?.[1]] : [];
      if (desce && !(acima && abaixo)) estranhos.push(`${aqui}: anos para cima e para baixo sem legenda`);
      if (desce && acima && abaixo && l.every((i) => /^[+−-]/.test(i.v)) && !/zero/.test(abaixo)) for (const i of l) i.v = `${minuscula(i.abaixo ? abaixo : acima)} ${i.v.slice(1)}`;
      const escrito = (i) => (nomes.length > 1 && i.resto.length ? `${i.v} · ${i.resto.map((t, k) => `${nomes[k + 1] ?? ""}: ${t}`).join(" · ")}` : [i.v, i.sub, ...i.resto, cores(i, leg), i.bi && (c1 ? `${i.bi} ${minuscula(c1)}` : i.bi)].filter(Boolean).join(" · "));
      const marcadas = l.filter((i) => i.at);
      if (tempo) return [...(nomes.length > 1 ? [{ t: "rotulo", x: nomes[0] }] : c2 ? [{ t: "rotulo", x: c2 }] : []), { t: "anos", ...(marcadas.length === 1 && marcadas[0] !== l.at(-1) ? { at: marcadas[0].nome } : {}), l: l.map((i) => [i.nome, escrito(i), "", (desce && i.abaixo ? -1 : 1) * Math.round(10 * (i.p ?? 0)) / 10]) }, ...(desce && acima && abaixo && !/zero/.test(abaixo) ? [{ t: "nota", x: `Acima da linha, ${minuscula(acima)}. Abaixo dela, ${minuscula(abaixo)}.` }] : []), ...notas];
      return [...(c2 ? [{ t: "rotulo", x: c2 }] : []), { t: "lista", l: l.map((i) => { const s = [i.sub, ...i.resto, cores(i, leg), i.bi && (c1 ? `${c1}: ${i.bi}` : i.bi)].filter(Boolean).join(" · "); return { n: i.nome, v: i.v, ...(i.p === null ? {} : { p: Math.round(10 * i.p) / 10 }), ...(s ? { s } : {}), ...(i.at && marcadas.length < l.length / 2 ? { aqui: 1 } : {}) }; }) }, ...notas];
    }
    /** <strong>2027</strong>projeto: o ano e, entre parênteses, o que ele é. */
    const anoDe = (n) => texto(n).replace(/^(\d{4})(?=[a-zà-ú])(.+)$/, "$1 ($2)");
    /** Quanto vale "R$ 1,98 tri": na mesma figura há trilhões e bilhões. */
    const quanto = (v) => Number(v.replace(/[^\d,]/g, "").replace(",", ".")) * ({ tri: 1e12, bi: 1e9, mi: 1e6, mil: 1e3 }[/\d\s(tri|bi|mil(?!h)|mi)/.exec(v)?.[1]] ?? 1);
    /** As partes de cada R$ 100 (ou de cem), escritas na legenda: "Já vem decidido por lei: R$ 91,40". */
    function partes(textos, nome) {
      const l = textos.map((t) => /^(.*?)(?::|\s)\s*((?:R\$\s)?[\d.,]+(?:\s(?:tri|bi|mi|mil|trilhões|trilhão|bilhões|bilhão|milhões))?%?)$/.exec(t)).filter(Boolean).map(([, n, v]) => ({ n: n.replace(/:$/, ""), v, k: quanto(v) }));
      const soma = l.reduce((s, x) => s + x.k, 0);
      return l.length === textos.length && l.length > 1 ? [{ t: "partes", ...(nome ? { nome } : {}), l: l.map(({ n, v, k }) => ({ n, v, p: Math.round((1000 * k) / soma) / 10 })) }] : null;
    }
    function tabela(t) {
      const cab = todos(t, "th").filter((x) => !todos(t, "tbody")[0] || !todos(todos(t, "tbody")[0], "th").includes(x)).map(texto), l = todos(t, "tbody")[0] ? tags(todos(t, "tbody")[0]).map((tr) => tags(tr).map((x) => rico(x))) : [];
      if (!l.length) { estranho(t, "tabela vazia"); return []; }
      if (l.every((r) => r.length === 2)) return [...(cab[1] ? [{ t: "rotulo", x: cab[1] }] : []), { t: "lista", l: l.map(([n, v]) => ({ n, v })) }];
      return [{ t: "tabela", c: cab, l }];
    }
    const exemplo = (n) => { const [q, ...resto] = tags(n); return [texto(q), resto.map((x) => (tem(x, "gde") ? `<b>${texto(x)}</b>` : rico(x))).join(" ")]; };
    /** Duas pontas de uma linha: o nome e o número. */
    const pares = (ns) => ns.map((x) => ({ n: texto(tags(x)[0]), v: texto(tags(x).at(-1)) }));
    const quadrados = (q) => todos(q, "span").reduce((l, s) => { const c = classes(s).find((k) => !["num"].includes(k)) ?? ""; if (l.at(-1)?.[0] === c) l.at(-1)[1] += 1; else l.push([c, 1]); return l; }, []);
    /** Uma peça de desenho, e o que a acompanha. `leg`: a legenda do grupo em que ela está. */
    function peca(n, leg, irmaos) {
      const t = n.tagName;
      if (["script", "style", "svg", "template"].includes(t) || atr(n, "hidden") !== undefined) return [];
      if (t === "h3" || t === "h4") return [{ t: "h", x: texto(n) }];
      if (t === "p") return [p(n, tem(n, "fig-n") || tem(n, "menor") || tem(n, "falta") ? "nota" : "p")].filter((b) => b.x);
      if (tem(n, "fig-t")) return [{ t: "h", x: texto(n) }];
      if (tem(n, "leg") || tem(n, "pt-c") || tem(n, "eixo")) return [];   // já lidos por quem os usa
      if (tem(n, "tbx")) return tabela(um(n, "table.tb"));
      if (tem(n, "passos")) return [{ t: "passos", l: tags(n).map((de) => { let li = de; while (tags(li).length === 1 && tags(tags(li)[0]).length && texto(tags(li)[0]) === texto(li)) li = tags(li)[0]; const [q, ...r] = tags(li); return q ? [texto(q), r.length ? r.map((x) => rico(x)).join(" ") : colar(limpo(cru(li)).slice(limpo(cru(q)).length).trim())] : ["", rico(li)]; }) }];
      if (tem(n, "linha")) return [{ t: "destaques", l: tags(n).map((li) => { const [q, ...r] = tags(li); return [texto(q), r.map((x) => rico(x)).join(" ") || colar(limpo(cru(li)).slice(limpo(cru(q)).length).trim())]; }) }];
      if (tem(n, "ln") || tem(n, "pt")) { const c = irmaos.find((x) => tem(x, "pt-c")); const nome = atr(n, "aria-label"); return [...(nome ? [{ t: "h", x: nome, leve: 1 }] : []), ...linhas(tags(n), leg, c ? tags(c).map(texto).filter(Boolean) : [])]; }
      if (tem(n, "comp")) return [{ t: "lista", l: todos(n, "div.it").map((it) => { const k = tags(it); return { n: texto(k[0]), v: texto(k.at(-1)), p: barra(it).reduce((s, x) => s + (x ?? 0), 0) }; }) }];
      if (tem(n, "par")) return [{ t: "numeros", l: pares([n]) }];
      if (tem(n, "q100")) return partes(leg.map(([, x]) => x)) ?? (irmaos.some((x) => tem(x, "par") || tem(x, "pt")) ? [] : (estranho(n, "cem quadrados sem legenda"), []));   // as linhas logo abaixo dizem o mesmo
      if (tem(n, "pilha")) return [];
      if (tem(n, "fatias")) { const l = tags(n).map((li) => { const nm = um(li, "span.nm"), q = tags(nm)[0]; return { n: q ? texto(q) : texto(nm), v: texto(um(li, "span.num")), ...(q ? { s: colar(limpo(cru(nm)).slice(limpo(cru(q)).length).trim()) } : {}) }; }), k = l.map((i) => quanto(i.v)), s = k.reduce((a, b) => a + b, 0); return [{ t: "partes", l: l.map((i, j) => ({ ...i, p: Math.round((1000 * k[j]) / s) / 10 })) }]; }
      if (tem(n, "exemplo")) { const ps = tags(n).filter((x) => tem(x, "par")); return ps.length ? [{ t: "h", x: texto(tags(n)[0]) }, { t: "lista", l: pares(ps) }, ...tags(n).slice(1).filter((x) => !ps.includes(x)).map((x) => p(x, "nota"))] : [{ t: "destaques", l: [exemplo(n)] }]; }
      if (tem(n, "etapa")) {
        const q = todos(n, "div.qds")[0], conta = todos(n, "div.comp")[0], usados = new Set(q ? quadrados(q).map(([c]) => c) : []);
        for (const x of tags(n)) if (!["pt", "pd", "qds", "comp"].some((c) => tem(x, c))) estranho(x, "dentro da etapa");
        return [{ t: "etapas", l: [{ n: texto(um(n, "span.pt")), x: [...(conta ? pares(todos(conta, "div.it")).map((i) => `${i.n}: ${i.v}.`) : []), um(n, "span.pd") ? rico(um(n, "span.pd")) : ""].filter(Boolean).join(" "), ...(q ? { q: quadrados(q) } : {}) }], leg: leg.filter(([c]) => usados.has(c)) }];
      }
      if (tem(n, "troca")) return [{ t: "passos", l: tags(n).filter((x) => x.tagName !== "svg").map((x) => { if (!tem(x, "passo")) return [texto(tags(x)[0]), tags(x).slice(1).map(texto).join(". ")]; const k = tags(x); return [texto(k[0]), `${k.slice(1, -1).flatMap((y) => (tags(y).length > 1 ? tags(y).map(texto) : [texto(y)])).join(" e ")}: ${texto(k.at(-1))}`]; }) }];
      if (tem(n, "anos")) return [{ t: "anos", l: todos(n, "div.ano").map((a) => { const r = um(a, "span.r"), k = tags(r), nome = k.length ? colar(limpo((r.childNodes ?? []).filter((x) => !x.tagName).map(cru).join(" ")) || texto(k[0])) : texto(r), v = todos(a, "span.v").map(texto).join(" "), extra = k.map(texto).filter((x) => x !== nome); return [nome, [v, ...extra].join(" · "), "", tags(um(a, "div.col")).reduce((s, x) => s + Number(/height:\s*([\d.]+)/.exec(atr(x, "style") ?? "")?.[1] ?? 0), 0)]; }) }];
      if (tem(n, "rg") && t === "ul") return [{ t: "tabela", c: ["Ano", "Previsto", "Veio"], l: tags(n).map((li) => { const m = /^previst[oa] (.*) · veio (.*)$/.exec(texto(um(li, "span.va"))); if (!m) estranho(li, "previsto e veio"); return [texto(um(li, "span.ro")), ...(m ? m.slice(1) : ["", ""])]; }) }];
      if (tem(n, "regua")) {
        const posicao = (x) => Number(/left:\s*(?:calc\()?([\d.]+)/.exec(atr(x, "style") ?? "")?.[1]), larga = (x) => Number(/width:\s*(?:calc\()?([\d.]+)/.exec(atr(x, "style") ?? "")?.[1]), rs = todos(n, "div.rg");
        return [{ t: "lista", l: rs.map((r) => {
          const ro = um(r, "span.ro"), k = tags(ro), cap = um(r, "span.cap"), miudo = k.find((x) => x.tagName === "small"), forte = k.find((x) => x.tagName === "strong"), solto = colar(limpo((ro.childNodes ?? []).filter((x) => !x.tagName).map(cru).join(" "))), fx = todos(r, "span.fx")[0], ponto = todos(r, "span.ponto")[0];
          if (cap) return { n: anoDe(ro), v: "", s: texto(cap) };
          const [nome, v] = forte && solto ? [solto, texto(forte)] : miudo ?? k[1] ? [texto(miudo ?? k[1]), colar(limpo(cru(ro)).replace(limpo(cru(miudo ?? k[1])), "").trim())] : [texto(ro), ""];
          const de = fx && posicao(fx), ate = fx && de + larga(fx), onde = ponto && posicao(ponto);
          return { n: nome, v, ...(fx && ponto ? { s: onde > ate ? "acima da faixa" : onde < de ? "abaixo da faixa" : "dentro da faixa" } : {}) };
        }) }, ...leg.filter(([, x]) => /\d/.test(x)).map(([, x]) => ({ t: "nota", x: `${x}.` }))];
      }
      if (tem(n, "bal")) { const do_ = (q) => leg.map(([, x]) => (/^(Tem|Deve): /.test(x) ? x : `Deve: ${x}`)).filter((x) => x.startsWith(`${q}: `)).map((x) => x.slice(q.length + 2).replace(/^./, (c) => c.toUpperCase())), h = todos(n, "h4").map(texto); return h.flatMap((x, i) => [{ t: "h", x }, ...(partes(do_(i ? "Deve" : "Tem").map((y) => y.replace(/(R\$)/, " $1")), x) ?? (estranho(n, "o que tem e o que deve"), []))]); }
      // "E se a Selic fosse outra?": no site, um botão para cada resposta. Aqui, todas: a frase de cada uma até a última vírgula ("Com a Selic em 15%") é o nome da linha.
      if (tem(n, "opc")) {
        const ditas = irmaos.filter((x) => tem(x, "painel")).map((q) => { const k = tags(q), g = um(q, "strong.gde") ?? um(q, "strong"), frase = k[0] === g ? "" : texto(k[0]), [, antes, fim] = /^(.*), ([^,]+)$/.exec(frase) ?? [0, frase, ""]; return { frase, antes, fim, v: g ? texto(g) : "", s: k.filter((x) => x !== g && x !== k[0]).map((x) => rico(x).replace(MANDA_TOCAR, "").trim()).filter(Boolean).join(" ") }; });
        const fins = ditas.map((d) => d.fim), comum = fins.find((f) => f && fins.filter((x) => x === f).length > 1);
        if (ditas.length !== tags(n).length || !comum) { estranho(n, "opções sem uma frase para cada uma"); return []; }
        return [{ t: "lista", l: ditas.map((d) => ({ n: d.fim === comum ? d.antes : d.frase, v: d.v, ...(d.s ? { s: d.s } : {}) })) }];
      }
      if (tem(n, "painel")) return [];
      if (tem(n, "d-opcoes") || tem(n, "d-quadro") || tem(n, "d-como")) return [];   // a nuvem de países: a frase embaixo dela diz o que ela mostra
      if (tem(n, "graf")) { if (!figuras[daVez]) estranho(n, "gráfico sem figura"); return figuras[daVez] ?? []; }
      if (tem(n, "sim")) return [...todos(n, "div.res").flatMap((r) => [{ t: "numeros", l: [{ n: texto(tags(r)[0]), v: texto(um(r, "strong.gde")) }] }, ...todos(r, "p").map((x) => p(x))]), ...todos(n, "ol.ln").flatMap((x) => linhas(tags(x), leg))];
      if (tem(n, "gde")) return [{ t: "numeros", l: [{ n: "", v: texto(n) }] }];
      if (["div", "section", "ul", "ol"].includes(t) && ["fig", "duas", "tres", "lado", "cols", "d-quadro", "gr"].some((c) => tem(n, c))) return grupo(n, leg);
      estranho(n, "não conheço");
      return [];
    }
    /** As peças de dentro de uma caixa. As iguais, uma depois da outra, juntam-se numa só. */
    function grupo(n, deFora = []) {
      const k = tags(n), leg = k.some((x) => tem(x, "leg")) ? legendaDe({ childNodes: k.filter((x) => tem(x, "leg")) }) : todos(n, "ul.leg").length ? [] : deFora;
      return k.flatMap((x) => peca(x, leg.length ? leg : deFora, k)).reduce((l, b) => {
        const a = l.at(-1);
        if (b.leve) { if (!a || !["h", "rotulo"].includes(a.t === "nota" ? l.at(-2)?.t : a.t)) l.push({ t: "h", x: b.x }); return l; }   // o nome que o site só diz a quem ouve a página: serve quando a figura não tem outro
        if (a && a.t === b.t && ["numeros", "etapas", "destaques"].includes(b.t)) { a.l.push(...b.l); if (b.leg) a.leg = [...a.leg, ...b.leg.filter(([c]) => !a.leg.some(([d]) => d === c))]; } else l.push(b);
        // O número sozinho leva o nome da figura: "Freio 1: o limite de gasto".
        const u = l.at(-1);
        if (u.t === "numeros" && u.l.length === 1 && !u.l[0].n && l.at(-2)?.t === "h") { u.l[0].n = l.at(-2).x; l.splice(-2, 1); }
        return l;
      }, []);
    }

    for (const s of secoes) {
      aqui = s.no;
      daVez = s.id;
      dicas[s.id] = todos(s.secao, "li").map((li) => atr(li, "title")).filter(Boolean).map(colar);   // "2014: juros R$ 243,3 bi; pagou a mais R$ 69,2 bi"
      const c = um(s.secao, "div.q-c"), tx = um(c, "div.tx"), gr = um(c, "div.gr"), leg = gr ? legendaDe(gr) : [], corpo = tags(tx);
      for (const x of tags(c)) if (x !== tx && x !== gr && texto(x)) estranho(x, "fora das duas caixas da pergunta");
      const frases = corpo.filter((x) => x.tagName === "p" && !tem(x, "menor")), [primeira, ...resto] = frases, miudos = corpo.filter((x) => tem(x, "menor")).map((x) => rico(x)).filter(Boolean);
      // A figura vem logo depois da resposta; a explicação, embaixo dela. O que está no meio do texto (um exemplo, uma tabela) continua no lugar.
      const explica = corpo.filter((x) => x !== primeira && !tem(x, "menor")).flatMap((x) => (resto.includes(x) ? [p(x)].filter((b) => b.x) : peca(x, [], corpo)));
      perguntas[s.id] = { id: s.id, p: s.p, r: [rico(primeira)], b: [...(gr ? grupo(gr, leg) : []), ...explica], ...(miudos.length ? { m: miudos } : {}), no: s.no };
    }
  }
  // "Então, quem manda no juro?": o fim da página também é uma pergunta.
  for (const { pre, caminho, raiz, secoes } of lidas) for (const s of todos(raiz, "section.fecho")) {
    aqui = `${caminho}#fecho`;
    const caixa = todos(s, "h2")[0], colunas = todos(s, "div.cols").flatMap((c) => tags(c)).map((c) => tags(c)), id = `${pre}-fecho`;
    if (!caixa || !colunas.length || colunas.some((k) => k.length !== 2 || k[1].tagName !== "p")) { estranho(s, "fim da página"); continue; }
    const rico = leitorDoTexto({ rota: () => null, fora, glossario, estranho });
    perguntas[id] = { id, p: maiuscula(texto(caixa).replace(/^Então,? /, "")), r: [], b: [{ t: "destaques", l: colunas.map(([h, x]) => [texto(h), rico(x)]) }], no: `${caminho}#${atr(s, "id") ?? ""}` };
    secoes.push({ id });
  }
  /** "A dívida em quatro números" e os três números do alto da página, quando dizem mais alguma coisa. A primeira frase deles é a resposta curta. */
  function resumo(id, no, nums, tres) {
    const l = tags(nums).map((d) => { const [n, v, s] = tags(d); return { n: texto(n), v: texto(v), ...(s && texto(s) ? { s: texto(s) } : {}) }; }), dito = l.map((i) => `${i.v} ${i.s ?? ""}`).join(" ");
    const t3 = tres ? todos(tres, "strong").map((v) => [texto(v), maiuscula(texto(tags(v.parentNode).find((x) => x !== v)))]) : [], x = tres ? todos(tres, "p").map(texto).join(" ") : "";
    return { id, p: atr(nums, "aria-label"), r: [], b: [{ t: "numeros", l }, ...(t3.some(([v]) => !dito.includes(v)) ? [{ t: "h", x: texto(todos(tres, "h2")[0]) }, { t: "destaques", l: t3 }] : []), ...(x ? [{ t: "p", x }] : [])], ...(x ? { c: x.split(/(?<=[a-z\d%]\.)\s+(?=[A-ZÀ-Ú])/)[0].replace(/\.$/, "") } : {}), no };
  }
  /** A fonte sem o que é da página: as ligações para os documentos de cada ano, "como na página da dívida", "baixe os dados desta página". */
  const daFonte = (x) => colar(limpo(x).replace(/, os mesmos dados do Explorer| É a mesma base do Explorer\./g, "").replace(/:(?: \d{4},?){3,}(?= e \d{4}|\.?$)(?: e \d{4})?/, "").replace(/\s*São os mesmos números d[^.;]*(?=[.;]|$)/g, "").replace(/,? (?:como|os mesmos números) n?d?as? páginas? [^.;)]*?\??(?=[.;)]|$)/g, "").replace(/\s*Não precisa acreditar na gente:.*$/, "").trim());
  const dePagina = Object.fromEntries(lidas.map(({ pre, caminho, raiz, secoes }) => {
    const fontes = todos(raiz, "").flatMap(function achar(n) { return tem(n, "fontes") ? [n] : tags(n).flatMap(achar); })[0], nums = todos(raiz, "section.numeros")[0], tres = todos(raiz, "section.tres")[0] ?? todos(raiz, "section.cem")[0];
    aqui = caminho;
    for (const s of todos(raiz, "section")) if (texto(s) && !["q", "grupo", "cabeca", "numeros", "tres", "cem", "fecho"].some((c) => tem(s, c)) && s !== fontes) estranho(s, "parte da página que ninguém leu");
    if (nums) perguntas[`${pre}-resumo`] = resumo(`${pre}-resumo`, caminho, nums, tres);
    return [pre, {
      q: [...(nums ? [`${pre}-resumo`] : []), ...secoes.map((s) => s.id)],
      fontes: fontes ? todos(fontes, "li").map((li) => daFonte(cru(li))) : [],
      contas: fontes ? todos(fontes, "p.menor").map((x) => daFonte(cru(x))).filter(Boolean) : [],
    }];
  }));
  // Um título sem nada embaixo era o do desenho que ficou de fora.
  for (const q of Object.values(perguntas)) q.b = q.b.filter((b, i) => b.t !== "h" || (q.b[i + 1] && !(q.b[i + 1].t === "h" && /Cada ponto é um país/.test(b.x)) && !(q.b[i + 1].t === "nota" && /Cada ponto é um país/.test(b.x))));
  for (const [id, de, para] of trocas) {
    const q = JSON.stringify(perguntas[id] ?? ""), trecho = new RegExp(JSON.stringify(de).slice(1, -1).replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/[ \u00a0]/g, "[ \u00a0]"), "g");
    if (trecho.test(q)) perguntas[id] = JSON.parse(q.replace(trecho, () => JSON.stringify(colar(para)).slice(1, -1))); else estranhos.push(`${id}: não achei o trecho "${de.slice(0, 80)}"`);
  }
  for (const [id, mudar] of Object.entries(ajustes)) { try { mudar(perguntas[id], dicas[id] ?? []); } catch (e) { estranhos.push(perguntas[id] ? e.message : `${id}: a pergunta do ajuste não existe`); } }
  // A barra de duas cores só diz quanto é cada uma se o ajuste escreveu: ao lado do valor, na lista; depois dele, nas colunas.
  for (const [id, onde, nome] of semCor) {
    const l = perguntas[id].b.flatMap((b) => (b.t === "lista" ? b.l.map((x) => [x.n, x.s]) : b.t === "anos" ? b.l.map((x) => [x[0], / · /.test(x[1])]) : [])).find(([n]) => n === nome);
    if (!l?.[1]) estranhos.push(`${onde}: barra de duas cores sem o número de cada uma: ${nome}`);
  }
  // O que fala do desenho da página não diz nada aqui.
  for (const q of Object.values(perguntas)) { const achado = /[^.]{0,40}(?:Escolha outr|Os botões|Passe o mouse|linhas? marcadas?|[Ee]m amarelo|última coluna|[Aa]o lado (?:de cada|está|estão)|nesta página|[Ee]sta página)[^.]{0,30}/.exec(JSON.stringify([q.r, q.b, q.m ?? []])); if (achado) estranhos.push(`${q.id}: fala do desenho da página: "${achado[0]}"`); }
  // O Explorer é uma tela do site, e o aplicativo não tem.
  for (const [id, q] of Object.entries(perguntas)) if (JSON.stringify(q).includes("Explorer")) perguntas[id] = JSON.parse(JSON.stringify(q).replace(/ \(no Explorer\)|, os mesmos dados do Explorer|, a mesma base do Explorer|, o mesmo do Explorer| É a mesma base do Explorer\./g, ""));
  // "Cada quadrado vale R$ 1" só serve onde os quadrados estão.
  for (const q of Object.values(perguntas)) if (!q.b.some((b) => b.t === "etapas" && b.l.some((l) => l.q))) for (const b of q.b) if (["h", "nota", "rotulo"].includes(b.t)) b.x = b.x.replace(/\s*Cada quadrado vale [^.]+\./, "").replace(/^([^.]+)\.$/, b.t === "h" ? "$1" : "$&").trim();
  for (const q of Object.values(perguntas)) { q.b = q.b.filter((b) => b.x !== ""); if (q.m) { q.m = q.m.filter(Boolean); if (!q.m.length) delete q.m; } }
  return { perguntas, paginas: dePagina, glossario, estranhos, fora };
}
