"""Robô do "Portal da Transparência v2" (Rails + grade DevExtreme) de prefeituras e Câmaras do Piauí:
`https://transparencia.<site>/v2/servidores`.

A página de servidores é uma grade DevExtreme que lê uma API JSON, sem captcha nem login:
- `GET /v2/servidores.json?skip=&take=&requireTotalCount=true&filter=[["q[ano]=2026"],["q[mes]=10"]]` devolve a folha
  do mês, `{"data": [{id, matricula, nomeServidor, nomeDoCargo, remuneracaoLiquida, ano, mes ("Outubro")}],
  "totalCount"}`. O filtro é a lista de condições que o JavaScript da página monta (`q[ano]=`, `q[mes]=` com o número
  do mês, `q[busca]=`, `q[cargo]=`). O filtro de cargo não serve: com ele a API só devolve as linhas de janeiro de cada
  ano, e junto com o mês não devolve nada. Por isso o robô lê o mês inteiro (2.600 linhas em Altos, em páginas de
  1.000) e escolhe os cargos de mandato aqui;
- `GET /v2/servidores/<id>.json` é o detalhe de uma linha: `{"table": {remuneracaoTotal ("R$ 10430,00"),
  remuneracaoLiquida, tipoFolha ("Normal"), ...}}`, de onde sai o bruto. O detalhe traz também parte do CPF, que o
  robô nunca lê.
O robô anda do mês atual para trás (`q[mes]` de 1 a 12; o "13º salário" fica de fora) e fica com prefeito e vice na
prefeitura e com os vereadores na Câmara. Linhas com tipoFolha diferente de "Normal" ficam de fora. Os vereadores da
Mesa que aparecem só com a função ("PRESIDENTE") entram quando o nome é idêntico ao de um vereador eleito em 2024
(`comum.eleitos_2024`).
"""

from __future__ import annotations

import json
import re
from datetime import date
from urllib.parse import urlencode, urlsplit

from ..comum import Linha, SemConsulta, eleitos_2024, mandato, sem_acento, so_letras
from ._mensal import MESES_VAZIOS, VOLTA, Sessao, antes, num

EMPRESAS = ("portalv2pi",)
POR_PAGINA = 1000
PAGINAS_MAX = 20   # 20 mil linhas num mês é outra coisa
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
_MESA = re.compile(r"^\s*(VICE[\s-]*PRESIDENTE|PRESIDENTE|(\d\s*[ºO°]?|PRIMEIR[OA]|SEGUND[OA])?\s*SECRET[AÁ]RI[OA])\b")


_QUEBRADO = re.compile("\u0423([\x80-\xbf])")


def conserta(s: str) -> str:
    """Alguns portais mandam "CONCEI\u0423\x87\u0423\x83O": o 1º byte de "Ç"/"Ã" (0xC3) virou "\u0423"; volta a "CONCEIÇÃO"."""
    return re.sub(r"\s+", " ", _QUEBRADO.sub(lambda m: bytes([0xC3, ord(m.group(1))]).decode("utf-8"), s or "")).strip()


def base(orgao: dict) -> str:
    u = urlsplit(orgao.get("link") or "")
    if not u.netloc:
        raise SemConsulta(f"órgão sem endereço: {orgao.get('link')!r}")
    host = u.netloc if u.netloc.startswith("transparencia.") else "transparencia." + u.netloc.removeprefix("www.")
    return f"https://{host}"


def competencia(ano, mes) -> str | None:
    m = sem_acento(str(mes or "")).strip().upper()
    if m.isdigit() and 1 <= int(m) <= 12:
        n = int(m)
    elif m in MESES:
        n = MESES.index(m) + 1
    else:
        return None   # "13º Salário" e afins
    try:
        return f"{int(ano)}-{n:02d}"
    except (TypeError, ValueError):
        return None


def _json(s: Sessao, url: str):
    st, _, corpo = s.pedir(url, cabecalhos={"Accept": "application/json", "X-Requested-With": "XMLHttpRequest"})
    if st >= 400:
        raise ConnectionError(f"{url}: {st}")
    try:
        return json.loads(corpo)
    except ValueError:
        raise ConnectionError(f"{url}: a API não devolveu JSON") from None


def listar(s: Sessao, b: str, ano: int, mes: int) -> list[dict]:
    """As linhas da folha de um mês, todas as páginas."""
    out, skip = [], 0
    while True:
        q = urlencode({"skip": skip, "take": POR_PAGINA, "requireTotalCount": "true",
                       "sort": json.dumps([{"selector": "matricula", "desc": False}]),
                       "filter": json.dumps([[f"q[ano]={ano}"], [f"q[mes]={mes}"]])})
        d = _json(s, f"{b}/v2/servidores.json?{q}")
        dados = d.get("data") or []
        out += dados
        skip += POR_PAGINA
        if not dados or skip >= int(d.get("totalCount") or 0) or skip >= PAGINAS_MAX * POR_PAGINA:
            return out


def de_mandato(orgao: dict, cargo: str, nome: str, vereadores: set[str]) -> str | None:
    m = mandato(cargo)
    if orgao["orgao"] == "prefeitura":
        return m if m in ("prefeito", "vice-prefeito") else None
    if m == "vereador" or (_MESA.match(sem_acento(cargo).upper()) and so_letras(nome) in vereadores):
        return "vereador"
    return None


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None,
            eleitos: list[tuple[str, str]] | None = None) -> tuple[list[Linha], dict]:
    s = s or Sessao(pausa=0.3, tempo=60)
    hoje = hoje or date.today()
    b = base(orgao)
    fonte = f"{b}/v2/servidores"
    if eleitos is None and orgao["orgao"] == "camara":
        eleitos = eleitos_2024(orgao["uf"], orgao["municipio"])
    vereadores = {so_letras(n) for c, n in eleitos or [] if c == "VEREADOR"}
    ano, mes = hoje.year, hoje.month
    out, publicados, vistos, vazios = [], [], set(), 0
    for _ in range(VOLTA):
        if len(publicados) >= meses or (publicados and vazios >= MESES_VAZIOS):
            break
        regs = listar(s, b, ano, mes)
        if not regs:
            vazios += 1
            ano, mes = antes(ano, mes)
            continue
        vazios = 0
        comp = f"{ano}-{mes:02d}"
        publicados.append(comp)
        for r in regs:
            cargo = conserta(str(r.get("nomeDoCargo") or ""))
            nome = conserta(str(r.get("nomeServidor") or ""))
            m = de_mandato(orgao, cargo, nome, vereadores)
            if not m or not nome or competencia(r.get("ano"), r.get("mes")) != comp:
                continue
            d = (_json(s, f"{b}/v2/servidores/{r['id']}.json") or {}).get("table") or {}
            tipo = sem_acento(str(d.get("tipoFolha") or "")).strip().upper()
            if tipo and tipo not in ("NORMAL", "MENSAL"):
                continue
            bruto, liquido = num(d.get("remuneracaoTotal")), num(d.get("remuneracaoLiquida") or r.get("remuneracaoLiquida"))
            chave = (comp, nome, cargo, bruto, liquido)
            if chave in vistos:
                continue
            vistos.add(chave)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                orgao=orgao["orgao"], empresa="portalv2pi", mandato=m, nome=nome, cargo=cargo, competencia=comp,
                bruto=bruto, liquido=liquido, situacao=str(d.get("tipoFolha") or ""), fonte=fonte,
                coletado_em=hoje.isoformat()))
        ano, mes = antes(ano, mes)
    if not publicados:
        raise SemConsulta(f"nenhuma folha publicada nos últimos {VOLTA} meses em {fonte}")
    return out, {"consulta": fonte, "ultimo_mes": publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted({x.cargo for x in out}))}
