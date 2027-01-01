// O que as perguntas das páginas do site precisam para se explicar sozinhas numa tela do telefone: o título que lá está no desenho, o aviso que tem de ficar à
// vista, a parte de cada cor de uma barra. Nenhum número é escrito aqui: saem dos arquivos do site ou da própria pergunta. Para se uma peça mudou de lugar.

/** `ano` e `total`: o ano e o gasto da pilha de R$ 100; `defesa`: quanto dele é da Defesa; `ler`: um arquivo do repositório. */
export default function ajustes({ ano, total, defesa, ler, moedaCurta, moedaExtenso }) {
  const credito = ler("site/public/data/federal/credito-publico.json").subsidios, militares = ler("site/public/data/federal/defesa.json").pessoas.pensionistas.filhas.por_ano, { deixa } = ler("site/public/data/impostos/caminho.json"), { balanco, resultado } = ler("site/public/data/federal/tesouro-bc.json");
  const nota = (x) => ({ t: "nota", x }), h = (x) => ({ t: "h", x }), falta = (q, o) => { throw new Error(`${q.id}: ${o}. Veja scripts/federal/ajustes.mjs`); };
  const peca = (q, t, k = 0) => q.b.filter((b) => b.t === t)[k] ?? falta(q, `não há a peça "${t}"`);
  const titulo = (q, de, para) => { (q.b.find((b) => b.t === "h" && b.x.startsWith(de)) ?? falta(q, `não há o título "${de}"`)).x = para; };
  const antes = (q, b, ...novas) => q.b.splice(q.b.indexOf(b), 0, ...novas), depois = (q, b, ...novas) => q.b.splice(q.b.indexOf(b) + 1, 0, ...novas);
  const linha = (q, b, n) => b.l.find((i) => i.n === n) ?? falta(q, `não há a linha "${n}"`), achar = (q, re, onde) => re.exec(onde) ?? falta(q, `não achei ${re}`);
  /** O aviso que muda o sentido da resposta sai do "De onde vem este número" e fica embaixo da peça. */
  const aVista = (q, b, serve, x) => { const i = (q.m ?? []).findIndex((m) => serve.test(m)); if (i < 0) falta(q, `não há o aviso ${serve}`); const [m] = q.m.splice(i, 1); if (!q.m.length) delete q.m; depois(q, b, nota(x ?? m)); };

  /** A resposta curta é um dos três números do alto da página: "De cada R$ 100, R$ 8,60 foi o que…". */
  const respostaDosTres = (q, qual) => { const [v, x] = peca(q, "destaques").l[qual]; q.c = `De cada R$\u00a0100, ${v} ${x.charAt(0).toLowerCase()}${x.slice(1).split(":")[0].replace(/\.$/, "")}`; };

  const fora = "Esta conta deixa de fora a dívida, os repasses a estados e cidades, o Banco Central e os empréstimos.", comTudo = (q, b) => depois(q, b, nota(`${fora} Com eles, são ${moedaExtenso(total)}, o valor das outras telas.`));
  const naPilha = `Nas telas que dividem o gasto em R$\u00a0100, a Defesa fica com ${moedaExtenso(defesa)}, porque lá as pensões dos militares estão em Aposentadorias.`;
  const decimos = (t) => Math.round(10 * Number(t.replace(",", "."))), bi = (d) => `R$\u00a0${(d / 10).toLocaleString("pt-BR", { minimumFractionDigits: 1 })}\u00a0bi`;
  const mil = (v) => `${(v / 1000).toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}\u00a0mil`;

  return {
    // ---- A dívida ----
    "divida-por-que-a-divida-cresce": (q, dicas) => {
      titulo(q, "Aumento da dívida", "Quanto a dívida aumentou em cada ano");
      for (const l of peca(q, "anos").l) { const [, juros, oque, mais] = achar(q, /: juros (R\$\s[^;]+); (pagou|vendeu) a mais (R\$\s[^;]+);/, dicas.find((d) => d.startsWith(`${l[0]}: juros`)) ?? ""); l[1] = `${l[1].replace(/^\+/, "R$\u00a0")} · juros: ${juros} · títulos ${oque === "vendeu" ? "vendidos" : "pagos"} a mais: ${mais}`; }
    },
    "divida-e-se": (q) => { const b = peca(q, "anos"); aVista(q, b, /Não é previsão/); antes(q, b, h("A dívida em % do PIB, se nada mudasse")); },
    "divida-quanto-o-governo-paga-de-juros": (q) => { const [, pago, quando] = achar(q, /mostra (R\$\s[\d.,]+\s\S+) pagos em (\d{4})/, (q.m ?? []).join(" ")); depois(q, peca(q, "anos"), nota(`É tudo o que a dívida rendeu no ano, pago ou somado a ela. No orçamento, a linha de juros mostra ${pago} em ${quando}, porque só conta o que foi pago.`)); },
    "divida-e-os-estados-quanto-devem": (q) => { const b = peca(q, "lista", 1); for (const l of b.l) l.s = `${l.s} da receita de um ano`; b.todas = 1; depois(q, b, nota("A porcentagem compara a dívida, já descontado o que o estado tem guardado, com o que ele recebe em um ano. O limite da lei é 200%.")); },

    // ---- Os juros ----
    "juros-longo-mexe": (q) => aVista(q, peca(q, "nota"), /indício/, "São poucas notícias, escolhidas por nós depois do fato. É um indício, e não uma prova."),
    "juros-acompanha": (q) => aVista(q, peca(q, "nota"), /não prova/),

    // ---- O que a lei obriga, e o limite ----
    "lei-resumo": (q) => { comTudo(q, peca(q, "numeros")); respostaDosTres(q, 2); q.b.pop(); },   // o último texto diz o mesmo que o aviso
    "lei-quanto": (q) => comTudo(q, peca(q, "partes")),
    "lei-para-onde": (q) => comTudo(q, peca(q, "lista")),
    "lei-resto": (q) => depois(q, peca(q, "tabela"), nota(fora)),
    "regra-onde-caem-os-cortes": (q) => { linha(q, peca(q, "lista"), "Gasto total em 2025").n = "Gasto de 2025 nesta conta"; comTudo(q, peca(q, "lista")); },
    "regra-o-que-o-governo-faz-quando-a-conta-nao-fecha": (q, dicas) => {
      titulo(q, "Gasto segurado", "Quanto estava segurado depois de cada relatório");
      const b = peca(q, "anos"), partes = dicas.filter((d) => d.includes("bloqueio de")).map((d) => achar(q, /bloqueio de R\$\s([\d,]+)\sbi e contingenciamento de R\$\s([\d,]+)\sbi/, d).slice(1).map(decimos));
      if (partes.length !== b.l.length) falta(q, "os relatórios e as colunas não batem");
      b.l.forEach((l, i) => {
        const [todo] = l[1].split(" · "), [limite, meta] = partes[i], deTudo = decimos(/[\d,]+/.exec(todo)?.[0] ?? "0"), porque = ["por causa do limite", "por causa da meta"];
        if (Math.abs(limite + meta - deTudo) > 1) falta(q, `as partes de ${l[0]} não somam ${todo}`);
        // A parte da meta é o que falta para o total: com cada uma arredondada sozinha, 10,6 e 20,7 não dariam os 31,4.
        l[1] = [todo, ...(limite && meta ? [`${bi(limite)} ${porque[0]}`, `${bi(deTudo - limite)} ${porque[1]}`] : limite ? [porque[0]] : meta ? [porque[1]] : [])].join(" · ");
      });
    },

    "regra-fecho": (q) => { const [, limite] = achar(q, /uma sobra de (R\$\s[\d.,]+\s\S+), contra/, JSON.stringify(q.b)), [, teto] = achar(q, /: ([\d,]+%) acima da inflação por ano/, JSON.stringify(q.b)); q.c = `O gasto cresce no máximo ${teto} acima da inflação por ano. E a sobra pedida, ${limite}, é pouca perto da dívida`; },

    // ---- Os impostos ----
    "carga-estados": (q) => {
      const b = peca(q, "numeros"), vs = [deixa.uniao.total, deixa.estados.total], [a, e, s] = [...vs, vs[0] + vs[1]].map((v) => `R$\u00a0${v.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}\u00a0bi`);   // com a casa, a soma fecha
      if (b.l.length !== 3 || deixa.uniao.ano !== deixa.estados.ano_referencia) falta(q, "as três somas mudaram");
      b.l.forEach((l, i) => { l.v = [a, e, s][i]; });
    },

    // ---- O Tesouro e o Banco Central ----
    "bc-tem-e-deve": (q) => {
      const i = q.b.findIndex((b) => b.t === "h"), b = peca(q, "partes"), quando = achar(q, /, (em .+)$/, q.b[i].x)[1];
      q.b[i] = { t: "rotulo", x: quando.charAt(0).toUpperCase() + quando.slice(1) };
      if (Math.abs(balanco.tem.titulos + balanco.tem.reservas + balanco.tem.outros - balanco.total) > 0.2) falta(q, "o que ele tem não soma o total");
      b.l.push({ n: "Outros", v: moedaCurta(balanco.tem.outros * 1e9), p: Math.round((1000 * balanco.tem.outros) / balanco.total) / 10 });
    },
    "bc-resultado": (q) => { const [, lucro, um, perda, outro] = achar(q, /Em (\d{4}) teve <b>(lucro de [^<]+)<\/b>\. Em (\d{4}), <b>(prejuízo de [^<]+)<\/b>/, q.r[0]); q.c = `Depende do dólar: ${um} em ${lucro}, ${outro} em ${perda}`; },   // só o lucro seria meia resposta
    "bc-destino": (q) => {
      const [de, , , coberto] = resultado.find(([a]) => a === ano - 2) ?? falta(q, `falta o resultado de ${ano - 2}`);
      if (coberto < 0) q.b.push({ t: "p", x: `O Tesouro paga depois. O que ele pôs no Banco Central em ${ano} cobre o prejuízo de ${de}.` });
    },

    // ---- O crédito ----
    "credito-de-onde": (q) => { const b = peca(q, "lista"), i = q.b.indexOf(b); q.b.splice(i, 1, { t: "destaques", l: b.l.map((l) => [l.n, l.v]) }); q.b = q.b.filter((x) => x.t !== "rotulo"); },
    "credito-quanto-custa": (q) => {
      const b = peca(q, "lista"), [pago, calado] = ["pago ou assumido pelo governo", "sem desembolso"], centavos = (v) => `R$\u00a0${v.toLocaleString("pt-BR", { minimumFractionDigits: 2 })}\u00a0bi`;
      b.l.forEach((l) => { const p = credito.programas.find(([n]) => n === l.n) ?? falta(q, `não há o programa "${l.n}"`); l.s = p[1] && p[2] ? `${centavos(p[1])} ${pago} · ${centavos(p[2])} ${calado}` : p[1] ? pago : calado; });
    },
    "credito-mesma-coisa": (q) => { for (const l of peca(q, "lista").l) { const [, n] = achar(q, /^R\$\s(\d+)$/, l.v); l.s = `de banco público; os outros R$\u00a0${100 - Number(n)}, de banco privado`; } },

    // ---- A Defesa ----
    "defesa-resumo": (q) => respostaDosTres(q, 0),
    "defesa-quanto": (q) => depois(q, peca(q, "tabela"), nota(naPilha)),
    "defesa-para-onde": (q) => depois(q, peca(q, "lista"), nota(`É o que o ministério pagou em ${ano}, com as pensões. ${naPilha}`)),
    "defesa-fecho": (q) => {   // os R$ 47 de quem já saiu estão dentro dos R$ 80 das pessoas: lado a lado, a soma passaria de R$ 100
      const t = peca(q, "destaques").l.map(([v]) => v), [[, gente], [, coisa]] = [achar(q, /^(R\$\s\d+) para pessoas$/, t[0]), achar(q, /^(R\$\s\d+) para equipamento$/, t[2])];
      q.c = `Com pessoas: ${gente} de cada R$\u00a0100. O equipamento fica com ${coisa}`;
    },
    "defesa-comparacao": (q) => {
      const b = peca(q, "lista"), [, dele, doGoverno] = achar(q, /cobre (R\$\s[\d.,]+\d)\. Os outros (R\$\s[\d.,]+\d)/, JSON.stringify(q.b));
      linha(q, b, "INSS").s = "pagam os trabalhadores e as empresas"; linha(q, b, "Servidores civis").s = `${dele} do servidor e ${doGoverno} do governo, como patrão`; linha(q, b, "Militares").s = "só os militares e os pensionistas";
    },
    "defesa-novas-filhas": (q) => { for (const l of peca(q, "anos").l) { const [, todas, vida] = militares.find(([a]) => a === Number(l[0])) ?? falta(q, `falta o ano ${l[0]}`); l[1] = `${mil(todas)} · ${mil(vida)} para a vida toda`; } },
  };
}
