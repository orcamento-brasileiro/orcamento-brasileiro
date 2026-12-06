"""Robô do portal da transparência GestorGov (prefeituras de Roraima), visto em 06/12/2026 em Caracaraí e Iracema:
`portal.<cidade>.rr.gov.br/recursos-humanos/servidores-e-remuneracao`.

Sem captcha nem login para ler a página:
1. `GET <link>?s=<trecho>` lista os servidores cujo nome ou cargo contém o trecho (servidor, matrícula, situação,
   lotação, cargo, vínculo), cada linha com o id do servidor (`<tr data-id>`);
2. `GET <link>/<id>` é a página do servidor: traz os meses publicados e, já aberto, o mês mais recente, com
   "Remuneração Bruta", "Deduções" e "Remuneração Líquida" de cada base de cálculo ("calculo mensal", "adiantamento 13°
   salario"...).
Os outros meses só abrem por um POST ajax (`servidor-remuneracao`) que leva o token CSRF da sessão; o robô não faz
esse POST. Por isso cada servidor entra só com o mês que a página dele mostra sozinha (o mais recente dele), e só a
base "calculo mensal".

A página do servidor não mostra o CPF.
"""

from __future__ import annotations

import html as html_lib
import re
import urllib.parse

from datetime import date

from ..comum import SemConsulta, mandato, sem_acento
from ._mensal import DO_ORGAO, Sessao, num, percorrer

EMPRESAS = ("gestorgov",)
TERMOS = {"prefeitura": ("PREFEIT",), "camara": ("VEREAD", "PRESIDENTE")}
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]


def _limpa(s: str) -> str:
    return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def base_do_link(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc or "servidores-e-remuneracao" not in u.path:
        raise SemConsulta(f"o link não é a página de servidores do GestorGov: {link}")
    return f"{u.scheme or 'https'}://{u.netloc}{u.path.rstrip('/')}"


def ler_lista(html: str) -> list[dict]:
    out = []
    for i, corpo in re.findall(r'<tr data-id="(\d+)"[^>]*>(.*?)</tr>', html, re.S):
        c = [_limpa(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", corpo, re.S)]
        if len(c) >= 6:
            out.append({"id": i, "nome": c[0], "situacao": c[2], "lotacao": c[3], "cargo": c[4], "vinculo": c[5]})
    return out


def ler_servidor(html: str) -> tuple[tuple[int, int] | None, float | None, float | None]:
    """(ano, mês) aberto na página e bruto e líquido da base "calculo mensal" (ou da primeira, se não houver)."""
    txt = _limpa(re.sub(r"(?s)<script.*?</script>|<style.*?</style>", "", html))
    m = re.search(r"M[êe]s de Refer[êe]ncia:\s*([A-ZÇÃ]+)\s*/\s*(\d{4})", txt, re.I)
    comp = None
    if m and sem_acento(m.group(1)).upper() in MESES:
        comp = (int(m.group(2)), MESES.index(sem_acento(m.group(1)).upper()) + 1)
    blocos = re.findall(r"Base de C[áa]lculo\s+(.*?)\s+Remunera[çc][ãa]o Bruta\s+R\$\s*([\d.,]+)\s+Dedu[çc][õo]es\s+"
                        r"R\$\s*([\d.,]+)\s+Remunera[çc][ãa]o L[íi]quida\s+R\$\s*([\d.,]+)", txt, re.I)
    if not blocos:
        return comp, None, None
    b = next((x for x in blocos if "MENSAL" in sem_acento(x[0]).upper()), blocos[0])
    return comp, num(b[1]), num(b[3])


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    base = base_do_link(orgao.get("link", ""))
    s = s or Sessao(pausa=0.6, tempo=60)

    def abrir(url: str) -> str:
        st, _, corpo = s.pedir(url)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return corpo.decode("utf-8", "replace")

    pessoas = {}
    for termo in TERMOS[orgao["orgao"]]:
        for p in ler_lista(abrir(base + "?" + urllib.parse.urlencode({"s": termo}))):
            if mandato(p["cargo"]) in DO_ORGAO[orgao["orgao"]]:
                pessoas[p["id"]] = p
    por_mes: dict[tuple[int, int], list[dict]] = {}
    for p in pessoas.values():
        comp, bruto, liquido = ler_servidor(abrir(f"{base}/{p['id']}"))
        if comp and (bruto is not None or liquido is not None):
            por_mes.setdefault(comp, []).append({"nome": p["nome"], "cargo": p["cargo"], "bruto": bruto,
                                                 "liquido": liquido, "situacao": p["situacao"]})
    if not pessoas:
        # a lista existe, mas ninguém com cargo de mandato: o mês mais recente do portal marca que há folha
        lista = ler_lista(abrir(base))
        if not lista:
            raise SemConsulta("a página de servidores do GestorGov não lista ninguém")
        comp, _, _ = ler_servidor(abrir(f"{base}/{lista[0]['id']}"))
        if comp:
            por_mes[comp] = [{"nome": "", "cargo": ""}]
    return percorrer(orgao, "gestorgov", base, meses, lambda a, m: por_mes.get((a, m), []), hoje=hoje)
