"""Robô da Elmar Tecnologia (transparencia.elmartecnologia.com.br): prefeituras e Câmaras da Paraíba (e uma de PE).

Cada órgão tem um código de 6 dígitos (o "ctx" ou "ecode"): 2xxxxx é prefeitura, 1xxxxx é Câmara, e na Paraíba os
três últimos dígitos são os mesmos para a prefeitura e a Câmara da cidade (Belém: 201026 e 101026).

O portal antigo (ASP.NET + DevExpress) e o novo (`/ecode/<código>`, em React) leem a mesma API JSON, aberta e sem
captcha, que o portal novo chama:
- `transparencia-api.elmartecnologia.com.br/api/<código>/portal/dados-entidade?api-version=1`: nome, cidade, UF e se
  o módulo de folha está ligado (`folhapaG_ATIVO`). Serve para conferir que o código é do órgão certo.
- `.../api/v2/<código>/pessoal/folha_pagamento?competencia=MM/AAAA`: a folha inteira do mês (nome, cargo, regime,
  vantagens, descontos, líquido). Sem `competencia`, vem o último mês publicado. Não há filtro de cargo: a folha vem
  toda e só os cargos de mandato (comum.mandato) são guardados.

O código vem do link do PNTP (`?e=` ou `ctx=`). Nos órgãos cujo link é o site próprio (feito pela Elmar), o código
está nos links da página para o portal. Se não estiver, tenta-se o código do outro órgão da cidade com o primeiro
dígito trocado; nos dois casos, só vale o código cujo `dados-entidade` bate com a cidade e o tipo de órgão.

Em 21 órgãos o portal antigo esconde as colunas de valor, mas a API pública (a do portal novo) as devolve; o usuário
decidiu em 05/12/2026 usar a API também nesses órgãos.

A API devolve um CPF mascarado; ele não é lido nem guardado. Só nome, cargo, vínculo (regime) e valores.
"""

from __future__ import annotations

import difflib
import html
import json
import re
import urllib.parse
from datetime import date

from ..comum import ORGAOS, Http, Linha, SemConsulta, ler_csv, mandato, sem_acento

API = "https://transparencia-api.elmartecnologia.com.br/api"
PORTAL = "https://transparencia.elmartecnologia.com.br/FolhaPag?ctx={ctx}&Tab=1"
EMPRESAS = ("elmar", "outra:elmartecnologia.com.br")   # valores da coluna `empresa` do orgaos.csv

# Um código de órgão dentro de um link para o portal da Elmar: ?e=201026, &ctx=101041, /ecode/140001
_CODIGO = re.compile(r"(?:[?&;](?:e|ctx)\s*(?:=|%3D)\s*|/ecode/)(\d{6})", re.I)
_LINK_ELMAR = re.compile(r"elmartecnologia\.com\.br[^\"'\s<>]*", re.I)


class Elmar:
    def __init__(self, http: Http | None = None):
        self.http = http or Http(pausa=0.5)

    def json(self, url: str):
        st, corpo = self.http.chamar(url)
        if st == 400 and b"inativo" in corpo.lower():
            return None   # {"message": "Módulo inativo"}: código sem portal
        if st >= 400:
            raise ConnectionError(f"Elmar {url}: {st} {corpo[:150]!r}")
        return json.loads(corpo or b"null")

    def pagina(self, url: str) -> str:
        try:
            st, corpo = self.http.chamar(url, cabecalhos={"Accept": "text/html,*/*"})
        except ConnectionError:
            return ""
        return corpo.decode("utf-8", "replace") if st < 400 else ""

    def entidade(self, codigo: str) -> dict | None:
        try:
            d = self.json(f"{API}/{codigo}/portal/dados-entidade?api-version=1")
        except (ConnectionError, ValueError):
            return None
        return (d or {}).get("data") or None

    def folha(self, codigo: str, competencia: str | None = None) -> list[dict]:
        q = "?competencia=" + urllib.parse.quote(competencia, safe="") if competencia else ""
        d = self.json(f"{API}/v2/{codigo}/pessoal/folha_pagamento{q}")
        return list((d or {}).get("data") or [])


def codigos(texto: str) -> list[str]:
    """Os códigos de órgão (6 dígitos) nos links para o portal da Elmar que aparecem num texto, na ordem."""
    out = []
    for link in _LINK_ELMAR.findall(html.unescape(texto or "")):
        for c in _CODIGO.findall(urllib.parse.unquote(link)):
            if c not in out:
                out.append(c)
    return out


def _cidade(s: str) -> str:
    """'São Vicente do Seridó' -> 'SAOVICENTESERIDO' (sem acento, sem 'de/da/do', só letras)."""
    palavras = re.split(r"[^A-Z]+", sem_acento(s))
    return "".join(p for p in palavras if p not in ("", "D", "DE", "DA", "DO", "DAS", "DOS"))


def _parecido(a: str, b: str) -> bool:
    return bool(a and b) and (a == b or difflib.SequenceMatcher(None, a, b).ratio() >= 0.85)


def confere(ent: dict | None, orgao: dict) -> bool:
    """O código é deste órgão? Mesma cidade e UF, e Câmara para Câmara, prefeitura para prefeitura.

    A cidade vem do fim do nome ("CAMARA MUNICIPAL DE SAO VICENTE DE SERIDO") ou do campo `cidade`, que muitas vezes
    está vazio ou perdeu as letras acentuadas ("SO VICENTE DO SERID"); por isso a comparação aceita pequena diferença.
    """
    if not ent:
        return False
    nome = sem_acento(ent.get("nome") or "")
    camara = bool(re.search(r"\bCAMARA\b|\bLEGISLATIV", nome))
    if camara != (orgao["orgao"] == "camara"):
        return False
    uf = (ent.get("uf") or "").strip().upper()
    if uf and uf != orgao["uf"]:
        return False
    mun = _cidade(orgao["municipio"])
    fim = _cidade(re.sub(r"^.*\b(MUNICIPAL|PREFEITURA|CAMARA)\b(\s+(DE|DO|DA))?\s+", "", nome))
    return _parecido(fim, mun) or _parecido(_cidade(ent.get("cidade") or ""), mun)


def _link(s: str) -> str:
    s = (s or "").strip()
    return "https://" + s.split("://")[-1] if s and not s.lower().startswith("http") else s


def codigos_do_orgao(e: Elmar, orgao: dict) -> list[str]:
    """Os códigos do link do PNTP ou, se for o site próprio, os dos links da página (e do site) para o portal."""
    link = _link(orgao.get("link"))
    candidatos = codigos(link)
    if not candidatos:
        for url in dict.fromkeys(u for u in (link, _link(orgao.get("site"))) if u.startswith("http")):
            candidatos += [c for c in codigos(e.pagina(url)) if c not in candidatos]
    return candidatos


def _vizinho(orgao: dict) -> dict | None:
    """O outro órgão da mesma cidade (a Câmara de uma prefeitura e vice-versa) no orgaos.csv, se for da Elmar."""
    for o in ler_csv(ORGAOS):
        if (o["ibge"] == orgao.get("ibge") and o["orgao"] != orgao["orgao"] and o["empresa"] in EMPRESAS
                and o.get("link")):
            return o
    return None


def achar_codigo(e: Elmar, orgao: dict) -> tuple[str, dict]:
    link = _link(orgao.get("link"))
    candidatos = codigos_do_orgao(e, orgao)
    if not candidatos and (v := _vizinho(orgao)):   # site fora do ar: o código do outro órgão da cidade
        candidatos = codigos_do_orgao(e, v)
    # prefeitura começa com 2 e Câmara com 1: tenta primeiro os do tipo certo e, depois, o do outro órgão da cidade
    tipo = "1" if orgao["orgao"] == "camara" else "2"
    ordem = [c for c in candidatos if c[0] == tipo] + [c for c in candidatos if c[0] != tipo]
    ordem += [tipo + c[1:] for c in candidatos if c[0] in "12" and tipo + c[1:] not in ordem]
    for c in ordem:
        ent = e.entidade(c)
        if confere(ent, orgao):
            return c, ent
    if not candidatos:
        raise SemConsulta(f"nenhum link para o portal da Elmar em {link}")
    raise SemConsulta(f"nenhum código do portal da Elmar é deste órgão (tentados: {', '.join(ordem)})")


def _mes(competencia: str) -> tuple[int, int] | None:
    m = re.fullmatch(r"(\d{1,2})/(\d{4})", (competencia or "").strip())
    return (int(m.group(2)), int(m.group(1))) if m and 1 <= int(m.group(1)) <= 12 else None


def _antes(ano: int, mes: int, n: int) -> tuple[int, int]:
    i = ano * 12 + (mes - 1) - n
    return i // 12, i % 12 + 1


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        s = str(v).replace("R$", "").strip().replace(".", "").replace(",", ".")
        try:
            return float(s)
        except ValueError:
            return None


def coletar(orgao: dict, meses: int, e: Elmar | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    e = e or Elmar()
    codigo, ent = achar_codigo(e, orgao)
    if str(ent.get("folhapaG_ATIVO") or "").strip() not in ("1", "True", "true"):
        raise SemConsulta(f"código {codigo}: o módulo de folha do portal está desligado")
    resumo = {"consulta": codigo, "ultimo_mes": "", "meses_publicados": 0, "cargos": ""}

    # Sem competência, a API devolve o último mês publicado. Se vier vazio, procura para trás a partir de hoje.
    ultimo, por_mes = None, {}
    linhas = e.folha(codigo)
    for r in linhas:
        if _mes(r.get("competencia")):
            ultimo = _mes(r["competencia"])
            break
    if ultimo:
        por_mes[ultimo] = [r for r in linhas if _mes(r.get("competencia")) == ultimo]
    else:
        hoje = date.today()
        for n in range(15):
            a, m = _antes(hoje.year, hoje.month, n)
            linhas = e.folha(codigo, f"{m:02d}/{a}")
            if linhas:
                ultimo, por_mes[(a, m)] = (a, m), linhas
                break
    if not ultimo:
        return [], resumo
    for n in range(1, meses):
        a, m = _antes(*ultimo, n)
        por_mes[(a, m)] = e.folha(codigo, f"{m:02d}/{a}")

    publicados = sorted((k for k, v in por_mes.items() if v), reverse=True)
    resumo["ultimo_mes"] = f"{ultimo[0]}-{ultimo[1]:02d}"
    resumo["meses_publicados"] = len(publicados)
    hoje = date.today().isoformat()
    fonte = PORTAL.format(ctx=codigo)
    out, cargos = [], set()
    for ano, mes in publicados:
        for r in por_mes[(ano, mes)]:
            cargo = str(r.get("cargo") or "").strip()
            mand = mandato(cargo)
            if not mand:
                continue
            cargos.add(cargo)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="elmar", mandato=mand,
                nome=str(r.get("nome") or "").strip(), cargo=cargo, competencia=f"{ano}-{mes:02d}",
                bruto=_num(r.get("vantagens")), liquido=_num(r.get("liquido")),
                situacao=str(r.get("regime") or "").strip(), fonte=fonte, coletado_em=hoje))
    resumo["cargos"] = "; ".join(sorted(cargos))
    return out, resumo
