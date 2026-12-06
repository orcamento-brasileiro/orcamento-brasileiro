"""Robô da "Folha de Pagamento" em PDF nas publicações do portal da Prefeitura de Seropédica (RJ), achado em
06/12/2026 no lote G2: https://transparencia.seropedica.rj.gov.br/publicacoes?cat=150&ta=3.

Sem captcha nem login. A lista (categoria 150) tem um cartão por mês ("FOLHA DE PAGAMENTO - <MÊS> DE <ANO>") com o
link publicacoes.php?id=<n>; essa página tem o PDF (arquivos/<n>/FOLHA_DE_PAGAMENTO__<ano>_0000001.pdf). A
publicação é atrasada: em 06/12/2026 o último mês era 02/2026 (publicado em 28/05/2026).

O PDF ("Relação nominal dos servidores", ~80 páginas) tem uma linha por pessoa: nome, matrícula, situação,
admissão, desligamento, cargo, função, regime, local, lotação, "R$ bruto R$ desconto R$ líquido", mês, ano e tipo
de folha. O texto das colunas estreitas sai embaralhado no PDF, mas o cargo de prefeito e vice vem limpo logo depois
das datas. O robô lê só as linhas de folha "Normal".
"""

from __future__ import annotations

import html
import io
import re
import urllib.parse

from ..comum import sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("publicacoes-folha",)
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
_CARTAO = re.compile(r"href='(publicacoes\.php\?id=\d+)'(?:(?!href=).)*?FOLHA DE PAGAMENTO - ([A-ZÇ]+) DE (\d{4})", re.S)
_PDF = re.compile(r"arquivos/\d+/[^\"'\s]+\.pdf", re.I)
_V = r"\d{1,3}(?:\.\d{3})*,\d{2}"
_LINHA = re.compile(rf"^(.+?) \d+ [A-ZÀ-Ü]+ \d{{2}}/\d{{2}}/\d{{4}} (?:\d{{2}}/\d{{2}}/\d{{4}} )?(.*?)"
                    rf"R\$ ({_V}) R\$ ({_V}) R\$ ({_V})\s*([A-ZÇ]+)\s*(\d{{4}})\s*([A-Za-z]*)")
_MANDATO = re.compile(r"^((?:VICE-?)?PREFEIT[OA])\b")


def texto_pdf(dados: bytes) -> str:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


def cartoes(pagina: str) -> dict[tuple[int, int], str]:
    out = {}
    for href, mes, ano in _CARTAO.findall(html.unescape(pagina)):
        m = sem_acento(mes).upper()
        if m in MESES:
            out.setdefault((int(ano), MESES.index(m) + 1), href)
    return out


def ler(texto: str) -> list[dict]:
    out = []
    for l in texto.splitlines():
        m = _LINHA.match(l.strip())
        if not m or m.group(8).upper() not in ("", "NORMAL"):
            continue
        c = _MANDATO.match(m.group(2).strip())
        out.append({"nome": m.group(1).strip(), "cargo": c.group(1), "bruto": m.group(3), "liquido": m.group(5),
                    "mes": sem_acento(m.group(6)).upper(), "ano": m.group(7)} if c else {"nome": "", "cargo": ""})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, ler_pdf=texto_pdf) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=90)
    link = (orgao.get("link") or "").strip()
    st, _, corpo = s.pedir(link)
    if st >= 400:
        raise ConnectionError(f"{link}: {st}")
    lista = cartoes(corpo.decode("utf-8", "replace"))

    def buscar(ano, mes):
        href = lista.get((ano, mes))
        if not href:
            return []
        url = urllib.parse.urljoin(link, href)
        st, _, corpo = s.pedir(url)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        pdf = _PDF.search(corpo.decode("utf-8", "replace"))
        if not pdf:
            return []
        url = urllib.parse.urljoin(link, pdf.group(0))
        texto = None
        for _ in range(2):   # PDF grande: às vezes chega cortado
            st, _, corpo = s.pedir(url)
            if st >= 400:
                raise ConnectionError(f"{url}: {st}")
            try:
                texto = ler_pdf(corpo)
                break
            except Exception as e:   # noqa: BLE001 — PDF quebrado conta como mês não publicado
                print(f"  {orgao['municipio']}: PDF de {mes:02d}/{ano} não abriu ({type(e).__name__}: {e})")
        if texto is None:
            return []
        return [r for r in ler(texto) if not r["nome"] or (r["mes"], r["ano"]) == (MESES[mes - 1], str(ano))]

    return percorrer(orgao, "publicacoes-folha", link, meses, buscar)
