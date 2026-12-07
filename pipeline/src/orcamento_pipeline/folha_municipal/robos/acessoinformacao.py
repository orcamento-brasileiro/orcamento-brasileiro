"""Robô do portal "Acesso à Informação" (WordPress, acessoinformacao.com.br e .org.br), achado em 05/12/2026 nas
Prefeituras de Jacobina, Itapetinga e Rio Real (BA).

A página "Folha de Pessoal" lê um pedaço de HTML, sem captcha nem login:
`<base>/wp-includes/ExternalApps/FolhaPagamentos/data.php?_f[search]=1&_f[funcao]=PREFEIT&_f[mes_referencia]=10
&_f[ano_referencia]=2026` (a base é `https://<host>/<uf>/<cidade>`). O filtro de cargo é por trecho ("PREFEIT" traz o
prefeito e o vice); a tabela tem Funcionário, Cargo, Lotação, Mês de Referência, Salário Bruto, Previdência e
Salário Líquido, em páginas (`page=N`). O mesmo WordPress está também no domínio do próprio órgão (Câmaras de
Macajuba, Laje e Aratuípe, Prefeitura de Tucano...), com o `data.php` na raiz do site. Embaixo de cada linha há um bloco escondido com parte do CPF, vínculo e
admissão: o robô não lê esse bloco.
"""

from __future__ import annotations

import html
import re
import urllib.parse

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:acessoinformacao.com.br", "outra:acessoinformacao.org.br")
BUSCA = {"prefeitura": "PREFEIT", "camara": "VEREAD"}
ABREV = ["JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"]


def base(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    partes = [p for p in u.path.split("/") if p]
    if re.fullmatch(r"(www\.)?acessoinformacao\.(com|org)\.br", u.netloc):
        if len(partes) < 2:
            raise SemConsulta(f"o link não é do portal Acesso à Informação: {link}")
        return f"{u.scheme}://{u.netloc}/{partes[0]}/{partes[1]}"
    if not u.netloc:
        raise SemConsulta(f"o link não é do portal Acesso à Informação: {link}")
    # o mesmo WordPress no domínio do órgão (camaramacajuba.ba.gov.br, acessoainformacao.tucano.ba.gov.br...)
    return f"{u.scheme or 'https'}://{u.netloc}"


def ler(pagina: str) -> list[dict]:
    out = []
    # as linhas de dados são `<tr>` sem atributo; o bloco escondido (com parte do CPF) é `<tr class="show-details_N">`
    for tr in re.findall(r"<tr>(.*?)</tr>", pagina.split("<tbody>", 1)[-1], re.S):
        if "colspan" in tr:
            continue
        c = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip()
             for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(c) >= 8:
            out.append({"nome": c[1], "cargo": c[2], "bruto": c[5], "liquido": c[7], "ref": c[4]})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    b = base(orgao["link"])
    s = s or Sessao()
    url = b + "/wp-includes/ExternalApps/FolhaPagamentos/data.php"

    def buscar(ano, mes):
        out, page = [], 1
        while page <= 10:
            q = {"_f[search]": "1", "_f[funcao]": BUSCA[orgao["orgao"]], "_f[mes_referencia]": str(mes),
                 "_f[ano_referencia]": str(ano)}
            if page > 1:
                q["page"] = str(page)
            st, _, corpo = s.pedir(url + "?" + urllib.parse.urlencode(q))
            if st == 404:
                raise SemConsulta(f"sem a consulta da folha em {url}")
            if st >= 400:
                raise ConnectionError(f"{url}: {st}")
            # sem o mês pedido, o portal mostra o último publicado: fica só o que é do mês
            regs = [r for r in ler(corpo.decode("utf-8", "replace"))
                    if r["ref"].upper().startswith(f"{ABREV[mes - 1]}/{ano}")]
            novos = [r for r in regs if r not in out]
            if not novos:
                break
            out += novos
            page += 1
        return out

    return percorrer(orgao, orgao.get("empresa") or EMPRESAS[0], url, meses, buscar)
