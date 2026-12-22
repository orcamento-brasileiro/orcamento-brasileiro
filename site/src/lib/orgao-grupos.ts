/**
 * O que é escrito à mão na página de cada ministério (lib/orgao-simples.ts): o que ele faz, segundo a lei, e em que
 * grupos os gastos dele se juntam para qualquer pessoa entender.
 *
 * Um gasto entra no primeiro grupo em que cabe, pelos códigos oficiais da unidade orçamentária (uo), da ação e do
 * grupo de despesa (gnd). O que não cabe em nenhum vai para "Administração e outros". Quando o orçamento muda de
 * código, o gasto novo cai nesse resto: se ele crescer muito, falta um código aqui.
 *
 * "O que faz" resume as áreas de competência da Lei 14.600 de 2023 (artigos 19 a 49), lida no Planalto em 22/12/2026.
 */
export interface Cond { uo?: string[] | RegExp; acao?: string[] | RegExp; gnd?: string[] }
export interface Grupo {
  nome: string;
  /** Uma linha que explica; vazia quando o nome basta. */
  sub: string;
  /** Como o grupo aparece na frase: "R$ 42 foram para ___". */
  para: string;
  quando: Cond | Cond[];
}
export interface Perfil {
  /** Quando o nome oficial não serve de título. */
  nome?: string;
  /** Completa "Pela lei, …". */
  faz: string;
  /** Onde está escrito, quando não é na Lei 14.600. */
  fonte?: string;
  grupos: Grupo[];
  /** Completa "Administração e outros". */
  outros?: string;
  /** Exemplos do que a lei manda pagar e do que o governo escolhe. */
  lei?: string;
  escolhe?: string;
  /** O que mudou no ministério e atrapalha comparar com os anos anteriores. */
  mudou?: string;
  /** O que explica a diferença, quando a comparação com os anos anteriores vale. */
  explica?: string;
  link?: { href: string; texto: string };
}

const pessoal = (sub = "De quem trabalha ou já trabalhou no ministério.", extra: Partial<Cond> = {}): Grupo =>
  ({ nome: "Salários e aposentadorias", sub, para: "salários e aposentadorias", quando: { gnd: ["1"], ...extra } });
const g = (nome: string, sub: string, para: string, quando: Cond | Cond[]): Grupo => ({ nome, sub, para, quando });

export const PERFIS: Record<string, Perfil> = {
  "20000": {
    faz: "ajuda o presidente a coordenar o governo e a falar com o Congresso, os estados e a sociedade",
    grupos: [
      g("Empréstimos do Minha Casa, Minha Vida", "Para famílias comprarem a casa. O dinheiro vem do Fundo Social, do petróleo.", "empréstimos do Minha Casa, Minha Vida", { acao: ["00XF"] }),
      g("Empréstimos para obras sociais", "Como escolas, hospitais e segurança.", "empréstimos para obras sociais", { acao: ["00X6"] }),
      g("COP30", "A conferência do clima, em Belém.", "a COP30", { acao: ["21GZ"] }),
      g("Publicidade do governo", "Campanhas e comunicação oficial.", "publicidade do governo", { acao: ["2017", "4641"] }),
      g("Comunicação pública", "A EBC, da TV Brasil e da Agência Brasil.", "a comunicação pública", { uo: ["20415"] }),
      pessoal("De quem trabalha ou já trabalhou na Presidência e na Abin."),
    ],
    escolhe: "a publicidade e as contas do dia a dia",
    mudou: "Desde 2025, passam por aqui empréstimos que antes não apareciam na Presidência.",
  },
  "22000": {
    faz: "cuida da política agrícola, da criação de animais e da fiscalização dos alimentos",
    grupos: [
      g("Empréstimos para produtores de café", "Do Funcafé. Quem recebe tem de devolver.", "empréstimos para produtores de café", { acao: ["0012"] }),
      g("Embrapa", "Pesquisa para o campo. Quase tudo é salário e aposentadoria.", "a Embrapa", { uo: ["22202"] }),
      g("Seguro rural", "O governo paga parte do seguro do agricultor.", "o seguro rural", { acao: ["099F"] }),
      g("Máquinas e apoio à produção", "Tratores, estradas rurais e outros apoios.", "máquinas e apoio à produção", { acao: ["20ZV"] }),
      pessoal("Dos servidores do ministério, como os fiscais de alimentos."),
    ],
    escolhe: "o seguro rural e a pesquisa da Embrapa",
  },
  "24000": {
    faz: "cuida da política de ciência, tecnologia e inovação, e das políticas espacial e nuclear",
    grupos: [
      g("Empréstimos para empresas inovarem", "Quem recebe tem de devolver.", "empréstimos para empresas inovarem", { acao: ["0A37", "00YI"] }),
      g("Bolsas de pesquisa", "Do CNPq, para estudantes e pesquisadores.", "bolsas de pesquisa", { acao: ["00LV"] }),
      g("Centros de pesquisa parceiros", "Institutos sem fins lucrativos, como o que construiu o Sirius.", "centros de pesquisa parceiros", { acao: ["212H", "163O", "13CL", "15XQ", "21IG"] }),
      pessoal("De quem trabalha ou já trabalhou no ministério, no CNPq e na energia nuclear."),
      g("Projetos de pesquisa e laboratórios", "Do fundo nacional de ciência, o FNDCT.", "projetos de pesquisa e laboratórios", { uo: ["24901"] }),
    ],
    escolhe: "as bolsas e os projetos de pesquisa",
  },
  "25000": {
    faz: "cuida dos impostos, das contas do governo e da dívida pública",
    grupos: [
      g("Trocar dívida antiga por dívida nova", "Títulos que venceram, pagos com a venda de títulos novos.", "trocar dívida antiga por dívida nova", { acao: ["0365", "0243"] }),
      g("Juros e parcelas da dívida", "O que o governo paga a quem emprestou dinheiro a ele.", "juros e parcelas da dívida", { acao: ["0455", "0425"] }),
      g("Repasses a estados e prefeituras", "A parte deles nos impostos federais, como o FPM e o FPE, e o dinheiro do Fundeb.", "estados e prefeituras", { uo: ["73108"] }),
      g("Cobrir o resultado negativo do Banco Central", "Quando o Banco Central fecha no vermelho, o Tesouro cobre.", "cobrir o resultado negativo do Banco Central", { acao: ["0669"] }),
      g("Polícia, saúde e escolas do Distrito Federal", "A Constituição manda a União pagar.", "o Distrito Federal", { uo: ["73901"] }),
      g("Empréstimos a empresas e produtores rurais", "Como exportadores e agricultores com prejuízo.", "empréstimos a empresas e produtores", { gnd: ["5"] }),
    ],
    outros: "A Receita Federal, a sede do ministério, subsídios e gastos menores.",
    lei: "os repasses a estados e prefeituras",
    link: { href: "/divida", texto: "Entenda a dívida do governo federal" },
  },
  "25201": {
    nome: "Banco Central",
    faz: "tem como objetivo principal manter os preços estáveis",
    fonte: "O que o Banco Central faz está na Lei Complementar 179 de 2021, artigo 1º.",
    grupos: [
      g("Aposentados e pensionistas", "Quem já trabalhou no Banco Central.", "aposentados e pensionistas", { acao: ["0181", "00S6"] }),
      g("Salários de quem trabalha", "Com a parte do governo na previdência deles.", "salários de quem trabalha", { gnd: ["1"] }),
      g("Plano de saúde e auxílios", "Dos servidores e das famílias.", "plano de saúde e auxílios", { acao: ["2004", "212B", "216H"] }),
      g("Trabalho do banco", "Cuidar do valor do dinheiro e fiscalizar os bancos.", "o trabalho do banco", { acao: ["21B1"] }),
    ],
    outros: "Aluguel, luz, sistemas, viagens e gastos menores. Os juros da dívida não estão aqui: quem paga é o Ministério da Fazenda.",
    lei: "salários e aposentadorias",
    escolhe: "sistemas e contas do dia a dia",
    link: { href: "/tesouro-e-banco-central", texto: "O que o Banco Central faz com o dinheiro" },
  },
  "26000": {
    faz: "cuida da política nacional de educação, da educação infantil à universidade",
    grupos: [
      g("Hospitais universitários", "Quase tudo é salário de quem trabalha neles.", "os hospitais universitários", { uo: /ospital|Maternidade/ }),
      g("Universidades federais", "Professores, técnicos, aposentados, prédios e ajuda a estudantes.", "as universidades federais", { uo: /niversidade/ }),
      g("Institutos federais", "Ensino técnico e profissional, com os Cefets e o Colégio Pedro II.", "os institutos federais", { uo: /nstituto Federal|Centro Federal|Pedro II/ }),
      g("Fies", "Empréstimo para quem estuda em faculdade particular.", "o Fies", [{ acao: ["00IG"] }, { uo: ["74902"] }]),
      g("Bolsas da Capes", "Mestrado, doutorado e formação de professores.", "bolsas da Capes", { uo: ["26291"] }),
      g("Educação básica", "Fundeb, salário-educação, merenda, livros e transporte. A maior parte é repassada a estados e prefeituras.", "a educação básica", { uo: ["26298", "73107"] }),
    ],
    outros: "A sede do ministério, o Enem e outras provas, e os institutos para surdos e cegos.",
    lei: "salários, aposentadorias e Fundeb",
    escolhe: "as bolsas e as contas do dia a dia das universidades",
    link: { href: "/gastos-obrigatorios", texto: "O que já vem decidido por lei" },
  },
  "28000": {
    faz: "cuida da política para a indústria, o comércio e os serviços, e do comércio com outros países",
    grupos: [
      g("Inmetro", "Confere balanças, bombas de combustível e a segurança de produtos.", "o Inmetro", { uo: ["28202"] }),
      g("INPI", "Registra marcas e patentes.", "o INPI", { uo: ["28203"] }),
      g("Suframa", "Cuida da Zona Franca de Manaus.", "a Suframa", { uo: ["28233"] }),
      pessoal("Dos servidores da sede do ministério."),
    ],
    escolhe: "a fiscalização do Inmetro",
  },
  "30000": {
    faz: "cuida da polícia federal, da segurança pública e do acesso à justiça",
    grupos: [
      g("Polícia Federal", "Salários, aposentadorias, investigações e passaportes.", "a Polícia Federal", { uo: ["30108"] }),
      g("Polícia Rodoviária Federal", "Salários, aposentadorias e policiamento das estradas federais.", "a Polícia Rodoviária Federal", { uo: ["30107"] }),
      g("Segurança nos estados", "Dinheiro para as polícias estaduais e para a Força Nacional.", "a segurança nos estados", { uo: ["30911"] }),
      g("Prisões", "Presídios federais e apoio aos estaduais.", "as prisões", { uo: ["30907"] }),
    ],
    outros: "A sede do ministério, a política sobre drogas, a defesa do consumidor e gastos menores.",
    escolhe: "o policiamento e o apoio aos estados",
    explica: "Uma medida provisória de 2026 dividiu este ministério em dois: Justiça e Segurança Pública.",
  },
  "32000": {
    faz: "cuida da política de energia, de petróleo e de mineração",
    grupos: [
      g("Dinheiro do petróleo e do gás", "Os royalties que a lei manda dividir com estados e prefeituras.", "a divisão dos royalties do petróleo", { acao: ["0A53"] }),
      g("Dinheiro da mineração", "A parte de estados e prefeituras no que as mineradoras pagam.", "a divisão do dinheiro da mineração", { acao: ["0547"] }),
      g("Dinheiro das hidrelétricas", "A parte de estados e prefeituras no que as usinas pagam, com Itaipu.", "a divisão do dinheiro das hidrelétricas", { acao: ["0546", "0223"] }),
      g("Ajuda no preço do combustível", "O governo paga uma parte para o preço subir menos.", "ajuda no preço do combustível", { acao: ["00YO", "00QU", "00YN"] }),
      g("Fundo da conta de luz", "Paga descontos, como a tarifa social das famílias de baixa renda.", "o fundo da conta de luz", { acao: ["00NY"] }),
      pessoal("De quem trabalha ou já trabalhou no ministério, nas agências e nas empresas dele."),
    ],
    outros: "As agências que fiscalizam luz, petróleo e mineração, e gastos menores.",
    lei: "a parte de estados e prefeituras",
    explica: "O valor sobe e desce com o preço do petróleo, porque quase tudo aqui são royalties.",
  },
  "33000": {
    faz: "cuida da aposentadoria do INSS e da previdência complementar",
    grupos: [
      g("Aposentadorias, pensões e auxílios do INSS", "De quem trabalhou em empresas, no campo ou por conta própria.", "aposentadorias, pensões e auxílios do INSS", { acao: ["00SJ"] }),
      g("Acerto com estados e prefeituras", "Quando alguém contribuiu para o INSS e se aposentou como servidor.", "o acerto com estados e prefeituras", { acao: ["009W"] }),
      pessoal("De quem trabalha ou já trabalhou no INSS e no ministério."),
    ],
    outros: "As agências do INSS, os sistemas, decisões da Justiça e gastos menores.",
    lei: "as aposentadorias",
    link: { href: "/gastos-obrigatorios", texto: "O que já vem decidido por lei" },
  },
  "35000": {
    faz: "cuida das relações do Brasil com outros países e do atendimento a brasileiros no exterior",
    grupos: [
      g("Embaixadas e consulados", "Aluguel, contas e atendimento a brasileiros no exterior.", "embaixadas e consulados", { acao: ["20WW"] }),
      g("Moradia, saúde e auxílios", "De quem trabalha no ministério, a maior parte fora do país.", "moradia, saúde e auxílios", { acao: ["216H", "212B", "2004", "00PK"] }),
      pessoal(),
      g("Reuniões e organismos internacionais", "Como a presidência do Brics e a contribuição a órgãos da ONU.", "reuniões e organismos internacionais", { acao: /Multilaterais|BRICS|G20|Contribui[çc]/ }),
    ],
    lei: "salários e auxílios",
    escolhe: "as contas das embaixadas",
  },
  "36000": {
    faz: "coordena o SUS, os remédios, as vacinas e a vigilância sanitária",
    grupos: [
      g("Piso da enfermagem", "Ajuda a estados, prefeituras e entidades para pagar enfermeiros e técnicos.", "o piso da enfermagem", { acao: ["00UW"] }),
      g("Hospitais, exames e especialistas", "A maior parte é repassada a estados e prefeituras, que pagam o atendimento.", "hospitais, exames e especialistas", { acao: ["8585", "2E90", "8535", "6148", "6217"] }),
      g("Postos de saúde", "Equipes de saúde da família, agentes comunitários e médicos nas cidades.", "postos de saúde", { acao: ["219A", "2E89", "00UC", "21BG", "8581", "21CE", "21DX"] }),
      g("Remédios", "Os que o SUS entrega e os da Farmácia Popular.", "remédios", { acao: ["4705", "20AE", "20YR", "4370", "4295", "4368"] }),
      g("Vacinas e combate a doenças", "Com os agentes que combatem a dengue.", "vacinas e combate a doenças", { acao: ["20YE", "00UB", "20AL", "20YJ"] }),
      g("Saúde indígena", "Atendimento nas aldeias.", "a saúde indígena", { acao: ["20YP", "7684"] }),
      pessoal("Dos servidores do ministério, da Fiocruz, da Anvisa e de hospitais federais."),
    ],
    outros: "A Fiocruz, as agências que fiscalizam remédios e planos, formação de profissionais e gastos menores.",
    lei: "os repasses do SUS a estados e prefeituras",
    link: { href: "/precos", texto: "Quanto o governo paga por cada remédio" },
  },
  "37000": {
    faz: "fiscaliza o uso do dinheiro federal, combate a corrupção e cuida da transparência",
    grupos: [
      pessoal("De quem trabalha ou já trabalhou na Controladoria."),
      g("Auditorias e transparência", "Fiscalização, ouvidoria e o Portal da Transparência.", "auditorias e transparência", { acao: ["2D58"] }),
    ],
    outros: "Auxílios e plano de saúde dos servidores.",
    lei: "salários e aposentadorias",
    escolhe: "as auditorias",
  },
  "39000": {
    faz: "cuida das estradas federais, das ferrovias e das regras de trânsito",
    grupos: [
      g("Conserto e conservação de estradas", "Das rodovias federais, as BRs.", "conserto e conservação de estradas", { acao: ["163Q", "219Z"] }),
      g("Obras em estradas e pontes", "Duplicações, trechos novos e pontes.", "obras em estradas e pontes", { acao: /Rodovi|Ponte |Travessia Urbana|Contorno|Anel/ }),
      g("Ferrovias", "Obras, estudos e a empresa pública de ferrovias.", "ferrovias", [{ acao: /Ferrov/ }, { uo: ["39207"] }]),
      pessoal(),
    ],
    outros: "Fiscalização dos transportes, projetos, sistemas, indenizações e gastos menores.",
    escolhe: "o conserto de estradas e as obras novas",
    explica: "Até 2024, o ministério também pagava os aposentados dele. Desde 2025, quem paga é o Ministério da Gestão.",
    link: { href: "/obras", texto: "Ver as obras do governo federal" },
  },
  "40000": {
    faz: "cuida da política de emprego, da fiscalização do trabalho e do apoio ao trabalhador",
    grupos: [
      g("Seguro-desemprego", "Para quem foi demitido sem justa causa.", "o seguro-desemprego", { acao: ["00H4"] }),
      g("Abono salarial", "Até um salário mínimo por ano, para quem tem carteira assinada e ganha pouco.", "o abono salarial", { acao: ["0581"] }),
      g("Empréstimos do BNDES", "A Constituição manda uma parte do PIS e do Pasep ir para o banco emprestar a empresas.", "o BNDES emprestar", { acao: ["0158"] }),
      pessoal(),
    ],
    outros: "Cursos, agências de emprego, sistemas e gastos menores.",
    lei: "o seguro-desemprego e o abono",
    link: { href: "/gastos-obrigatorios", texto: "O que já vem decidido por lei" },
  },
  "41000": {
    faz: "cuida da internet, do telefone, do rádio, da TV e dos correios",
    grupos: [
      g("Empréstimos para levar internet e telefone", "A empresas, para ampliar as redes.", "empréstimos para levar internet e telefone", { acao: ["00TT", "0505"] }),
      g("Internet em escolas e lugares sem sinal", "Os programas de inclusão digital, feitos com a Telebras.", "internet em lugares sem sinal", { acao: ["21I3", "21C8", "15UI", "20V8"] }),
      pessoal("De quem trabalha ou já trabalhou no ministério, na Anatel e na Telebras."),
    ],
    escolhe: "os programas de internet",
  },
  "42000": {
    faz: "cuida da política de cultura e da proteção do patrimônio histórico",
    grupos: [
      g("Política Aldir Blanc", "Dinheiro para estados e prefeituras apoiarem a cultura.", "a política Aldir Blanc", { acao: ["00UV"] }),
      g("Filmes e séries", "Empréstimos e investimentos do Fundo Setorial do Audiovisual.", "filmes e séries", { acao: ["006A", "006C", "8106"] }),
      g("Patrimônio histórico, museus e bibliotecas", "Obras em cidades históricas e o funcionamento de espaços culturais.", "patrimônio histórico, museus e bibliotecas", { acao: ["5538", "20ZH", "211F", "20ZK"] }),
      g("Projetos e eventos culturais", "Apoio a artistas, festas e grupos.", "projetos e eventos culturais", { acao: ["20ZF", "20ZG", "20ZM", "20ZJ"] }),
      pessoal("De quem trabalha ou já trabalhou no ministério, no Iphan, nos museus e na Ancine."),
    ],
    lei: "a política Aldir Blanc",
    escolhe: "os projetos culturais",
  },
  "44000": {
    faz: "cuida das florestas, da natureza e da política sobre a mudança do clima",
    grupos: [
      g("Empréstimos do Fundo Clima", "Para projetos que poluem menos, como energia limpa e transporte. Quem recebe tem de devolver.", "empréstimos do Fundo Clima", { acao: ["00J4"] }),
      g("Fiscalização e combate ao fogo", "O trabalho do Ibama e do ICMBio contra desmatamento e incêndios.", "fiscalização e combate ao fogo", { acao: ["214P", "214M", "214N"] }),
      g("Parques e reservas", "As áreas protegidas federais.", "parques e reservas", { acao: ["20WM", "20WN"] }),
      g("Bolsa Verde", "Ajuda a famílias que vivem em áreas protegidas.", "o Bolsa Verde", { acao: ["20VP"] }),
      pessoal("De quem trabalha ou já trabalhou no ministério, no Ibama e no ICMBio."),
    ],
    escolhe: "a fiscalização e os parques",
    explica: "A maior parte da diferença são os empréstimos do Fundo Clima, que cresceram muito a partir de 2024.",
  },
  "46000": {
    faz: "cuida dos servidores, das compras e dos serviços digitais do governo federal",
    grupos: [
      g("Aposentados e pensionistas de vários ministérios", "Uma conta única, criada para pagar quem trabalhou em outros órgãos.", "aposentados e pensionistas de vários ministérios", { uo: ["72146", "72225", "72140", "72233"] }),
      g("Servidores dos antigos territórios", "De Rondônia, Amapá e Roraima, que já foram administrados pela União.", "servidores dos antigos territórios", [{ uo: ["73113"], gnd: ["1"] }, { uo: ["73113"], acao: ["212B", "2004"] }]),
      g("Repasses escolhidos por deputados e senadores", "Emendas que vão direto para estados e prefeituras.", "repasses escolhidos por deputados e senadores", { acao: ["0EC2"] }),
      g("Anistiados políticos", "Indenização a pessoas perseguidas pela ditadura.", "anistiados políticos", { acao: ["0739", "00QG"] }),
      pessoal("De quem trabalha no ministério."),
    ],
    lei: "aposentadorias e salários",
    escolhe: "os sistemas e as contas do dia a dia",
    mudou: "Este ministério foi criado em 2023, e a conta única dos aposentados cresceu em 2025. Antes, cada ministério pagava os seus.",
    link: { href: "/analises/folha-ministerios", texto: "Quem paga os aposentados de cada ministério" },
  },
  "47000": {
    faz: "prepara o orçamento federal e o plano de quatro anos do governo, e cuida das estatísticas do país",
    grupos: [
      g("IBGE", "O Censo e as pesquisas de emprego, preços e população. Quase tudo é salário e aposentadoria.", "o IBGE", { uo: ["47205", "25301"] }),
      g("Contribuições a organismos internacionais", "Como a ONU, a Organização Mundial da Saúde e bancos de desenvolvimento.", "organismos internacionais", { uo: ["71102"] }),
      g("Ipea", "Estudos sobre economia e políticas públicas.", "o Ipea", { uo: ["47204", "25300"] }),
      pessoal("Dos servidores da sede do ministério."),
    ],
    escolhe: "as pesquisas do IBGE",
    link: { href: "/previsoes", texto: "As previsões do orçamento costumam acertar?" },
  },
  "49000": {
    faz: "cuida da reforma agrária e do apoio à agricultura familiar",
    grupos: [
      g("Empréstimos a famílias do campo", "Para famílias assentadas e para comprar terra.", "empréstimos a famílias do campo", { acao: ["0427", "0061"] }),
      g("Garantia-Safra", "Ajuda a agricultores que perdem a colheita pela seca ou pela chuva.", "o Garantia-Safra", { acao: ["0359"] }),
      g("Estoques de alimentos", "Compra de alimentos pela Conab.", "estoques de alimentos", { acao: ["2130"] }),
      g("Reforma agrária e assistência no campo", "Terra para famílias e técnicos que orientam agricultores.", "a reforma agrária e a assistência no campo", { acao: ["21GD", "21B6", "211A", "211B", "210Z", "21HB"] }),
      pessoal("De quem trabalha ou já trabalhou no ministério, no Incra e na Conab."),
    ],
    escolhe: "os estoques e a reforma agrária",
  },
  "51000": {
    faz: "cuida da política de esporte, do lazer ao alto rendimento",
    grupos: [
      g("Bolsa Atleta", "Ajuda mensal a atletas.", "o Bolsa Atleta", { acao: ["09HW"] }),
      g("Quadras, campos e ginásios", "Obras em cidades de todo o país.", "quadras, campos e ginásios", { acao: ["00SL", "5450"] }),
      g("Projetos e eventos de esporte e lazer", "Para crianças, jovens e adultos.", "projetos e eventos de esporte", { acao: ["20JP"] }),
      g("Futebol", "Apoio ao futebol feminino e masculino, e defesa do torcedor.", "o futebol", { acao: ["20JO"] }),
      g("Esporte de alto rendimento e paradesporto", "Treinamento, controle de doping e os espaços da Olimpíada de 2016.", "o esporte de alto rendimento", { acao: ["218F", "21CK", "216T", "211Z", "20YA", "00R4"] }),
      pessoal(),
    ],
    escolhe: "o Bolsa Atleta e as quadras",
    explica: "Em 2014, boa parte do dinheiro foi para as obras da Olimpíada do Rio.",
  },
  "52000": {
    faz: "cuida da defesa do país e coordena o Exército, a Marinha e a Aeronáutica",
    grupos: [
      g("Militares na ativa", "O salário de quem está no Exército, na Marinha e na Aeronáutica.", "militares na ativa", { acao: ["2867"] }),
      g("Militares da reserva e reformados", "Quem já saiu do serviço.", "militares da reserva e reformados", { acao: ["214H"] }),
      g("Pensões de famílias de militares", "Viúvas, filhas e outros dependentes.", "pensões de famílias de militares", { acao: ["0179"] }),
      g("Servidores civis", "Na ativa, aposentados e pensionistas.", "servidores civis", { gnd: ["1"] }),
      g("Aviões, navios, blindados e obras", "Equipamentos novos e as parcelas do que foi comprado a prazo.", "aviões, navios, blindados e obras", { gnd: ["4", "6", "2"] }),
      g("Saúde e auxílios", "Dos militares, dos servidores e das famílias.", "saúde e auxílios", { acao: ["2004", "212B", "216H"] }),
    ],
    outros: "Comida, combustível, manutenção, controle dos voos e outras contas do dia a dia.",
    lei: "salários e pensões",
    escolhe: "parte dos equipamentos e as contas do dia a dia",
    link: { href: "/defesa", texto: "Quanto o Brasil gasta com militares e defesa" },
  },
  "53000": {
    faz: "cuida do desenvolvimento das regiões, da água e da ajuda em desastres",
    grupos: [
      g("Empréstimos no Nordeste", "Para empresas e produtores rurais, com juros menores.", "empréstimos no Nordeste", { acao: ["0030", "0031", "0355"] }),
      g("Empréstimos no Norte", "Para empresas e produtores rurais, com juros menores.", "empréstimos no Norte", { acao: ["0534", "0353"] }),
      g("Empréstimos no Centro-Oeste", "Para empresas e produtores rurais, com juros menores.", "empréstimos no Centro-Oeste", { acao: ["0029", "0354"] }),
      g("Ajuda em desastres", "Enchentes, secas e deslizamentos.", "ajuda em desastres", { acao: ["22BO", "00WD", "8348"] }),
      g("Obras e serviços de água", "Rio São Francisco, barragens, canais e poços.", "obras e serviços de água", { acao: /São Francisco|[ÁA]gua|[Hh][ií]dric|Barrage|Irriga|Adutora|Canal |Vertente/ }),
      pessoal("De quem trabalha ou já trabalhou no ministério, no Dnocs, na Codevasf e em outros órgãos."),
    ],
    outros: "Obras em cidades pequenas, máquinas, administração e gastos menores.",
    escolhe: "as obras de água",
  },
  "54000": {
    faz: "cuida da política de turismo e da divulgação do Brasil para turistas",
    grupos: [
      g("Empréstimos para hotéis e outras empresas", "Do Fungetur. Quem recebe tem de devolver.", "empréstimos para empresas de turismo", { acao: ["0454"] }),
      g("Festas e divulgação no Brasil", "Eventos e campanhas para atrair turistas.", "festas e divulgação no Brasil", { acao: ["20Y3"] }),
      g("Divulgação no exterior", "O trabalho da Embratur.", "divulgação no exterior", { acao: ["2F10"] }),
      g("Obras para o turismo", "Como orlas, praças e centros de eventos.", "obras para o turismo", { acao: ["10V0"] }),
      pessoal(),
    ],
    escolhe: "a divulgação do turismo",
    explica: "Em 2020, na pandemia, passaram por aqui mais empréstimos a empresas de turismo e a ajuda a artistas da Lei Aldir Blanc.",
  },
  "55000": {
    faz: "cuida da renda das famílias pobres, da assistência social e do combate à fome",
    grupos: [
      g("Bolsa Família", "Renda mensal para famílias pobres.", "o Bolsa Família", { acao: ["8442", "21DP"] }),
      g("BPC para pessoas com deficiência", "Um salário mínimo por mês para quem tem renda baixa.", "o BPC de pessoas com deficiência", { acao: ["00IN"] }),
      g("BPC para idosos", "Um salário mínimo por mês, a partir dos 65 anos, para quem tem renda baixa.", "o BPC de idosos", { acao: ["00H5"] }),
      g("Auxílio Gás", "Ajuda para comprar o botijão.", "o Auxílio Gás", { acao: ["21DV"] }),
      g("Assistência social nas cidades", "Os Cras, os Creas e os abrigos.", "a assistência social nas cidades", { acao: ["219E", "219F", "219G", "8893", "2E92", "2E93"] }),
    ],
    outros: "Compra de alimentos, cisternas, o cadastro das famílias, administração e gastos menores.",
    lei: "o Bolsa Família e o BPC",
    explica: "O pico de 2020 é o auxílio emergencial, pago na pandemia.",
    link: { href: "/gastos-obrigatorios", texto: "O que já vem decidido por lei" },
  },
  "56000": {
    faz: "cuida da moradia popular, do saneamento e do transporte nas cidades",
    grupos: [
      g("Moradia popular", "Quase tudo é do Minha Casa, Minha Vida.", "moradia popular", { acao: ["00AF", "00CX", "00TI", "00CW", "00CY", "00VE", "00T2"] }),
      g("Reconstrução depois de enchentes", "Obras para o Rio Grande do Sul se recuperar das chuvas de 2024.", "a reconstrução depois de enchentes", { acao: ["00XA"] }),
      g("Trens e transporte nas cidades", "Os trens urbanos federais e obras de transporte.", "trens e transporte nas cidades", [{ uo: ["56201", "56202", "53208", "53209"] }, { acao: /Transporte|Mobilidade/ }]),
      g("Água, esgoto e prevenção de enchentes", "Obras também contra deslizamento de encostas.", "água, esgoto e prevenção de enchentes", { acao: /Esgot|Abastecimento|Drenagem|Encostas|Saneamento|Res[ií]duos/ }),
      pessoal("Dos servidores da sede do ministério."),
    ],
    outros: "Obras de rua, administração e gastos menores.",
    escolhe: "a moradia popular e as obras",
    mudou: "Entre 2019 e 2022 este ministério não existia; ele foi recriado em 2023. Os valores desses anos são dos trens urbanos.",
  },
  "58000": {
    faz: "cuida da pesca, da criação de peixes e do registro dos pescadores",
    grupos: [
      g("Ajuda a pescadores do Norte", "Um auxílio extra, pago por causa da seca de 2024.", "ajuda a pescadores do Norte", { acao: ["00W1"] }),
      g("Apoio à pesca e à criação de peixes", "Projetos com pescadores artesanais, com a indústria e com criadores.", "apoio à pesca e à criação de peixes", { acao: ["20Y0", "20Y1", "21GE"] }),
      g("Registro e pesquisa da pesca", "A carteira do pescador e as estatísticas.", "registro e pesquisa da pesca", { acao: ["20Y2"] }),
      g("Terminais de pesca", "Os portos públicos onde o peixe é descarregado.", "terminais de pesca", { acao: ["213F"] }),
      pessoal(),
    ],
    escolhe: "os projetos com pescadores",
    mudou: "Este ministério foi recriado em 2023.",
  },
  "63000": {
    faz: "defende a União na Justiça e dá orientação jurídica ao governo",
    fonte: "O que a Advocacia-Geral faz está na Constituição, artigo 131.",
    grupos: [
      g("Salários de quem trabalha", "Advogados públicos e outros servidores.", "salários de quem trabalha", { gnd: ["1"], acao: ["20TP"] }),
      g("Aposentados e pensionistas", "Quem já trabalhou na Advocacia-Geral.", "aposentados e pensionistas", { gnd: ["1"], acao: ["0181"] }),
      g("Previdência dos servidores", "A parte que o governo paga.", "a previdência dos servidores", { acao: ["09HB"] }),
      g("Trabalho na Justiça", "Processos, sistemas, aluguel e viagens.", "o trabalho na Justiça", { acao: ["2674"] }),
    ],
    outros: "Auxílios e plano de saúde dos servidores.",
    lei: "salários e aposentadorias",
    escolhe: "sistemas, aluguel e viagens",
  },
  "65000": {
    faz: "cuida das políticas para garantir os direitos das mulheres",
    grupos: [
      g("Ligue 180", "O telefone para denunciar violência contra a mulher.", "o Ligue 180", { acao: ["21GI"] }),
      g("Combate à violência", "Prevenção e acesso à justiça.", "o combate à violência", { acao: ["21GJ", "218B"] }),
      g("Participação das mulheres nas decisões", "Projetos para ampliar a presença em cargos de poder.", "a participação das mulheres nas decisões", { acao: ["21GF"] }),
      g("Trabalho e renda", "Igualdade de direitos e autonomia econômica.", "trabalho e renda", { acao: ["21GG"] }),
      g("Projetos de direitos humanos", "O nome do programa antes de 2024.", "projetos de direitos humanos", { acao: ["21AR"] }),
      pessoal(),
    ],
    escolhe: "o Ligue 180 e os projetos",
    mudou: "Este ministério foi criado em 2023. Os valores de 2014 e 2015 são da secretaria que cuidava do assunto.",
  },
  "67000": {
    faz: "cuida das políticas de igualdade racial e de combate ao racismo",
    grupos: [
      g("Quilombolas e povos tradicionais", "Também povos de terreiro e ciganos.", "quilombolas e povos tradicionais", { acao: ["21FE"] }),
      g("Combate ao racismo e ações afirmativas", "Projetos com estados, prefeituras e entidades.", "o combate ao racismo", { acao: ["21HN", "21FD", "21FB", "21FC"] }),
      g("Juventude negra", "Projetos para jovens.", "a juventude negra", { acao: ["21FF"] }),
      g("Conselho de igualdade racial", "Reuniões e conferências.", "o conselho de igualdade racial", { acao: ["21FG"] }),
      g("Projetos de direitos humanos", "O nome do programa antes de 2024.", "projetos de direitos humanos", { acao: ["21AR"] }),
      pessoal(),
    ],
    escolhe: "os projetos com quilombolas e contra o racismo",
    mudou: "Este ministério foi criado em 2023. Os valores de 2014 e 2015 são da secretaria que cuidava do assunto.",
  },
  "68000": {
    faz: "cuida dos portos, dos aeroportos e do transporte por rios e mares",
    grupos: [
      g("Empréstimos para navios e portos", "Do Fundo da Marinha Mercante. Quem recebe tem de devolver.", "empréstimos para navios e portos", { acao: ["0118"] }),
      g("Empréstimos a companhias aéreas", "Do fundo da aviação. Quem recebe tem de devolver.", "empréstimos a companhias aéreas", { acao: ["00X8"] }),
      g("Anac e Antaq", "As agências que fiscalizam aviões e portos, com os salários.", "a Anac e a Antaq", { uo: ["68213", "68201", "39254", "39251"] }),
      g("Aeroportos", "Obras, equipamentos e acertos com as empresas que administram.", "aeroportos", [{ acao: /[Aa]eroport|[Aa]érea|[Aa]eroviá/ }, { uo: ["68902", "39902"] }]),
      g("Portos e rios", "Obras em portos, terminais e eclusas.", "portos e rios", { acao: /Port[ou]|Docas|Hidrovi|Eclusa|Aquavi|Dragagem/ }),
      pessoal("Dos servidores da sede do ministério."),
    ],
    escolhe: "as obras em portos e aeroportos",
    mudou: "Antes de 2023, portos e aeroportos ficavam em outros ministérios.",
  },
  "69000": {
    faz: "cuida do apoio a pequenas empresas, a microempreendedores e ao artesanato",
    grupos: [
      g("Ajuda a pequenas empresas do Rio Grande do Sul", "Desconto em empréstimos depois das enchentes de 2024.", "pequenas empresas atingidas pelas enchentes", { acao: ["00WB", "00VX"] }),
      g("Apoio a pequenos negócios", "Projetos, cursos e feiras para microempresas, MEIs e artesãos.", "apoio a pequenos negócios", { acao: ["210C"] }),
      pessoal(),
    ],
    escolhe: "o apoio a pequenos negócios",
    mudou: "Este ministério foi criado no fim de 2023. Os valores de 2014 e 2015 são da secretaria que cuidava do assunto.",
  },
  "81000": {
    faz: "cuida dos direitos de idosos, crianças, pessoas com deficiência e outros grupos",
    grupos: [
      g("Defesa dos direitos humanos", "Proteção a pessoas ameaçadas, o Disque 100 e reparações.", "a defesa dos direitos humanos", { acao: ["21G5", "21AQ", "21AR", "21AU"] }),
      g("Crianças e adolescentes", "Conselhos tutelares e projetos.", "crianças e adolescentes", { acao: ["21G0"] }),
      g("Indenizações a vítimas", "Quando o Brasil é condenado por violar direitos humanos.", "indenizações a vítimas", { acao: ["0734"] }),
      g("Pessoas LGBTQIA+", "", "pessoas LGBTQIA+", { acao: ["21G2"] }),
      g("Pessoas com deficiência", "", "pessoas com deficiência", { acao: ["21G1"] }),
      g("Pessoas idosas", "", "pessoas idosas", { acao: ["21FZ"] }),
      g("Pessoas em situação de rua", "Também catadores de material reciclável.", "pessoas em situação de rua", { acao: ["21G3"] }),
      pessoal(),
    ],
    escolhe: "os projetos de proteção",
    explica: "O valor de 2020 inclui a ajuda a abrigos de idosos na pandemia.",
  },
  "84000": {
    faz: "cuida dos direitos e das terras dos povos indígenas",
    grupos: [
      pessoal("De quem trabalha ou já trabalhou no ministério e na Funai."),
      g("Proteção das terras indígenas", "Demarcação, fiscalização e retirada de invasores.", "a proteção das terras indígenas", { acao: ["21HW", "20UF"] }),
      g("Direitos sociais e cultura", "Projetos com as comunidades.", "direitos sociais e cultura", { acao: ["21BO", "21FL", "21IL"] }),
    ],
    outros: "As sedes da Funai, sistemas, viagens e gastos menores.",
    escolhe: "a proteção das terras",
    mudou: "Este ministério foi criado em 2023. Os anos anteriores são da Funai.",
  },
};

/** Órgão que aparece no orçamento e não tem perfil escrito: só o pessoal se separa do resto. */
export const PERFIL_VAZIO: Perfil = { faz: "", grupos: [pessoal("De quem trabalha ou já trabalhou no órgão.")] };

/** As unidades cujo nome oficial não diz o que são. O que se repete soma ("Fundo nacional de ciência" tem duas contas). */
export const NOME_UNIDADE: Record<string, string> = {
  "20101": "Presidência da República", "71903": "Fundo Social", "74921": "Fundo de infraestrutura social",
  "22906": "Fundo do café (Funcafé)", "74901": "Fundo do café (Funcafé)",
  "24901": "Fundo nacional de ciência (FNDCT)", "74910": "Fundo nacional de ciência (FNDCT)",
  "25103": "Receita Federal", "25104": "Procuradoria da Fazenda", "25903": "Fundo de dívidas da casa própria (FCVS)",
  "71101": "Encargos e subsídios", "71104": "Pagamento a bancos que prestam serviço", "71904": "Fundo do seguro rural", "71905": "Fundo de garantia à exportação",
  "73101": "Encargos e subsídios", "73108": "Repasses a estados e prefeituras", "73901": "Fundo do Distrito Federal", "74101": "Empréstimos do Tesouro",
  "74102": "Empréstimos do Tesouro", "75101": "Dívida pública e Banco Central",
  "30107": "Polícia Rodoviária Federal", "30108": "Polícia Federal",
  "73116": "Royalties do petróleo", "73118": "Dinheiro das hidrelétricas", "73119": "Dinheiro da mineração",
  "33904": "Fundo que paga as aposentadorias do INSS", "33201": "INSS", "72233": "INSS",
  "36901": "Fundo Nacional de Saúde, que repassa a estados e prefeituras", "36201": "Fiocruz", "36210": "Grupo Hospitalar Conceição, de Porto Alegre", "36211": "Funasa",
  "74202": "ANS", "36213": "ANS",
  "40203": "Fundacentro", "41903": "Fundo de tecnologia das telecomunicações (Funttel)", "74905": "Fundo de tecnologia das telecomunicações (Funttel)",
  "41902": "Fundo para ampliar o telefone e a internet (Fust)", "74920": "Fundo para ampliar o telefone e a internet (Fust)",
  "42204": "Iphan", "42205": "Funarte", "42207": "Instituto Brasileiro de Museus", "42902": "Fundo Nacional de Cultura", "73120": "Fundo Nacional de Cultura", "74912": "Fundo Nacional de Cultura",
  "44207": "ICMBio", "44902": "Fundo Clima", "74916": "Fundo Clima",
  "72140": "Conta única dos aposentados", "72146": "Conta única dos aposentados", "72225": "Conta única dos aposentados", "73113": "Servidores dos antigos territórios e repasses", "46201": "Escola Nacional de Administração Pública (Enap)",
  "47204": "Ipea", "47205": "IBGE", "71102": "Organismos internacionais",
  "74203": "Incra", "49201": "Incra", "49202": "Conab", "74906": "Fundo de Terras",
  "52111": "Aeronáutica", "52911": "Aeronáutica", "52121": "Exército", "52921": "Exército", "52131": "Marinha", "52931": "Marinha", "52902": "Hospital das Forças Armadas",
  "53201": "Codevasf", "53202": "Sudam", "53203": "Sudene", "53204": "Dnocs", "53207": "Sudeco", "53210": "Agência Nacional de Águas (ANA)",
  "74913": "Fundo do Norte (FNO)", "74914": "Fundo do Centro-Oeste (FCO)", "74915": "Fundo do Nordeste (FNE)", "74917": "Fundo de Desenvolvimento da Amazônia", "74918": "Fundo de Desenvolvimento do Nordeste", "74919": "Fundo de Desenvolvimento do Centro-Oeste",
  "74908": "Fundo do turismo (Fungetur)",
  "55901": "Fundo Nacional de Assistência Social", "56201": "Trensurb, os trens de Porto Alegre", "56202": "CBTU, os trens urbanos",
  "68901": "Fundo da Marinha Mercante", "74904": "Fundo da Marinha Mercante", "84201": "Funai", "30205": "Funai",
};

/** A sigla pela qual a universidade, o instituto ou o hospital é conhecido. */
export const SIGLA_ENSINO: Record<string, string> = {
  "26245": "UFRJ", "26236": "UFF", "26238": "UFMG", "26244": "UFRGS", "26271": "UnB", "26241": "UFPR", "26232": "UFBA", "26240": "UFPB", "26243": 
"UFRN", "26246": "UFSC", "26242": "UFPE", "26239": "UFPA", "26233": "UFC", "26247": "UFSM", "26235": "UFG", "26274": "UFU", "26258": "UTFPR", 
"26262": "Unifesp", "26237": "UFJF", "26234": "Ufes", "26283": "UFMS", "26282": "UFV", "26231": "Ufal", "26272": "UFMA", "26276": "UFMT", "26278": 
"UFPel", "26279": "UFPI", "26281": "UFS", "26270": "Ufam", "26252": "UFCG", "26249": "UFRRJ", "26280": "UFSCar", "26248": "UFRPE", "26273": "FURG", 
"26277": "UFOP", "26269": "Unirio", "26254": "UFTM", "26263": "UFLA", "26275": "Ufac", "26266": "Unipampa", "26285": "UFSJ", "26352": "UFABC", 
"26351": "UFRB", "26264": "Ufersa", "26268": "UNIR", "26251": "UFT", "26255": "UFVJM", "26440": "UFFS", "26253": "UFRA", "26350": "UFGD", "26260": 
"Unifal", "26250": "UFRR", "26261": "Unifei", "26267": "Unila", "26441": "Ufopa", "26230": "Univasf", "26286": "Unifap", "26442": "Unilab", "26284": 
"UFCSPA", "26448": "Unifesspa", "26449": "UFCA", "26450": "UFSB", "26447": "UFOB", "26453": "UFJ", "26452": "UFCAT", "26457": "UFNT", "26454": "UFR", 
"26455": "UFDPar", "26456": "Ufape",
"26439": "IFSP", "26405": "IFCE", "26406": "Ifes", "26408": "IFMA", "26427": "IFBA", "26435": "IFRN", "26438": "IFSC", "26417": "IFPB", "26418": 
"IFPE", "26431": "IFPI", "26416": "IFPA", "26432": "IFPR", "26414": "IFMT", "26419": "IFRS", "26429": "IFG", "26436": "IFSul", "26257": "Cefet-MG", 
"26434": "IFF", "26409": "IFMG", "26433": "IFRJ", "26256": "Cefet/RJ", "26402": "Ifal", "26422": "IFC", "26403": "IFAM", "26443": "Ebserh", "26294": 
"HCPA", "26378": "Complexo Hospitalar da UFRJ", "26407": "IF Goiano", "26404": "IF Baiano",
};
