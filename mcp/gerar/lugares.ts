/**
 * Monta os arquivos do MCP a partir das funções do site (ver ../gerar.mjs).
 *
 * Os nomes dos campos são lidos por uma IA, então dizem o que são e em que unidade: "_pct" é porcentagem (0 a 100),
 * "por_morador" é R$ por morador, e os valores em dinheiro são R$ do próprio ano, sem correção pela inflação.
 */
import { avisosDe, type Motivo } from "../../site/src/lib/avisos";
import { capagDe } from "../../site/src/lib/capag";
import { caminhoCidade, caminhoEstado, docCidades, docEstados, funcoesDa, medianaDa, NOMES_UF, subfuncoesDa, type Cidade } from "../../site/src/lib/cidades";
import { balancoDe, contasDe, naturezaDe, parcialDe, type Esfera } from "../../site/src/lib/contas";
import { dividaDe, LIMITES } from "../../site/src/lib/divida";
import { fundoNoAno } from "../../site/src/lib/ficha";
import { emendasDe, homicidiosDe, idebDe, internacoesDe, irMoradoresDe, mortalidadeDe, porAlunoDe, porAlunoEstado, saneamentoDe } from "../../site/src/lib/indicadores";
import { separouOrigem } from "../../site/src/lib/origem-receita";
import { LIMITES_PESSOAL, pessoalDe } from "../../site/src/lib/pessoal";
import { saiuVoltou } from "../../site/src/lib/saiu-voltou";
import { INDICADORES, indicador, type IdIndicador } from "../src/indicadores";
import { normal, pagina, type Linha } from "../src/lugares";

const SITE = "https://orcamento.com.br";

const arqAreas = import.meta.glob<Record<Esfera, Record<string, Record<string, number>>>>("../../site/public/data/mapa/areas/*.json", { eager: true, import: "default" });
const areasAno = new Map(Object.entries(arqAreas).map(([k, v]) => [Number(k.match(/(\d{4})\.json$/)![1]), v]));
const arqPop = import.meta.glob<{ fonte: string; anos: Record<string, Record<string, number>> }>("../../site/public/data/indicadores/populacao.json", { eager: true, import: "default" });
const populacao = Object.values(arqPop)[0];
const arqIpca = import.meta.glob<{ base: number; fonte: string; fatores: Record<string, number> }>("../../site/public/data/mapa/ipca.json", { eager: true, import: "default" });
const ipca = Object.values(arqIpca)[0];

const reais = Math.round;
const casas = (v: number, n = 1) => Math.round(v * 10 ** n) / 10 ** n;
const pct = (v: number | null | undefined, n = 1) => (v === null || v === undefined ? null : casas(v * 100, n));
const ou = <T, R>(v: T | null | undefined, f: (v: T) => R): R | null => (v === null || v === undefined ? null : f(v));
/** Tira os campos nulos: "não tem o dado" fica fora do arquivo, e a IA não lê um null como zero. */
function limpar<T>(o: T): T {
  if (Array.isArray(o)) return o.map(limpar) as T;
  if (o && typeof o === "object") {
    return Object.fromEntries(Object.entries(o).filter(([, v]) => v !== null && v !== undefined).map(([k, v]) => [k, limpar(v)])) as T;
  }
  return o;
}

const motivoTexto = (ano: number, m: Motivo): string => {
  const de = (q: string) => (q === "as duas" ? "a despesa e a receita" : `a ${q}`);
  if (m.tipo === "falta") return `Falta a prestação de contas de ${ano}.`;
  if (m.tipo === "repetido") return `Em ${ano}, ${de(m.qual)} repete exatamente o valor de ${ano - 1}: pode ser erro na declaração.`;
  if (m.tipo === "diferenca") return `Em ${ano}, a despesa e a receita declaradas diferem em mais de 30%: pode ser erro na declaração.`;
  return `Em ${ano}, ${de(m.qual)} está muito fora do normal deste lugar (cerca de ${casas(m.vezes, 1)} vezes): provável erro na declaração.`;
};

async function montar(c: Cidade, esfera: Esfera) {
  const doc = esfera === "uf" ? docEstados! : docCidades!;
  const ehDF = c.ibge === 53;
  const estado = esfera === "uf";
  const ano = c.ano!;
  const total = c.total?.[0] ?? 0;
  const [contas, natureza, balanco, parcial, sv] = await Promise.all([
    contasDe(c, esfera), naturezaDe(c, esfera), balancoDe(c, esfera), parcialDe(c, esfera), saiuVoltou(esfera, estado ? c.uf : String(c.ibge)),
  ]);
  const divida = dividaDe(c.ibge, esfera), pessoal = pessoalDe(c.ibge, esfera), capag = capagDe(c, esfera);
  const ideb = estado ? null : idebDe(c);
  const aluno = estado ? porAlunoEstado(c, docEstados!.cidades) : porAlunoDe(c);
  const mort = mortalidadeDe(c, esfera), hom = homicidiosDe(c, esfera), san = saneamentoDe(c, esfera);
  const em = emendasDe(c, esfera), ir = irMoradoresDe(c, esfera), inter = estado ? null : internacoesDe(c);
  const avisos = avisosDe(c.ibge, esfera);

  /** Faculdade ou bolsa de ensino superior paga pela prefeitura: entra no gasto por aluno do site sem ser da rede. */
  const superior = estado ? 0 : c.s?.["12.364"] ?? 0;

  // ---- avisos
  const textos: string[] = [];
  /** Anos em que a despesa ou a receita tem cara de erro de declaração: fora dos rankings. */
  const suspeitos = new Set<number>();
  /** Anos em que a despesa e a receita não batem: ficam nos rankings, com aviso. */
  const naoBatem = new Set<number>();
  for (const a of avisos) {
    if (a.tipo === "minimo") {
      textos.push(`Em ${a.ano}, o governo daqui declarou aplicar ${casas(a.aplicado)}% da receita de impostos em ${a.area === "saude" ? "saúde" : "educação"}; o mínimo da Constituição é ${a.minimo}%.`);
      continue;
    }
    for (const x of a.anos) {
      for (const m of x.motivos) {
        textos.push(motivoTexto(x.ano, m));
        if (m.tipo === "escala" || m.tipo === "repetido") suspeitos.add(x.ano);
        if (m.tipo === "diferenca") naoBatem.add(x.ano);
      }
    }
  }
  if (ano < Math.max(...doc.anos)) textos.push(`As contas mais recentes entregues ao Tesouro são de ${ano}; a maioria dos lugares já entregou ${Math.max(...doc.anos)}.`);

  // O que a União paga direto no Distrito Federal não está na conta dele (site/src/lib/fundo-df.ts).
  const fundo = ehDF ? fundoNoAno(ano, contas) : null;
  if (fundo && !fundo.dentro) textos.push(`O gasto do Distrito Federal em saúde, educação e segurança não inclui o que a União paga direto pelo Fundo Constitucional do DF, por isso parece menor do que é. Em ${ano}, o fundo pagou mais ${reais(fundo.saude).toLocaleString("pt-BR")} reais de saúde e ${reais(fundo.educacao).toLocaleString("pt-BR")} reais de educação. ${fundo.aposentados
    ? `Desse dinheiro, ${reais(fundo.aposentados.saude).toLocaleString("pt-BR")} reais na saúde e ${reais(fundo.aposentados.educacao).toLocaleString("pt-BR")} reais na educação pagaram aposentados e pensionistas, que nas contas do Distrito Federal ficam na previdência: tire essa parte antes de comparar com um estado.`
    : "Uma parte desse dinheiro paga aposentados e pensionistas, então não some os dois para comparar com um estado."}`);

  if (c.repasse) textos.push(`O gasto e a receita não incluem ${reais(c.repasse[0]).toLocaleString("pt-BR")} reais de ICMS e IPVA que o governo do estado arrecadou em ${ano} e repassou às prefeituras: por lei, essa parte é delas. Na conta entregue ao Tesouro, o estado declara esse repasse como gasto, por isso o total de lá é maior.`);

  // ---- histórico: total e por área, em R$ de cada ano, e o total corrigido
  const anosHist = Object.keys(c.hist ?? {}).map(Number).sort();
  const historico = anosHist.map((a) => ({
    ano: a, moradores: populacao?.anos[String(a)]?.[String(c.ibge)], gasto_total: reais(c.hist![String(a)]),
    gasto_total_corrigido: ou(ipca?.fatores[String(a)], (f) => reais(c.hist![String(a)] * f)),
    areas: Object.fromEntries(Object.entries(areasAno.get(a)?.[esfera]?.[String(c.ibge)] ?? {}).filter(([, v]) => v > 0).map(([cod, v]) => [doc.funcoes[cod] ?? cod, reais(v)])),
    areas_corrigidas: ou(ipca?.fatores[String(a)], (f) => Object.fromEntries(Object.entries(areasAno.get(a)?.[esfera]?.[String(c.ibge)] ?? {}).filter(([, v]) => v > 0).map(([cod, v]) => [doc.funcoes[cod] ?? cod, reais(v * f)]))),
  }));

  const nota = (n: { nota: number | null; antes: { ano: number; nota: number } | null; mediana: number | null } | null) =>
    n && n.nota !== null ? { nota: n.nota, mediana_parecidas: n.mediana, edicao_anterior: n.antes } : null;

  // Quem só declarou o total costuma ter declarado também uma receita incompleta: sem origem, sem saldo e fora dos rankings de receita.
  const semDetalhe = !estado && !!contas && !separouOrigem(contas);
  if (semDetalhe) textos.push(`Em ${contas!.ano}, a receita foi declarada sem separar de onde veio, e o total pode estar incompleto. Não dá para dizer quanto a prefeitura arrecadou sozinha nem se faltou dinheiro.`);
  const area = (cod: string) => (c.f?.[cod]?.[0] ? c.f[cod][0] / c.pop : null);
  // [valor, ano, aviso]; o que não existe não entra
  const ind: Partial<Record<IdIndicador, [number, number | string, string?]>> = {};
  const por = (id: IdIndicador, v: number | null | undefined, a: number | string, n = 0) => { if (v !== null && v !== undefined && Number.isFinite(v)) ind[id] = indicador(id).contas && naoBatem.has(ano) ? [casas(v, n), a, "despesa e receita declaradas diferem em mais de 30%: pode ser erro"] : [casas(v, n), a]; };
  por("gasto_por_morador", total / c.pop, ano);
  por("saude_por_morador", area("10"), ano);
  por("educacao_por_morador", area("12"), ano);
  por("seguranca_por_morador", area("06"), ano);
  por("assistencia_por_morador", area("08"), ano);
  por("urbanismo_por_morador", area("15"), ano);
  por("cultura_por_morador", area("13"), ano);
  por("camara_por_morador", area("01"), ano);
  por("saude_pct_do_gasto", c.f?.["10"] && total ? (c.f["10"][0] / total) * 100 : null, ano, 1);
  por("educacao_pct_do_gasto", c.f?.["12"] && total ? (c.f["12"][0] / total) * 100 : null, ano, 1);
  por("receita_por_morador", ou(semDetalhe ? null : contas, (x) => x.receita / c.pop), ano);
  por("receita_propria_pct", ou(semDetalhe ? null : contas, (x) => (x.propria / x.receita) * 100), ano, 1);
  por("saldo_pct_da_receita", ou(semDetalhe ? null : contas, (x) => (x.saldo / x.receita) * 100), ano, 1);
  por("investimento_por_morador", ou(natureza, (x) => x.investimentos / c.pop), ano);
  por("divida_pct_da_receita", ou(divida, (x) => x.ultimo.razao * 100), divida?.ultimo.ano ?? ano, 1);
  por("pessoal_pct_da_receita", ou(pessoal, (x) => x.ultimo.razao * 100), pessoal?.ultimo.ano ?? ano, 1);
  por("gasto_por_aluno", aluno?.porAluno, aluno?.ano ?? ano);
  if (ind.gasto_por_aluno && superior > (c.f?.["12"]?.[0] ?? 0) * 0.05) ind.gasto_por_aluno[2] ??= "inclui o que a prefeitura gasta com ensino superior: o gasto com os alunos da rede é menor";
  por("ideb_anos_iniciais", ideb?.mi?.nota, ideb?.edicao ?? ano, 1);
  por("ideb_anos_finais", ideb?.mf?.nota, ideb?.edicao ?? ano, 1);
  por("mortalidade_infantil", mort?.taxa, mort?.anos.join("–") ?? ano, 1);
  por("homicidios_por_100_mil", hom?.taxa, hom?.ano ?? ano, 1);
  if (ind.homicidios_por_100_mil && hom!.indeterminadas > hom!.homicidios) ind.homicidios_por_100_mil.push("há mais mortes violentas sem causa definida do que homicídios: a taxa real deve ser maior");
  por("agua_pct", ou(san, (x) => x.agua * 100), san?.ano ?? ano, 1);
  por("esgoto_pct", ou(san, (x) => x.esgoto * 100), san?.ano ?? ano, 1);
  por("emendas_por_morador", em?.porHab, em?.ano ?? ano);
  por("imposto_de_renda_por_morador", ir?.porHab, ir?.ano ?? ano);

  const nome = ehDF ? "Distrito Federal (Brasília)" : estado ? NOMES_UF[c.uf] : c.nome;
  const lugar = limpar({
    ibge: c.ibge, nome, uf: c.uf, tipo: estado ? "estado" : "cidade", capital: !estado && c.capital ? true : null, moradores: c.pop, moradores_fonte: ano >= 2024 ? `estimativa do IBGE para ${ano}` : `população informada junto com as contas de ${ano}`,
    de_quem_sao_as_contas: ehDF ? "governo do Distrito Federal (faz o papel de estado e de prefeitura)" : estado ? "governo do estado (não inclui o gasto das prefeituras nem o da União)" : "prefeitura, câmara e autarquias da cidade (não inclui o gasto do estado nem o da União)",
    parecidas: ehDF ? "sem comparação: o DF acumula funções de estado e de cidade" : estado ? "os outros governos estaduais (sem o DF)" : `cidades ${docCidades!.faixas[c.faixa!].startsWith("mais") ? "com " : ""}${docCidades!.faixas[c.faixa!]}`,
    pagina: SITE + (estado ? caminhoEstado(c.uf) : caminhoCidade(c)),
    avisos: textos.length ? textos : null,
    gasto: {
      ano, total: reais(total), por_morador: reais(total / c.pop), mediana_por_morador_parecidas: ou(medianaDa(c, "total", doc), reais),
      areas: funcoesDa(c, doc).map((f) => ({
        area: f.nome, valor: reais(f.emp), por_morador: reais(f.perCapita), de_cada_100_reais: casas((f.emp / total) * 100),
        mediana_por_morador_parecidas: ou(f.mediana, reais),
        maiores_partes: subfuncoesDa(c, f.cod, doc).slice(0, 4).map((s) => ({ nome: s.nome, valor: reais(s.emp) })),
      })),
      com_o_que: ou(natureza, (n) => ({
        salarios_e_aposentadorias: reais(n.pessoal), custeio: reais(n.custeio), investimentos: reais(n.investimentos), juros: reais(n.juros),
        pagamento_de_divida: reais(n.amortizacao), observacao: "Inclui pagamentos entre órgãos do próprio governo, então a soma passa do total por área.",
      })),
      fonte: doc.fonte, observacao: "Valores empenhados (gasto comprometido no ano), em R$ do próprio ano.",
    },
    receita: ou(contas, (r) => ({
      ano: r.ano, total: reais(r.receita), por_morador: reais(r.receita / c.pop), propria: semDetalhe ? null : reais(r.propria), da_uniao: semDetalhe ? null : reais(r.uniao),
      do_estado: estado || semDetalhe ? null : reais(r.estado), fundeb: semDetalhe ? null : reais(r.fundeb), emprestimos: reais(r.credito),
      o_que_entra: estado || semDetalhe ? null : "da_uniao soma FPM, SUS, royalties do petróleo e da mineração e outros repasses; não há aqui o valor de cada um.",
      tributos_municipais: semDetalhe || (estado && !ehDF) ? null : { iptu: reais(r.iptu), iss: reais(r.iss), itbi: reais(r.itbi) },
      receita_menos_gasto: semDetalhe ? null : reais(r.saldo),
      observacao: "Gastar mais do que recebeu num ano não é, sozinho, sinal de problema: o governo pode ter usado dinheiro guardado. Veja o caixa.",
      fonte: "SICONFI/Tesouro Nacional, DCA",
    })),
    caixa: ou(balanco, (b) => ({
      em: `31/12/${b.ano}`, dinheiro_em_caixa: reais(b.caixa), dinheiro_e_aplicacoes_menos_contas_de_curto_prazo: ou(b.sobra, reais), a_mesma_conta_um_ano_antes: ou(b.sobraAntes, reais),
      emprestimos_a_pagar: reais(b.emprestimos), observacao: "emprestimos_a_pagar é só uma parte do que se deve; para falar do tamanho da dívida, use divida_liquida. As aplicações podem incluir o fundo de aposentadoria dos servidores: nem tudo está livre para gastar.", fonte: "SICONFI/Tesouro Nacional, DCA, balanço patrimonial",
    })),
    divida: ou(divida, (d) => ({
      ano: d.ultimo.ano, divida_liquida: reais(d.ultimo.liquida), pct_da_receita_corrente_liquida: pct(d.ultimo.razao), limite_legal_pct: LIMITES[esfera] * 100,
      mediana_pct_parecidas: pct(d.mediana), observacao: `Empréstimos, parcelamentos e precatórios, menos o dinheiro em caixa: não bate com emprestimos_a_pagar.${d.ultimo.liquida < 0 ? " Negativa: há mais dinheiro em caixa do que dívida." : ""}`, fonte: d.fonte,
    })),
    pessoal: ou(pessoal, (p) => ({
      ano: p.ultimo.ano, gasto_com_pessoal_do_executivo: reais(p.ultimo.dtp), pct_da_receita_corrente_liquida: pct(p.ultimo.razao), limite_legal_pct: LIMITES_PESSOAL[esfera] * 100,
      mediana_pct_parecidas: pct(p.mediana), fonte: p.fonte,
    })),
    nota_do_tesouro: ou(capag, (n) => ({ nota: n.nota, publicada_em: n.quando, o_que_e: "CAPAG: capacidade de pagamento, de A (melhor) a D", fonte: n.fonte })),
    ano_em_andamento: ou(parcial, (p) => ({
      ano: p.ano, ate: p.ate, receita: reais(p.receita), receita_prevista_no_ano: reais(p.receitaPrevista), empenhado: reais(p.empenhado), pago: reais(p.pago),
      observacao: "Números parciais: não comparar com anos inteiros.", fonte: "SICONFI/Tesouro Nacional, RREO",
    })),
    educacao: ideb || aluno ? {
      ideb: ou(ideb, (i) => ({ edicao: i.edicao, rede_municipal_anos_iniciais: nota(i.mi), rede_municipal_anos_finais: nota(i.mf), rede_estadual_anos_iniciais: nota(i.ei), rede_estadual_anos_finais: nota(i.ef), fonte: i.fonte })),
      gasto_por_aluno: ou(aluno, (a) => ({ ano: a.ano, valor: reais(a.porAluno), alunos_da_rede: a.alunos, mediana_parecidas: ou(a.mediana, reais),
        observacao: estado ? "Gasto em educação sem o ensino superior, dividido pelos alunos das escolas estaduais." : `Todo o gasto da prefeitura em educação dividido pelos alunos da rede municipal.${superior ? ` Inclui R$ ${reais(superior).toLocaleString("pt-BR")} de ensino superior, que não são gastos com esses alunos.` : ""}`,
        fonte: `${indicador("gasto_por_aluno").fonte}` })),
    } : null,
    saude: mort || inter ? {
      mortalidade_infantil: ou(mort, (m) => ({
        anos: m.anos, mortes_por_mil_nascidos: ou(m.taxa, casas), mediana_parecidas: ou(m.mediana, casas), brasil: ou(m.brasil, casas), nascidos: m.nascidos, mortes: m.obitos,
        observacao: `${m.taxa === null ? "Poucos nascimentos para calcular a taxa. " : ""}Dados preliminares.`, fonte: m.fonte,
      })),
      internacoes_dos_moradores_pelo_sus: ou(inter, (i) => ({ ano: i.ano, total: i.n, na_propria_cidade: i.naCidade, evitaveis_com_atendimento_basico: i.evitaveis, fonte: i.fonte })),
    } : null,
    seguranca: ou(hom, (h) => ({
      ano: h.ano, homicidios: h.homicidios, por_100_mil_moradores: casas(h.taxa), mediana_parecidas: ou(h.mediana, casas), brasil: ou(h.brasil, casas),
      mortes_violentas_sem_causa_definida: h.indeterminadas,
      observacao: h.indeterminadas > h.homicidios ? "Há mais mortes violentas sem causa definida do que homicídios: a taxa real deve ser maior." : null, fonte: h.fonte,
    })),
    agua_e_esgoto: ou(san, (s) => ({
      ano: s.ano, moradores_com_agua_da_rede_pct: pct(s.agua), moradores_com_esgoto_na_rede_pct: pct(s.esgoto), mediana_agua_pct_parecidas: pct(s.medianaAgua), mediana_esgoto_pct_parecidas: pct(s.medianaEsgoto),
      brasil_agua_pct: pct(s.brasilAgua), brasil_esgoto_pct: pct(s.brasilEsgoto), fonte: s.fonte,
    })),
    emendas_parlamentares: ou(em, (e) => ({
      ano: e.ano, total_pago: reais(e.total), por_morador: reais(e.porHab), mediana_por_morador_parecidas: ou(e.mediana, reais),
      a_prefeitura: estado ? null : reais(e.prefeitura), a_entidades_e_empresas: estado ? null : reais(e.entidades),
      quem_mais_mandou: e.autores.slice(0, 8).map(([autor, valor]) => ({ autor, valor: reais(valor) })),
      areas: e.areas.slice(0, 6).map(([area, valor]) => ({ area, valor: reais(valor) })),
      observacao: estado ? "Tudo o que foi pago a quem fica no estado: governo, prefeituras e entidades." : "Sem os órgãos estaduais e federais com sede na cidade.", fonte: e.fonte,
    })),
    uniao_e_o_lugar: ou(sv, (s) => ({
      ano: s.ano, imposto_federal_recolhido_aqui: reais(s.saiu), voltou_da_uniao: reais(s.voltou), partes: s.partes.map((p) => ({ nome: p.nome, valor: reais(p.valor) })),
      observacao: "O imposto é contado onde a empresa recolhe, que nem sempre é onde o dinheiro foi ganho.", fonte: s.fonte,
    })),
    historico: { observacao: `R$ de cada ano; "corrigido" e "areas_corrigidas" estão em R$ de ${ipca?.base} pelo IPCA e servem para comparar os anos. Anos ausentes não foram declarados. "moradores" é a estimativa do IBGE (ou o Censo) de cada ano, e falta nas cidades menores.`, fator_ipca: Object.fromEntries(anosHist.map((a) => [a, ipca?.fatores[String(a)]])), anos: historico, fonte: doc.fonte },
    indicadores: ind,
  });
  return { lugar, suspeito: suspeitos.has(ano) };
}

export async function gerar(): Promise<Map<string, unknown>> {
  if (!docCidades || !docEstados) throw new Error("faltam site/public/data/cidades/municipios.json e estados.json");
  const saida = new Map<string, unknown>();
  // O DF está nas duas listas; aqui entra uma vez só, como estado (a busca também o acha por "Brasília").
  const entes: [Cidade, Esfera][] = [...docCidades.cidades.filter((c) => c.ibge !== 53).map((c) => [c, "mun"] as [Cidade, Esfera]), ...docEstados.cidades.map((c) => [c, "uf"] as [Cidade, Esfera])];
  const anoRef = Math.max(...docCidades.anos);
  const rank: Record<string, Record<Esfera, [number, number, string?][]>> = Object.fromEntries(INDICADORES.map((i) => [i.id, { mun: [], uf: [] }]));
  const fora = { ano: 0, suspeito: 0 };
  const lista: Linha[] = [];
  for (const [c, esfera] of entes) {
    if (c.ano === null || !c.total) continue;
    const { lugar, suspeito } = await montar(c, esfera);
    saida.set(`lugar/${c.ibge}.json`, lugar);
    const linha: Linha = [c.ibge, lugar.nome, c.uf, esfera === "uf" ? "estado" : "cidade", c.pop, esfera === "uf" ? -1 : c.faixa!, normal(lugar.nome)];
    // O servidor monta o endereço da página pelo nome; se o site mudar a regra, é aqui que se descobre.
    if (pagina(linha) !== lugar.pagina) throw new Error(`endereço diferente do site: ${pagina(linha)} e ${lugar.pagina}`);
    lista.push(linha);
    if (esfera === "mun" && c.ano !== anoRef) fora.ano++;
    if (esfera === "mun" && suspeito) fora.suspeito++;
    if (c.ibge === 53) continue;
    for (const i of INDICADORES) {
      const v = lugar.indicadores[i.id];
      if (!v) continue;
      // Indicador das contas: só o ano de referência e sem cara de erro de declaração.
      if (i.contas && (v[1] !== anoRef || suspeito)) continue;
      rank[i.id][esfera].push(v[2] ? [c.ibge, v[0], v[2]] : [c.ibge, v[0]]);
    }
  }
  lista.sort((a, b) => b[4] - a[4]);
  saida.set("lugares.json", lista);
  for (const i of INDICADORES) for (const e of ["mun", "uf"] as const) {
    rank[i.id][e].sort((a, b) => b[1] - a[1]);
    if (rank[i.id][e].length) saida.set(`ranking/${e}/${i.id}.json`, rank[i.id][e]);
  }
  saida.set("meta.json", { contas_de: anoRef, dados_de: docCidades.gerado, faixas: docCidades.faixas, fora_dos_rankings_de_contas: fora });
  return saida;
}
