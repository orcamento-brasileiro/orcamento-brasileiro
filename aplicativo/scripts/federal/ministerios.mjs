// Os ministérios. O gasto vem das linhas da pilha (Portal da Transparência), com os grupos das páginas /orgaos (orgao-grupos.ts); o dinheiro de pessoal, da análise
// /analises/folha-ministerios (analises/folha-ministerios/resultados.json), que já tirou as contas que não são de nenhum ministério.
import { repartir } from "../areas.mjs";

// O nome como a pessoa conhece. Quem não está aqui fica com o nome da página do site.
const NOMES = {
  13000: "Justiça Militar", 24000: "Ciência e Tecnologia", 28000: "Indústria e Comércio", 33000: "Previdência", 37000: "Controladoria-Geral (CGU)", 40000: "Trabalho", 44000: "Meio Ambiente",
  46000: "Gestão", 47000: "Planejamento", 49000: "Desenvolvimento Agrário", 53000: "Desenvolvimento Regional", 55000: "Desenvolvimento Social", 63000: "Advocacia-Geral (AGU)", 69000: "Empreendedorismo", 22000: "Agricultura",
  30000: "Justiça e Segurança Pública", 81000: "Direitos Humanos", 20000: "Presidência", 25201: "Banco Central", 58000: "Pesca",
};
const FONTE = "Controladoria-Geral da União, Portal da Transparência, orçamento da despesa de";

export default async function ({ lib, ler, moedaCurta, moedaExtenso, nf, ano, linhas, gasto, total }) {
  const { contasDe, gruposDe, perfilDe, nomeCurto } = await lib("orgao-simples"), { rs, rsInteiro, biTexto, biCurto, porExtenso } = await lib("analise-folha");
  const soma = (x) => x.reduce((a, b) => a + b, 0), cem = (v, de = total) => (100 * v) / de;
  const juntar = (x) => new Intl.ListFormat("pt-BR").format(x);

  // ---- O gasto de cada órgão, na conta da pilha: o que já foi reservado para pagar, sem a dívida trocada. As funções do site leem a coluna do que foi pago, e aqui ela dá lugar a essa. ----
  const naConta = (a) => {
    const d = ler(`site/public/data/explorer/${a}.json`), sub = d.colunas.indexOf("subfuncao");
    return { ...d, colunas: d.colunas.map((c) => ({ realizado: "pago", empenhado: "realizado" })[c] ?? c), linhas: d.linhas.filter((l) => !["841", "842"].includes(l[sub])) };
  };
  const doc = naConta(ano), nome = (cod) => NOMES[cod] ?? nomeCurto(cod, doc.dims.orgao[cod]);
  const contas = Object.keys(doc.dims.orgao).map((cod) => ({ cod, oficial: doc.dims.orgao[cod], nome: nome(cod), c: contasDe(doc, cod) })).map((o) => ({ ...o, v: o.c.pago }));
  const orgaos = contas.filter((o) => o.v >= 1e6).sort((a, b) => b.v - a.v), ministerios = orgaos.filter((o) => /^Ministério/.test(o.oficial));
  if (Math.abs(soma(orgaos.map((o) => o.v)) - total) > 1e7 || Math.abs(soma(linhas.map((l) => l.v)) - total) > 1e7) throw new Error("os órgãos não somam o gasto do ano");
  const fatias = (o) => { const g = gruposDe(o.c, doc, perfilDe(o.cod)), n = repartir(100, g.map((x) => x.v)); return g.map((x, i) => ({ ...x, n: n[i] })); };
  const o = (cod) => orgaos.find((x) => x.cod === cod) ?? (() => { throw new Error(`falta o órgão ${cod}`); })();
  // Duas contas do mesmo tamanho aparecem juntas: na Defesa, os militares na ativa e os da reserva levam quase o mesmo, e em /defesa a ordem é a outra.
  const maior = (x) => { const [a, b] = fatias(x).filter((f) => !f.resto); return !a?.n ? undefined : a.n === b?.n ? `${a.nome}: R$\u00a0${a.n} de cada R$\u00a0100. ${b.nome}: também R$\u00a0${b.n}` : `${a.nome}: R$\u00a0${a.n} de cada R$\u00a0100`; };
  const partes = (x) => ({ t: "partes", l: fatias(x).filter((f) => f.n > 0).map((f) => ({ n: f.nome === "Salários e aposentadorias" ? "Salários e aposentadorias dos servidores" : f.nome, v: `R$\u00a0${f.n}`, p: f.n })) });
  const fazenda = o("25000"), previdencia = o("33000"), presidencia = o("20000"), dois = Math.round(cem(fazenda.v + previdencia.v)), inss = fatias(previdencia)[0], juros = fatias(fazenda).find((f) => /^Juros/.test(f.nome)), repasses = fatias(fazenda).find((f) => /^Repasses/.test(f.nome));
  if (!/INSS/.test(inss.nome) || !juros || !repasses) throw new Error("os grupos da Fazenda ou da Previdência mudaram");
  const casaPropria = soma(fazenda.c.linhas.filter((l) => l.acao === "00Q3").map((l) => l.pago)), receita = soma(fazenda.c.linhas.filter((l) => l.uo === "25103").map((l) => l.pago)), restoDaFazenda = fatias(fazenda).find((f) => f.resto).v;
  if (!(casaPropria > restoDaFazenda / 4 && receita > 0 && casaPropria > receita)) throw new Error("as dívidas antigas da casa própria não são mais a maior conta do resto da Fazenda: reveja o texto");
  if (orgaos[0] !== fazenda || orgaos[1] !== previdencia) throw new Error("a Fazenda e a Previdência não são mais as maiores: reveja o texto");
  if (ano !== 2025) throw new Error("o dinheiro para o Banco Central e o prejuízo de que ano ele cobre: reveja a nota de ministerios-fazenda");

  // ---- O ministério e a área com o nome dele: a diferença são os aposentados, que na pilha são outra área, e o salário-educação, que vai para estados e cidades ----
  const saude = o("36000"), educacao = o("26000"), doOrgao = (cod, serve) => soma(linhas.filter((l) => l.orgao === cod && serve(l)).map((l) => l.v)), aposentadosDe = (cod) => doOrgao(cod, (l) => l.area === "09");
  if (Math.abs(saude.v - gasto["10"] - aposentadosDe("36000")) > 5e8 || Math.abs(educacao.v - gasto["12"] - aposentadosDe("26000") - doOrgao("26000", (l) => l.acao === "0369")) > 5e8) throw new Error("a diferença entre o ministério e a área mudou: reveja o texto de ministerios-quanto");

  // ---- A Presidência, com os empréstimos que passaram a sair dela ----
  const emprestimos = fatias(presidencia).filter((f) => /^Empréstimos/.test(f.nome)), noAnoAntes = contasDe(naConta(ano - 1), "20000").pago, semEles = presidencia.v - soma(emprestimos.map((f) => f.v)), emprestado = soma(emprestimos.map((f) => f.n));
  const col = (n) => doc.colunas.indexOf(n), pagoDaPresidencia = soma(doc.linhas.filter((l) => l[col("orgao")] === "20000").map((l) => l[col("pago")]));
  if (!(emprestado > 60)) throw new Error("os empréstimos não são mais a maior parte da Presidência: reveja o texto");

  // ---- A metade menor dos ministérios ----
  const menores = ministerios.slice(-Math.floor(ministerios.length / 2)), somaMenores = soma(menores.map((x) => x.v));

  // ---- O dinheiro de pessoal, da análise: o que foi pago no ano, sem a contribuição que o governo paga a si mesmo ----
  const folha = ler("analises/folha-ministerios/resultados.json"), { painel: p } = folha;
  if (folha.ano !== ano) throw new Error(`a análise da folha é de ${folha.ano}`);
  const daConta = { central: ["Conta única de aposentados", "Aposentados e pensionistas de vários ministérios"], ex_territorios: ["Antigos territórios e antigo DF", "Servidores do Amapá, de Roraima, de Rondônia e do Acre, de quando eram do governo federal, e do Rio, de quando era a capital"], fcdf: ["Fundo do Distrito Federal", "Polícia, bombeiros, saúde e educação de Brasília"] };
  const mudou = folha.orgaos.filter((x) => x.grupo === "mudou"), comparaveis = folha.orgaos.filter((x) => x.grupo === "comparavel").sort((a, b) => b.fora - a.fora), pequenos = folha.orgaos.filter((x) => x.grupo === "pequeno");
  const pessoal = [
    ...folha.orgaos.map((x) => ({ n: nome(x.cod), bi: x.total_bi, s: x.grupo === "mudou" ? "Boa parte dos aposentados está na conta única" : x.grupo === "pequeno" ? undefined : `${rsInteiro(x.fora)} de cada R$ 100 para quem já saiu` })),
    ...folha.contas.map((x) => ({ n: daConta[x.id][0], bi: x.total_bi, s: daConta[x.id][1] })),
  ].sort((a, b) => b.bi - a.bi);
  if (Math.abs(soma(pessoal.map((x) => x.bi)) - p.pessoal_bi) > 0.1) throw new Error("os órgãos da análise não somam o total de pessoal");
  const [um, outro] = pessoal, metade = comparaveis.filter((x) => x.fora > 0.5), central = folha.contas.find((x) => x.id === "central"), daFazenda = mudou.find((x) => x.cod === "25000"), fonteFolha = `Fonte: ${FONTE} ${ano}, só o gasto com pessoal. Conta nossa, com o método publicado na análise do site.`;

  // "R$ 29" não se separa no fim da linha.
  const colar = (qs) => JSON.parse(JSON.stringify(qs).replace(/R\$ (?=\d)/g, "R$\u00a0"));

  return colar([{
    id: "ministerios-quanto", p: "Quanto cada ministério gasta?", no: "/orgaos/",
    r: [`De cada R$ 100 que o governo federal gastou em ${ano}, <b>R$ ${dois} foram de dois ministérios</b>: o da Fazenda e o da Previdência.`],
    b: [
      { t: "h", x: `O gasto de cada um em ${ano} e a maior conta dele` },
      { t: "lista", l: orgaos.map((x) => ({ n: x.nome, v: moedaCurta(x.v), p: Math.round((1000 * x.v) / orgaos[0].v) / 10, s: maior(x) })) },
      { t: "p", x: `São ${ministerios.length} ministérios e mais ${orgaos.length - ministerios.length} órgãos com orçamento próprio: ${juntar(orgaos.filter((x) => !ministerios.includes(x)).map((x) => x.nome))}. Juntos, eles somam os ${moedaExtenso(total)} do ano.` },
      { t: "p", x: "Gastar mais não quer dizer ser mais importante. Alguns ministérios pagam contas do país inteiro: <r #/p/ministerios-fazenda>por que a Fazenda e a Previdência são tão grandes?</r>" },
      { t: "p", x: `O ministério e a área com o nome dele não são a mesma conta. O Ministério da Saúde gastou ${moedaExtenso(saude.v)}, e a área da saúde, ${moedaExtenso(gasto["10"])}: a diferença são os aposentados do ministério, que nas outras telas ficam em Aposentadorias. Na educação, são ${moedaExtenso(educacao.v)} e ${moedaExtenso(gasto["12"])}: no ministério entram também o salário-educação, que vai para estados e cidades, e os aposentados.` },
    ],
    m: ["É o dinheiro já reservado para pagar cada gasto no ano, sem a dívida antiga trocada por dívida nova. As páginas do site fazem outra conta: mostram o limite de cada ministério e o que já foi pago, e na Fazenda entra também a dívida trocada.", "Embaixo de cada nome está o maior grupo de gastos do ministério, sem contar a administração. A Casa Civil e as outras pastas ligadas ao presidente estão dentro da Presidência."],
    nd: ["Não inclui o Congresso, a Justiça e o Ministério Público, que têm orçamento próprio e não estão nesta conta."],
    f: `Fonte: ${FONTE} ${ano}.`,
  }, {
    id: "ministerios-fazenda", p: "Por que a Fazenda e a Previdência são tão grandes?", no: "/orgaos/25000/",
    r: [`De cada R$ 100 da Previdência em ${ano}, <b>R$ ${inss.n} foram benefícios do INSS</b>.`, `As duas pagam contas do país inteiro. Na Fazenda, R$ ${juros.n + repasses.n} de cada R$ 100 foram para a dívida, os estados e as cidades.`],
    c: "Porque pagam contas do país inteiro: os benefícios do INSS, a dívida e a parte dos estados e das cidades",
    b: [
      { t: "h", x: `Para onde foram R$ 100 da Fazenda em ${ano}` }, partes(fazenda),
      { t: "p", x: `A Fazenda gastou ${moedaExtenso(fazenda.v)}. Ela paga os <r #/cap/juros>juros</r> da dívida do governo federal inteiro.` },
      { t: "p", x: "E é por ela que passa a parte dos impostos federais que a Constituição manda dividir com os estados e as cidades." },
      { t: "p", x: `Em “Administração e outros”, a maior conta são dívidas antigas da casa própria: ${moedaExtenso(casaPropria)} reservados no ano. Em <r #/p/credito-quanto-custa>Quanto o crédito com regra custa ao governo?</r>, a conta delas é feita de outro jeito e dá menos. A Receita Federal, que cobra os impostos, gastou ${moedaExtenso(receita)} e também está ali.` },
      { t: "h", x: `Para onde foram R$ 100 da Previdência em ${ano}` }, partes(previdencia),
      { t: "p", x: `A Previdência gastou ${moedaExtenso(previdencia.v)}. Quase tudo são <r #/cap/aposentados>aposentadorias, pensões e auxílios</r>, na maior parte de quem trabalhou no setor privado ou por conta própria.` },
    ],
    m: ["A Fazenda também guarda o fundo que paga a polícia e parte da saúde e das escolas do Distrito Federal. Não entra a dívida antiga trocada por dívida nova, que só muda de data. É o dinheiro já reservado para pagar no ano. A página da Fazenda no site mostra o que foi pago, com a dívida trocada.", `O que foi para o Banco Central em ${ano} cobre um prejuízo de anos anteriores. O de ${ano} saiu da reserva do próprio banco: veja <r #/p/bc-destino>para onde vai o lucro, e quem cobre o prejuízo</r>.`, "A divisão dos impostos com estados e cidades está nos artigos 157 a 159 da Constituição."],
    f: `Fonte: ${FONTE} ${ano}.`,
  }, {
    id: "ministerios-presidencia", p: "Por que a Presidência gasta tanto?", no: "/orgaos/20000/",
    r: [`De cada R$ 100 da Presidência em ${ano}, <b>R$ ${emprestado} foram empréstimos</b> para moradia e obras, e não o dia a dia do palácio.`],
    b: [
      { t: "h", x: `Para onde foram R$ 100 da Presidência em ${ano}` }, partes(presidencia),
      { t: "p", x: `O total foi de ${moedaExtenso(presidencia.v)}. Em ${ano - 1}, tinha sido de ${moedaExtenso(noAnoAntes)}. Desde ${ano}, passam por ela empréstimos que antes não apareciam lá. Quem pega o dinheiro tem de devolver.` },
      { t: "p", x: `Sem os empréstimos, a Presidência gastou ${moedaExtenso(semEles)}. Nesse valor estão também a Abin, que é o serviço de inteligência, e a EBC, da TV Brasil.` },
    ],
    m: [`É o dinheiro já reservado para pagar. Até o fim de ${ano}, ${moedaExtenso(pagoDaPresidencia)} tinham sido pagos, e é esse o número do ano na página da Presidência no site. A comparação com ${ano - 1} não desconta a inflação.`, "Os empréstimos do Minha Casa, Minha Vida saem do Fundo Social, que recebe dinheiro do petróleo."],
    f: `Fonte: ${FONTE} ${ano - 1} e ${ano}.`,
  }, {
    id: "ministerios-pequenos", p: "Quanto gastam os ministérios menores?", no: "/orgaos/",
    r: [`<b>${moedaExtenso(somaMenores)} em ${ano}</b>, somando os ${menores.length} menores dos ${ministerios.length} ministérios. É R$ ${nf(2).format(cem(somaMenores))} de cada R$ 100 do governo federal.`],
    b: [
      { t: "lista", l: menores.map((x) => ({ n: x.nome, v: moedaCurta(x.v), p: Math.round((1000 * x.v) / menores[0].v) / 10, s: maior(x) })) },
      { t: "p", x: `O maior deles, ${menores[0].nome}, gastou ${moedaExtenso(menores[0].v)}. Só a Previdência gastou mais de ${Math.floor(previdencia.v / somaMenores)} vezes o que esses ${menores.length} gastaram juntos.` },
    ],
    m: [`O governo federal gastou ${moedaExtenso(total)} em ${ano}. A lista é a metade menor dos ministérios, pelo que cada um gastou no ano, com a maior conta de cada um embaixo do nome.`],
    nd: ["Não é quanto se economizaria juntando ministérios. Os programas, os empréstimos e os servidores de cada um não somem quando ele muda de nome ou de lugar."],
    f: `Fonte: ${FONTE} ${ano}.`,
  }, {
    id: "ministerios-pessoal", p: "Quanto cada ministério gasta com pessoal?", no: "/analises/folha-ministerios/",
    r: [`De cada R$ 100 pagos a servidores e aposentados em ${ano}, <b>R$ ${Math.round((100 * (um.bi + outro.bi)) / p.pessoal_bi)} foram da ${um.n} e da ${outro.n}</b>.`, "Entram os militares e as pensões. Os aposentados do INSS não."],
    b: [
      { t: "lista", l: pessoal.map((x) => ({ n: x.n, v: biCurto(x.bi), p: Math.round((1000 * x.bi) / um.bi) / 10, s: x.s })) },
      { t: "p", x: `A lista soma ${biTexto(p.pessoal_bi)}. “Quem já saiu” são os aposentados, os militares da reserva e as pessoas que recebem pensão.` },
      { t: "p", x: `Na Educação, estão os professores e técnicos das universidades e dos institutos federais, e os hospitais universitários. Na Defesa, as três Forças.` },
      { t: "p", x: "Três contas aparecem separadas porque não são de nenhum ministério, embora o orçamento as guarde dentro da Gestão e da Fazenda." },
    ],
    m: [`É o que foi pago em ${ano}. Não entram ${biTexto(p.patronal_bi)} que o governo paga a si mesmo como contribuição de empregador, nem o Congresso, a Justiça e o Ministério Público.`],
    nd: ["Não diz quantas pessoas trabalham em cada ministério: a folha publicada não fecha com o orçamento de cada um."],
    f: fonteFolha,
  }, {
    id: "ministerios-aposentados", p: "Onde o aposentado pesa mais do que quem trabalha?", no: "/analises/folha-ministerios/",
    r: [`<b>${metade.length} dos ${comparaveis.length} órgãos</b> que dá para comparar gastaram mais em ${ano} com quem já saiu do que com quem trabalha.`],
    b: [
      { t: "h", x: `De cada R$ 100 pagos com pessoal em ${ano}, quanto foi para quem já saiu` },
      { t: "lista", l: comparaveis.map((x) => ({ n: nome(x.cod), v: rs(x.fora), p: Math.round(1000 * x.fora) / 10 })) },
      { t: "p", x: `${mudou.length === 4 ? "Quatro" : mudou.length} ficaram fora da lista: ${juntar(mudou.map((x) => nome(x.cod)))}. Desde ${ano}, boa parte dos aposentados deles recebe por uma conta única, que pagou ${biTexto(central.total_bi)}. Na Fazenda, por exemplo, a parte de quem já saiu passou de ${rs(daFazenda.antes.fora)} em ${daFazenda.antes.ano} para ${rs(daFazenda.fora)} em ${ano}: as pessoas continuam recebendo, mas por outra conta.` },
      { t: "p", x: `No governo inteiro, são ${rsInteiro(p.fora)} de cada R$ 100: ${rsInteiro(p.apos)} para aposentados e militares da reserva e ${rsInteiro(p.pens)} para pensionistas.` },
    ],
    m: [`Também ficaram fora ${porExtenso(pequenos.length)} órgãos novos ou pequenos, quase todos com menos de R$ 100 milhões de pessoal no ano.`, "“Quem já saiu” são os aposentados, os militares da reserva e reformados e os pensionistas."],
    nd: ["Não mostra se é muito ou pouco. Um órgão antigo tem mais aposentados do que um que nasceu há poucos anos."],
    f: fonteFolha,
  }]);
}
