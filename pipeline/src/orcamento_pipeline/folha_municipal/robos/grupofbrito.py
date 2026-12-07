"""Robô do Grupo F. Brito (sistema.grupofbrito.com.br/quadropessoal): prefeituras e Câmaras da Paraíba.

O "Acompanhamento de Folha de Pessoal" é um app uniGUI (Delphi, Ext JS), aberto, sem login nem captcha. Cada órgão
tem um código no link (`?Ini=CMAMPARO`, `?Ini=PMB`). O navegador faz assim, e o robô repete sem JavaScript:

1. `GET /quadropessoal/?Ini=<código>` abre uma sessão: a página traz o `_S_ID`, o nome do órgão (o rótulo do topo,
   "CAMARA MUNICIPAL DE AMPARO") e os nomes dos objetos da tela (o campo "Mês/Ano" com máscara 99/9999 e o botão
   "Consultar", hoje O4D e O49; o robô os acha na página em vez de fixá-los).
2. `POST /quadropessoal/apessoal.dll/HandleEvent` com o clique no botão e o mês no campo (`_fp_`) devolve um trecho
   de JavaScript com a tabela do mês inteira em HTML (sem paginação e sem filtro de cargo): Nome, CPF (mascarado),
   Tipo de vínculo, Cargo, Carga horária, Lotação, Admissão, Exoneração e Salário. Mês sem folha vem só com o
   cabeçalho.

Só nome, vínculo, cargo e salário são lidos; o CPF mascarado e o resto são descartados. O portal tem um único valor
por pessoa, "Salário" (`employeeSalary` no padrão do TCE-PB): vai para `bruto`, e `liquido` fica vazio.
"""

from __future__ import annotations

import difflib
import html
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Linha, SemConsulta, mandato, sem_acento

BASE = "https://sistema.grupofbrito.com.br/quadropessoal/"
EVENTO = BASE + "apessoal.dll/HandleEvent"
EMPRESAS = ("outra:grupofbrito.com.br",)   # valores da coluna `empresa` do orgaos.csv

_INI = re.compile(r"[?&]Ini=([A-Za-z0-9_]+)", re.I)


def codigo_do_link(link: str) -> str | None:
    m = _INI.search(link or "")
    return m.group(1).upper() if m else None


class Sessao:
    """Uma sessão do app de um órgão: abre a página e consulta meses."""

    def __init__(self, codigo: str, pausa: float = 0.5, tempo: int = 90, tentativas: int = 3):
        self.codigo, self.pausa, self.tempo, self.tentativas = codigo, pausa, tempo, tentativas
        # O contador de eventos da sessão começa em 0 e vai em hexadecimal (o 11º é "a"); fora disso o app dá 401.
        self._ultima, self._seq = 0.0, -1
        self.sid = self.botao = self.campo = self.titulo = None

    def _chamar(self, url: str, corpo: bytes | None = None) -> str:
        h = {"User-Agent": UA, "Accept": "*/*"}
        if corpo is not None:
            h |= {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                  "X-Requested-With": "XMLHttpRequest", "Referer": BASE + f"?Ini={self.codigo}"}
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=corpo, headers=h),
                                            timeout=self.tempo) as r:
                    return r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    raise ConnectionError(f"{url}: HTTP {e.code}") from e
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")

    def abrir(self) -> None:
        self.ler_pagina(self._chamar(BASE + "?Ini=" + urllib.parse.quote(self.codigo)))

    def ler_pagina(self, pagina: str) -> None:
        sid = re.search(r'_S_ID="_S_ID=([^"]+)"', pagina)
        botao = re.search(r'(O[0-9A-F]+)=new Ext\.button\.Button\(\{id:"\1_id",text:"Consultar"', pagina)
        campo = re.search(r'(O[0-9A-F]+)=new Ext\.form\.field\.Text\(\{id:"\1_id",uniInpMaskObj:\{mask:"99/9999"',
                          pagina)
        titulo = re.search(r'new Ext\.form\.Label\(\{id:"O[0-9A-F]+_id",split:true,text:"([^"]*)"', pagina)
        if not (sid and botao and campo):
            raise SemConsulta(f"Ini={self.codigo}: a página não tem a consulta por mês (campo Mês/Ano e Consultar)")
        self.sid, self.botao, self.campo = sid.group(1), botao.group(1), campo.group(1)
        self.titulo = html.unescape(titulo.group(1)).strip() if titulo else ""

    def consultar(self, competencia: str) -> str:
        """A resposta do botão Consultar para 'MM/AAAA' (JavaScript com a tabela em HTML)."""
        self._seq += 1
        fp = f"&{self.campo}=" + urllib.parse.quote(f"\x020\x02\x02{competencia}", safe="")
        corpo = urllib.parse.urlencode({"Ajax": 1, "IsEvent": 1, "Obj": self.botao, "Evt": "click",
                                        "this": self.botao, "_S_ID": self.sid, "_fp_": fp,
                                        "_seq_": format(self._seq, "x"), "_uo_": "O0"}).encode()
        return self._chamar(EVENTO, corpo)


def _texto(celula: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", celula))).strip()


def ler_tabela(resposta: str) -> list[dict] | None:
    """As pessoas da tabela (só nome, vínculo, cargo e salário). None se a resposta não tiver a tabela."""
    t = resposta.replace('\\"', '"').replace("\\/", "/").replace("\\n", "\n")
    m = re.search(r'<table class="Tabmcr".*?</table>', t, re.S)
    if not m:
        return None
    linhas = re.findall(r"<tr>(.*?)</tr>", m.group(0), re.S)
    if not linhas:
        return []
    cab = [sem_acento(_texto(c)) for c in re.findall(r"<th[^>]*>(.*?)</th>", linhas[0], re.S)]

    def col(*nomes):
        return next((i for i, c in enumerate(cab) if any(c.startswith(n) for n in nomes)), None)

    i_nome, i_vinc, i_cargo, i_sal = col("NOME"), col("TIPO DE VINCULO", "VINCULO"), col("CARGO"), col("SALARIO")
    if None in (i_nome, i_cargo, i_sal):
        raise ValueError(f"cabeçalho inesperado na tabela: {cab}")
    out = []
    for tr in linhas[1:]:
        cel = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(cel) < len(cab):
            continue
        out.append({"nome": _texto(cel[i_nome]), "cargo": _texto(cel[i_cargo]), "salario": _texto(cel[i_sal]),
                    "vinculo": _texto(cel[i_vinc]) if i_vinc is not None else ""})
    return out


def _num(s: str) -> float | None:
    s = (s or "").replace("R$", "").strip()
    if not re.fullmatch(r"-?[\d.]*\d(,\d+)?", s):
        return None
    return float(s.replace(".", "").replace(",", "."))


def _cidade(s: str) -> str:
    palavras = re.split(r"[^A-Z]+", sem_acento(s))
    return "".join(p for p in palavras if p not in ("", "D", "DE", "DA", "DO", "DAS", "DOS"))


def confere(titulo: str, orgao: dict) -> bool:
    """O rótulo do topo ('CAMARA MUNICIPAL DE OLHO DAGUA') é deste órgão? Mesmo tipo e mesma cidade."""
    t = sem_acento(titulo)
    camara = bool(re.search(r"\bCAMARA\b|\bLEGISLATIV", t))
    if not t or camara != (orgao["orgao"] == "camara"):
        return False
    fim = _cidade(re.sub(r"^.*\b(MUNICIPAL|PREFEITURA|CAMARA)\b(\s+(DE|DO|DA|DOS|DAS))?\s+", "", t))
    mun = _cidade(orgao["municipio"])
    return fim == mun or difflib.SequenceMatcher(None, fim, mun).ratio() >= 0.85


def _antes(ano: int, mes: int, n: int) -> tuple[int, int]:
    i = ano * 12 + (mes - 1) - n
    return i // 12, i % 12 + 1


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    codigo = codigo_do_link(orgao.get("link"))
    if not codigo:
        raise SemConsulta(f"link sem o código do órgão (?Ini=): {orgao.get('link')}")
    s = s or Sessao(codigo)
    s.abrir()
    if not confere(s.titulo, orgao):
        raise SemConsulta(f"Ini={codigo} abre outro órgão: {s.titulo!r}")
    resumo = {"consulta": f"Ini={codigo}", "ultimo_mes": "", "meses_publicados": 0, "cargos": ""}

    def mes(a: int, m: int) -> list[dict]:
        pessoas = ler_tabela(s.consultar(f"{m:02d}/{a}"))
        if pessoas is None:
            raise ValueError(f"Ini={codigo} {m:02d}/{a}: a resposta não trouxe a tabela")
        return pessoas

    # O último mês publicado: do mês atual para trás.
    hoje = hoje or date.today()
    ultimo, por_mes = None, {}
    for n in range(15):
        a, m = _antes(hoje.year, hoje.month, n)
        if pessoas := mes(a, m):
            ultimo, por_mes[(a, m)] = (a, m), pessoas
            break
    if not ultimo:
        return [], resumo
    for n in range(1, meses):
        a, m = _antes(*ultimo, n)
        por_mes[(a, m)] = mes(a, m)

    publicados = sorted((k for k, v in por_mes.items() if v), reverse=True)
    resumo["ultimo_mes"] = f"{ultimo[0]}-{ultimo[1]:02d}"
    resumo["meses_publicados"] = len(publicados)
    dia = date.today().isoformat()
    fonte = BASE + f"?Ini={codigo}"
    out, cargos = [], set()
    for a, m in publicados:
        for p in por_mes[(a, m)]:
            mand = mandato(p["cargo"])
            if not mand:
                continue
            cargos.add(p["cargo"])
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="grupofbrito", mandato=mand,
                nome=p["nome"], cargo=p["cargo"], competencia=f"{a}-{m:02d}", bruto=_num(p["salario"]),
                liquido=None, situacao=p["vinculo"], fonte=fonte, coletado_em=dia))
    resumo["cargos"] = "; ".join(sorted(cargos))
    return out, resumo
