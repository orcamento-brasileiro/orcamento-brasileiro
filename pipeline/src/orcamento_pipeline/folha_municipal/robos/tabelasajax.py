"""Robô do "Portal de Transparência e Acesso à Informação" em PHP com `framework/TabelasAjax.php` (DataTables no
servidor, SQL Server por trás), achado em 06/12/2026 na Prefeitura de Itápolis (SP), em
`portaldatransparencia.itapolis.sp.gov.br:90/transparencia/` ("Servidores" > "Pagamentos a Servidores", `?cod=43`).

Sem captcha nem login. Cada página do portal tem um código (`?cod=N`); `framework/Conteudo.php` (POST conteudoAtual=N)
devolve o HTML da página, com o nome da tabela num campo escondido (`<input id="nomeTabela" value="Temp_RHV10200">`).
`framework/TabelasAjax.php` (POST no formato do DataTables, com nomeTabela e filtroJson) devolve as linhas:
`{"recordsFiltered": n, "data": [[ano, mês, matrícula, nome, cargo, "R$ fixos", "R$ variáveis", "R$ bruto",
"R$ líquido"], ...]}`. O filtro é `{"filtro":[{"Num_Ano":"2026","Fil_Cargo":"PREFEIT"}]}` (o cargo é por trecho).

O robô pede, por ano, as linhas dos cargos de mandato do órgão (PREFEIT na Prefeitura; VEREAD e PRESIDENTE na Câmara)
e separa por mês.
"""

from __future__ import annotations

import json
import re
import urllib.parse

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("tabelasajax",)
COD_PADRAO = "43"
_TABELA = re.compile(r'id="nomeTabela"[^>]*value="([^"]+)"')
CARGOS = {"prefeitura": ("PREFEIT",), "camara": ("VEREAD", "PRESIDENTE")}
POR_PAGINA = 1000


def base_e_cod(link: str) -> tuple[str, str]:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"órgão sem endereço: {link!r}")
    caminho = u.path if u.path.endswith("/") else u.path.rsplit("/", 1)[0] + "/"
    cod = (urllib.parse.parse_qs(u.query).get("cod") or [COD_PADRAO])[0]
    return f"{u.scheme or 'https'}://{u.netloc}{caminho}", cod


def corpo_tabela(tabela: str, filtro: dict, inicio: int) -> dict:
    form = {"draw": 1}
    for i in range(9):
        form |= {f"columns[{i}][data]": i, f"columns[{i}][name]": "", f"columns[{i}][searchable]": "true",
                 f"columns[{i}][orderable]": "true", f"columns[{i}][search][value]": "",
                 f"columns[{i}][search][regex]": "false"}
    return form | {"order[0][column]": 0, "order[0][dir]": "DESC", "start": inicio, "length": POR_PAGINA,
                   "search[value]": "", "search[regex]": "false", "nomeTabela": tabela,
                   "filtroJson": json.dumps({"filtro": [filtro]}, separators=(",", ":"))}


def _json(corpo: bytes) -> dict:
    return json.loads(corpo.decode("utf-8", "replace").lstrip("﻿"))


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    base, cod = base_e_cod(orgao.get("link") or "")
    cab = {"X-Requested-With": "XMLHttpRequest"}
    st, _, corpo = s.pedir(base + "framework/Conteudo.php", form={"conteudoAtual": cod, "jsonFilter": "",
                                                                     "conteudoAnterior": ""}, cabecalhos=cab)
    m = _TABELA.search(corpo.decode("utf-8", "replace")) if st < 400 else None
    if not m:
        raise SemConsulta(f"a página {cod} do portal não tem tabela de pagamentos ({base}?cod={cod})")
    tabela = m.group(1)
    por_ano: dict[int, dict[int, list[dict]]] = {}

    def ano_inteiro(ano: int) -> dict[int, list[dict]]:
        meses_do_ano: dict[int, list[dict]] = {}
        for cargo in CARGOS.get(orgao.get("orgao"), ("PREFEIT", "VEREAD")):
            inicio, total = 0, 1
            while inicio < total:
                st, _, corpo = s.pedir(base + "framework/TabelasAjax.php", cabecalhos=cab,
                                       form=corpo_tabela(tabela, {"Num_Ano": str(ano), "Fil_Cargo": cargo}, inicio))
                if st >= 400:
                    raise ConnectionError(f"{base}framework/TabelasAjax.php: {st}")
                d = _json(corpo)
                total = int(d.get("recordsFiltered") or 0)
                for r in d.get("data") or []:
                    meses_do_ano.setdefault(int(r[1]), []).append(
                        {"nome": r[3], "cargo": r[4], "bruto": str(r[7]).replace("R$", "").strip(),
                         "liquido": str(r[8]).replace("R$", "").strip()})
                inicio += POR_PAGINA
                if not d.get("data"):
                    break
        return meses_do_ano

    def buscar(ano, mes):
        if ano not in por_ano:
            por_ano[ano] = ano_inteiro(ano)
        return por_ano[ano].get(mes, [])

    return percorrer(orgao, "tabelasajax", f"{base}?cod={cod}", meses, buscar)
