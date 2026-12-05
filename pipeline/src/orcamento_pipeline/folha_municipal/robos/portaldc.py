"""Robô da DC Soluções (portaldcsolucoes.com.br): prefeituras e Câmaras da Paraíba e do Rio Grande do Norte.

Cada órgão tem uma pasta no site (`/folhapmcr/`, `/folhacmserrinha/`...), com a página `consulta_folhas_list.php`,
aberta e sem captcha. Há duas versões dessa página:

- A antiga, feita em PHPRunner (Catolé do Rocha, Martins): uma tabela com Ano, Mês, Matrícula, CPF mascarado, Nome,
  Cargo, Tipo Cargo, Vantagens, Descontos e Tipo Folha. A busca vai no endereço e não precisa de sessão:
  `?q=(Cargo~contains~PREFEIT)(Cargo~contains~VEREAD)...&criteria=or&orderby=dAno;dMES&pagesize=500&goto=N`
  traz só os cargos procurados, do mês mais novo para o mais velho. O líquido é Vantagens - Descontos.
- A nova (Câmaras de Serrinha dos Pintos e São José do Brejo do Cruz): filtros de cargo (`cargo=<id>`) e mês, e
  exportação `?export=csv&cargo=<id>&mes=` com todos os meses do cargo: Competência, Servidor, Vínculo, Cargo, Tipo,
  Proventos, Descontos e Líquido (além de matrícula, CPF mascarado e admissão, que não são lidos).

Só a folha mensal entra ("Normal" na antiga, "Mensal" na nova); 13º, férias e folhas extras ficam de fora.
O CPF, a matrícula e a data de admissão nunca são guardados: só nome, cargo, vínculo, competência, bruto e líquido.
"""

from __future__ import annotations

import csv
import html
import io
import re
import urllib.parse
from datetime import date

from ..comum import BUSCA_CARGOS, Http, Linha, SemConsulta, mandato

SITE = "https://portaldcsolucoes.com.br"
EMPRESAS = ("outra:portaldcsolucoes.com.br",)   # valores da coluna `empresa` do orgaos.csv
EMPRESA = "portaldc"
POR_PAGINA = 500
HTML = {"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}


class Portal:
    def __init__(self, http: Http | None = None):
        self.http = http or Http(pausa=0.6, tempo=90)

    def pagina(self, url: str, aceitar: dict | None = None) -> tuple[int, str]:
        st, corpo = self.http.chamar(url, cabecalhos=aceitar or HTML)
        return st, corpo.decode("utf-8", "replace")


def pasta(link: str) -> str:
    """'https://portaldcsolucoes.com.br/folhapmcr/consulta_folhas_list.php?goto=10' -> 'folhapmcr'."""
    caminho = urllib.parse.urlparse((link or "").strip()).path
    partes = [p for p in caminho.split("/") if p]
    if not partes or partes[0].endswith(".php"):
        raise SemConsulta(f"link sem a pasta do órgão no portal: {link}")
    return partes[0]


def _texto(s: str) -> str:
    # o PHPRunner marca o trecho buscado no meio da palavra (<span class="r-search-highlight">PREFEIT</span>O):
    # <span> sai sem deixar espaço; as outras etiquetas viram espaço
    s = re.sub(r"</?span\b[^>]*>", "", s or "")
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


def _num(s) -> float | None:
    s = str(s or "").replace("R$", "").replace("\xa0", "").strip()
    if not s:
        return None
    try:
        return float(s.replace(".", "").replace(",", "."))
    except ValueError:
        return None


def _hoje() -> str:
    return date.today().isoformat()


# --- versão antiga (PHPRunner) ------------------------------------------------------------------------------------

_LINHA = re.compile(r'<tr[^>]*id="gridRow\d+".*?</tr>', re.S)
_CELULA = re.compile(r'<td[^>]*data-field="(\w+)"[^>]*>(.*?)</td>', re.S)
_TOTAL = re.compile(r"Exibindo\s+\d+\s*-\s*\d+\s+de\s+(\d+)")
_LER = ("Ano", "MES", "Nome", "Cargo", "Tipo_cargo", "Vantagens", "Descontos", "TIPO")   # CPF e matrícula não


def busca_antiga(base: str, pagina: int) -> str:
    q = "".join(f"(Cargo~contains~{t})" for t in BUSCA_CARGOS)
    return (f"{base}consulta_folhas_list.php?q={urllib.parse.quote(q, safe='()~')}&criteria=or"
            f"&orderby=dAno%3BdMES&pagesize={POR_PAGINA}&goto={pagina}")


def linhas_antigas(texto: str) -> tuple[list[dict], int | None]:
    """As linhas da tabela (só os campos de _LER) e o total de registros da busca."""
    out = []
    for tr in _LINHA.findall(texto):
        out.append({f: _texto(v) for f, v in _CELULA.findall(tr) if f in _LER})
    m = _TOTAL.search(texto)
    return out, int(m.group(1)) if m else None


def _coletar_antiga(p: Portal, base: str, meses: int) -> list[dict]:
    """Os registros de cargos de mandato da folha mensal, dos `meses` meses mais novos."""
    regs, vistos = [], set()
    for n in range(1, 50):
        st, texto = p.pagina(busca_antiga(base, n))
        if st >= 400:
            raise ConnectionError(f"portaldc {base}: busca deu {st}")
        linhas, total = linhas_antigas(texto)
        for r in linhas:
            if (r.get("TIPO") or "").upper() != "NORMAL" or not mandato(r.get("Cargo", "")):
                continue
            try:
                comp = (int(r["Ano"]), int(r["MES"]))
            except (KeyError, ValueError):
                continue
            vistos.add(comp)
            regs.append({"competencia": comp, "nome": r.get("Nome", ""), "cargo": r.get("Cargo", ""),
                         "vinculo": r.get("Tipo_cargo", ""), "bruto": _num(r.get("Vantagens")),
                         "descontos": _num(r.get("Descontos"))})
        # a busca vem do mês mais novo para o mais velho: para quando já passou dos meses pedidos
        if not linhas or total is None or n * POR_PAGINA >= total or len(vistos) > meses:
            break
    for r in regs:
        b, d = r.pop("bruto"), r.pop("descontos")
        r["bruto"], r["liquido"] = b, round(b - d, 2) if b is not None and d is not None else None
    return regs


# --- versão nova (com filtros e CSV) ------------------------------------------------------------------------------

_SELECT_CARGO = re.compile(r'<select[^>]*name="cargo"[^>]*>(.*?)</select>', re.S)
_OPCAO = re.compile(r'<option[^>]*value="([^"]*)"[^>]*>(.*?)</option>', re.S)


def cargos_novos(texto: str) -> dict[str, str]:
    """{id: nome} dos cargos de mandato no filtro de cargo da página nova."""
    m = _SELECT_CARGO.search(texto)
    if not m:
        return {}
    return {v: _texto(n) for v, n in _OPCAO.findall(m.group(1)) if v and mandato(_texto(n))}


def linhas_csv(texto: str) -> list[dict]:
    """O CSV da exportação, só com os campos usados (sem CPF, matrícula nem admissão)."""
    out = []
    for r in csv.DictReader(io.StringIO(texto.lstrip("﻿")), delimiter=";"):
        m = re.fullmatch(r"(\d{1,2})/(\d{4})", (r.get("Competência") or "").strip())
        if not m:
            continue
        out.append({"competencia": (int(m.group(2)), int(m.group(1))), "nome": (r.get("Servidor") or "").strip(),
                    "cargo": (r.get("Cargo") or "").strip(), "vinculo": (r.get("Vínculo") or "").strip(),
                    "tipo": (r.get("Tipo") or "").strip(), "bruto": _num(r.get("Proventos")),
                    "liquido": _num(r.get("Líquido"))})
    return out


def _coletar_nova(p: Portal, base: str, texto: str) -> list[dict]:
    regs = []
    for cid in cargos_novos(texto):
        st, corpo = p.pagina(f"{base}consulta_folhas_list.php?export=csv&cargo={cid}&mes=",
                             {"Accept": "text/csv,*/*;q=0.8"})
        if st >= 400:
            raise ConnectionError(f"portaldc {base}: exportação do cargo {cid} deu {st}")
        for r in linhas_csv(corpo):
            if r.pop("tipo").upper() == "MENSAL" and mandato(r["cargo"]):
                regs.append(r)
    return regs


# --- coleta -------------------------------------------------------------------------------------------------------

def coletar(orgao: dict, meses: int, p: Portal | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    p = p or Portal()
    base = f"{SITE}/{pasta(orgao.get('link'))}/"
    st, texto = p.pagina(base + "consulta_folhas_list.php")
    if st == 404:
        raise SemConsulta(f"a consulta da folha ({base}consulta_folhas_list.php) não existe (404)")
    if st >= 400:
        raise ConnectionError(f"portaldc {base}: {st}")
    if re.search(r'<select[^>]*name="cargo"', texto):
        versao, regs = "nova", _coletar_nova(p, base, texto)
    elif 'data-fieldname="Cargo"' in texto:
        versao, regs = "antiga", _coletar_antiga(p, base, meses)
    else:
        raise SemConsulta(f"{base}consulta_folhas_list.php não tem a tabela da folha com cargo")

    publicados = sorted({r["competencia"] for r in regs}, reverse=True)[:meses]
    resumo = {"consulta": f"{base}consulta_folhas_list.php ({versao})",
              "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}" if publicados else "",
              "meses_publicados": len(publicados), "cargos": ""}
    hoje, fonte, cargos, out = _hoje(), base + "consulta_folhas_list.php", set(), []
    for r in regs:
        if r["competencia"] not in publicados:
            continue
        cargos.add(r["cargo"])
        ano, mes = r["competencia"]
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
            orgao=orgao["orgao"], empresa=EMPRESA, mandato=mandato(r["cargo"]), nome=r["nome"], cargo=r["cargo"],
            competencia=f"{ano}-{mes:02d}", bruto=r["bruto"], liquido=r["liquido"], situacao=r["vinculo"],
            fonte=fonte, coletado_em=hoje))
    resumo["cargos"] = "; ".join(sorted(cargos))
    return out, resumo
