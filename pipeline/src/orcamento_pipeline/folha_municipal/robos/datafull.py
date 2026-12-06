"""Robô do portal da transparência da DATAFull Tecnologia (Rondônia), visto em 06/12/2026 em prefeituras e Câmaras de RO
(`<host do órgão>/servidores/...`, com os arquivos em web12/web20.datafull.com.br).

Sem captcha nem login. Toda página vem com o HTML em base64 numa variável `motherboard`, que o próprio navegador
decodifica (`document.write(unescape(atob(...)))`) para qualquer visitante; o robô faz o mesmo para ler a página.
Há dois sabores, e o robô tenta os dois:

1. "portal" (Câmaras de Alto Paraíso e Ariquemes): `GET /servidores/todos/` traz o formulário `portal` com a entidade
   (`orgao`) e o mês (`n_mesano`, AAAAMM, só os publicados). `POST` no mesmo endereço com `acao=todos` e
   `busca=TODOS` devolve a tabela de servidores ativos do mês: Matrícula, Nome, Cargo, Lotação, Local de Trabalho,
   Admissão, Jornadas e Proventos. Só um GET no endereço, sem o POST, responde "Error ao carregar o sistema!".
2. "formulario" (prefeituras de Alvorada D'Oeste, Costa Marques e Monte Negro, Câmara de Monte Negro):
   `GET /servidores/tipo/ativos/` traz o formulário com `orgao` (prefeitura, saude...) e `n_mesano` (o texto "MM/AAAA"
   em hexadecimal). `POST` com `acao=consultar` e `tipo=ativos` devolve uma página com o endereço do resultado
   (`var datafull = ".../servidores/resultado/<código>/"`), um JSON {"data": [[matrícula, nome, admissão, cargo,
   entidade, lotação, jornada, quantidade de proventos, total dos proventos], ...]}.

O valor é o total dos proventos do mês (bruto); a consulta não traz o líquido. O CPF não aparece nas listas (só no
detalhe de cada servidor, que o robô não abre).
"""

from __future__ import annotations

import base64
import html as html_mod
import json
import re
import urllib.parse

from datetime import date

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("datafull",)
_MOTHERBOARD = re.compile(r'var motherboard = "([A-Za-z0-9+/=]+)"')


def _texto(corpo: bytes) -> str:
    try:
        return corpo.decode("utf-8")
    except UnicodeDecodeError:
        return corpo.decode("latin-1")


def pagina(corpo: bytes) -> str:
    """O HTML que o navegador mostra: o de `motherboard`, decodificado, ou a própria resposta."""
    s = _texto(corpo)
    m = _MOTHERBOARD.search(s)
    if not m:
        return s
    bruto = base64.b64decode(m.group(1)).decode("latin-1")
    try:
        return urllib.parse.unquote(bruto, encoding="utf-8", errors="strict")
    except UnicodeDecodeError:
        return urllib.parse.unquote(bruto, encoding="latin-1")


def _limpa(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", str(s)))).strip()


def opcoes(html: str, nome: str) -> list[tuple[str, str]]:
    m = re.search(r'<select[^>]*name="%s"[^>]*>(.*?)</select>' % nome, html, re.S | re.I)
    if not m:
        return []
    return [(v, _limpa(t)) for v, t in re.findall(r'<option value="([^"]*)"[^>]*>(.*?)</option>', m.group(1), re.S) if v]


def escolher_entidade(lista: list[tuple[str, str]], orgao: str) -> str:
    for cod, nome in lista:
        n = sem_acento(nome).upper()
        e_camara = "CAMARA" in n or "LEGISLATIV" in n
        if e_camara == (orgao == "camara") and (e_camara or "PREFEITURA" in n or n.startswith("MUNICIPIO")):
            return cod
    raise SemConsulta("a lista de entidades da Datafull não tem " + ("a Câmara" if orgao == "camara" else "a prefeitura")
                      + ": " + "; ".join(n for _, n in lista))


def meses_publicados(lista: list[tuple[str, str]]) -> dict[tuple[int, int], str]:
    """{(ano, mês): valor da opção}: "202610" no sabor portal; hexadecimal de "10/2026" no sabor formulario."""
    out = {}
    for v, _ in lista:
        if re.fullmatch(r"\d{6}", v):
            out[(int(v[:4]), int(v[4:]))] = v
            continue
        try:
            t = bytes.fromhex(v).decode("ascii")
        except ValueError:
            continue
        if m := re.fullmatch(r"(\d{2})/(\d{4})", t):
            out[(int(m.group(2)), int(m.group(1)))] = v
    return out


def ler_tabela_portal(html: str) -> list[dict]:
    """A tabela do sabor portal: acha a linha de títulos (Nome, Cargo, Proventos) e lê as linhas de dados."""
    col, out = None, []
    for linha in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S | re.I):
        c = [_limpa(x) for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", linha, re.S | re.I)]
        titulos = [sem_acento(x).upper() for x in c]
        if "NOME" in titulos and "CARGO" in titulos and "PROVENTOS" in titulos:
            col = {t: i for i, t in enumerate(titulos)}
            continue
        if col and len(c) == len(col):
            out.append({"nome": c[col["NOME"]], "cargo": c[col["CARGO"]], "bruto": c[col["PROVENTOS"]], "liquido": None,
                        "situacao": c[col["LOTACAO"]] if "LOTACAO" in col else ""})
    return out


def ler_json_formulario(dados: dict) -> list[dict]:
    out = []
    for r in dados.get("data") or []:
        c = [_limpa(x) for x in r]
        if len(c) >= 9:
            out.append({"nome": c[1], "cargo": c[3], "bruto": c[-1], "liquido": None, "situacao": c[5]})
    return out


def base_do_link(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{u.scheme or 'https'}://{u.netloc}"


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    base = base_do_link(orgao.get("link", ""))
    s = s or Sessao(pausa=0.6, tempo=60)

    def abrir(url: str, form: dict | None = None) -> str:
        st, _, corpo = s.pedir(url, form, cabecalhos={"Referer": url})
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return pagina(corpo)

    sabor, fonte, html = None, None, ""
    for tipo, caminho in (("portal", "/servidores/todos/"), ("formulario", "/servidores/tipo/ativos/")):
        try:
            html = abrir(base + caminho)
        except ConnectionError:
            continue
        # o sabor formulario também tem um /servidores/todos/ com entidade e mês, mas noutro formulário
        if re.search(r'<form[^>]*name="%s"' % tipo, html) and opcoes(html, "n_mesano") and opcoes(html, "orgao"):
            sabor, fonte = tipo, base + caminho
            break
    if not sabor:
        raise SemConsulta(f"o site não tem a consulta de servidores da Datafull ({base}/servidores/)")
    ent = escolher_entidade(opcoes(html, "orgao"), orgao["orgao"])
    publicados = meses_publicados(opcoes(html, "n_mesano"))

    def buscar(ano: int, mes: int) -> list[dict]:
        v = publicados.get((ano, mes))
        if not v:
            return []
        if sabor == "portal":
            return ler_tabela_portal(abrir(fonte, {"orgao": ent, "n_mesano": v, "acao": "todos", "busca": "TODOS",
                                                   "cpf": "", "matricula": "", "nome": ""}))
        p = abrir(fonte, {"acao": "consultar", "tipo": "ativos", "orgao": ent, "n_mesano": v, "n_cpf": "",
                          "n_matricula": "", "n_nome": ""})
        m = re.search(r'var datafull = "([^"]+)"', p)
        if not m:
            raise ConnectionError(f"{fonte}: a resposta não trouxe o endereço do resultado ({ano}-{mes:02d})")
        st, _, corpo = s.pedir(m.group(1), cabecalhos={"Referer": fonte, "X-Requested-With": "XMLHttpRequest",
                                                         "Accept": "application/json, text/javascript, */*; q=0.01"})
        if st >= 400:
            raise ConnectionError(f"{m.group(1)}: {st}")
        return ler_json_formulario(json.loads(_texto(corpo)))

    return percorrer(orgao, "datafull", fonte, meses, buscar, hoje=hoje)
