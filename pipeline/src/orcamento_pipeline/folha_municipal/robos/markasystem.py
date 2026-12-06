"""Robô da Marka System (markasystem.com.br/transparencia/<órgão>): Câmaras de Alagoas.

A página do órgão é um formulário ASP.NET WebForms com uma grade DevExpress, "Folha de Pagamento dos Servidores":
secretaria, servidor, CPF (mascarado), cargo, admissão e remuneração. Sem captcha nem login.
- A lista "Mês/Ano" (`ctl00$Content$cbMes`) traz os meses publicados como itens "AGOSTO/2026" (valor "08/2026", no
  campo oculto `Content_cbMes_VI`). A página abre no mês mais recente.
- O botão "CSV" (`ctl00$Content$btnCSV`) é um postback com os campos ocultos da página (`__VIEWSTATE`,
  `__EVENTVALIDATION`...) e o mês escolhido; a resposta é o CSV do mês inteiro (separado por ";", em Windows-1252):
  Secretaria;Servidor;CPF;Cargo;Admissão;Remuneração. O CSV evita a paginação da grade (50 por página).
Do CSV o robô lê só servidor, cargo e remuneração (a coluna do CPF é pulada). A remuneração vira o bruto; o
portal não mostra o líquido.
"""

from __future__ import annotations

import csv
import html
import io
import re
from datetime import date
from urllib.parse import urlsplit

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:markasystem.com.br",)
EMPRESA = "markasystem"
MESES = ["JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]


def campos_ocultos(pagina: str) -> dict:
    out = {}
    for m in re.finditer(r'<input[^>]*type="hidden"[^>]*>', pagina):
        n = re.search(r'name="([^"]+)"', m.group(0))
        v = re.search(r'value="([^"]*)"', m.group(0))
        if n:
            out[n.group(1)] = html.unescape(v.group(1)) if v else ""
    return out


def meses_publicados(pagina: str) -> set[tuple[int, int]]:
    out = set()
    for nome, ano in re.findall(r"\b([A-ZÇ]+)/(20\d\d)\b", pagina):
        if nome in MESES:
            out.add((int(ano), MESES.index(nome) + 1))
    return out


def ler_csv(corpo: bytes) -> list[dict]:
    texto = corpo.decode("cp1252", "replace").lstrip("﻿")
    linhas = list(csv.reader(io.StringIO(texto), delimiter=";"))
    if not linhas or len(linhas[0]) < 6 or "Servidor" not in linhas[0][1]:
        raise SemConsulta("a exportação CSV não veio no formato esperado (Secretaria;Servidor;CPF;Cargo;...)")
    # colunas pelo cabeçalho: Secretaria;Servidor;CPF (não lido);Cargo;Admissão;Remuneração ou, na Prefeitura de
    # Junqueiro, Secretaria;Servidor;CPF;Função;Carga Horária;Admissão;Lotação;Remuneração
    cab = [sem_acento(c).strip().upper() for c in linhas[0]]
    cargo = next((i for i, c in enumerate(cab) if c in ("CARGO", "FUNCAO")), 3)
    bruto = next((i for i, c in enumerate(cab) if c.startswith("REMUNERA")), 5)
    n = max(cargo, bruto) + 1
    return [{"nome": x[1], "cargo": x[cargo], "bruto": x[bruto], "liquido": None} for x in linhas[1:] if len(x) >= n]


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple:
    p = urlsplit(orgao["link"])
    if "markasystem.com.br" not in p.netloc:
        raise SemConsulta(f"link fora da Marka System: {orgao['link']}")
    url = f"https://{p.netloc}{p.path}"
    s = s or Sessao(tempo=60)
    pagina = s.texto(url)
    publicados = meses_publicados(pagina)
    if "ctl00$Content$btnCSV" not in pagina or not publicados:
        raise SemConsulta(f"{url} não tem a folha com a exportação CSV")

    def buscar(ano: int, mes: int):
        if (ano, mes) not in publicados:
            return []
        f = campos_ocultos(pagina) | {"ctl00$Content$cbMes": f"{MESES[mes - 1]}/{ano}",
                                      "Content_cbMes_VI": f"{mes:02d}/{ano}", "ctl00$Content$btnCSV": "CSV"}
        st, tipo, corpo = s.pedir(url, f)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        if "csv" not in tipo.lower() and b";" not in corpo[:200]:
            raise SemConsulta("o botão CSV não devolveu o arquivo")
        return ler_csv(corpo)

    return percorrer(orgao, EMPRESA, url, meses, buscar, hoje=hoje)
