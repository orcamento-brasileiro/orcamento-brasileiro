"""Robô do portal com `plugin.php?slug=recursos_humanos` (Câmaras de Caiçara do Rio do Vento e Canguaretama,
Prefeituras de Senador Elói de Souza e Vila Flor, no RN). A empresa não se identifica no site.

Sem captcha nem login. A aba "Servidores" tem filtros por GET (cargo, secretaria, vínculo, situação e competência,
`AAAA-MM-01`) e botões de exportação que repetem os filtros:
`plugin.php?slug=recursos_humanos&page=export.php&section=servidores&format=json&vinculo=<v>&competencia=AAAA-MM-01`
→ lista JSON, uma linha por pessoa e vínculo, com Nome, Cargo, Vínculo, Situação, "Competência" ("03/2026"), "Bruta",
"Vantagens", "Descontos totais" e "Líquida". Quem não recebeu no mês (exonerado) vem com competência e valores vazios.
Sem filtro a exportação para em 200 linhas: o robô pede cada vínculo eletivo da lista do filtro ("ELETIVO"; na Câmara
de Caiçara do Rio do Vento, "Agente Político"; na Prefeitura de Senador Elói de Souza também "ELETIVO - CONSELHO
TUTELAR", que o filtro de mandato descarta).

O bruto é "Bruta" e o líquido é "Líquida". O robô confere a competência de cada linha e descarta as de outro mês.
"""

from __future__ import annotations

import html as html_mod
import json
import re
import urllib.parse

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("pluginrhrn",)
EMPRESA = "pluginrhrn"


def raiz(link: str) -> str:
    p = urllib.parse.urlsplit(link or "")
    if not p.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{p.scheme or 'https'}://{p.netloc}"


def vinculos_eletivos(pagina: str) -> list[str]:
    m = re.search(r'<select[^>]*name="vinculo"[^>]*>(.*?)</select>', pagina or "", re.S | re.I)
    if not m:
        return []
    ops = [html_mod.unescape(v) for v in re.findall(r'<option value="([^"]*)"', m.group(1))]
    return [v for v in ops if re.search(r"ELETIV|AGENTE POL[IÍ]TICO", v, re.I)]


def linhas_do_mes(dados: list, ano: int, mes: int) -> list[dict]:
    alvo = f"{mes:02d}/{ano}"
    return [{"nome": x.get("Nome"), "cargo": x.get("Cargo"), "situacao": x.get("Vínculo"),
             "bruto": x.get("Bruta"), "liquido": x.get("Líquida")}
            for x in dados or [] if str(x.get("Competência") or "").strip() == alvo]


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao()
    plugin = raiz(orgao.get("link")) + "/plugin.php"
    pagina = s.texto(f"{plugin}?slug=recursos_humanos&page=index.php&aba=servidores")
    vinculos = vinculos_eletivos(pagina)
    if not vinculos:
        raise SemConsulta("a aba Servidores do plugin de RH não tem vínculo eletivo nem agente político no filtro")

    def buscar(ano: int, mes: int):
        out = []
        for v in vinculos:
            q = urllib.parse.urlencode({"slug": "recursos_humanos", "page": "export.php", "section": "servidores",
                                        "format": "json", "vinculo": v, "competencia": f"{ano}-{mes:02d}-01"})
            out += linhas_do_mes(json.loads(s.texto(f"{plugin}?{q}") or "[]"), ano, mes)
        return out

    return percorrer(orgao, EMPRESA, plugin + "?slug=recursos_humanos", meses, buscar)
