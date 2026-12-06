"""Robô dos sites de Câmara feitos pela Siscam (SP), que publicam a folha em PDF nas "Contas Públicas".

Visto em 06/12/2026 nas Câmaras de Ipeúna, Nipoã e Iracemápolis. O captcha (hCaptcha / reCAPTCHA) que os sites
carregam é só dos formulários (fale conosco, área restrita): a lista e os PDFs abrem sem captcha nem login.

Duas versões da lista, as duas em HTML simples:
1. antiga: `/ContaPublica/Listar/<tipo>` dá os anos (`Visualizar?idtipo=<tipo>&ano=<ano>`); cada ano lista os PDFs
   (`/Arquivos/ContasPublicas/<nome>.pdf`) com um nome livre ("novembro", "FOLHA JULHO 2026", "2ª parcela do 13º");
2. nova: `/ContasPublicas/Anos?tipoId=<tipo>` dá os anos (`File?tipoId=<tipo>&ano=<ano>`); cada ano lista os arquivos
   (`/ContasPublicas/File?id=<n>&handler=Imagem`, um PDF) com o nome ao lado ("Demonstrativo de Despesas Com Pessoal -
   Novembro - Vereadores").
O nome nem sempre diz o mês ("FOLHA SETEMBRTTO 2026"): o mês vem do cabeçalho do PDF. Ficam de fora os arquivos de 13º,
férias, adiantamento, estagiários e "Servidores" (na lista nova os vereadores têm arquivo próprio).

Três relatórios, todos texto e sem CPF:
1. Ipeúna: "Competência de novembro de 2025", uma linha por pessoa: Colaborador, Função, Admissão, Demissão, Bruto,
   Líquido;
2. Nipoã: o "BW Folha Pagamento" da BW Informática ("Ano: 2026 / Mês: 9"), lido por `robos/bw.py`;
3. Iracemápolis: "CÂMARA MUNICIPAL DE IRACEMÁPOLIS NOVEMBRO 2026", um bloco por vereador ("10601.1 - NOME", as verbas
   "20 - SUBSÍDIO VEREADOR", "2001 - TOTAL VENCIMENTO" = bruto e "2003 - TOTAL LIQUIDO").
"""

from __future__ import annotations

import html
import io
import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta, eleitos_2024, mandato, sem_acento, so_letras
from . import bw
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("siscam",)
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
_V = r"-?\d{1,3}(?:\.\d{3})*,\d{2}"
_NAO = re.compile(r"13|DECIMO|FERIAS|ADIANT|ESTAGI|\bSERVIDORES\b|RESCIS")
_ANTIGO = re.compile(r"/ContaPublica/(?:Listar/|Visualizar\?idtipo=)(\d+)", re.I)
_NOVO = re.compile(r"/ContasPublicas/(?:Anos|File)\?tipoId=(\d+)", re.I)
_COMPETENCIA = re.compile(r"COMPETENCIA DE (" + "|".join(MESES) + r") DE (\d{4})")
_MES_ANO = re.compile(r"\b(" + "|".join(MESES) + r")\b\s*(?:DE\s*|/\s*)?(\d{4})")
_COLABORADOR = re.compile(rf"^(.+?)\s+\d{{2}}/\d{{2}}/\d{{4}}(?:\s+\d{{2}}/\d{{2}}/\d{{4}})?\s+({_V})\s+({_V})\s*$")
_PESSOA = re.compile(r"^(?:\d{5,}|\d+\.\d+)\s*-\s*(\D+?)\s*$")
_SUBSIDIO = re.compile(rf"^\d+\s*-\s*SUBS[IÍ]DIO\s+(.+?)\s+{_V}\s*$", re.I)
_TOTAL = re.compile(rf"^\d+\s*-\s*TOTAL\s+(VENCIMENTOS?|LIQUIDO|LÍQUIDO)\s+({_V})\s*$", re.I)
NA_CAMARA = {"PRESIDENTE": "PRESIDENTE DA CAMARA"}
MES_SEM_MANDATO = {"nome": "-", "cargo": "(folha publicada sem cargo de mandato)", "bruto": None, "liquido": None}


def raiz(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"o link não é um endereço: {link}")
    return f"{u.scheme or 'https'}://{u.netloc}"


def anos(pagina: str, novo: bool) -> list[int]:
    padrao = r"File\?tipoId=\d+&(?:amp;)?ano=(\d{4})" if novo else r"Visualizar\?idtipo=\d+&(?:amp;)?ano=(\d{4})"
    return sorted({int(a) for a in re.findall(padrao, pagina)}, reverse=True)


def itens(pagina: str, novo: bool) -> list[tuple[str, str]]:
    """[(endereço do arquivo, nome)] da página de um ano, na ordem da página, sem repetir."""
    if novo:
        achados = [(h, n) for n, h in re.findall(
            r"fa-file[\w-]*[^>]*></i>\s*([^<]+?)\s*</div>\s*<a\s+href=\"([^\"]+)\"", pagina)]
    else:
        achados = re.findall(r"href=\"(/Arquivos/ContasPublicas/[^\"]+)\"[^>]*>\s*(?:<[^>]+>\s*)*([^<]*)", pagina)
    out: dict[str, str] = {}
    for h, n in achados:
        h, n = html.unescape(h), html.unescape(n).strip()
        if n or h not in out:
            out[h] = n or out.get(h, "")
    return list(out.items())


def da_folha(nome: str) -> bool:
    return not _NAO.search(sem_acento(nome or ""))


def mes_do_pdf(texto: str) -> tuple[int, int] | None:
    am = bw.mes_do_pdf(texto)
    if am:
        return am
    t = re.sub(r"\s+", " ", sem_acento(texto or ""))
    m = _COMPETENCIA.search(t) or _MES_ANO.search(t[:300])
    return (int(m.group(2)), MESES.index(m.group(1)) + 1) if m else None


def _separar(texto: str) -> tuple[str, str]:
    """(nome, função) de "Valdeci Reis Pina Presidente da Câmara": a função é o maior fim que é cargo de mandato."""
    p = texto.split()
    for k in range(1, len(p)):
        if mandato(" ".join(p[k:])):
            return " ".join(p[:k]), " ".join(p[k:])
    return texto, ""


def _colaboradores(texto: str) -> list[dict]:
    out = []
    for ln in (texto or "").splitlines():
        m = _COLABORADOR.match(ln.strip())
        if m:
            nome, cargo = _separar(m.group(1))
            out.append({"nome": nome, "cargo": cargo, "bruto": num(m.group(2)), "liquido": num(m.group(3))})
    return out


def _blocos(texto: str, orgao: dict) -> list[dict]:
    """Um bloco por pessoa: o cargo vem da verba de subsídio ou, sem ela, do nome igual ao de um eleito (TSE)."""
    out: list[dict] = []
    for ln in (texto or "").splitlines():
        ln = ln.strip()
        m = _PESSOA.match(ln)
        if m:
            out.append({"nome": m.group(1).strip(), "cargo": "", "bruto": None, "liquido": None})
            continue
        if not out:
            continue
        m = _SUBSIDIO.match(ln)
        if m and not out[-1]["cargo"]:
            out[-1]["cargo"] = m.group(1).strip()
        m = _TOTAL.match(ln)
        if m:
            out[-1]["liquido" if "LIQ" in sem_acento(m.group(1)) else "bruto"] = num(m.group(2))
    sem_cargo = [r for r in out if not r["cargo"]]
    if sem_cargo:
        eleitos = {so_letras(n): c for c, n in eleitos_2024(orgao["uf"], orgao["municipio"])}
        for r in sem_cargo:
            if so_letras(r["nome"]) in eleitos:
                r["cargo"] = f"{eleitos[so_letras(r['nome'])]} (pelo nome, TSE 2024)"
    return out


def ler_pdf(texto: str, orgao: dict) -> list[dict] | None:
    """As linhas ({nome, cargo, bruto, liquido}) de um dos três relatórios; None se o PDF não é a folha mensal."""
    if not (texto or "").strip():
        raise SemConsulta("o PDF da folha é imagem (sem texto)")
    if "BW Folha Pagamento" in texto:
        return bw.ler_pdf(texto, orgao)
    t = sem_acento(texto)
    if "COLABORADOR" in t and "BRUTO" in t and "LIQUIDO" in t:
        return _colaboradores(texto)
    if "TOTAL VENCIMENTO" in t and "TOTAL LIQUIDO" in t:
        return _blocos(texto, orgao)
    raise SemConsulta("o PDF da folha não é um dos relatórios conhecidos (Colaborador/Função, BW Folha Pagamento "
                      "ou um bloco por vereador)")


def _texto_pdf(corpo: bytes) -> str:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(corpo)) as pdf:
        return "\n".join((pg.extract_text() or "") for pg in pdf.pages)


class Portal:
    """As folhas de um site da Siscam, por mês (o do cabeçalho do PDF)."""

    def __init__(self, link: str, s: Sessao | None = None):
        self.link = link.strip()
        self.raiz = raiz(self.link)
        self.s = s or Sessao(tempo=60)
        self.meses: dict[tuple[int, int], list[str]] = {}
        m_novo, m_antigo = _NOVO.search(self.link), _ANTIGO.search(self.link)
        if not (m_novo or m_antigo):
            raise SemConsulta(f"o link não é uma lista de Contas Públicas da Siscam (/ContaPublica/Listar/<tipo> ou "
                              f"/ContasPublicas/Anos?tipoId=<tipo>): {link}")
        self.novo, self.tipo = bool(m_novo), (m_novo or m_antigo).group(1)

    def _pagina(self, url: str) -> str:
        st, _, corpo = self.s.pedir(url)
        if st >= 500 or st == 0:
            raise ConnectionError(f"{url}: {st}")
        if st != 200:
            raise SemConsulta(f"{url} respondeu {st}")
        return corpo.decode("utf-8", "replace")

    def abrir(self, hoje: date | None = None) -> None:
        hoje = hoje or date.today()
        if self.novo:
            lista = f"{self.raiz}/ContasPublicas/Anos?tipoId={self.tipo}"
            do_ano = f"{self.raiz}/ContasPublicas/File?tipoId={self.tipo}&ano={{ano}}"
        else:
            lista = f"{self.raiz}/ContaPublica/Listar/{self.tipo}"
            do_ano = f"{self.raiz}/ContaPublica/Visualizar?idtipo={self.tipo}&ano={{ano}}"
        for ano in [a for a in anos(self._pagina(lista), self.novo) if a >= hoje.year - 1]:
            for h, nome in itens(self._pagina(do_ano.format(ano=ano)), self.novo):
                if not da_folha(nome):
                    continue
                st, _, corpo = self.s.pedir(urllib.parse.urljoin(self.raiz + "/", h))
                if st != 200 or not corpo.startswith(b"%PDF"):
                    continue
                texto = _texto_pdf(corpo)
                am = mes_do_pdf(texto)
                if am:
                    self.meses.setdefault(am, []).append(texto)

    def folha(self, ano: int, mes: int, orgao: dict) -> list[dict]:
        textos = self.meses.get((ano, mes))
        if not textos:
            return []
        out, lidos = [], 0
        for t in textos:
            regs = ler_pdf(t, orgao)
            if regs is None:   # o PDF do BW não é a folha mensal
                continue
            lidos += 1
            for r in regs:
                c = sem_acento(r["cargo"]).strip()
                if orgao["orgao"] == "camara" and c in NA_CAMARA:
                    r["cargo"] = f"{NA_CAMARA[c]} (no relatório: {r['cargo']})"
                if mandato(r["cargo"]) and (r["nome"], r["cargo"]) not in {(x["nome"], x["cargo"]) for x in out}:
                    out.append(r)
        return out or ([MES_SEM_MANDATO] if lidos else [])


def coletar(orgao: dict, meses: int, p: Portal | None = None) -> tuple[list, dict]:
    p = p or Portal(orgao["link"])
    if not p.meses:
        p.abrir()
    return percorrer(orgao, orgao.get("empresa") or EMPRESAS[0], orgao["link"], meses,
                     lambda a, m: p.folha(a, m, orgao))
