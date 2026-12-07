"""Robô do portal `transparencia.<cidade>.al.gov.br/index.php?route=servidores` (PHP, tema "Ynex"), de prefeituras de
Alagoas (Olho d'Água do Casado, Porto Calvo).

A folha mensal é uma página HTML só, sem captcha nem login: `index.php?route=servidores&token=<t>&ano=AAAA&mes=MM`
(o token é fixo e vem escrito no JavaScript da própria página, na função `atualizar()` que o select de mês chama).
A tabela tem Matrícula, Nome, Cargo, Bruto, Desconto e Líquido, todos os servidores do mês numa página; um mês sem
folha vem com a tabela vazia. O robô anda do mês atual para trás (`_mensal.percorrer`) e fica com PREFEITO e
VICE-PREFEITO (`comum.mandato`). Em Porto Calvo a folha publicada só tem parte dos servidores efetivos, sem o prefeito.
"""

from __future__ import annotations

import html
import re
from datetime import date
from urllib.parse import urlsplit

from ..comum import Linha, SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("routeal",)
_TR = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S)
_TD = re.compile(r"<td\b[^>]*>(.*?)</td>", re.S)
_TOKEN = re.compile(r"route=servidores&token=([A-Za-z0-9]+)")


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def linhas(pagina: str) -> list[dict]:
    out = []
    for tr in _TR.findall(pagina or ""):
        c = [_texto(x) for x in _TD.findall(tr)]
        if len(c) >= 6:
            out.append({"nome": c[1], "cargo": c[2], "bruto": c[3], "liquido": c[5]})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    if orgao["orgao"] != "prefeitura":
        raise SemConsulta("este portal é o da prefeitura; a folha da Câmara não está nele")
    s = s or Sessao(tempo=60)
    u = urlsplit(orgao.get("link") or "")
    if not u.netloc:
        raise SemConsulta(f"órgão sem endereço: {orgao.get('link')!r}")
    raiz = f"https://{u.netloc}/index.php"
    primeira = s.texto(f"{raiz}?route=servidores")
    tk = _TOKEN.search(primeira)
    if not tk:
        raise SemConsulta(f"{raiz}?route=servidores não tem a folha de servidores")
    base = f"{raiz}?route=servidores&token={tk.group(1)}"

    def buscar(a: int, m: int) -> list[dict]:
        return linhas(s.texto(f"{base}&ano={a}&mes={m:02d}"))

    return percorrer(orgao, "routeal", base, meses, buscar, hoje=hoje)
