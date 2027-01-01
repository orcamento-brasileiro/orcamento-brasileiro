/**
 * Os cartões da página da cidade feitos com os indicadores do IBDM (quanto se vive, vacinas, creche, emprego, a rua,
 * a casa…), no estilo 2 do mock MWDenJVv1a2XTxtvX8MGeJ: o número grande, a posição entre as parecidas num selo, a
 * régua com cada cidade parecida num ponto e, embaixo, o Brasil e os outros números. Aqui fica o texto de cada um; o
 * desenho é de components/gasto/IndicadorCartao.astro e lib/regua.ts, e os números, de lib/indice-parecidas.ts.
 * Mortalidade infantil, homicídios, água e esgoto e o Saeb já têm cartão próprio e ficam fora. O suicídio também:
 * aparece só dentro do IBDM, sem cartão.
 */
import { deCidade, emCidade } from "./formato";
import type { Comparacao, IndicadoresDaCidade } from "./indice-parecidas";
import { janelaTexto } from "./indice-cidades";
import { naFronteira, type Detalhe } from "./indice-ficha";
import { CAMINHO_INDICE, NOME_INDICE } from "./nome-indice";

export type Tema =
  | "vida-longa" | "vacinas" | "pre-natal" | "parto-longe" | "evitaveis" | "transito"
  | "creche" | "serie-certa" | "faculdade" | "emprego" | "pobreza"
  | "rua" | "casa" | "internet" | "trajeto" | "cultura" | "ambiente";

export const PERGUNTAS: Record<Tema, string> = {
  "vida-longa": "Quanto tempo vive quem mora aqui?",
  "vacinas": "Os bebês tomam as vacinas?",
  "pre-natal": "As grávidas fazem o pré-natal completo?",
  "parto-longe": "Dá para nascer perto de casa?",
  "evitaveis": "Quantas internações o posto de saúde poderia ter evitado?",
  "transito": "Quantos morrem no trânsito?",
  "creche": "Quantas crianças pequenas vão à creche?",
  "serie-certa": "Os alunos estão na série certa?",
  "faculdade": "Quantos adultos têm faculdade?",
  "emprego": "Quantos trabalham com carteira assinada?",
  "pobreza": "Quantos vivem com pouco?",
  "rua": "Como é a rua de quem mora aqui?",
  "casa": "Como são as casas?",
  "internet": "Tem internet e sinal de celular?",
  "trajeto": "Quanto tempo se leva até o trabalho?",
  "cultura": "Tem biblioteca, teatro e cinema por perto?",
  "ambiente": "A cidade desmata e queima?",
};

/** O nome curto de cada cartão, para o aviso de "só aparece com o ano mais recente" (lib/troca-de-ano.ts). */
export const ROTULOS: Record<Tema, string> = {
  "vida-longa": "a esperança de vida", "vacinas": "as vacinas", "pre-natal": "o pré-natal", "parto-longe": "o parto longe de casa",
  "evitaveis": "as internações evitáveis", "transito": "as mortes no trânsito", "creche": "a creche", "serie-certa": "o atraso escolar",
  "faculdade": "a faculdade", "emprego": "o emprego com carteira", "pobreza": "a pobreza", "rua": "a rua", "casa": "as casas",
  "internet": "a internet", "trajeto": "o trajeto até o trabalho", "cultura": "a cultura por perto",
  "ambiente": "o desmatamento e o fogo",
};
export const ehTema = (id: string): id is Tema => id in PERGUNTAS;

export interface Cartao {
  /** o número grande: "79,1", "60%" */
  numero: string;
  /** o que ele é, ao lado: "anos de esperança de vida ao nascer" */
  rotulo: string;
  /** a régua: o número entre as parecidas, com a cidade do meio e, quando há, a meta (lib/regua.ts) */
  regua: {
    c: Comparacao;
    /** "75,9", "82%": o número da cidade do meio, em cima da régua */
    marca: (v: number) => string;
    /** "70", "40%": os números do eixo (a unidade, fora o %, já está ao lado do número grande) */
    eixo: (v: number, casas: number) => string;
    limites?: [number, number];
    escala?: { de: number; ate: number; passo: number };
    meta?: number;
    rotuloMeta?: string;
  };
  /** o selo "16ª das 285 parecidas"; false onde a posição não diz nada (a cultura, com 5 valores; o contexto) */
  posicao: boolean;
  /** o parágrafo embaixo da régua: o Brasil e os outros números */
  texto: string;
  aviso?: string;
  /** "2022–2024" ou "Censo 2022": vai na legenda da régua */
  periodo: string;
  /** os outros números do cartão num quadro Aqui / Parecidas / Brasil, quando são três ou mais */
  outros?: { rotulo: string; sub?: string; c: Comparacao; texto: (v: number | null) => string }[];
  nota: string;
  fonte: string;
  /** no lugar de "'Brasil' é a média das cidades, pesada pelos moradores. Os números são os do IBDM…", no cartão de
   *  contexto, que não entra no índice e cujo Brasil é o país inteiro */
  rodape?: string;
}

const nf = (c: number) => new Intl.NumberFormat("pt-BR", { minimumFractionDigits: c, maximumFractionDigits: c });
const nf0 = nf(0), nf1 = nf(1);

/** O cartão de um tema para uma cidade, ou null quando falta o número principal. */
export function montarCartao(tema: Tema, x: IndicadoresDaCidade, nome: string): Cartao | null {
  const janela = janelaTexto(x.doc.janela);
  const [ano1, ano3] = x.doc.janela.split("-");
  const media = `na média de ${ano1} a ${ano3}`;
  const v = x.v;
  /** O número como o IBDM guarda (com as casas dele): "79,1 anos", "53%", "R$ 1.867", "10,7". */
  const fmt = (id: string) => {
    const i = x.indicador(id);
    return (n: number | null) => {
      if (n === null) return "—";
      const s = nf(i.casas).format(n);
      if (i.unidade === "%") return `${s}%`;
      if (i.unidade === "anos") return `${s} anos`;
      if (i.unidade === "R$ por mês") return `R$ ${nf0.format(n)}`;
      return s;
    };
  };
  const semAnos = (id: string) => (n: number | null) => fmt(id)(n).replace(/ anos$/, "");
  /** A régua de um indicador, com o eixo na unidade dele. */
  const regua = (id: string, meta?: number, rotuloMeta?: string): Cartao["regua"] => {
    const u = x.indicador(id).unidade;
    return {
      c: v(id), marca: semAnos(id), meta, rotuloMeta,
      limites: u === "%" ? [0, 100] : u === "anos" ? undefined : [0, Infinity],
      eixo: (n, casas) => `${nf(casas).format(n)}${u === "%" ? "%" : ""}`,
    };
  };
  // No quadro, "anos" já está embaixo do nome: o número vai sozinho.
  const linha = (id: string, rotulo: string, sub?: string) => ({ rotulo, sub, c: v(id), texto: semAnos(id) });
  const s = (id: string) => fmt(id)(v(id).aqui);
  const par = (id: string) => fmt(id)(v(id).parecidas);
  const br = (id: string) => fmt(id)(v(id).brasil);
  const temPar = (id: string) => v(id).parecidas !== null;
  const falta = (id: string) => v(id).aqui === null;
  /** " (nas parecidas, 82%)" */
  const nasPar = (id: string) => (temPar(id) ? ` (nas parecidas, ${par(id)})` : "");
  const brasil = (id: string) => `Brasil: ${br(id)}.`;
  /** "1 acesso", "2 acessos": pelo número como ele aparece. */
  const umOuMais = (id: string, sing: string, plur: string) => (semAnos(id)(v(id).aqui) === "1" ? sing : plur);
  /** O número grande e a régua de um indicador só, o desenho da maior parte dos cartões. */
  const um = (id: string, rotulo: string, meta?: number, rotuloMeta?: string) =>
    ({ numero: semAnos(id)(v(id).aqui), rotulo, regua: regua(id, meta, rotuloMeta), posicao: true, periodo: janela });

  switch (tema) {
    case "vida-longa": {
      if (falta("e0")) return null;
      const faixa = x.det.e0_faixa;
      return {
        ...um("e0", "anos de esperança de vida ao nascer"),
        texto: brasil("e0") +
          (faixa?.[0] != null && faixa[1] != null ? ` Com a margem de erro, a ${deCidade(nome)} fica entre ${nf1.format(faixa[0])} e ${nf1.format(faixa[1])} anos.` : "") +
          (falta("dcnt_100mil") ? "" : ` Mortes por doença do coração, câncer, diabetes ou doença crônica do pulmão, de 30 a 69 anos: ${s("dcnt_100mil")} por 100 mil por ano${nasPar("dcnt_100mil")}.`),
        aviso: x.regiao ? `O registro de óbitos da região é fraco${x.det.aviso ? ` (${x.det.aviso})` : ""}: estes números são os da região imediata, e não só os da cidade.` : undefined,
        nota: `A esperança de vida é quantos anos viveria, em média, um bebê que nascesse hoje, se as mortes de cada idade continuassem como de ${ano1} a ${ano3}. Vem das mortes registradas no SIM, pela cidade onde a pessoa morava, e da população por idade. Nas cidades pequenas, a taxa de cada idade é puxada para a da região, para um ano de azar não pesar demais, e o registro de mortes é corrigido pela cobertura da região. As mortes por doenças crônicas são padronizadas pela idade do Brasil, para a cidade com mais idosos não sair pior só por isso.`,
        fonte: "Ministério da Saúde (SIM) e IBGE (Censos e projeções da população), no IBDM do Orçamento Brasileiro",
      };
    }
    case "vacinas": {
      if (falta("vacinas_pct")) return null;
      return {
        ...um("vacinas_pct", "dos bebês com as quatro vacinas do primeiro ano", 95, "meta 95%"),
        texto: `${brasil("vacinas_pct")} A meta do Ministério da Saúde é 95%. As quatro vacinas: penta, pólio, pneumo e tríplice viral.`,
        nota: `A cobertura das quatro vacinas do primeiro ano (pentavalente, poliomielite, pneumocócica e a primeira dose da tríplice viral), ${media}, como o Ministério da Saúde publica para a cidade.`,
        fonte: "Ministério da Saúde (SI-PNI e RNDS), no IBDM do Orçamento Brasileiro",
      };
    }
    case "pre-natal": {
      if (falta("prenatal_inadequado_pct")) return null;
      return {
        ...um("prenatal_inadequado_pct", "dos bebês nasceram sem as 7 consultas de pré-natal recomendadas"),
        texto: brasil("prenatal_inadequado_pct") +
          (falta("maes_ate_19_pct") ? "" : ` ${s("maes_ate_19_pct")} dos bebês são de mães de 10 a 19 anos${nasPar("maes_ate_19_pct")}.`),
        nota: `Os bebês nascidos de mães que moram na cidade, ${media}, pela declaração de nascido vivo. Sete consultas é o mínimo que o Ministério da Saúde recomenda.`,
        fonte: "Ministério da Saúde (SINASC), no IBDM do Orçamento Brasileiro",
      };
    }
    case "parto-longe": {
      if (falta("parto_longe_pct")) return null;
      return {
        ...um("parto_longe_pct", "dos bebês nasceram numa cidade a 50 km ou mais de casa"),
        texto: `${brasil("parto_longe_pct")} Quem mora em cidade sem maternidade viaja para ter o filho.`,
        nota: `A distância em linha reta entre a sede da cidade onde a mãe mora e a da cidade onde o bebê nasceu, ${media}. Dentro da mesma cidade a distância conta como zero, o que esconde o caminho nos municípios enormes da Amazônia.`,
        fonte: "Ministério da Saúde (SINASC) e IBGE (Localidades 2022), no IBDM do Orçamento Brasileiro",
      };
    }
    case "evitaveis": {
      if (falta("icsap_pct")) return null;
      return {
        ...um("icsap_pct", "das internações de moradores pelo SUS foram por doenças que o posto de saúde costuma tratar antes"),
        texto: `${brasil("icsap_pct")} São doenças como diabetes, pressão alta, asma e infecção urinária. Quanto menos, melhor: é sinal de que o posto resolve antes.`,
        nota: `As internações pelo SUS de quem mora na cidade, ${media}, pela lista de condições sensíveis à atenção primária do Ministério da Saúde (Portaria 221/2008).`,
        fonte: "Ministério da Saúde (SIH), no IBDM do Orçamento Brasileiro",
      };
    }
    case "transito": {
      if (falta("transito_100mil")) return null;
      return {
        ...um("transito_100mil", "mortes no trânsito por ano, a cada 100 mil moradores"),
        texto: brasil("transito_100mil"),
        nota: `Mortes em acidentes de transporte, ${media}, pela cidade onde o morto morava, e não pela do acidente. As mortes de intenção indeterminada são repartidas na proporção do estado; nas cidades pequenas, a taxa é puxada para a da região, para um ano de azar não pesar demais.`,
        fonte: "Ministério da Saúde (SIM), no IBDM do Orçamento Brasileiro",
      };
    }
    case "creche": {
      if (falta("creche_pct")) return null;
      return {
        ...um("creche_pct", "das crianças de 0 a 3 anos estão matriculadas em creche", 50, "meta 50%"),
        texto: `${brasil("creche_pct")} A meta do Plano Nacional de Educação é 50%.`,
        nota: `As matrículas em creche de todas as redes, públicas e particulares, ${media}, divididas pelas crianças de 0 a 3 anos. Numa cidade-polo, crianças das vizinhas podem estudar ali; por isso o número para em 100%.`,
        fonte: "Inep (Censo Escolar) e IBGE (população por idade), no IBDM do Orçamento Brasileiro",
      };
    }
    case "serie-certa": {
      if (falta("distorcao_fun")) return null;
      return {
        ...um("distorcao_fun", "dos alunos do fundamental estão 2 anos ou mais atrasados na escola"),
        texto: brasil("distorcao_fun"),
        outros: [
          linha("distorcao_med", "Atrasados, médio", "2 anos ou mais acima da idade"),
          linha("abandono_fun", "Abandono, fundamental", "saíram da escola no ano"),
          linha("abandono_med", "Abandono, médio", "saíram da escola no ano"),
        ],
        nota: `Todas as escolas da cidade, de todas as redes, ${media}. Atraso é estar dois anos ou mais acima da idade certa da série; abandono é deixar a escola durante o ano. Estão aqui as escolas estaduais também: conta o que o aluno da cidade recebe, não quem é o responsável.`,
        fonte: "Inep (taxas de rendimento e de distorção idade-série), no IBDM do Orçamento Brasileiro",
      };
    }
    case "faculdade": {
      if (falta("superior_pct")) return null;
      return {
        ...um("superior_pct", "dos adultos de 25 anos ou mais terminaram a faculdade"),
        periodo: "Censo 2022",
        texto: brasil("superior_pct"),
        nota: "As pessoas de 25 anos ou mais com curso superior completo, sobre todas dessa idade, no Censo 2022.",
        fonte: "IBGE (Censo 2022), no IBDM do Orçamento Brasileiro",
      };
    }
    case "emprego": {
      if (falta("emprego_formal_pct")) return null;
      const arranjo = x.det.arranjo, fronteira = arranjo ? naFronteira(arranjo) : null;
      return {
        ...um("emprego_formal_pct", `${umOuMais("emprego_formal_pct", "emprego", "empregos")} com carteira para cada 100 adultos`),
        // No arranjo, todas as cidades têm o mesmo número: a posição seria a do arranjo, não a da cidade.
        posicao: !arranjo,
        periodo: fronteira !== null ? `${janela}, no grupo` : arranjo ? `${janela}, no arranjo` : janela,
        texto: (fronteira !== null ? `${nome} faz parte de um grupo de cidades na fronteira${fronteira && ` (${fronteira})`}, onde muita gente mora numa e trabalha na outra; aqui contam só os empregos do lado brasileiro do grupo. `
          : arranjo ? `${nome} faz parte do arranjo ${deCidade(arranjo)}, cidades vizinhas onde muita gente mora numa e trabalha na outra; por isso o emprego é medido no arranjo inteiro. ` : "") +
          brasil("emprego_formal_pct") +
          (falta("massa_salarial_hab") ? "" : ` Os salários com carteira somam ${s("massa_salarial_hab")} por morador por mês${nasPar("massa_salarial_hab")}.`),
        nota: `Os empregos com carteira ativos em 31 de dezembro e os salários de dezembro na RAIS, ${media}, em reais de dezembro de 2024. Conta-se o emprego, não a pessoa, e onde ele fica, não onde o trabalhador mora: por isso, nas cidades de um arranjo populacional do IBGE, que trabalham juntas todo dia, soma-se o arranjo inteiro, e todas ficam com o mesmo número.`,
        fonte: "Ministério do Trabalho (RAIS) e IBGE (arranjos populacionais), no IBDM do Orçamento Brasileiro",
      };
    }
    case "pobreza": {
      if (falta("pobreza_pct")) return null;
      return {
        ...um("pobreza_pct", "dos moradores estão no Cadastro Único com até meio salário mínimo por pessoa"),
        texto: brasil("pobreza_pct"),
        // O IBDM corta a conta em 100% (docs/indice-desenvolvimento/prototipo/dimensoes.py): são poucas cidades, todas pequenas.
        aviso: (v("pobreza_pct").aqui ?? 0) >= 100
          ? "Não quer dizer que todos os moradores sejam pobres. O Cadastro Único tem aqui tantas pessoas de baixa renda quanto os moradores que o IBGE estima, ou mais, e a conta para em 100%. O cadastro pode incluir quem já se mudou, e a estimativa de moradores pode estar abaixo da real."
          : undefined,
        nota: `As pessoas no Cadastro Único com renda por pessoa de até meio salário mínimo, ${media}, sobre os moradores. O Cadastro é a porta dos programas sociais: quem é pobre e não se cadastrou fica de fora da conta.`,
        fonte: "Ministério do Desenvolvimento Social (CadÚnico), no IBDM do Orçamento Brasileiro",
      };
    }
    case "rua": {
      if (falta("pavimento_pct")) return null;
      const itens: [string, string, string][] = [
        ["calcada_pct", "Calçada", "calçada"], ["bueiro_pct", "Bueiro ou boca de lobo", "bueiro"],
        ["iluminacao_pct", "Iluminação pública", "iluminação"], ["arvore_pct", "Árvore na quadra", "árvore na quadra"],
      ];
      // O que mais falta perto das parecidas (a maior diferença para baixo).
      const pior = itens.map(([id, , curto]) => ({ id, curto, d: (v(id).aqui ?? 0) - (v(id).parecidas ?? 0) }))
        .filter((i) => !falta(i.id) && temPar(i.id) && fmt(i.id)(v(i.id).aqui) !== fmt(i.id)(v(i.id).parecidas))
        .sort((a, b) => a.d - b.d)[0];
      return {
        ...um("pavimento_pct", "dos moradores vivem em rua pavimentada"),
        periodo: "Censo 2022",
        texto: brasil("pavimento_pct") +
          (pior && pior.d < 0 ? ` O que mais falta, perto das cidades parecidas, é ${pior.curto}: ${s(pior.id)} dos moradores têm (nas parecidas, ${par(pior.id)}).` : " Nos outros itens, a cidade está igual ou acima das cidades parecidas."),
        outros: itens.map(([id, rot]) => linha(id, rot, "dos moradores")),
        nota: "Os moradores cuja rua tem cada coisa, na Pesquisa Urbanística do Entorno dos Domicílios do Censo 2022. O IBGE só percorreu os setores urbanos com ruas ordenadas: na cidade muito rural, isso fala da sede e dos povoados, não do sítio.",
        fonte: "IBGE (Censo 2022, entorno dos domicílios), no IBDM do Orçamento Brasileiro",
      };
    }
    case "casa": {
      if (falta("aperto_pct")) return null;
      return {
        ...um("aperto_pct", "das casas têm mais de 3 moradores por dormitório"),
        periodo: "Censo 2022",
        texto: brasil("aperto_pct") +
          (falta("parede_pct") ? "" : ` ${s("parede_pct")} das casas são de alvenaria ou madeira de obra${nasPar("parede_pct")}.`) +
          (falta("lixo_pct") ? "" : ` ${s("lixo_pct")} têm o lixo coletado${nasPar("lixo_pct")}.`),
        nota: "Censo 2022. A parede boa é de alvenaria, taipa rebocada ou madeira de obra; o lixo conta quando é recolhido em casa ou numa caçamba do serviço de limpeza.",
        fonte: "IBGE (Censo 2022), no IBDM do Orçamento Brasileiro",
      };
    }
    case "internet": {
      if (falta("banda_larga_pct")) return null;
      return {
        ...um("banda_larga_pct", `${umOuMais("banda_larga_pct", "acesso", "acessos")} de internet fixa para cada 100 casas`),
        texto: brasil("banda_larga_pct") + (falta("sinal_4g_pct") ? "" : ` ${s("sinal_4g_pct")} dos moradores têm sinal 4G${nasPar("sinal_4g_pct")}.`),
        nota: `A Anatel, ${media}. A internet fixa conta acessos, e não casas: passa de 100 quando há empresas ou mais de um acesso numa casa.`,
        fonte: "Anatel, no IBDM do Orçamento Brasileiro",
      };
    }
    case "trajeto": {
      if (falta("trajeto_longo_pct")) return null;
      return {
        ...um("trajeto_longo_pct", "dos trabalhadores levam mais de 1 hora de casa até o trabalho"),
        periodo: "Censo 2022",
        texto: `${brasil("trajeto_longo_pct")} Muita gente longe do trabalho é sinal de cidade-dormitório ou de transporte ruim.`,
        nota: "Censo 2022: quem trabalha fora de casa, pela cidade onde mora.",
        fonte: "IBGE (Censo 2022), no IBDM do Orçamento Brasileiro",
      };
    }
    case "cultura": {
      if (falta("cultura_alcance")) return null;
      const tipos = ["biblioteca", "museu", "teatro", "centro cultural", "cinema"];
      // "4" e não "4,0": o número só tem decimal quando um cinema abriu ou fechou no meio da janela.
      const cf = (n: number | null) => n === null ? "—" : (Math.round(n * 10) % 10 === 0 ? nf0 : nf1).format(n);
      const junta = (l: string[], e = "e") => l.length < 2 ? (l[0] ?? "") : `${l.slice(0, -1).join(", ")} ${e} ${l[l.length - 1]}`;
      const cu = x.det.cultura;
      const naCidade = cu ? tipos.filter((_, i) => cu[0][i] === 1) : [];
      const vizinha = cu ? tipos.filter((_, i) => cu[0][i] === 0 && cu[1][i] === 1) : [];
      // a prefeitura não respondeu à Munic, mas uma vizinha a até 30 km tem
      const semResposta = cu ? tipos.filter((_, i) => cu[0][i] === null && cu[1][i] === 1) : [];
      const longe = cu ? tipos.filter((_, i) => cu[1][i] !== 1) : [];
      const c = v("cultura_alcance");
      return {
        numero: cu ? `${naCidade.length + vizinha.length + semResposta.length}` : cf(c.aqui),
        rotulo: "dos 5 tipos de equipamento cultural na cidade ou a até 30 km",
        regua: { c, marca: cf, eixo: (n) => nf0.format(n), escala: { de: 0, ate: 5, passo: 1 } },
        posicao: false,   // com 5 valores possíveis, quase tudo é empate
        periodo: janela,
        texto: (cu && longe.length === 5
          ? `Não há biblioteca, museu, teatro, centro cultural nem cinema ${emCidade(nome)}, nem numa cidade a até 30 km.`
          : cu
            ? (naCidade.length ? `Na cidade: ${junta(naCidade)}.` : semResposta.length ? "" : "A cidade não tem nenhum dos cinco.") +
              (vizinha.length ? ` Numa cidade vizinha, a até 30 km: ${junta(vizinha)}.` : "") +
              (semResposta.length ? ` A até 30 km, sem a prefeitura dizer ao IBGE se também há na cidade: ${junta(semResposta)}.` : "") +
              (longe.length ? ` Não há ${junta(longe, "nem")} a até 30 km.` : "")
            : "") + ` No Brasil, em média, ${cf(c.brasil)} dos 5.`,
        nota: `A Munic, pesquisa do IBGE com as prefeituras, pergunta se a cidade tem biblioteca pública, museu, teatro ou sala de espetáculo e centro cultural, de quem for: da prefeitura, do estado ou particular. A última com essas perguntas é a de 2021. O cinema vem do cadastro de salas da Ancine, ano a ano. Conta o que há na cidade ou numa cidade vizinha cuja sede fica a até 30 km, em linha reta, ${media}. Diz se existe, não se é bom ou se abre todo dia.`,
        fonte: "IBGE (Munic) e Ancine (salas de exibição), no IBDM do Orçamento Brasileiro",
      };
    }
    case "ambiente": {
      // Contexto, fora do índice: o desmatamento e o fogo dizem mais do território do que da vida de quem mora.
      const am = x.det.ambiente;
      if (!am) return null;
      const [, desm, desmAntes, queim] = am;
      const area = (d: Detalhe) => d.ambiente?.[0];
      // hectares por km² é a % da área da cidade (1 km² = 100 hectares)
      const pd = x.razao("desmatamento", (d) => d.ambiente?.[1], area);
      const pq = x.razao("queimada", (d) => d.ambiente?.[3], area);
      const pct = (n: number | null) => n === null ? "—" : n === 0 ? "0%" : n < 0.01 ? "<0,01%" : `${(n < 1 ? nf(2) : n < 10 ? nf1 : nf0).format(n)}%`;
      const ha = (n: number) => n >= 10000 ? `${nf0.format(Math.round(n / 1000))} mil hectares` : `${nf0.format(n)} ${n === 1 ? "hectare" : "hectares"}`;
      // um campo de futebol oficial, de 105 por 68 metros, tem 0,714 hectare
      const campos = (n: number) => {
        const k = n / 0.714;
        return `${k >= 10000 ? `${nf0.format(Math.round(k / 1000))} mil` : nf0.format(Math.round(k))} campos de futebol`;
      };
      const antes = `De ${Number(ano1) - 3} a ${Number(ano1) - 1}`;
      const r = desmAntes > 0 ? desm / desmAntes : null, eram = desmAntes === 1 ? "era" : "eram";
      const tendencia = r === null ? (desm > 0 ? `${antes}, quase não havia desmatamento.` : "")
        : r === 0 ? `${antes}, ${eram} ${ha(desmAntes)} por ano.`
        : Math.abs(r - 1) < 0.1 ? `${antes}, era quase o mesmo.`
        : `${antes}, ${eram} ${ha(desmAntes)} por ano: ` +
          (r < 1 ? `caiu ${nf0.format((1 - r) * 100)}%.` : r < 2 ? `subiu ${nf0.format((r - 1) * 100)}%.` : `hoje é ${(r >= 10 ? nf0 : nf1).format(r)} vezes isso.`);
      const fogo = queim === 0
        ? "O fogo quase não aparece: menos de meio hectare queimado por ano."
        : `O fogo queimou ${ha(queim)} por ano, ${pct(pq.aqui)} da área da cidade` +
          (pq.parecidas !== null ? ` (nas parecidas, ${pct(pq.parecidas)}; no Brasil, ${pct(pq.brasil)})` : ` (no Brasil, ${pct(pq.brasil)})`) + ".";
      return {
        numero: pct(pd.aqui),
        rotulo: "da área da cidade perdeu vegetação nativa por ano",
        regua: { c: pd, marca: pct, eixo: (n, casas) => `${nf(casas).format(n)}%`, limites: [0, 100] },
        posicao: false,   // contexto: o cartão mostra o número, sem dizer se é melhor ou pior
        periodo: janela,
        texto: [
          desm === 0
            ? "O satélite quase não viu desmatamento de vegetação nativa: menos de meio hectare por ano."
            : `${desm === 1 ? "É" : "São"} ${ha(desm)} por ano${desm >= 2 ? `, o tamanho de ${campos(desm)}` : ""}. No Brasil, ${pct(pd.brasil)} da área por ano.`,
          tendencia, fogo,
        ].filter(Boolean).join(" "),
        nota: `O MapBiomas, uma rede de universidades, ONGs e empresas de tecnologia, mapeia o Brasil inteiro com imagens de satélite, ano a ano. Desmatamento é a vegetação nativa (mata, cerrado, caatinga, campo) que estava de pé desde 1985 e virou pasto, lavoura, cidade ou mina, como no Prodes, do Inpe. Fica de fora o mato que tinha crescido de novo e foi cortado outra vez, muitas vezes no rodízio do pasto ou da roça. A área queimada soma os fogos do ano, em qualquer cobertura: onde o campo nativo queima todo ano, como no lavrado de Roraima, o número é alto sem que haja desmatamento. A conta é pela área da cidade, então a cidade com muito território pode perder muitos hectares e ainda assim uma parte pequena dela. O MapBiomas já tem 2025; aqui ficam os mesmos três anos dos outros cartões.`,
        fonte: "MapBiomas, Coleção 11 (desmatamento e fogo), e IBGE (área dos municípios)",
        rodape: `"Brasil" é o país inteiro: tudo o que foi desmatado ou queimado, dividido pela área do Brasil. Este cartão é contexto e não entra no <a href="${CAMINHO_INDICE}">${NOME_INDICE}</a>, o índice de desenvolvimento das cidades do Orçamento Brasileiro: o desmatamento e o fogo falam mais do território do que da vida de quem mora na cidade.`,
      };
    }
  }
}
