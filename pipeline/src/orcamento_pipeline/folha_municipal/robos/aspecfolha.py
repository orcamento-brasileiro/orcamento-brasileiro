"""Robô dos portais "legislativo.website" com a folha do sistema AspecFolha (ex.: Câmara de Vargem Grande/MA).

A página `transparencia/remuneracao-nominal` tem um formulário que pede nome e CPF, mas os relatórios mensais estão
em links **abertos** para PDF (e um .zip que contém o mesmo PDF). O robô lê esses links e baixa o PDF de cada mês,
sem informar nada. O PDF ("RELATÓRIO DE FUNCIONÁRIO PERSONALIZADO", AspecFolha) traz uma linha por servidor:
`CARGO  R$ SALÁRIO BASE  NOME`; o valor é a remuneração bruta (não há líquido). Só entram os cargos de mandato
(vereador na Câmara). O mês/ano é lido do cabeçalho "Mês/Ano: MM/AAAA" do próprio PDF.
"""

from __future__ import annotations

import re
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, SemConsulta, mandato, sem_acento
from ._mensal import num, percorrer

EMPRESAS = ("aspecfolha",)
MESES = {"JANEIRO": 1, "FEVEREIRO": 2, "MARCO": 3, "ABRIL": 4, "MAIO": 5, "JUNHO": 6, "JULHO": 7,
         "AGOSTO": 8, "SETEMBRO": 9, "OUTUBRO": 10, "NOVEMBRO": 11, "DEZEMBRO": 12}
_LINHA = re.compile(r"^(?P<cargo>.+?)\s+R\$\s*(?P<valor>[\d.,]+)\s+(?P<nome>.+)$")


def _links(texto: str, base: str) -> dict[tuple[int, int], str]:
    """{(ano, mês): url do PDF} dos links "Remuneracao-Nominal-dos-Funcionarios-<Mês>-<Ano>...pdf"."""
    out: dict[tuple[int, int], str] = {}
    for url in re.findall(r'href="([^"]+Remuneracao-Nominal-dos-Funcionarios-[^"]+\.pdf[^"]*)"', texto, re.I):
        nome = urllib.parse.unquote(url.rsplit("/", 1)[-1].split("?", 1)[0])
        m = re.match(r"Remuneracao-Nominal-dos-Funcionarios-([A-Za-z]+)-(\d{4})", nome, re.I)
        if m and sem_acento(m.group(1)) in MESES:
            out[(int(m.group(2)), MESES[sem_acento(m.group(1))])] = urllib.parse.urljoin(base, url)
    return out


def _baixar(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def ler_pdf(conteudo: bytes) -> tuple[str, list[dict]]:
    """(competência "AAAA-MM", linhas {nome, cargo, bruto, liquido, situacao}) de um PDF do AspecFolha."""
    import io
    import pdfplumber

    with pdfplumber.open(io.BytesIO(conteudo)) as pdf:
        texto = "\n".join((p.extract_text() or "") for p in pdf.pages)
    m = re.search(r"M[eê]s/Ano:\s*(\d{2})/(\d{4})", texto, re.I)
    comp = f"{m.group(2)}-{m.group(1)}" if m else ""
    linhas, vistas = [], set()
    for linha in texto.splitlines():
        achado = _LINHA.match(linha.strip())
        if not achado:
            continue
        cargo = re.sub(r"\s+", " ", achado.group("cargo")).strip()
        nome = re.sub(r"\s+", " ", achado.group("nome")).strip()
        if not nome or not mandato(cargo):
            continue
        chave = (comp, nome, cargo, achado.group("valor"))
        if chave in vistas:
            continue
        vistas.add(chave)
        linhas.append({"nome": nome, "cargo": cargo, "bruto": num(achado.group("valor")), "liquido": None,
                       "situacao": "normal"})
    return comp, linhas


def coletar(orgao: dict, meses: int, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "camara":
        raise SemConsulta("o portal AspecFolha deste órgão é o da Câmara")
    req = urllib.request.Request(orgao["link"], headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=90) as r:
        texto = r.read().decode("utf-8", "replace")
    links = _links(texto, orgao["link"])
    if not links:
        raise SemConsulta("a página de remuneração não lista os PDFs mensais")

    def buscar(ano: int, mes: int) -> list[dict]:
        url = links.get((ano, mes))
        if not url:
            return []
        comp, linhas = ler_pdf(_baixar(url))
        if comp and comp != f"{ano}-{mes:02d}":
            return []
        for ln in linhas:
            ln["situacao"] = f"competência {comp}" if comp else "normal"
        return linhas

    return percorrer(orgao, EMPRESAS[0], orgao["link"], meses, buscar, hoje=hoje)
