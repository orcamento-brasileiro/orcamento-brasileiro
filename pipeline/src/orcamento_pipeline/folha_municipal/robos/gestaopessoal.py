"""Robô da página "Gestão Pessoal" do site da Câmara de Nova Resende (MG), achado em 06/12/2026 no lote G2.

Sem captcha nem login. A página (`/gestaopessoal`) carrega por POST a lista de documentos
(`acoes/gestaopessoal/fetch_gestao_pessoal.php`, com page, ano, mes, tipo e search): cartões com o título ("OUTUBRO
2026"), "Ano: 2026 | Mês: Outubro" e o link do PDF da folha do mês (`assets/docs/gestaopessoal/arquivo_<id>.pdf`).
O 13º vem como "Mês: 13º" e fica de fora.

O PDF é uma tabela com uma linha por pessoa: referência ("out/26"), nome, CPF (já mascarado pelo site), setor, data de
admissão, carga horária, cargo, os valores e, no fim, VR. BRUTO e VR. LÍQUIDO. O robô lê só nome, cargo, bruto e
líquido: o CPF e a data de admissão não são guardados, nem o PDF. O presidente vem como "VER./PRESIDENTE".
"""

from __future__ import annotations

import html
import io
import re
import urllib.parse

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("gestaopessoal",)
LISTA = "acoes/gestaopessoal/fetch_gestao_pessoal.php"
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
_CARTAO = re.compile(r"Ano:</strong>\s*(\d{4})\s*\|\s*<strong>M[êe]s:</strong>\s*([^<]+?)\s*</p>.*?href=\"([^\"]+\.pdf)\"",
                     re.S | re.I)
_LINHA = re.compile(r"^[a-zç]{3}/\d{2}\s*(.+?)\s*[\d*]{3}\.[\d*]{3}\.[\d*]{3}-[\d*]{2}\s+(.*)$", re.I)
_CARGA = re.compile(r"\b\d+\s*h/m[êe]s\s+(.+?)\s+-?\d+(?:,\d+)?\s", re.I)
_V = re.compile(r"^-?\d+(?:\.\d{3})*(?:,\d{1,2})?$")
_PAGINAS = 20


def raiz(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"órgão sem endereço: {link!r}")
    return f"{u.scheme or 'https'}://{u.netloc}/"


def texto_pdf(dados: bytes) -> str:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


def ler(texto: str) -> list[dict]:
    out = []
    for l in texto.splitlines():
        m = _LINHA.match(l.strip())
        if not m:
            continue
        nome, resto = m.group(1).strip(), m.group(2)
        partes = resto.split()
        c = _CARGA.search(resto + " ")
        if len(partes) < 2 or not c or not (_V.match(partes[-1]) and _V.match(partes[-2])):
            continue
        cargo = re.sub(r"^VER\.\s*/?\s*", "VEREADOR ", c.group(1).strip(), flags=re.I)
        out.append({"nome": nome, "cargo": cargo, "bruto": partes[-2], "liquido": partes[-1]})
    return out


def documentos(s: Sessao, base: str) -> dict[tuple[int, int], list[str]]:
    out: dict[tuple[int, int], list[str]] = {}
    for pagina in range(1, _PAGINAS + 1):
        st, _, corpo = s.pedir(base + LISTA, form={"page": pagina, "ano": "", "mes": "", "tipo": "", "search": ""})
        if st >= 400:
            raise ConnectionError(f"{base}{LISTA}: {st}")
        cartoes = _CARTAO.findall(corpo.decode("utf-8", "replace"))
        if not cartoes:
            break
        for ano, mes, pdf in cartoes:
            nome = sem_acento(html.unescape(mes)).upper().strip()
            if nome in MESES:
                out.setdefault((int(ano), MESES.index(nome) + 1), []).append(urllib.parse.urljoin(base, html.unescape(pdf)))
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, ler_pdf=texto_pdf) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    base = raiz(orgao.get("link") or "")
    pdfs = documentos(s, base)

    def buscar(ano, mes):
        regs = []
        for url in pdfs.get((ano, mes), []):
            st, _, corpo = s.pedir(url)
            if st >= 400:
                raise ConnectionError(f"{url}: {st}")
            regs += ler(ler_pdf(corpo))
        return regs

    return percorrer(orgao, "gestaopessoal", base + "gestaopessoal", meses, buscar)
