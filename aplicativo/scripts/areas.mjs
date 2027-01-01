// A pilha de R$ 100 da prefeitura e cada área aberta: em que gasta, se é muito ou pouco, o resultado, quem recebe, onde fica e o que mudou com os
// anos (src/dinheiro.js). As contas são as do site: se um número daqui ficar diferente do da página da cidade, é erro. As frases já saem prontas,
// para dar para acertar um texto sem versão nova do aplicativo.
import { FALAS } from "../src/lugar.js";
import { curta } from "../src/texto.js";
import { acentuar, nomeDeEntidade } from "./nomes.mjs";

const nf = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 }), nf2 = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
/** Abaixo de R$ 10, com os centavos. */
const certo = (v) => (v < 10 ? Math.round(100 * v) / 100 : Math.round(v));
const reais = (v) => `R$\u00a0${Number.isInteger(certo(v)) ? nf.format(certo(v)) : nf2.format(certo(v))}`;
export const juntar = (xs) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} e ${xs.at(-1)}`);
export const maiuscula = (s) => s.charAt(0).toUpperCase() + s.slice(1);
export const soma = (xs) => xs.reduce((s, x) => s + x, 0);
/** Reparte n reais inteiros entre as partes. */
export const repartir = (n, partes) => {
  const total = soma(partes) || 1, bruto = partes.map((x) => (x / total) * n), r = bruto.map(Math.floor);
  bruto.map((x, i) => [x - r[i], i]).sort((a, b) => b[0] - a[0]).slice(0, n - soma(r)).forEach(([, i]) => r[i]++);
  return r;
};

// ---- As áreas ----
/** [endereço, como se fala dela, "da…", mais de uma coisa?, o capítulo da página da cidade com os outros números, o nome quando o do site não serve] */
export const AREAS = {
  "01": ["camara", "a Câmara de Vereadores", "da Câmara", 0, "servidores"], "02": ["justica", "os processos na Justiça", "dos processos na Justiça", 1, "cuida-bem", "Processos na Justiça"], "03": ["procuradoria", "a procuradoria", "da procuradoria", 0, "servidores"],
  "04": ["administracao", "a administração", "da administração", 0, "servidores"], "05": ["defesa", "a defesa nacional", "da defesa nacional", 0, null, "Defesa nacional"], "06": ["seguranca", "a segurança", "da segurança", 0, "nao-e-da-prefeitura"],
  "07": ["exterior", "a área de relações exteriores", "das relações exteriores", 0, null, "Relações exteriores"], "08": ["assistencia", "a assistência social", "da assistência social", 0, "trabalho"], "09": ["aposentadorias", "as aposentadorias dos servidores", "das aposentadorias", 1, "servidores"],
  10: ["saude", "a saúde", "da saúde", 0, "saude"], 11: ["trabalho", "a área de trabalho", "do trabalho", 0, "trabalho"], 12: ["educacao", "a educação", "da educação", 0, "educacao"], 13: ["cultura", "a cultura", "da cultura", 0, "ruas"],
  14: ["cidadania", "a área de direitos da cidadania", "dos direitos da cidadania", 0, null], 15: ["ruas", "ruas, praças e obras", "de ruas, praças e obras", 1, "ruas"], 16: ["habitacao", "a habitação", "da habitação", 0, "ruas"], 17: ["agua", "água e esgoto", "de água e esgoto", 1, "ruas"],
  18: ["ambiente", "o meio ambiente", "do meio ambiente", 0, "ruas"], 19: ["ciencia", "ciência e tecnologia", "de ciência e tecnologia", 1, null], 20: ["agricultura", "a agricultura", "da agricultura", 0, null], 21: ["agraria", "a organização agrária", "da organização agrária", 0, null, "Organização agrária"],
  22: ["industria", "a indústria", "da indústria", 0, "trabalho"], 23: ["comercio", "comércio e serviços", "de comércio e serviços", 1, "trabalho"], 24: ["comunicacao", "a comunicação", "da comunicação", 0, null], 25: ["energia", "energia e iluminação", "de energia e iluminação", 1, null],
  26: ["transporte", "o transporte", "do transporte", 0, "ruas"], 27: ["esporte", "esporte e lazer", "de esporte e lazer", 1, null], 28: ["dividas", "dívidas e repasses", "de dívidas e repasses", 1, "cuida-bem", "Dívidas e repasses"],
};
/** As perguntas da página da cidade que são da própria área: abrem junto das outras. */
const DA_PAGINA = { "01": ["salarios", "transparencia"], "04": ["quadro", "pessoal"], "09": ["previdencia"], 28: ["divida", "capag"] };

// Os nomes da conta oficial (subfunções) em palavras comuns: [nome, como se fala no meio da frase].
const PARTES = {
  "01.031": ["Trabalho dos vereadores", "trabalho dos vereadores"], "01.032": ["Fiscalização das contas", "fiscalização"],
  "02.061": ["Processos na Justiça", "processos"], "02.062": ["Defesa da prefeitura nos processos", "defesa nos processos"],
  "03.091": ["Defesa da lei", "defesa da lei"], "03.092": ["Defesa da prefeitura nos processos", "defesa nos processos"],
  "04.121": ["Planejamento e orçamento", "planejamento"], "04.122": ["Funcionamento da prefeitura", "funcionamento"], "04.123": ["Finanças", "finanças"], "04.124": ["Controle interno", "controle interno"], "04.125": ["Normas e fiscalização", "fiscalização"],
  "04.126": ["Informática", "informática"], "04.127": ["Planejamento do território", "território"], "04.128": ["Treinamento de servidores", "treinamento"], "04.129": ["Cobrança de impostos", "cobrança de impostos"], "04.130": ["Concessões", "concessões"], "04.131": ["Comunicação e publicidade", "publicidade"],
  "05.153": ["Defesa terrestre", "defesa terrestre"],
  "06.181": ["Guarda e policiamento", "guarda"], "06.182": ["Defesa civil", "defesa civil"], "06.183": ["Câmeras e informação", "câmeras"],
  "07.211": ["Relações diplomáticas", "diplomacia"], "07.212": ["Cooperação com outros países", "cooperação"],
  "08.241": ["Pessoas idosas", "pessoas idosas"], "08.242": ["Pessoas com deficiência", "pessoas com deficiência"], "08.243": ["Crianças e adolescentes", "crianças"], "08.244": ["Ajuda a famílias", "famílias"], "08.245": ["Serviços da assistência", "serviços da assistência"], "08.246": ["Renda para famílias", "renda"],
  "09.271": ["Previdência do INSS", "INSS"], "09.272": ["Aposentadorias e pensões dos servidores", "aposentadorias"], "09.273": ["Previdência complementar", "previdência complementar"], "09.274": ["Outras aposentadorias", "outras aposentadorias"],
  "10.301": ["Postos de saúde", "postos"], "10.302": ["Hospitais e ambulatórios", "hospitais"], "10.303": ["Remédios", "remédios"], "10.304": ["Vigilância sanitária", "vigilância"], "10.305": ["Combate a doenças", "combate a doenças"], "10.306": ["Alimentação", "alimentação"],
  "11.331": ["Benefícios ao trabalhador", "benefícios"], "11.332": ["Relações de trabalho", "relações de trabalho"], "11.333": ["Cursos e vagas de emprego", "cursos e vagas"], "11.334": ["Apoio ao emprego", "apoio ao emprego"],
  "12.361": ["Ensino fundamental", "ensino fundamental"], "12.362": ["Ensino médio", "ensino médio"], "12.363": ["Ensino profissional", "ensino profissional"], "12.364": ["Faculdade", "faculdade"], "12.365": ["Creches e pré-escola", "creches"], "12.366": ["Jovens e adultos", "jovens e adultos"], "12.367": ["Educação especial", "educação especial"], "12.368": ["Educação básica, sem dividir", "educação básica"],
  "13.391": ["Patrimônio histórico", "patrimônio histórico"], "13.392": ["Festas, shows e outras atividades", "festas e atividades"],
  "14.421": ["Presos e ex-presos", "presos"], "14.422": ["Direitos das pessoas", "direitos"], "14.423": ["Povos indígenas", "povos indígenas"],
  "15.451": ["Obras e asfalto", "obras"], "15.452": ["Limpeza, luz e outros serviços da rua", "limpeza e serviços"], "15.453": ["Transporte coletivo", "transporte"],
  "16.481": ["Casas no campo", "casas no campo"], "16.482": ["Casas na cidade", "casas na cidade"], "17.511": ["Água e esgoto no campo", "campo"], "17.512": ["Água e esgoto na cidade", "cidade"],
  "18.541": ["Conservação da natureza", "conservação"], "18.542": ["Controle da poluição", "controle da poluição"], "18.543": ["Recuperação de áreas", "recuperação de áreas"], "18.544": ["Rios e nascentes", "rios"], "18.545": ["Previsão do tempo", "previsão do tempo"],
  "19.571": ["Pesquisa", "pesquisa"], "19.572": ["Tecnologia", "tecnologia"], "19.573": ["Divulgação da ciência", "divulgação"],
  "20.605": ["Abastecimento", "abastecimento"], "20.606": ["Ajuda técnica no campo", "ajuda técnica"], "20.607": ["Irrigação", "irrigação"], "20.608": ["Apoio à produção", "apoio à produção"], "20.609": ["Controle de pragas e doenças", "controle de pragas"],
  "21.631": ["Reforma agrária", "reforma agrária"], "21.632": ["Colonização", "colonização"],
  "22.661": ["Atração de indústrias", "atração de indústrias"], "22.662": ["Produção industrial", "produção"], "22.663": ["Mineração", "mineração"], "22.664": ["Marcas e patentes", "marcas"], "22.665": ["Normas e qualidade", "normas"],
  "23.691": ["Apoio ao comércio", "comércio"], "23.692": ["Feiras e mercados", "feiras"], "23.693": ["Comércio com outros países", "comércio exterior"], "23.694": ["Crédito e finanças", "crédito"], "23.695": ["Turismo", "turismo"],
  "24.721": ["Correios", "correios"], "24.722": ["Telefone, TV e internet", "telefone e internet"], "25.751": ["Economia de energia", "economia de energia"], "25.752": ["Energia elétrica", "energia elétrica"], "25.753": ["Combustíveis", "combustíveis"], "25.754": ["Biocombustíveis", "biocombustíveis"],
  "26.781": ["Aeroporto", "aeroporto"], "26.782": ["Estradas", "estradas"], "26.783": ["Trens", "trens"], "26.784": ["Barcos e portos", "barcos"], "26.785": ["Transportes especiais", "transportes especiais"],
  "27.811": ["Esporte de competição", "competição"], "27.812": ["Esporte para todos", "esporte para todos"], "27.813": ["Lazer", "lazer"],
  "28.841": ["Troca de dívidas", "troca de dívidas"], "28.842": ["Troca de empréstimos de fora do Brasil", "troca de empréstimos de fora"], "28.843": ["Pagamento de dívidas", "dívidas"], "28.844": ["Empréstimos de fora do Brasil", "empréstimos de fora"], "28.845": ["Repasses", "repasses"], "28.846": ["Outros compromissos", "outros compromissos"], "28.847": ["Repasses para a educação", "repasses para a educação"],
};
export const parte = (cod) => PARTES[cod] ?? (cod.endsWith(".122") ? (cod === "10.122" ? ["Administração da saúde", "administração"] : ["Administração", "administração"]) : null);

/** As partes de pelo menos R$ 2, no máximo quatro; as outras viram uma só, com o nome delas. Tudo soma n. */
function fatias(n, partes) {
  const certas = partes.filter((p) => p.v > 0).sort((a, b) => b.v - a.v), cem = repartir(n, certas.map((p) => p.v));
  const vistas = certas.filter((p, i) => i < (certas.length === 4 ? 4 : 3) && cem[i] >= 2), resto = certas.slice(vistas.length);
  const saida = vistas.map((p, i) => ({ nome: p.nome, n: cem[i], cod: p.cod })), sobra = n - soma(saida.map((p) => p.n));
  if (resto.length && sobra > 0) saida.push({ nome: resto.length === 1 ? resto[0].nome : juntas(resto), n: sobra, cod: resto.length === 1 ? resto[0].cod : "resto" });
  return saida;
}
/** "Remédios, administração, vigilância e outros" */
const juntas = (resto) => {
  const nomes = [...new Set(resto.filter((p) => p.cod !== "x").map((p) => p.curto.split(" e ")[0]))];   // "entidades e empresas" vira "entidades": senão, "entidades e empresas e outros governos"
  return maiuscula(juntar([...nomes.slice(0, 3), ...(nomes.length > 3 || resto.some((p) => p.cod === "x") ? ["outros"] : [])]));
};

// ---- O resultado: um sinal de cada vez, nas palavras de quem lê. `de` diz de quantos é a conta (0: duas barras; -10: uma nota até 10). ----
/** "7 morrem", "1 morre", "nenhum morre", "todos morrem" (de 100). Abaixo de 2, o verbo fica no singular. */
const quantos = (v, n, um, muitos, genero = "o", cem = true) => (n === 0 ? `nenhum${genero === "a" ? "a" : ""} ${um}` : cem && n === 100 ? `tod${genero}s ${muitos}` : `${v} ${n < 2 ? um : muitos}`);
const POLICIA = "A polícia é do governo do estado.", URBANA = "O IBGE não contou a zona rural.", naRua = (um, muitos) => (v, n) => `Na parte urbana, de cada 100 moradores, ${quantos(v, n, um, muitos)}.`;
/** [o assunto no site, o nome no botão, de quantos, a frase, a explicação, a pergunta da página com o mesmo número] */
const SINAIS = {
  10: [
    ["vacinas", "Vacinas", 100, (v, n) => `De cada 100 bebês, ${quantos(v, n, "está com as vacinas em dia", "estão com as vacinas em dia")}.`, "A meta do país é 95."],
    ["pré-natal", "Pré-natal", 100, (v, n) => `De cada 100 grávidas, ${quantos(v, n, "fez 7 consultas ou mais", "fizeram 7 consultas ou mais", "a")}.`, "", "pre-natal"],
    ["internações que o posto poderia ter evitado", "Internações", 100, (v, n) => `De cada 100 internações pelo SUS, o posto poderia evitar ${n === 100 ? "todas" : v}.`, "Quanto menos, melhor."],
    ["parto perto de casa", "Parto", 100, (v, n) => `De cada 100 bebês, ${quantos(v, n, "nasce perto de casa", "nascem perto de casa")}.`, "Perto é a menos de 50 km.", "parto-longe"],
    ["morte de bebês", "Bebês", 1000, (v, n) => `De cada mil bebês, ${quantos(v, n, "morre antes de 1 ano", "morrem antes de 1 ano", "o", false)}.`, "Quanto menos, melhor."],
    ["duração da vida", "Vida", 0, (v) => `Aqui se vive ${v} anos, em média.`, ""],
  ],
  12: [
    ["creche", "Creche", 100, (v, n) => `De cada 100 crianças de 0 a 3 anos, ${quantos(v, n, "está na creche", "estão na creche", "a")}.`, "A meta do país é 50."],
    ["nota do 1º ao 5º ano", "1º ao 5º ano", -10, (v, n, doEstado) => `Do 1º ao 5º ano, a nota das escolas ${doEstado ? "do estado na cidade" : "da prefeitura"} é ${v}.`, "É a nota do Ideb, de 0 a 10."],
    ["nota do 6º ao 9º ano", "6º ao 9º ano", -10, (v, n, doEstado) => `Do 6º ao 9º ano, a nota das escolas ${doEstado ? "do estado na cidade" : "da prefeitura"} é ${v}.`, "É a nota do Ideb, de 0 a 10."],
    ["atraso na escola", "Atraso", 100, (v, n) => `De cada 100 alunos do fundamental, ${quantos(v, n, "está 2 anos ou mais atrasado", "estão 2 anos ou mais atrasados")}.`, "Quanto menos, melhor.", "serie-certa"],
  ],
  15: [
    ["asfalto", "Asfalto", 100, naRua("vive em rua pavimentada", "vivem em rua pavimentada"), URBANA], ["calçada", "Calçada", 100, naRua("tem calçada na rua", "têm calçada na rua"), URBANA],
    ["bueiro", "Bueiro", 100, naRua("tem bueiro na rua", "têm bueiro na rua"), URBANA], ["árvore na rua", "Árvore", 100, naRua("tem árvore na quadra", "têm árvore na quadra"), URBANA],
  ],
  17: [["água da rede", "Água", 100, (v, n) => `De cada 100 moradores, ${quantos(v, n, "recebe água da rede", "recebem água da rede")}.`, ""], ["esgoto", "Esgoto", 100, (v, n) => `De cada 100 moradores, ${quantos(v, n, "tem esgoto ligado à rede", "têm esgoto ligado à rede")}.`, ""]],
  16: [["casas apertadas", "Casas", 100, (v, n) => `De cada 100 casas, ${quantos(v, n, "tem mais de 3 pessoas por quarto", "têm mais de 3 pessoas por quarto", "a")}.`, "Quanto menos, melhor.", "casa"]],
  26: [["tempo até o trabalho", "Trajeto", 100, (v, n) => `De cada 100 trabalhadores, ${quantos(v, n, "leva mais de 1 hora até o trabalho", "levam mais de 1 hora até o trabalho")}.`, "Quanto menos, melhor.", "trajeto"], ["mortes no trânsito", "Trânsito", 0, (v, n) => `De cada 100 mil moradores, ${quantos(v, n, "morre no trânsito por ano", "morrem no trânsito por ano", "o", false)}.`, "Quanto menos, melhor."]],
  13: [["lugares de cultura", "Lugares", 5, (v, n) => `Dos 5 tipos de lugar de cultura, ${n === 0 ? "não há nenhum" : `há ${v}`} na cidade ou numa vizinha.`, "Os 5 tipos são biblioteca, museu, teatro, centro cultural e cinema. Vizinha é a que fica a até 30 km."]],
  18: [["vegetação perdida", "Vegetação", 0, (v, n) => (n === 0 ? "A medição não achou perda de vegetação nativa na cidade." : `A cidade perde por ano vegetação nativa em ${v}% da sua área.`), "Quanto menos, melhor."], ["área queimada", "Fogo", 0, (v, n) => (n === 0 ? "A medição não achou área queimada na cidade." : `O fogo queima por ano ${v}% da área da cidade.`), "Quanto menos, melhor."]],
  "06": [["homicídios", "Homicídios", 0, (v, n) => `De cada 100 mil moradores, ${quantos(v, n, "é vítima de homicídio por ano", "são vítimas de homicídio por ano", "o", false)}.`, POLICIA]],
  // O cadastro com 100 tem mais gente do que a cidade tem moradores (docs/indice-desenvolvimento/metodologia.md): não quer dizer "todos".
  "08": [["moradores vivendo com pouco", "Renda", 100, (v, n) => (n === 100 ? "O Cadastro Único tem mais gente de baixa renda do que a cidade tem moradores." : `De cada 100 moradores, ${quantos(v, n, "vive com pouco", "vivem com pouco")}.`), "Viver com pouco é estar no Cadastro Único com até meio salário mínimo por pessoa."]],
  11: [["emprego com carteira", "Emprego", 0, (v, n) => `Para cada 100 adultos, há ${v} ${n === 1 ? "emprego" : "empregos"} com carteira.`, ""]],
};
/** O gasto da prefeitura não explica tudo isso: fora da saúde e da escola, a pergunta é só como a cidade está. */
const PERGUNTA_RESULTADO = (cod) => (cod === "10" || cod === "12" ? ["Dá resultado?", "dá resultado?"] : ["Como está na cidade?", "como está na cidade?"]);
const numero = (t) => (t === null || t === undefined ? null : Number(t.replace(/\./g, "").replace(",", ".").replace(/[^\d.]/g, "")));
const porExtenso = (t) => t?.replace(/^< /, "menos de ").replace(/,0$/, "") ?? null;
const LADO = { m: "Melhor", i: "Parecido", p: "Pior" }, UM_SO = { Melhor: "Melhor que nas cidades parecidas", Parecido: "Parecido com as cidades parecidas", Pior: "Pior que nas cidades parecidas" };
function resultado(cod, linhas, aviso, pagina) {
  const sinais = (SINAIS[cod] ?? []).map(([curto, nome, de, frase, nota, igual]) => {
    const l = linhas.get(curto);
    if (!l || !/\d/.test(l.aqui) || (l.aqui === "100" && l.parecidas === "100")) return null;   // todos, aqui e nas parecidas: não diz nada
    // Os lugares de cultura são os que a pergunta da página conta hoje; o índice traz a média de três anos.
    const hoje = cod === "13" && /^<b>(\d)<\/b> dos 5/.exec(pagina.perguntas.cultura?.r[0] ?? "")?.[1];
    if (hoje) l.aqui = hoje;
    const sub = l.sub ?? "", v = numero(l.aqui), doEstado = / do governo do estado/.test(sub), nota10 = de === -10, [a, b] = nota10 ? [l.aqui, l.parecidas] : [porExtenso(l.aqui), porExtenso(l.parecidas)];
    const quando = de !== 100 && /(?:, |^Ideb )(\d{4}.*?)(?:, de 0 a 10.*)?$/.exec(sub)?.[1];
    // Quando a página tem uma pergunta só para este número, a etiqueta é a dela: as duas telas dizem a mesma coisa.
    const daPagina = igual && pagina.perguntas[igual]?.b.find((x) => x.t === "medida" && !x.n && x.e)?.lado, lado = l.lado ? LADO[daPagina ?? l.lado] : null;
    return {
      nome, de, v, par: numero(l.parecidas), t: [a, b], frase: frase(a, v, doEstado), lado,
      nota: [b ? `Nas cidades parecidas, ${b}${/^%/.test(sub) ? "%" : ""}.` : "", nota, doEstado ? "A prefeitura não tem nota nesta etapa." : "", /cidades vizinhas/.test(sub) ? "A conta junta as cidades vizinhas, onde muita gente daqui trabalha." : "",
        cod === "08" && v === 100 ? "O cadastro pode estar desatualizado." : "", quando ? `${/ a /.test(quando) ? "Média de" : "Dado de"} ${quando}.` : ""].filter(Boolean).join(" "),
    };
  }).filter(Boolean);
  if (!sinais.length) return null;
  const n = (x) => sinais.filter((s) => s.lado === x).length, bons = n("Melhor"), ruins = n("Pior"), com = sinais.filter((s) => s.lado).length;
  const curta = bons + ruins ? `${maiuscula(juntar([bons ? `melhor em ${bons}` : "", ruins ? `pior em ${ruins}` : ""].filter(Boolean)))} de ${com} ${com === 1 ? "sinal" : "sinais"}` : com === sinais.length ? "Parecido com as cidades parecidas" : `Veja ${sinais.length} sinais`;
  return { curta: sinais.length > 1 ? curta : UM_SO[sinais[0].lado] ?? "Veja o número", sinais, aviso };
}

// ---- Onde fica ----
const TIPOS = {
  "Posto ou unidade básica": ["posto de saúde", "postos de saúde"], "Urgência": ["unidade de urgência", "unidades de urgência"], "Hospital": ["hospital", "hospitais"], "Especialidades": ["centro de especialistas", "centros de especialistas"],
  "Saúde mental (CAPS)": ["centro de saúde mental", "centros de saúde mental"], "Exames": ["lugar de exames", "lugares de exames"], "Vacinação": ["lugar de vacinação", "lugares de vacinação"], "Atenção domiciliar": ["atendimento em casa", "atendimentos em casa"],
  "Vigilância em saúde": ["unidade de vigilância", "unidades de vigilância"], "Academia da saúde": ["academia da saúde", "academias da saúde"],
};
const VISTOS = [["Posto ou unidade básica", "posto"], ["Urgência", "urgencia"], ["Hospital", "hospital"]];
const OUTROS = { "Especialidades": "especialistas", "Saúde mental (CAPS)": "saúde mental", "Exames": "exames", "Vacinação": "vacinação", "Atenção domiciliar": "atendimento em casa", "Academia da saúde": "exercício" };
/** O posto de um presídio só atende quem está preso: continua na conta, mas quem procura um posto fica sabendo. */
export const noPresidio = (nome) => /\bpris[io]*na(?:l|is)?\b|\bde prisao\b|\bpenit(?:enci|\b)|\bcadeiao\b|(?<!\b(?:vila do|fernando) )\bpresidio|\bcadeia publica|\b(?:casa|centro|ala) de detencao|privad[ao]s de liberdade|\bde custodia e /.test(nome.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase());
export const SO_PRESOS = "Posto dentro de presídio, só para presos";

/** ibge → o ano das contas que a prefeitura entregou com valores impossíveis, pelo índice de gestão do site. */
export async function naoFechaDe(lib) {
  const { gestaoDe, docGestao } = await lib("indice-gestao");
  return (ibge) => (gestaoDe(ibge).det?.regras?.[4] === "inconsistente" ? docGestao.anoContas : undefined);
}
/** O mesmo aviso do alto da página da cidade: as contas deste ano podem estar erradas, ou falta entregar as de um ano mais novo. `avisosDe` é a do site.
 *  `naoFecha`: o ano de naoFechaDe; para ele, "não entregou" seria errado. */
export function avisosDasContas(avisosDe, c, naoFecha) {
  const dado = avisosDe(c.ibge, "mun").find((a) => a.tipo === "dado"), falta = (a) => a.motivos.every((m) => m.tipo === "falta");
  const faltam = dado?.anos.filter(falta).map((a) => a.ano).filter((a) => a > (c.ano ?? 0)).sort() ?? [], suspeitos = new Set(dado?.anos.filter((a) => !falta(a)).map((a) => a.ano) ?? []);
  const nunca = faltam.filter((a) => a !== naoFecha);
  const semEntregar = [nunca.length ? `A prefeitura não entregou ao Tesouro as contas de ${juntar(nunca.map(String))}.` : "", faltam.includes(naoFecha) ? `As contas de ${naoFecha} que a prefeitura entregou ao Tesouro não fecham.` : ""].filter(Boolean).join(" ");
  return { suspeitos, semEntregar, texto: [dado?.anos.some((a) => a.ano === c.ano) ? `Os números de ${c.ano} podem estar errados nas contas que a prefeitura entregou.` : "", semEntregar].filter(Boolean).join(" ") };
}

// ---- As contas de uma área, que servem para a prefeitura e para o estado (estados.mjs) ----
/** `dono`: as palavras de quem gasta (src/lugar.js); `AREAS`, o nome de cada área; `parte`, o de cada pedaço dela; `meioDe`, o gasto do meio entre as comparadas;
 *  `porAno`, quanto foi para cada área em cada ano: {ano: {ibge: [total, {área: valor}]}}; `minimo`, a parte da saúde e da educação abaixo da qual a conta está errada. */
export function contasDaArea({ dono, AREAS, parte, meioDe, moedaCurta, porAno, minimo = 0.05 }) {
  /** Em que gasta: em reais de cada R$ 100 ou, na área pequena, em reais do ano. */
  function dentro(c, cod, n) {
    const valor = {};
    for (const [sub, v] of Object.entries(c.s ?? {})) if (sub.startsWith(`${cod}.`) && v > 0) { const k = parte(sub) ? sub : "x"; valor[k] = (valor[k] ?? 0) + v; }
    const partes = Object.entries(valor).map(([sub, v]) => ({ cod: sub, v, nome: parte(sub)?.[0] ?? (Object.keys(valor).length > 1 ? "Outros gastos" : "Sem dizer em quê"), curto: parte(sub)?.[1] ?? "outros gastos" })).sort((a, b) => b.v - a.v);
    if (n >= 6) return fatias(n, partes);
    const vistas = partes.length <= 4 ? partes : partes.slice(0, 3), resto = partes.slice(vistas.length);
    return [...vistas.map((p) => ({ cod: p.cod, nome: p.nome, v: moedaCurta(p.v), p: p.v })), ...(resto.length ? [{ cod: "resto", nome: juntas(resto), v: moedaCurta(soma(resto.map((p) => p.v))), p: soma(resto.map((p) => p.v)) }] : [])].map((p, _, xs) => ({ ...p, p: Math.round((1000 * p.p) / soma(xs.map((x) => x.p))) / 10 }));
  }

  /** É muito ou pouco? O gasto por morador no ano, ao lado do da cidade do meio das parecidas. */
  function muito(c, cod, parecidas, errado) {
    const [, fala] = AREAS[cod], aqui = c.f[cod][0] / c.pop, meio = errado ? undefined : meioDe(c, cod), par = meio && certo(meio) > 0 ? meio : null;   // conta que pode estar errada não se compara
    if (certo(aqui) === 0) return null;   // menos de um centavo por morador: não há o que comparar
    // "A água aqui custa mais" pareceria a conta de água da pessoa: quem gasta é a prefeitura.
    const camara = cod === "01" && dono.camara, gasta = (quanto) => (camara ? `${dono.camara} ${quanto}.` : `${maiuscula(dono.quem)} gasta ${quanto} com ${fala}.`);
    const r = par ? aqui / par : null, dif = par ? certo(Math.abs(certo(aqui) - certo(par))) : 0;   // a conta que a pessoa consegue refazer com os dois números da tela
    const igual = r !== null && (Math.abs(r - 1) < 0.05 || dif === 0), semMeio = errado || meio === null || meio === undefined ? "" : `Mais da metade ${dono.dos} ${meio > 0 ? "gastou quase nada" : "não declarou gasto"} com isto.`;
    const frase = r === null ? gasta(`${reais(aqui)} por morador no ano`) : igual ? (camara ? `${camara} quase o mesmo que ${dono.nos}.` : `${maiuscula(dono.quem)} gasta com ${fala} quase o mesmo que ${dono.os}.`) : gasta(`${reais(dif)} a ${r > 1 ? "mais" : "menos"} por morador no ano`);
    return { frase, curta: r === null ? `${reais(aqui)} por morador` : igual ? `Quase o mesmo que ${dono.curto}` : `${r > 1 ? "Mais" : "Menos"} que ${dono.nos}`, aqui: certo(aqui), par: par ? certo(par) : null, nota: par ? parecidas : semMeio };
  }

  /** Mudou com os anos? Quanto a área levou de cada R$ 100 em cada ano com contas. */
  function mudou(c, cod, n, suspeitos) {
    const [, fala, , varios] = AREAS[cod], achados = new Map(), sempre = ["01", "04", "10", "12"].includes(cod);   // todo governo gasta com estas: zero é falta de dado; e menos de R$ 5 em saúde ou em escola é conta mal separada
    for (const [ano, cidades] of Object.entries(porAno)) {
      const conta = cidades[c.ibge];
      if (!conta) continue;
      const [total, areas] = conta, certas = Object.values(areas).filter((v) => v > 0), todas = soma(certas), v = Math.max(0, areas[cod] ?? 0), negativo = soma(Object.values(areas).filter((x) => x < 0));
      const estranho = suspeitos.has(Number(ano)) || ["10", "12"].some((k) => !(areas[k] > minimo * todas)) || Math.abs(todas / total - 1) > 0.1 || -negativo > 0.02 * total || (sempre && v === 0);
      achados.set(Number(ano), [Number(ano), todas ? (100 * v) / todas : 0, estranho ? 1 : 0]);
    }
    const existem = [...achados.keys()], anos = existem.length ? Array.from({ length: existem.at(-1) - existem[0] + 1 }, (_, i) => achados.get(existem[0] + i) ?? [existem[0] + i, 0, c.hist?.[existem[0] + i] !== undefined ? 1 : 2]) : [];   // 2: as contas não foram entregues
    const bons = anos.filter(([, , s]) => !s);
    if (bons.length < 3 || Math.max(...bons.map(([, v]) => v)) < 0.2) return null;   // de menos de 20 centavos não há história para contar
    const miudo = Math.max(...bons.map(([, v]) => v)) < 5, t = (v) => (v < 0.005 ? "menos de R$\u00a00,01" : miudo ? `R$\u00a0${nf2.format(v)}` : v < 0.5 ? "menos de R$\u00a01" : `R$\u00a0${nf.format(Math.round(v))}`);
    const vazio = dono.nada ?? "nada declarado", valor = ([ano, v, s]) => (s === 2 ? "sem as contas" : v === 0 ? (s ? "não separou" : vazio) : ano === c.ano && !miudo && n > 0 && !s ? `R$\u00a0${n}` : t(v));   // no ano da pilha, o mesmo número dela
    const dito = (v) => (/^menos/.test(v) ? 0 : numero(v)), a = bons[0], b = bons.at(-1), [x, y] = [valor(a), valor(b)], perto = (p, q) => Math.abs(p - q) < 0.05 * Math.max(p, q) && Math.abs(Math.round(p) - Math.round(q)) < 2, contra = (dito(y) - dito(x)) * (b[1] - a[1]) < 0, igual = a[1] > 0 && b[1] > 0 && (x === y || contra || perto(a[1], b[1])), agora = b[0] === c.ano;   // contra: pelos números da tela subiu, pelos exatos caiu
    const [leva, levava] = varios ? ["levam", "levavam"] : ["leva", "levava"], cem = "R$\u00a0100", pico = bons.reduce((p, q) => (q[1] > p[1] ? q : p));
    const nada = (ano) => `Em ${ano}, ${dono.semGasto ?? `${dono.quem} não declarou gasto com`} ${fala}.`;
    const [frase, curta] = a[1] < 0.05 && b[1] < 0.05 ? [`O ano em que ${fala} mais ${varios ? "levaram" : "levou"} foi ${pico[0]}: ${valor(pico)} de cada ${cem}. Em ${b[0]}, ${b[1] > 0 ? y : vazio}.`, `O maior ano foi ${pico[0]}`]
      : a[1] === 0 ? [`${nada(a[0])} Em ${b[0]}, ${/^menos|^R\$\u00a0[01](,|$)/.test(y) ? "foi" : "foram"} ${y} de cada ${cem}.`, `${maiuscula(vazio)} em ${a[0]}; em ${b[0]}, ${y}`]
      : b[1] === 0 ? [`Em ${a[0]}, ${fala} ${levava} ${x} de cada ${cem}. ${nada(b[0])}`, `${maiuscula(x)} em ${a[0]}; em ${b[0]}, ${vazio}`]
      : igual && !agora ? [`Em ${b[0]}, ${fala} ${levava} quase o mesmo que em ${a[0]}: ${y} de cada ${cem}.`, `Quase o mesmo de ${a[0]} a ${b[0]}`]
      : igual ? [`De cada ${cem}, ${fala} ${leva} quase o mesmo que em ${a[0]}: ${y}.`, `Quase o mesmo desde ${a[0]}`]
      : [`Em ${a[0]}, ${fala} ${levava} ${x} de cada ${cem}. Em ${b[0]}, ${y}.`, agora ? `${b[1] > a[1] ? "Subiu" : "Caiu"} de ${x} para ${y} desde ${a[0]}` : `De ${x} em ${a[0]} para ${y} em ${b[0]}`];
    const faltam = anos.filter(([, , s]) => s === 2).map(([ano]) => ano), trechos = faltam.reduce((l, ano) => { if (l.at(-1)?.[1] === ano - 1) l.at(-1)[1] = ano; else l.push([ano, ano]); return l; }, []);
    const notas = [
      anos.some(([, , s]) => s === 1) ? `Nos anos riscados, a conta que ${dono.quem} entregou não separa os gastos direito ou pode estar errada.` : "",
      faltam.length ? `Faltam as contas de ${juntar(trechos.map(([de, ate]) => (de === ate ? `${de}` : ate === de + 1 ? `${de} e ${ate}` : `${de} a ${ate}`)))}.` : "",
      miudo && n > 0 && b[0] === c.ano && Math.abs(b[1] - n) > 0.005 ? "Na pilha, os valores aparecem em reais inteiros." : "",
    ];
    return { frase, curta, anos: anos.map((k) => [k[0], Math.round(100 * k[1]) / 100, valor(k), ...(k[2] ? [k[2]] : [])]), nota: notas.filter(Boolean).join(" "), de: AREAS[cod][2] };
  }
  return { dentro, muito, mudou };
}

/** Prepara a conta para todas as cidades; devolve a função que faz o arquivo de uma. `pagina` é o que o converter.mjs leu da página dela;
 *  `porAno`, quanto cada cidade gastou em cada ano: {ano: {ibge: [total, {área: valor}]}}; `enderecos`, o de cada unidade de saúde (enderecos.py). */
export async function areas({ lib }, porAno, enderecos = {}) {
  const { docCidades, medianaDa } = await lib("cidades"), { cidadeHistoria } = await lib("cidade-historia"), { cidadeSimples } = await lib("cidade-simples"), { NOME_AREA } = await lib("ficha-html");
  const { destinoDe, G } = await lib("destino"), { unidadesSaudeDe, escolasDe } = await lib("indicadores"), { nomeDoCadastro, moedaCurta } = await lib("formato"), { avisosDe } = await lib("avisos");
  const nome = (texto, c) => acentuar(nomeDoCadastro(texto ?? ""), c.nome), { dentro, muito, mudou } = contasDaArea({ dono: FALAS.cidade, AREAS, parte, meioDe: medianaDa, moedaCurta, porAno });
  const comContas = docCidades.cidades.filter((c) => c.ibge !== 53 && c.f && c.total?.[0] > 0);
  // O cadastro do SUS põe a ambulância junto da urgência, como se fosse um lugar: o site separa pelo tipo do cadastro.
  if (!comContas.some((c) => unidadesSaudeDe(c)?.unidades.some((x) => x.grupo === "Ambulância"))) throw new Error("as ambulâncias vieram junto da urgência: carga antiga das unidades de saúde");

  /** Quem recebe o dinheiro? Os mesmos reais da área, agora por quem recebe. */
  function quem(c, cod, n) {
    const d = cod === "10" || cod === "12" ? destinoDe(c, cod) : null, escola = cod === "12";
    // Esta conta vem de outra declaração (a mensal). Só vale quando fala do mesmo ano e de quase o mesmo dinheiro que a pilha, e quando traz a folha.
    if (!d || d.ano !== c.ano || !(d.valores[G.folha] > 0) || Math.abs(d.total / c.f[cod][0] - 1) > 0.3) return null;
    const v = d.valores, privado = v[G.entidades] + v[G.os] + v[G.empresas], partes = [
      escola ? { cod: "entidades", v: privado, nome: "Creches conveniadas e entidades", curto: "creches e entidades", frase: "creches conveniadas e outras entidades" }
        : { cod: "entidades", v: privado, nome: "Entidades e empresas", curto: "entidades e empresas", frase: "entidades e empresas que atendem no lugar da prefeitura" },
      { cod: "folha", v: v[G.folha], nome: "Servidores da prefeitura", curto: "servidores", frase: escola ? "professores e outros servidores da prefeitura" : "os servidores da prefeitura" },
      { cod: "terceirizados", v: v[G.terceirizados], nome: "Pessoal terceirizado", curto: "terceirizados", frase: "pessoal terceirizado" },
      { cod: "governos", v: v[G.governos], nome: "Outros governos e consórcios", curto: "outros governos", frase: "outros governos e consórcios" },
      escola ? { cod: "compras", v: v[G.prefeitura], nome: "Merenda, material, transporte e obras", curto: "merenda e material", frase: "merenda, material, transporte e obras" }
        : { cod: "compras", v: v[G.prefeitura], nome: "Serviços, remédios e material", curto: "serviços e remédios", frase: "serviços contratados, remédios, material e obras" },
    ];
    const linhas = fatias(n, partes), maior = linhas[0], p = partes.find((x) => x.cod === maior?.cod);
    if (!p) return null;
    // Como no site: sem nada para entidades na conta de cima, a lista só confundiria.
    const itens = (privado > 0 ? d.quem?.itens ?? [] : []).slice(0, 3).map((x) => ({ nome: nomeDeEntidade(x.nome, c.nome), v: Math.round(x.pago) }));
    return { frase: `Dos ${reais(n)}, ${reais(maior.n)} vão para ${p.frase}.`, curta: `${reais(maior.n)} vão para ${p.cod === "folha" ? "os servidores" : p.curto}`, partes: linhas.map(({ nome: t, n: k }) => ({ nome: t, n: k })), lista: itens.length ? { titulo: `Entidades e empresas de saúde que a prefeitura mais pagou em ${d.quem.ano}`, itens, nota: "É tudo o que ela pagou a cada uma no ano, de qualquer área. Uma parte pode estar acima, em serviços." } : null };
  }

  /** Onde sou atendido? As unidades da prefeitura, com o bairro. */
  function postos(c) {
    const unidades = unidadesSaudeDe(c)?.unidades ?? [], ambulancias = unidades.filter((x) => x.grupo === "Ambulância").length;
    const lugares = unidades.filter((x) => x.grupo !== "Ambulância" && x.grupo !== "Vigilância em saúde");   // a vigilância não atende quem chega
    if (!lugares.length) return null;
    const um = (k, g) => TIPOS[g]?.[k === 1 ? 0 : 1] ?? g.toLowerCase();
    const tipos = VISTOS.map(([g, tipo]) => { const n = lugares.filter((x) => x.grupo === g).length; return { n, nome: um(n, g), tipo }; });
    const vistos = tipos.filter((x) => x.n), resto = lugares.filter((x) => !VISTOS.some(([g]) => g === x.grupo)), deQue = juntar([...new Set(resto.map((x) => OUTROS[x.grupo] ?? x.grupo.toLowerCase()))]);
    return {
      frase: lugares.length === 1 ? "A prefeitura mantém 1 lugar de atendimento." : `A prefeitura mantém ${nf.format(lugares.length)} lugares de atendimento.`,
      curta: maiuscula(juntar(vistos.map((x) => x.nome.replace(/ de saúde$/, "").replace(/^unidades? de /, "")))) || "Os lugares da prefeitura",
      tipos: vistos, outros: [resto.length ? `Há mais ${resto.length === 1 ? "1 lugar" : `${nf.format(resto.length)} lugares`}, de ${deQue}.` : "", ambulancias ? `A prefeitura também tem ${ambulancias === 1 ? "1 ambulância" : `${nf.format(ambulancias)} ambulâncias`}.` : ""].filter(Boolean).join(" "), busca: "Bairro ou posto",
      lista: lugares.map((x) => [nome(x.nome, c), noPresidio(x.nome) ? SO_PRESOS : maiuscula(um(1, x.grupo)), nome(x.bairro, c), ...onde(x, c)]),
    };
  }
  const onde = (x, c) => { const [rua, telefone, cep] = enderecos[String(x.cnes).padStart(7, "0")] ?? []; return rua || telefone ? [nome(rua, c), telefone ?? "", cep ?? ""] : []; };
  /** Quais são as escolas? As da prefeitura, com o bairro, os alunos e a nota. */
  function escolas(c) {
    const e = escolasDe(c), l = e?.escolas ?? [];
    if (!l.length) return null;
    const nota = (v) => String(v).replace(".", ",").replace(/^(\d+)$/, "$1,0"), notas = (x) => { const n = (x.ideb ?? []).filter((v) => v !== null && v !== undefined).map(nota); return n.length ? `nota ${juntar(n)}` : ""; };
    return {
      frase: l.length === 1 ? `A prefeitura tem 1 escola, com ${nf.format(e.alunos)} alunos.` : `A prefeitura tem ${nf.format(l.length)} escolas, com ${nf.format(e.alunos)} alunos.`, curta: l.length === 1 ? "1 escola da prefeitura" : `${nf.format(l.length)} escolas da prefeitura`,
      tipos: [{ n: l.length, nome: l.length === 1 ? "escola da prefeitura" : "escolas da prefeitura", tipo: "escola" }, ...(e.estaduais ? [{ n: e.estaduais, nome: e.estaduais === 1 ? "escola do estado na cidade" : "escolas do estado na cidade", tipo: "escola" }] : [])], outros: "", busca: "Bairro ou escola",
      lista: l.map((x) => [nome(x.nome, c), [x.alunos ? `${nf.format(x.alunos)} ${x.alunos === 1 ? "aluno" : "alunos"}` : "", notas(x)].filter(Boolean).join(" · "), nome(x.bairro, c)]),
    };
  }

  const naoFecha = await naoFechaDe(lib);
  return async function (c, pagina) {
    if (!comContas.includes(c)) return null;
    const h = await cidadeHistoria(c), linhas = new Map((await cidadeSimples(c)).linhas.map((l) => [l.curto, l])), { suspeitos, texto: aviso } = avisosDasContas(avisosDe, c, naoFecha(c.ibge));
    const faixa = docCidades.faixas[c.faixa], parecidas = `Parecidas são as ${nf.format(docCidades.medianas[c.ano][c.faixa].n)} cidades ${/^de /.test(faixa) ? faixa : `com ${faixa}`} que entregaram as contas de ${c.ano}. O número delas é o da cidade do meio.`;
    const emCem = (n) => (n ? {} : { texto: "menos de R$\u00a01" }), nomeDa = (cod) => AREAS[cod]?.[5] ?? h.areas.find((a) => a.cod === cod)?.nome ?? NOME_AREA[cod] ?? docCidades.funcoes[cod];
    const doc = { ibge: c.ibge, ano: c.ano, total: Math.round(soma(Object.values(c.f).map(([v]) => v))), ...(aviso ? { aviso } : {}), areas: h.areas.map((a) => ({ cod: a.cod, id: a.cod === "outras" ? "outras" : AREAS[a.cod][0], nome: AREAS[a.cod]?.[5] ?? a.nome, sub: a.cod === "02" ? "advogados da prefeitura e ações na Justiça" : a.sub, n: a.n, ...emCem(a.n) })) };
    const total = soma(doc.areas.map((a) => a.n));
    if (total !== 100) throw new Error(`${c.nome}: as áreas somam ${total}`);
    // As que a pilha junta em "Outras": os reais dela, repartidos.
    const naPilha = new Set(doc.areas.map((a) => a.cod)), resto = Object.entries(c.f).filter(([cod, [v]]) => v > 0 && !naPilha.has(cod)).sort((a, b) => b[1][0] - a[1][0]), outras = doc.areas.find((a) => a.cod === "outras");
    if (outras) { const ns = repartir(outras.n, resto.map(([, [v]]) => v)); doc.outras = resto.map(([cod, [v]], i) => ({ cod, id: AREAS[cod][0], nome: nomeDa(cod), n: ns[i], v: moedaCurta(v), ...emCem(ns[i]) })); }

    doc.abertas = {};
    for (const a of [...doc.areas.filter((x) => x.cod !== "outras"), ...(doc.outras ?? [])]) {
      const [id, fala, de, , cap] = AREAS[a.cod], historia = h.historias.find((x) => x.id === id), perguntas = [], por = (k, p, prox, tipo, r) => { if (r) perguntas.push({ id: k, p, prox, tipo, ...r }); };
      por("muito", "É muito ou pouco?", "é muito ou pouco?", "muito", muito(c, a.cod, parecidas, suspeitos.has(c.ano)));
      por("resultado", ...PERGUNTA_RESULTADO(a.cod), "resultado", resultado(a.cod, linhas, historia?.aviso ?? "", pagina));
      if (a.n >= 4) por("quem", "Quem recebe o dinheiro?", "quem recebe?", "quem", quem(c, a.cod, a.n));
      if (a.cod === "10") por("onde", "Onde sou atendido?", "onde sou atendido?", "onde", postos(c));
      if (a.cod === "12") por("onde", "Quais são as escolas?", "quais são as escolas?", "onde", escolas(c));
      for (const k of DA_PAGINA[a.cod] ?? []) if (pagina.perguntas[k]) { const p = pagina.perguntas[k].p; por(k, p, p.charAt(0).toLowerCase() + p.slice(1), "pagina", { curta: curta(pagina.perguntas[k]) }); }
      por("mudou", "Mudou com os anos?", "mudou com os anos?", "mudou", mudou(c, a.cod, a.n, suspeitos));
      const partes = dentro(c, a.cod, a.n);
      if (a.n >= 6 && partes.length && soma(partes.map((p) => p.n)) !== a.n) throw new Error(`${c.nome}: as partes ${de} não somam ${a.n}`);
      doc.abertas[id] = { cod: a.cod, nome: a.nome, fala, de, n: a.n, v: moedaCurta(c.f[a.cod][0]), ...emCem(a.n), partes, perguntas, ...(cap && pagina.capitulos.some((x) => x.id === cap) ? { cap } : {}) };
    }
    return doc;
  };
}
