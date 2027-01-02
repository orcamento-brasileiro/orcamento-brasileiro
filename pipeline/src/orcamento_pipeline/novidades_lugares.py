"""O que aconteceu em cada cidade ou estado seguido por e-mail: licitações abertas, contratos novos e emendas pagas.

O boletim mensal (.github/scripts/boletim.py) mostra isso junto com as contas. Aqui só se coleta: a escolha do que é
novo para cada pessoa fica no envio, pela data do último e-mail dela.

- licitações abertas: PNCP, /contratacoes/proposta (as que ainda recebem propostas). As concorrências do país inteiro
  (é por elas que se contrata obra) e, das cidades seguidas, também os pregões. A mesma licitação costuma estar duas
  vezes no portal, mandada por dois sistemas: juntam-se pelo número do processo.
- contratos: PNCP, os publicados de `--desde` até ontem, dia por dia (contratos.baixar_dia_todos). O dia de hoje fica
  de fora porque ainda não acabou: entra no próximo e-mail.
- emendas: o arquivo do explorador (CGU), só o último mês fechado. O mês em andamento muda a cada semana, e o e-mail
  seguinte não teria como dizer o que já foi contado.

Só entram os órgãos do Executivo do lugar. Ficam de fora a Câmara, a Assembleia, a Justiça e os consórcios de várias
cidades, que o portal põe na cidade da sede.

O texto do portal é público, mas pode trazer o nome de quem é atendido: passa pelo mesmo filtro do site
(textos_contratos.Limpador) antes de virar título.

Entrada: {"desde": "2026-11-27", "alvos": ["mun-4205407", "uf-SC"]}, de `boletim.py --lugares`.
Saída: {"desde", "ate", "lugares": {alvo: {"licitacoes", "contratos", "emendas"}}}.

  uv run novidades-lugares --lugares lugares.json --saida novidades.json
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import re
import time
import urllib.parse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb

from . import aplicativo, contratos
from .emendas_mapa import SEM_NUMERO
from .explorador_emendas import NAO_LIBERADO
from .fichas_emendas import slug
from .textos_contratos import Limpador, pessoas_dos_contratos

ABERTAS = "https://pncp.gov.br/api/consulta/v1/contratacoes/proposta"
PORTAL = "https://pncp.gov.br/app"
CONCORRENCIA = 4, 5   # eletrônica e presencial
PREGAO_ELETRONICO, PREGAO_PRESENCIAL = 6, 7
RITMO = 2.5   # segundos entre as consultas de licitação: a cada 1,3 s o portal bloqueia depois de seis pedidos (medido em 31/12/2026)
DIAS_ABERTAS = 180    # até quando vai o prazo das licitações procuradas
MAIORES_DO_DIA = 5    # contratos guardados por dia e lugar: bastam para saber os maiores de qualquer período
FATIA_ABSURDA = 0.5   # uma compra só de mais de metade do que o lugar gasta no ano é erro de digitação
RESUMO = "emendas-explorador-resumo.json"

FORA_DO_EXECUTIVO = re.compile(r"(?i)\bc[âa]mara\s+(?:municipal|de vereadores)|\bassembl[ée]ia legislativa|\btribunal\b|\bminist[ée]rio p[úu]blico|"
                               r"\bdefensoria\b|\bprocuradoria[- ]geral de justi[çc]a|\bcons[óo]rcio\b|\bassocia[çc][ãa]o dos munic")


# ---------------------------------------------------------------- títulos

MAXIMO = 80
_ART = r"(?:(?:as|os|a|o|uma?)\s+)"
_DE = r"(?:de|das|dos|da|do)\b"
_ENG = r"engenharia(?:\s+(?:civil|el[ée]trica))?"
_ESPECIAL = r"(?:devidamente\s+)?(?:especializad|capacitad|habilitad|qualificad)[ao]s?(?:\s*\(s\))?"
_QUEM = (r"(?:(?:de|da|do)\s+)?" + _ART + r"?(?:empresas?|pessoas?\s+jur[íi]dicas?|prestador(?:a|es)?|ag[êe]ncia|institui[çc][ãa]o)(?:\s*\(s\))?"
         r"(?:\s+(?:ou|e/ou)\s+cons[óo]rcio(?:\s+de\s+empresas)?)?(?:\s+(?:d[aeo]|n[ao]|em)\s+(?:(?:ramo|[áa]rea|segmento)\s+d[aeo]\s+)?(?:" + _ENG + r"|constru[çc][ãa]o)(?:\s+civil)?(?:\s*(?:e|/)\s*(?:arquitetura|constru[çc][ãa]o\s+civil))?)?(?:\s+do\s+ramo(?:\s+pertinente)?)?"
         r"(?:\s+(?:e\s+)?" + _ESPECIAL + r")*(?:\s+(?:n[ao]|em|d[aeo])\s+(?:(?:ramo|[áa]rea|segmento)\s+d[aeo]\s+)?(?:" + _ENG + r"|constru[çc][ãa]o\s+civil)(?:\s*(?:e|/)\s*(?:arquitetura|constru[çc][ãa]o\s+civil))?)?")
_LIGA = r"(?:\s*,)?\s*(?:(?:para|visando|objetivando|a fim de|com vistas [àa]|na|no|em|com)\s+)?(?:(?:as|os|a|o|futur[ao]s?|e|eventua(?:l|is))\s+)*"
_ACAO = (r"(?:execu[çc][ãa]o|realiza[çc][ãa]o|presta[çc][ãa]o|fornecimento|aquisi[çc][ãa]o|compra|adquirir|executar|realizar|prestar|fornecer|contrata[çc][ãa]o)"
         r"(?:\s+(?:parcelad[ao]|cont[íi]nu[ao]|continuada|integral|imediata))?\s+(?:" + _DE + r"\s+)?" + _ART + r"?")
_OBRA = (r"(?:obras?|servi[çc]os?(?:\s+cont[íi]nuos?|\s+continuados?)?(?:\s+t[ée]cnicos?)?(?:\s+especializados?)?(?:\s+comuns?)?(?:\s+de\s+" + _ENG + r")?(?:\s*\([^)]*\))?)"
         r"(?:\s*:\s*|,?\s+(?:para|" + _DE + r"|referentes?\s+[àa]s?|relativ[ao]s?\s+[àa]s?|(?:visando|objetivando)(?:\s+[àa])?|(?:futur[ao]s?\s+e\s+)?parcelad[ao]s?\s+de|necess[áa]ri[ao]s?\s+(?:para|[àa]s?|ao))\s+)" + _ART + r"?(?=\w{4})")
# O que se tira do começo, uma camada por vez: "Contratação de empresa especializada para | execução de | obras de | drenagem…"
COMECOS = [re.compile("(?i)^" + r) for r in (
    r"\[[^\]]{2,40}\]\s*[-–:]*\s*",
    r"(?:a|o)\s+(?:presente|objeto|licita[çc][ãa]o)\b.{0,60}?\b(?:[ée]|tem\s+(?:por|como)\s+(?:objeto|objetivo|finalidade)|constitui(?:-se)?|visa)\s*(?:a|o)?\s*:?\s+(?=\w)",
    r"(?:objeto|resumo do objeto|finalidade)\s*[:\-–]\s*",
    r"(?:constitui(?:-se)?\s+)?(?:(?:o|a)\s+)?objeto\s+d[eo].{0,60}?\s(?:(?:a|o|é\s+[ao])\s+)?(?=contrata|aquisi|presta|execu|fornec|loca)",
    r"(?:o\s+)?objeto\s+(?:trata(?:-se)?\s+d[aeo]|consiste\s+(?:em|n[ao]))\s+",
    r"(?:(?:em|pelo|sob)\s+)?(?:o\s+)?regime\s+de\s+empreitada\b.{0,60}?\bpara\s+(?:a\s+)?",
    r"(?:(?:abertura\s+de\s+)?processo\s+licitat[óo]rio|solicita[çc][ãa]o)\s+(?:destinad[ao]\s+[àa]|para(?:\s+a)?|visando\s+[àa]?|de)\s+(?=contrata|aquisi)",
    r"(?:sele[çc][ãa]o|escolha)\s+d[ae]\s+proposta.{0,60}?\bpara\s+(?:a\s+)?",
    r"a\s+contratada\s+se\s+obriga\s+a\s+",
    # As escolas do governo de São Paulo: "serviços especializados de arquitetura e engenharia, objetivando a execução de serviços de | reforma…"
    r"(?:c?ontrata[çc][ãa]o\s+de\s+)?servi[çc]os\s+(?:especializados\s+)?de\s+arquitetura\s+e\s+engenharia\s*,?\s*(?:objetivando|visando|para)\s+(?:a\s+necessidade\s+de\s+|a\s+)?(?!elabora)"
    r"(?:execu[çc][ãa]o\s+(?:d[eo]s?\s+)?)?(?:de\s+)?(?:servi[çc]os\s*:?\s+(?:de\s+|para\s+a\s+)?)?(?:execu[çc][ãa]o\s+de\s+)?",
    r"[^:]{4,60}?\s+[-–]\s+(?=contrata[çc][ãa]o\s+d)", r"[“\"]\s*(?=obras?\b|contrata)",
    r"(?:ata\s+de\s+)?registro\s+de\s+pre[çc]os?\s+(?:referentes?\s+[àa]o?|para)\s+(?:a\s+)?",
    r"ades[ãa]o\b.{0,120}?\bata\s+de\s+registro\s+de\s+pre[çc]os?\b.{0,220}?,?\s+para\s+(?:a\s+)?(?=aquisi|contrata|execu|presta|fornec|loca|compra)",
    r"contrata[çc][ãa]o\s+(?:a\s+ser\s+realizada\s+)?junto\s+[àa]o?\s+\S+\s+para\s+(?:a\s+)?",
    r"contrata[çc][ãa]o\s+sem\s+car[áa]c?ter\s+de\s+exclusividade\s+(?:de\s+)?",
    r"contrata[çc][ãa]o\s+de\s+(?:pessoa|empresa)(?:\s+jur[íi]dica)?\s+n[º°o.]*\s*[\d./-]+\s*,?\s*(?:para\s+)?",
    r"contrata[çc][ãa]o\s+(?:(?:direta|emergencial)\s+)?d[ao]\s+(?:institut|associa|funda|cooperativa)\w*\b.{3,110}?\bpara\s+(?:a\s+)?(?=realiza|presta|execu)",
    r"contrata[çc][ãa]o\s+de\s+institui[çc][ãa]o\s+financeira\b.{0,140}?\bpara\s+(?:a\s+)?(?:presta[çc][ãa]o,?\s+(?:em\s+car[áa]ter\s+de\s+exclusividade,?\s+)?(?:d[eo]s?\s+)?)?",
    r"contrata[çc][ãa]o\s*,?\s+(?:em\s+regime\s+)?(?:semi-?\s?)?integrad[ao]\s*,?\s+para\s*:?\s*(?:a\s+)?",
    r"(?:a\s+)?contrata[çc][ãa]o\s+" + _QUEM + r"\s+de\s+(?=servi[çc])",
    r"(?:a\s+)?contrata[çc][ãa]o\s+" + _QUEM + r"\s*,\s*(?:mediante|por\s+meio|atrav[ée]s)\b[^,]{0,60},.{0,120}?\bpara\s+(?:a\s+)?",
    r"n[ao]\s+[áa]rea\s+d[aeo]\s+",
    r"(?:contrata[çc][ãa]o\s*,?\s+)?em\s+car[áa]ter\s+(?:de\s+)?(?:emerg[êe]nci\w*|excepcional)(?:\s+e\s+tempor[áa]rio)?\s*,?\s+(?:d[aeo]s?\s+)?(?=\w{4})",
    r"\d{1,2}(?:\.\d{1,2})+\.?\s+(?=[A-Za-zÀ-ÿ]{4})",
    r"(?:o\s+objeto\s+)?refere-se\s+(?:[àa]o?s?)\s+", r"(?:o\s+valor|o\s+recurso|os\s+recursos)\s+ser(?:[áa]|[ãa]o)\s+(?:destinad|utilizad|aplicad)[ao]s?\s+(?:para\s+)?(?:[àa]o?s?|n[ao]s?|em)?\s+",
    r"\d{1,2}\s*[-–.)]\s+(?=[A-Za-zÀ-ÿ]{4})",
    r"(?:concorr[êe]ncia|preg[ãa]o|edital|processo|dispensa|inexigibilidade)(?:\s+(?:p[úu]blica|eletr[ôo]nic[ao]|presencial|licitat[óo]rio|de licita[çc][ãa]o))*\s*(?:n[º°o.]*\s*)?[\d./-]+\s*[-–:]*\s*",
    r"(?:pr[ée]-qualifica[çc][ãa]o|(?:sistema\s+de\s+)?registro\s+de\s+pre[çc]os?|srp|sele[çc][ãa]o|credenciamento)\s*(?:,\s*)?(?:para|visando|de|objetivando|destinado\s+[àa])\s+(?:(?:as|os|a|o|à|futur[ao]s?|e|eventua(?:l|is))\s+)*(?=\w{5})",
    r"(?:a\s+)?contrata[çc](?:[ãa]o|[õo]es)\s+(?:(?:semi-?\s?)?integrada\s*,?\s+|direta\s+|emergencial\s+)?" + _QUEM + _LIGA,
    r"(?:a\s+)?contrata[çc](?:[ãa]o|[õo]es)\s+(?:semi-?\s?integrada\s+|integrada\s+)?(?:" + _DE + r"\s+)?",
    _QUEM + r"\s+(?:para|em)\s+" + _ART + "?",
    r"(?:futur[ao]s?|eventua(?:l|is))\s+(?:e\s+(?:futur[ao]s?|eventua(?:l|is))\s+)?",
    # "Elaboração dos projetos básico e executivo e execução das obras de…": o que interessa é a obra
    r"(?:elabora[çc][ãa]o\s+(?:e\s+desenvolvimento\s+)?(?:" + _DE + r"\s+)?)?(?:estudos?|(?:ante)?projetos?)\b.{0,220}?(?:\be|\bbem\s+como|,)\s+(?:para\s+)?(?:a\s+)?execu[çc][ãa]o\s+(?:" + _DE + r"\s+)?(?=obras?\b)",
    r"obras?(?:,|\s+e)\s+fornecimento\b.{0,170}?\b(?:necess[áa]ri|destinad)[ao]s?\s+[àa]\s+",
    r"(?:materia(?:l|is)|m[ãa]o[- ]de[- ]obra)\b[^.]{0,80}?\bpara\s+(?:a\s+)?(?=constru|reforma|execu|amplia)",
    _ACAO, _OBRA,
)]
# Onde a frase deixa de dizer o que é e passa a dizer como, por que ou sob que papel.
FIM = re.compile(r"(?i)\s*(?:[,;]\s*|\s[-–]\s*|\.\s+|\s)\(?(?=(?:conforme|de acordo|em conformidade|nos termos|segundo|mediante|por meio|atrav[ée]s|visando|objetivando|com vistas|a fim de|"
                 r"destinad[ao]s?\s+(?:a|ao|[àa]s?|para)\s+(?:atend\w*|supr\w*|manuten\w*|uso|desenvolv\w*)|para\s+(?:atender|atendimento|suprir|apresenta[çc][ãa]o)|"
                 r"a\s+serem?\s|a\s+realizar-se|com\s+(?:o\s+)?(?:fornecimento|emprego|material)|incluindo|inclusive|incluso|compreendendo|contemplando|"
                 r"no\s+[âa]mbito|objeto\s+d[eoa]|vinculad[ao]|referente\s+ao\s+(?:conv|contrato|processo|termo)|sob\s+(?:o\s+)?regime|pelo\s+per[íi]odo|com\s+recursos|recursos?\s+(?:de|do|da)|"
                 r"especifica[çc][õo]es|popularmente conhecid[ao]|condi[çc][õo]es|quantidades|lei\s+(?:n|14|8)|\(?renovado|termo de (?:refer|conv|compr)|conv[êe]nio|contrato de repasse|edital|item exclusivo|"
                 r"nov[ao]s?,?\s+zero|zero\s+km|devidamente|que\s+(?:ter[áa]|ser[áa]))\b)")
FRACO = re.compile(r"(?i)\s+(?:e|com|para|em|na|no|nas|nos|de|da|do|das|dos|por|que|,|a|o|ao|à|às|as|os|ou|sob|entre|cujo|bem|sua|seu)$")
# Depois destas palavras vem um nome próprio: serve para devolver a maiúscula aos textos escritos só em maiúsculas.
LUGAR = re.compile(r"\b(ee[bfim]+|ruas?|avenidas?|av\.?|bairros?|servid[ãa]o|travessa|pra[çc]a|estrada|rodovia|escola|creche|emei|emef|cmei|igarap[ée]|c[óo]rrego|rio|distrito|loteamento|comunidade|"
                   r"vila|jardim|parque|linha|conjunto|residencial|povoado|s[íi]tio|fazenda|morro|gin[áa]sio|est[áa]dio|cantora?|banda|dupla|grupo|hospital|munic[íi]pio de|cidade de)\s+")
_PEQUENA = {"de", "da", "do", "das", "dos", "e"}
_COMUM = set("""municipal estadual publica público pública publico infantil no na nos nas em com para por de da do das dos e a o as os ao sem zona rural urbana centro que sobre até localizada localizado
    denominada denominado principal nova novo entre conforme tipo artística artístico musical regional geral escolar básica fundamental integral""".split())
SIGLA = re.compile(r"\b(ubs|upa|caee|eeb|eebm|reurb|cei|samu|cras|creas|caps|emei|emef|emeb|cmei|eta|ete|br|sus|led|apae|cbuq|tsd|epi|epis|glp|tv|tvs|ltda|gps|dvr|cftv|stf|pvc|[ivx]{2,4})\b", re.I)


def _nomes(s: str) -> str:
    """"rua xv de novembro" → "rua XV de Novembro": até três palavras depois de "rua", "bairro", "escola"…"""
    fim, partes = 0, []
    for m in LUGAR.finditer(s):
        if m.start() < fim:
            continue
        pedaco, i = [], m.end()
        for p in re.finditer(r"([^\s,;.()/-]+)(\s*)", s[i:]):
            if p.start() != sum(len(x) for x in pedaco) or (p[1] in _COMUM and not (pedaco and p[1] in _PEQUENA)) or len([x for x in pedaco if x.strip() not in _PEQUENA]) >= 4:
                break
            pedaco.append((p[1] if p[1] in _PEQUENA else p[1][:1].upper() + p[1][1:]) + p[2])
        partes += [s[fim:i], "".join(pedaco)]
        fim = i + sum(len(x) for x in pedaco)
    return "".join(partes) + s[fim:]


def normal(s: str) -> str:
    """Texto só em maiúsculas em letra normal, com o acento que falta e as siglas e os nomes de rua de volta."""
    letras = re.sub(r"[^A-Za-zÀ-ÿ]", "", s)
    if letras and sum(x.isupper() for x in letras) / len(letras) > 0.7:
        s = _nomes(re.sub(r"\s*([/-])\s*(?=[A-Z]{2}\b)", r"\1", s).lower())
        s = re.sub(r"(?<=[/-])(ac|al|am|ap|ba|ce|df|es|go|ma|mg|ms|mt|pa|pb|pe|pi|pr|rj|rn|ro|rr|rs|sc|se|sp|to)\b", lambda m: m[0].upper(), s)
        s = SIGLA.sub(lambda m: {"tvs": "TVs"}.get(m[0].lower(), m[0].upper()), s)
    return aplicativo.acentos(s)


# O que sobra não pode começar no meio da frase ("qual forneça materiais", "e instalação de…", "caráter técnico").
MEIO = re.compile(r"(?i)^(?:/|(?:e|ou|de|d[ao]s?|que|qual|s|com|por|para|car[áa]ter|isoladamente|sob|conforme|comuns?|especiais|necess[áa]ri[ao]s?|cont[íi]nu[ao]s?|m[óo]vel|t[ée]cnic[ao]s?|n[ao]s?|a\s+ser(?:em)?|"
                  r"futur[ao]s?|natureza|integrada|direta|emergencial|parcelad[ao]|el[ée]trica|engenharia|elabora[çc][ãa]o\s+e(?!\s+desenvolvimento)|empresas?|objeto|constitui|formaliza[çc][ãa]o|mediante|financeira|especializad[ao]s?)\b|n[º°]|\d+[º°\)]|empresas?\b.{0,30},)")


_POR_EXTENSO = (r"(?:uma?|dois|duas|tr[êe]s|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|treze|(?:quat|c)orze|quinze|dez[ea]sseis|dez[ea]ssete|dezoito|dez[ea]nove|vinte|trinta|quarenta|cinq[uü]enta|"
                r"sessenta|setenta|oitenta|noventa|cem|cento|(?:duz|trez|quatroc|quinh|seisc|setec|oitoc|novec)ent[ao]s|quinhent[ao]s|mil)")
_INSUMO = r"(?:todos\s+os\s+)?(?:materia(?:l|is)|m[ãa]o[- ]de[- ]obra|equipamentos?|insumos|ferramentas|m[áa]quinas|servi[çc]os)(?:\s+necess[áa]ri[ao]s?)?"
# ", com fornecimento de material e mão de obra," no meio da frase não diz o que é a obra.
MATERIAL = re.compile(rf"(?i)\s*[,(]?\s*\b(?:incluindo\s+|incluso\s+|com\s+)(?:o\s+)?fornecimento\s+(?:total\s+|integral\s+)?(?:de|dos)\s+{_INSUMO}(?:(?:\s*,|\s+e|\s*,?\s+bem\s+como)\s+(?:de\s+)?{_INSUMO})*\s*[,)]?")


def sem_formula(texto: str) -> str:
    """O texto a partir de onde ele começa a dizer o que se compra."""
    s = re.sub(r"(?i)c\?(?=o\b|es\b)", lambda m: "çã" if m.string[m.end():m.end() + 1] in "oO" else "çõ", re.sub(r"\s+", " ", texto or "")).strip(" .\"“”'-–:;")   # "prestac?o"
    s = re.sub(r"(?i)\bobras?\s*(?:/|e|e/ou)\s*servi[çc]os?(?:\s+comuns?|\s+especia(?:l|is))?\s+de\s+engenharia\b", "obras", s)
    s = re.sub(r"(?i)\b(obras?)(?:\s+p[úu]blicas?)?(?:\s+comuns?|\s+especia(?:l|is))?\s+de\s+engenharia(?:\s+civil)?\b", r"\1", s)
    s = re.sub(r"(?i)\b(\w{4,}) \1\b", r"\1", s)
    s = re.sub(r"(?i)\bexecu-\s?([çc][ãa]o)\b", r"execu\1", s)
    s = re.sub(r"(?i)\b([nd]o)(munic[íi]pio)\b", r"\1 \2", s)
    if (m := MATERIAL.search(s)) and m.start() >= 20 and re.match(r"\s*(?!constru|reform|paviment|drena|amplia)\w+,", s[m.end():]):
        s = s[: m.start()]   # a lista de insumos continua ("…, ferramentas, transporte, ensaios"): o que interessa já foi dito
    s = MATERIAL.sub(" ", s)
    s = re.sub(rf"(?i)\b0*(\d[\d.]*)\s*(?:\(\s*{_POR_EXTENSO}(?:(?:\s*,\s*|\s+)(?:e\s+)?{_POR_EXTENSO})*\s*\)|(?!mil\b){_POR_EXTENSO}(?:(?:\s*,\s*|\s+)(?:e\s+)?{_POR_EXTENSO})*\b)", r"\1", s)   # "4 (quatro)", "01 um"
    s = re.sub(r"(?<=[\s:])\d\)\s+(?=[A-Za-zÀ-ÿ]{4})", "", s)   # "para: 1) projeto e 2) execução"
    antes = None
    while s and s != antes:
        antes = s
        for r in COMECOS:
            resto = r.sub("", s, count=1).strip(" .-–:;,")
            if len(resto) >= 5 and not MEIO.search(resto):
                s = resto
    return s


VAGO = re.compile(r"(?i)^(?:(?:presta[çc][ãa]o de |execu[çc][ãa]o de )?(?:servi[çc]os?|obras?|empresas?|consultoria|projetos?|aquisi[çc][ãa]o|materiais|material|engenharia|contrata[çc][ãa]o|loca[çc][ãa]o|(?:ata\s+de\s+)?registro\s+de\s+pre[çc]os?|constitui|servi[çc]os\s+comuns\s+de\s+engenharia)"
                  r"(?: (?:e servi[çc]os|comuns?|t[ée]cnic[ao]s?|especializad[ao]s?|cont[íi]nuos?|de engenharia|diversos))*|[\d./ -]+)$")


SEM_ASSUNTO = re.compile(r"(?i)^ades[ãa]o\b(?!.*\b(?:para|de\s+\d)\b)|^(?:o\s+)?contrato\s+de\s+patroc|\binscrit[ao]\s+no\s+cnpj\b|^(?:formaliza[çc][ãa]o|ades[ãa]o)\b.{0,20}$|^pesquisa gerada")


def titulo_curto(texto: str, cidade: str = "", uf: str = "") -> str:
    """O que se compra ou constrói, sem a fórmula do edital: "Contratação de empresa especializada para execução de drenagem e
    pavimentação na Servidão Nunes Silveira" → "Drenagem e pavimentação na Servidão Nunes Silveira". Vazio quando o texto não diz o que é."""
    s = sem_formula(texto)
    if VAGO.search(s) or SEM_ASSUNTO.search(s):
        return ""
    # "Serviços comuns de engenharia, conforme…" ainda não disse nada: aí o corte fica para o próximo ponto.
    if m := next((m for m in FIM.finditer(s) if m.start() >= 6 and not VAGO.search(s[: m.start()])), None):
        s = s[: m.start()]
    # Uma frase só: "Módulos esportivos.Serão contemplados…". A abreviatura ("Prof. Tito", "Av. Brasil") não é fim de frase.
    s = re.split(r"(?<=[a-zà-ÿ]{4})\.\s*(?=[A-ZÀ-Ü])|(?<=[A-ZÀ-Ü]{5})\.\s+(?=[A-ZÀ-Ü])|\s\*", s)[0]
    if cidade:   # todo o e-mail é sobre a cidade: o nome dela só alonga
        nome = rf"{re.escape(cidade)}(?:\s*[/-]\s*{uf or 'XX'}\b)?"
        s = aplicativo.com_a_cidade(s, cidade, uf)
        s = re.sub(rf"(?i)[\s,-]*\b(?:(?:n[oa]|em|d[eoa]|pel[oa]|para [oa])\s+)?(?:munic[íi]pio|cidade|prefeitura(?:\s+municipal)?)\s+(?:de|do|da)\s+{nome}(?=[\s,.;)]|$)", "", s) or s
        s = re.sub(rf"(?i)[\s,-]*\b(?:n[oa]|em|d[eoa])\s+{nome}\s*$", "", s) or s
    s = re.sub(r"(?<=\w )(?:E|De|Da|Do|Das|Dos|À|Às|Ao|Em|Para|Com|No|Na|Por)(?= \w)", lambda m: m[0].lower(), s)
    s = normal(s)
    if len(s) > MAXIMO:
        corte = s[:MAXIMO + 1]
        virgula = max(corte.rfind(", "), corte.rfind(" ("), corte.rfind("; "))
        if virgula < 42:   # "Pavimentação de vias da região central e repavimentação de…": fica a primeira parte
            virgula = corte.rfind(" e ")
        cortado = virgula < 42
        s = corte[: corte.rfind(" ")] if cortado else corte[:virgula]
    else:
        cortado = False
    while (m := FRACO.search(s)) or s.endswith((",", ";", "-", "–", ":", "(")):
        s = s[: m.start()] if m else s[:-1].rstrip()
    s = re.sub(r"\s*\((?:[A-Za-z]{2,6}|\d+)\)$", "", s)
    if s.count("(") > s.count(")"):
        s = s[: s.rfind("(")].rstrip(" ,-")
    if s.count("“") != s.count("”") or s.count('"') % 2:
        s = re.sub(r"[“”\"]", "", s)
    return s[:1].upper() + s[1:] + ("…" if cortado else "")


E_OBRA = re.compile(r"(?i)\bobras?\b|constru[çc]|\breform|paviment|\brecape|\bdrenag|\bamplia[çc]|\bconten[çc]|urbaniza|\bponte\b|\brestaura[çc]|revitaliza|requalifica|\bterraplen|"
                    r"\bmuro\b|\brede de (?:esgoto|[áa]gua)|esgotamento|\bcal[çc]a(?:da|mento)|\bcobertura\b|\bquadra\b|melhorias\s+vi[áa]rias|reabilita[çc][ãa]o\s+.{0,40}rodovia|conserva[çc][ãa]o\s+especial|"
                    r"^(?:retomada\b.{0,30})?implanta[çc][ãa]o\s+d(?!.{0,50}(?:software|sistema\s+(?:de\s+gest|inform)|programa))")
SO_PAPEL = re.compile(r"(?i)^(?:elabora[çc]|servi[çc]os?\b.{0,40}(?:vistoria|consultoria|supervis|fiscaliza)|estudos?|(?:ante)?projetos?|supervis|coordena|fiscaliza|gerenciamento|gest[ãa]o|apoio|consultoria|assessoria|publicidade|concess|cess[ãa]o|permiss|aliena[çc]|"
                      r"outorga|loca[çc]|revis[ãa]o|limpeza|manejo|coleta|engenharia|arquitetura|avalia|sondagem|laudos?|inspe[çc]|levantamento|vistoria|programas?|consultoria|trabalho\s+(?:t[ée]cnico\s+)?social|controle\s+tecnol|fornecimento|aquisi|compra|produ[çc][ãa]o)")
EXECUTA = re.compile(r"(?i)(?:\be|\bbem\s+como|,)\s+(?:a\s+|para\s+)*(?:execu[çc][ãa]o|constru[çc][ãa]o|reforma|amplia[çc][ãa]o)\b")
INTEGRADA = re.compile(r"(?i)contrata[çc][ãa]o\s*,?\s+(?:em\s+regime\s+)?(?:semi-?\s?)?integrad[ao]")
CONTRATA_OBRA = re.compile(r"(?i)\b(?:execu[çc][ãa]o|contrata[çc][ãa]o|realiza[çc][ãa]o|executar)\s+(?:d[aeo]s?\s+|as?\s+)?obras?\b")


def e_obra(texto: str) -> bool:
    """Obra mesmo, e não o projeto, a fiscalização ou a "mão de obra" de outro serviço."""
    def sem_mao(t: str) -> str:
        return re.sub(r"(?i)m[ãa]o[- ]de[- ]obra", "", re.sub(r"\s+", " ", t or ""))
    inteiro, s = sem_mao(texto), sem_mao(sem_formula(texto))[:220]
    if SO_PAPEL.search(s) or re.search(r"(?i)^.{0,60}\bconsultoria\b", s):
        proprio = re.split(r"(?i)\bpara\s+(?:a\s+)?(?:reforma|constru|amplia|implanta)|\bobjetivando\b|\bdestinad", inteiro[:400])[0]   # "projeto para reforma e ampliação": só o projeto
        return bool(EXECUTA.search(proprio) or INTEGRADA.search(inteiro)) and bool(E_OBRA.search(inteiro)) and not re.search(r"(?i)^(?:supervis|fiscaliza|coordena|gerenciamento|apoio|consultoria)", s)
    if re.match(r"(?i)servi[çc]os?\b(?!.{0,30}\bengenharia)", s):   # "serviço móvel pessoal, visando à ampliação da infraestrutura": a obra é só a finalidade
        s = re.split(r"(?i)\b(?:visando|com\s+vistas|objetivando|a\s+fim\s+de|destinad[oa]s?|em\s+apoio)\b", s)[0]
    return bool(E_OBRA.search(s) or CONTRATA_OBRA.search(inteiro))


# ---------------------------------------------------------------- licitações abertas

def abertas(hoje: dt.date, modalidade: int, **filtro: str) -> list[dict]:
    """Todas as páginas de uma modalidade, uma por vez. Levanta erro se o portal não responde: sem a lista inteira, não há
    como dizer que a cidade não tem licitação."""
    xs, n, total = [], 1, 1
    while n <= total:
        q = urllib.parse.urlencode({"dataFinal": f"{hoje + dt.timedelta(days=DIAS_ABERTAS):%Y%m%d}", "codigoModalidadeContratacao": modalidade,
                                    "pagina": n, "tamanhoPagina": 50, **filtro})
        d = contratos.baixar_json(f"{ABERTAS}?{q}") or {}
        xs += d.get("data") or []
        total, n = d.get("totalPaginas") or 1, n + 1
        time.sleep(RITMO)
    return xs


def do_executivo(esfera: str | None, poder: str | None, orgao: str, unidade: str = "") -> bool:
    return esfera in ("M", "E", "D") and poder not in ("L", "J") and not FORA_DO_EXECUTIVO.search(f"{orgao} {unidade}")


def lugar_de(esfera: str | None, ibge: str, uf: str) -> str:
    return f"mun-{ibge}" if esfera == "M" else f"uf-{uf}"


def _processo(x: dict) -> str:
    """"CC 90449/2026" e "90449/2026" são o mesmo processo."""
    m = re.findall(r"(\d+)\s*/\s*(\d{4})", x.get("processo") or "")
    return f"{int(m[-1][0])}/{m[-1][1]}" if m else ""


def juntar_repetidas(lista: list[dict]) -> list[dict]:
    """A mesma licitação mandada por dois sistemas: mesmo órgão e mesmo processo, ou mesmo valor falando da mesma coisa.
    Fica o registro mais novo, com a data da primeira vez que ela apareceu."""
    unicas: list[dict] = []
    for x in sorted(lista, key=lambda x: x["publicada"], reverse=True):
        igual = next((u for u in unicas if u["cnpj"] == x["cnpj"] and (
            (x["processo"] and u["processo"] == x["processo"] and (u["valor"] == x["valor"] or not u["valor"] or not x["valor"]))
            or (x["valor"] and u["valor"] == x["valor"] and len(contratos.palavras(u["texto"]) & contratos.palavras(x["texto"])) >= 3))), None)
        if igual:
            igual["publicada"] = min(igual["publicada"], x["publicada"])
        else:
            unicas.append(dict(x))
    return unicas


def ler_aberta(x: dict) -> tuple[str, dict] | None:
    org, uni = x.get("orgaoEntidade") or {}, x.get("unidadeOrgao") or {}
    m = re.fullmatch(r"(\d{14})-1-(\d+)/(\d{4})", x.get("numeroControlePNCP") or "")
    if not m or not do_executivo(org.get("esferaId"), org.get("poderId"), org.get("razaoSocial") or "", uni.get("nomeUnidade") or ""):
        return None
    if x.get("situacaoCompraId") not in (None, 1, "1"):   # revogada, anulada ou suspensa
        return None
    return lugar_de(org["esferaId"], uni.get("codigoIbge") or "", uni.get("ufSigla") or ""), {
        "texto": x.get("objetoCompra") or "", "valor": x.get("valorTotalEstimado") or None, "cnpj": m[1], "processo": _processo(x),
        "publicada": (x.get("dataPublicacaoPncp") or "")[:10], "prazo": (x.get("dataEncerramentoProposta") or "")[:10],
        "url": f"{PORTAL}/editais/{m[1]}/{m[3]}/{int(m[2])}"}


def licitacoes(alvos: set[str], hoje: dt.date) -> tuple[dict[str, list[dict]], set[str]]:
    """As licitações de cada lugar, e os lugares em que o portal não respondeu."""
    brutas: dict[str, list[dict]] = defaultdict(list)
    falhou: set[str] = set()

    def guardar(xs: list[dict], tipo: str) -> None:
        for lido in filter(None, map(ler_aberta, xs)):
            if lido[0] in alvos:
                brutas[lido[0]].append({**lido[1], "tipo": tipo})

    for m in CONCORRENCIA:
        guardar(abertas(hoje, m), "concorrencia")

    guardar(abertas(hoje, PREGAO_PRESENCIAL), "pregao")
    for alvo in sorted(a for a in alvos if a.startswith("mun-")):
        try:
            guardar(abertas(hoje, PREGAO_ELETRONICO, codigoMunicipioIbge=alvo[4:]), "pregao")
        except RuntimeError as erro:
            print(f"  {alvo}: {erro}", flush=True)
            falhou.add(alvo)
    return {a: juntar_repetidas(v) for a, v in brutas.items()}, falhou


# ---------------------------------------------------------------- contratos

def baixar_contratos(desde: dt.date, ate: dt.date, paralelo: int = 2) -> list[Path]:
    contratos.PASTA_TODOS.mkdir(parents=True, exist_ok=True)
    dias = [desde + dt.timedelta(days=i) for i in range((ate - desde).days + 1)]
    with ThreadPoolExecutor(paralelo) as ex:
        list(ex.map(contratos.baixar_dia_todos, dias))
    return [contratos.PASTA_TODOS / f"{d:%Y%m%d}.json.gz" for d in dias]


def ler_contratos(arquivos: list[Path], alvos: set[str]) -> tuple[dict[str, list[dict]], list[tuple]]:
    """Os contratos de cada lugar, e (tipo de pessoa, nome, texto) de todos: o filtro de privacidade aprende os nomes de gente
    com o país inteiro."""
    por_lugar: dict[str, dict[str, dict]] = defaultdict(dict)
    todos = []
    for arq in arquivos:
        for (ident, esfera, poder, ibge, uf, cnpj, orgao, unidade, _assin, cat, pessoa, _forn, nome, objeto, valor, publ) in json.loads(gzip.decompress(arq.read_bytes())):
            todos.append((pessoa, nome, objeto))
            alvo = lugar_de(esfera, ibge, uf)
            m = re.fullmatch(r"(\d{14})-2-(\d+)/(\d{4})", ident or "")
            if alvo not in alvos or not m or cat in contratos.NAO_E_GASTO or not do_executivo(esfera, poder, orgao, unidade):
                continue
            por_lugar[alvo][ident] = {"id": ident, "cnpj": cnpj, "texto": objeto, "quem": nome, "pessoa": pessoa == "PF", "valor": valor, "publicado": publ,
                                      "url": f"{PORTAL}/contratos/{m[1]}/{m[3]}/{int(m[2])}"}
    return {a: sorted(v.values(), key=lambda x: -x["valor"]) for a, v in por_lugar.items()}, todos


def valor_confere(x: dict, gasto: float | None) -> bool:
    """O mesmo exame do site (contratos.motivo_fora): o portal aceita qualquer valor digitado."""
    conferido = contratos.conferir_contrato(x["id"])
    return conferido is not None and contratos.motivo_fora(x["id"], x["valor"], gasto, conferido) is None


def tirar_errados(lista: list[dict], gasto: float | None) -> list[dict]:
    """Confere os maiores, um a um, até os cinco primeiros terem o valor certo. Abaixo de R$ 1 milhão um erro não muda a conta."""
    certos, resto = [], list(lista)
    while resto and len(certos) < contratos.CONFERIR_MAIORES and resto[0]["valor"] >= contratos.CONFERIR_MINIMO:
        x = resto.pop(0)
        if valor_confere(x, gasto):
            certos.append(x)
        else:
            print(f"  fora, valor não confere: {x['id']} (R$ {x['valor']:,.2f})", flush=True)
    return certos + resto


TETO_REPETIDO = 100_000   # daqui para cima, o mesmo texto e o mesmo valor com empresas diferentes é um teto só


def tetos_repetidos(lista: list[dict]) -> set[str]:
    """No credenciamento, cada clínica assina um contrato com o valor do total que todas dividem: 19 contratos de R$ 2,7 milhões são
    R$ 2,7 milhões. Os contratos depois do primeiro, que não entram na soma."""
    vistos, repetidos = {}, set()
    for x in lista:
        chave = (x["cnpj"], x["texto"], x["valor"])
        if x["valor"] >= TETO_REPETIDO and vistos.setdefault(chave, x["quem"]) != x["quem"]:
            repetidos.add(x["id"])
    return repetidos


# ---------------------------------------------------------------- emendas

# O nome oficial da área, em palavras comuns (as mesmas do mapa das emendas).
AREAS = {"Urbanismo": "Ruas e obras urbanas", "Desporto e lazer": "Esporte e lazer", "Comércio e serviços": "Turismo e comércio", "Encargos especiais": "Repasse direto",
         "Múltiplo": "Várias áreas", "Gestão ambiental": "Meio ambiente", "Organização agrária": "Reforma agrária", "Essencial à justiça": "Justiça"}
# Texto que fala do trâmite, e não do uso do dinheiro.
SEM_USO = re.compile(r"(?i)^(?:em atendimento|em resposta|conforme|ajust|altera[çc])")


def para_que(objetos: list[str], tipo: str, area: str, cidade: str, uf: str) -> str:
    curta, pedido = aplicativo.finalidade([x for x in objetos if not SEM_USO.search(x.strip())])
    if pedido == "varios":
        return "Vários usos"
    if curta:
        titulo = titulo_curto(curta, cidade, uf)
        if re.fullmatch(r"(?i)equipamentos? e materia(?:l|is) permanentes?", titulo):
            return "Equipamentos e móveis para a saúde" if area == "Saúde" else "Equipamentos e móveis"
        return titulo
    return "Emenda Pix, sem uso informado" if tipo == "Pix" else AREAS.get(area, area)


def mes_fechado(hoje: dt.date) -> tuple[int, int]:
    ultimo = hoje.replace(day=1) - dt.timedelta(days=1)
    return ultimo.year, ultimo.month


def emendas(lugares: dict[str, dict], hoje: dt.date) -> dict[str, dict]:
    """O que a prefeitura (ou o governo do estado) recebeu de emendas no último mês fechado. `lugares`: {alvo: resumo do site}."""
    alvos = set(lugares)
    resumo = json.loads((aplicativo.REFERENCIA / RESUMO).read_text(encoding="utf-8"))
    ano, mes = mes_fechado(hoje)
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs")
    pagamentos, textos = resumo["copias"].get("lugar") or resumo["pagamentos"], resumo["textos"]
    if con.execute(f"SELECT max(ano * 100 + mes) FROM read_parquet('{pagamentos}')").fetchone()[0] < ano * 100 + mes:
        raise SystemExit(f"o arquivo de emendas ainda não tem {mes:02d}/{ano}")
    cidades, ufs = sorted(a[4:] for a in alvos if a.startswith("mun-")), sorted(a[3:] for a in alvos if a.startswith("uf-"))
    con.execute(f"""CREATE TABLE r AS SELECT CASE WHEN grupo = 'Prefeitura' THEN 'mun-' || ibge ELSE 'uf-' || uf END AS alvo, * FROM read_parquet('{pagamentos}')
                    WHERE ano = {ano} AND mes = {mes} AND ((grupo = 'Prefeitura' AND list_contains(?, ibge)) OR (grupo = 'Governo estadual' AND list_contains(?, uf)))""",
                [cidades, ufs])
    # Pagamento sem o número da emenda não ganha objeto: seria o de qualquer convênio sem número de quem tem o mesmo nome.
    pedidos: dict[tuple[str, str], list[str]] = defaultdict(list)
    for emenda, codigo, nome, objeto in con.execute(f"""SELECT DISTINCT emenda, codigo, beneficiario, objeto FROM read_parquet('{textos}')
            WHERE emenda IN (SELECT emenda FROM r) AND emenda <> '{SEM_NUMERO}' AND situacao <> '{NAO_LIBERADO}' ORDER BY ALL""").fetchall():
        for chave in {codigo, slug(nome or "")} - {"", None, "sem-nome"}:
            pedidos[(emenda, chave)].append(objeto or "")
    quem_mandou, _ = aplicativo.autores()
    saida: dict[str, dict] = {}
    for alvo, emenda, autor, tipo, codigo, favorecido, area, valor in con.execute("""
            SELECT alvo, emenda, min(autor), min(tipo), codigo, min(favorecido), min(area), sum(valor) AS v FROM r GROUP BY alvo, emenda, codigo
            HAVING v > 0 ORDER BY v DESC, emenda""").fetchall():
        d = saida.setdefault(alvo, {"mes": f"{ano}-{mes:02d}", "total": 0.0, "emendas": set(), "linhas": {}})
        d["total"] += valor
        d["emendas"].add(emenda)
        r = lugares[alvo]
        para = para_que(pedidos.get((emenda, codigo)) or pedidos.get((emenda, slug(favorecido or ""))) or [], tipo, area, r["nome"] if r["esfera"] == "mun" else "", r["uf"])
        a = quem_mandou.get(slug(autor), {})
        nome, cargo = a.get("nome", autor), (a.get("cargo") or "").split(",")[0]
        linha = d["linhas"].setdefault((nome, para), {"para": para, "autor": nome, "cargo": cargo[:1].lower() + cargo[1:], "valor": 0.0})
        linha["valor"] += valor
    return {a: {"mes": d["mes"], "total": round(d["total"]), "n": len(d["emendas"]),
                "maiores": [{**x, "valor": round(x["valor"])} for x in sorted(d["linhas"].values(), key=lambda x: -x["valor"])[:3]]} for a, d in saida.items()}


# ---------------------------------------------------------------- tudo junto

def nomes_dos_lugares(site: str, alvos: list[str]) -> dict[str, dict]:
    """Nome, UF e gasto do ano, do mesmo resumo que o e-mail usa."""
    def um(alvo: str) -> dict:
        return aplicativo.ler(f"{site}/seguir/resumo/{alvo}.json")
    with ThreadPoolExecutor(8) as ex:
        return dict(zip(alvos, ex.map(um, alvos)))


def coletar(alvos: list[str], desde: dt.date, hoje: dt.date, site: str) -> dict:
    conjunto, ate = set(alvos), hoje - dt.timedelta(days=1)
    lugares = nomes_dos_lugares(site, alvos)
    abertas_, falhou = licitacoes(conjunto, hoje)
    novos, todos = ler_contratos(baixar_contratos(desde, ate), conjunto)
    filtro = Limpador(pessoas_dos_contratos(todos, {r["nome"] for r in lugares.values()}))
    recebidas = emendas(lugares, hoje)

    def gasto_de(alvo: str) -> float | None:
        return (lugares[alvo].get("retrato") or {}).get("total")
    with ThreadPoolExecutor(4) as ex:   # um lugar por vez, dos maiores contratos para os menores
        certos = dict(zip(alvos, ex.map(lambda a: tirar_errados(novos.get(a, []), gasto_de(a)), alvos)))

    def titulo(x: dict, r: dict) -> str:
        texto, neutro = filtro.texto(x["texto"], x.get("quem"), x.get("pessoa", False), tirar_nome=True)
        return texto if neutro else titulo_curto(texto, r["nome"] if r["esfera"] == "mun" else "", r["uf"])

    saida = {}
    for alvo in alvos:
        r = lugares[alvo]
        gasto = gasto_de(alvo)
        lics = []
        for x in abertas_.get(alvo, []):
            t = titulo(x, r)
            valor = x["valor"] if not (gasto and x["valor"] and x["valor"] > gasto * FATIA_ABSURDA) else None
            lics.append({"titulo": t, "valor": valor, "obra": x["tipo"] == "concorrencia" and e_obra(x["texto"]),
                         "publicada": x["publicada"], "prazo": x["prazo"], "url": x["url"]})
        contr = certos[alvo]
        repetidos = tetos_repetidos(contr)
        dias: dict[str, list] = defaultdict(lambda: [0, 0.0])
        maiores, no_dia = [], Counter()
        for x in contr:   # do maior para o menor
            d = dias[x["publicado"]]
            d[0] += 1
            if x["id"] in repetidos:
                continue
            d[1] += x["valor"]
            no_dia[x["publicado"]] += 1
            if no_dia[x["publicado"]] <= MAIORES_DO_DIA:
                maiores.append(x)
        saida[alvo] = {
            **({"erro": True} if alvo in falhou else {}),
            "licitacoes": sorted(lics, key=lambda x: -(x["valor"] or 0)),
            "contratos": {"dias": {d: [n, round(v, 2)] for d, (n, v) in sorted(dias.items())},
                          "maiores": [{"titulo": titulo(x, r), "quem": aplicativo.acentos(filtro.fornecedor(x["texto"], x["quem"], x["pessoa"])), "pessoa": x["pessoa"], "valor": x["valor"],
                                       "publicado": x["publicado"], "url": x["url"]} for x in maiores]},
            "emendas": recebidas.get(alvo)}
    return {"desde": desde.isoformat(), "ate": ate.isoformat(), "mesEmendas": "%d-%02d" % mes_fechado(hoje), "lugares": saida}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--lugares", type=Path, required=True, help='{"desde": "AAAA-MM-DD", "alvos": [...]}, de boletim.py --lugares')
    p.add_argument("--saida", type=Path, required=True)
    p.add_argument("--site", default=aplicativo.SITE)
    a = p.parse_args()
    pedido = json.loads(a.lugares.read_text(encoding="utf-8"))
    doc = coletar(sorted(set(pedido["alvos"])), dt.date.fromisoformat(pedido["desde"]), dt.date.today(), a.site.rstrip("/"))
    a.saida.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    ls = doc["lugares"].values()
    print(f"{len(ls)} lugares, de {doc['desde']} a {doc['ate']}: {sum(1 for x in ls if any(y['obra'] for y in x['licitacoes']))} com obra em licitação, "
          f"{sum(1 for x in ls if x['contratos']['dias'])} com contrato novo, {sum(1 for x in ls if x['emendas'])} com emenda paga em {doc['mesEmendas']}, "
          f"{sum(1 for x in ls if x.get('erro'))} sem resposta do portal")


if __name__ == "__main__":
    main()
