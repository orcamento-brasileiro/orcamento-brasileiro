"""Robô do portal da transparência da Inovarte (inovarteinfo.com.br/<órgão>/), achado em 06/12/2026 na Prefeitura de
Pimenta (MG): o site da Prefeitura (pimenta.mg.gov.br/portalprefeitura/) embute
`inovarteinfo.com.br/prefeiturapimenta/`. A Câmara de Pimenta também está na Inovarte (`outra:inovarteinfo.com.br`).

Sem captcha nem login. A página "Folha de Pagamento" (`index.php?act=folha`) lista, por exercício e mês, a "Folha de
Pagamento Analítica" em PDF, XLS e CSV, em endereços que só mudam pelo ano e pelo mês:
`<órgão>/folhapagamento/csv/FOLHAPAGTO_EXER<ano>MES<mês>TIPO0(CSV).csv` (TIPO0 = folha mensal; na Câmara de Pimenta
`...TIPO0ADM0(CSV).csv`). Mês sem folha dá 404.

O CSV é o relatório impresso: cabeçalho em várias linhas e uma linha por pessoa com nome, lotação, cargo, data de
admissão (na Câmara o nome começa na primeira coluna e às vezes ocupa duas) e 12 valores (subsídio, vantagens, gratificações, eventuais, retroativo, auxílios, TOTAL dos rendimentos,
outros descontos, previdência, IR, total dos descontos e rendimento LÍQUIDO). Os valores vêm com ponto nos milhares e
nos centavos ("22.872.86") na Prefeitura e com vírgula ("4.058,64") na Câmara.
"""

from __future__ import annotations

import csv
import io
import re
import urllib.parse

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:inovarteinfo.com.br",)
# A folha mensal é o TIPO0; a Câmara de Pimenta põe também o tipo de admissão no nome (ADM0 = todos), dez/2026.
# Os outros tipos (TIPO2 em dezembro) são o 13º e não entram.
ARQUIVOS = ("folhapagamento/csv/FOLHAPAGTO_EXER{ano}MES{mes}TIPO0(CSV).csv",
            "folhapagamento/csv/FOLHAPAGTO_EXER{ano}MES{mes}TIPO0ADM0(CSV).csv")
_VALOR = re.compile(r"^-?\d{1,3}(?:\.\d{3})*[.,]\d{2}$|^-?\d+[.,]\d{2}$")
_DATA = re.compile(r"^\d{2}/\d{2}/\d{4}$")


def pasta(link: str) -> str:
    """https://inovarteinfo.com.br/<órgão>/ a partir do link (a página do portal ou um endereço dentro dele)."""
    u = urllib.parse.urlsplit((link or "").strip())
    m = re.match(r"(/[^/]+/)", u.path or "")
    if "inovarteinfo.com.br" not in u.netloc or not m:
        raise SemConsulta(f"o link não é um portal da Inovarte (inovarteinfo.com.br/<órgão>/): {link}")
    return f"https://{u.netloc}{m.group(1)}"


def valor(v: str) -> float:
    """'22.872.86' (Prefeitura de Pimenta) ou '4.058,64' (Câmara de Pimenta) -> float."""
    if "," in v:
        return float(v.replace(".", "").replace(",", "."))
    a, _, c = v.rpartition(".")
    return float(a.replace(".", "") + "." + c)


def ler(corpo: bytes) -> list[dict]:
    texto = corpo.decode("utf-8-sig", "replace")
    if "<html" in texto[:500].lower():
        return []
    out = []
    # A Câmara de Pimenta mistura "\r\n" e "\r" sozinho como fim de linha (dez/2026)
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    for r in csv.reader(io.StringIO(texto)):
        datas = [i for i, c in enumerate(r) if _DATA.match(c.strip())]
        if not datas:
            continue
        # Antes da data de admissão: nome (às vezes partido em duas células, Câmara de Pimenta), lotação e cargo.
        antes = [c.strip() for c in r[:datas[0]] if c.strip()]
        if len(antes) < 3:
            continue
        nums = [c.strip() for c in r[datas[0] + 1:] if c.strip()]
        if len(nums) < 12 or not all(_VALOR.match(n) for n in nums[:12]):
            continue
        out.append({"nome": " ".join(antes[:-2]), "cargo": antes[-1], "bruto": valor(nums[6]),
                    "liquido": valor(nums[11]), "situacao": antes[-2]})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    base = pasta(orgao.get("link") or "")

    def buscar(ano, mes):
        for arquivo in ARQUIVOS:
            url = base + urllib.parse.quote(arquivo.format(ano=ano, mes=mes), safe="/()")
            st, _, corpo = s.pedir(url)
            if st == 404:
                continue
            if st >= 400:
                raise ConnectionError(f"{url}: {st}")
            return ler(corpo)
        return []

    return percorrer(orgao, "outra:inovarteinfo.com.br", base + "index.php?act=folha", meses, buscar)
