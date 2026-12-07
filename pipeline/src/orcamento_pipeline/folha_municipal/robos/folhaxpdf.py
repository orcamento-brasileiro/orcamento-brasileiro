"""Robô do portal com `/transparencia/portal/folhax` (Câmara e Prefeitura de Jundiá, AL). A empresa não se identifica
no site.

Sem captcha nem login (a página da Prefeitura carrega o script do reCAPTCHA, mas nenhum formulário da folha o usa; os
relatórios abrem direto). A página mostra a folha resumida por lotação, e cada lotação tem os relatórios do mês:

- `relatorios/csv_folha.php?lotacao=&mes=MM&ano=AAAA` → CSV (`;`) com uma linha por lotação (Lotação, Referência,
  Servidores, totais), sem nomes: o robô só tira dele a lista de lotações do mês. Mês sem folha vem só com o cabeçalho.
- `relatorios/pdf_folha_lot.php?lotacao=<lotação>&mes=MM&ano=AAAA` → PDF "Resumo Analítico da Folha", uma linha por
  pessoa: Matrícula, Servidor, Cargo, Remuneração, Abono, Eventuais, Desconto e Salário Líquido (sem CPF).

O bruto é Remuneração + Abono + Eventuais; o líquido é o "Salário Líquido" (= bruto − desconto). A Câmara tem uma
lotação só; a Prefeitura tem umas 25, e o robô abre todas. Na Prefeitura de Jundiá a folha publicada não tem prefeito
nem vice (o cargo que mais se parece é "ASSESSOR ESPEC DO GABINETE DO PREFEITO"): o órgão fica sem eleitos.
"""

from __future__ import annotations

import csv
import io
import re
import urllib.parse

import pdfplumber

from ..comum import SemConsulta
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("folhaxpdf",)
EMPRESA = "folhaxpdf"


def relatorios(link: str) -> str:
    p = urllib.parse.urlsplit(link or "")
    if not p.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{p.scheme or 'https'}://{p.netloc}/transparencia/portal/relatorios/"


def lotacoes(texto: str) -> list[str]:
    linhas = list(csv.reader(io.StringIO((texto or "").lstrip("﻿")), delimiter=";"))
    return [r[0].strip() for r in linhas[1:] if r and r[0].strip()]


def linhas_do_pdf(conteudo: bytes) -> list[dict]:
    out = []
    with pdfplumber.open(io.BytesIO(conteudo)) as pdf:
        for pagina in pdf.pages:
            for tabela in pagina.extract_tables():
                for r in tabela:
                    if len(r) < 8 or not re.fullmatch(r"\d{4,}", (r[0] or "").strip()):
                        continue
                    partes = [num(x) for x in r[3:6]]
                    bruto = round(sum(x or 0 for x in partes), 2) if partes[0] is not None else None
                    out.append({"nome": r[1], "cargo": r[2], "bruto": bruto, "liquido": r[7]})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao()
    base = relatorios(orgao.get("link"))

    def buscar(ano: int, mes: int):
        q = {"mes": f"{mes:02d}", "ano": ano}
        out = []
        for lot in lotacoes(s.texto(f"{base}csv_folha.php?{urllib.parse.urlencode({'lotacao': '', **q})}")):
            st, tipo, corpo = s.pedir(f"{base}pdf_folha_lot.php?{urllib.parse.urlencode({'lotacao': lot, **q})}")
            if st >= 400 or not corpo.startswith(b"%PDF"):
                raise ConnectionError(f"{base}pdf_folha_lot.php ({lot}, {mes:02d}/{ano}): {st} {tipo}")
            out += linhas_do_pdf(corpo)
        return out

    return percorrer(orgao, EMPRESA, base + "pdf_folha_lot.php", meses, buscar)
