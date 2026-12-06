"""Robô do portal de transparência da Simples Internet (prefeituras e Câmaras do Piauí):
`https://transparencia.<município>.pi.gov.br` e `https://transparencia.<município>.pi.leg.br`.

O site (Angular) lê a API `https://api.simplesi.com.br/transparencia-publico/v1`, sem captcha, login nem token:
- `GET /servidores?limit=&$expand=pessoa&cargo=<trecho>[&cursor=]` lista as matrículas cujo cargo contém o trecho,
  `{"data": [{id, matricula, cargo_descricao, remuneracao_total, remuneracao_liquida, provisorio,
  pessoa: {nome}}], "pagination": {next_cursor, has_more, total}}`;
- `GET /servidores/<id>` é o detalhe, que traz a competência da remuneração (`remuneracao_competencia`, "2026/04").
Cada registro é uma matrícula com a última remuneração publicada dela: a API não tem a série mês a mês, então cada
registro vira uma linha (uma competência). Registros de mandatos antigos ficam de fora pela competência.
O detalhe traz também parte do CPF, que o robô nunca lê.

A API identifica o órgão pelo cabeçalho `tenant_id` (o segundo pedaço do endereço, como o site faz) e recusa o pedido
sem `Origin`/`Referer` do site ("Origin ou Referer da requisição inválido ou ausente"). O robô manda só esses dois
cabeçalhos com o endereço público do site do órgão, igual ao navegador; nenhum token, cookie ou captcha.
O envio do Origin do site foi liberado pelo usuário em 06/12/2026.
"""

from __future__ import annotations

import json
import re
import time
from datetime import date
from urllib.parse import quote, urlsplit

from ..comum import Linha, SemConsulta, eleitos_2024, mandato, sem_acento, so_letras
from ._mensal import VOLTA, Sessao, antes

EMPRESAS = ("simplesinternet",)
API = "https://api.simplesi.com.br/transparencia-publico/v1"
POR_PAGINA = 100
PAGINAS_MAX = 30
PAUSA = 1.5                     # a API responde 429 (Too many requests) a pedidos seguidos
ESPERAS_429 = (30, 60, 120, 240)
# trechos do cargo procurados (a busca da API é por trecho): a prefeitura só precisa de prefeito e vice
BUSCA = {"prefeitura": ("PREFEIT",), "camara": ("VEREAD", "EDIL", "PRESIDENTE", "SECRETARI")}
_MESA = re.compile(r"^\s*(VICE[\s-]*PRESIDENTE|PRESIDENTE|(\d\s*[ºO°]?|PRIMEIR[OA]|SEGUND[OA])?\s*SECRET[AÁ]RI[OA])\b")


def host(orgao: dict) -> str:
    u = urlsplit(orgao.get("link") or "")
    if not u.netloc:
        raise SemConsulta(f"órgão sem endereço: {orgao.get('link')!r}")
    h = u.netloc.lower().removeprefix("www.")
    return h if h.startswith("transparencia.") else "transparencia." + h


def cabecalhos(h: str) -> dict:
    partes = h.split(".")
    return {"Origin": f"https://{h}", "Referer": f"https://{h}/", "Accept": "application/json",
            "tenant_id": partes[1] if len(partes) >= 4 else partes[0]}


def competencia(s) -> str | None:
    m = re.match(r"^\s*(\d{4})\D(\d{1,2})\s*$", str(s or ""))
    if not m or not 1 <= int(m.group(2)) <= 12:
        return None
    return f"{m.group(1)}-{int(m.group(2)):02d}"


def _json(s: Sessao, url: str, h: dict, dormir=time.sleep):
    for espera in (*ESPERAS_429, None):
        st, _, corpo = s.pedir(url, cabecalhos=h)
        if st != 429 or espera is None:
            break
        dormir(espera)
    if st >= 400:
        try:
            msg = json.loads(corpo).get("message") or json.loads(corpo).get("error")
        except (ValueError, AttributeError):
            msg = None
        raise ConnectionError(f"{url}: {st}" + (f" ({msg})" if msg else ""))
    try:
        return json.loads(corpo)
    except ValueError:
        raise ConnectionError(f"{url}: a API não devolveu JSON") from None


def listar(s: Sessao, h: dict, trecho: str, dormir=time.sleep) -> list[dict]:
    out, cursor = [], None
    for _ in range(PAGINAS_MAX):
        url = f"{API}/servidores?limit={POR_PAGINA}&$expand=pessoa&cargo={quote(trecho)}"
        if cursor:
            url += f"&cursor={quote(cursor)}"
        d = _json(s, url, h, dormir)
        out += d.get("data") or []
        p = d.get("pagination") or {}
        cursor = p.get("next_cursor")
        if not p.get("has_more") or not cursor:
            break
    return out


def de_mandato(orgao: dict, cargo: str, nome: str, vereadores: set[str]) -> str | None:
    m = mandato(cargo)
    if orgao["orgao"] == "prefeitura":
        return m if m in ("prefeito", "vice-prefeito") else None
    if m == "vereador" or (_MESA.match(sem_acento(cargo).upper()) and so_letras(nome) in vereadores):
        return "vereador"
    return None


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None,
            eleitos: list[tuple[str, str]] | None = None, dormir=time.sleep) -> tuple[list[Linha], dict]:
    s = s or Sessao(pausa=PAUSA, tempo=60)
    hoje = hoje or date.today()
    h = host(orgao)
    cab = cabecalhos(h)
    fonte = f"https://{h}/servidor"
    if eleitos is None and orgao["orgao"] == "camara":
        eleitos = eleitos_2024(orgao["uf"], orgao["municipio"])
    vereadores = {so_letras(n) for c, n in eleitos or [] if c == "VEREADOR"}
    # como nos robôs mensais: volta até VOLTA meses e fica com os `meses` meses publicados mais recentes
    ano, mes = hoje.year, hoje.month
    for _ in range(VOLTA - 1):
        ano, mes = antes(ano, mes)
    desde = f"{ano}-{mes:02d}"
    regs, ids = [], set()
    for trecho in BUSCA[orgao["orgao"]]:
        for r in listar(s, cab, trecho, dormir):
            if r.get("id") not in ids:
                ids.add(r.get("id"))
                regs.append(r)
    out, vistos, comps = [], set(), set()
    for r in regs:
        cargo = re.sub(r"\s+", " ", str(r.get("cargo_descricao") or "")).strip()
        nome = re.sub(r"\s+", " ", str((r.get("pessoa") or {}).get("nome") or "")).strip()
        m = de_mandato(orgao, cargo, nome, vereadores)
        if not m or not nome:
            continue
        d = _json(s, f"{API}/servidores/{r['id']}", cab, dormir) or {}
        comp = competencia(d.get("remuneracao_competencia"))
        if comp:
            comps.add(comp)
        if not comp or comp < desde or comp > f"{hoje.year}-{hoje.month:02d}":
            continue
        bruto, liquido = d.get("remuneracao_total", r.get("remuneracao_total")), \
            d.get("remuneracao_liquida", r.get("remuneracao_liquida"))
        bruto = float(bruto) if bruto is not None else None
        liquido = float(liquido) if liquido is not None else None
        chave = (comp, nome, cargo, bruto, liquido)
        if chave in vistos:
            continue
        vistos.add(chave)
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
            orgao=orgao["orgao"], empresa="simplesinternet", mandato=m, nome=nome, cargo=cargo, competencia=comp,
            bruto=bruto, liquido=liquido, situacao="provisório" if d.get("provisorio") else "",
            fonte=fonte, coletado_em=hoje.isoformat()))
    if not regs:
        raise SemConsulta(f"a API da Simples Internet não tem nenhum cargo de prefeito, vereador ou da Mesa em {fonte}")
    if comps and not out and max(comps) < desde:
        raise SemConsulta(f"a última remuneração de mandato publicada em {fonte} é de {max(comps)}")
    publicados = sorted({x.competencia for x in out}, reverse=True)[:meses]
    out = [x for x in out if x.competencia in publicados]
    return out, {"consulta": fonte, "ultimo_mes": publicados[0] if publicados else (max(comps) if comps else ""),
                 "meses_publicados": len(publicados), "cargos": "; ".join(sorted({x.cargo for x in out}))}
