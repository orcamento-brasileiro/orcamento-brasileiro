// O nome da entidade como a pessoa escreveria: "FUNDACAO DE ASSISTENCIA ESTUDO E PESQUISA DE UBERLANDIA" → "Fundação de Assistência Estudo e Pesquisa de
// Uberlândia". A fonte vem em maiúsculas e quase sem acento; só entram palavras que não têm outra leitura.
const semAcento = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
const PEQUENAS = new Set(["de", "da", "do", "das", "dos", "e", "em", "para", "a", "o", "ao"]);
const SIGLAS = /^(SPDM|APAE|APAES|CEJAM|INTS|SECONCI|IABAS|FHEMIG|FAIS|FHSFA|FUNDEP|FAEPU|AACD|GACC|GRAACC|IMIP|HCP|UTI|SUS|LTDA|S\/A|SA|OS|OSS|ME|EPP|II|III|IV|SP|MG|RJ|RS|SC|PR|BA|CE|PE|ES|GO|TO|AC|AM|PB)$/;
const ACENTOS = Object.fromEntries("saúde união médica médico médicos clínica clínicas hospitalário misericórdia irmandade caridade são josé joão antônio conceição sebastião paróquia pública público públicos técnica técnico tecnológica laboratório laboratórios diagnóstico diagnósticos serviço serviços associação associações científica científico cirúrgica espírita evangélica filantrópica filantrópico católica maternidade beneficência assistência excelência ciência ciências emergência urgência gestão gerência econômica goiânia brasília municípios município região intermunicipal consórcio cooperativa português portuguesa apóstolo célio júlio lúcia mário mãe pio vitória árvore água órgão infância criança crianças câncer oncológico cardíaca ortopédico terapêutica fisioterapêutica odontológica alimentação voluntário voluntários família famílias glória patrimônio araújo efigênia colônia custódio antônia mônica verônica américa acácia acácias ipê ipês chácara chácaras césar inácio cândido cândida lázaro estância flávio otávio sérgio márcia cecília amélia inês luís tomé andré quilômetro básica referência excepcionais".split(" ").map((p) => [semAcento(p), p]));
const FINAIS = [[/cao$/, "ção"], [/coes$/, "ções"], [/(...)encia$/, "$1ência"], [/(..)ancia$/, "$1ância"], [/([^ç])ao$/, "$1ão"]];
const daCidadeEm = (cidade) => Object.fromEntries(cidade.split(/[\s-]+/).filter((p) => p.length > 3).map((p) => [semAcento(p), p]));

/** Põe o acento que falta, com a mesma caixa de letra da palavra. O nome da cidade entra como ela escreve. */
export function acentuar(texto, cidade = "") {
  const daCidade = daCidadeEm(cidade);
  return texto.replace(/(?<=\S )(Em|Para|Com|Ao|No|Na)(?= )/g, (p) => p.toLowerCase()).replace(/[A-Za-zÀ-ÿ]+/g, (p) => {
    const s = semAcento(p);
    if (p.length < 3 || p === p.toUpperCase() || p.toLowerCase() !== s) return p;
    const certo = daCidade[s] ?? ACENTOS[s] ?? FINAIS.reduce((t, [r, f]) => t.replace(r, f), s);
    return p[0] === p[0].toUpperCase() ? certo.charAt(0).toUpperCase() + certo.slice(1) : certo.toLowerCase();
  });
}

export function nomeDeEntidade(nome, cidade = "") {
  let limpo = nome.trim().replace(/\s+/g, " ");
  if (nome.length === 100) limpo = limpo.replace(/ \S*$/, "…");   // a fonte corta em 100 letras, às vezes no meio da palavra
  // "SPDM - ASSOCIACAO PAULISTA PARA…" e "… DE ASSIS - FHSFA": a sigla já diz quem é no começo; no fim, sobra.
  limpo = limpo.replace(/^([A-Z]{3,7}) - .{12,}$/, "$1").replace(/ - [A-Z]{3,8}$/, "");
  return acentuar(limpo.split(" ").map((p, i) => {
    if (SIGLAS.test(p.replace(/[.,]/g, ""))) return p;
    const junto = p.toLowerCase();
    return i && PEQUENAS.has(junto) ? junto : junto.charAt(0).toUpperCase() + junto.slice(1);
  }).join(" "), cidade);
}

/** O nome de um posto ou de uma escola: "UBSF SHOPPING PARK VII" → "UBSF Shopping Park VII"; "E M PROF DOMINGOS PIMENTEL" → "E. M. Prof. Domingos Pimentel". As siglas ficam em maiúsculas. */
const SIGLA_DE_LUGAR = /^(UBS|UBSF|USF|ESF|PSF|UPA|UAI|UAPS|UAPSF|UMS|USB|UBASF|UNIFESP|UFU|UFMG|CAPS|CAIC|CEI|CEU|CEMEI|CMEI|CMEIS|EMEI|EMEF|EMEB|EMEIEF|EMEFEI|EMEIF|EMEFM|EEF|EEFM|EEEF|EEEM|EEEFM|EEB|EEM|EEEP|EEI|EEIEF|UEB|UI|UE|CE|EE|EM|ETEC|ETE|FATEC|CIEP|CIEM|CEM|CEF|CED|CIL|JI|NEI|NEIM|CEMAE|IFTM|IFMG|IFSP|IFBA|CEFET|APAE|EJA|CEEBJA|AMA|AME|UCCI|PA|PS|PSE|HU|HC|HMMDOLC|SESI|SENAI|II|III|IV|VI|VII|VIII|IX|XI|XII|XIII|XIV|XV|XVI|XX|XXIII)$/;
/** As palavras curtas que começam um nome e não são sigla. */
const CURTAS = new Set("ana eva lar sao rui ruy ema ada ivo bom casa polo vila nova jose joao luiz luis sede ilha zona rosa vera alto novo casi unid esc cent hosp post santa aldo ary caio davi dora elza enio eloi elsa igor ines iris ivan jair jean joel lais lara lea leia leo levi lia lino lucy luzi mara nair noe olga oto otto paul raul rita ruth saul sara tito yara zelia zeca alba alda alma aida anna ayrton cora dom frei irma dona arco mini anjo vovo nucl raio hugo diva vo ida rio ouro edna mae pio leda doce anto boa nilo meu bela flor tome geny nice abel mary pre col inst sala pref jd tia tio sol luz paz amor".split(" "));
const ABREVIA = { prof: "Prof.", profa: "Profa.", profª: "Profª", dr: "Dr.", dra: "Dra.", sta: "Sta.", sto: "Sto.", pe: "Pe.", sgt: "Sgt.", cel: "Cel.", cap: "Cap.", gov: "Gov.", dep: "Dep.", ver: "Ver.", d: "D.", n: "N.", s: "S." };
export function nomeDoLugar(nome, cidade = "") {
  const limpo = nome.trim().replace(/ª(?=\p{L})/gu, "ª ").replace(/\s+/g, " ").replace(/^E\.? ?M\.? (?=\S{3})/, "E. M. ").replace(/^E\.? ?E\.? (?=\S{3})/, "E. E. ").replace(/^(E\. [ME]\. )(?:E\.? ?[FMI]\.? )/, "$1");
  return acentuar(limpo.split(" ").map((p, i, todas) => {
    const so = p.replace(/[.,()-]/g, ""), junto = p.toLowerCase();
    if (i && i < todas.length - 1 && PEQUENAS.has(junto)) return junto;
    if (SIGLA_DE_LUGAR.test(so) || /^IF[A-Z]{1,4}$/.test(so) || /^[A-Z]\.$/.test(p) || /\d/.test(p) || (/^[B-DF-HJ-NP-TV-Z]{3,}$/.test(so) && !ABREVIA[junto]) || (!i && /^[A-Z]{2,4}$/.test(so) && !CURTAS.has(junto))) return p;
    if (i && ABREVIA[so.toLowerCase()] && so.length === p.replace(".", "").length) return ABREVIA[so.toLowerCase()];
    return junto.replace(/(^|[-('"/.])(\p{L})/gu, (_, a, b) => a + b.toUpperCase());
  }).join(" "), cidade);
}
