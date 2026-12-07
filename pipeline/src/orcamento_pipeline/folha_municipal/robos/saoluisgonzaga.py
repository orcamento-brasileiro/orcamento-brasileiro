"""Robô do site próprio da Prefeitura de São Luís Gonzaga do Maranhão: www.saoluisgonzaga.ma.gov.br/pessoal.
Achado em 06/12/2026 (o PNTP o pôs na família "ADTR Cloud", de antes da troca de site).

Sem captcha nem login. A página `/pessoal` tem um formulário (POST para ela mesma) com `ano`, `mes` (1 a 12) e `s`
(busca por nome ou cargo). A resposta é a tabela do mês com Mat., Nome, CPF (mascarado; o robô não guarda), Cargo,
Lotação, Admissão, CH, Competência ("9/2026"), Bruto, Descontos e Líquido (as linhas de dados vêm sem a célula do
CPF, uma a menos que o cabeçalho). O robô busca `s=PREFEITO`, que traz o
prefeito e o vice ("VICE PREFEITO"); só fica a linha da competência pedida. A folha da Câmara não está neste site.
"""

from __future__ import annotations

import html as html_mod
import re
from datetime import date

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("saoluisgonzaga",)
URL = "https://www.saoluisgonzaga.ma.gov.br/pessoal"


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def anos(pagina: str) -> set[int]:
    sel = re.search(r'<select name="ano".*?</select>', pagina, re.S | re.I)
    return {int(x) for x in re.findall(r'value="(\d{4})"', sel.group(0))} if sel else set()


def ler(pagina: str, ano: int, mes: int) -> list[dict]:
    cab, out = None, []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S | re.I):
        cels = [_texto(x) for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S | re.I)]
        if cab is None:
            if "Nome" in cels and "Liquido" in cels:
                cab = [sem_acento(c).upper() for c in cels]
            continue
        sem_cpf = [k for k in cab if k != "CPF"]
        if len(cels) == len(cab):
            r = {k: v for k, v in zip(cab, cels) if k != "CPF"}
        elif len(cels) == len(sem_cpf):   # a linha de dados vem sem a célula do CPF
            r = dict(zip(sem_cpf, cels))
        else:
            continue
        if r.get("COMPETENCIA") != f"{mes}/{ano}":
            continue
        out.append({"nome": r.get("NOME", ""), "cargo": r.get("CARGO", ""), "bruto": r.get("BRUTO"),
                    "liquido": r.get("LIQUIDO")})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o site da Prefeitura de São Luís Gonzaga do Maranhão não tem a folha da Câmara")
    s = s or Sessao(pausa=0.5, tempo=60)
    primeira = s.texto(URL)
    publicados = anos(primeira)
    if not publicados:
        raise SemConsulta(f"sem o formulário da folha em {URL}")

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in publicados:
            return []
        return ler(s.texto(URL, {"ano": str(ano), "mes": str(mes), "s": "PREFEITO"}, cabecalhos={"Referer": URL}),
                   ano, mes)

    return percorrer(orgao, "saoluisgonzaga", URL, meses, buscar, hoje=hoje)
