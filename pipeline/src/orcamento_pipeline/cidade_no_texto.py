"""A cidade citada num texto livre ("Fundo Municipal de Saúde de Patos-PB"), para os estados que não dão a cidade numa
coluna (emendas_estaduais_*.py).

A regra prefere não achar a chutar. Um nome de cidade só conta quando o texto diz que é um lugar:
1. depois de "município", "prefeitura", "fundo municipal", "cidade" e parecidos ("Prefeitura Municipal de X"), ou antes
   da sigla do estado ("X-PB", "X/PB", "X (PB)");
2. se nada disso aparecer, depois de "em" ("evento em X") ou de um nome de entidade que leva o da cidade ("APAE de X").
Nomes em lista ("Nova Cruz, Macaíba e Monte Alegre/RN") valem juntos: se um deles conta, os outros também.
Se o texto cita duas ou mais cidades na mesma regra, a resposta é nenhuma: não dá para dividir o dinheiro entre elas.
"""

from __future__ import annotations

import functools
import json
import re

from . import cidades as c
from .politicos import sem_acento

NOMES = c.RAIZ / "site" / "public" / "data" / "mapa" / "nomes.json"
# Cidades com nome de palavra comum, ou igual ao do estado: só contam logo depois de "município de", "prefeitura de"…
COMUNS = {"SAUDE", "CENTRAL", "BARRA", "PLANALTO", "ESPERANCA", "UNIAO", "PROGRESSO", "LIBERDADE", "LAGOA", "AMPARO", "TRIUNFO",
          "INDEPENDENCIA", "VITORIA", "PARANA", "GOIAS", "AMAPA", "RIO GRANDE", "NATIVIDADE", "ALEGRIA", "PALMEIRA", "FEIRA GRANDE",
          "SOBRADO", "AROEIRAS", "PILAR", "CONDE", "MONTANHAS", "ENCANTO", "PRATA", "SOSSEGO", "BONITO", "CAPELA", "PORTO",
          "COLONIA", "TABULEIRO", "CRISTAL", "MACHADINHO", "HARMONIA", "FELIZ", "FORMOSO", "PRIMAVERA", "BREJINHO", "ALTO ALEGRE"}
DO_ESTADO = ("DO PIAUI", "DA PARAIBA", "DO TOCANTINS", "DE GOIAS", "DO AMAPA", "DO MARANHAO", "DO CEARA", "DO PARA", "DO SUL",
             "DO NORTE", "DO AMAZONAS", "DO PARANA")
SIGLAS = "AC|AL|AM|AP|BA|CE|DF|ES|GO|MA|MG|MS|MT|PA|PB|PE|PI|PR|RJ|RN|RO|RR|RS|SC|SE|SP|TO"
GATILHO = (r"\b(?:MUNICIPIOS?|MUNIC|MUNICIPAL|MUNICIPAIS|MUN|PREFEITURAS?|PREF|CIDADES?|FMS|FMAS|FME|PM)\b")
# "Fundo Municipal de Saúde de X": o gatilho, até 8 palavras no meio e a preposição logo antes do nome.
LONGE = re.compile(GATILHO + r"(?: (?!E\b)[A-Z0-9]+){0,8} (?:DE|DO|DA|DOS|DAS|EM|NO|NA)$")
PERTO = re.compile(r"\b(?:MUNICIPIOS?|MUNIC|MUN|PREFEITURAS?|PREF|CIDADES?|FMS|FMAS|FME|PM)(?: MUNICIPAL| MUNICIPAIS| MUNIC| MUN| M)?"
                   r"(?: (?:DE|DO|DA|DOS|DAS|EM))?$")
EM = re.compile(r"\bEM$")
# "Fundo Munic. de Saúde Bom Princípio": sem a preposição antes do nome.
DIRETO = re.compile(r"\b(?:MUNICIPAL|MUNIC|MUN|M) (?:DE |DA |DO )?(?:SAUDE|EDUCACAO|ASSISTENCIA SOCIAL|ASSIST SOCIAL|CULTURA)$")
ENTIDADE = re.compile(r"\b(?:HOSPITAL REGIONAL|APAE|SANTA CASA|SANTA CASA DE MISERICORDIA|SINDICATO RURAL|SINDICATO DOS TRABALHADORES RURAIS|"
                      r"ASSOCIACAO DE PAIS E AMIGOS DOS EXCEPCIONAIS|CAMARA)(?: (?:DE|DO|DA|EM))$")


def limpo(t: str) -> str:
    """Maiúsculas sem acento, só letras e números, com um espaço entre as palavras. "d'Oeste", "do Oeste" e "D Oeste" ficam
    iguais, "Olho d'Água" e "Olho DÁgua" também, e as palavras grudadas mais comuns se soltam ("municípiode Remígio")."""
    t = sem_acento(t or "").upper()
    t = re.sub(r"[^A-Z0-9]+", " ", t).strip()
    t = re.sub(r"\bO?(MUNICIPIO|PREFEITURA)(DE|DO|DA)?\b", lambda m: f"{m.group(1)} {m.group(2) or ''}".strip(), t)
    t = re.sub(r"\bDO OESTE\b", "D OESTE", t)
    return re.sub(r"\bD (?=[AEIO][A-Z]{3})", "D", t)


@functools.lru_cache(maxsize=None)
def _nomes(uf: str) -> tuple[dict[str, int], re.Pattern]:
    nomes = {limpo(nm): int(ibge) for ibge, (nm, u) in json.loads(NOMES.read_text(encoding="utf-8"))["mun"].items() if u == uf}
    # "Valença do Piauí" costuma vir só como "Valença": o nome curto vale quando é de uma cidade só no estado.
    curtos: dict[str, set[int]] = {}
    for nm, ibge in nomes.items():
        if m := re.fullmatch(rf"(.+) (?:{'|'.join(DO_ESTADO)})", nm):
            curtos.setdefault(m.group(1), set()).add(ibge)
    nomes |= {nm: next(iter(ks)) for nm, ks in curtos.items() if len(ks) == 1 and nm not in nomes}
    alt = "|".join(re.escape(n) for n in sorted(nomes, key=len, reverse=True))
    return nomes, re.compile(rf"\b(?:{alt})\b")


def cidades_no_texto(texto: str, uf: str) -> list[int]:
    """Os códigos IBGE das cidades que o texto cita como lugar, sem repetir (pela regra 1 ou, se vazia, pela 2)."""
    nomes, busca = _nomes(uf)
    t = limpo(texto)
    fortes: list[int] = []
    fracas: list[int] = []
    fim_anterior, anterior_forte = -1, False
    lista: list[int] = []            # as cidades logo antes desta, separadas só por vírgula ou "e", que ainda não contam
    for m in busca.finditer(t):
        nome, ibge = m.group(0), nomes[m.group(0)]
        antes, depois = t[:m.start()].rstrip(), t[m.end():]
        em_lista = fim_anterior >= 0 and t[fim_anterior:m.start()].strip() in ("", "E", uf, f"{uf} E")
        if not em_lista:
            lista = []
        if nome == "RIO GRANDE" and depois.startswith((" DO SUL", " DO NORTE")):
            continue
        sigla = re.match(rf" ({SIGLAS})\b", depois)
        if sigla and sigla.group(1) != uf:                 # "Santa Cruz-PE" num texto da PB é outra cidade
            continue
        if nome in COMUNS:
            # "município de Goiás", mas não "Estado de Goiás" nem "Secretaria Municipal de Saúde"
            forte = bool(PERTO.search(antes)) and not re.search(r"\bMUNICIPAL (?:DE|DA)$", antes) or \
                bool(re.search(r"\bPREFEITURA MUNICIPAL (?:DE|DO|DA)$", antes))
        else:
            forte = bool(sigla) or bool(PERTO.search(antes)) or bool(LONGE.search(antes)) or \
                bool(DIRETO.search(antes)) or depois.startswith(" PREFEITURA")
            # "municípios de X, Y e Z": o que vem logo depois de uma cidade já achada também é cidade
            forte = forte or (anterior_forte and em_lista)
        if forte:
            fortes += [*lista, ibge]
            lista = []
        else:
            if nome not in COMUNS and (EM.search(antes) or ENTIDADE.search(antes) or (em_lista and lista and lista[-1] in fracas)):
                fracas.append(ibge)
            if nome not in COMUNS:
                lista.append(ibge)
        fim_anterior, anterior_forte = m.end(), forte
    return list(dict.fromkeys(fortes or fracas))


def cidade_no_texto(texto: str, uf: str) -> int | None:
    """A cidade do texto, quando é uma só."""
    achadas = cidades_no_texto(texto, uf)
    return achadas[0] if len(achadas) == 1 else None


def cidade_da_coluna(nome: str, uf: str, ibge_de) -> int | None:
    """A cidade de uma coluna de localidade preenchida à mão ("MUNICÍPIO DE ALAGOINHA-PI", "Teresina", "TEERESINA PI").
    ibge_de é o casador de nomes do pipeline (rfb.casador), que aceita um nome bem parecido."""
    nomes, _ = _nomes(uf)
    n = limpo(nome)
    n = re.sub(rf"^(?:(?:NO |O )?(?:MUNICIPIOS?|CIDADES?|PREFEITURA(?: MUNICIPAL)?)(?: DE| DO| DA)? )|(?: {uf}| ESTADO)$", "", n).strip()
    n = re.sub(rf"(?: {uf})$", "", n)
    if n in nomes:
        return nomes[n]
    # O começo do nome, quando só uma cidade do estado começa assim ("Lagoa do Barro" → "Lagoa do Barro do Piauí").
    if len(n) >= 6:
        comecam = {ib for nm, ib in nomes.items() if nm.startswith(n + " ")}
        if len(comecam) == 1:
            return next(iter(comecam))
    citadas = cidades_no_texto(f"{nome}", uf)
    if citadas:
        return citadas[0] if len(citadas) == 1 else None
    if len(n.split()) <= 6 and not re.search(r"\b(?:E|ESTADO|VARIOS|DIVERSOS|MUNICIPIOS|TERRITORIOS?|REGIAO)\b", n):
        return ibge_de(n, uf)
    return None
