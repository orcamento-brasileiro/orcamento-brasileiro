"""Robô da Lemarq (lemarq.inf.br): prefeituras e Câmaras do Rio Grande do Norte.

A Lemarq tem hoje o "Portal da Folha" (`<órgão>.portalfolha.lemarq.inf.br`), uma página em React que lê uma API
JSON aberta, sem login nem captcha, no mesmo endereço:
- `/api/orgao`: nome do órgão e data do último envio. No endereço raiz (`portalfolha.lemarq.inf.br`) a mesma chamada
  devolve a lista de todos os órgãos (`landlord: true`, `orgaos: [{nome: "CM - Patu", dominio: ...}]`).
- `/api/remuneracoes/filtros`: os valores possíveis de ano, mês, cargo e unidade.
- `/api/remuneracoes?filtros[cargo][]=...&filtros[ano][]=...&por_pagina=200&pagina=N`: uma linha por pessoa, mês e
  tipo de folha ("Mensal", "13° Adiantamento Parcial", "Rescisão"...), com nome, matrícula, secretaria, cargo,
  proventos, descontos e líquido. Não vem CPF. Sem filtro, a primeira linha é do último mês publicado.

Os links do PNTP são de três gerações do portal:
- `<órgão>.portalfolha.lemarq.inf.br/...`: já é o endereço.
- `transparenciarh.lemarq.inf.br/00_treemenu/?rhportal_empresa=N`: o portal antigo, que hoje redireciona para o novo.
- `transparenciarh.../grid_rhfec_fichafinanceira.php` (sem órgão) e `transparencia.lemarq.inf.br/menu/...`: não dizem
  o órgão; o endereço é procurado na lista do endereço raiz ("CM - Mossoró", "PM - Sao Jose").
Em todos os casos só vale o endereço cujo `/api/orgao` tem a cidade e o tipo de órgão certos.

O `transparencia.sispub.lemarq.inf.br` (portal de transparência geral) só tem a folha em PDF: SemConsulta.

Valor guardado: a folha "Mensal" de cada eleito no mês (bruto = proventos). Sem folha mensal no mês, a soma das
outras folhas que não são extras (rescisão, complementar), e a `situacao` diz quais. 13º, férias e adiantamentos ficam
sempre de fora: um mês só com eles (dezembro com a "13° Parcela Final" antes da folha mensal) não conta como publicado.
"""

from __future__ import annotations

import difflib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date

from ..comum import UA, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:lemarq.inf.br",)   # valores da coluna `empresa` do orgaos.csv
RAIZ = "https://portalfolha.lemarq.inf.br"
SUFIXO = ".portalfolha.lemarq.inf.br"
POR_PAGINA = 200
MENSAL = "MENSAL"
_EXTRA = re.compile(r"13|DECIMO|FERIAS|ADIANT|PARCELA")

# Na Câmara o presidente às vezes vem só como "PRESIDENTE" (São José do Seridó): é vereador.
_PRESIDENTE = re.compile(r"^\s*(VICE[\s\-]*)?PRESIDENTE\s*(DA\s+MESA)?\s*$")


def mandato_no_orgao(cargo: str, orgao: str) -> str | None:
    m = mandato(cargo)
    if m:
        return m
    if orgao == "camara" and _PRESIDENTE.match(sem_acento(cargo)):
        return "vereador"
    return None


class Lemarq:
    def __init__(self, http: Http | None = None, tempo: int = 30):
        self.http = http or Http(pausa=0.4, tempo=60)
        self.tempo = tempo

    def json(self, url: str):
        st, corpo = self.http.chamar(url, cabecalhos={"Accept": "application/json",
                                                       "X-Requested-With": "XMLHttpRequest"})
        if st >= 400:
            raise ConnectionError(f"Lemarq {url}: {st} {corpo[:150]!r}")
        try:
            return json.loads(corpo or b"null")
        except ValueError:
            return None   # endereço que não existe: o servidor manda uma página que leva à raiz

    def destino(self, url: str) -> str:
        """Para onde o link leva depois dos redirecionamentos ("" se não abrir)."""
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
            with urllib.request.urlopen(req, timeout=self.tempo) as r:
                return r.geturl()
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError, OSError):
            return ""


def _host(url: str) -> str:
    try:
        return (urllib.parse.urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def _cidade(s: str) -> str:
    """'São José do Seridó' -> 'SAOJOSESERIDO' (sem acento, sem 'de/da/do', só letras)."""
    palavras = re.split(r"[^A-Z]+", sem_acento(s))
    return "".join(p for p in palavras if p not in ("", "D", "DE", "DA", "DO", "DAS", "DOS"))


def confere(nome: str, orgao: dict) -> bool:
    """O nome do órgão no portal ("SAO JOSE DO SERIDO CAMARA MUNICIPAL", "MUNICIPIO DE UMARIZAL") é deste órgão?"""
    n = sem_acento(nome or "")
    if not n:
        return False
    camara = bool(re.search(r"\bCAMARA\b|\bLEGISLATIV", n))
    if camara != (orgao["orgao"] == "camara"):
        return False
    if re.search(r"\bFUNDACAO\b|\bINSTITUTO\b|\bPREVIDENCIA\b|\bFUNDO\b", n):
        return False
    resto = re.sub(r"\b(CAMARA|MUNICIPAL|PREFEITURA|MUNICIPIO|PODER|LEGISLATIVO|EXECUTIVO)\b", " ", n)
    return _cidade(orgao["municipio"]) == _cidade(resto) or _cidade(orgao["municipio"]) in _cidade(resto)


def _da_lista(nome: str, orgao: dict) -> bool:
    """O item da lista da raiz ("CM - Patu", "PM - Sao Jose", "CM -Almino Afonso") pode ser deste órgão?"""
    m = re.match(r"\s*(CM|PM)\s*-\s*(.+)$", sem_acento(nome))
    if not m or (m.group(1) == "CM") != (orgao["orgao"] == "camara"):
        return False
    c, mun = _cidade(m.group(2)), _cidade(orgao["municipio"])
    return bool(c) and (mun.startswith(c) or difflib.SequenceMatcher(None, c, mun).ratio() >= 0.85)


def candidatos(e: Lemarq, orgao: dict) -> tuple[list[str], str]:
    """Os endereços `<órgão>.portalfolha...` a testar, e uma nota do que houve com o link (para o motivo)."""
    link = (orgao.get("link") or "").strip()
    out, nota = [], ""
    h = _host(link)
    if h.endswith(SUFIXO):
        out.append(h)
    elif "sispub.lemarq" in h:
        raise SemConsulta(f"o portal {h} só tem a folha em PDF (um arquivo por mês), sem consulta por cargo")
    elif link:
        d = _host(e.destino(link))
        if d.endswith(SUFIXO):
            out.append(d)
        elif not d:
            nota = f"o link {link} não abre"
    lista = e.json(RAIZ + "/api/orgao") or {}
    for o in lista.get("orgaos") or []:
        dom = str(o.get("dominio") or "").lower()
        if dom.endswith(SUFIXO) and dom not in out and _da_lista(str(o.get("nome") or ""), orgao):
            out.append(dom)
    return [h for h in out if "-restrita." not in h], nota   # a área restrita (login) não entra


def achar_host(e: Lemarq, orgao: dict) -> tuple[str, dict]:
    hosts, nota = candidatos(e, orgao)
    for h in hosts:
        info = e.json(f"https://{h}/api/orgao")
        if isinstance(info, dict) and not info.get("landlord") and confere(str(info.get("nome") or ""), orgao):
            return h, info
    motivo = f"o órgão não está no Portal da Folha da Lemarq ({RAIZ})"
    if hosts:
        motivo += f"; endereços testados sem o nome deste órgão: {', '.join(hosts)}"
    if nota:
        motivo += f"; {nota}"
    raise SemConsulta(motivo)


def _antes(ano: int, mes: int, n: int) -> tuple[int, int]:
    i = ano * 12 + (mes - 1) - n
    return i // 12, i % 12 + 1


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return round(float(v), 2)
    except (TypeError, ValueError):
        s = str(v).replace("R$", "").strip().replace(".", "").replace(",", ".")
        try:
            return round(float(s), 2)
        except ValueError:
            return None


def _url(host: str, params: list[tuple[str, str]]) -> str:
    return f"https://{host}/api/remuneracoes?" + urllib.parse.urlencode(params)


def listar(e: Lemarq, host: str, cargos: list[str], anos: list[int]) -> list[dict]:
    """Todas as linhas dos cargos e anos pedidos, página por página."""
    base = [("por_pagina", str(POR_PAGINA))] + [("filtros[cargo][]", c) for c in cargos]
    base += [("filtros[ano][]", str(a)) for a in anos]
    out, pagina = [], 1
    while True:
        d = e.json(_url(host, base + [("pagina", str(pagina))])) or {}
        out += list(d.get("data") or [])
        ultima = int((d.get("meta") or {}).get("last_page") or 1)
        if pagina >= ultima or not d.get("data") or pagina >= 100:
            return out
        pagina += 1


def _so_campos(r: dict) -> dict:
    """Só o que se guarda: nada além de nome, cargo, competência, tipo de folha e valores."""
    return {k: r.get(k) for k in ("nome", "cargo", "ano", "mes", "tipo", "proventos", "liquido")}


def _extra(tipo: str) -> bool:
    """13º, férias e adiantamentos não são o salário do mês."""
    return bool(_EXTRA.search(sem_acento(tipo)))


def _do_mes(folhas: list[dict]) -> tuple[list[dict], str]:
    """As folhas que contam como o pagamento do mês e a situação: a mensal; sem ela, as outras que não são extras
    (rescisão, complementar). Só 13º, férias ou adiantamento: nada."""
    mensal = [f for f in folhas if sem_acento(str(f.get("tipo") or "")).strip() == MENSAL]
    if mensal:
        return mensal, (f"{len(mensal)} folhas mensais somadas" if len(mensal) > 1 else "")
    outras = [f for f in folhas if not _extra(str(f.get("tipo") or ""))]
    tipos = sorted({str(f.get("tipo") or "").strip() for f in outras})
    return outras, ("sem folha mensal; soma de: " + ", ".join(tipos) if outras else "")


def _soma(folhas: list[dict], campo: str) -> float | None:
    vs = [v for v in (_num(f.get(campo)) for f in folhas) if v is not None]
    return round(sum(vs), 2) if vs else None


def coletar(orgao: dict, meses: int, e: Lemarq | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    e = e or Lemarq()
    host, _info = achar_host(e, orgao)
    fonte = f"https://{host}/remuneracoes"
    resumo = {"consulta": fonte, "ultimo_mes": "", "meses_publicados": 0, "cargos": ""}

    filtros = {f.get("chave"): f.get("opcoes") or [] for f in (e.json(f"https://{host}/api/remuneracoes/filtros")
                                                              or {}).get("data") or []}
    cargos = sorted({str(o.get("valor")) for o in filtros.get("cargo", [])
                     if mandato_no_orgao(str(o.get("valor") or ""), orgao["orgao"])})
    anos = sorted({int(o["valor"]) for o in filtros.get("ano", []) if str(o.get("valor", "")).isdigit()},
                  reverse=True)
    if not cargos or not anos:
        # sem eleitos: o último mês vem da primeira linha da folha inteira (a do mês mais recente)
        topo = (e.json(_url(host, [("por_pagina", "10")])) or {}).get("data") or []
        comps = [(int(r["ano"]), int(r["mes"])) for r in topo
                 if str(r.get("ano", "")).isdigit() and str(r.get("mes", "")).isdigit()]
        resumo["ultimo_mes"] = "%d-%02d" % max(comps) if comps else ""
        return [], resumo

    # os eleitos, ano a ano do mais novo, até cobrir `meses` meses a partir do último mês com folha deles
    por, pedidos, ultimo = defaultdict(list), [], None
    for ano in anos:
        if ultimo and ano < _antes(*ultimo, meses - 1)[0]:
            break
        pedidos.append(ano)
        for r in map(_so_campos, listar(e, host, cargos, [ano])):
            try:
                k = (int(r["ano"]), int(r["mes"]))
            except (TypeError, ValueError):
                continue
            cargo = str(r.get("cargo") or "").strip()
            if 1 <= k[1] <= 12 and mandato_no_orgao(cargo, orgao["orgao"]):
                por[(str(r.get("nome") or "").strip(), cargo) + k].append(r)
        meses_com = [k[2:] for k, v in por.items() if _do_mes(v)[0]]
        ultimo = max(meses_com) if meses_com else None
    if not ultimo:
        return [], resumo
    janela = {_antes(*ultimo, n) for n in range(meses)}
    resumo["ultimo_mes"] = f"{ultimo[0]}-{ultimo[1]:02d}"

    hoje = date.today().isoformat()
    out, cargos_vistos, publicados = [], set(), set()
    for (nome, cargo, ano, mes), folhas in sorted(por.items(), key=lambda kv: (-kv[0][2], -kv[0][3], kv[0][:2])):
        usadas, situacao = _do_mes(folhas)
        if (ano, mes) not in janela or not usadas:
            continue
        cargos_vistos.add(cargo)
        publicados.add((ano, mes))
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
            orgao=orgao["orgao"], empresa="lemarq", mandato=mandato_no_orgao(cargo, orgao["orgao"]), nome=nome,
            cargo=cargo, competencia=f"{ano}-{mes:02d}", bruto=_soma(usadas, "proventos"),
            liquido=_soma(usadas, "liquido"), situacao=situacao, fonte=fonte, coletado_em=hoje))
    resumo["meses_publicados"] = len(publicados)
    resumo["cargos"] = "; ".join(sorted(cargos_vistos))
    return out, resumo
