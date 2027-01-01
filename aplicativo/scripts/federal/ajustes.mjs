// O que as perguntas das páginas do site precisam para se explicar sozinhas numa tela do telefone: o título que lá está no desenho, o aviso que tem de ficar à
// vista, a parte de cada cor de uma barra. Nenhum número é escrito aqui: saem dos arquivos do site ou da própria pergunta. Para se uma peça mudou de lugar.

/** `ano`, `total`, `gasto` e `linhas`: os da pilha de R$ 100, com o gasto por área; `ler`: um arquivo do repositório. */
export default function ajustes({ ano, total, gasto, linhas, ler, moedaCurta, moedaExtenso, mesExtenso }) {
  const credito = ler("site/public/data/federal/credito-publico.json").subsidios, militares = ler("site/public/data/federal/defesa.json").pessoas.pensionistas.filhas.por_ano, { deixa } = ler("site/public/data/impostos/caminho.json"), { balanco, resultado } = ler("site/public/data/federal/tesouro-bc.json");
  const { rmd } = ler("site/public/data/federal/divida.json"), { doze } = ler("site/public/data/federal/contas.json"), soma = (xs) => xs.reduce((s, x) => s + x, 0), somaDe = (serve) => soma(linhas.filter(serve).map((l) => l.v));
  // O limite de gasto menor que o Congresso aprovou em dezembro de 2026 (PEC 26/2026): as páginas ainda são de antes dele.
  const { aprovado, gatilho, limite } = ler("analises/pec-ajuste-fiscal/resultados.json"), freio = aprovado.medidas.find((m) => m.id === "limite").aprovado;
  const nota = (x) => ({ t: "nota", x }), h = (x) => ({ t: "h", x }), falta = (q, o) => { throw new Error(`${q.id}: ${o}. Veja scripts/federal/ajustes.mjs`); };
  /** Um padrão escrito com espaços comuns: nas páginas, "R$ 100" e "13,75% ao ano" têm espaços que não quebram. */
  const padrao = (re) => new RegExp(re.source.replaceAll(" ", "\\s"), re.flags);
  /** Troca um trecho onde ele estiver na pergunta. É um padrão, e não a frase, quando há um número no meio: o do mês que vem não pode parar tudo nem ficar velho. */
  const trocar = (q, re, para) => {
    const p = padrao(re);
    let achei = 0;
    const andar = (x) => (typeof x === "string" ? (p.test(x) ? (achei++, x.replace(p, para)) : x) : Array.isArray(x) ? x.map(andar) : x && typeof x === "object" ? Object.fromEntries(Object.entries(x).map(([k, v]) => [k, andar(v)])) : x);
    for (const k of ["r", "b", "m", "c"]) if (q[k]) q[k] = andar(q[k]);
    if (!achei) falta(q, `não achei ${re}`);
  };
  const peca = (q, t, k = 0) => q.b.filter((b) => b.t === t)[k] ?? falta(q, `não há a peça "${t}"`);
  const titulo = (q, de, para) => { (q.b.find((b) => b.t === "h" && b.x.startsWith(de)) ?? falta(q, `não há o título "${de}"`)).x = para; };
  const antes = (q, b, ...novas) => q.b.splice(q.b.indexOf(b), 0, ...novas), depois = (q, b, ...novas) => q.b.splice(q.b.indexOf(b) + 1, 0, ...novas);
  const linha = (q, b, n) => b.l.find((i) => i.n === n) ?? falta(q, `não há a linha "${n}"`), achar = (q, re, onde = [...q.r, ...q.b.filter((b) => b.x).map((b) => b.x)].join("\n")) => new RegExp(padrao(re), "m").exec(/<b>/.test(re.source) ? onde : onde.replace(/<\/?b>/g, "")) ?? falta(q, `não achei ${re}`);
  /** O aviso que muda o sentido da resposta sai do "De onde vem este número" e fica embaixo da peça. */
  const aVista = (q, b, serve, x) => { const i = (q.m ?? []).findIndex((m) => serve.test(m)); if (i < 0) falta(q, `não há o aviso ${serve}`); const [m] = q.m.splice(i, 1); if (!q.m.length) delete q.m; depois(q, b, nota(x ?? m)); };

  /** A resposta curta é um dos três números do alto da página: "De cada R$ 100, R$ 8,60 foi o que…". */
  const respostaDosTres = (q, qual) => { const [v, x] = peca(q, "destaques").l[qual]; q.c = `De cada R$\u00a0100, ${v} ${x.charAt(0).toLowerCase()}${x.slice(1).split(":")[0].replace(/\.$/, "")}`; };

  const fora = "Esta conta deixa de fora a dívida, os repasses a estados e cidades, o Banco Central e os empréstimos.", comTudo = (q, b) => depois(q, b, nota(`${fora} Com eles, são ${moedaExtenso(total)}, o valor das outras telas.`));
  const daDefesa = `Em <r #/p/ministerios-quanto>Quanto cada ministério gasta?</r> está o que foi reservado para pagar, ${moedaExtenso(somaDe((l) => l.orgao === "52000"))}. Nas telas que dividem o gasto em R$\u00a0100 também é o reservado, mas a Defesa fica com ${moedaExtenso(gasto["05"])}: as pensões dos militares, os aposentados civis e as parcelas da dívida do ministério ficam em outras áreas.`;
  /** O limite menor entra em todas as perguntas que dizem o de antes. Quando a página falar dele, sai daqui. */
  const comFreio = (q, re, para) => { if (JSON.stringify(q).includes(freio)) falta(q, `a página já fala do limite de ${freio}: tire daqui`); trocar(q, re, para); };
  const decimos = (t) => Math.round(10 * Number(t.replace(",", "."))), bi = (d) => `R$\u00a0${(d / 10).toLocaleString("pt-BR", { minimumFractionDigits: 1 })}\u00a0bi`;
  const mil = (v) => `${(v / 1000).toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}\u00a0mil`;

  return {
    // ---- A dívida ----
    "divida-por-que-a-divida-cresce": (q, dicas) => {
      depois(q, peca(q, "anos"), nota("Estes juros são os que o Tesouro somou à dívida. A conta do Banco Central, usada em <r #/p/divida-quanto-o-governo-paga-de-juros>Quanto o governo paga de juros?</r>, é feita de outro jeito e dá outro valor."));
      titulo(q, "Aumento da dívida", "Quanto a dívida aumentou em cada ano");
      for (const l of peca(q, "anos").l) { const [, juros, oque, mais] = achar(q, /: juros (R\$\s[^;]+); (pagou|vendeu) a mais (R\$\s[^;]+);/, dicas.find((d) => d.startsWith(`${l[0]}: juros`)) ?? ""); l[1] = `${l[1].replace(/^\+/, "R$\u00a0")} · juros: ${juros} · títulos ${oque === "vendeu" ? "vendidos" : "pagos"} a mais: ${mais}`; }
    },
    "divida-quanto-o-governo-federal-deve": (q) => { const [, mes] = achar(q, /^Em (\S+ de \d{4}),/), [, de] = achar(q, /desde (\d{4})/), [, antes, hoje] = achar(q, /passou de (\d+%) para (\d+%)/); q.c = `Sim: passou de ${antes} para ${hoje} do que o país produz em um ano, de ${de} a ${mes}`; },
    "divida-quando-a-divida-vence": (q) => trocar(q, /nos próximos 12 meses, (\d+%) do total/, `nos 12 meses depois de ${mesExtenso(rmd.mes)}, $1 do total`),
    "divida-por-que-o-juro-e-tao-alto": (q) => {   // a resposta da página é quanto, e o nome aqui pergunta isso (NOMES); o porquê é outra pergunta
      const [, taxa, inflacao, acima] = achar(q, /^A taxa básica está em ([\d,]+% ao ano) e a inflação, em ([\d,]+%)\. Quem empresta ao governo ganha uns (\d+%) acima da inflação\./);
      q.c = `Uns ${acima}: a taxa básica está em ${taxa}, e a inflação, em ${inflacao}`; peca(q, "lista").solta = 1;
      trocar(q, /(e o crédito com juro subsidiado, que não responde à Selic\.)$/, "$1 <r #/p/juros-tao-alto>Veja cada uma delas</r>");
    },
    "divida-corrida": (q) => { peca(q, "lista").solta = 1; },   // duas velocidades, e não partes de um todo de cem
    "divida-os-titulos-novos-saem-mais-caros": (q) => { peca(q, "lista").solta = 1; },
    "divida-o-governo-paga-a-divida-com-imposto": (q) => {
      // O "R$ 1,8 trilhão" da página soma também o que o Tesouro pôs no Banco Central e a dívida antiga da casa própria, que não são título devolvido a ninguém.
      const d = ler(`site/public/data/explorer/${ano}.json`), col = (n) => d.colunas.indexOf(n), pago = (...subs) => soma(d.linhas.filter((l) => l[col("gnd")] === "6" && subs.includes(l[col("subfuncao")])).map((l) => l[col("realizado")])), troca = pago("841", "842"), deFora = pago("843", "844"), em100 = Math.round((100 * troca) / (troca + deFora));
      achar(q, new RegExp(`Orçamento pago em ${ano}`), JSON.stringify(q.b));
      trocar(q, /^Não\. Vende títulos novos para pagar os que vencem\. Essa troca/, `Quase sempre, não. De cada R$\u00a0100 devolvidos em ${ano} a quem tinha títulos, <b>R$\u00a0${em100} vieram de títulos novos</b>. Essa troca`);
      q.c = `Quase sempre, não: de cada R$\u00a0100 devolvidos em ${ano}, R$\u00a0${em100} vieram de títulos novos`;
      trocar(q, /^Contando os títulos pagos com outras fontes de dinheiro, o governo devolveu .*$/, `Os outros R$\u00a0${100 - em100} vieram de outras fontes de dinheiro. Ao todo, o governo devolveu ${moedaExtenso(troca + deFora)} no ano.`);
    },
    "divida-isso-e-muito": (q) => { (q.b[q.b.findIndex((b) => b.t === "h" && /^Quanto cada país pagou de juros/.test(b.x)) + 1] ?? {}).solta = 1; if (peca(q, "lista", 2).solta !== 1) falta(q, "a lista dos juros mudou de lugar"); },   // 7% do PIB não é parte de um todo de cem
    "divida-e-se": (q) => { trocar(q, /Hoje faltam/, `Nos 12 meses até ${mesExtenso(doze.ate)}, faltaram`); const b = peca(q, "anos"); aVista(q, b, /Não é previsão/); antes(q, b, h("A dívida em % do PIB, se nada mudasse")); },
    "divida-quanto-o-governo-paga-de-juros": (q) => {
      depois(q, peca(q, "lista"), nota(`Saúde e educação são, aqui, o que foi pago no ano. Nas telas que dividem o gasto em R$\u00a0100 está o que foi reservado, que é mais: ${moedaExtenso(gasto["10"])} e ${moedaExtenso(gasto["12"])}.`)); const [, pago, quando] = achar(q, /mostra (R\$\s[\d.,]+\s\S+) pagos em (\d{4})/, (q.m ?? []).join(" ")); depois(q, peca(q, "anos"), nota(`É tudo o que a dívida rendeu no ano, pago ou somado a ela. No orçamento, a linha de juros mostra ${pago} em ${quando}, porque só conta o que foi pago.`)); },
    "divida-e-os-estados-quanto-devem": (q) => { const b = peca(q, "lista", 1); for (const l of b.l) l.s = `${l.s} da receita de um ano`; b.todas = 1; depois(q, b, nota("A porcentagem compara a dívida, já descontado o que o estado tem guardado, com o que ele recebe em um ano. O limite da lei é 200%.")); },

    // ---- Os juros ----
    "juros-conta": (q) => {
      const [, a, s1, j1, b, s2, j2] = achar(q, /^Sim\. Em (\d{4}), com a Selic média de ([\d,]+%), a dívida federal rendeu (R\$ [\d,]+ \S+) de juros\. Em (\d{4}), com ([\d,]+%), rendeu (R\$ [\d,]+ [^\s.]+)/), l = peca(q, "tabela").l.map(([x, s, j]) => [x, s, j].map((t) => t.replace(/<[^>]+>/g, ""))).filter(([x]) => /^\d{4}$/.test(x)), n = (t) => Number(t.replace(/[^\d,]/g, "").replace(",", "."));
      const contra = l.filter(([, s, j], i) => i && n(s) < n(l[i - 1][1]) && n(j) > n(l[i - 1][2])).map(([x]) => x);
      trocar(q, /^Sim\. Em /, "Em boa parte. Em "); q.c = `Em boa parte: foram ${j1} em ${a}, com a Selic em ${s1}, e ${j2} em ${b}, com ${s2}`;
      if (contra.length) trocar(q, /^Não é só a Selic\. /, `Não é só a Selic. Em ${contra.join(" e em ")}, ela caiu na média do ano, e a conta subiu. `);
    },
    "juros-resumo": (q) => {
      const [hoje, inflacao] = peca(q, "numeros").l, [, desde] = achar(q, /^desde (.+)$/, hoje.s ?? "");
      trocar(q, /A Selic sobe quando a inflação passa da meta e desce quando ela volta\./, "A Selic costuma subir quando a inflação passa da meta e descer quando ela volta.");
      trocar(q, /a Selic vem caindo desde ([^:]+): de ([\d,]+%) para ([\d,]+%)\./, `a Selic caiu de $2, em $1, para $3, em ${desde}, e está parada desde então.`);
      const [, mes] = achar(q, /Em (\S+) a inflação estava em/); q.c = `A Selic está em ${hoje.v} desde ${desde}, e a inflação estava em ${inflacao.v} em ${mes}`;
    },
    "juros-longo-mexe": (q) => aVista(q, peca(q, "nota"), /indício/, "São poucas notícias, escolhidas por nós depois do fato. É um indício, e não uma prova."),
    "juros-acompanha": (q) => aVista(q, peca(q, "nota"), /não prova/),

    // ---- O que a lei obriga, e o limite ----
    "lei-resumo": (q) => { comTudo(q, peca(q, "numeros")); respostaDosTres(q, 2); q.b.pop(); },   // o último texto diz o mesmo que o aviso
    "lei-quanto": (q) => comTudo(q, peca(q, "partes")),
    "lei-para-onde": (q) => comTudo(q, peca(q, "lista")),
    "lei-resto": (q) => { depois(q, peca(q, "tabela"), nota(fora)); comFreio(q, /(O limite de gasto cresce no máximo [\d,]+% acima da inflação por ano)\./, `$1, ou ${freio} quando a dívida sobe.`); },
    "lei-servidores": (q) => {
      const [de, ate] = [0, -1].map((k) => peca(q, "anos").l.at(k)), [, custo] = achar(q, /^Custaram (R\$ \d+ bilhões) em \d{4}\. Perto do tamanho da economia, é o único dos grandes gastos obrigatórios que encolheu\.$/);
      q.r = [`Em reais, sim: custaram <b>${custo}</b> em ${ate[0]}. Perto do tamanho da economia, <b>não</b>: encolheram desde ${de[0]}, enquanto o INSS cresceu.`];
      q.c = `Em reais, sim. Perto do que o país produz, não: eram ${de[1]} de cada R$\u00a0100 em ${de[0]} e foram ${ate[1]} em ${ate[0]}`;
      antes(q, q.b.find((b) => b.t === "p"), nota("Aqui entram os três poderes. Só os ministérios, as universidades e as Forças Armadas estão em <r #/p/salarios-quanto>Quanto custam os servidores federais?</r>"));
    },
    "lei-inss": (q) => {
      // O boletim tem duas contas: a média é do que foi pago já com os descontos; a divisão por faixa de valor é de antes deles. Sem dizer isso, os R$ 53 não saem dos outros números da tela.
      const { beneficios, valor } = ler("site/public/data/federal/gasto-obrigatorio.json").previdencia;
      trocar(q, /^Valor médio de um benefício$/, "Valor médio de um benefício, já com os descontos"); trocar(q, /^De cada R\$ 100 pagos, quanto vai/, "De cada R$\u00a0100, antes dos descontos, quanto vai");
      trocar(q, /^(O valor médio foi de R\$ [\d.]+ por mês)\./, `$1, já com os descontos, como o imposto de renda. Antes deles, foi de R$\u00a0${Math.round(valor / beneficios).toLocaleString("pt-BR")}.`);
      const [, quantos] = achar(q, /^São ([\d,]+ milhões de benefícios) pagos todo mês/), quem = "Aposentados, pensionistas, quem recebe auxílio e quem tem BPC";
      q.r[0] = `${quem}. ${q.r[0]}`; q.c = `${quem}: ${quantos} por mês`;
    },
    "lei-por-que-cresce": (q) => depois(q, peca(q, "lista"), nota("Valores de cada ano, sem descontar a inflação.")),
    "regra-quanto-o-gasto-pode-crescer": (q) => {
      const [, teto] = achar(q, /nem mais de ([\d,]+%) ao ano/), de2027 = peca(q, "tabela").l.find(([a]) => /^2027 \(projeto\)/.test(a));
      comFreio(q, /(E nunca menos de [\d,]+% nem mais de [\d,]+% ao ano)\.$/, `$1. Em dezembro de 2026, o Congresso aprovou um máximo menor para quando a dívida sobe: <b>${freio}</b>.`);
      if (de2027 && gatilho.ligado_em_2027) depois(q, peca(q, "tabela"), nota(`O projeto de 2027 é de antes dessa mudança. Com ela, o máximo de 2027 seria ${freio}, porque a dívida subiu: ${moedaExtenso(limite.corte_bi * 1e9)} a menos.`));
      q.c = `70% do que a arrecadação cresceu, com um máximo: ${teto} acima da inflação, ou ${freio} quando a dívida sobe`;
    },
    "regra-que-regras-existiam-antes": (q) => { comFreio(q, /trocado pela regra de hoje/, "trocado pela regra de hoje"); peca(q, "destaques").l.push(["2026", `Um limite menor para quando a dívida sobe, aprovado em dezembro: o gasto só pode crescer ${freio} acima da inflação.`]); },
    "regra-resumo": (q) => {
      comFreio(q, /(É o máximo que o gasto pode crescer acima da inflação num ano\. Foi o que valeu em \d{4}\.)/, `$1 Uma mudança de dezembro de 2026 baixa esse máximo para ${freio} quando a dívida sobe.`);
      const todo = linha(q, peca(q, "numeros"), "Gasto segurado").v.replace(/bi$/, "bilhões");
      trocar(q, /Por isso ele segurou R\$ [\d,]+ bilhões de gasto\./, `Por isso ele segurou esse tanto de gasto. O resto dos ${todo} está segurado por causa do limite.`);
    },
    "regra-a-meta-foi-cumprida": (q) => { const [, quando] = achar(q, /^Na conta oficial, sim, em (\d{4} e \d{4})\. Mas só depois dos descontos que a lei permite/); q.c = `Em ${quando}, sim, mas só depois dos descontos que a lei permite`; },
    "regra-a-regra-segura-a-divida": (q) => { const [, pede, precisa] = achar(q, /^Ainda não\. A meta de \d{4} é uma sobra de (R\$ [\d,]+ bilhões)\. .* seriam precisos uns (R\$ [\d,]+ bilhões) por ano/); q.c = `Ainda não. A meta pede uma sobra de ${pede}, e seriam precisos uns ${precisa} por ano`; },
    "regra-as-contas-fechavam-antes": (q) => {
      const sobrou = peca(q, "anos").l.filter(([a, v]) => Number(a) >= 2017 && /^sobrou/.test(v)).map(([a]) => a);
      if (sobrou.length !== 1) falta(q, "não é mais um ano só com sobra desde 2017");
      trocar(q, /; em nenhum dos dois períodos as contas voltaram a fechar com folga\./, `. Nesses anos, só ${sobrou[0]} fechou com sobra.`);
    },
    "previsoes-arrecadacao": (q) => { const [, previa, vieram, menos] = achar(q, /^O orçamento previa (R\$ [\d,]+ \S+) em impostos e contribuições\. Entraram (R\$ [\d,]+ [^\s:]+): (R\$ [\d,]+ \S+) a menos/); q.c = `Entraram ${menos} a menos: o orçamento previa ${previa}, e vieram ${vieram}`; },
    "previsoes-quando-erra": (q) => {
      const l = linha(q, peca(q, "lista"), "Se o dólar ficar 1% mais barato que o previsto"), [, um] = achar(q, /^R\$ ([\d,]+) bi menor$/, l.v);
      l.s = `É a conta para só 1%. Com o dólar 10% mais barato, seriam perto de R$\u00a0${Math.round(decimos(um))}\u00a0bilhões.`;
      trocar(q, /O crescimento e a inflação são os que mais pesam\. O dólar e o juro quase não mexem na arrecadação\./, "Um ponto no crescimento ou na inflação pesa mais do que 1% no dólar. Mas o dólar costuma mudar bem mais do que isso em um ano. O juro quase não mexe na arrecadação.");
    },
    "previsoes-revisao": (q) => { const mes = peca(q, "tabela").c.map((c) => /^Na revisão de (\S+) de \d{4}$/.exec(c)?.[1]).find(Boolean) ?? falta(q, "não achei o mês da revisão"); trocar(q, /(Para \d{4}), a inflação prevista foi de/, `$1, até a revisão de ${mes}, a inflação prevista foi de`); },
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

    "regra-fecho": (q) => {
      const [, pede, precisa] = achar(q, /uma sobra de (R\$ [\d.,]+ \S+), contra uns (R\$ [\d.,]+ [^\s."]+)/, JSON.stringify(q.b));
      comFreio(q, /: ([\d,]+%) acima da inflação por ano, no máximo\./, `: no máximo $1 acima da inflação por ano, ou ${freio} quando a dívida sobe.`);
      trocar(q, /E pede pouco perto do que a dívida exige: .*$/, `E a sobra que ela pede, de ${pede}, é menor que os uns ${precisa} por ano que, pela nossa conta, fariam a dívida parar de pesar mais.`);
      q.c = `Ela limita quanto o gasto cresce. Mas a sobra que pede, de ${pede}, não basta para a dívida parar de pesar mais`;
    },

    // ---- Os impostos ----
    "carga-quem-arrecada": (q) => depois(q, peca(q, "lista"), nota("São os valores da conta que soma os impostos do país inteiro. Nela, o imposto de renda inclui o que estados e prefeituras descontam dos servidores deles. Por isso ele é maior aqui do que em <r #/p/receita-impostos>Quais são os maiores impostos dele?</r> A contribuição ao INSS também muda um pouco de uma conta para a outra.")),
    "carga-limite": (q) => { const [, meta] = achar(q, /no máximo (R\$ [\d,]+) de cada R\$ 100 que o país produz\. Mas as maiores renúncias ficaram fora/); trocar(q, /Mas as maiores renúncias ficaram fora dessa conta/, "Mas algumas das maiores renúncias ficaram fora dessa conta"); q.c = `Há uma meta, de ${meta} de cada R$\u00a0100 que o país produz, mas algumas das maiores renúncias ficaram fora dela`; },
    "carga-estados": (q) => {
      const b = peca(q, "numeros"), vs = [deixa.uniao.total, deixa.estados.total], [a, e, s] = [...vs, vs[0] + vs[1]].map((v) => `R$\u00a0${v.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}\u00a0bi`);   // com a casa, a soma fecha
      if (b.l.length !== 3 || deixa.uniao.ano !== deixa.estados.ano_referencia) falta(q, "as três somas mudaram");
      b.l.forEach((l, i) => { l.v = [a, e, s][i]; });
    },

    // ---- O Tesouro e o Banco Central ----
    "bc-diferenca": (q) => { achar(q, /^O Tesouro é o caixa do governo: .* O Banco Central é o banco dos bancos: decide o juro/); q.c = "O Tesouro é o caixa do governo. O Banco Central é o banco dos bancos e decide o juro"; },
    "bc-resumo": (q) => {
      trocar(q, /^Um não pode pagar a conta do outro\. É essa separação que impede o governo de cobrir gasto criando dinheiro\.$/, `O Banco Central não pode emprestar ao governo. É essa separação que impede o governo de cobrir gasto criando dinheiro. O contrário acontece: quando o Banco Central tem um prejuízo que a reserva dele não cobre, o Tesouro paga.${gasto.bc > 0 ? ` Em ${ano}, foram ${moedaExtenso(gasto.bc)}, por um prejuízo de ${ano - 2}.` : ""}`);
      q.c = "O Banco Central guarda o caixa do governo, mas não pode emprestar a ele";
    },
    "bc-tem-e-deve": (q) => {
      achar(q, /^Tem títulos do Tesouro .* e reservas em dólar .* Deve o caixa do governo, o dinheiro que toma dos bancos e as notas em circulação\.$/); q.c = "Tem títulos do Tesouro e dólares. Deve o caixa do governo, o que toma dos bancos e as notas em circulação";
      const i = q.b.findIndex((b) => b.t === "h"), b = peca(q, "partes"), quando = achar(q, /, (em .+)$/, q.b[i].x)[1];
      q.b[i] = { t: "rotulo", x: quando.charAt(0).toUpperCase() + quando.slice(1) };
      if (Math.abs(balanco.tem.titulos + balanco.tem.reservas + balanco.tem.outros - balanco.total) > 0.2) falta(q, "o que ele tem não soma o total");
      b.l.push({ n: "Outros", v: moedaCurta(balanco.tem.outros * 1e9), p: Math.round((1000 * balanco.tem.outros) / balanco.total) / 10 });
    },
    "bc-resultado": (q) => { const [, lucro, um, perda, outro] = achar(q, /Em (\d{4}) teve <b>(lucro de [^<]+)<\/b>\. Em (\d{4}), <b>(prejuízo de [^<]+)<\/b>/, q.r[0]); q.c = `Depende do dólar: ${um} em ${lucro}, ${outro} em ${perda}`; },   // só o lucro seria meia resposta
    "bc-destino": (q) => {
      const [de, , , coberto] = resultado.find(([a]) => a === ano - 2) ?? falta(q, `falta o resultado de ${ano - 2}`);
      const [principal, juros] = ["6", "2"].map((gnd) => somaDe((l) => l.area === "bc" && l.gnd === gnd));
      if (coberto < 0 && Math.abs(principal / 1e9 + coberto) < 0.2) q.b.push({ t: "p", x: `O Tesouro paga depois. Em ${ano}, ele pôs ${moedaExtenso(principal + juros)} no Banco Central: ${moedaExtenso(principal)} do prejuízo de ${de} e ${moedaExtenso(juros)} de juros.` }); else if (gasto.bc > 0) falta(q, `o que o Tesouro pôs no Banco Central em ${ano} não é o prejuízo de ${de}`);
      q.c = "O lucro que não vem do dólar vai para o Tesouro. O prejuízo sai da reserva do banco, e o que faltar o Tesouro cobre";
    },

    // ---- O crédito ----
    "credito-de-onde": (q) => { const b = peca(q, "lista"), i = q.b.indexOf(b); q.b.splice(i, 1, { t: "destaques", l: b.l.map((l) => [l.n, l.v]) }); q.b = q.b.filter((x) => x.t !== "rotulo"); },
    "credito-quanto-custa": (q) => {
      const [, todo, quando] = achar(q, /^(R\$ [\d,]+ bilhões) em (\d{4}), pela conta do próprio governo/); q.c = `${todo} em ${quando}, pela conta do próprio governo, que inclui uma parte que não é crédito`;
      aVista(q, peca(q, "lista"), /não são crédito/);
      const b = peca(q, "lista"), [pago, calado] = ["pago ou assumido pelo governo", "sem desembolso"], centavos = (v) => `R$\u00a0${v.toLocaleString("pt-BR", { minimumFractionDigits: 2 })}\u00a0bi`;
      b.l.forEach((l) => { const p = credito.programas.find(([n]) => n === l.n) ?? falta(q, `não há o programa "${l.n}"`); l.s = p[1] && p[2] ? `${centavos(p[1])} ${pago} · ${centavos(p[2])} ${calado}` : p[1] ? pago : calado; });
    },
    "credito-resumo": (q) => { const l = linha(q, peca(q, "numeros"), "Custo para o governo"); l.s = `${l.s}, com uma parte que não é crédito`; },
    "credito-fecho": (q) => trocar(q, /^É o custo que o governo calcula\./, "É o custo que o governo calcula, com uma parte que não é crédito."),
    "credito-mais-baixo": (q) => {
      const l = peca(q, "lista").l, k = l.findIndex((i) => /^Selic/.test(i.n)), n = (i) => Number(i.v.replace(/[^\d,]/g, "").replace(",", ".")), quantos = ["", "", "Os dois", "Os três", "Os quatro", "Os cinco"][k];
      if (!quantos || l.slice(0, k).some((i) => n(i) >= n(l[k]))) falta(q, "nem todo crédito com regra da lista está abaixo da Selic");
      trocar(q, /^O financiamento da casa própria e o crédito rural das pessoas ficam abaixo da Selic, o juro básico da economia\.$/, `${quantos} tipos de crédito com regra da lista ficam abaixo da Selic, o juro básico da economia.`);
    },
    "credito-mesma-coisa": (q) => { for (const l of peca(q, "lista").l) { const [, n] = achar(q, /^R\$\s(\d+)$/, l.v); l.s = `de banco público; os outros R$\u00a0${100 - Number(n)}, de banco privado`; } },

    // ---- A Defesa ----
    "defesa-resumo": (q) => respostaDosTres(q, 0),
    "defesa-quanto": (q) => depois(q, peca(q, "tabela"), nota(`Aqui está o que foi pago no ano. ${daDefesa}`)),
    "defesa-para-onde": (q) => depois(q, peca(q, "lista"), nota(`É o que o ministério pagou em ${ano}, com as pensões. ${daDefesa}`)),
    "defesa-custo-filhas": (q) => { const v = linha(q, peca(q, "numeros"), "Em um ano, com o 13º").v.replace(/bi$/, "bilhões"); trocar(q, /^É ([\d,]+ vezes) tudo o que/, `Os ${v} por ano são $1 tudo o que`); },
    "defesa-mudou": (q) => depois(q, peca(q, "anos"), nota("Os valores desta tela são os de cada ano, sem descontar a inflação.")),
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
