"""Robô do portal DRH Transparência (drhtransparencia.com.br, "Remuneratu$"), achado em 05/12/2026 na Prefeitura de
Capanema (PA).

Sem captcha nem login: `POST /src/remuneracao_servidor_dao.php` com ac=consultar_remuneracao_servidor, pr=tabela,
un=<unidade>, nr_ano, nr_mes (dois dígitos), nr_par=0 e filtros vazios devolve a folha do mês inteira (1,4 MB):
"Nome: … Vínculo: … Cargo/Função: … Admissão … CH … Dias Trab.: 30 <base> <remuneração> <descontos> <líquido>
<situação>". Sem CPF. A unidade (`un`) é um número; o link do PNTP traz um código (`?un=<hash>`) que a página
inicial troca pelo número. Em 05/12/2026 Capanema só tinha publicado até 03/2025.
"""

from __future__ import annotations

import re
import urllib.parse

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer
from ._tabela import texto

EMPRESAS = ("outra:drhtransparencia.com.br",)
RAIZ = "http://www.drhtransparencia.com.br/"
UNIDADES = {"d5215023c7e116864efd4f4965fe6b91": "15062",   # Capanema
            "09ee0d0176bfd7a94b7cb9a926ab74cc": "15023"}   # Câmara de Ananindeua (o número só aparece num onclick)
VALOR = r"(\d{1,3}(?:\.\d{3})*,\d{2})"
PESSOA = re.compile(r"Nome:\s*(.*?)\s+V[ií]nculo:\s*(.*?)\s+Cargo/Fun[cç][aã]o:\s*(.*?)\s+U\.O\.:.*?Dias Trab\.:\s*\d+\s+"
                    + VALOR + r"\s+" + VALOR + r"\s+" + VALOR + r"\s+" + VALOR)


def unidade(link: str, s: Sessao) -> str:
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(link or "").query)
    un = (q.get("un") or [""])[0]
    if re.fullmatch(r"\d+", un):
        return un
    if un in UNIDADES:
        return UNIDADES[un]
    m = re.search(r"""['"]?un['"]?\s*[:=]\s*['"]?(\d{3,})""", s.texto(link))
    if not m:
        raise SemConsulta(f"não achei o número da unidade no DRH Transparência: {link}")
    return m.group(1)


def ler(pagina: str) -> list[dict]:
    return [{"nome": m.group(1), "cargo": m.group(3), "bruto": m.group(5), "liquido": m.group(7),
             "situacao": m.group(2)} for m in PESSOA.finditer(texto(pagina))]


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=2, tempo=180)
    un = unidade(orgao["link"], s)
    url = RAIZ + "src/remuneracao_servidor_dao.php"
    return percorrer(orgao, "outra:drhtransparencia.com.br", RAIZ + f"principal.php (unidade {un})", meses,
                     lambda a, m: ler(s.texto(url, {"ac": "consultar_remuneracao_servidor", "pr": "tabela", "un": un,
                                                     "nr_ano": a, "nr_mes": f"{m:02d}", "nr_par": "0", "id_vin": "",
                                                     "id_fun": "", "estag": ""})), volta=30)
