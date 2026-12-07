"""Robô do site próprio da Prefeitura de Luís Domingues (MA): www.luisdomingues.ma.gov.br/Transparencia/RH/folha.
Achado em 06/12/2026 (o PNTP o pôs na família "LJC"). O reCAPTCHA é só carregado na página: não guarda a consulta.

A página monta a tabela com `Dados/dadosfolha.php` (relativo a /Transparencia/RH/), um JSON aberto com uma linha por
mês: [ano, órgão, mês por extenso, data, arquivo]. O arquivo é o PDF da folha geral do mês ("FOLHA ABRIL 2026.pdf",
~35 páginas), em `administrador.luisdomingues.ma.gov.br/uploads/dcasp/<arquivo>`. O PDF ("Relatório Portal da
Transparência") traz por pessoa matrícula, admissão, CPF (mascarado), nome, cargo, função, lotação, vínculo, CH,
proventos, descontos e líquido, numa linha só. O texto do cargo sai embaralhado na extração ("SPARNETFAERITIOA"),
então o robô acha o prefeito e o vice pelo nome idêntico ao do TSE (eleitos de 2024) e pelo vínculo "eletivo";
os três últimos números da linha são proventos, descontos e líquido. O PDF é lido só na memória e não é guardado.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta, eleitos_2024, so_letras
from ._mensal import Sessao, percorrer
from .cidadaopi import MESES, texto_pdf

EMPRESAS = ("luisdomingues",)
PAGINA = "https://www.luisdomingues.ma.gov.br/Transparencia/RH/folha"
DADOS = "https://www.luisdomingues.ma.gov.br/Transparencia/RH/Dados/dadosfolha.php"
PDFS = "http://administrador.luisdomingues.ma.gov.br/uploads/dcasp/"
VALOR = r"[\d.]+,\d{2}"


def meses_publicados(dados: list) -> dict[tuple[int, int], str]:
    out = {}
    for r in dados:
        if len(r) < 5 or not r[4]:
            continue
        mes = MESES.get(so_letras(str(r[2])))
        if mes and str(r[0]).isdigit() and "PREFEITURA" in so_letras(str(r[1])):
            out.setdefault((int(r[0]), mes), str(r[4]))
    return out


def ler(texto: str, eleitos: list[tuple[str, str]]) -> list[dict]:
    """As linhas do prefeito e do vice: nome idêntico ao do TSE, vínculo eletivo, os três últimos valores."""
    out = []
    for linha in texto.split("\n"):
        chave = so_letras(linha)
        if "ELETIVO" not in chave:
            continue
        for cargo, nome in eleitos:
            if f" {nome} " not in f" {chave} ":
                continue
            v = re.findall(VALOR, linha)
            if len(v) >= 3:
                out.append({"nome": nome, "cargo": f"{cargo} (pelo nome, TSE 2024)", "bruto": v[-3], "liquido": v[-1]})
            break
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o site da Prefeitura de Luís Domingues não tem a folha da Câmara")
    eleitos = [(c, so_letras(n)) for c, n in eleitos_2024(orgao["uf"], orgao["municipio"])
               if c in ("PREFEITO", "VICE-PREFEITO")]
    if not eleitos:
        raise SemConsulta("o cargo sai embaralhado no PDF e não há prefeito e vice de 2024 (TSE) para achar pelo nome")
    s = s or Sessao(pausa=0.5, tempo=90)
    st, _, corpo = s.pedir(DADOS, cabecalhos={"Referer": PAGINA, "X-Requested-With": "XMLHttpRequest"})
    if st >= 400:
        raise ConnectionError(f"{DADOS}: {st}")
    d = json.loads(corpo)
    publicados = meses_publicados(d.get("data") if isinstance(d, dict) else d)
    if not publicados:
        raise SemConsulta("a lista de folhas mensais (PDF) está vazia")

    def buscar(ano: int, mes: int) -> list[dict]:
        arq = publicados.get((ano, mes))
        if not arq:
            return []
        st, _, pdf = s.pedir(PDFS + urllib.parse.quote(arq))
        if st >= 400 or not pdf.startswith(b"%PDF"):
            return []
        return ler(texto_pdf(pdf), eleitos) or [{"nome": "", "cargo": ""}]

    return percorrer(orgao, "luisdomingues", PAGINA, meses, buscar, hoje=hoje)
