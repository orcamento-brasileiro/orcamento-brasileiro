"""Robô da folha em PDF do portal da MPX, juntada à relação nominal pela matrícula, achado em 06/12/2026 no lote G2
na Prefeitura de Serra Nova Dourada (MT): https://transparencia.serranovadourada.mt.gov.br/Gestao-de-pessoas/.

Sem captcha nem login. O portal tem duas listas paginadas de documentos (/<lista>/, /<lista>/2/, ...):
- "Folha-de-pagamento": "FOLHA DE <MÊS>" com a "Relação de Valores" da Fiorilli (matrícula-contrato, nome,
  proventos, descontos e líquido; o cabeçalho diz "Mês/Ano MM/AAAA"), mas sem o cargo;
- "Relacao-nominal-dos-servidores": "RELAÇÃO DE SERVIDORES DE <MÊS>" com matrícula, nome, cargo atual e salário.
O título não diz o ano: o robô o tira da data de publicação (um mês maior que o da publicação é do ano anterior).
O cargo vem da relação do mesmo mês ou, se ela faltar, da mais recente antes dele. A folha traz também uma coluna de
banco, que o robô não lê. O bruto são os proventos e o líquido, o líquido.
"""

from __future__ import annotations

import html
import io
import re
import urllib.parse

from ..comum import sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("mpx-folha-relacao",)
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
_ITEM = re.compile(r"<b>Data:</b>\s*(\d{2})/(\d{2})/(\d{4}).*?<b>Titulo:</b>\s*([^<]+?)\s*</section>.*?"
                   r'href="(fotos_downloads/\d+\.pdf)"', re.S)
_V = r"-?\d{1,3}(?:\.\d{3})*,\d{2}"
_FOLHA = re.compile(rf"^(\d+)-\d+\s+(.+?)\s+({_V})\s+({_V})\s+({_V})\b")
_MESANO = re.compile(r"Mês/Ano.*?\b(\d{2})/(\d{4})\b", re.S)
_RELACAO = re.compile(rf"^(\d+)\s*(.+?)\s+((?:VICE[- ]?)?PREFEIT[OA](?: MUNICIPAL)?|VEREADOR[A]?(?: PRESIDENTE)?)\s+{_V}$")


def texto_pdf(dados: bytes) -> str:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


def itens(pagina: str, base: str) -> list[tuple[int, int, str]]:
    """(ano, mês, PDF) de cada documento "... DE <MÊS>" da lista."""
    out = []
    for _, mp, ap, titulo, pdf in _ITEM.findall(pagina):
        m = re.search(r"\bDE\s+([A-ZÇÃ]+)\s*$", sem_acento(html.unescape(titulo)).upper().replace("Ç", "C"))
        if not m or m.group(1) not in MESES or "13" in titulo:
            continue
        mes = MESES.index(m.group(1)) + 1
        ano = int(ap) - (1 if mes > int(mp) else 0)
        out.append((ano, mes, urllib.parse.urljoin(base, pdf)))
    return out


def cargos(texto: str) -> dict[str, str]:
    out = {}
    for l in texto.splitlines():
        m = _RELACAO.match(l.strip())
        if m:
            out[m.group(1)] = m.group(3)
    return out


def ler_folha(texto: str, cargo: dict[str, str]) -> list[dict]:
    out = []
    for l in texto.splitlines():
        m = _FOLHA.match(l.strip())
        if not m:
            continue
        c = cargo.get(m.group(1))
        out.append({"nome": m.group(2), "cargo": c, "bruto": m.group(3), "liquido": m.group(5)} if c
                   else {"nome": "", "cargo": ""})   # servidor: só conta o mês
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, ler_pdf=texto_pdf) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    link = (orgao.get("link") or "").strip()
    raiz = "{0.scheme}://{0.netloc}/".format(urllib.parse.urlsplit(link))
    base = raiz + "Gestao-de-pessoas/"

    def lista(nome):
        out, n, total = [], 1, 1
        while n <= total and n <= 20:
            url = f"{base}{nome}/" + (f"{n}/" if n > 1 else "")
            st, _, corpo = s.pedir(url)
            if st >= 400:
                raise ConnectionError(f"{url}: {st}")
            pag = corpo.decode("utf-8", "replace")
            total = max([total] + [int(x) for x in re.findall(rf"{nome}/(\d+)/", pag)])
            out += itens(pag, raiz)
            n += 1
        return out

    folhas = lista("Folha-de-pagamento")
    relacoes = sorted(lista("Relacao-nominal-dos-servidores"))
    lidos: dict[str, str] = {}

    def texto(url):
        if url not in lidos:
            st, _, corpo = s.pedir(url)
            if st >= 400:
                raise ConnectionError(f"{url}: {st}")
            lidos[url] = ler_pdf(corpo)
        return lidos[url]

    def buscar(ano, mes):
        urls = [u for a, m, u in folhas if (a, m) == (ano, mes)]
        rel = [u for a, m, u in relacoes if (a, m) <= (ano, mes)]
        if not urls:
            return []
        cargo = cargos(texto(rel[-1])) if rel else {}
        regs = []
        for u in urls:
            t = texto(u)
            ma = _MESANO.search(t)
            if ma and (int(ma.group(2)), int(ma.group(1))) != (ano, mes):
                continue
            regs += ler_folha(t, cargo)
        return regs

    return percorrer(orgao, "mpx-folha-relacao", link, meses, buscar)
