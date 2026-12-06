"""Robô do Sispublic (sispublic.com): sites WordPress de prefeituras e Câmaras do Rio Grande do Norte.

O site do órgão (`/portal-da-transparencia/`, `/transparencia-municipal/`...) não tem a folha no HTML. A página traz
três chaves (`const usu`, `info` e `grupo`, ou um `<iframe>` já montado) e o `site.js` do Sispublic abre com elas
o portal `https://sispublic.com/site/portal/?grupo=&usu=&info=`, sem captcha nem login. Como a página faz:
1. O portal lista os itens do menu, cada um com `iframes_novo(this, id, usu, grupo, titulo, subgrupo, info)`.
2. O item "Folha de Pagamento" abre `site/portal/painel/painel2.php?grupo=&usu=&id=&subgrupo=&info=&restrito=0`,
   com um botão por destino: `abrirLink(this, '<endereço>', ...)`.
3. O destino é quase sempre o portal de outra empresa: Top Solutions RN, Governo Transparente, AOS, Damsete,
   DC Soluções, Município Online. O robô passa a coleta ao robô dela (como o da Softcam). Alguns órgãos usam a folha do
   próprio Sispublic, `sispublic.com/transparencia/folha_pagamento/resumido.php?usu=&info1=&info2=`: o botão
   "Exportar CSV" (`&lista=1&exportar=csv&exercicio=AAAA&mes=M`) devolve a folha do mês com Nome, Matrícula, CPF
   (mascarado, nunca lido), Órgão, Vínculo, Cargo, bruto, descontos e líquido. Os meses publicados estão no
   `mesesPorAno` da página.
4. `pastass.php?usu=&raiz=` são pastas de arquivos enviados pelo órgão (PDF por ano e mês): não há tabela para ler.

Quando o site do órgão tem certificado vencido, o `link` da correção é o próprio endereço do portal do Sispublic
(o certificado do sispublic.com vale).
"""

from __future__ import annotations

import csv
import html
import io
import json
import re
import urllib.parse
from typing import Callable

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer
from ._repasse import tentar

EMPRESAS = ("sispublic",)
EMPRESA = "sispublic"
PORTAL = "https://sispublic.com/site/portal/"
PAINEL = PORTAL + "painel/painel2.php"

_CONST = re.compile(r"const\s+(usu|info|grupo)\s*=\s*'([^']*)'")
_IFRAME = re.compile(r"""sispublic\.com/site/portal/\?([^"'\s<>]+)""")
_ITEM = re.compile(r"""<a\b[^>]*onclick="iframes_novo\(this,\s*'([^']*)',\s*'([^']*)',\s*'([^']*)',\s*'([^']*)',"""
                   r"""\s*'([^']*)',\s*'([^']*)'\)[^"]*"[^>]*>(.*?)</a>""", re.S)
_ABRIR = re.compile(r"abrirLink\(this,\s*'([^']*)'")
_FOLHA = re.compile(r"folha|remunera|servidores", re.I)
_FORA = re.compile(r"inativ|estagi|terceiriz|di[aá]ria|padr[aã]o remunerat", re.I)


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def chaves(pagina: str) -> dict | None:
    """{grupo, usu, info} do site do órgão: as constantes do script ou o `<iframe>` já montado."""
    c = dict(_CONST.findall(pagina or ""))
    if all(c.get(k) for k in ("usu", "info", "grupo")):
        return {k: c[k] for k in ("grupo", "usu", "info")}
    m = _IFRAME.search(html.unescape(pagina or ""))
    if m:
        q = urllib.parse.parse_qs(m.group(1))
        if all(q.get(k) for k in ("usu", "info", "grupo")):
            return {k: q[k][0] for k in ("grupo", "usu", "info")}
    return None


def endereco_portal(k: dict) -> str:
    return PORTAL + "?" + urllib.parse.urlencode({**k, "a": "", "b": "", "tema": ""})


def portal_do_link(s: Sessao, link: str) -> str:
    """O endereço do portal do Sispublic: o próprio link, ou o montado com as chaves da página do site."""
    p = urllib.parse.urlsplit(link)
    if (p.hostname or "").endswith("sispublic.com") and p.path.startswith("/site/portal"):
        k = chaves(f"<iframe src=\"https://sispublic.com/site/portal/?{p.query}\">")
        if k:
            return endereco_portal(k)
    k = chaves(s.texto(link))
    if not k:
        raise SemConsulta(f"o site não tem o portal do Sispublic: {link}")
    return endereco_portal(k)


def itens_folha(portal: str) -> list[tuple[str, dict]]:
    """[(título, parâmetros do painel2)] dos itens do menu que são a folha."""
    out, vistos = [], set()
    for v, usu, grupo, _tit, sub, info, txt in _ITEM.findall(portal or ""):
        t = _texto(txt)
        if not _FOLHA.search(t) or _FORA.search(t) or v in vistos:
            continue
        vistos.add(v)
        out.append((t, {"grupo": grupo, "usu": usu, "id": v, "subgrupo": sub, "info": info, "restrito": "0",
                        "b": ""}))
    return out


def destinos(painel: str) -> list[str]:
    out = []
    for u in _ABRIR.findall(painel or ""):
        u = html.unescape(u).strip()
        if u and u not in out:
            out.append(u)
    return out


def _robos() -> list[tuple[Callable[[str], bool], str, str]]:
    """(reconhece o endereço, módulo do robô, nome) na ordem de preferência."""
    return [
        (lambda u: ".transparencia.topsolutionsrn.com.br" in u, "topsolutions", "Top Solutions"),
        (lambda u: "governotransparente.com.br" in u, "governotransparente", "Governo Transparente"),
        (lambda u: "aossoftware.com.br" in u, "aos", "AOS Software"),
        (lambda u: "damsete.com.br/portal_transparencia/empresa/" in u, "damsete", "Damsete"),
        (lambda u: "portaldcsolucoes.com.br/" in u, "portaldc", "DC Soluções"),
        (lambda u: "municipioonline.com.br/" in u, "tecnos3", "Município Online"),
        (lambda u: "sispublic.com/transparencia/folha_pagamento/" in u, "sispublic", "folha do próprio Sispublic"),
    ]


def alvos(urls: list[str]) -> list[tuple[str, Callable, str]]:
    """(url, coletar, nome) para `_repasse.tentar`, um por portal (um só endereço da Top Solutions por host)."""
    import importlib
    out, hosts = [], set()
    for reconhece, modulo, nome in _robos():
        for u in urls:
            if not reconhece(u):
                continue
            h = urllib.parse.urlsplit(u).hostname
            if modulo == "topsolutions":
                if h in hosts:
                    continue
                hosts.add(h)
            col = coletar_resumido if modulo == "sispublic" else importlib.import_module(f"{__package__}.{modulo}").coletar
            out.append((u, col, nome))
    return out


# --- a folha do próprio Sispublic (resumido.php) ---

def meses_publicados(pagina: str) -> set[tuple[int, int]]:
    m = re.search(r"mesesPorAno\s*=\s*(\{.*?\})\s*;", pagina or "", re.S)
    if not m:
        return set()
    try:
        d = json.loads(m.group(1))
    except ValueError:
        return set()
    return {(int(a), int(x)) for a, ms in d.items() for x in (ms or {})}


def base_resumido(link: str) -> str:
    """O endereço da folha resumida só com as chaves do órgão (sem o filtro de efetivos)."""
    p = urllib.parse.urlsplit(link)
    q = urllib.parse.parse_qs(p.query)
    fica = {k: q[k][0] for k in ("usu", "info1", "info2", "cli") if q.get(k)}
    return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, urllib.parse.urlencode(fica) + "&limpo=1&lista=1",
                                    ""))


def ler_csv_resumido(texto: str) -> list[dict]:
    """As linhas do CSV ("Exportar CSV"): só nome, cargo, vínculo e valores (o CPF mascarado não é lido)."""
    r = csv.DictReader(io.StringIO(texto.lstrip("﻿")), delimiter=";")
    out = []
    for x in r:
        out.append({"nome": x.get("Nome"), "cargo": x.get("Cargo"), "situacao": x.get("Vinculo"),
                    "bruto": x.get("Remuneracao bruta"), "liquido": x.get("Apos descontos obrigatorios")})
    return out


def coletar_resumido(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao()
    base = base_resumido(orgao["link"])
    publicados = meses_publicados(s.texto(base))
    if not publicados:
        raise SemConsulta("a folha do Sispublic não lista nenhum mês publicado")

    def buscar(ano: int, mes: int):
        if (ano, mes) not in publicados:
            return []
        return ler_csv_resumido(s.texto(f"{base}&exportar=csv&exercicio={ano}&mes={mes}"))

    return percorrer(orgao, EMPRESA, base, meses, buscar)


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao()
    link = orgao.get("link") or ""
    if "sispublic.com/transparencia/folha_pagamento/" in link:
        return coletar_resumido(orgao, meses, s)
    portal = portal_do_link(s, link)
    urls, pastas = [], 0
    for _titulo, q in itens_folha(s.texto(portal)):
        for u in destinos(s.texto(PAINEL + "?" + urllib.parse.urlencode(q))):
            if "pastass.php" in u:
                pastas += 1
            elif u not in urls:
                urls.append(u)
    lista = alvos(urls)
    if not lista:
        if urls:
            raise SemConsulta("a folha do portal do Sispublic aponta para sistema sem robô: " + ", ".join(urls))
        if pastas:
            raise SemConsulta("a folha do portal do Sispublic é só uma pasta de arquivos enviados (PDF por mês)")
        raise SemConsulta("o portal do Sispublic não tem item de folha com link")
    return primeiro_com_eleitos(orgao, meses, lista)


def primeiro_com_eleitos(orgao: dict, meses: int, lista: list) -> tuple[list, dict]:
    """Repassa a cada destino, na ordem; o primeiro com eleitos vence. Se todos com folha vierem sem eleitos, fica o
    primeiro deles (sem-eleitos); se nenhum tiver folha, `SemConsulta` com os motivos de todos."""
    motivos, vazio = [], None
    for alvo in lista:
        try:
            linhas, resumo = tentar(orgao, meses, [alvo], EMPRESA)
        except SemConsulta as e:
            motivos.append(str(e))
            continue
        if linhas:
            return linhas, resumo
        vazio = vazio or (linhas, resumo)
    if vazio:
        return vazio
    raise SemConsulta("; ".join(motivos))
