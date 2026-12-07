"""Robô do portal Laravel de Câmaras de Pernambuco com a folha em `transparencia.<câmara>/publico/pessoal` (Carnaíba,
Iguaracy, Itacuruba, Tuparetama). A empresa não se identifica no site. Não é o `laravelpessoal` (Maranhão,
`/transparencia/pessoal/folha-pagamento`).

Sem captcha nem login. O filtro da página é um formulário POST com `_token`, mas o mesmo filtro responde por GET, sem
sessão, que é o endereço da paginação: `/publico/pessoal/filterpublic?publico=1&mes=M&ano=AAAA&cargo=<trecho>&page=N`
(10 por página). A resposta tem uma de duas formas:

- cartões (Carnaíba, Iguaracy, Tuparetama): "Servidor: <nome>", "Mês Referência: AGOSTO / 2026", "Cargo:",
  "Vínculo:", "Vantagens: R$ 17.821,80", "Tipo de Folha: Normal";
- tabela (Itacuruba): colunas Servidor, Mês Referência, Cargo, Vínculo, ..., Tipo de Folha, Remuneração.

O portal só mostra as vantagens (o bruto): o líquido fica vazio. Só a folha "Normal" entra, e só as linhas do mês
pedido. Busca por "VEREAD" (Câmaras) ou "PREFEIT" (o vice entra pelo mesmo trecho).
"""

from __future__ import annotations

import html as html_mod
import re
import urllib.parse

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("publicopessoal",)
EMPRESA = "publicopessoal"
TERMO = {"camara": "VEREAD", "prefeitura": "PREFEIT"}
MESES = ["JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
MAX_PAGINAS = 10


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def raiz(link: str) -> str:
    p = urllib.parse.urlsplit(link or "")
    if not p.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{p.scheme or 'https'}://{p.netloc}"


def referencia(texto: str) -> tuple[int, int] | None:
    """"AGOSTO / 2026" → (2026, 8)."""
    m = re.match(r"\s*([A-ZÇ]+)\s*/\s*(\d{4})", (texto or "").upper())
    if not m or m.group(1) not in MESES:
        return None
    return int(m.group(2)), MESES.index(m.group(1)) + 1


def _cartoes(pagina: str) -> list[dict]:
    out = []
    for c in re.split(r'<div class="card shadow mb-2">', pagina)[1:]:
        t = _texto(c)
        campos = {}
        for rotulo in ("Servidor", "Mês Referência", "Cargo", "Vínculo", "Vantagens", "Lotação", "Tipo de Folha",
                       "Data de Admissão"):
            m = re.search(rf"{rotulo}:\s*(.*?)(?=\s+(?:Mês Referência|Cargo|Vínculo|Vantagens|Lotação|Tipo de Folha|"
                          rf"Data de Admissão|Data de Exoneração|Carga Horária)\s*:|$)", t)
            if m:
                campos[rotulo] = m.group(1).strip()
        if campos.get("Servidor"):
            out.append({"nome": campos["Servidor"], "ref": campos.get("Mês Referência"), "cargo": campos.get("Cargo"),
                        "situacao": campos.get("Vínculo"), "bruto": campos.get("Vantagens"),
                        "folha": campos.get("Tipo de Folha")})
    return out


def _tabela(pagina: str) -> list[dict]:
    tabelas = [t for t in re.findall(r"<table\b.*?</table>", pagina, re.S | re.I) if "Servidor" in t and "<th" in t]
    if not tabelas:
        return []   # a primeira <table> da página é o cabeçalho com o brasão
    cab = [_texto(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", tabelas[0], re.S | re.I)]
    out = []
    for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", tabelas[0], re.S | re.I):
        tds = [_texto(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S | re.I)]
        if len(tds) != len(cab) or not tds:
            continue
        d = dict(zip(cab, tds))
        out.append({"nome": d.get("Servidor"), "ref": d.get("Mês Referência"), "cargo": d.get("Cargo"),
                    "situacao": d.get("Vínculo"), "bruto": d.get("Remuneração") or d.get("Vantagens"),
                    "folha": d.get("Tipo de Folha")})
    return out


def ler_pagina(pagina: str) -> list[dict]:
    return _cartoes(pagina) or _tabela(pagina)


def tem_proxima(pagina: str, n: int) -> bool:
    return bool(re.search(rf"[?&](?:amp;)?page={n + 1}\b", pagina))


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao()
    filtro = raiz(orgao.get("link")) + "/publico/pessoal/filterpublic"
    termo = TERMO[orgao["orgao"]]

    def buscar(ano: int, mes: int):
        out = []
        for n in range(1, MAX_PAGINAS + 1):
            q = urllib.parse.urlencode({"publico": 1, "mes": mes, "ano": ano, "cargo": termo, "page": n})
            pagina = s.texto(f"{filtro}?{q}")
            for r in ler_pagina(pagina):
                if referencia(r["ref"]) != (ano, mes) or (r.get("folha") or "Normal").lower() != "normal":
                    continue
                out.append({**r, "liquido": None})
            if not tem_proxima(pagina, n):
                break
        return out

    return percorrer(orgao, EMPRESA, filtro, meses, buscar)
