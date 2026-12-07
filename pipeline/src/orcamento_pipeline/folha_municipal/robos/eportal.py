"""Robô do ePortal (transparencia.<órgão>.eportal.net.br): três órgãos de São Paulo (Casa Branca, Descalvado).

O portal é ASP.NET (IIS), sem captcha nem login na consulta de colaboradores:

1. `GET /transparencia/Colaborador/Colaboradores` traz o filtro do mês (`<select name="exercicioComMes">`, valores
   AAAA-MM, o último publicado vem selecionado) e, em alguns órgãos, o de cargo (`<select name="carg">`, as opções
   sem `value`: vale o texto, às vezes com espaços no fim). As Câmaras não têm o filtro de cargo.
2. `GET /transparencia/Colaborador/ExportarColaboradores?...&exercicio=AAAA-MM&formato=Txt` (o botão "Txt" da tela)
   devolve a folha do mês inteira em texto separado por `;` (latin-1), com cabeçalho: Nome; Cargo; DataAdmissao;
   Depto; [Matricula;] Vinculo; Situacao; Bruto; Liquido. Não há CPF. O filtro `cargo=` é por trecho do nome e
   diferencia maiúsculas: mandamos o texto exato da opção.

Desde meados de 2026 a Prefeitura de Descalvado publica o líquido como 0,00 com o bruto preenchido (a tela de detalhe
também): guardamos o líquido vazio, não zero.
"""

from __future__ import annotations

import html
import re
import urllib.parse
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:eportal.net.br",)
DOMINIO = "eportal.net.br"
CAMINHO = "/transparencia/Colaborador/"


def raiz(link: str) -> str:
    """http(s)://transparencia.<órgão>.eportal.net.br, com o esquema do link (Casa Branca só responde em http).
    O mesmo portal também roda no domínio do órgão (Prefeitura de Mogi Mirim: transparencia.mogimirim.sp.gov.br): aí
    vale o link que já aponta para a consulta de colaboradores (`/transparencia/Colaborador/...`)."""
    p = urllib.parse.urlsplit((link or "").strip())
    host = p.netloc.lower()
    if not (host.endswith("." + DOMINIO) or (host and p.path.startswith(CAMINHO))):
        raise SemConsulta(f"link fora do ePortal: {link}")
    return f"{p.scheme or 'https'}://{host}"


def _num(v: str) -> float | None:
    v = (v or "").strip().replace(".", "").replace(",", ".")
    try:
        return round(float(v), 2) if v else None
    except ValueError:
        return None


def _opcoes(pagina: str, nome: str) -> list[tuple[str, str, bool]]:
    """[(value, texto, selecionado)] do <select name=...>; vazio se não houver."""
    m = re.search(rf'<select[^>]*\bname="{nome}"[^>]*>(.*?)</select>', pagina, re.S)
    if not m:
        return []
    out = []
    for attrs, texto in re.findall(r"<option([^>]*)>([^<]*)", m.group(1)):
        v = re.search(r'value="([^"]*)"', attrs)
        out.append((html.unescape(v.group(1)) if v else "", html.unescape(texto), "selected" in attrs))
    return out


def meses_da_pagina(pagina: str) -> list[str]:
    """Os meses publicados (AAAA-MM), do mais novo para o mais velho."""
    return sorted({v for v, _, _ in _opcoes(pagina, "exercicioComMes") if re.fullmatch(r"\d{4}-\d{2}", v)},
                  reverse=True)


def mandato_do_cargo(cargo: str, camara: bool, vinculo: str = "") -> str | None:
    """O mandato pelo nome do cargo. Na Câmara também valem "PRESIDENTE..." e o vínculo "Agente Politico -
    Vereador" (lá só os vereadores têm); na prefeitura não (presidente de conselho, de autarquia...)."""
    m = mandato(cargo)
    if m or not camara:
        return m
    c, v = sem_acento(cargo), sem_acento(vinculo)
    if re.match(r"\s*(VICE[\s\-_.]*)?PRESIDENTE\b|\s*AGENTE\s+POLITICO\b", c) or re.search(r"AGENTE\s+POLITICO.*VEREAD", v):
        return "vereador"
    return None


def cargos_de_mandato(pagina: str) -> list[str] | None:
    """As opções do filtro de cargo que são de mandato (texto exato), ou None se a página não tem o filtro."""
    ops = _opcoes(pagina, "carg")
    if not ops:
        return None
    return [t for _, t, _ in ops if t.strip() and mandato(t)]


def ler_txt(texto: str) -> list[dict]:
    """As linhas do Txt exportado. Só lemos nome, cargo, vínculo, situação, bruto e líquido (nada de matrícula,
    admissão ou departamento)."""
    linhas = [ln for ln in texto.splitlines() if ln.strip()]
    if not linhas:
        return []
    cab = [c.strip().upper() for c in linhas[0].split(";")]
    if "NOME" not in cab or "BRUTO" not in cab:
        raise ValueError(f"exportação sem o cabeçalho esperado: {linhas[0][:120]!r}")
    i = {c: cab.index(c) for c in ("NOME", "CARGO", "VINCULO", "SITUACAO", "BRUTO", "LIQUIDO") if c in cab}
    out = []
    for ln in linhas[1:]:
        partes = ln.split(";")
        if partes and partes[-1] == "":
            partes = partes[:-1]   # cada linha termina com ';'
        if len(partes) == len(cab):
            pega = lambda c: partes[i[c]].strip() if c in i else ""
            nome, cargo, vinc, sit, bruto, liq = (pega(c) for c in ("NOME", "CARGO", "VINCULO", "SITUACAO", "BRUTO", "LIQUIDO"))
        elif len(partes) > len(cab):
            # um ';' dentro de algum texto: nome e cargo são os primeiros; bruto e líquido, os últimos
            nome, cargo, vinc, sit, bruto, liq = partes[0].strip(), partes[1].strip(), "", "", partes[-2], partes[-1]
        else:
            continue
        b, l = _num(bruto), _num(liq)
        if l == 0 and b:
            l = None   # líquido 0,00 com bruto: o portal não publicou o líquido
        out.append({"nome": re.sub(r"\s+", " ", nome), "cargo": re.sub(r"\s+", " ", cargo), "vinculo": vinc.strip(),
                    "situacao": sit.strip(), "bruto": b, "liquido": l})
    return out


class Portal:
    def __init__(self, base: str, http: Http | None = None):
        # O servidor (um só para os três órgãos) às vezes leva minutos para a exportação da prefeitura.
        self.base, self.http = base, http or Http(pausa=1.0, tentativas=2, tempo=240)

    def _get(self, url: str) -> bytes:
        st, corpo = self.http.chamar(url, cabecalhos={"Accept": "text/html,text/plain,*/*"})
        if st != 200:
            raise ConnectionError(f"{url}: {st}")
        return corpo

    def pagina(self) -> str:
        return self._get(self.base + CAMINHO + "Colaboradores").decode("utf-8", "replace")

    def url_txt(self, mes: str, cargo: str = "") -> str:
        q = {"nome": "", "mat": "", "vinc": "", "cargo": cargo, "situ": "", "minimo": "0", "maximo": "0", "depto": "",
             "exercicio": mes, "formato": "Txt"}
        return self.base + CAMINHO + "ExportarColaboradores?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)

    def folha(self, mes: str, cargo: str = "") -> list[dict]:
        return ler_txt(self._get(self.url_txt(mes, cargo)).decode("cp1252", "replace"))


def coletar(orgao: dict, meses: int, portal: Portal | None = None) -> tuple[list[Linha], dict]:
    base = raiz(orgao["link"])
    p = portal or Portal(base)
    pag = p.pagina()
    consulta = base + CAMINHO + "Colaboradores"
    if "exercicioComMes" not in pag or "ExportarColaboradores" not in pag:
        raise SemConsulta("a página de colaboradores não tem o filtro de mês nem a exportação")
    publicados = meses_da_pagina(pag)
    if not publicados:
        raise SemConsulta("a página de colaboradores não lista nenhum mês")
    camara = orgao.get("orgao") == "camara"
    filtros = cargos_de_mandato(pag)
    if filtros == []:
        filtros = None if camara else []   # Câmara: o presidente pode vir sem "vereador"; olhamos a folha inteira
    achados, vistos, meses_vistos = [], set(), set()
    for mes in publicados[:meses]:
        for cargo in (filtros if filtros is not None else [""]):
            for r in p.folha(mes, cargo):
                m = mandato_do_cargo(r["cargo"], camara, r["vinculo"])
                if not m:
                    continue
                chave = (r["nome"], r["cargo"], mes, r["bruto"], r["liquido"])
                if chave in vistos:
                    continue
                vistos.add(chave)
                meses_vistos.add(mes)
                achados.append(r | {"mandato": m, "competencia": mes})
    hoje = date.today().isoformat()
    out = [Linha(ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                 orgao=orgao["orgao"], empresa="eportal", mandato=r["mandato"], nome=r["nome"], cargo=r["cargo"],
                 competencia=r["competencia"], bruto=r["bruto"], liquido=r["liquido"], situacao=r["situacao"],
                 fonte=consulta, coletado_em=hoje)
           for r in achados]
    ultimos = sorted(meses_vistos, reverse=True)
    resumo = {"consulta": consulta, "meses_publicados": len(ultimos), "ultimo_mes": ultimos[0] if ultimos else "",
              "cargos": "; ".join(sorted({ln.cargo for ln in out}))}
    return out, resumo
