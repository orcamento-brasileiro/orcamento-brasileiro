"""Robô do portal da transparência da Inovarte (inovarteinfo.com.br/<órgão>/), achado em 06/12/2026 na Prefeitura de
Pimenta (MG): o site da Prefeitura (pimenta.mg.gov.br/portalprefeitura/) embute
`inovarteinfo.com.br/prefeiturapimenta/`. A Câmara de Pimenta também está na Inovarte (`outra:inovarteinfo.com.br`).

Sem captcha nem login. A página "Folha de Pagamento" (`index.php?act=folha`) lista, por exercício e mês, a "Folha de
Pagamento Analítica" em PDF, XLS e CSV, em endereços que só mudam pelo ano e pelo mês:
`<órgão>/folhapagamento/csv/FOLHAPAGTO_EXER<ano>MES<mês>TIPO0(CSV).csv` (TIPO0 = folha mensal). Mês sem folha dá 404.

O CSV é o relatório impresso: cabeçalho em várias linhas e uma linha por pessoa com nome, lotação, cargo, data de
admissão e 12 valores (subsídio, vantagens, gratificações, eventuais, retroativo, auxílios, TOTAL dos rendimentos,
outros descontos, previdência, IR, total dos descontos e rendimento LÍQUIDO). Os valores vêm com ponto nos milhares e
nos centavos ("22.872.86").
"""

from __future__ import annotations

import csv
import io
import re
import urllib.parse

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:inovarteinfo.com.br",)
ARQUIVO = "folhapagamento/csv/FOLHAPAGTO_EXER{ano}MES{mes}TIPO0(CSV).csv"
_VALOR = re.compile(r"^-?\d{1,3}(?:\.\d{3})*\.\d{2}$|^-?\d+\.\d{2}$")
_DATA = re.compile(r"^\d{2}/\d{2}/\d{4}$")


def pasta(link: str) -> str:
    """https://inovarteinfo.com.br/<órgão>/ a partir do link (a página do portal ou um endereço dentro dele)."""
    u = urllib.parse.urlsplit((link or "").strip())
    m = re.match(r"(/[^/]+/)", u.path or "")
    if "inovarteinfo.com.br" not in u.netloc or not m:
        raise SemConsulta(f"o link não é um portal da Inovarte (inovarteinfo.com.br/<órgão>/): {link}")
    return f"https://{u.netloc}{m.group(1)}"


def valor(v: str) -> float:
    a, _, c = v.rpartition(".")
    return float(a.replace(".", "") + "." + c)


def ler(corpo: bytes) -> list[dict]:
    texto = corpo.decode("utf-8-sig", "replace")
    if "<html" in texto[:500].lower():
        return []
    out = []
    for r in csv.reader(io.StringIO(texto)):
        if len(r) < 4 or not r[1].strip() or r[1].strip() == "Nome":
            continue
        datas = [i for i, c in enumerate(r) if _DATA.match(c.strip())]
        if not datas:
            continue
        nums = [c.strip() for c in r[datas[0] + 1:] if c.strip()]
        if len(nums) < 12 or not all(_VALOR.match(n) for n in nums[:12]):
            continue
        out.append({"nome": r[1].strip(), "cargo": r[3].strip() or r[2].strip(), "bruto": valor(nums[6]),
                    "liquido": valor(nums[11]), "situacao": r[2].strip()})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    base = pasta(orgao.get("link") or "")

    def buscar(ano, mes):
        url = base + urllib.parse.quote(ARQUIVO.format(ano=ano, mes=mes), safe="/()")
        st, _, corpo = s.pedir(url)
        if st == 404:
            return []
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return ler(corpo)

    return percorrer(orgao, "outra:inovarteinfo.com.br", base + "index.php?act=folha", meses, buscar)
