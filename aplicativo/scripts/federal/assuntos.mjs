// As palavras do governo federal no aplicativo: as áreas da pilha de R$ 100, os assuntos e as perguntas de cada um. Os números são de scripts/federal.mjs.

/** As partes de uma área: [nome, serve para esta linha do orçamento?]. A primeira que serve leva a linha; o que sobra é `outros`. */
const acao = (...cods) => (l) => cods.includes(l.acao), sub = (...cods) => (l) => cods.includes(l.subfuncao), grupo = (cod) => (l) => l.gnd === cod;

/** Na área que não diz as partes dela, pelo tipo do gasto. */
export const POR_TIPO = [["Servidores", grupo("1")], ["Obras e equipamentos", grupo("4")], ["Empréstimos", grupo("5")]], O_RESTO = "Serviços, projetos e dia a dia";
/** O que é o gasto do fundo que paga a polícia, a saúde e a educação de Brasília (Constituição, artigo 21, XIV, e Lei 10.633, de 2002). */
export const FUNDO_DO_DF = ["00WW", "00WX", "00WY", "00NS", "009T", "00QN", "00FM", "0312", "00Q2", "00RS", "00NR", "00NT"];
const DESDE_2016 = { desde: 2016, dosAnos: "A conta começa em 2016. Antes, os militares da reserva eram contados em Aposentadorias, e não na Defesa." };

/** Pelo código da área (scripts/federal.mjs, areaDe). `pilha`: aparece sozinha; as outras ficam em "Outras áreas". `cor`: a área daqui com o mesmo desenho e a mesma cor.
 *  "Mudou com os anos?": `desde`, o primeiro ano que se compara; `dosAnos`, o aviso embaixo; `frase`, a resposta no lugar da conta; `semAnos`, sem a pergunta; `comEmprestimos`, diz como seria sem eles.
 *  `doAno`: o que a nota diz a mais, conforme o resultado do Banco Central no ano. */
export const AREAS = {
  "09": { pilha: 1, id: "aposentadorias", nome: "Aposentadorias e pensões", fala: "aposentadorias e pensões", de: "de aposentadorias e pensões", varios: 1, sub: "INSS e servidores", cap: "aposentados",
    partes: [["Servidores e militares", acao("0181", "0179")]], outros: "INSS", ...DESDE_2016 },
  divida: { pilha: 1, id: "divida", cor: "28", nome: "Dívida pública", fala: "a dívida", de: "da dívida", varios: 0, sub: "juros e parcelas", cap: "divida", mais: "Mais sobre a dívida", nota: "É o que foi usado no ano para pagar juros e parcelas. Não é o tamanho da dívida, que cresceu.",
    partes: [["Juros", grupo("2")], ["Parcelas", grupo("6")]] },
  repasses: { pilha: 1, id: "repasses", cor: "16", nome: "Estados e cidades", fala: "os repasses a estados e cidades", de: "dos repasses a estados e cidades", varios: 1, sub: "o que ele repassa", cap: null, nota: "O que vai para o SUS das cidades está dentro de Saúde.",
    partes: [["Fundo das cidades (FPM)", acao("0045")], ["Fundo dos estados (FPE)", acao("0044")], ["Educação básica", sub("847")], ["Petróleo e minérios", acao("0A53", "0547", "0546", "0223")], ["Fundo do Distrito Federal", acao(...FUNDO_DO_DF)]], outros: "Outros repasses" },
  "08": { pilha: 1, id: "assistencia", nome: "Assistência social", fala: "a assistência social", de: "da assistência social", varios: 0, sub: "Bolsa Família e BPC", cap: "bolsa-familia", mais: "Mais sobre Bolsa Família e BPC",
    partes: [["Bolsa Família", acao("8442")], ["BPC, para idosos e pessoas com deficiência", acao("00IN", "00H5")]], outros: "Auxílio gás e outros" },
  10: { pilha: 1, id: "saude", nome: "Saúde", fala: "a saúde", de: "da saúde", varios: 0, sub: "SUS, vacinas e remédios", cap: "saude", mais: "Todos os números da saúde",
    partes: [["Hospitais e exames", sub("302")], ["Postos de saúde", sub("301")], ["Remédios", sub("303")]], outros: "Vacinas, administração e outros" },
  12: { pilha: 1, id: "educacao", nome: "Educação", fala: "a educação", de: "da educação", varios: 0, sub: "universidades e Fundeb", cap: "educacao", mais: "Todos os números da educação",
    partes: [["Universidades e hospitais delas", sub("364", "302")], ["Fundeb, a parte dele", acao("00SB")]], outros: "Institutos, merenda, livros e outros" },
  bc: { pilha: 1, id: "banco-central", cor: "04", nome: "Banco Central", fala: "o Banco Central", de: "do Banco Central", varios: 0, sub: "cobrir o prejuízo dele", cap: "bc", mais: "Mais sobre o Banco Central", nota: "É o dinheiro que o governo federal usou para cobrir um prejuízo antigo do Banco Central.",
    doAno: ([, resultado, , doTesouro] = []) => resultado < 0 && doTesouro === 0 && "O do próprio ano saiu da reserva do banco.",
    frase: ["Só há gasto nos anos em que o governo federal teve de cobrir um prejuízo do Banco Central.", "Só nos anos em que cobriu prejuízo"] },
  11: { pilha: 1, id: "trabalho", nome: "Trabalho", fala: "o trabalho", de: "do trabalho", varios: 0, sub: "seguro-desemprego e abono", cap: null,
    partes: [["Seguro-desemprego", acao("00H4")], ["Abono salarial", acao("0581")]], outros: "Dinheiro para o BNDES emprestar e outros" },
  "05": { pilha: 1, id: "defesa", nome: "Defesa", fala: "a Defesa", de: "da Defesa", varios: 0, sub: "Forças Armadas", cap: "defesa", mais: "Mais sobre a Defesa e os militares", nota: "As pensões dos militares estão dentro de Aposentadorias e pensões.", ...DESDE_2016,
    partes: [["Militares na reserva", acao("214H")], ["Militares na ativa", acao("2867")]], outros: "Aviões, navios, hospitais e outros" },
  emprestimos: { id: "emprestimos", cor: "23", nome: "Empréstimos", fala: "os empréstimos", de: "dos empréstimos", varios: 1, cap: "credito", mais: "Mais sobre os empréstimos do governo",
    nota: "Há mais empréstimos dentro de Trabalho, Agricultura, Meio ambiente e Ciência.",
    partes: [["Casa própria", acao("00XF", "00AF")], ["Empresas do Norte, Nordeste e Centro-Oeste", acao("0030", "0031", "0534", "0029", "0355", "0E83", "0353")], ["Empresas que exportam", acao("00XO")], ["Hospitais, escolas e outras obras", acao("00X6")], ["Compensação a empresas pela reforma dos impostos", acao("00XB")]], outros: "Caminhões, aviões, portos e outros" },
  encargos: { id: "encargos", cor: "03", nome: "Dívidas antigas e indenizações", fala: "dívidas antigas e indenizações", de: "de dívidas antigas e indenizações", varios: 1, cap: null,
    partes: [["Dívida antiga da casa própria (FCVS)", acao("00Q3")], ["Seguro do agricultor (Proagro)", acao("0265")], ["Processos perdidos na Justiça", acao("0625", "0022", "00N2", "0734", "00QG")]], outros: "Anistiados, conta de luz e outros", semAnos: 1 },
  20: { id: "agricultura", nome: "Agricultura", fala: "a agricultura", de: "da agricultura", varios: 0, cap: null, comEmprestimos: 1,
    partes: [["Empréstimos a produtores", grupo("5")], ["Juro mais baixo para o produtor", acao("0281", "0301", "0294", "0298")], ["Servidores", grupo("1")]], outros: "Pesquisa, seguro rural e outros" },
  19: { id: "ciencia", nome: "Ciência e tecnologia", fala: "a ciência", de: "da ciência", varios: 0, cap: null, comEmprestimos: 1,
    partes: [["Empréstimos para empresas inovarem", grupo("5")], ["Servidores", grupo("1")]], outros: "Pesquisa, bolsas e outros" },
  "04": { id: "administracao", nome: "Administração", fala: "a administração", de: "da administração", varios: 0, nota: "Os ministérios que cuidam da administração e a Receita Federal, que cobra os impostos.", cap: "ministerios", mais: "Mais sobre os ministérios" },
  18: { id: "ambiente", nome: "Meio ambiente", fala: "o meio ambiente", de: "do meio ambiente", varios: 0, cap: null, comEmprestimos: 1,
    partes: [["Empréstimos do Fundo Clima", acao("00J4")], ["Servidores", grupo("1")]], outros: "Água, fiscalização e outros" },
  "06": { id: "seguranca", nome: "Segurança", fala: "a segurança", de: "da segurança", varios: 0, cap: null, nota: "A Polícia Federal, a Polícia Rodoviária Federal, a defesa civil e o dinheiro para a segurança dos estados." },
  26: { id: "transporte", nome: "Estradas e transporte", fala: "estradas e transporte", de: "de estradas e transporte", varios: 1, nota: "Estradas federais, ferrovias, portos e aeroportos.", cap: "obras", mais: "Mais sobre as obras federais" },
  15: { id: "cidades", nome: "Obras nas cidades", fala: "obras nas cidades", de: "de obras nas cidades", varios: 1, nota: "Asfalto, praças e transporte nas cidades.", cap: "obras", mais: "Mais sobre as obras federais" },
  21: { id: "terra", nome: "Reforma agrária", fala: "a reforma agrária", de: "da reforma agrária", varios: 0, cap: null, nota: "Terra, crédito e assistência para famílias assentadas." },
  23: { id: "comercio", cor: "22", nome: "Comércio e serviços", fala: "comércio e serviços", de: "de comércio e serviços", varios: 1, cap: null, nota: "Turismo e crédito para empresas que exportam." },
  "07": { id: "exterior", nome: "Relações com outros países", fala: "as relações com outros países", de: "das relações com outros países", varios: 1, cap: null, nota: "As embaixadas, os consulados e quem trabalha neles." },
  24: { id: "comunicacoes", nome: "Comunicações", fala: "as comunicações", de: "das comunicações", varios: 1, cap: null, nota: "Inclui empréstimos para ampliar as redes de telefone e internet." },
  13: { id: "cultura", nome: "Cultura", fala: "a cultura", de: "da cultura", varios: 0, cap: null, nota: "Cinema, festas, museus e o patrimônio histórico." },
  27: { id: "esporte", nome: "Esporte", fala: "o esporte", de: "do esporte", varios: 0, cap: null, nota: "Quadras e ginásios nas cidades, projetos de esporte e a bolsa dos atletas." },
  22: { id: "industria", nome: "Indústria", fala: "a indústria", de: "da indústria", varios: 0, cap: null, nota: "Inclui quem confere balanças e produtos (Inmetro) e quem registra marcas e patentes (INPI)." },
  14: { id: "direitos", nome: "Direitos e cidadania", fala: "direitos e cidadania", de: "de direitos e cidadania", varios: 1, cap: null, nota: "A proteção dos povos indígenas e a defesa dos direitos humanos." },
  25: { id: "energia", nome: "Energia", fala: "a energia", de: "da energia", varios: 0, cap: null, nota: "Inclui as indústrias nucleares e a fiscalização da luz e dos combustíveis." },
  "03": { id: "advocacia", nome: "Advogados do governo", fala: "os advogados do governo", de: "dos advogados do governo", varios: 1, cap: null, nota: "Quem defende o governo nos processos. A maior parte dos salários deles está em Administração." },
  17: { id: "saneamento", nome: "Água e esgoto", fala: "água e esgoto", de: "de água e esgoto", varios: 1, cap: null, nota: "Obras de água, de esgoto e contra enchentes nas cidades." },
  16: { id: "habitacao", nome: "Casas", fala: "as casas", de: "das casas", varios: 1, cap: null, nota: "Os financiamentos da casa própria, do Minha Casa, Minha Vida, estão em Empréstimos." },
  99: { id: "reserva", cor: "28", nome: "Reserva", fala: "a reserva", de: "da reserva", varios: 0, cap: null },
};

/** "73 das 1.137 obras de transporte na lista do TCU". */
const paradas = (tipo, nome) => (q) => { const [, n, de] = /^([\d.]+) paradas, de ([\d.]+)$/.exec(q.b.flatMap((b) => (b.t === "lista" ? b.l : [])).find((l) => l.n.startsWith(tipo))?.s ?? "") ?? []; return n && `${n} das ${de} obras ${nome} na lista do TCU`; };

/** As perguntas que abrem dentro de uma área: [pergunta, o nome dela ali, a resposta curta dali]. A resposta é a primeira frase; ou estas, pelo número; ou o que a função acha na pergunta.
 *  Com {p, curta, lugar, vai}, a linha abre na cidade ou no estado de quem usa: {em} vira "em Uberlândia", `assunto` é o do Início que diz quanto sai do governo federal, e `df`, o que
 *  muda em Brasília, que não tem prefeitura. */
export const DA_PAGINA = {
  10: [["minha-cidade", { p: "Quanto é para a minha cidade?", curta: "De cada R$\u00a0100 usados na saúde {em}, {n} do governo federal", lugar: "cidade", vai: "#/inicio/saude", assunto: "saude" }], ["saude-com-o-que"], ["saude-remedios"], ["saude-repasses"]],
  12: [["minha-cidade", { p: "Quanto é para a minha cidade?", curta: "De cada R$\u00a0100 usados na educação {em}, {n} do governo federal", lugar: "cidade", vai: "#/inicio/educacao", assunto: "educacao" }], ["educacao-com-o-que"], ["educacao-universidades"], ["educacao-escola"]],
  repasses: [["minha-cidade", { p: "Quanto chega {em}?", curta: "De onde vem o dinheiro da prefeitura", lugar: "cidade", vai: "#/cap/de-onde", df: { curta: "De onde vem o dinheiro do governo de Brasília", vai: "#/p/receitas" } }], ["meu-estado", { p: "Quanto chega {em}?", curta: "O que o estado recebe e o que ele cobra", lugar: "estado", vai: "#/estado/p/receitas" }], ["repasses-obrigado"]],
  divida: [["divida-conta"], ["divida-quem-empresta-ao-governo", "Para quem ele deve?"], ["divida-quando-a-divida-vence", "Quando vence?"]],
  "09": [["aposentados-quanto"], ["aposentados-quantos"], ["lei-contribuicao", , 2], ["aposentados-idade"], ["aposentados-campo"]],
  "08": [["assistencia-familias"], ["assistencia-direito"], ["lei-bpc"]],
  bc: [["bc-resultado", , [1, 2, 3]], ["bc-destino"], ["bc-custo"]],
  "05": [["defesa-para-onde", , 2], ["defesa-quantos"], ["defesa-muito-ou-pouco"]],
  11: [["bndes-de-onde"]],
  emprestimos: [["credito-quanto-custa", "Quanto custa o juro mais baixo?", (q) => { const [, todo] = /^<b>([^<]+)<\/b>/.exec(q.r[0]) ?? [], [, fora] = /Os outros (R\$\s[\d.,]+\s\S+) ninguém desembolsa/.exec(q.r[0]) ?? []; return todo && fora && `${todo}, somando todos os programas. ${fora} disso não saem do orçamento`; }], ["credito-o-que-e"]],
  26: [["obras-paradas", "Quantas obras estão paradas?", paradas("Transporte", "de transporte")]],
  15: [["obras-paradas", "Quantas obras estão paradas?", paradas("Urbanismo", "em ruas e praças")]],
  "04": [["ministerios-quanto"]],
};

/** As páginas do site que já são feitas de perguntas: [o começo do nome das perguntas, o endereço]. */
export const PAGINAS = [
  ["divida", "divida"], ["juros", "juros"], ["lei", "gastos-obrigatorios"], ["regra", "regra-fiscal"], ["previsoes", "previsoes"], ["carga", "impostos/carga-e-renuncias"], ["bc", "tesouro-e-banco-central"], ["credito", "credito-publico"], ["defesa", "defesa"],
];

/** Os assuntos, na ordem do aplicativo: {id, n: o nome, k: o nome curto, s: o que há dentro, paginas, de: os arquivos desta pasta, q: as que vêm primeiro, a: o endereço no site}. */
export const CAPITULOS = [
  { id: "para-onde", n: "Para onde vai o dinheiro", k: "Para onde vai", s: "O gasto de cada área e o que mudou com os anos", de: ["gasto"], a: "/explorer/" },
  { id: "de-onde", n: "De onde vem o dinheiro", k: "De onde vem", s: "Os impostos, e quem recebe cada um", de: ["receita"], a: "/impostos/" },
  { id: "carga", n: "Os impostos e os descontos", k: "Impostos e descontos", s: "Quanto o país paga e quem não paga", paginas: ["carga"], a: "/impostos/carga-e-renuncias/" },
  { id: "divida", n: "A dívida do governo federal", k: "Dívida", s: "Quanto é, por que cresce e para quem ele deve", q: ["divida-conta"], de: ["divida"], paginas: ["divida"], a: "/divida/" },
  { id: "juros", n: "Quem decide o juro?", k: "Juros", s: "A Selic, a inflação e quanto isso custa", paginas: ["juros"], a: "/juros/" },
  { id: "bc", n: "Tesouro e Banco Central", k: "Banco Central", s: "O que cada um faz e de onde vem o prejuízo", paginas: ["bc"], a: "/tesouro-e-banco-central/" },
  { id: "lei", n: "O que a lei obriga a gastar", k: "O que a lei obriga", s: "O que já vem decidido antes do orçamento", paginas: ["lei"], a: "/gastos-obrigatorios/" },
  { id: "regra", n: "O limite de gasto", k: "Limite de gasto", s: "A regra fiscal, a meta e se ela foi cumprida", paginas: ["regra"], a: "/regra-fiscal/" },
  { id: "previsoes", n: "O governo acerta a previsão?", k: "Previsões", s: "O que o orçamento espera e o que acontece", paginas: ["previsoes"], a: "/previsoes/" },
  { id: "saude", n: "A saúde", k: "Saúde", s: "Hospitais, remédios, vacinas e o que vai para as cidades", de: ["saude"], a: "/explorer/" },
  { id: "educacao", n: "A educação", k: "Educação", s: "Universidades, Fundeb, merenda e Fies", de: ["educacao"], a: "/explorer/" },
  { id: "aposentados", n: "Os aposentados", k: "Aposentados", s: "Quantos são, com que idade e quanto custa", de: ["aposentados"], a: "/gastos-obrigatorios/" },
  { id: "bolsa-familia", n: "Bolsa Família e BPC", k: "Bolsa Família", s: "Quem tem direito, quantos recebem e quanto custa", de: ["assistencia"], a: "/gastos-obrigatorios/" },
  { id: "emendas", n: "As emendas dos políticos", k: "Emendas", s: "Quem manda, quanto e para onde", de: ["emendas"], a: "/emendas/" },
  { id: "politicos", n: "Os políticos", k: "Políticos", s: "Quanto custa um mandato e o que cada um manda", de: ["politicos"], a: "/politicos/" },
  { id: "ministerios", n: "Os ministérios", k: "Ministérios", s: "Quanto cada um gasta e com o quê", de: ["ministerios"], a: "/orgaos/" },
  { id: "salarios", n: "Os salários dos servidores", k: "Salários", s: "Quanto custam e quem ganha acima do teto", de: ["salarios"], a: "/supersalarios/" },
  { id: "compras", n: "As compras", k: "Compras", s: "Quanto ele compra e a que preço", de: ["compras"], a: "/contratos/" },
  { id: "obras", n: "As obras", k: "Obras", s: "As que estão paradas e quanto já custaram", de: ["obras"], a: "/obras/" },
  { id: "defesa", n: "A Defesa e os militares", k: "Defesa", s: "Salários, pensões e equipamentos", paginas: ["defesa"], a: "/defesa/" },
  { id: "credito", n: "Os empréstimos do governo", k: "Empréstimos", s: "O crédito com juro definido por regra e o BNDES", paginas: ["credito"], de: ["bndes"], a: "/credito-publico/" },
];

/** As perguntas das páginas que aqui precisam de outro nome: a resposta é a mesma. */
export const NOMES = {
  "divida-quanto-o-governo-federal-deve": "A dívida está maior do que antes?", "bc-na-divida": "O que o Banco Central tem e deve entra na dívida?", "lei-para-onde": "Para onde vai o gasto obrigatório?", "lei-servidores": "O gasto com servidores cresceu?",
  "carga-estados": "Quanto os estados deixam de cobrar?", "credito-sempre-foi": "O crédito com regra sempre foi desse tamanho?", "credito-mais-baixo": "O juro do crédito com regra é mais baixo?", "credito-quanto-custa": "Quanto o crédito com regra custa ao governo?",
  "credito-de-onde": "De onde vem o dinheiro desse crédito?", "defesa-para-onde": "Em que a Defesa gasta?", "defesa-comparacao": "Como fica a contribuição dos militares perto das outras?", "defesa-mudou": "A contribuição dos militares já foi menor?", "defesa-fecho": "A Defesa gasta mais com pessoas ou com equipamento?",
  "divida-isso-e-muito": "A dívida do Brasil é grande?", "divida-o-que-aconteceu-na-pandemia": "O que aconteceu com a dívida na pandemia?", "regra-fecho": "O que a regra faz e o que ela não faz?", "divida-por-que-o-juro-e-tao-alto": "Quanto o juro está acima da inflação?",
};

/** O que o fim de cada página diz das contas feitas ali, quando fala do desenho dela: [trecho, o que entra no lugar]. */
export const CONTAS = {
  bc: [["os quadrados, ", ""], ["a conta do \"e se\"", "a conta das reservas com outro preço do dólar"]],
  carga: [["a conta do \"e se\"", "quanto voltaria a ser cobrado com renúncias menores"]],
};

/** Para onde vai, no aplicativo, uma ligação para uma página do site que não está em PAGINAS. */
export const ROTAS = {
  "/emendas": "#/cap/emendas", "/supersalarios": "#/cap/salarios", "/obras": "#/cap/obras", "/bndes": "#/p/bndes-quem", "/impostos": "#/cap/de-onde", "/politicos": "#/cap/politicos",
};

/** Os trechos das páginas que falam do desenho delas, de uma parte que não está aqui ou de um dia que já passou: [pergunta, trecho, o que entra no lugar]. */
export const TROCAS = [
  ["divida-e-os-estados-quanto-devem", "Ao lado de cada estado, a ", "Junto do nome de cada estado, a "],
  ["divida-por-que-a-divida-cresce", "</b> que o governo não pagou e somou ao que devia.", "</b> que se somaram a ela."],
  ["divida-por-que-a-divida-cresce", " de juros e R$ 1 trilhão de títulos vendidos além dos que foram pagos, quase todos em 2020 e 2025.", " de juros e o resto de títulos vendidos além dos que foram pagos, quase todos em 2020 e 2025."],
  ["divida-e-se", "É uma conta simples para ver o que cada alavanca faz. Na vida real, as três andam juntas: juro mais alto", "É uma conta simples. Na vida real, o juro, o crescimento e a sobra nas contas andam juntos: juro mais alto"],
  ["divida-isso-e-muito", "Quanto deve, em % do PIB", "Quanto cada país devia em 2025, em % do PIB"],
  ["divida-isso-e-muito", "Quanto paga de juros, em % do PIB", "Quanto cada país pagou de juros em 2025, em % do PIB"],
  ["divida-isso-e-muito", "<b>quase 3 anos</b> de salário", "Precisa de <b>quase 3 anos</b> de salário"],
  ["divida-isso-e-muito", "<b>pouco mais de 3 meses</b> de salário", "Precisa de <b>pouco mais de 3 meses</b> de salário"],
  ["juros-quem-vota", "Nove meses parada em 15%, a maior taxa desde 2006.", "De junho de 2025 a março de 2026, ficou parada em 15%, a maior taxa desde 2006."],
  ["juros-acompanha", "Selic e inflação em 12 meses, de 2014 a dezembro de 2026", "A Selic e a inflação em 12 meses, no fim de cada ano"],
  ["juros-tao-alto", "Esta página mostra as três e não escolhe um lado.", "Aqui estão as três, sem escolher um lado."],
  ["juros-tao-alto", "O governo deve o equivalente a 84%", "O governo, somando estados e cidades, deve o equivalente a 84%"],
  ["juros-tao-alto", "Veja na página da dívida", "Veja por que a dívida pesa cada vez mais"],
  ["juros-segue", "<r #/p/divida-quanto-o-governo-paga-de-juros>Veja os tipos de título na página da dívida</r>", "<r #/p/divida-e-se-a-selic-subir-1-ponto>Veja o que acontece se a Selic subir 1 ponto</r>"],
  ["juros-longo-mexe", "Sobretudo o <b>juro dos Estados Unidos</b>. E as surpresas sobre as contas do governo. Em duas das sete notícias que olhamos, ele mudou mais do que em 9 de cada 10 semanas.", "Os dados mostram que ele anda junto com o <b>juro dos Estados Unidos</b>. Às vezes, muda com uma surpresa nas contas do governo: foi assim em duas das sete notícias que olhamos."],
  ["juros-longo-mexe", "as linhas marcadas passaram disso.", "só as de 2022 e de 2024 passaram disso."],
  ["juros-resumo", "Tem a diretoria do Banco Central, que vota a Selic.", "É o tamanho da diretoria do Banco Central, que vota a Selic."],
  ["bc-na-divida", "<r #/p/divida-quanto-o-governo-federal-deve>A dívida bruta, a líquida e a conta do FMI</r>", "<r #/p/divida-isso-e-muito>Veja a dívida na conta do FMI</r>"],
  ["bc-titulos", "R$ 100 em títulos do Tesouro", "Com quem estão os títulos do Tesouro"],
  ["bc-dolar-sobe", "E se o dólar estivesse em...", "Quanto as reservas valeriam com outro preço do dólar"],
  ["bc-dolar-sobe", "Como estava no fim de novembro de 2026: dólar a R$ 5,55. As reservas valiam", "Com o dólar do fim de novembro de 2026, a R$ 5,55"],
  ["bc-resultado", "O número do ano só fecha em dezembro.", "O número do ano fechado ainda não saiu."],
  ["regra-a-regra-segura-a-divida", "Faça a conta com outros números", "Veja para onde a dívida iria em 10 anos"],
  ["lei-salario-minimo", "E se o salário mínimo subir...", "Quanto o gasto federal cresce se o salário mínimo subir"],
  ["lei-reajuste", "O valor de 2027 é o do projeto de orçamento. O definitivo sai em dezembro, com a inflação fechada.", "O valor de 2027 é o que o projeto de orçamento previa, em agosto de 2026. O que vale é o do decreto, com a inflação fechada, e ainda não está aqui."],
  ["lei-bpc", "É o gasto grande que mais cresce.", "É um dos gastos que mais crescem."],
  ["lei-sobra", "A última coluna mostra quanto cada área levou de cada R$ 100 que o governo pôde escolher. Em amarelo, as duas que têm mínimo na Constituição.", "O número da direita é quanto cada área levou de cada R$ 100 que o governo pôde escolher. Saúde e educação têm um mínimo na Constituição."],
  ["carga-sobre-o-que", "A última coluna é de cada R$ 100 que o país produziu. As seis linhas somam R$ 32,40.", "O número da direita é de cada R$ 100 que o país produziu. Somados, dão R$ 32,40, com o arredondamento."],
  ["carga-estados", "Ainda sem dado no site:", "Ainda não temos:"],
  ["carga-ano-seguinte", "Ler a diferença de R$ 186 bilhões entre 2026 e 2027 como um corte seria um erro.", "Ler a diferença entre 2026 e 2027 como um corte seria um erro."],
  ["carga-limite", "E se as renúncias de 2025 fossem menores...", "Se as renúncias fossem menores, quanto voltaria a ser cobrado, no máximo"],
  ["carga-limite", " Os botões são reais de cada R$ 100 que o país produz.", ""],
  ["previsoes-quando-erra", "E se vier 1 ponto abaixo do previsto...", "Quanto a arrecadação de 2027 fica menor"],
  ["previsoes-mudou", "e cortou em outros lugares, como R$ 6 bilhões da Previdência Social.", "e baixou a previsão de outros gastos, como R$ 6 bilhões da Previdência Social. As aposentadorias são pagas do mesmo jeito."],
  ["credito-mais-baixo", ": para R$ 100 mil emprestados", ""],
  ["credito-de-onde", "Em janeiro de 2027 começa uma regra nova, que leva essa parte a R$ 100 aos poucos.", "Uma regra nova, de janeiro de 2027, leva essa parte a R$ 100 aos poucos."],
  ["defesa-quantos", "172 mil militares na reserva ou reformados e 239 mil pensionistas", "172,2 mil militares na reserva ou reformados e 239,4 mil pensionistas"],
  ["defesa-resumo", "350 mil na ativa e 412 mil fora dela", "349,8 mil na ativa e 411,6 mil fora dela"],
  ["defesa-resumo", "761 mil", "761,4 mil"],
  ["bc-tem-e-deve", "Empréstimos tomados dos bancos (compromissadas)", "Empréstimos tomados dos bancos"],
  ["divida-isso-e-muito", " Ficam fora do quadro 2 países que recebem mais juros do que pagam, como a Noruega.", ""],
  ["carga-quanto-abre-mao", "A última coluna é de cada R$\u00a0100 que o país produz no ano.", "O segundo número é de cada R$\u00a0100 que o país produziu no ano."],
  ["divida-isso-e-muito", "O Brasil ao lado das maiores economias, em 2025", ""],
  ["divida-isso-e-muito", "Passe o mouse ou toque num ponto para ver o país.", ""],
  ["divida-isso-e-muito", "Em geral, quem deve mais paga mais: a nuvem de pontos sobe para a direita. Mas", "Em geral, quem deve mais paga mais. Mas"],
  ["juros-acompanha", "O gráfico não prova que o juro derruba a inflação. Como o Banco Central reage a ela, as duas linhas sobem juntas.", "Isso não prova que o juro derruba a inflação. Como o Banco Central reage a ela, os dois sobem juntos."],
  ["previsoes-quando-erra", "A conta ao lado é a que ele fez para 2027.", "Esta é a conta que ele fez para 2027."],
  ["previsoes-quem-preve", "é a referência do \"mercado\" nesta página.", "é o que aqui chamamos de \"mercado\"."],
  ["bc-tem-e-deve", "acima do valor do começo da página (R$\u00a02,00\u00a0trilhões), porque", "e não com R$\u00a02,00\u00a0trilhões, porque"],
  ["defesa-investimento", " Estão na lista ao lado.", ""],
  ["defesa-contribui", "que os do orçamento da Defesa, mais acima.", "que os do orçamento da Defesa."],
  ["regra-onde-caem-os-cortes", "Esse dado ainda não está nesta página.", "Esse dado ainda não está aqui."],
  ["divida-rolagem", " Só a faixa amarela de cima é dívida que não existia.", " Só os juros do ano são dívida que não existia."],
  ["divida-e-se", "Mexa nas três alavancas e veja para onde a dívida iria em 10 anos, se nada mais mudasse.", "As colunas mostram para onde a dívida iria em 10 anos, se nada mais mudasse."],
  ["divida-por-que-a-divida-cresce", "Nos anos com barra listrada, o governo", "Em alguns anos, o governo"],
  // No aplicativo cada pergunta é uma tela, e a figura fica entre a resposta e o texto: "É uma das explicações" e "esse dinheiro" perderam de quem falavam.
  ["defesa-para-onde", "E a maior parte desse dinheiro vai para quem não está mais em serviço.", "Do dinheiro que vai para pessoas, a maior parte é de quem não está mais em serviço."],
  ["defesa-novas-filhas", "Elas continuam começando: foram", "As pensões de filhas continuam começando: foram"],
  ["credito-mexe-no-juro", "É uma das explicações mais citadas", "O crédito com regra é uma das explicações mais citadas"],
  ["divida-titulo", "Paga tudo no fim", "R$\u00a01.000 por três anos, a 10% ao ano: paga tudo no fim"],
  ["divida-titulo", "Paga os juros no caminho", "Os mesmos R$\u00a01.000: paga os juros no caminho"],
  // O que as páginas dizem de um jeito que engana quem lê só aquilo.
  ["defesa-novas-filhas", "Porque a mudança só valeu para quem entrou depois.", "Porque quem já era militar no fim de 2000 pôde manter a regra antiga, pagando 1,5% a mais."],
  ["divida-titulo", "os juros caem a cada seis meses", "os juros são pagos a cada seis meses"],
  ["divida-resumo", "quase todos eles viram dívida nova", "eles viram dívida nova"],
  ["divida-fecho", "Uma dívida grande e parada é administrável: o país paga os juros e segue. Uma dívida que pesa mais a cada ano acaba em crise, porque um dia quem empresta para de emprestar.", "Uma dívida grande que não pesa mais a cada ano é mais fácil de levar: o país paga os juros e segue. Quando ela pesa cada vez mais, quem empresta tende a pedir juros maiores."],
  ["juros-por-que-sobe", "sempre que a Selic mexeu 1 ponto ou mais em um ano, o juro dos empréstimos às famílias foi para o mesmo lado em", "nos meses em que a Selic estava 1 ponto ou mais acima ou abaixo de um ano antes, o juro dos empréstimos às famílias tinha ido para o mesmo lado em"],
  ["bc-destino", "O lucro vai para o <b>Tesouro</b>, que só pode usá-lo para pagar dívida. A parte que veio do dólar fica guardada numa reserva.", "O lucro que não vem do dólar vai para o <b>Tesouro</b>, que só pode usá-lo para pagar dívida. O que vem do dólar fica guardado numa reserva."],
  ["lei-servidores", "O motivo: salário de servidor não sobe sozinho. Cada reajuste", "Salário de servidor não sobe sozinho: cada reajuste"],
  ["lei-por-que-cresce", "o valor de cada benefício <b>sobe junto com o salário mínimo</b>", "a maioria dos benefícios <b>sobe junto com o salário mínimo</b>"],
  ["lei-quem-muda", "O governo sozinho não pode, e o orçamento do ano também não.", "O orçamento do ano não pode. O governo sozinho só muda o que a lei deixa, como aumentar o Bolsa Família por decreto."],
  ["lei-quem-muda", "o valor do Bolsa Família", "as regras do Bolsa Família"],
  ["lei-quem-muda", "Como o gasto nasce de uma lei, só outra lei muda.", "Como o gasto nasce de uma lei, quase sempre só outra lei muda."],
  ["lei-salario-minimo", "O projeto de orçamento de 2027 prevê o mínimo", "O projeto de orçamento de 2027 previa o mínimo"],
  ["lei-salario-minimo", "acima do de hoje. O custo fica", "acima do de 2026. O custo ficaria"],
  ["lei-salario-minimo", "como prevê o projeto", "como previa o projeto"],
  ["previsoes-crescimento", "Os erros grandes vêm de coisas que ninguém previa em agosto, como uma recessão ou a pandemia de 2020.", "Os erros grandes foram em anos de recessão, como 2015 e 2016, e no da pandemia, 2020."],
  ["regra-para-onde-a-divida-vai-segundo-o-governo", "está no projeto de lei de 2027, que o Congresso ainda não aprovou.", "é a do projeto de diretrizes do orçamento de 2027, que o governo mandou ao Congresso em 2026."],
  // "Em quatro números" e, logo abaixo, "em três números": o segundo título diz o que os três são.
  ["regra-resumo", "A regra em três números", "Como a regra funciona"],
  ["previsoes-resumo", "A previsão em três números", "A previsão e o erro"],
  ["juros-resumo", "O juro em três números", "Para entender a Selic"],
  ["bc-resumo", "A relação em três números", "O que um deve ao outro"],
];
