"""Robô do portal da transparência em ASP.NET WebForms hospedado em 200.98.169.8 (Câmaras paulistas: Porto Feliz,
Bom Jesus dos Perdões, Joanópolis, Cesário Lange...). O nome vem da página da folha, `Web_SFUNCIONARIOS.aspx`.

Cada órgão é um número: `http://200.98.169.8/transparencia/HOME.aspx?id=<n>` (Cesário Lange está na versão
`transparencia_v1`). A primeira página põe a sessão no caminho (`/transparencia/(S(<sessão>))/HOME.aspx?id=12`), e a
página "Folha de Pagamento" (`Web_SFUNCIONARIOS.aspx`) é um formulário sem captcha nem login:
- `TB_Dat_ini` = mês de referência ("10/2026"), `decimo` = `RB_Folha` (folha mensal) ou `RB_Decimo`;
- `DDL_Cargo` = um cargo da lista (ou "Sem Filtro");
- o botão de imagem `BT_Busca` (manda `BT_Busca.x` e `.y`).
A resposta traz a tabela `GV_Salario`, cujas colunas mudam de um órgão para outro (Porto Feliz mostra as verbas e
"Total Bruto"/"Total Liquido"; Bom Jesus dos Perdões, "Proventos" e "Liquido"; Joanópolis não mostra o nome). Mês sem
folha volta "Nenhum Registro Encontrado".

O robô pede, mês a mês, só os cargos de mandato da lista (VEREADOR, PRESIDENTE DA CAMARA...). Sem a coluna do nome, o
órgão fica `SemConsulta`.
"""

from __future__ import annotations

import html
import re
import urllib.error
import urllib.parse
import urllib.request

from ..comum import UA, SemConsulta, mandato, sem_acento
from ._mensal import DO_ORGAO, Sessao, num, percorrer
from ._tabela import texto

EMPRESAS = ("sfuncionarios",)
P = "ctl00$ContentPlaceHolder1$"
_ESCONDIDO = re.compile(r'<input[^>]*type="hidden"[^>]*name="([^"]+)"[^>]*value="([^"]*)"', re.I)


def escondidos(pagina: str) -> dict:
    return {n: html.unescape(v) for n, v in _ESCONDIDO.findall(pagina)}


def cargos(pagina: str) -> list[str]:
    m = re.search(r'name="[^"]*DDL_Cargo"[^>]*>(.*?)</select>', pagina, re.S | re.I)
    return [html.unescape(v) for v in re.findall(r'<option[^>]*value="([^"]*)"', m.group(1))] if m else []


def nome_do_orgao(pagina: str) -> str:
    m = re.search(r"(C[âa]mara Municipal d[aeo]s?\s[^<]+|Prefeitura Municipal d[aeo]s?\s[^<]+)", pagina)
    return texto(m.group(1)) if m else ""


def tabela(pagina: str) -> list[dict]:
    """As linhas da `GV_Salario` como {coluna: valor}; [] se não houver registro."""
    m = re.search(r'id="[^"]*GV_Salario"[^>]*>(.*?)</table>', pagina, re.S | re.I)
    if not m:
        return []
    linhas = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(1), re.S | re.I):
        cel = [texto(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, re.S | re.I)]
        linhas.append(cel)
    if len(linhas) < 2:
        return []
    cab = [sem_acento(c) for c in linhas[0]]
    return [dict(zip(cab, c)) for c in linhas[1:] if len(c) >= len(cab) - 1]


def registro(r: dict) -> dict:
    def col(*nomes):
        for n in nomes:
            if n in r:
                return r[n]
        return None
    return {"nome": col("NOME") or "", "cargo": col("CARGO") or "", "bruto": num(col("TOTAL BRUTO", "PROVENTOS")),
            "liquido": num(col("TOTAL LIQUIDO", "LIQUIDO")), "situacao": col("REGIME") or ""}


def entrada(link: str) -> tuple[str, str]:
    """(pasta do portal, número do órgão) do link: http://200.98.169.8/transparencia/HOME.aspx?id=12."""
    u = urllib.parse.urlsplit(link or "")
    n = (urllib.parse.parse_qs(u.query).get("id") or [""])[0]
    m = re.match(r"(/[^/(]+)", u.path or "")
    if not (u.netloc and n and m):
        raise SemConsulta(f"o link não diz o portal e o número do órgão (HOME.aspx?id=N): {link}")
    return f"{u.scheme or 'http'}://{u.netloc}{m.group(1)}", n


def abrir(url: str, tempo: int = 60) -> tuple[str, str]:
    """(endereço final, página): a primeira página redireciona para o caminho com a sessão."""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=tempo) as r:
            return r.geturl(), r.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise ConnectionError(f"{url}: {e}") from None


def coletar(orgao: dict, meses: int, s: Sessao | None = None, abrir_=abrir) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    pasta, n = entrada(orgao.get("link") or "")
    final, inicio = abrir_(f"{pasta}/HOME.aspx?id={n}")
    quem = nome_do_orgao(inicio)
    if quem and sem_acento(orgao["municipio"]) not in sem_acento(quem):
        raise SemConsulta(f"o número {n} do portal é de outro órgão ({quem})")
    url = final.rsplit("/", 1)[0] + "/Web_SFUNCIONARIOS.aspx"   # .../transparencia/(S(<sessão>))/...
    pagina = s.texto(url)
    quero = DO_ORGAO[orgao["orgao"]]
    alvo = [c for c in cargos(pagina) if mandato(c) in quero]
    if not alvo:
        raise SemConsulta(f"a lista de cargos da folha não tem cargo de mandato ({url})")
    estado = {"pagina": pagina}

    def buscar(ano, mes):
        out = []
        for c in alvo:
            f = escondidos(estado["pagina"])
            f.update({P + "TB_Dat_ini": f"{mes:02d}/{ano}", P + "decimo": "RB_Folha", P + "DDL_Cargo": c,
                      P + "BT_Busca.x": "10", P + "BT_Busca.y": "10"})
            estado["pagina"] = s.texto(url, f)
            regs = tabela(estado["pagina"])
            if regs and "NOME" not in regs[0]:
                raise SemConsulta(f"a folha mostra cargo e valores, mas não o nome ({url})")
            out += [registro(r) for r in regs]
        return out

    linhas, resumo = percorrer(orgao, "sfuncionarios", f"{pasta}/HOME.aspx?id={n}", meses, buscar)
    return linhas, resumo
