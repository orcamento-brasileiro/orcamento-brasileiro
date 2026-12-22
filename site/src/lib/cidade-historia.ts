/**
 * os números da página de cidade contada como "o caminho do dinheiro"
 * (components/cidade/PaginaCidade.astro). Mock: artifact 1c50f0dc-f9a4-4afc-89bf-6f42166b95e0.
 * Reaproveita os assuntos de lib/cidade-simples.ts; aqui ficam só a parte de cada R$ 100 nas cidades parecidas,
 * "O que chama atenção", as perguntas que levam aos detalhes e os blocos do gráfico do fim.
 */
import { ehColetivo, nomeAutor } from "./autores-emendas";
import { fornecedoresDe } from "./emendas-fornecedores";
import { caminhoPolitico, docPoliticos, politicoDoAutor } from "./politicos";
import { cidadeSimples, type CidadeSimples, type Item, type Linha } from "./cidade-simples";
import { docCidades, medianaDa, type Cidade } from "./cidades";
import { contasDe, parcialDe, type Contas } from "./contas";
import { dividaDe } from "./divida";
import { dividaAtivaEm } from "./divida-ativa";
import { NOME_AREA } from "./ficha-html";
import { cemReais } from "./ficha-simples";
import { moedaCurta } from "./formato";
import { separouOrigem } from "./origem-receita";
import { emendasDe, escolasDe, idebDe, internacoesDe, mortalidadeDe, saneamentoDe, unidadesSaudeDe } from "./indicadores";
import { gestaoDe, situacaoDasRegras } from "./indice-gestao";
import { obrasNaCidade } from "./obras-paradas";
import { licitacaoDe, pagamentosDe } from "./pagamentos";
import { docPrecos, precosDe } from "./precos";
import { salariosDe } from "./salario-eleitos";

const nf0 = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
export const reais = (v: number) => `R$\u00a0${nf0.format(Math.round(v))}`;
/** "R$ 25" e "R$ 7,5 bi" não se separam no fim da linha. */
export const colar = (t: string) => t.replace(/R\$ (?=\d)/g, "R$\u00a0").replace(/(\d) (bilhões|bilhão|milhões|milhão|bi|mi|mil)\b/g, "$1\u00a0$2");
const juntar = (xs: string[]) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} e ${xs.at(-1)}`);

export interface Fatia {
  cod: string;
  nome: string;
  sub: string;
  /** de cada R$ 100, em reais inteiros que somam 100 */
  n: number;
  texto: string;
  /** a mesma parte na cidade do meio das parecidas; null com menos de 10 cidades */
  par: number | null;
  neutra?: boolean;
  porMorador?: number;
  comum?: number | null;
}
export interface Pergunta { texto: string; href: string }
export interface Bloco extends Fatia { pergunta: string; href: string }
export interface Gancho { num: string; pergunta: string; fato: string; href: string }
export interface Destaque { titulo: string; texto: string }

const emCem = (n: number, v: number) => (n === 0 && v > 0 ? "menos de R$\u00a01" : `R$\u00a0${n}`);
function mediana(v: number[]): number | null {
  if (v.length < 10) return null;
  const o = [...v].sort((a, b) => a - b), m = o.length >> 1;
  return o.length % 2 ? o[m] : (o[m - 1] + o[m]) / 2;
}

// As cidades parecidas com contas do mesmo ano, e a receita delas.
const grupos = new Map<string, Cidade[]>();
function grupoDe(c: Cidade): Cidade[] {
  const chave = `${c.ano}-${c.faixa}`;
  if (!grupos.has(chave)) grupos.set(chave, c.faixa === undefined ? [] : (docCidades?.cidades ?? []).filter((x) => x.faixa === c.faixa && x.ano === c.ano && x.ibge !== 53 && x.f && x.total && x.total[0] > 0));
  return grupos.get(chave)!;
}
const receitas = new Map<string, Promise<Contas[]>>();
function receitasDe(c: Cidade): Promise<Contas[]> {
  const chave = `${c.ano}-${c.faixa}`;
  if (!receitas.has(chave)) receitas.set(chave, Promise.all(grupoDe(c).map((x) => contasDe(x, "mun"))).then((ks) => ks.filter((k): k is Contas => k !== null)));
  return receitas.get(chave)!;
}

const EXPLICA: Record<string, string> = {
  "10": "postos, urgência e hospitais", "12": "creches e escolas", "09": "dos servidores da prefeitura", "28": "dívidas antigas e repasses obrigatórios",
  "02": "ações que a prefeitura perdeu", "08": "ajuda a famílias, idosos e crianças", "26": "ônibus, estradas e trânsito", "17": "saneamento da cidade",
};
const NOME: Record<string, string> = { "09": "Aposentadorias", "28": "Dívidas e repasses" };
const O_QUE_PAGA: Record<string, string> = {
  "09": "Paga quem trabalhou na prefeitura e se aposentou.", "28": "Dívidas antigas e pagamentos que a lei obriga.", "04": "O custo de manter a prefeitura funcionando.",
  "08": "Ajuda a famílias, idosos e crianças em dificuldade.", "26": "Ônibus, estradas e trânsito.", "01": "O custo da Câmara de Vereadores.", "17": "Água, esgoto e saneamento.",
  "13": "Festas, bibliotecas e outros lugares de cultura.", "20": "Apoio a quem planta e cria.", "02": "Ações que a prefeitura perdeu na Justiça.", "18": "Parques, limpeza e proteção da natureza.", "06": "Guarda municipal e defesa civil.",
};

/** O número de uma linha das tabelas ("5,8", "1.234"), para o tamanho da barra. */
export const valorDe = (t: string | null) => (t === null ? null : Number(t.replace(/\./g, "").replace(",", ".").replace(/[^\d.]/g, "")));

const CARGO = new Map((docPoliticos?.politicos ?? []).map((p) => [caminhoPolitico(p), p.cargo.charAt(0).toLowerCase() + p.cargo.slice(1)]));
/** Nas emendas, "encargos especiais" é a transferência direta: a emenda Pix. */
const AREA_EMENDA: Record<string, string> = { "Encargos especiais": "Sem área definida (emenda Pix)", "Múltiplo": "Várias áreas", "Desporto e lazer": "Esporte e lazer", "Urbanismo": "Ruas, praças e obras" };
const MENOS_E_MELHOR = new Set(["internações que o posto poderia ter evitado", "morte de bebês", "atraso na escola", "homicídios", "mortes no trânsito"]);
export interface Medida { nome: string; sub: string; aqui: string; parecidas: string | null; lado: Linha["lado"]; pAqui: number; pPar: number; trilho: boolean }
function medida(l: Linha): Medida {
  const a = valorDe(l.aqui) ?? 0, p = valorDe(l.parecidas) ?? 0, maior = Math.max(a, p, 0.01);
  const deDez = /de 0 a 10/.test(l.sub ?? ""), deCem = /de cada 100(?! mil)/.test(l.sub ?? "") && maior >= 40;
  const total = deDez ? 10 : deCem ? 100 : maior * 1.5;
  const menos = MENOS_E_MELHOR.has(l.curto) ? "; quanto menos, melhor" : "";
  return { nome: l.nome, sub: `${l.sub ?? ""}${menos}`, aqui: l.aqui, parecidas: l.parecidas, lado: l.lado, pAqui: (100 * a) / total, pPar: (100 * p) / total, trilho: deDez || deCem };
}

export interface Area {
  id: string; nome: string; texto: string; rs: string | null;
  aqui: number | null; par: number | null; diferenca: string;
  medidas: Medida[]; serie: { ano: number; valor: number; preliminar: boolean }[]; notaSerie: string; aviso: string; ver: Pergunta | null;
}

type Caixa = [number, number, number, number];
/** Blocos com a área proporcional ao valor e o mais perto possível do quadrado (treemap "squarified"): x, y, largura e altura em %. */
function encaixar(valores: number[], largura: number, altura: number): Caixa[] {
  const escala = (largura * altura) / valores.reduce((t, v) => t + v, 0), saida: Caixa[] = [];
  let x = 0, y = 0, w = largura, h = altura, i = 0;
  const pior = (fila: number[], lado: number) => { const s = fila.reduce((t, v) => t + v, 0); return Math.max(...fila.map((v) => Math.max((lado * lado * v) / (s * s), (s * s) / (lado * lado * v)))); };
  while (i < valores.length) {
    const lado = Math.min(w, h), fila = [valores[i] * escala];
    while (i + fila.length < valores.length && pior([...fila, valores[i + fila.length] * escala], lado) <= pior(fila, lado)) fila.push(valores[i + fila.length] * escala);
    const s = fila.reduce((t, v) => t + v, 0), grosso = s / lado;
    let p = 0;
    for (const v of fila) {
      const t = v / grosso;
      saida.push(w >= h ? [x, y + p, grosso, t] : [x + p, y, t, grosso]);
      p += t;
    }
    if (w >= h) { x += grosso; w -= grosso; } else { y += grosso; h -= grosso; }
    i += fila.length;
  }
  return saida.map(([a, b, c, d]) => [(100 * a) / largura, (100 * b) / altura, (100 * c) / largura, (100 * d) / altura]);
}
/** Entre vários encaixes, o que mais deixa os blocos com largura e altura para o nome e o valor (o texto é mais largo que alto). */
function melhorEncaixe(v: number[], largura: number, altura: number): Caixa[] {
  let melhor: Caixa[] = [], menor = Infinity;
  for (let f = 0.3; f <= 1.5; f += 0.05) {
    const cs = encaixar(v, largura * f, altura);
    const nota = cs.reduce((t, [, , w, h]) => t + Math.max(0, 1 - (w * largura) / 100 / 140) * 2 + Math.max(0, 1 - (h * altura) / 100 / 92) * 2, 0) + 0.02 * Math.abs(Math.log(f / 0.65));
    if (nota < menor) { menor = nota; melhor = cs; }
  }
  return melhor;
}
export interface BlocoDesenhado extends Bloco { grande: boolean; style: string }
/** O mesmo gráfico em duas formas: deitado no computador (1120 × 500) e em pé no celular (340 × 900). */
function desenhar(blocos: Bloco[]): BlocoDesenhado[] {
  if (!blocos.length) return [];
  const bs = [...blocos].sort((p, q) => q.n - p.n), v = bs.map((b) => b.n);
  const pc = melhorEncaixe(v, 1120, 500), cel = melhorEncaixe(v, 290, 900);
  const vars = (k: string, c: Caixa) => ["x", "y", "w", "h"].map((n, i) => `--${k}${n}:${c[i].toFixed(2)}%`).join(";");
  return bs.map((b, i) => ({ ...b, grande: b.n >= 18, style: `${vars("p", pc[i])};${vars("c", cel[i])}` }));
}

export async function cidadeHistoria(c: Cidade, detalhes: string) {
  const s: CidadeSimples = await cidadeSimples(c, detalhes);
  const nome = c.nome, a = (id: string) => `${detalhes}#${id}`;
  const linhas = new Map(s.linhas.map((l) => [l.curto, l]));
  const [unid, inter, mort, ideb, san, escolas, contas, parcial] = [
    unidadesSaudeDe(c), internacoesDe(c), mortalidadeDe(c, "mun"), idebDe(c), saneamentoDe(c, "mun"), escolasDe(c), await contasDe(c, "mun"), await parcialDe(c, "mun")];

  // ---- Quanto gasta por mês para cada morador
  const total = c.total?.[0] ?? 0, pmTotal = total / c.pop, medTotal = medianaDa(c, "total");
  const razao = medTotal ? pmTotal / medTotal : null;
  const quanto = (r: number, mais = "a mais", menos = "a menos") => {
    const d = Math.abs(r - 1);
    if (d < 0.05) return "quase o mesmo";
    if (r >= 1.95) return r < 2.05 ? "o dobro" : `${nf1.format(r).replace(/,0$/, "")} vezes`;
    return `${d > 0.31 && d < 0.35 ? "um terço" : Math.abs(d - 0.5) < 0.02 ? "metade" : `${nf0.format(100 * d)}%`} ${r > 1 ? mais : menos}`;
  };

  // ---- De onde vem e para onde vai, de cada R$ 100, ao lado das parecidas
  const origem: Fatia[] = [];
  const separou = !!contas && separouOrigem(contas);
  if (contas && separou) {
    const rs = (await receitasDe(c)).filter(separouOrigem);
    const partes = [
      { cod: "propria", nome: "Impostos e taxas da cidade", sub: "ISS, IPTU, taxas e outras receitas" }, { cod: "estado", nome: "Governo do estado", sub: "parte do ICMS e do IPVA" },
      { cod: "uniao", nome: "Governo federal", sub: "FPM, SUS e outros repasses" }, { cod: "fundeb", nome: "Fundo da educação", sub: "o Fundeb, dividido por aluno" }, { cod: "credito", nome: "Empréstimos", sub: "terão de ser pagos de volta" },
    ].map((p) => ({ ...p, v: Math.max(0, contas[p.cod as "propria"]) })).filter((p) => p.v > 0.0005 * contas.receita).sort((x, y) => y.v - x.v);
    const cem = cemReais(partes.map((p) => p.v));
    partes.forEach((p, i) => origem.push({ cod: p.cod, nome: p.nome, sub: p.sub, n: cem[i], texto: emCem(cem[i], p.v), neutra: p.cod === "credito", par: mediana(rs.map((k) => (100 * k[p.cod as "propria"]) / k.receita)) }));
  }
  const areas: Fatia[] = [];
  const grupo = grupoDe(c);
  const parteDe = (x: Cidade, cod: string) => (100 * (x.f![cod]?.[0] ?? 0)) / x.total![0];
  const funcoes = Object.entries(c.f ?? {}).map(([cod, [v]]) => ({ cod, v })).filter((x) => x.v > 0).sort((x, y) => y.v - x.v);
  if (funcoes.length) {
    const vistas = funcoes.length <= 7 ? funcoes : funcoes.slice(0, 6), outras = funcoes.slice(vistas.length);
    const somaOutras = outras.reduce((t, x) => t + x.v, 0);
    const cem = cemReais([...vistas.map((x) => x.v), ...(outras.length ? [somaOutras] : [])]);
    const nomeDa = (cod: string) => NOME[cod] ?? NOME_AREA[cod] ?? docCidades!.funcoes[cod] ?? cod;
    vistas.forEach((x, i) => areas.push({ cod: x.cod, nome: nomeDa(x.cod), sub: EXPLICA[x.cod] ?? "", n: cem[i], texto: emCem(cem[i], x.v), par: mediana(grupo.map((g) => parteDe(g, x.cod))), porMorador: x.v / c.pop, comum: medianaDa(c, x.cod) }));
    if (outras.length) {
      const nomes = outras.map((x) => nomeDa(x.cod)).map((t) => (t.startsWith("Câmara") ? t : t.toLowerCase()));
      areas.push({ cod: "outras", nome: `Outras ${outras.length} áreas`, sub: nomes.length > 5 ? `${nomes.slice(0, 4).join(", ")} e mais ${nomes.length - 4}` : juntar(nomes), n: cem.at(-1)!, texto: emCem(cem.at(-1)!, somaOutras), neutra: true,
        par: mediana(grupo.map((g) => 100 - vistas.reduce((t, x) => t + parteDe(g, x.cod), 0))) });
    }
  }
  const pega = (cod: string) => areas.find((x) => x.cod === cod);
  const saudeF = pega("10"), propria = origem.find((x) => x.cod === "propria"), uniaoF = origem.find((x) => x.cod === "uniao");
  // A parte menor com o gasto por morador maior (ou o contrário) confunde: dizer por quê.
  const explicaSaude = saudeF?.par != null && saudeF.porMorador && saudeF.comum && Math.round(saudeF.par) !== saudeF.n && saudeF.n < saudeF.par === saudeF.porMorador > saudeF.comum
    ? `A saúde leva uma parte ${saudeF.n < saudeF.par ? "menor" : "maior"} que nas cidades parecidas. Mesmo assim, o gasto por morador é ${saudeF.n < saudeF.par ? "maior" : "menor"}, porque o orçamento daqui é ${saudeF.n < saudeF.par ? "maior" : "menor"}.` : "";

  // ---- Saúde, educação e ruas: quanto custa e o que entrega
  const um = (n: number, sing: string, plur: string) => `${nf0.format(n)} ${n === 1 ? sing : plur}`;
  const conta = (g: string) => unid?.porGrupo.find(([x]) => x.startsWith(g))?.[1] ?? 0;
  const hospPref = unid?.hospitais.filter((h) => h.quem === "da prefeitura").length ?? 0;
  const pagaSaude = juntar([conta("Posto") ? um(conta("Posto"), "posto", "postos") : "", conta("Urgência") ? um(conta("Urgência"), "unidade de urgência", "unidades de urgência") : "", hospPref ? um(hospPref, "hospital da prefeitura", "hospitais da prefeitura") : ""].filter(Boolean));
  const custo = (cod: string) => {
    const v = c.f?.[cod]?.[0] ?? 0, comum = medianaDa(c, cod), pm = v / c.pop;
    if (v <= 0) return { rs: null, aqui: null, par: null, diferenca: "" };
    const pct = Math.round((100 * v) / total), r = comum ? pm / comum : null;
    return { rs: pega(cod)?.texto ?? emCem(pct, v), aqui: pm, par: comum || null,
      diferenca: !r ? "" : r >= 1.8 && r < 1.95 ? "Quase o dobro das cidades parecidas" : r >= 1.95 ? `${quanto(r).replace(/^./, (x) => x.toUpperCase())} das cidades parecidas`.replace("vezes das", "vezes o das") : Math.abs(r - 1) < 0.05 ? "Quase o mesmo que nas cidades parecidas" : `${reais(Math.abs(pm - comum!))} a ${r > 1 ? "mais" : "menos"} por morador` };
  };
  const medidas = (...curtos: string[]) => curtos.map((k) => linhas.get(k)).filter((l): l is Linha => !!l).slice(0, 3).map(medida);
  const serie = mort?.serie ?? [], ultimo = serie.at(-1), antes = serie.filter((p) => !p.preliminar).at(-1);
  const mudou = ultimo && antes && antes.valor > 0 ? ultimo.valor / antes.valor - 1 : 0;
  const provisorios = serie.filter((p) => p.preliminar).map((p) => p.ano);
  const hist = ideb?.mi?.historico ?? [];
  const historias: Area[] = ([
    { id: "saude", nome: "Saúde", ...custo("10"), texto: `${pagaSaude ? `Paga ${pagaSaude}. ` : ""}O estado e a União também pagam saúde na cidade.`,
      medidas: serie.length ? medidas("vacinas", "internações que o posto poderia ter evitado") : medidas("vacinas", "internações que o posto poderia ter evitado", "morte de bebês"),
      serie, notaSerie: serie.length && mort?.taxa != null ? `Somando ${mort.anos.join(" e ")}, são ${nf1.format(mort.taxa)} a cada mil.${mort.mediana !== null ? ` Nas parecidas, ${nf1.format(mort.mediana)}.` : ""}` : "",
      aviso: "", ver: (unid?.hospitais.length ?? 0) >= 2 ? { texto: `Qual hospital mais interna em ${nome}?`, href: a("postos") } : inter ? { texto: "Para onde vai quem precisa ser internado?", href: a("internacoes") } : unid ? { texto: "Onde ficam os postos de saúde?", href: a("postos") } : null },
    { id: "educacao", nome: "Educação", ...custo("12"), texto: escolas?.escolas.length ? `Paga ${escolas.escolas.length === 1 ? "a escola" : `as ${nf0.format(escolas.escolas.length)} escolas`} da prefeitura, com ${nf0.format(escolas.alunos)} alunos.` : "Paga as creches e as escolas da prefeitura.",
      medidas: medidas("creche", "nota do 1º ao 5º ano", "atraso na escola"), serie: [], notaSerie: "", aviso: "Gastar mais não garante, sozinho, um resultado melhor. A renda das famílias também pesa na nota.",
      ver: hist.length > 2 && (ideb?.mi?.nota != null || ideb?.mf?.nota != null || ideb?.ei?.nota != null || ideb?.ef?.nota != null) ? { texto: `A nota das escolas subiu ou caiu desde ${hist[0][0]}?`, href: a("educacao") } : escolas?.escolas.length ? { texto: "Quais são as escolas da prefeitura?", href: a("escolas") } : null },
    { id: "ruas", nome: "Ruas, praças e obras", ...custo("15"), texto: "É o que o orçamento chama de urbanismo: ruas, praças, obras e serviços da cidade.",
      medidas: medidas("asfalto", "bueiro", "árvore na rua"), serie: [], notaSerie: "", aviso: "", ver: san ? { texto: "Quantos moradores ainda não têm esgoto na rede?", href: a("saneamento") } : null },
  ] satisfies Area[]).filter((x) => x.rs || x.medidas.length);
  const outrasContas = areas.filter((x) => !["10", "12", "15", "outras"].includes(x.cod)).slice(0, 3).map((x) => ({
    nome: x.nome, texto: x.texto, oque: O_QUE_PAGA[x.cod] ?? "", porMorador: `Por morador, ${x.porMorador! < 1.5 ? "é" : "são"} ${reais(x.porMorador!)} no ano.${x.comum ? ` Nas parecidas, ${reais(x.comum)}.` : ""}` }));

  // Em cidade pequena, a taxa de um acontecimento raro vem puxada para a da região (docs/indice-desenvolvimento/metodologia.md): a página avisa.
  const saudeH = historias.find((x) => x.id === "saude");
  if (saudeH && c.pop < 50000 && saudeH.medidas.some((m) => m.nome.startsWith("Bebês que morrem"))) saudeH.aviso = "Em cidade pequena, uma morte a mais muda muito a conta. Por isso o número dos bebês também leva em conta a região.";

  // ---- O que chama atenção: a maior diferença para melhor, a maior para pior (ou a morte de bebês, se subiu) e a lei.
  // Regra fixa, igual para todas as cidades. As medidas de natureza ficam fora: são tão pequenas que qualquer variação parece enorme.
  const FORA = new Set(["vegetação perdida", "área queimada", "lugares de cultura", "parto perto de casa", ...(mudou >= 0.15 ? ["morte de bebês"] : [])]);
  // Com menos de 100 mil moradores, uma ou duas mortes mudam a taxa: não viram destaque. E "de cada 100" precisa de 5 pontos de diferença.
  if (c.pop < 100000) ["homicídios", "mortes no trânsito", "morte de bebês"].forEach((x) => FORA.add(x));
  const num = (t: string | null) => Number((t ?? "").replace(/\./g, "").replace(",", ".").replace(/[^\d.-]/g, ""));
  const pesa = (x: Linha) => !/cada 100(?! mil)/.test(x.sub ?? "") || Math.abs(num(x.aqui) - num(x.parecidas)) >= 5;
  const ordem = (l: "m" | "p") => [...linhas.values()].filter((x) => x.lado === l && !FORA.has(x.curto) && pesa(x)).sort((x, y) => y.dif - x.dif);
  const conte = (l: Linha): Destaque => {
    const sub = l.sub ?? "", un = /^(de|para) cada/.test(sub) ? ` ${sub.split(/[;,]/)[0]}` : "";
    return { titulo: `Tem ${l.lado === "m" ? l.bom : l.ruim}`, texto: `${un ? "" : `${l.nome}: `}${l.aqui}${un}. Nas cidades parecidas, ${l.parecidas}.` };
  };
  const bons = ordem("m").map(conte), ruins = ordem("p").map(conte);
  const morte: Destaque[] = mudou >= 0.15 ? [{ titulo: "A morte de bebês subiu", texto: `De ${nf1.format(antes!.valor)} a cada mil nascidos em ${antes!.ano} para ${nf1.format(ultimo!.valor)} em ${ultimo!.ano}.${ultimo!.preliminar ? " O número ainda é provisório." : ""}` }] : [];
  const daLei: Destaque[] = [], itensLei = s.lei?.itens ?? [];
  const naoFez = itensLei.filter((i) => i.valor === "Não cumpriu"), semResposta = itensLei.filter((i) => i.valor === "Não declarou");
  const minimos = semResposta.filter((i) => i.nome.startsWith("Mínimo em ")).map((i) => i.nome.slice(10));
  if (naoFez.length) daLei.push({ titulo: naoFez.length > 1 ? `Não cumpriu ${naoFez.length} regras da lei` : "Não cumpriu uma regra da lei", texto: naoFez.map((i) => `${i.nome}: ${i.sub}.`).join(" ") });
  else if (semResposta.length) daLei.push({ titulo: "Falta uma resposta da prefeitura", texto: `Ela não declarou ao Tesouro ${juntar([semResposta.some((i) => i.nome.startsWith("Gasto")) ? "quanto gasta com salários" : "", minimos.length ? `se gastou o mínimo que a lei manda em ${juntar(minimos)}` : ""].filter(Boolean))}.` });
  const primeiros = [bons[0], morte[0] ?? ruins[0], daLei[0]].filter(Boolean) as Destaque[];
  const reserva = [...(morte.length ? ruins : ruins.slice(1)), ...bons.slice(1)];
  const destaques = [...primeiros, ...reserva].slice(0, 3);

  // ---- As perguntas do meio da página
  const lic = licitacaoDe(c), pag = pagamentosDe(c);
  const ver = {
    receita: contas && contas.iptu > 0 ? { texto: "Quanto a prefeitura arrecada de IPTU?", href: a("receitas") } : contas ? { texto: "Quanto vem de cada imposto?", href: a("receitas") } : null,
    contas: parcial ? { texto: `E em ${parcial.ano}, como vão as contas?`, href: a("ano-atual") } : contas ? { texto: "Sobrou dinheiro nos outros anos?", href: a("receitas") } : null,
    lei: s.lei ? { texto: "Que nota a prefeitura tira por cuidar do dinheiro?", href: a("gestao") } : null,
    recebe: lic ? { texto: "Quem mais recebeu sem licitação?", href: a("sem-licitacao") } : pag ? { texto: "Quem mais recebeu da prefeitura?", href: a("pagamentos") } : s.eleitos ? { texto: "Quanto ganha cada eleito?", href: a("salarios") } : null,
    fora: { texto: "O que o governo federal faz aqui?", href: a("beneficios") },
  } satisfies Record<string, Pergunta | null>;

  // ---- O gráfico do fim: cada bloco é uma área, com a pergunta que os detalhes respondem
  const deFora = inter?.recebe?.fora ? Math.round((100 * inter.recebe.fora) / inter.recebe.n) : 0;
  const temNota = escolas?.escolas.some((e) => e.ideb[0] !== null || e.ideb[1] !== null);
  const PERGUNTA: Record<string, [string, string]> = {
    "10": deFora >= 20 ? [`De onde vem quem se interna aqui? ${deFora} de cada 100 são de outra cidade.`, "internacoes"] : inter && inter.naCidade < 0.6 * inter.n ? ["Para onde vai quem precisa de hospital?", "internacoes"] : unid ? ["Onde ficam os postos e os hospitais?", "postos"] : ["No que se gasta dentro da saúde?", "assunto-saude"],
    "12": temNota && escolas!.escolas.length > 1 ? ["Que nota tirou a escola do seu bairro?", "escolas"] : ["As escolas ensinam bem?", "assunto-educacao"],
    "09": ["Quem paga a aposentadoria dos servidores?", "previdencia"], "15": san || medidas("asfalto").length ? ["Como é a rua de quem mora aqui?", "assunto-ruas"] : ["Quanto é por morador?", "areas"], "28": dividaDe(c.ibge, "mun") ? ["A prefeitura deve muito?", "divida"] : contas ? ["Sobrou dinheiro no ano?", "receitas"] : ["Quanto é por morador?", "areas"],
    "04": contas ? ["Quanto vai para salários?", "com-o-que"] : ["Quanto é por morador?", "areas"], outras: ["Quanto vai para cada uma?", "areas"],
  };
  const blocos: Bloco[] = areas.filter((x) => x.n > 0).map((x) => { const [pergunta, id] = PERGUNTA[x.cod] ?? ["Quanto é por morador?", "areas"]; return { ...x, pergunta, href: a(id) }; });

  // Bloco de menos de R$ 5 não dá para ler nem para tocar no celular: entra em "Outras áreas".
  const pequenos = blocos.filter((b) => b.n < 5 && b.cod !== "outras"), outrasB = blocos.find((b) => b.cod === "outras");
  if (outrasB && pequenos.length) {
    outrasB.n += pequenos.reduce((t, b) => t + b.n, 0);
    outrasB.texto = emCem(outrasB.n, 1);
    outrasB.nome = `Outras ${Number(outrasB.nome.replace(/\D/g, "")) + pequenos.length} áreas`;
  }
  const mapa = desenhar(outrasB ? blocos.filter((b) => !pequenos.includes(b)) : blocos);

  // ---- O que não cabe nos R$ 100
  const ganchos: Gancho[] = [];
  const preco = docPrecos ? precosDe(c.ibge) : null, cara = preco?.caras[0], vezes = cara ? cara[3] / cara[4] : 0;
  if (vezes >= 2) ganchos.push({ num: `${nf0.format(vezes)} vezes`, pergunta: "Qual remédio saiu tão mais caro?", fato: `A prefeitura pagou ${nf0.format(vezes)} vezes o preço comum entre outros compradores.${vezes >= 10 ? " Pode ser erro de digitação." : ""}`, href: a("precos") });
  const em = emendasDe(c, "mun");
  // As emendas ganharam uma parte própria na página: quanto veio, quem mandou e para quê.
  const razaoEm = em && em.total > 0 && em.mediana ? em.porHab / em.mediana : null;
  const emendas = em && em.total > 0 ? {
    ano: em.ano, total: em.total, porHab: em.porHab, mediana: em.mediana || null,
    comparacao: razaoEm === null ? "" : razaoEm < 0.5 ? "Por morador, é menos da metade do que chega às cidades parecidas." : Math.abs(razaoEm - 1) < 0.1 ? "Por morador, é quase o mesmo que nas cidades parecidas."
      : razaoEm >= 1.95 ? `Por morador, é ${razaoEm < 2.05 ? "o dobro" : `${nf1.format(razaoEm).replace(/,0$/, "")} vezes`} do que chega às cidades parecidas.`.replace("vezes do que", "vezes o que") : `Por morador, é ${nf0.format(100 * Math.abs(razaoEm - 1))}% a ${razaoEm > 1 ? "mais" : "menos"} que nas cidades parecidas.`,
    autores: em.autores.filter(([, v]) => v > 0).slice(0, 5).map(([quem, v]) => { const n = nomeAutor(quem), href = politicoDoAutor(n); return { nome: n, href, sub: ehColetivo(quem) ? "emenda coletiva" : (href && CARGO.get(href)) || "", v, valor: moedaCurta(v) }; }),
    areas: em.areas.filter(([, v]) => v > 0).slice(0, 4).map(([area, v]) => ({ nome: AREA_EMENDA[area] ?? area, sub: "", href: null, v, valor: moedaCurta(v) })),
    ver: fornecedoresDe(c.ibge) ? { texto: "Para quem a prefeitura pagou com esse dinheiro?", href: a("emendas-pagou") } : { texto: "Ver tudo sobre as emendas daqui", href: a("assunto-emendas") },
  } : null;
  const obras = await obrasNaCidade(c);
  if (obras && obras.n > 0) ganchos.push({ num: um(obras.n, "obra", "obras"), pergunta: obras.n === 1 ? "Que obra federal está parada?" : "Que obras federais estão paradas?", fato: obras.ativas > obras.n ? `Das ${nf0.format(obras.ativas)} obras com dinheiro federal que ainda não terminaram.` : "Obra com dinheiro federal, na lista do Tribunal de Contas da União.", href: a("obras-paradas") });
  const sal = salariosDe(c), eleitos = (sal.p?.pessoas?.length ?? 0) + (sal.c?.pessoas?.length ?? 0);
  if (eleitos > 1) ganchos.push({ num: `${eleitos} eleitos`, pergunta: "Quanto ganha cada um?", fato: `${sal.p?.pessoas?.length ? "O prefeito" : ""}${sal.p?.pessoas?.length && sal.c?.pessoas?.length ? " e " : ""}${sal.c?.pessoas?.length ? "os vereadores" : ""}, nome por nome.`.replace(/^o/, "O"), href: a("salarios") });
  const da = await dividaAtivaEm(c);
  if (da && da.empresas > 0) ganchos.push({ num: moedaCurta(da.total), pergunta: "Quais empresas mais devem ao governo federal?", fato: `É a dívida das empresas e entidades com endereço em ${nome}.`, href: a("divida-ativa") });
  // A lei virou uma pergunta do fim: quantas das regras a prefeitura cumpriu.
  const g = gestaoDe(c.ibge).det?.regras, leis = g ? Object.values(situacaoDasRegras(g)).filter((x) => x !== null) : [];
  if (s.lei && leis.length) ganchos.unshift({ num: `${leis.filter((x) => x === "ok").length} de ${leis.length}`, pergunta: "A prefeitura segue a lei?", fato: s.lei.resposta.replace(/ Fica com .* na nota do Orçamento Brasileiro\./, ""), href: a("assunto-lei") });
  const emprego = linhas.get("emprego com carteira");
  if (emprego) ganchos.push({ num: `${emprego.aqui} empregos`, pergunta: "Quem tem carteira assinada?", fato: `São ${emprego.aqui} empregos com carteira ${emprego.sub}.`, href: a("emprego") });

  // ---- O que não é da prefeitura
  const seguros = medidas("homicídios", "mortes no trânsito");
  const naoEDela: Item[] = [...(s.uniao?.itens ?? [])];

  return { s, total, porMes: pmTotal / 12, porMesPar: medTotal ? medTotal / 12 : null, comparacao: razao ? quanto(razao) : null, contas, origem, semOrigem: !!contas && !separou, areas, propria, uniaoF, explicaSaude, historias, outrasContas, provisorios, destaques, semEmendas: em && em.total <= 0 ? { ano: em.ano, ver: fornecedoresDe(c.ibge) ? { texto: "A prefeitura pagou alguém com dinheiro de emendas?", href: a("emendas-pagou") } : null } : null, emendas, ver, mapa, ganchos, seguros, naoEDela, notaSeguro: s.notaSeguro };
}
