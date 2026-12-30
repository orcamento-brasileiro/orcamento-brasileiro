"""Quem aparece no texto de um contrato por estar doente, acolhido ou recebendo ajuda não aparece no site nem no aplicativo.

O portal oficial publica "medicamento para o paciente Fulano de Tal", "acolhimento da menor F. T." e "aluguel social para a família de Fulana". Tirar
só o nome não basta (ficam as iniciais, a doença, a rua, o número do processo), então o texto inteiro vira um neutro: "Remédio ou tratamento para uma
pessoa". A compra para todos ("medicamentos para pacientes da rede") fica como está. Na dúvida, troca.

Os nomes vêm do próprio arquivo: o primeiro nome de quem foi contratado como pessoa, menos os que também são palavra comum nos textos.
"""

import re
import unicodedata

_LETRAS = str.maketrans({c: unicodedata.normalize("NFD", c)[0] for c in "áàâãäéèêëíìîïóòôõöúùûüçñÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇÑ"})
LIGA = {"de", "da", "do", "das", "dos", "e", "d"}
# Os primeiros nomes mais comuns: valem mesmo quando a palavra também aparece muito em nome de rua, escola e hospital.
FIXOS = set("marco maria jose joao antonio francisco carlos paulo pedro lucas luiz luis marcos gabriel rafael daniel marcelo bruno eduardo felipe raimundo rodrigo manoel manuel mateus matheus andre fernando fabio leonardo gustavo "
            "guilherme leandro tiago thiago anderson ricardo marcio jorge sebastiao alexandre roberto edson diego vitor victor sergio claudio thais tais geraldo adriano luciano julio renato alex vinicius rogerio samuel ronaldo mario "
            "flavio igor douglas davi manuela jeferson cicero severino miguel arthur heitor theo benjamin enzo bernardo lorenzo ana francisca antonia adriana juliana marcia fernanda patricia aline sandra camila amanda bruna jessica "
            "leticia julia luciana vanessa mariana gabriela valentina helena sophia sofia alice laura isabella isabela lorena cecilia livia rebeca rita sonia renata josefa vera claudia terezinha tereza teresa raimunda simone daniela "
            "cristiane larissa beatriz rosangela eliane marlene natalia tatiane tatiana regina angela angelica elisangela denise debora carla luzia joana paula viviane silvana edna neusa eloisa heloisa amelia raphael".split())


def plano(s: str) -> str:
    """Sem acento e em minúsculas, com cada letra no mesmo lugar."""
    return s.translate(_LETRAS).lower()


# ---- Quem é atendido, e não quem é contratado ----
# Doente, acolhido, falecido: o nome que vem depois é sempre o dele.
_ATENDIDO = (r"pacientes?|pacinetes?|paciantes?|(?:pcte|pac)s?|acolhid[oa] (?:n?a )?casa de passagem|usuari[oa]s?|menor(?:es)?|adolescentes?|infantes?|bebe|recem[- ]nascid[oa]|rn|gestante|protegid[oa]s?|acolhid[oa]s?|abrigad[oa]s?|tutelad[oa]s?|curatelad[oa]s?|interditad[oa]s?|municipes?|assistid[oa]s?|"
             r"internad[oa]|enferm[oa]|falecid[oa]s?|impetrante|requerentes?|substituid[oa]|custodiad[oa]|acompanhante")
# Este também pode ser o dono do imóvel, o professor contratado, quem viaja a serviço ou o nome de um posto.
_TALVEZ = (r"criancas?|idos[oa]s?|srs?|sr[ao]s?|srta|senhor(?:es|as?|ita)?|interessad[oa]s?|beneficiari[oa]s?|beneficiad[oa]s?|autora?|alun[oa]s?|estudantes?|filh[oa]s?|irmaos?|familiares|familia|grupo familiar|cidada?o?|(?:os|as)?morador(?:a|es|as)?|jovem|jovens|"
           r"pessoa|genitora?|mae|seu|dona|casal")
_AP = r"[\s:,;.\-–(\"'“”‘’ªº°@/*]*"
_FORTE = (r"(?<!nossa )(?<!nosso )(?<!ns )\b(?:(?P<atendido>" + _ATENDIDO +
          r"|(?:movid|impetrad|ajuizad|propost|interpost)[oa]s? (?:por|pel[oa])|(?:internacao|acolhimento|institucionalizacao|remocao|transferencia|traslado|translado|obito|falecimento|sepultamento|funeral|velorio|curatela|interdicao|tratamento|cirurgia|"
          r"judicializacao)(?: \w+){0,2} (?:d[eao]|para)|(?:acolhimento institucional|judicializacao)\s*[-–:]|residencia\w* (?:terapeutic|inclusiv)[oa]s? (?:para|d[eao])|(?:demanda|acao|ordem|decisao|mandado) judicial (?:para|d[eao])|funeral (?:para|d[eao]) (?:ex-)?servidora?|(?:alugue[lr] social|urnas?(?: \w+)?) (?:para|d[eao]))|" + _TALVEZ +
          r"|(?:em|a) (?:favor|beneficio|prol) d[eao]s?|em nome d[eao]|atender (?:a |o |as |os )?(?:sr[ao]?|senhora?))(?![a-z])")
_MEIO = _AP + r"(?:(?:o|a|os|as|" + _ATENDIDO + "|" + _TALVEZ + r"|d[eao]s?|identificad[oa]|como|por|pel[oa]s?|nome|sus|iniciais|sigla|chamad[oa]|portadora?|atendid[oa]|adult[oa]|psiquiatric[oa]|pediatric[oa]|judicial|caps|idade|impubere|incapaz|com (?:deficiencia|autismo|tea)|auditiv[oa]|visual|intelectual|(?<=[:\-–] )e(?=\s+[a-z]{3})|anos|pos[- ](?!graduac)[a-z]+|pos(?:operator|cirurg|bariatr)\w+|mat(?:ricula)?\b[\s.:nº°]*\d[\d./-]*|[a-z]?\d[\d.]{3,})\b" + _AP + r"){0,4}"
_NOME = re.compile(_FORTE + _MEIO + r"(?P<a>[a-z]{3,})\b(?:\s+(?:(?:d[aeo]s?|e)\b|d')){0,2}(?:\s+(?P<b>[a-z]+))?")
# Uma lista de pacientes em que o primeiro nome é raro: vale se um nome conhecido vem logo adiante.
_LISTA = re.compile(r"\bpacientes?" + _AP + r"(?:nome" + _AP + r")?(?P<a>[a-z]{4,})(?P<resto>(?:\s+[a-z]+){2,5})")
_INICIAIS = re.compile(_FORTE + _MEIO + r"(?P<a>(?:\b[a-z]\b[\s.,]*(?:\bd[aeo]s?\b[\s.]*)?){2,})(?![a-z]*/)")
# Logo antes do nome: aí basta a palavra ser rara para ser um nome.
_CHAMA = re.compile(r"\b(?:pacientes?|pacinetes?|paciantes?|usuari[oa]|menor|adolescente|infante|bebe|rn|gestante|protegid[oa]|acolhid[oa]|abrigad[oa]|curatelad[oa]|interditad[oa]|municipe|assistid[oa]|falecid[oa]|requerente|impetrante|idos[oa]|interessad[oa]|beneficiari[oa]|"
                    r"jovem|srs?|sr[ao]s?|srta|senhora?|senhorita|iniciais|nome|obito d[eao]|(?:alugue[lr] social|funeral|urnas?(?: \w+)?) (?:para|d[eao])|acolhimento institucional)" + _AP + "$")
# Aqui a palavra rara sozinha não basta, porque também vem sigla de programa e nome de empresa: uma das duas tem de ser nome conhecido.
_CHAMA_POUCO = re.compile(r"\b(?:alun[oa]s?|estudantes?|criancas?|menores|adolescentes|idos[oa]s|beneficiari[oa]s|beneficiad[oa]s?|assistid[oa]s|acolhid[oa]s|usuari[oa]s|requerentes|municipes|cidada[o]?|familia(?: d[aeo])?|moradora?|deficiencia(?: \w+)?|"
                          r"em (?:favor|beneficio|prol|nome) d[eao]s?)" + _AP + "$")
# Sem um assunto que se reconheça ("aquisição de tintas em favor de Fulano"), só estas pistas valem.
_CLARO = re.compile(r"em (?:favor|beneficio|prol|nome) d|alun[oa]|estudante|beneficiari")
_SOLTAS = re.compile(r"(?<![a-z.&/])(?:[a-z]\.\s?(?:d[aeo]s?\.?\s)?)+[a-z]\b\.?(?![a-z&/])|(?<=\d )(?:[a-z]\s){3,}[a-z]\s*$")
_LETRAS_DE = re.compile(r"\bpara (?:[a-z]\s(?:d[aeo]s?\s)?){2,}[a-z]\b")   # "colírio para F T S": só as iniciais
_OUTRO = re.compile(r"\b(?:propriedade|proprietari[oa]s?|pertencente|locadora?|locadores|entre si \w+ .{0,90}|ex[cm]\w*|profissiona(?:l|is)|medic[oa]s?|palestrante|servidora?|prefeit[oa]|secretari[oa]|conselheir[oa]|vereador(?:a|as|es)?|empresa|"
                    r"hospedagem|passage\w+|representad[oa]|representante legal|artista|cantora?|professora?|(?<!concedeu o )(?<!provimento ao )pedido|contratacao|direta|credenciad[oa]|credenciamento|instrutora?|firmado|autoria)\b[\s,.:]*(?:(?:com|pel[oa]|d[eao]s?|a|ao|o|para|por|clinico|geral|tempo|determinado)\b[\s,.:]*){0,4}$"
                    r"|\b(?:profissiona(?:l|is)|medic[oa]s|servidor(?:es|as))\b[^;]{0,80}\be\s*$|\b(?:soci[oa]|administradora?|procuradora?|diretora?|titular|representante\w*|bairro)\b[\s:,.]*(?:(?:e|a|o|legal|administradora?)\b[\s:,.]*){0,3}$"
                    r"|\b(?:prefeit[oa]|secretario|senadora?|deputad[oa]|vereador(?:a|as|es)?|presidente)\b[^.;]{0,70}$|\bministr[oa]\b[^.;]{0,110}$|\bcontato com (?:o |a )?$|\bdefesa judicial d[aeo] ex[- ][^.;]{0,60}$")
_PREDIO = re.compile(r"\b(mater?nidade|ambulatorio geral|complexo esportivo|hospital|ubsf?|usf|psf|esf|estrategias?|saude|centros?|cci|lar|unidade|escola|creche|abrigo|ilpi|casa|instituto|associacao|fundacao|clinica|amigo|conselho|direitos?|conferencia|fundo|farmacia)\b[\s\-–:]*(?:(?:municipal|estadual|basica|saude|familia|convivencia|acolhimento|casa|lar|"
                     r"institucional|referencia|para|ao|de|da|do|dos|das|e)\b[\s\-–:]*){0,5}$")
_LUGAR = re.compile(r"\b(?:\w{0,12}rua|r|lot|anexo|observatorio|penitenciaria|presidio|batalhao|eefm|eem|eef|eeep|eemti|eeemti|eempc|eemp|eit|beco|alameda|viaduto|cohab|bosque|zoologico|ambulatorio|medalha|endereco|entrega|end|confraria|exp|comendador|tenente|pioneiro|diretora?|coordenadora?|suplente|fundo|madre|ronda|patrulha|postos|escolas|rede farmacia|ceim|base|av|avenida|trav|travessa|tv|praca|bairro|vila|jardim|jd|residencial|centros?|unidade|ginasio|estadio|lar|instituto|fundacao|associacao|clinica|laboratorio|farmacia|banda|cantora?|"
                    r"dra?|doutora?|medic[oa]s?|cirurgia[o]?|dentista|vereador(?:a|es|as)?|deputad[oa]s?|dep|senadora?|prefeit[oa]|secretari[oa]|professor(?:a|es|as)?|profess[oa]|profª?|governadora?|fazenda|sitio|distrito|comunidade|condominio|"
                    r"edificio|terminal|aeroporto|parque|rodovia|ponte|policlinica|maternidade|upa|upas?rua|ubs|usf|psf|esf|ubsf|csf|caps|cras|creas|casa|cooperativa|municipios?|cidade|comarca|sao|santo|santa|sant|misericordia|escola|emef|emefi|emei|emeb|"
                    r"cmei|cemei|creche|colegio|hospital|pavilhao|conjunto|loteamento|povoado|quadra|empresa|microempresa|show|artista|dupla|palestrante|palestra|festa|gincana|copa|trofeu|academia|biblioteca|teatro|museu|mercado|feira|"
                    r"ladeira|estrada|cei|cmeb|cmef|cmfi|emeief|eeem|eeef|eeefm|(?:[ec]\.\s?)+(?:[mief]\.?\s?)+|informac\w+|nucleo|posto|abrigo|departamento|capela|igreja|paroquia|lei|padre|pe|frei|irma|dom|coronel|cel|capitao|general|marechal|monsenhor|presidente|barao|engenheir[oa]|eng|arquitet[oa]|"
                    r"advogad[oa]|enfermeir[oa]|psicolog[oa]|radialista|policial|servidor(?:a|es|as)?|funcionari[oa]s?|motorista|empresari[oa]|cnpj|representante|premio|memorial|cemiterio|tecnic[oa]|conselheir[oa]|locador[ae]?s?|"
                    r"proprietari[oa]s?|propriedade|fornecedor|atleta|credenciad[oa]|contratad[oa]|candidat[oa]s?|solicitante|firmado|celebram|vara|desembargador|juiza?|forum|fiscal|gestora?|responsavel tecnico|crm|crea|zona|area|setor|"
                    r"regiao|assentamento|polo|sala|campus|predio|arena|complexo|espaco|programa|projeto|matriz|barragem|represa|norma|esgoto|agua|saae|camara|coroa|contato|ramal|a/c|autoria|profissiona(?:l|is)|emenda|parlamentar|cargos?|tel|telefone|balneario|edital|marca|autora?)\b[\s\d.:;\"“”'’\-–ªº,(]*"
                    r"(?:(?:municipal|municipais|estadual|publica|publico|campo|rural|passagem|papa|de|da|do|dos|das|basica|mista|saude|infantil|ensino|fundamental|educacao|educacional|especializado|familia|nossa|senhora|esportes|cultural|social|integral|tempo|estrategia|"
                    r"geral|regional|i|ii|iii|iv|v|ver|vereador|vereadora|dr|dra|prof|professora|professor|pastor|padre|governador|senador|deputado|deputada|federal|prefeito|sr|sra|resp|responsavel|convivencia|para|idosos?|o|a|e|acolhimento|"
                    r"institucional|crianca|criancas|adolescente|adolescentes|materno|base|com|ao|naval|militar|universitari[oa]|central|sanitario|especial|indigena|servicos?|autonomo|vive|exmo|ambito|impositiva|individual|dona|pr|deste|minas|atendimento|educacional|especializados?|psicossocial|n)\b[\s\d.:;\"“”'’\-–ªº,(]*){0,8}$"
                    r"|\bemendas? impositivas? n?[\s\d.º°/]*(?:de|da|do) $")
# Onde um nome solto no texto é o de quem é atendido.
_INDIVIDUO = re.compile(r"\b(?:(?:crianca|menor|adolescente|idos[oa]|paciente) (?:com|de) \d+ (?:\(\w+\) )?anos|(?:do|da|o|a|ao|de|para|um|uma|01) paciente|paciente:|curatel\w*|institucionaliza\w*|ilpi|residencia inclusiva|residencial (?:terapeutico|inclusivo|geriatrico)|longa permanencia|acolhimento|internacao|internamento|"
                        r"alugue[lr] social|(?:locacao|imovel) social|benefici\w* eventua\w*|vulnerab\w*|situacao de risco|carentes?|baixa renda|hipossuficien\w*|abrigar (?:temporariamente )?(?:a |ao |o )?(?:familia|sr|senhor)|"
                        r"medidas? (?:de protecao|protetivas?)|auxilio[- ]funeral|funeral|urnas?|sepultamento|obito|falecid[oa]|falecimento|judicia(?:l|is|li\w*|lmente)|impetrad\w*|movid[oa] por|doacao (?:a|para)|doad[oa]s? a|nascid[oa]|moradores|atender (?:o |a |ao )?paciente|"
                        r"pcte|pacinetes?|interessad[oa]|servicos? funerarios?|acomodar|servir de moradia)\b")
# Aqui, só o que vem depois de "para", "de" ou de parêntese: "leite para Fulana".
_COISA = re.compile(r"\b(?:cirurgia|exames?|medicament\w*|medicac\w+|fraldas?|cadeira de rodas|oculos|consulta|sessoes|formula|protese|terapia|pacientes?|leite (?:em|de soja|especial|infantil)|insumos)\b")
_PARA = re.compile(r"(?:\b(?:para|por|de|do|da|a|ao|aos|as)\s+|[(\"“]\s*)$")
_FECHO = re.compile(r"\b(?:paciente|cid)\b.*[.;:]\s*([a-z]{4,}) (?:d[aeo]s? )?([a-z]{4,})[\s.]*$")
_FIM = re.compile(r"\b(?:paciente|cid)\b.*[.):,]\s*$")   # e o nome que fecha o texto do exame
_SIGLAS = set("sa pa arp na uti eireli me cnpj cpf rg srp af pe do in ii asap of oc ofn oca age agetcm ceo cbuq pcmso tfd ete eta ee ui ub cef lf el esf ubs psf sms fms op nf pc ps nr cc rp ar cg pp dl il cei gm ms rn aih apac opme ltda sus upa "
              "cras ie iee emei emef emeief emeb eeef eeem eefm eem cmei cemei icms mg sp rs pr ba am pm sr dr pmj smsa vidas em es fns fnas pj pf ata cep vo ac cid cs ass aa aos eo ao sm smsa ptm ag uat uht samu aes dmer ca od oe glp pcr mapa ru se ph etee emef cn pcd sus ei eb".split())

# Servidor em curso, viagem a serviço, obra e show citam gente que não está sendo atendida.
_SERVICO = re.compile(r"\b(?:tcc\b|banca (?:d[aeo]|final|examinadora)\b|orientador\w* d[aeo]s? alun|taxa (?:de (?:publicacao|inscric\w+|incric\w+)|no evento)|exame de proficiencia|acao cultural|apresentac\w+ cultura|cursos? [“\"]|viage\w+ corporativ|agenciamento de viage|congresso|cursos? d|palestra\w*|capacitacao|inscricao|inscricoes|servidora?s? (?:da|do|municipa)|apresentac\w+ (?:artistic|d[aeo] )|show|terraplen|pavimentac|drenagem|cursos profissionalizantes|"
                      r"(?:construcao|reforma|ampliacao|obras?) d[aeo] (?:nov[ao] )?(?:unidade|casa d|centro|abrigo|creche|escola|predio|hospital|sede)|passage\w+ aere\w+ .{0,200}\b(?:prefeit[oa]|vereador|secretari[oa]|servidor|autoridade)|\(vereador|homenage\w*(?! postuma)|isbn|editora|"
                      r"(?:policia(?:l|is)|delegad[oa]|sargento|destacamento|promotora?|juiza?) (?:d[aeo]|militar|civil))")

_BICHO = re.compile(r"\b(?:veterinari\w*|racao|caes|gatos|felin\w+|canin\w+|plantel|necropsia de anima\w+|fauna|castrac\w+)\b")

# ---- De que trata: o texto que fica no lugar ----
_JUSTICA = re.compile(r"\b(?:ordem|ordens|decis\w+|determinac\w+|mandados?|sentenca|acao|acoes|demandas?|processos?|autos|cumprimento)\b.{0,30}\bjudicia\w*|\bliminar\b|\bjudicializacao\b|\bjudicialmente\b|\brequerentes?\b|\bimpetrad\w+")
_CRIANCA = re.compile(r"\b(?:menor(?:es)?(?! prec| valor| cust)|criancas?|adolescentes?|infantes?|irmaos?|bebe|recem[- ]nascid[oa])\b")
_IDOSO = re.compile(r"\b(?:idos[oa]s?|ilpi|geriatri\w+|adult[oa]s?)\b")
_JOVEM, _ALUGUEL, _CUIDADO = "Trabalho de um adolescente em programa para jovens", "Aluguel de casa para uma família", "Acolhimento e cuidado de uma pessoa"
_EXAME, _OCULOS = "Exames de saúde de quem trabalha ou vai trabalhar no serviço público", "Óculos de segurança para quem trabalha no serviço público"
_ARMA = "Avaliação psicológica de quem usa arma no trabalho"
_TEMAS = [   # na ordem em que valem
    (re.compile(r"\bpsicologic\w*\b.{0,200}\b(?:porte|armas?)\b"), _ARMA),
    (re.compile(r"\bguarda mirim\b|\b(?:menor|jovem|adolescente) aprendiz\b"), _JOVEM),
    (re.compile(r"\b(?:coroas?|arranjos?|vasos?|cestos?) (?:de |para )?(?:flor|fune)\w*"), "Flores para o enterro de uma pessoa"),
    (re.compile(r"\b(?:funera\w*|funebre\w*|urnas?|sepultamento|velorio|cadaver\w*|(?:traslado|translado) (?:de|do) corpo|falecid[oa]|falecimento|obito|natimorto)\b"), "Enterro de uma pessoa"),
    (re.compile(r"\b(?:alugue[lr]|locac\w+)\b.{0,60}\b(?:imove\w*|casa|residenc\w+|apartamento|kitnet)\b.{0,400}\b(?:social|vulnerab\w*|risco|carentes?|baixa renda|famili\w+|moradia|benefici\w+|judicial|acomodar|residir)\b"
                r"|\b(?:alugue[lr] social|(?:locacao|imovel|beneficio) social de alugue[lr]|imovel social|auxilio[- ](?:moradia|alugue[lr])|moradia provisoria)\b|\bimovel\b.{0,400}\b(?:destinad\w+ (?:temporariamente )?a|necessidades? d[ao]) (?:sr|senhor)"), _ALUGUEL),
    (re.compile(r"\b(?:exames? (?:\w+ )?(?:admissiona\w+|ocupaciona\w+)|exames? complementares de nomeacao|exames? .{0,40}retorno ao trabalho|exames? .{0,200}candidat[oa]s?:)"), _EXAME),
    (re.compile(r"\boculos de (?:seguranca|protecao)\b.*\bmat(?:ricula|r)?\b"), _OCULOS),
    (re.compile(r"\b(?:acolhi\w*|abrig\w*|institucionaliza\w*|ilpi|longa permanencia|residencia inclusiva|residencial (?:terapeutico|inclusivo|geriatrico)|residencia terapeutica|casa de repouso|casa lar|moradia assistida|curatel\w*|"
                r"instituicao de idosos|idosos? (?:de )?grau|medidas? (?:de protecao|protetivas?)|hospedagem)\b"), _CUIDADO),
    (re.compile(r"\b(?:pacientes?|medicament\w*|medicac\w*|remedios?|tratamento\w*|internac\w*|internamento|cirurgi\w*|cirurgic\w*|exames?|consultas?|terapi\w*|\w+terapia|clinica|fraldas?|proteses?|orteses?|cadeiras? de|andador|muletas?|"
                r"oculos|lentes?|armacao|suplement\w*|leite|formulas?|dietas?|nutri\w*|oxigen\w*|cpap|bipap|insulina|sondas?|curativ\w*|insumos|seringas?|cateter\w*|ambulancia|remocao|uti|hospital\w*|home care|cuidadora?|ressonancia|tomografia|"
                r"aparelhos?|procedimentos?|saude|medic[oa]s?|enfermagem|\w*psicolog\w*|autis\w*|transtorno\w*|deficien\w*|cid|sensor\w*|colchao|cama|bolsas?|botox|mg|ml|comprimidos?|membro|traqueostomia|multidisciplinar\w*)\b"), "Remédio ou tratamento para uma pessoa"),
    (re.compile(r"\b(?:vulnerab\w*|carentes?|benefici\w*|doac\w*|doad[oa]s?|doar|cestas?|risco|social|cras|creas|famili\w*|passage\w*|telhas?|material de construcao|moradia|unidade habitacional|tutela|protecao)\b"), "Ajuda a uma família"),
    (re.compile(r"\bjudicia(?:l|is|li\w*)\b|\bjudicialmente\b"), "Compra ou serviço para uma pessoa"),
    (re.compile(r"\b(?:alun[oa]|estudante)s?\b"), "Transporte, aula ou material para um estudante"),
]
_SOCIAL = re.compile(r"\balugue[lr] social|\b(?:locacao|imovel) social|benefici\w* eventua|auxilio[- ](?:moradia|alugue)|familias? .{0,60}vulnerab|situacao (?:habitacional|de (?:risco|vulnerab))|vulnerabilidade socioeco|baixa renda|\bcarentes?\b|abrigar temporariamente|para (?:a )?moradia d")
_SEDE = re.compile(r"\b(?:casa de (?:acolhi|passagem)|abrigo (?:institucional|municipal)|casa lar|cras|creas|conselho tutelar|moradia (?:d[aeo]|para) (?:[oa]s? )?(?:instrutor|medic|profess|servidor|juiz|delegad|promotor|sargento|comandante|estudante)|sede (?:d[ao]|propria)|funcionamento|instalac\w+ d|unidade de acolhimento)")
_REFUGIO = re.compile(r"\b(?:acolhimento|abrig\w+|casa de passagem)\b.{0,60}\b(?:mulher\w*|criancas?|adolescentes?|vitimas?)\b|\bmulheres .{0,40}\b(?:violencia|abrigad\w+)")
_CANDIDATO = re.compile(r"(?:candidat[oa]s?|\bservidora?|\bfuncionari[oa]|\bestagiari[oa])\b(?:\(a\))?[\s:\-–]*([a-z]+)\s+(?:d[aeo]s? )?([a-z]+)")
_ENDERECO = re.compile(r"\b(?:rua|r\.|avenida|av\.?|travessa|praca|quadra)\s|\bn[º°.o]\s*\d")
_PERTO = re.compile(r"\b(?:pacientes?|usuari[oa]s?|menor|menores|crianca|adolescente|infante|idos[oa]|sra?|senhora?|familia|favor|beneficio|interessad[oa]|requerente|municipe|curatel|acolhi|institucionaliza|internac|internamento|ilpi|longa permanencia|"
                    r"residencia inclusiva|judicia|impetrad|movid[oa]|alugue|locacao|imovel|vulnerab|carente|baixa renda|funera|urna|obito|falec|sepult|doac|doad|nascid|cirurgi|exame|medicament|medicac|tratament|fralda|cadeira|oculos|consulta|"
                    r"sess|terapia|leite|formula|protese|remoc|translad|traslad|transfer|guarda mirim|medidas? (?:de prot|protet)|sonda|seu|morador|candidat|beneficia|alun[oa]|estudante|assistid|genitor|residencia\w* terapeutic|cidada)")
_FORA = re.compile(r"recuperacao judicial|\b(?:escola|policia|representacao|subsecao|causa) judicia(?:l|ria)\b|\bjudicial training\b|\btraslado de bagage\w+|(?:\b[a-z]\s+){9,}[a-z]\b|"
                   r"\bseguranca do paciente(?:\s*[-–(]\s*[a-z]{2,8}\b)?|\b(?:suporte|apoio) ao usuario(?:\s*[-–(]\s*[a-z]{2,8}\b)?|"
                   r"\bdelegacia\b[\w\s,/()ªº]{0,90}?\b(?:crianca|adolescente|mulher|idoso)(?:[\s,]+(?:e|ao?|d[aeo]|crianca|adolescente|mulher|idoso)\b)*(?:\s*[-–(]\s*[a-z]{3,8}\b)?|"
                   r"vulnerabilidade socioambiental|menor preco|menor valor|empresa beneficiaria|(?:d|n)este municipio|(?:direitos?|politica|estatuto|fundo|conferencia)\b[\w ]{0,30} crianca e (?:do )?adolescente"
                   # "Hospital da Mulher e da Criança Fulana de Tal", "Centro de Referência em Saúde da Criança e do Adolescente – SIGLA": é o nome do lugar
                   r"|\b(?:hospital|maternidade|centro|instituto|ambulatorio|complexo)\b(?:[\s,]+(?:[aeo]|dia|comunitario|a?o?s|d[aeo]s?|em|especializad[oa]|integral|municipal|estadual|regional|publico|referencia|atencao|saude|diagnostico|cancer|convivencia|materno|infantil|mulher|crianca|adolescente|idoso))*[\s,]+"
                   r"(?:crianca|adolescente|idoso|mulher)s?\b|\bacolhimento (?:de|para) criancas e adolescentes\b|\bsaude d[aeo] (?:mulher|crianca)(?:[\s,]+(?:e|d[aeo]|mulher|crianca|adolescente|idoso))+\b|\b(?:fauna|anima(?:l|is)) (?:silvestre|domestic)\w*|\bpessoa\s?s? ?juridica\w*|\bcabos? d[eo] paciente|\bpro[- ]menor\b|\busuari[oa]s? perpetu\w*|\brelac\w+ com (?:os )?usuarios|\bi\.?\s?s\.? (?:pcd|pne|masc|fem)\w*")
# "o(a) Sr.(a)", "pacienteFulano" e "MESESPACIENTE: Fulano"
# A urna do voto, e não a do enterro
_ELEICAO, _URNA = re.compile(r"\b(?:eleic\w*|eleitora\w*|tse|tre|ue\s?20\d\d|urnas? eletronicas?|deposito de urnas)\b"), re.compile(r"\burnas?\b")
# "Em favor de" quem vende, de um órgão ou de uma escola: "em favor de F. T. Comércio Ltda", "em favor da E.E.M. Fulano de Tal"
_VENDE = re.compile(r"em (?:favor|beneficio|prol|nome) d")
_EMPRESA = re.compile(r"[^,;:]{0,60}?(?:\b(?:ltda|eireli|epp|cia|s/a)\b|,?\s*(?:inscrit\w*(?:\([ao]\))?\s+\w+\s+)?\bcnpj\b)")
_ORGAOS = set("sus tfd csm cgu pfn agu prf dpu mpf inss rfb tre trt eem eef eep eeep eefm eeefm eemti eeemti eemp".split())
_AO = re.compile(r"\((?:[ao]|as|os|es)\)")
_COLADO = re.compile(r"(?i)(?<=[a-zà-ú])(?=paciente\b)|(?<=paciente)(?=[a-rt-zà-ú][a-zà-ú]{3})")


class Pessoas:
    """`primeiros` e `sobrenomes`: quantas vezes cada um aparece no nome de quem foi contratado como pessoa. `textos`: em quantos textos cada palavra
    aparece. `cidades`: nome de cidade parece nome de gente ("Paulo Ramos")."""

    def __init__(self, primeiros: dict[str, int], sobrenomes: dict[str, int], textos: dict[str, int], cidades=()):
        self.vezes = textos
        comuns = {"santa", "santo", "natal", "junior", "socorro", "marco", "contratacao", "locacao", "banda", "cid", "med", "norma"} | LIGA
        self.nomes = {p for p, n in primeiros.items() if len(p) >= 3 and p not in comuns and textos.get(p, 0) <= 45 * n}
        self.sobrenomes = ({p for p, n in sobrenomes.items() if len(p) >= 2 and n >= 2 and textos.get(p, 0) <= 12 * n}
                           | set("silva santos oliveira jesus rosa santana cruz luz filho neto junior lima costa rocha leite dias reis machado ramos campos vargas souza sousa rodrigues ferreira alves pereira gomes ribeiro martins carvalho "
                                 "almeida lopes soares fernandes vieira barbosa nascimento andrade moreira nunes marques mendes freitas cardoso goncalves teixeira araujo cavalcante cavalcanti monteiro moura correia correa melo batista "
                                 "miranda borges nogueira azevedo castro duarte alvares peixoto fonseca medeiros farias siqueira coelho cunha pires brito xavier rezende macedo bezerra guimaraes".split())) - LIGA
        self.cidades = {}
        for c in map(plano, cidades):
            self.cidades.setdefault(c[:4], []).append(c + " ")
        self.gente = self.nomes | self.sobrenomes | FIXOS
        self.nome_de_cidade = {c.strip() for cs in self.cidades.values() for c in cs}

    def _raro(self, p: str) -> bool:
        return len(p) >= 4 and self.vezes.get(p, 0) <= 25 and p not in ("renais", "cronicos", "agudos", "detentores", "acamados")

    def _cidade(self, n: str, i: int) -> bool:
        resto = re.sub("[^a-z']", " ", n[i:i + 40]) + " "
        return any(resto.startswith(c) and next((p for p in resto[len(c):].split() if p not in LIGA), "") not in self.gente for c in self.cidades.get(resto[:4], ()))

    def _de_lugar(self, antes: str) -> bool:
        """O nome é de rua, escola ou hospital, também com a cidade no meio: "Hospital Municipal de" uma cidade, e depois "Fulano de Tal"."""
        if _LUGAR.search(antes):
            return True
        ps = [(m[0], m.start()) for m in re.finditer("[a-z']+", antes)][-5:]
        return any(" ".join(p for p, _ in ps[-k:]) in self.nome_de_cidade and _LUGAR.search(antes[:ps[-k][1]]) for k in range(1, len(ps) + 1))

    def _coladas(self, p: str) -> bool:
        """"paciente FTS": as iniciais sem ponto nem espaço."""
        return bool(p) and 3 <= len(p) <= 6 and p.isupper() and self.vezes.get(plano(p), 0) <= 25

    def _direto(self, texto: str, n: str, dele: set[str], servico: bool, so_claro: bool = False) -> str:
        """"paciente Fulano", "em favor de Fulano de Tal", "menor F. T.": o trecho achado."""
        for m in _LISTA.finditer(n):
            resto = m["resto"].split()
            if self._raro(m["a"]) and resto[0] not in LIGA and any(p in self.nomes and q in self.gente for p, q in zip(resto, resto[1:])) and not _LUGAR.search(n[m.start():m.start("resto")] + " "):
                return m[0]
        grita = texto.isupper()
        for r in (_NOME, _INICIAIS):
            achado = r.search(n)
            while m := achado:
                achado = r.search(n, m.start("a"))   # em "cirurgia de urgência, paciente: Fulano" a segunda pista começa dentro do primeiro trecho
                antes = n[max(0, m.start() - 110):m.start()]
                if so_claro and not m["atendido"] and not _CLARO.match(m[0]) and not re.search(r"\bdestinad\w* a?o?s? $", antes) or re.match("dona|seu|irma|senhor d", m[0]) and self._de_lugar(antes) or re.match("estudante|aluno", m[0]) and re.search(r"\b(?:praca|rua|avenida|escola|quadra|ginasio) $", antes) \
                        or m[0].startswith("autor") and not re.search(r"judicia|processo|\bautos\b|\bacao\b|\bvara\b", n) \
                        or _VENDE.match(m[0]) and not m["atendido"] and (_EMPRESA.match(n, m.start("a")) or re.search(r"\bempenho $", antes)) or re.match(r"(?:alunos|estudantes) d[aeo] ", m[0]):
                    continue
                predio = _PREDIO.search(antes)   # "no hospital, o Sr. Fulano" é o doente
                if not m["atendido"] and (servico or _OUTRO.search(antes) or predio and not (predio[1] in ("hospital", "clinica") and m[0][:2] in ("sr", "se")) or self._cidade(n, m.start())):
                    continue
                ate = n[max(0, m.start("a") - 40):m.start("a")]
                chama = _CHAMA.search(ate)
                if r is _NOME:
                    a, b = m["a"], m["b"] or ""
                    if (a in dele and (b in dele or b not in self.gente)) or (not chama and self._cidade(n, m.start("a")) and not (self._raro(b) and _CHAMA_POUCO.search(ate))):
                        continue
                    if _LUGAR.search(n[max(0, m.start("a") - 40):m.end("a")] + " "):   # "alunos da escola Fulano de Tal"
                        continue
                    poucas = a not in LIGA and self.vezes.get(a, 0) < 400
                    if a.endswith("ndo") and a not in self.gente and b and self._cidade(n, m.start("b")):   # "paciente partindo de" uma cidade
                        continue
                    dois = (a in self.gente or self._raro(a)) and (b in self.gente or self._raro(b))
                    if (a in self.nomes or a in FIXOS and (b in self.gente or self._raro(b)) or poucas and b in self.sobrenomes or chama and (poucas and b in self.gente or dois) or a in self.gente and dois and _CHAMA_POUCO.search(ate) or self._raro(a) and re.match(r"(?:srs?|sr[ao]s?|senhor)\b", m[0])
                            or chama and self._coladas(texto[m.start("a"):m.end("a")]) and not re.search(r"\bidos[oa] \($", ate) and (not grita or re.search("[^aeiou]{3}", a))):
                        return m[0]
                else:
                    letras = "".join(re.findall(r"\b[a-z]\b", m["a"]))
                    if letras in ("pa", "ap", "rp") and re.match(r"\s*\d", n[m.end("a"):]):   # "assistida. P.A 123/2026"
                        continue
                    if letras not in (_SIGLAS if re.match("tratamento|transfer|remocao|tra[sn]|alun|estudante", m[0]) and not chama else _ORGAOS) and ("." in m["a"] or len(letras) >= 3 and set(letras) - set("aeoiv")):
                        return m[0]
        return ""

    def _solto(self, n: str, dele: set[str], coisa: bool) -> str:
        """Um nome de duas palavras ou mais, ou iniciais, que não é de rua, escola, cidade nem de quem foi contratado."""
        ts = [(m[0], m.start(), m.end()) for m in re.finditer("[a-z]+", n)]
        i = 0
        while i < len(ts):
            if ts[i][0] not in self.nomes and ts[i][0] not in FIXOS:
                i += 1
                continue
            j, ult, quantos = i + 1, i, 1
            while j < len(ts) and re.fullmatch(r"[\s.'’´`-]*", n[ts[j - 1][2]:ts[j][1]]):
                p = ts[j][0]
                if p in self.gente or self._raro(p) or len(p) > 3 and self.vezes.get(p, 0) < 1000 and j + 1 < len(ts) and (ts[j + 1][0] in self.gente or self._raro(ts[j + 1][0])):
                    quantos, ult = quantos + 1, j
                elif p not in LIGA and len(p) > 1:
                    break
                j += 1
            if quantos >= 2 and not {ts[i][0], ts[ult][0]} <= dele and (not coisa or _PARA.search(n[:ts[i][1]]) or (len(n) - ts[ult][2] < 4 and _FIM.search(n[:ts[i][1]])) or re.match(r"[\s–-]*responsavel", n[ts[ult][2]:])) and not re.match(r"[\s.]*(?:ltda|eireli|epp|me)\b", n[ts[ult][2]:]) and not self._cidade(n, ts[i][1]) and not self._de_lugar(n[max(0, ts[i][1] - 110):ts[i][1]]):
                return n[ts[i][1]:ts[ult][2]]
            i = ult + 1
        for m in _SOLTAS.finditer(n):
            letras = re.sub("[^a-z]", "", m[0])
            if letras not in _SIGLAS and len(letras) <= 12 and (not coisa or "." not in m[0] or _PARA.search(n[:m.start()])) and not _LUGAR.search(n[max(0, m.start() - 60):m.start()]) and not _EMPRESA.match(n, m.end()):
                return m[0]
        return ""

    def neutro(self, texto: str, contratado: str = "") -> str | None:
        """O texto neutro, ou None quando o texto pode ficar."""
        texto = _COLADO.sub(" ", texto)
        n = _AO.sub(lambda m: " " * len(m[0]), plano(texto))
        letras = _LETRAS_DE.search(n)
        if not letras and not _PERTO.search(n):
            return None
        n = _FORA.sub(lambda m: "#" * len(m[0]), n)
        if _ELEICAO.search(n):
            n = _URNA.sub("#", n)
        tema = next((t for r, t in _TEMAS if r.search(n)), None)
        sem_tema, tema = not tema, tema or "Compra ou serviço para uma pessoa"
        if letras:
            return tema
        if tema == _ALUGUEL and _REFUGIO.search(n) and _ENDERECO.search(n):
            return "Aluguel de uma casa de acolhimento"   # o endereço protege quem está lá
        if _BICHO.search(n) and not re.search(r"\b(?:pacientes?|menor|criancas?|judicia\w*)\b", n):
            return None
        servico = bool(_SERVICO.search(n))
        social = tema == _ALUGUEL and bool(_SOCIAL.search(n)) and ("aluguel social" in n or not _SEDE.search(n))
        dele = set() if social else set(re.findall("[a-z]+", plano(contratado)))
        if not (self._direto(texto, n, dele, servico, sem_tema) or (not servico and not sem_tema and (forte := _INDIVIDUO.search(n) or _COISA.search(n)) and self._solto(n, dele, forte.re is _COISA)) or (social and _ENDERECO.search(n))
                or (f := _FECHO.search(n)) and f[2] in self.gente and (self._raro(f[1]) or f[1] in self.gente)
                or tema == _OCULOS or tema == _ARMA and self._solto(n, dele, False) or (tema == _EXAME and any(a in self.nomes or self._raro(a) and b in self.gente for a, b in _CANDIDATO.findall(n)))):
            return None
        if tema == _CUIDADO and _CRIANCA.search(n) and not _IDOSO.search(n):
            tema = "Acolhimento de uma criança ou adolescente"
        return tema + (", por ordem da Justiça" if tema != _JOVEM and _JUSTICA.search(n) else "")
