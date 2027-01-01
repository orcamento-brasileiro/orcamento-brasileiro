"""O contato da ouvidoria de cada prefeitura: a página, o telefone e o e-mail.

    uv run ouvidorias links               # os links de ouvidoria que o PNTP guardou, um conjunto por cidade (~3 min)
    uv run ouvidorias coletar             # visita as páginas; continua de onde parou (--refazer começa de novo)
    uv run ouvidorias coletar --uf AC --limite 20
    uv run ouvidorias juntar              # tira os repetidos e grava pipeline/referencia/ouvidorias.csv

De onde vêm as páginas: o Programa Nacional de Transparência Pública (PNTP, da Atricon) avalia o portal de quase todas as
prefeituras, e o avaliador guarda o link que abriu. Os critérios 14.1 (endereço e telefone da ouvidoria) e 14.2 (canal
eletrônico) levam à ouvidoria; o 2.4, aos contatos da prefeitura; o 1.1, ao site. Detalhes em docs/ouvidorias.md.

O telefone errado manda a pessoa para o lugar errado. Por isso:
- só é da ouvidoria o que a página liga à ouvidoria: está na mesma linha, logo abaixo do nome dela, ou no meio da página
  dela. O resto, se não for de outro setor, é contato geral da prefeitura, em outra coluna;
- o DDD tem de ser do estado, e o site e o e-mail não podem ser de outra cidade, da Câmara nem de outro governo;
- o que se repete em várias cidades é da empresa que fez o site, e sai.

Na visita, o programa diz quem é, obedece ao robots.txt e faz um pedido por vez em cada endereço. Site que recusa, pede
senha ou mostra captcha fica de fora, com o motivo anotado. Nome de ouvidor ou de servidor não é guardado.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import ssl
import threading
import time
import urllib.error
import urllib.request
import urllib.robotparser
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import date
from html.parser import HTMLParser
from io import BytesIO
from multiprocessing import Pool
from urllib.parse import quote, unquote, urljoin, urlparse

from .cidades import RAIZ
from .folha_municipal import mapa
from .folha_municipal.comum import sem_acento
from .fontes import CONTEXTO_TLS, USER_AGENT

SAIDA = RAIZ / "pipeline" / "referencia" / "ouvidorias.csv"
PASTA = RAIZ / "data" / "ouvidorias"   # fora do git
LINKS = PASTA / "links.json"
VISITAS = PASTA / "visitas.jsonl"
CAMPOS = ["ibge", "uf", "cidade", "pagina", "telefone", "email", "telefone_geral", "email_geral", "fonte", "data"]
# O Distrito Federal não tem prefeitura: a ouvidoria é a do governo.
FIXOS = {5300108: {"site": ["https://www.df.gov.br/"], "ouvidoria": ["https://www.ouvidoria.df.gov.br/"]}}
CRITERIOS = {"1.1": "site", "2.4": "contatos", "14.1": "ouvidoria", "14.2": "canal"}

EM_PARALELO = 10
ESPERA = 12          # segundos sem resposta
PRAZO = 25           # segundos para a página inteira
TAMANHO = 1_500_000  # bytes lidos de cada página
INTERVALO = 0.5      # segundos entre dois pedidos ao mesmo endereço

DDDS = {"AC": "68", "AL": "82", "AM": "92 97", "AP": "96", "BA": "71 73 74 75 77", "CE": "85 88", "DF": "61", "ES": "27 28",
        "GO": "61 62 64", "MA": "98 99", "MG": "31 32 33 34 35 37 38", "MS": "67", "MT": "65 66", "PA": "91 93 94", "PB": "83",
        "PE": "81 87", "PI": "86 89", "PR": "41 42 43 44 45 46", "RJ": "21 22 24", "RN": "84", "RO": "69", "RR": "95",
        "RS": "51 53 54 55", "SC": "47 48 49", "SE": "79", "SP": "11 12 13 14 15 16 17 18 19", "TO": "63"}


# ---- A página vira linhas ----
@dataclass
class Linha:
    texto: str
    titulo: bool = False   # h1 a h6, ou o nome da página
    link: bool = False     # a linha inteira é um link (item de menu)
    borda: bool = False    # cabeçalho, menu ou rodapé
    bordas: tuple[int, ...] = ()
    aba: bool = False      # o nome da página, que só aparece na aba do navegador
    menu: bool = False     # vários links lado a lado


_BLOCO = {"p", "div", "li", "ul", "ol", "tr", "table", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "header",
          "footer", "nav", "aside", "main", "form", "dt", "dd", "dl", "address", "title", "fieldset", "legend", "label", "button",
          "option", "select", "blockquote", "figure", "tbody", "thead", "body", "center"}
_VAZIA = {"br", "hr", "img", "input", "meta", "link", "source", "wbr", "area", "base", "col", "embed", "param", "track"}
_MUDA = {"script", "style", "noscript", "template", "svg", "textarea"}
_BORDA = re.compile(r"(?<![a-z])(?:footer|rodap[eé]|header|cabe[cç]alho|topo|topbar|top-bar|navbar|nav|menu|sidebar|offcanvas)(?![a-z])", re.I)


class _Leitor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.linhas: list[Linha] = []
        self.links: list[tuple[str, str]] = []
        self.pilha: list[tuple[str, int]] = []   # (etiqueta, número da borda ou 0)
        self.bordas = 0
        self.partes: list[tuple[str, int]] = []  # (texto, número do link ou 0)
        self.ancoras = 0
        self.muda = self.ancora = 0
        self.href, self.texto_do_link = "", []
        self.molduras: list[str] = []

    def _fechar_linha(self):
        t = re.sub(r"[\s\u200b\xa0]+", " ", "".join(p for p, _ in self.partes)).strip(" |")
        if t:
            etiquetas = {e for e, _ in self.pilha}
            self.linhas.append(Linha(t, bool(etiquetas & {"h1", "h2", "h3", "h4", "h5", "h6", "title", "legend"}),
                                     all(a for p, a in self.partes if p.strip(" |")), bordas=tuple(b for _, b in self.pilha if b), aba="title" in etiquetas,
                                     menu=len({a for p, a in self.partes if a and re.fullmatch(r"[^\d@]*[^\W\d][^\d@]*", p)}) >= 3))
        self.partes = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in _MUDA:
            self.muda += 1
            return
        if tag in _BLOCO:
            self._fechar_linha()
        elif tag in ("td", "th"):
            self.partes.append((" | ", 0))
        elif tag in ("a", "span", "i", "strong", "b"):   # "E-mail<a>fulano@…": sem o espaço, o rótulo gruda no endereço
            self.partes.append((" ", 0))
        if tag == "iframe" and a.get("src"):
            self.molduras.append(a["src"])
        if tag == "a":
            self.ancoras += 1
            self.ancora, self.href, self.texto_do_link = self.ancoras, (a.get("href") or "").strip(), []
        if tag == "img" and a.get("alt"):
            self.texto_do_link.append(a["alt"])
        if tag not in _VAZIA:
            dica = f"{a.get('class') or ''} {a.get('id') or ''} {a.get('role') or ''}".replace("_", "-")
            borda = tag in ("footer", "header", "nav") or (tag not in ("body", "html", "main") and bool(_BORDA.search(dica)))
            self.bordas += borda
            self.pilha.append((tag, self.bordas if borda else 0))

    def handle_endtag(self, tag):
        if tag in _MUDA:
            self.muda = max(0, self.muda - 1)
            return
        if tag == "a" and self.ancora:
            texto = re.sub(r"\s+", " ", " ".join(self.texto_do_link)).strip()
            self.links.append((texto, self.href))
            # O contato que só está no endereço do link, como o de um ícone. Se o texto traz outro, vale o que a pessoa lê.
            if (m := re.match(r"(?i)(mailto|tel):\s*([^?]+)", self.href)) and not re.search(r"@" if m[1].lower() == "mailto" else r"\d{4}", texto):
                self.partes.append((f" {unquote(m[2])} ", 0))
            self.ancora = 0
        if tag in _BLOCO:
            self._fechar_linha()
        for i in range(len(self.pilha) - 1, -1, -1):
            if self.pilha[i][0] == tag:
                del self.pilha[i:]
                break

    def handle_data(self, data):
        if self.muda:
            return
        self.partes.append((data, self.ancora))
        if self.ancora:
            self.texto_do_link.append(data)


@dataclass
class Pagina:
    linhas: list[Linha]
    links: list[tuple[str, str]] = field(default_factory=list)
    molduras: list[str] = field(default_factory=list)

    @property
    def texto(self) -> str:
        return "\n".join(x.texto for x in self.linhas)


def ler_html(html: str) -> Pagina:
    p = _Leitor()
    p.feed(html)
    p.close()
    p._fechar_linha()
    # Uma "borda" com mais da metade do texto é a página, com uma classe de nome enganoso ou uma etiqueta que não fechou.
    tamanho: Counter = Counter()
    for x in p.linhas:
        if not x.link:
            tamanho.update({b: len(x.texto) for b in (0, *x.bordas)})
    for x in p.linhas:
        x.borda = any(tamanho[b] <= tamanho[0] / 2 for b in x.bordas)
    return Pagina(p.linhas, p.links, p.molduras)


# ---- De quem é o contato ----
OUVIDORIA, GERAL, OUTRO = "ouvidoria", "geral", "outro"
# A ouvidoria de outro lugar: da Saúde, da Câmara, do Estado, do Tribunal de Contas.
_OUVIDORIA_DE_OUTRO = (r"ouvidorias?\s*(?:[-–:/|]\s*)?(?:geral\s+)?(?:(?:municipal\s+)?d[aeo]s?\s+|municipal\s+d[aeo]\s+|em\s+|n[oa]\s+)?"
                       r"(?:secretaria (?:municipal )?d[ea] (?:sa[uú]de|educa|assist)|transporte|tr[aâ]nsito|assist[eê]ncia|social\b|conselhos|sus\b|sa[uú]de|c[aâ]mara|legislativ|poder legislativo|estado\b|estadual|uni[aã]o\b|federal|minist[eé]rio|governo do estado|tribunal|tce|tcm|"
                       r"mulher|guarda|pol[ií]cia|educa[cç][aã]o|hospital|defensoria|nacional|servidor|trabalh|eleitoral|justi[cç]a|cgu|inss|anatel|aneel)")
_SETORES = re.compile(
    rf"(?P<outra>{_OUVIDORIA_DE_OUTRO})"
    r"|(?P<ouvidoria>(?<![@./\w-])ouvidorias?\b(?!@|\.\w|/\w+/))"
    r"|(?P<outro>\b(?:secret[aá]ri[ao]s?|sec\.|departamentos?|depto|diretoria|coordenadoria|coordena[cç][aã]o|superintend[eê]ncia|setor(?:es)?|divis[aã]o|se[cç][aã]o de|"
    r"c[aâ]mara (?:municipal|de vereadores)|vereador\w*|e-?\s?sic|sic|servi[cç]os? de informa[cç][aã]o|acesso [aà] informa[cç][aã]o|procon|conselhos?|"
    r"cras|creas|caps|cadastro [uú]nico|bolsa fam[ií]lia|hospital|ubs|upa|esf|postos? de sa[uú]de|unidades?|pronto[- ]socorro|policl[ií]nica|farm[aá]cia|vigil[aâ]ncia|escolas?|emei|creches?|defesa civil|"
    r"guarda (?:civil|municipal)|samu|bombeiros?|pol[ií]cia|delegacia|instituto|previd[eê]ncia|saae|samae|semae|dae|[aá]gua e esgoto|procuradoria|controladoria|controle interno|controlador\w*|"
    r"tribut\w*|arrecada[cç][aã]o|finan[cç]as|fazenda|licita[cç]\w*|compras|recursos humanos|rh|nota fiscal|nfs-?e|iptu|iss|empreendedor|sine|junta militar|biblioteca|museu|"
    r"encarregad[oa]|dpo|lgpd|prote[cç][aã]o de dados|suporte|desenvolvid[oa] por|tribunal|minist[eé]rio p[uú]blico|defensoria|f[oó]rum|cart[oó]rio|ilumina[cç][aã]o|"
    r"transporte|tr[aâ]nsito|cemit[eé]rio|rodovi[aá]ria|conselheiro|vice-?prefeit[oa]|assessor\w*|disque|correios|funda[cç][aã]o|autarquia|subprefeitura|regional|distrito de|"
    r"plant[aã]o|turismo|cultura|esportes?|obras|agricultura|meio ambiente|assist[eê]ncia social|sa[uú]de|educa[cç][aã]o|imprensa|comunica[cç][aã]o|protocolo|almoxarifado|garagem|frotas?|ditran|detran)\b)"
    r"|(?P<geral>\b(?:prefeitura|pabx|telefone geral|central de atendimento|fale conosco|(?<!em )contatos?|gabinete|sac|servi[cç]o de atendimento|sede|pa[cç]o municipal|centro administrativo)\b)", re.I)
# Num texto corrido, "saúde" e "obras" são assunto, não quem atende: só vale o nome do órgão.
_ORGAO = re.compile(r"secret|sec\.|depart|depto|diret|coorden|superint|c[aâ]mara|sic\b|informa|procon|conselho|hospital|instituto|procurad|controlad|tribunal|minist|encarreg|suporte|desenvolv|defensor", re.I)

_TEL = re.compile(r"(?<![\d/.,-])(?:\(?\+?\s?55\)?[\s.-]*(?=\(?\s?0?[1-9]\d))?(?:(?P<par>\()?\s?0?(?P<ddd>[1-9]\d)\s?(?:\)|(?(par)(?!)))?[\s.\-–/]*)?"
                  r"(?P<a>9[\s.]?\d{4}|[2-5]\d{3})(?P<sep>[\s.\-–]{0,3})(?P<b>\d{4})(?![\d/]|[-.]\d)"
                  r"(?:[\s,(|–-]*(?:ramal|r\.)\s*:?\s*(?P<ramal>\d{2,5}))?", re.I)
_0800 = re.compile(r"(?<!\d)0800[\s.-]*(\d{3})[\s.-]*(\d{3,4})(?!\d)")
_CURTO = re.compile(r"(?<![\d.,/-])(?P<n>156|162|160)(?![\d.,/-]*\d|\s*(?:reais|%|[a-z]))", re.I)
_ROTULO_TEL = re.compile(r"(?<![^\W\d_])(?:tel(?:efones?)?|fones?|ligue|liga[rç]\w*|disque|contatos?|whats\w*|zap|celular|n[uú]mero|ramal|ouvidoria)\W*(?:\w+\W+){0,3}$", re.I)
_NAO_TEL = re.compile(r"(?:cnpj|cep|fax|cpf|protocolo n|processo|lei|decreto|portaria|inscri[cç][aã]o)\W*(?:n[ºo°.]*\W*)?$", re.I)
_EMAIL = re.compile(r"(?<![\w.+-])([a-z0-9][\w.+-]*)@((?:[a-z0-9-]+\.)+[a-z]{2,})(?![\w@-])", re.I)
_PESSOA_ANTES = re.compile(r"\bouvidora?\b|\brespons[aá]ve(?:l|is)\b|\btitular\b|\bservidora?\b|\bnome\b|\bcoordenadora?\b|\bsecret[aá]ri[oa]\b|\bchefe\b|\bprefeit[oa]\b", re.I)


@dataclass
class Contato:
    tipo: str          # telefone ou email
    valor: str
    setor: str | None  # ouvidoria, geral, outro ou None (a página não diz)
    perto: bool        # na mesma linha ou logo abaixo do nome do setor
    borda: bool
    ramal: str = ""
    trecho: str = ""
    linha: int = 0
    longe: int = 0     # linhas desde o nome do setor
    corrido: bool = False
    proprio: bool = False   # o nome do setor está na própria linha
    so_mensagem: bool = False  # o celular é o do WhatsApp
    explicito: bool = False  # "Ouvidoria: 3333-4444"
    pessoal: bool = False   # celular ao lado do nome de alguém

    @property
    def celular(self) -> bool:
        return self.tipo == "telefone" and bool(re.match(r"\(\d\d\) 9", self.valor))


def telefones_da_linha(t: str, uf: str, ddd_da_pagina: str | None = None) -> list[tuple[int, str, str]]:
    """(posição, telefone, ramal) de cada telefone da linha. O DDD que falta vem da página ou do estado que só tem um."""
    validos = DDDS[uf].split()
    sai = [(m.start(), f"0800 {m[1]} {m[2]}", "") for m in _0800.finditer(t)]
    for m in _TEL.finditer(t):
        antes = t[max(0, m.start() - 40):m.start()]
        if _NAO_TEL.search(antes) or re.search(r"0800[\s.\d-]*$", antes):
            continue
        ddd = m["ddd"]
        if not ddd:
            if not m["sep"].strip() and not _ROTULO_TEL.search(antes) or not re.search(r"[\s:(|/]$|^$", antes):
                continue
            if not (_ROTULO_TEL.search(antes) or sai) or re.fullmatch(r"(?:19|20)\d\d", m["a"]):
                continue
            ddd = ddd_da_pagina or (validos[0] if len(validos) == 1 else None)
        if ddd not in validos:
            continue
        a = re.sub(r"\D", "", m["a"])
        if len(set(a + m["b"])) <= 2 or m["b"] == "0000" and a[-4:] == "0000":   # (11) 3333-3333, o número de enfeite do modelo
            continue
        sai.append((m.start(), f"({ddd}) {a}-{m['b']}", m["ramal"] or ""))
    return sorted(sai)


def _ddd_da_pagina(texto: str, uf: str) -> str | None:
    c = Counter(v[1:3] for t in texto.split("\n") for _, v, _ in telefones_da_linha(t, uf) if v[0] == "(")
    return c.most_common(1)[0][0] if c and len(c) == 1 else None


def _setores(linha: Linha) -> list[tuple[int, int, str]]:
    corrido = len(linha.texto) > 160
    sai = []
    for m in _SETORES.finditer(linha.texto):
        tipo = OUTRO if m["outra"] or m["outro"] else OUVIDORIA if m["ouvidoria"] else GERAL
        if m["outro"] and corrido and not _ORGAO.match(m["outro"]):
            continue
        sai.append((m.start(), m.end(), tipo))
    return sai


def _sem_nome(t: str) -> str:
    """O trecho guardado para conferência, sem o nome que vem depois de "Ouvidor:" ou "Responsável:"."""
    return re.sub(r"(?i)(\b(?:ouvidora?(?!i)|respons[aá]ve(?:l|is)|titular|servidora?|nome|coordenadora?|secret[aá]ri[oa]|chefe|prefeit[oa])(?!ria|ura|\w* (?:municipal|geral) d[aeo]\b)).{0,70}", r"\1 […]", t)


def contatos(pagina: Pagina, uf: str) -> list[Contato]:
    """Cada telefone e e-mail da página, com o setor de quem é."""
    ddd = _ddd_da_pagina(pagina.texto, uf)
    sai: list[Contato] = []
    setor, desde, borda, pessoa = None, 0, False, -9
    for i, ln in enumerate(pagina.linhas):
        if ln.borda != borda:   # entrou no rodapé ou saiu do menu: começa outro assunto
            setor, borda = None, ln.borda
        t = ln.texto
        achados = [("telefone", p, v, r) for p, v, r in telefones_da_linha(t, uf, ddd)]
        achados += [("email", m.start(), f"{m[1]}@{m[2]}".lower().strip("."), "") for m in _EMAIL.finditer(t)]
        nomes = [] if ln.menu or ln.aba or re.search(r"vinculad|subordinad", t, re.I) else _setores(ln)
        if any(s == OUVIDORIA for *_, s in nomes):
            achados += [("telefone", m.start(), m["n"], "") for m in _CURTO.finditer(t) if _ROTULO_TEL.search(t[max(0, m.start() - 30):m.start()])]
        elif setor == OUVIDORIA and i - desde <= 4:
            achados += [("telefone", m.start(), m["n"], "") for m in _CURTO.finditer(t)
                        if re.search(r"(?:tel(?:efone)?|fone|ligue|disque)\W*$", t[max(0, m.start() - 20):m.start()], re.I)]
        if _PESSOA_ANTES.search(t) and len(t) < 160:
            pessoa = i
        for tipo, pos, valor, ramal in sorted(achados, key=lambda x: x[1]):
            antes = [n for n in nomes if n[0] < pos]
            depois = [n for n in nomes if n[0] > pos]
            if antes:
                dono, perto = antes[-1][2], True
                rotulo = t[antes[-1][0]:antes[-1][1]]
                if dono == GERAL and re.match(r"gabinete", rotulo, re.I) and not ln.borda:
                    dono = OUTRO
                # Dentro da ouvidoria, "Contatos: 3333-4444" ainda é dela.
                if dono == GERAL and setor == OUVIDORIA and re.match(r"contato|fale", rotulo, re.I):
                    dono = OUVIDORIA
                # "Ouvidoria - Secretaria de Governo: 3333-4444": o nome da linha é o primeiro
                if dono != OUVIDORIA and len(achados) <= 2 and antes[0][2] == OUVIDORIA and len(t) < 160 and not any(s == OUTRO and "sic" in t[a:b].lower() for a, b, s in antes):
                    dono = OUVIDORIA
            elif depois and len([a for a in achados if a[0] == tipo]) == 1 and depois[0][0] - pos < 40 and not (setor == OUVIDORIA and depois[0][2] == GERAL):
                dono, perto = depois[0][2], True
            else:
                dono, perto = setor, i - desde <= 4
            trecho = " / ".join(x.texto for x in pagina.linhas[max(desde if dono == setor and not antes else i, i - 3):i + 1])
            c = Contato(tipo, valor, dono, perto, ln.borda, ramal, _sem_nome(trecho)[-260:], i, 0 if antes else i - desde, len(t) > 200)
            # O celular de quem atende: "Ouvidora: Fulana (11) 9…", sem a palavra telefone no meio. Fora da ouvidoria, basta haver alguém citado.
            entre = re.split(_PESSOA_ANTES, t[:pos])[-1] if _PESSOA_ANTES.search(t[:pos]) else ""
            c.proprio = bool(antes)
            c.so_mensagem = c.celular and bool(re.search(r"whats|zap", t, re.I) or i and re.fullmatch(r"(?i)\W*whats\s?app\W*", pagina.linhas[i - 1].texto))
            c.explicito = dono == OUVIDORIA and any(s == OUVIDORIA for *_, s in nomes)
            if c.celular and (dono != OUVIDORIA and i - pessoa <= 2 or entre and not re.search(r"tel|fone|contato|whats|zap", entre, re.I)):
                c.pessoal = True
            sai.append(c)
        # Quem manda nas próximas linhas: o nome curto ou o título. O item de menu não apresenta ninguém.
        if nomes and not ln.link and (ln.titulo or len(t) <= 110):
            tipos = [s for *_, s in nomes]
            novo = OUVIDORIA if OUVIDORIA in tipos else OUTRO if OUTRO in tipos else GERAL
            # Dentro da ouvidoria, "Contato" e "Fale conosco" continuam sendo dela; no rodapé, são da prefeitura.
            if novo == GERAL and re.search(r"gabinete", t, re.I) and not ln.borda:
                novo = OUTRO
            if not (setor == OUVIDORIA and novo == GERAL and not ln.borda and not re.search(r"prefeitura|\bsac\b", t, re.I)):
                # "Ouvidoria: 3333-4444" numa linha só já deu o contato: o que vem embaixo é de outro assunto.
                completo = novo == OUVIDORIA and (setor != OUVIDORIA or re.match(r"ouvidoria\W", t, re.I)) and not ln.titulo and any(a[0] == "telefone" for a in achados)
                setor, desde = None if completo else novo, i
        elif ln.titulo and not re.search(r"contato|telefone|e-?mail|atendimento|endere[cç]o|hor[aá]rio|canais|whats|presencial|fale|localiza", t, re.I):
            setor = None if setor != OUVIDORIA or i - desde > 12 else setor
    # O número que está junto do e-mail da Câmara é da Câmara, mesmo que apareça de novo em outro ponto da página.
    da_camara = {x for i, ln in enumerate(pagina.linhas) if re.search(r"@[\w.-]+\.leg\.br", ln.texto)
                 for vizinha in pagina.linhas[max(0, i - 1):i + 2] for _, x, _ in telefones_da_linha(vizinha.texto, uf, ddd)}
    return [c for c in sai if c.valor not in da_camara]


# ---- O que se aceita ----
_LIVRES = re.compile(r"^(?:gmail|hotmail|outlook|yahoo|live|bol|uol|terra|ig|icloud|msn|globo|r7|zipmail)\.")
_GENERICO = re.compile(r"ouvi|sic\b|contato|prefeit|gabinete|^gab|admin|atendimento|^pm|pref|faleconosco|fale|governo|geral|comunica|imprensa|protocolo|municip|secretaria|control|recep|site|portal|cidad|^adm|info", re.I)
_OUTRO_EMAIL = re.compile(r"saude|sus\b|assist|transporte|semus|semsa|sesau|sesa|\bsms|fms\b|semed|seduc|guarda|gcm|saae|camara|educa|licita|compras|tribut|fazenda|nfe|nota|iss|rh\b|suporte|support|webmaster|dpo|lgpd|encarregad|social|cras|procon|contab|obras|juridic|procurad|tesour|financ|empenho|"
                          r"turismo|cultura|esporte|agric|ambiente|conselho|previd|exemplo|example|seuemail|teste|noreply|naoresponda|nao-responda|cpl|pregao|convenio|sine|transit|iptu|tecnologia|\bti\b|informatica", re.I)


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", sem_acento(s).lower())


def host(url: str) -> str:
    return urlparse(url).netloc.lower().rsplit("@", 1)[-1].split(":")[0]


class Cidades:
    """Para saber se um endereço é da cidade ou de outra."""

    def __init__(self, municipios: list[tuple[int, str, str]]):
        self.por_uf: dict[str, dict[str, int]] = defaultdict(dict)
        for ibge, nome, uf in municipios:
            self.por_uf[uf.lower()][_slug(nome)] = ibge

    def dominio_e_de(self, dominio: str, nome: str, uf: str) -> bool | None:
        """True se o endereço é da cidade; False se é de outra cidade, da Câmara ou de outro governo; None se não dá para saber."""
        d, uf = dominio.lower(), uf.lower()
        if re.search(r"\.(?:leg|jus|mp|def|tc|mil)\.br$", d) or "camara" in d:
            return False
        if not d.endswith(".gov.br") and d != "gov.br":
            # "prefeituradetal.com.br": só outra cidade com nome comprido derruba
            return True if len(_slug(nome)) >= 5 and _slug(nome) in _slug(d) else None
        if uf == "df":
            return d.endswith(".df.gov.br")
        partes = d.split(".")[:-2]
        if not partes or partes[-1] not in self.por_uf:   # cgu.gov.br, saude.gov.br
            return None if partes and _slug(nome) in _slug(d) else False
        if partes[-1] != uf or len(partes) < 2:
            return False
        rotulo, meu = _slug(partes[-2]), _slug(nome)
        if rotulo == meu or meu in rotulo:
            return True
        if rotulo in self.por_uf[uf] or re.fullmatch(r"tce|tcm\w*|mp|al|saude|educacao|sefaz|seguranca|detran|ouvidoria|cge|controladoria|transparencia|www", rotulo):
            return False
        return None   # uma sigla ou um apelido da cidade


def _email_de_gente(local: str, nome: str, livre: bool = False) -> bool:
    """O endereço parece o de uma pessoa: não tem palavra de repartição nem o nome da cidade. No e-mail gratuito, também o do SIC."""
    limpo = _slug(local)
    if livre:
        # "fulanocidade@gmail.com": tirado o nome da cidade, sobra o de alguém.
        resto = re.sub(r"\d+", "", limpo.replace(_slug(nome), ""))
        if resto in ("sic", "esic", "lai"):
            return True
        if len(resto) >= 5 and _slug(nome) in limpo and not _GENERICO.search(local) and not re.search(r"gov|adm|gab|^sec|secom|ascom|decom|semad|seplan|assessoria|gestao", local):
            return True
    return not (_GENERICO.search(local) or any(len(p) >= 4 and _slug(p) in limpo for p in re.split(r"[\s'-]+", nome)))


def _descolar(email: str) -> str:
    """Tira o rótulo ou o telefone que a página colou no endereço: "E-mailcontato@…", "3143-0000gabinete@…"."""
    return re.sub(r"^(?:e-mail|[\d-]*\d{4}-\d{4})(?=[a-z])", "", email, flags=re.I)


def _email_errado(email: str) -> bool:
    """O endereço cortado ("prefeitura@cidade.rn") e o do SIC, que atende pedido de informação, não reclamação."""
    return not re.search(r"\.(?:br|com|net|org)$", email) or bool(re.match(r"e?-?sic\b|e?sic[@._-]|lai[@._-]|semel|departamentopessoal", email))


def _email_serve(email: str, nome: str, uf: str, cidades: Cidades, dominio_do_site: str) -> bool:
    local, dominio = email.split("@")
    if _email_errado(email) or _OUTRO_EMAIL.search(local) or _email_de_gente(local, nome, bool(_LIVRES.match(dominio))) or re.search(r"\.(?:png|jpe?g|gif|webp|svg|css|js)$", dominio):
        return False
    de_quem = cidades.dominio_e_de(dominio, nome, uf)
    if de_quem is None and dominio_do_site and dominio_do_site.removeprefix("www.").endswith(dominio):
        return True
    if _LIVRES.match(dominio):
        return True
    # Domínio que não dá para ligar à cidade: a empresa do site, o erro de digitação. Só o .gov.br do próprio estado passa.
    return bool(de_quem) or (de_quem is None and dominio.endswith(f".{uf.lower()}.gov.br"))


@dataclass
class Achado:
    telefone: str = ""
    email: str = ""
    telefone_geral: str = ""
    email_geral: str = ""
    trechos: dict = field(default_factory=dict)


def _de_outra(url: str) -> bool:
    """O endereço é o da ouvidoria da Saúde, do transporte…: /secretaria-saude/ouvidoria-saude/"""
    return bool(re.search(_OUVIDORIA_DE_OUTRO, re.sub(r"[-_+/=.]+", " ", unquote(url)), re.I)) or bool(re.search(r"[/-](?:saude|sus|camara)/ouvidoria", url, re.I))


def e_da_ouvidoria(pagina: Pagina, url: str) -> bool:
    """A página é a da ouvidoria: diz no título, num subtítulo de dentro ou no endereço (e no texto)."""
    titulos = [x.texto for x in pagina.linhas if x.titulo and not x.borda and len(x.texto) < 160]
    sobre = [t for t in titulos if re.search(r"\bouvidoria", t, re.I) and not re.search(_OUVIDORIA_DE_OUTRO, t, re.I)]
    if _de_outra(url):
        return False
    return bool(sobre) or ("ouvidoria" in unquote(urlparse(url).path + urlparse(url).fragment).lower() and bool(re.search(r"\bouvidoria", pagina.texto, re.I)))


def escolher(pagina: Pagina, url: str, nome: str, uf: str, cidades: Cidades, site: str = "", da_capa: set[str] = frozenset(), capa: bool = False) -> Achado:
    """O que a página dá: o contato da ouvidoria e o geral. `da_capa` são os contatos da página inicial, que se repetem em todas."""
    sobre, a = not capa and e_da_ouvidoria(pagina, url), Achado()
    achados = contatos(pagina, uf)
    da_ouvidoria: dict[str, list[tuple[int, Contato]]] = {"telefone": [], "email": []}
    geral: dict[str, list[tuple[int, Contato]]] = {"telefone": [], "email": []}
    # Se a página separa o rodapé, o que está no meio dela não veio da capa.
    fim = pagina.linhas[len(pagina.linhas) * 7 // 10:]
    separa = any(x.borda for x in fim)
    do_lado = [c.linha for c in achados if c.tipo == "email" and re.match(r"ouvidoria", c.valor) and not _OUTRO_EMAIL.search(c.valor.split("@")[0]) and not c.borda]
    for n, c in enumerate(achados):
        n += 250 * c.borda
        if c.tipo == "email":
            if not _email_serve(c.valor, nome, uf, cidades, host(site or url)):
                continue
            se_chama = bool(re.search(r"ouvidor|^ouvi", c.valor.split("@")[0]))
            if se_chama:
                da_ouvidoria["email"].append((n, c))
                continue
            if re.match(r"(?:prefeitura|pm|contato|comunica|adm|portal)|[^@]*gabinete", c.valor) and c.setor == OUVIDORIA:
                c.setor = GERAL
        no_meio = sobre and not c.borda and (separa or c.valor not in da_capa)
        # Na página da ouvidoria, o telefone ao lado do e-mail dela.
        ao_lado = min((abs(x - c.linha) for x in do_lado), default=99)
        if c.tipo == "telefone" and no_meio and not c.proprio and ao_lado <= (2 if c.setor in (None, GERAL) else 1):
            c.setor, c.longe, c.pessoal = OUVIDORIA, 0, False
        if c.pessoal:
            continue
        if c.setor == OUVIDORIA and (c.perto or no_meio and c.longe <= 30):
            da_ouvidoria[c.tipo].append((n + (1000 if c.celular else 0) + (0 if c.perto else 500) - 3000 * c.explicito + 3500 * c.so_mensagem, c))
        elif c.setor in (None, GERAL) and len(c.valor) > 3 and not c.corrido and (c.borda or capa or c.setor == GERAL or c.valor in da_capa):
            geral[c.tipo].append((n + (1000 if c.celular else 0) + (0 if c.setor == GERAL else 300) + (0 if c.valor in da_capa or capa else 200), c))
    for tipo in ("telefone", "email"):
        if da_ouvidoria[tipo]:
            # O e-mail que se chama ouvidoria ganha do que só está perto.
            melhor = min(da_ouvidoria[tipo], key=lambda x: (tipo == "email" and not re.search(r"ouvi", x[1].valor), x[0]))[1]
            setattr(a, tipo, melhor.valor + (f" ramal {melhor.ramal}" if melhor.ramal else ""))
            a.trechos[tipo] = melhor.trecho
        sobra = [x for x in geral[tipo] if x[1].valor != getattr(a, tipo).split(" ramal")[0]]
        if sobra:
            melhor = min(sobra, key=lambda x: x[0])[1]
            setattr(a, tipo + "_geral", melhor.valor)
            a.trechos[tipo + "_geral"] = melhor.trecho
    return a


def fala_da_cidade(pagina: Pagina, url: str, nome: str, uf: str, cidades: Cidades) -> bool:
    """A página é desta prefeitura: o endereço é dela, ou o texto traz o nome dela. O avaliador às vezes cola o link de outra."""
    de_quem = cidades.dominio_e_de(host(url), nome, uf)
    if de_quem is not None and (de_quem or host(url).endswith(".br") and re.search(r"\.(gov|leg|jus|mp)\.br$", host(url))):
        return de_quem
    if len(_slug(nome)) >= 5 and _slug(nome) in _slug(unquote(url)):
        return True
    texto = sem_acento(pagina.texto).lower()
    return bool(re.search(rf"\b{re.escape(sem_acento(nome).lower())}\b", texto)) and not re.search(r"^[^\n]{0,80}camara municipal", texto)


# ---- As visitas ----
class Recusada(Exception):
    """O site não deixou ler: o motivo vai para o registro."""


_CAPTCHA = re.compile(r"just a moment|cf-chl|challenge-platform/h/|attention required|verifying you are human|ddos protection|incapsula|request unsuccessful|sucuri website firewall|aguarde.{0,40}verific", re.I)
# O certificado de muita prefeitura está vencido ou incompleto. A página é pública e nada é enviado: lê-se assim mesmo.
_SEM_CONFERIR = ssl.create_default_context()
_SEM_CONFERIR.check_hostname, _SEM_CONFERIR.verify_mode = False, ssl.CERT_NONE


class Visitante:
    """Um pedido por vez em cada endereço, com o robots.txt lido uma vez."""

    def __init__(self):
        self._trava = threading.Lock()
        self._portas: dict[str, threading.Lock] = {}
        self._ultimo: dict[str, float] = {}
        self._regras: dict[str, urllib.robotparser.RobotFileParser | str] = {}

    def _porta(self, h: str) -> threading.Lock:
        with self._trava:
            return self._portas.setdefault(h, threading.Lock())

    def _pedir(self, url: str, contexto=CONTEXTO_TLS) -> tuple[bytes, str, str]:
        h = host(url)
        time.sleep(max(0.0, INTERVALO - (time.monotonic() - self._ultimo.get(h, -9))))
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,*/*;q=0.5", "Accept-Language": "pt-BR"})
        fim = time.monotonic() + PRAZO
        try:
            with urllib.request.urlopen(req, timeout=ESPERA, context=contexto) as r:
                corpo = b""
                while len(corpo) < TAMANHO and (bloco := r.read(65536)):
                    corpo += bloco
                    if time.monotonic() > fim:
                        break
                return corpo, r.headers.get("Content-Type") or "", r.url
        except urllib.error.URLError as e:
            if contexto is CONTEXTO_TLS and isinstance(e.reason, ssl.SSLError):
                return self._pedir(url, _SEM_CONFERIR)
            raise
        finally:
            self._ultimo[h] = time.monotonic()

    def _pode(self, url: str) -> bool:
        p = urlparse(url)
        base = f"{p.scheme}://{p.netloc}"
        if base not in self._regras:
            regras = urllib.robotparser.RobotFileParser()
            try:
                corpo, tipo, _ = self._pedir(base + "/robots.txt")
                regras.parse(corpo.decode("utf-8", "replace").splitlines() if "html" not in tipo else [])
            except urllib.error.HTTPError:
                regras.parse([])
            except Exception as e:
                self._regras[base] = _motivo(e)
            self._regras.setdefault(base, regras)
        r = self._regras[base]
        if isinstance(r, str):
            raise Recusada(r)
        return r.can_fetch(USER_AGENT, url)

    def abrir(self, url: str) -> tuple[Pagina, str]:
        """(página, endereço final). Levanta Recusada com o motivo."""
        url = quote(url.split("#")[0], safe=":/?&=%;,+@()!~*'[]")
        with self._porta(host(url)):
            try:
                if not self._pode(url):
                    raise Recusada("robots.txt")
                corpo, tipo, final = self._pedir(url)
            except Recusada:
                raise
            except Exception as e:
                raise Recusada(_motivo(e)) from None
        if not re.search(r"html|text/plain|^$", tipo):
            raise Recusada(f"não é página: {tipo[:30]}")
        m = re.search(rb"charset=[\"']?([\w-]+)", tipo.encode() + b" " + corpo[:3000])
        html = _texto(corpo, m[1].decode() if m else None)
        if _CAPTCHA.search(html[:20000]):
            raise Recusada("captcha")
        return ler_html(html), final


def _texto(corpo: bytes, codificacao: str | None) -> str:
    for c in ("utf-8", codificacao or "latin-1"):
        try:
            return corpo.decode(c)
        except (UnicodeDecodeError, LookupError):
            continue
    return corpo.decode("utf-8" if corpo.count(b"\xc3") > corpo.count(b"\xe3") else "latin-1", "replace")


def _motivo(e: Exception) -> str:
    if isinstance(e, urllib.error.HTTPError):
        return f"recusou ({e.code})" if e.code in (401, 403, 405, 406, 429, 503) else f"erro {e.code}"
    texto = str(getattr(e, "reason", e))
    if re.search(r"nodename|not known|getaddrinfo|Name or service|No address", texto, re.I):
        return "endereço não existe"
    return "não respondeu" if isinstance(e, TimeoutError) or re.search(r"timed out|refused|reset|unreachable|closed", texto, re.I) else f"falhou ({type(e).__name__})"


def chave(url: str) -> str:
    """O mesmo endereço escrito de outro jeito dá a mesma chave."""
    return re.sub(r"^https?://(?:www\.)?", "", url.split("#")[0].rstrip("/"), flags=re.I)


def limpar(url: str) -> str:
    """Sem os códigos de rastreamento e sem o destaque de texto do navegador."""
    url = re.sub(r"(?<=[?&])(?:_gl|_ga\w*|utm_\w+|fbclid|gclid)=[^&#]*&?", "", url.split("#:~:")[0])
    return re.sub(r"[?&]+(?=#|$)", "", url)


_NAO_ABRIR = re.compile(r"falabr\.cgu|informabr\.cgu|drive\.google|docs\.google|dropbox|onedrive|sharepoint|1drv\.ms|imgur|prnt\.sc|youtu|facebook|instagram|whatsapp|wa\.me|t\.me|tce\.|tcm\.|atricon|"
                        r"\.(?:pdf|jpe?g|png|docx?|xlsx?|zip|rar)(?:\?|$)", re.I)


def endereco(link: str) -> str | None:
    link = link.strip().strip("<>\"'.,;")
    if not re.match(r"https?://", link, re.I):
        link = "http://" + link
    try:
        h = host(link)
    except ValueError:
        return None
    return link if re.fullmatch(r"[\w-]+(?:\.[\w-]+)+", h) else None


def links_de_ouvidoria(pagina: Pagina, base: str) -> list[str]:
    """Os links da página que levam à ouvidoria, os de texto mais direto primeiro."""
    sai = []
    for texto, href in pagina.links:
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        alvo = f"{texto} {unquote(href)}"
        if not re.search(r"ouvidoria", alvo, re.I) or re.search(_OUVIDORIA_DE_OUTRO, texto, re.I) or re.search(r"carta|relat[oó]rio|pesquisa|lei|decreto|noticia", alvo, re.I):
            continue
        try:
            u = urljoin(base, href)
        except ValueError:
            continue
        if endereco(u) and u not in sai and not _de_outra(u):
            sai.append(u) if not re.fullmatch(r"(?i)\W*ouvidoria(?: municipal| geral)?\W*", texto) else sai.insert(0, u)
    return sai


def visitar(cidade: dict, v: Visitante, cidades: Cidades) -> dict:
    """Uma cidade: a página inicial, a da ouvidoria e, se faltar o contato geral, a de contatos."""
    nome, uf = cidade["cidade"], cidade["uf"]
    r = {"ibge": cidade["ibge"], "uf": uf, "cidade": nome, "pagina": "", "pagina_conferida": False, "telefone": "", "email": "", "telefone_geral": "", "email_geral": "",
         "fonte": "", "fonte_geral": "", "data": date.today().isoformat(), "trechos": {}, "recusas": {}, "visitas": 0}
    dos_criterios = {k: [limpar(u) for x in cidade["links"].get(k, []) if (u := endereco(x))] for k in CRITERIOS.values()}
    site = next((u for u in dos_criterios["site"] if not _NAO_ABRIR.search(u)), None)
    site = site or f"https://www.{_slug(nome)}.{uf.lower()}.gov.br/"   # o endereço de praxe; só vale se a página for dela
    site = f"{urlparse(site).scheme}://{urlparse(site).netloc}/" if cidades.dominio_e_de(host(site), nome, uf) else site
    lidas: dict[str, tuple[Pagina, str]] = {}
    da_capa: set[str] = set()

    def abrir(url: str) -> tuple[Pagina, str] | None:
        ch = chave(url)
        if ch in lidas:
            return lidas[ch]
        if ch in r["recusas"] or r["visitas"] >= 5 or _NAO_ABRIR.search(url):
            return None
        r["visitas"] += 1
        try:
            p, final = v.abrir(url)
            if len(p.texto) < 300 and not re.search(r"ouvidoria.{0,40}@|\d{4}-\d{4}", p.texto, re.I) and (host(final) == host(url) or _slug(nome) in _slug(final)):
                if not p.molduras:
                    raise Recusada("montada no navegador")
            if not fala_da_cidade(p, final, nome, uf, cidades):
                raise Recusada("página de outro órgão ou sem o nome da cidade")
        except Recusada as e:
            r["recusas"][ch] = str(e)
            return None
        lidas[ch] = (p, final)
        return p, final

    def aproveitar(a: Achado, url: str, geral: bool = True):
        for k in ("telefone", "email"):
            if not r[k] and getattr(a, k):
                r[k], r["fonte"] = getattr(a, k), r["fonte"] or url
                r["trechos"][k] = a.trechos[k]
            g = k + "_geral"
            if geral and not r[g] and getattr(a, g):
                r[g], r["fonte_geral"] = getattr(a, g), r["fonte_geral"] or url
                r["trechos"][g] = a.trechos[g]

    capa = abrir(site)
    do_site: list[str] = []
    if capa:
        do_site = links_de_ouvidoria(*capa)
        da_capa = {c.valor for c in contatos(capa[0], uf)}
    raiz = {chave(u) for u in (site, capa[1] if capa else site)}
    candidatas = [u for u in dict.fromkeys(dos_criterios["ouvidoria"] + do_site[:2] + dos_criterios["canal"]) if (chave(u) not in raiz or "#" in u) and not _de_outra(u)]
    candidatas.sort(key=lambda u: (".pdf" in u.lower(), "ouvid" not in unquote(u).lower(), u not in dos_criterios["ouvidoria"]))
    paginas = []
    for u in candidatas:
        if r["telefone"] and r["email"] or len(paginas) >= 2:
            break
        if aberta := abrir(u):
            p, final = aberta
            sobre = e_da_ouvidoria(p, u) or e_da_ouvidoria(p, final)
            paginas.append((u, sobre))
            aproveitar(escolher(p, u if "ouvid" in u.lower() else final, nome, uf, cidades, site, da_capa), u)
            if not r["telefone"] and (moldura := next((m for m in p.molduras if "ouvid" in m.lower()), None)) and (aberta := abrir(urljoin(final, moldura))):
                aproveitar(escolher(*aberta, nome, uf, cidades, site, da_capa), u)
    if capa:
        aproveitar(escolher(*capa, nome, uf, cidades, site, da_capa, capa=True), capa[1])
    if not (r["telefone_geral"] or r["email_geral"]) or not (r["telefone"] or r["telefone_geral"]):
        for u in dos_criterios["contatos"][:1]:
            if aberta := abrir(u):
                aproveitar(escolher(aberta[0], aberta[1], nome, uf, cidades, site, da_capa), u)

    # A página que a pessoa vai abrir: a da ouvidoria que foi lida; senão, a que o avaliador abriu e não deu para conferir.
    boas = [u for u, sobre in paginas if sobre]
    if boas:
        r["pagina"], r["pagina_conferida"] = boas[0], True
    else:
        for u in candidatas:
            motivo = r["recusas"].get(chave(u), "")
            serve = u in dos_criterios["canal"] or "ouvid" in unquote(u).lower()
            if serve and not re.search(r"n[aã]o existe|erro 4|erro 5|outro órgão|não é página|falhou", motivo) and not re.search(r"drive\.google|docs\.google|youtu|facebook|instagram|whatsapp|wa\.me|imgur|prnt", u):
                r["pagina"] = u
                break
    return r


# ---- Os passos ----
def _ler_uf(args: tuple[str, str]) -> list[tuple[str, str, str, list[str]]]:
    from openpyxl import load_workbook

    arquivo, nome = args
    with zipfile.ZipFile(arquivo) as z:
        linhas = load_workbook(BytesIO(z.read(nome)), read_only=True).active.iter_rows(values_only=True)
        col = {k: i for i, k in enumerate(next(linhas))}
        sai = []
        for r in linhas:
            crit = str(r[col["criterio_texto"]] or "").split(" ")[0].rstrip(".")
            if crit not in CRITERIOS or r[col["esfera"]] != "Municipal" or r[col["item_avaliacao"]] != "Disponibilidade":
                continue
            sai.append((r[col["uf"]], str(r[col["nome"]]), CRITERIOS[crit],
                        mapa._links(*(r[col[c]] for c in ("links_final", "links_revisao", "links_validacao", "links_avaliacao")))))
        return sai


def links() -> list[dict]:
    """Os links do PNTP por cidade, com todas as cidades do IBGE, mesmo as que ele não avaliou."""
    arquivo = str(mapa.baixar_pntp())
    ibge = mapa.municipios()
    por_cidade: dict[int, dict] = {cod: {"ibge": cod, "uf": uf, "cidade": nome, "links": {}} for (uf, _), (cod, nome) in ibge.items()}
    with zipfile.ZipFile(arquivo) as z:
        nomes = sorted(n for n in z.namelist() if re.search(r"respostas_[A-Z]{2}_\d{4}\.xlsx$", n))
    with Pool(3) as p:
        for parte in p.imap_unordered(_ler_uf, [(arquivo, n) for n in nomes]):
            for uf, nome, qual, ls in parte:
                tipo, cidade = mapa._tipo_e_cidade(nome)
                cod = mapa.codigo_ibge(ibge, uf, cidade or "")[0]
                if tipo == "prefeitura" and cod:
                    atuais = por_cidade[cod]["links"].setdefault(qual, [])
                    atuais += [x for x in ls if x not in atuais]
    for cod, fixos in FIXOS.items():
        por_cidade[cod]["links"] = fixos
    sai = sorted(por_cidade.values(), key=lambda c: c["ibge"])
    PASTA.mkdir(parents=True, exist_ok=True)
    LINKS.write_text(json.dumps(sai, ensure_ascii=False))
    tem = lambda *q: sum(1 for c in sai if any(c["links"].get(k) for k in q))
    print(f"{len(sai)} cidades; link da ouvidoria: {tem('ouvidoria', 'canal')} (14.1: {tem('ouvidoria')}, 14.2: {tem('canal')}); contatos: {tem('contatos')}; site: {tem('site')}")
    return sai


def _cidades(todas: list[dict]) -> Cidades:
    return Cidades([(c["ibge"], c["cidade"], c["uf"]) for c in todas])


def ler_visitas() -> dict[int, dict]:
    if not VISITAS.exists():
        return {}
    return {r["ibge"]: r for ln in VISITAS.read_text(encoding="utf-8").splitlines() if ln.strip() for r in [json.loads(ln)]}


def coletar(ufs: set[str] | None = None, limite: int | None = None, so: set[int] | None = None, refazer: bool = False, trechos: bool = False, falhas: bool = False) -> None:
    import random

    todas = json.loads(LINKS.read_text())
    feitas = {} if refazer else ler_visitas()
    if falhas:   # a demora pode ter sido da internet daqui
        feitas = {k: r for k, r in feitas.items() if r["telefone"] and r["email"] or "não respondeu" not in r["recusas"].values()}
    fila = [c for c in todas if c["ibge"] not in feitas and (not ufs or c["uf"] in ufs) and (not so or c["ibge"] in so)]
    random.Random(1).shuffle(fila)   # espalha as cidades da mesma empresa
    fila = fila[:limite]
    v, cidades, inicio = Visitante(), _cidades(todas), time.time()
    PASTA.mkdir(parents=True, exist_ok=True)
    with VISITAS.open("a", encoding="utf-8") as f, ThreadPoolExecutor(EM_PARALELO) as ex:
        tarefas = {ex.submit(visitar, c, v, cidades): c for c in fila}
        for n, t in enumerate(as_completed(tarefas), 1):
            try:
                r = t.result()
            except Exception as e:   # a cidade fica para a próxima rodada
                print("falhou", tarefas[t]["cidade"], tarefas[t]["uf"], type(e).__name__, e, flush=True)
                continue
            if not trechos:
                del r["trechos"]
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            if n % 100 == 0 or n == len(fila):
                print(f"{n}/{len(fila)} em {time.time() - inicio:.0f} s", flush=True)


def tirar_repetidos(linhas: list[dict]) -> Counter:
    """O telefone e o e-mail que aparecem em mais de uma cidade não são de nenhuma: são da empresa do site, ou de outra cidade."""
    onde: dict[str, set[int]] = defaultdict(set)
    dominios: dict[str, set[int]] = defaultdict(set)
    for r in linhas:
        for k in ("telefone", "email", "telefone_geral", "email_geral"):
            if r[k] and len(r[k]) > 3:
                onde[r[k].split(" ramal")[0]].add(r["ibge"])
                if "@" in r[k] and not r[k].endswith(".gov.br") and not _LIVRES.match(r[k].split("@")[1]):
                    dominios[r[k].split("@")[1]].add(r["ibge"])
    fora: Counter = Counter()
    for r in linhas:
        for k in ("telefone", "email", "telefone_geral", "email_geral"):
            v = r[k].split(" ramal")[0]
            if v and (len(onde[v]) > 1 or "@" in v and len(dominios[v.split("@")[1]]) > 1):
                r[k] = ""
                fora[k] += 1
    return fora


def juntar() -> list[dict]:
    todas = {c["ibge"]: c for c in json.loads(LINKS.read_text())}
    visitas = ler_visitas()
    linhas = []
    for cod, c in todas.items():
        r = visitas.get(cod, {})
        linhas.append({"ibge": cod, "uf": c["uf"], "cidade": c["cidade"]} | {k: r.get(k, "") for k in CAMPOS[3:]} | {"fonte_geral": r.get("fonte_geral", "")})
        for k in ("email", "email_geral"):   # vale também para as visitas feitas antes desta regra
            linhas[-1][k] = _descolar(linhas[-1][k])
            local, _, dominio = linhas[-1][k].partition("@")
            if local and (_email_errado(linhas[-1][k]) or _email_de_gente(local, c["cidade"], bool(_LIVRES.match(dominio)))):
                linhas[-1][k] = ""
    fora = tirar_repetidos(linhas)
    for r in linhas:
        r["fonte"] = r["fonte"] if r["telefone"] or r["email"] else r["fonte_geral"] if r["telefone_geral"] or r["email_geral"] else ""
    with SAIDA.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, CAMPOS, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(linhas)
    conta = lambda teste: sum(1 for r in linhas if teste(r))
    print(f"{len(linhas)} cidades, {len(visitas)} visitadas; repetidos tirados: {dict(fora)}")
    print("com página:", conta(lambda r: r["pagina"]), "| telefone:", conta(lambda r: r["telefone"]), "| e-mail:", conta(lambda r: r["email"]),
          "| telefone ou e-mail:", conta(lambda r: r["telefone"] or r["email"]))
    print("só contato geral (sem telefone nem e-mail da ouvidoria):", conta(lambda r: not (r["telefone"] or r["email"]) and (r["telefone_geral"] or r["email_geral"])),
          "| nada:", conta(lambda r: not any(r[k] for k in CAMPOS[3:8])))
    motivos = Counter(m for r in visitas.values() for m in set(r["recusas"].values()))
    print("motivos de não ler uma página (cidades):", motivos.most_common(12))
    return linhas


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="O contato da ouvidoria de cada prefeitura.")
    sub = ap.add_subparsers(dest="passo", required=True)
    sub.add_parser("links", help="lê o PNTP e guarda os links de cada cidade")
    p = sub.add_parser("coletar", help="visita as páginas; continua de onde parou")
    p.add_argument("--uf", nargs="*", help="só estes estados")
    p.add_argument("--ibge", nargs="*", type=int, help="só estas cidades")
    p.add_argument("--limite", type=int)
    p.add_argument("--refazer", action="store_true", help="visita de novo as que já foram visitadas")
    p.add_argument("--falhas", action="store_true", help="visita de novo as cidades em que algum site não respondeu")
    p.add_argument("--trechos", action="store_true", help="guarda também o pedaço do texto, para conferir à mão")
    sub.add_parser("juntar", help="grava pipeline/referencia/ouvidorias.csv")
    a = ap.parse_args(argv)
    if a.passo == "links":
        links()
    elif a.passo == "coletar":
        coletar(set(a.uf or []), a.limite, set(a.ibge or []), a.refazer, a.trechos, a.falhas)
    else:
        juntar()


if __name__ == "__main__":
    main()
