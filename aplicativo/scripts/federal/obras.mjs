// "As obras": as que têm dinheiro federal, quantas pararam, por quê e onde. Os números são os das páginas /obras e /obras/paradas (Painel de Obras Paralisadas do TCU).
import { repartir } from "../areas.mjs";

export default async function ({ lib, moedaCurta, moedaExtenso, nf }) {
  const { obrasEmAndamento, obrasNoBrasil, docObrasParadas, mesAno, dataBr, SEM_SETOR } = await lib("obras-paradas"), { NOMES_UF } = await lib("cidades"), n0 = (v) => nf(0).format(v), soma = (xs) => xs.reduce((s, x) => s + x, 0), cem = (v) => `R$\u00a0${v}`;
  const falta = (o) => { throw new Error(`obras: falta ${o}`); }, todas = (await obrasEmAndamento()) ?? falta("a lista de obras em andamento"), b = (await obrasNoBrasil()) ?? falta("a lista de obras paradas"), quando = mesAno(b.dataBase);
  // O total é o mesmo do Início (scripts/juntos.mjs).
  if (b.n !== (await docObrasParadas()).brasil.total[0] || b.n !== todas.paradas) falta("bater o total de obras paradas com o do Início");
  const fecha = (xs, total, nome) => (soma(xs) === total ? xs : falta(`fechar ${nome}: ${soma(xs)} e não ${total}`)), barra = (v, maior) => Math.max(1, Math.round((1000 * v) / maior) / 10), obras = (v) => `${n0(v)} ${v === 1 ? "obra" : "obras"}`, de100 = (v, total) => Math.round((100 * v) / total);
  const f = `Fonte: Tribunal de Contas da União (TCU), Painel de Obras Paralisadas, lista de ${quando}.`, lista = "Só entram as obras das nove bases que o TCU junta: Caixa, fundo da educação (FNDE), Funasa, Ministério da Saúde, DNIT, Codevasf, universidades, institutos federais e outras do Ministério da Educação. O TCU avisa que não confere esses dados.";
  const fora = "Obra paga só pela prefeitura ou pelo estado não está na lista.", velha = `A lista é uma fotografia de ${quando}. Uma obra parada pode ter voltado a andar, e uma que aparece andando pode ter parado.`;

  // ---- De que tipo são: os dez que mais custam, os outros somados e as que o TCU não classificou ----
  const TIPO = { Urbanismo: "Urbanismo, como ruas e praças", "Gestão Ambiental": "Meio ambiente", "Comércio e Serviços": "Comércio e serviços", "Desporto e Lazer": "Esporte e lazer" }, nomeTipo = (t) => TIPO[t] ?? t;
  const comTipo = todas.setor.filter((t) => t.nome !== SEM_SETOR).sort((x, y) => y.previsto - x.previsto), juntas = (xs, nome) => ({ nome, n: soma(xs.map((x) => x.n)), previsto: soma(xs.map((x) => x.previsto)) });
  const tipos = [...comTipo.slice(0, 10), juntas(comTipo.slice(10), "Outros tipos"), { ...(todas.setor.find((t) => t.nome === SEM_SETOR) ?? falta("as obras sem tipo")), nome: "Sem tipo na lista" }];
  fecha(tipos.map((t) => t.n), todas.n, "os tipos de obra");
  const tipo = (nome) => comTipo.find((t) => t.nome === nome) ?? falta(`o tipo ${nome}`), cara = comTipo[0], escolasEPostos = juntas([tipo("Educação"), tipo("Saúde")]);
  if (cara.nome !== "Transporte") falta("rever a frase sobre as obras mais caras");
  const pararam = comTipo.filter((t) => t.n >= 1000).sort((x, y) => y.paradas / y.n - x.paradas / x.n), parou = de100(b.n, todas.n);

  // ---- Por que pararam: o que o órgão informou, em palavras comuns ("tomador" é quem recebeu o dinheiro para fazer a obra) ----
  const MOTIVO = { "Contrato Rescindido": "O contrato com a empresa foi desfeito", "Dificuldade técnica do Tomador": "Dificuldade técnica da prefeitura ou do estado", "Dificuldade técnica da empresa executora": "Dificuldade técnica da empresa", "Abandono da empresa": "A empresa abandonou a obra", "Declarada paralisada por órgão federal": "Um órgão federal declarou a obra parada", "Fato ou evento não previsto": "Aconteceu algo que não estava previsto", "Discricionariedade do Gestor do Programa (Ministério)": "Decisão do ministério", "Discricionariedade do Gestor Público (Tomador)": "Decisão da prefeitura ou do estado", "Medidas Administrativas do Estado/Município": "Providências da prefeitura ou do estado", "Descumprimento de Contrato": "O contrato não foi cumprido", "Dificuldade financeira da empresa executora": "Dificuldade financeira da empresa", "Irregularidades na gestão anterior": "Irregularidades na gestão anterior" };
  const motivos = b.causa.map((c) => ({ n: MOTIVO[c.nome] ?? falta(`o nome simples do motivo "${c.nome}"`), q: c.n })), comMotivo = b.n - b.semCausa, outros = comMotivo - soma(motivos.map((m) => m.q));
  if (outros < 0) falta("fechar os motivos"); if (outros) motivos.push({ n: "Outros motivos", q: outros });

  // ---- Há quanto tempo, e o que houve com as da lista anterior ----
  const primeira = b.datas[0], tempo = b.desde, antigas = tempo.find((x) => x.nome === primeira) ?? falta("as obras paradas desde a primeira lista"); fecha(tempo.map((x) => x.n), b.n, "as datas");
  const tempo100 = repartir(100, tempo.map((x) => x.n)), FIM = { Cancelada: ["Foram canceladas", "foram canceladas"], Paralisada: ["Continuavam paradas", "continuavam paradas"], "Em execução": ["Voltaram a andar", "voltaram a andar"], "Concluída": ["Ficaram prontas", "ficaram prontas"], "Saiu da lista": ["Saíram da lista", "saíram da lista"] };
  const antes = b.destino ?? falta("o que houve com as obras da lista anterior"), fim = [...antes.situacoes].sort((x, y) => y[1] - x[1]), fim100 = repartir(100, fecha(fim.map(([, q]) => q), antes.total, "o que houve com as obras") && fim.map(([, q]) => q)), parte = (s) => fim100[fim.findIndex(([x]) => x === s)] ?? falta(`a situação ${s}`);
  if (fim.some(([s]) => !FIM[s]) || fim[0][0] !== "Cancelada") falta("rever as frases sobre o que houve com as obras");

  // ---- Onde estão e quem paga ----
  const estados = b.estados.map((e) => ({ ...e, de: todas.estados.find((x) => x.uf === e.uf)?.n ?? falta(`as obras de ${e.uf}`) })); fecha(estados.map((e) => e.n), b.n, "os estados");
  const NORTE_NORDESTE = new Set("AL BA CE MA PB PE PI RN SE AC AP AM PA RO RR TO".split(" ")), dali = estados.filter((e) => NORTE_NORDESTE.has(e.uf)), nne = de100(soma(dali.map((e) => e.n)), b.n), nneTodas = de100(soma(dali.map((e) => e.de)), fecha(estados.map((e) => e.de), todas.n, "as obras de cada estado") && todas.n);
  const PAGA = { "FNDE (Educação)": "Fundo da educação (FNDE)", DNIT: "DNIT, das estradas federais", Funasa: "Funasa, a Fundação Nacional de Saúde" }, pagam = [...b.quemPaga].sort((x, y) => y.n - x.n), resto = pagam.slice(10), quem = [...pagam.slice(0, 10).map((q) => ({ ...q, nome: PAGA[q.nome] ?? q.nome })), { ...juntas(resto), nome: `Outros ${resto.length} órgãos` }];
  fecha(quem.map((q) => q.n), b.n, "quem paga"); const fnde = pagam[0], caras = pagam.reduce((m, q) => (q.previsto > m.previsto ? q : m));
  if (nneTodas <= 50) falta("rever a frase sobre onde estão as obras"); if (!fnde.nome.startsWith("FNDE") || caras.nome !== "Ministério das Cidades") falta("rever as frases sobre quem paga");
  const tg = b.transferegov ?? falta("os convênios das obras paradas");

  return [
    { id: "obras-quantas", p: "Quantas obras ele paga?", no: "/obras/",
      r: [`<b>${obras(todas.n)}</b> ainda não terminadas tinham dinheiro federal em ${quando}, pela lista do <g tcu>TCU</g>. Juntas, devem custar ${moedaExtenso(todas.previsto)}.`],
      b: [{ t: "h", x: "Quanto custam, por tipo de obra" }, { t: "lista", l: tipos.map((t) => ({ n: nomeTipo(t.nome), v: moedaCurta(t.previsto), p: barra(t.previsto, tipos[0].previsto), s: obras(t.n) })) },
        { t: "p", x: `As de transporte são poucas e caras: ${cem(de100(cara.previsto, todas.previsto))} de cada ${cem(100)} da lista. As de educação e saúde são ${n0(escolasEPostos.n)}, e somam ${moedaExtenso(escolasEPostos.previsto)}.` }, { t: "p", x: "É o custo da obra inteira, que dura vários anos. Veja <r #/p/gasto-obras>quanto o governo federal põe em obras e equipamentos por ano</r>." }],
      m: [lista, `O valor é o previsto no contrato quando a lista foi feita. Até ${quando}, ${moedaExtenso(todas.liberado)} já tinham sido liberados.`], nd: [fora, "O valor previsto não é o custo final, e a obra pode ter também dinheiro da prefeitura ou do estado, que não aparece."], f },
    { id: "obras-paradas", p: "Quantas estão paradas?", no: "/obras/paradas/",
      r: [`<b>${obras(b.n)}</b> com dinheiro federal estavam paradas em ${quando}. São ${parou} de cada 100 da lista do <g tcu>TCU</g>.`],
      b: [{ t: "numeros", l: [{ n: "Custariam", v: moedaCurta(b.previsto), s: "o valor previsto, somado" }, { n: "Já receberam", v: moedaCurta(b.liberado), s: "do governo federal" }] }, { t: "h", x: "De cada 100 obras, quantas pararam" }, { t: "lista", l: pararam.map((t) => ({ n: nomeTipo(t.nome), v: `${de100(t.paradas, t.n)} de 100`, p: barra(t.paradas, t.n), s: `${n0(t.paradas)} paradas, de ${n0(t.n)}` })) },
        { t: "p", x: `Parada não quer dizer perdida. Em ${n0(b.repactuar.n)} delas, a prefeitura ou o estado disse que quer retomar a obra pelo <g pacto-retomada>Pacto de retomada</g>.` }, { t: "p", x: `E nem todo o dinheiro foi gasto. Em ${n0(tg.n)} obras paradas, ${moedaExtenso(tg.naConta)} ainda estavam na conta da obra em ${dataBr(tg.data)}.` }],
      m: [lista, "Por tipo, estão só os que têm mais de mil obras na lista.", "O dinheiro na conta é o dos convênios que o site conseguiu achar no Transferegov, o sistema do governo federal. Inclui a parte da prefeitura ou do estado e o que o dinheiro rendeu."], nd: [fora, velha, "Dinheiro liberado para obra parada não é dinheiro perdido: parte virou obra que ainda pode ser terminada, e parte pode ser devolvida."], f: `Fontes: TCU, Painel de Obras Paralisadas, lista de ${quando}, e Transferegov.` },
    { id: "obras-por-que", p: "Por que pararam?", no: "/obras/paradas/#limites",
      r: [`De cada 100 obras paradas, <b>${de100(b.semCausa, b.n)} não têm o motivo</b> na lista do TCU de ${quando}.`],
      b: [{ t: "h", x: `O que os órgãos informaram das outras ${n0(comMotivo)}` }, { t: "lista", l: motivos.map((m) => ({ n: m.n, v: n0(m.q), p: barra(m.q, motivos[0].q) })) }, { t: "p", x: "Quem informa o motivo é o órgão que acompanha a obra, e não o TCU. Muitas vezes esse campo fica vazio." }],
      m: [lista, "Os nomes dos motivos foram trocados por palavras mais simples. Na maior parte das vezes, \"prefeitura ou estado\" é o que a lista chama de \"tomador\": quem recebeu o dinheiro para fazer a obra."], nd: ["O motivo é a versão de quem informou. A lista não traz prova nem aponta culpado."], f },
    { id: "obras-tempo", p: "Há quanto tempo estão paradas?", no: "/obras/paradas/#tempo",
      r: [`<b>${obras(antigas.n)}</b> já estavam paradas em ${mesAno(primeira)}, na lista mais antiga do TCU, e continuavam assim em ${quando}.`],
      b: [{ t: "h", x: "Desde que lista cada obra aparece parada" }, { t: "partes", l: tempo.map((x, i) => ({ n: `${mesAno(x.nome).charAt(0).toUpperCase()}${mesAno(x.nome).slice(1)}${x.nome === primeira ? " ou antes" : ""}`, v: n0(x.n), p: tempo100[i], s: `${moedaCurta(x.previsto)} previstos` })) }, { t: "p", x: "O TCU publica uma lista por ano. Uma obra que voltou a andar e parou de novo conta a partir da última vez." }],
      m: [lista, "Nenhuma das bases diz o dia em que a obra parou. O que dá para saber é desde qual lista ela aparece parada, sem interrupção."], nd: [velha], f: `Fonte: Tribunal de Contas da União (TCU), Painel de Obras Paralisadas, listas de ${mesAno(primeira)} a ${quando}.` },
    { id: "obras-lista-anterior", p: `O que houve com as paradas de ${antes.de.slice(0, 4)}?`, no: "/obras/paradas/#antes",
      r: [`De cada 100 que estavam paradas em ${mesAno(antes.de)}, <b>${parte("Cancelada")} foram canceladas</b> em um ano, e ${parte("Concluída")} ficaram prontas.`],
      b: [{ t: "partes", l: fim.map(([s, q], i) => ({ n: FIM[s][0], v: n0(q), p: fim100[i] })) }, { t: "p", x: `Eram ${n0(antes.total)} obras paradas em ${mesAno(antes.de)}, e ${n0(b.n)} em ${quando}. Boa parte da queda é de obra cancelada, e não de obra pronta. O TCU avisa que as bases e os critérios também mudam de uma lista para outra.` }, { t: "p", x: "Obra cancelada não é obra entregue. Parte do dinheiro pode ter de ser devolvida." }],
      m: [lista, `Das ${n0(b.n)} paradas em ${quando}, ${n0(fim.find(([s]) => s === "Paralisada")[1])} já estavam paradas um ano antes. As outras pararam depois, ou entraram na lista depois.`], nd: ["O próprio TCU avisa que comparar datas exige cuidado. Parte da queda pode ser mudança de critério, e não da obra."], f: `Fonte: Tribunal de Contas da União (TCU), Painel de Obras Paralisadas, listas de ${mesAno(antes.de)} e ${quando}.` },
    { id: "obras-onde", p: "Em que estados estão as paradas?", no: "/obras/paradas/#estados",
      r: [`De cada 100 obras paradas, <b>${nne} ficam no Nordeste e no Norte</b>, pela lista do TCU de ${quando}.`],
      b: [{ t: "lista", l: estados.map((e) => ({ n: NOMES_UF[e.uf], v: n0(e.n), p: barra(e.n, estados[0].n), s: `de ${obras(e.de)} na lista. As paradas custariam ${moedaCurta(e.previsto)}` })) }, { t: "p", x: `O Nordeste e o Norte também têm a maior parte das obras: ${nneTodas} de cada 100 da lista, paradas ou não.` }, { t: "p", x: `As obras paradas estão em ${n0(b.cidadesComObra)} cidades. Outras ${n0(b.semCidade.n)} aparecem só com o estado, como as de estradas federais.` }],
      m: [lista, "Junto do nome de cada estado está o número de obras paradas. Embaixo, quantas obras com dinheiro federal ele tem na lista, paradas ou não, e quanto custariam as paradas."], nd: [fora, velha], f },
    { id: "obras-quem-paga", p: "Quem paga as obras paradas?", no: "/obras/paradas/#quem-paga",
      r: [`De cada 100 obras paradas, <b>${de100(fnde.n, b.n)} são pagas pelo fundo da educação</b>, o FNDE: escolas, creches e quadras. É a lista de ${quando}.`],
      b: [{ t: "lista", l: quem.map((q) => ({ n: q.nome, v: n0(q.n), p: barra(q.n, quem[0].n), s: `custariam ${moedaCurta(q.previsto)}` })) }, { t: "p", x: `As mais caras, somadas, são as do Ministério das Cidades, como ruas, drenagem e esgoto: ${moedaExtenso(caras.previsto)}.` }, { t: "p", x: "Quem paga é o ministério ou o fundo que manda o dinheiro. Quem faz a obra, quase sempre, é a prefeitura ou o estado, que contrata a empresa." }],
      m: [lista], nd: [fora, velha], f },
  ];
}
