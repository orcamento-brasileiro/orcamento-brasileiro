"""Robô da transparência da SimWeb (`<órgão>.simweb.srv.br/transparencia/folhapagamento`), ASP.NET MVC com Kendo UI.

Achado em 06/12/2026 na Câmara de Ribeira do Pombal (BA), cujo site (Portal IOP) mostra a página numa moldura. Sem
captcha nem login. Como a página faz:
1. `GET /transparencia/folhapagamento` abre a sessão (cookie); sem ela a consulta devolve erro.
2. `GET /Transparencia/PreencheComboTipoServidor` lista os regimes (`[{IdTipoServidor, NomeTipoServidor}]`; "AGENTE
   POLÍTICO" é o dos eleitos).
3. `POST /Transparencia/ListaTransparencia` com {modo: "folha", nomeFuncionario, idTipoServidor, mes, ano} devolve as
   linhas da tabela (HTML): matrícula, nome, cargo, admissão, regime, centro de custo, carga horária, salário,
   provento, desconto, IRRF/INSS e líquido. Mês sem folha volta sem linhas.
O robô pede só o regime de agente político (todos, se o portal não tiver esse regime). "Provento" vira o bruto e
"Líquido" o líquido. A tabela não mostra CPF; a matrícula e a admissão não são guardadas.

O mês mistura folhas sem dizer qual é qual: o adiantamento do 13º (junho, novembro) vem com "Salário" 0,00 e sai; em
dezembro o 13º vem com o mesmo salário e o mesmo provento da folha mensal, e só o desconto muda. Quando sobra mais de
uma linha da pessoa no mês, fica uma: com o mesmo bruto, o líquido fica vazio (não se sabe qual é o da folha mensal);
com brutos diferentes, a de provento igual ao salário.
"""

from __future__ import annotations

import html
import json
import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("simweb",)
COLUNAS = ["matricula", "nome", "cargo", "admissao", "regime", "centro", "carga", "salario", "bruto", "desconto",
           "irrf", "liquido"]


def raiz(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link!r}")
    return f"{u.scheme or 'https'}://{u.netloc}"


def ler(pagina: str) -> list[dict]:
    out = []
    for tr in re.findall(r"<tr>(.*?)</tr>", pagina, re.S):
        c = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", x))).strip()
             for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(c) == len(COLUNAS):
            r = dict(zip(COLUNAS, c))
            out.append({"nome": r["nome"], "cargo": r["cargo"], "bruto": r["bruto"], "liquido": r["liquido"],
                        "situacao": r["regime"], "salario": r["salario"]})
    return out


def uma_por_pessoa(regs: list[dict]) -> list[dict]:
    """Uma linha por pessoa no mês (ver o começo do arquivo)."""
    grupos: dict[tuple, list[dict]] = {}
    for r in regs:
        grupos.setdefault((r["nome"], r["cargo"]), []).append(r)
    out = []
    for g in grupos.values():
        g = [r for r in g if num(r["salario"])] or g
        if len(g) > 1:
            if len({num(r["bruto"]) for r in g}) == 1:
                g = [{**g[0], "liquido": None}]
            else:
                g = [next((r for r in g if num(r["bruto"]) == num(r["salario"])), g[0])]
        out.append({k: v for k, v in g[0].items() if k != "salario"})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    base = raiz(orgao.get("link"))
    s = s or Sessao(pausa=0.6, tempo=60)
    s.texto(base + "/transparencia/folhapagamento")
    try:
        regimes = json.loads(s.texto(base + "/Transparencia/PreencheComboTipoServidor") or "[]")
    except ValueError:
        raise SemConsulta(f"{base}: a lista de regimes não veio (não é o portal da SimWeb?)") from None
    politico = next((str(r["IdTipoServidor"]) for r in regimes
                     if "POLITIC" in sem_acento(r.get("NomeTipoServidor") or "")), "")

    def buscar(ano: int, mes: int) -> list[dict]:
        regs = ler(s.texto(base + "/Transparencia/ListaTransparencia",
                           {"modo": "folha", "nomeFuncionario": "", "idTipoServidor": politico, "mes": mes,
                            "ano": ano}))
        return uma_por_pessoa(regs)

    linhas, resumo = percorrer(orgao, EMPRESAS[0], base + "/transparencia/folhapagamento", meses, buscar, hoje=hoje)
    return linhas, {**resumo, "consulta": resumo["consulta"] + (" (agente político)" if politico else " (todos)")}
