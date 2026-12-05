"""Robô do transparencia.net.br (Link3 Tecnologia): Câmaras e prefeituras da Bahia, do Amapá e de Roraima.

O portal é um só site (Angular) com 611 entidades de BA, SE, AP e AL, cada uma com um número:
`https://www.transparencia.net.br/portal/<número>/pessoal/folha`. A página lê uma API JSON do mesmo site:
- `GET /entidade/<número>`: nome, UF, código IBGE (`govnet`) e os órgãos da entidade. `entidade` nulo = não existe.
- `GET /entidade/list`: todas as entidades (para achar o número quando o link do PNTP traz outro, como o código IBGE).
- `POST /<número>/folha/list` com `{"values": {...}}`: a folha de um mês, em páginas, com filtro por trecho do cargo
  (`folha.cargo`) ou do vínculo (`folha.tipovinculo`). Vem nome, cargo, vínculo, tipo de folha, bruto e líquido.

A página carrega o Cloudflare Turnstile antes de abrir, mas o resultado não é enviado à API (a página abre mesmo
quando o Turnstile falha ou demora), e a API responde sem token, cookie nem login.

A folha não traz CPF. Traz matrícula, data de admissão e lotação, que não são lidas: só nome, cargo, vínculo e valores.
Há folhas "Normal", "Decimo Terceiro" e "Adiantamento Ferias" no mesmo mês; guarda-se só a Normal (a mensal).
"""

from __future__ import annotations

import json
import re
import threading
from datetime import date

from ..comum import BUSCA_CARGOS, Http, Linha, SemConsulta, mandato, sem_acento

SITE = "https://www.transparencia.net.br"
PORTAL = SITE + "/portal/{id}/pessoal/folha"
EMPRESAS = ("outra:transparencia.net.br",)   # valor da coluna `empresa` do orgaos.csv
POR_PAGINA = 100
PROCURA_MESES = 24   # até quantos meses para trás procurar o último mês publicado

_NUMERO = re.compile(r"transparencia\.net\.br/(?:portal|ug)/(\d+)", re.I)
# (campo, trecho): os cargos de mandato e o vínculo "Agente Politico"
BUSCAS = [("folha.cargo", t) for t in BUSCA_CARGOS] + [("folha.tipovinculo", "POLITIC")]

_lista: list[dict] | None = None
_trava = threading.Lock()


class TransparenciaNet:
    def __init__(self, http: Http | None = None):
        self.http = http or Http(pausa=0.4, tempo=60)

    def json(self, caminho: str, corpo=None):
        st, dados = self.http.chamar(SITE + caminho, corpo=corpo)
        if st >= 400:
            raise ConnectionError(f"transparencia.net.br {caminho}: {st} {dados[:150]!r}")
        return json.loads(dados or b"null")

    def entidade(self, numero: str) -> dict | None:
        """{"entidade": {...} | None, "orgaos": [...]}"""
        d = self.json(f"/entidade/{numero}") or {}
        return d if d.get("entidade") else None

    def entidades(self) -> list[dict]:
        global _lista
        with _trava:
            if _lista is None:
                _lista = list((self.json("/entidade/list") or {}).get("data") or [])
            return _lista

    def folha(self, numero: str, filtro: dict, ano: int, mes: int, por_pagina: int = POR_PAGINA) -> list[dict]:
        """Todas as páginas da folha de um mês com o filtro dado."""
        out, pagina = [], 1
        while True:
            values = filtro | {"folha.competencia": mes, "folha.ano": ano, "page": pagina, "rowsPerPage": por_pagina}
            d = self.json(f"/{numero}/folha/list", {"values": values}) or {}
            rows = list(d.get("data") or [])
            out += rows
            total = int(d.get("totalRecords") or 0)
            if len(rows) < por_pagina or len(out) >= total or pagina >= 100:
                return out
            pagina += 1


def numero_do_link(link: str) -> str | None:
    m = _NUMERO.search(link or "")
    return m.group(1) if m else None


def _cidade(s: str) -> str:
    palavras = re.split(r"[^A-Z]+", sem_acento(s))
    return "".join(p for p in palavras if p not in ("", "D", "DE", "DA", "DO", "DAS", "DOS"))


def confere(ent: dict | None, orgao: dict) -> bool:
    """A entidade é deste órgão? Câmara para Câmara, prefeitura para prefeitura, e o mesmo IBGE ou a mesma cidade.

    A UF da entidade nem sempre está certa (Normandia, RR, aparece como BA), por isso vale o IBGE (`govnet`)."""
    if not ent:
        return False
    nome = sem_acento(ent.get("nome") or "")
    if orgao["orgao"] == "camara":
        if not re.search(r"\bCAMARA\b|\bLEGISLATIV", nome):
            return False
    elif not re.match(r"\s*PREFEITURA\b", nome):
        return False
    if str(ent.get("govnet") or "").strip() == str(orgao.get("ibge") or "").strip() != "":
        return True
    fim = re.sub(r"^.*\b(MUNICIPAL|PREFEITURA|CAMARA)\b(\s+(DE|DO|DA))?\s+", "", nome)
    return _cidade(fim) == _cidade(orgao["municipio"])


def achar_entidade(t: TransparenciaNet, orgao: dict) -> tuple[str, dict]:
    """O número da entidade no portal: o do link do PNTP se for deste órgão; senão, o da lista pelo IBGE e o tipo."""
    numero = numero_do_link(orgao.get("link"))
    if numero:
        d = t.entidade(numero)
        if d and confere(d["entidade"], orgao):
            return numero, d
    for e in t.entidades():
        if confere(e, orgao) and str(e.get("govnet") or "") == str(orgao.get("ibge") or ""):
            d = t.entidade(str(e["id"]))
            if d:
                return str(e["id"]), d
    raise SemConsulta(f"nenhuma entidade do transparencia.net.br é deste órgão (link: {orgao.get('link')})")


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


def _cargo(s) -> str:
    """'VEREADOR PRESIDENTE /' -> 'VEREADOR PRESIDENTE' (o portal junta cargo e função com uma barra)."""
    return re.sub(r"\s+", " ", re.sub(r"\s*/\s*$", "", str(s or ""))).strip()


def _mensal(r: dict) -> bool:
    tipo = sem_acento(r.get("tipofolha") or "").strip()
    return tipo in ("", "NORMAL", "MENSAL")


def coletar(orgao: dict, meses: int, t: TransparenciaNet | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    t = t or TransparenciaNet()
    numero, d = achar_entidade(t, orgao)
    ent = d["entidade"]
    if not (ent.get("modulos") or {}).get("pessoal", True):
        raise SemConsulta(f"entidade {numero}: o módulo de pessoal do portal está desligado")
    central = bool(ent.get("central"))
    base = {"consolidado": central, "orgao": "consolidado" if central else str(ent.get("id") or numero)}
    resumo = {"consulta": numero, "ultimo_mes": "", "meses_publicados": 0, "cargos": ""}

    # o último mês com folha (qualquer cargo), de hoje para trás
    hoje = date.today()
    ultimo = None
    for n in range(PROCURA_MESES):
        a, m = _antes(hoje.year, hoje.month, n)
        if t.folha(numero, base, a, m, por_pagina=1):
            ultimo = (a, m)
            break
    if not ultimo:
        return [], resumo

    def eleitos_do_mes(a: int, m: int) -> list[dict]:
        vistos, linhas = set(), []
        for campo, trecho in BUSCAS:
            for r in t.folha(numero, base | {campo: trecho}, a, m):
                chave = r.get("id") or (r.get("nome"), r.get("cargo"), r.get("tipofolha"), r.get("bruto"))
                if chave not in vistos:
                    vistos.add(chave)
                    linhas.append(r)
        return [r for r in linhas if mandato(_cargo(r.get("cargo"))) and _mensal(r)]

    # O último mês pode ter só o 13º ou as férias (dezembro sai antes da folha mensal): pula até 2 meses assim.
    por_mes: dict[tuple[int, int], list[dict]] = {}
    n, inicio = 0, None
    while True:
        a, m = _antes(*ultimo, n)
        por_mes[(a, m)] = eleitos_do_mes(a, m)
        if inicio is None and (por_mes[(a, m)] or n >= 2):
            inicio = n if por_mes[(a, m)] else 0
        if inicio is not None and n - inicio + 1 >= meses:
            break
        n += 1
    ultimo = _antes(*ultimo, inicio)
    por_mes = {k: v for k, v in por_mes.items() if k <= ultimo}

    resumo["ultimo_mes"] = f"{ultimo[0]}-{ultimo[1]:02d}"
    hoje_iso = hoje.isoformat()
    fonte = PORTAL.format(id=numero)
    out, cargos, publicados = [], set(), 0
    for (ano, mes), eleitos in sorted(por_mes.items(), reverse=True):
        if eleitos:
            publicados += 1
        for r in eleitos:
            cargo = _cargo(r.get("cargo"))
            cargos.add(cargo)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="transparencianet",
                mandato=mandato(cargo), nome=str(r.get("nome") or "").strip(), cargo=cargo,
                competencia=f"{ano}-{mes:02d}", bruto=_num(r.get("bruto")), liquido=_num(r.get("liquido")),
                situacao=str(r.get("tipovinculo") or "").strip(), fonte=fonte, coletado_em=hoje_iso))
    resumo["meses_publicados"] = publicados
    resumo["cargos"] = "; ".join(sorted(cargos))
    return out, resumo
