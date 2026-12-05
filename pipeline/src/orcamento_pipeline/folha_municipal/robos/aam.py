"""Robô do portal Transparência Municipal AAM (transparenciamunicipalaam.org.br, 38 órgãos do Amazonas).

O portal não tem consulta de remuneração: é uma estante de arquivos. Cada órgão tem uma página
`/p/<órgão>/t/servidores-publicos` com uma árvore de pastas (ano > "Folha De Pagamento" > "01 Janeiro"...) e, em cada
pasta, PDFs enviados pelo próprio órgão. A lista de arquivos vem de `POST /get-files-list` com o código da pasta
(`data-path`) e o `_token` da página (o Laravel pede o cookie da sessão; sem ele responde 419).

Os PDFs mudam de órgão para órgão (em 12/2026: a folha analítica do sistema Fiorilli em Anori, uma tabela própria na
Câmara de Lábrea, uma lista só com o salário-base em Tefé), e alguns trazem CPF e PIS completos. O botão "Excel" do
portal devolve erro 500. Por isso este robô não lê PDF: ele confere a página de cada órgão, acha o último mês com
folha publicada e marca o órgão como `sem-consulta`, com o motivo. Nenhum PDF é baixado.
"""

from __future__ import annotations

import html
import http.cookiejar
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Http, Linha, SemConsulta, sem_acento

EMPRESAS = ("outra:transparenciamunicipalaam.org.br",)
SITE = "https://transparenciamunicipalaam.org.br"
PAGINA = SITE + "/p/{orgao}/t/servidores-publicos"
LISTA = SITE + "/get-files-list"
MESES = {"JANEIRO": 1, "FEVEREIRO": 2, "MARCO": 3, "ABRIL": 4, "MAIO": 5, "JUNHO": 6, "JULHO": 7, "AGOSTO": 8,
         "SETEMBRO": 9, "OUTUBRO": 10, "NOVEMBRO": 11, "DEZEMBRO": 12}


class Sessao(Http):
    """O `comum.Http` (pausa e novas tentativas) com cookie de sessão e corpo de formulário (o Laravel pede os dois)."""

    def __init__(self, pausa: float = 0.5, tentativas: int = 3, tempo: int = 60):
        super().__init__(pausa, tentativas, tempo)
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str]:
        h = {"User-Agent": UA, "Accept": "text/html,application/json,*/*"}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form).encode()
            h |= {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                  "X-Requested-With": "XMLHttpRequest"}
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read().decode("utf-8", "replace")
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


def codigo_do_orgao(link: str) -> str:
    """O nome do órgão no portal ("anori", "labrea-camara") a partir do link do PNTP."""
    m = re.search(r"transparenciamunicipalaam\.org\.br/p/([^/#?]+)", link or "")
    if not m:
        raise SemConsulta("o link do PNTP é um arquivo solto do portal AAM, não a página do órgão")
    return m.group(1)


def arvore(pagina: str) -> list[tuple[tuple[str, ...], str]]:
    """As pastas da página: [(("2026", "Folha De Pagamento", "01 Janeiro"), código da pasta), ...]."""
    pilha: list[str | None] = []
    out = []
    for m in re.finditer(r'<ul\b[^>]*>|</ul>|<label data-path="([^"]*)"[^>]*>(.*?)</label>', pagina, re.S):
        t = m.group(0)
        if t.startswith("<ul"):
            pilha.append(None)
        elif t == "</ul>":
            if pilha:
                pilha.pop()
        else:
            nome = html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip()
            if pilha:
                pilha[-1] = nome
            out.append((tuple(p for p in pilha[:-1] if p) + (nome,), m.group(1)))
    return out


def pastas_da_folha(pastas: list[tuple[tuple[str, ...], str]]) -> list[tuple[int, int, str]]:
    """As pastas da folha de pagamento, da mais nova para a mais velha: [(ano, mês, código)].

    Mês 0 é a pasta do ano inteiro ("2025 / Folha De Pagamento"), onde alguns órgãos põem os PDFs sem separar por mês.
    """
    out = []
    for cam, cod in pastas:
        if len(cam) < 2 or not re.fullmatch(r"\d{4}", cam[0]) or not sem_acento(cam[1]).startswith("FOLHA"):
            continue
        if len(cam) == 2:
            out.append((int(cam[0]), 0, cod))
        elif len(cam) == 3:
            nome = re.sub(r"^\d+\s*", "", sem_acento(cam[2])).strip()
            mes = MESES.get(nome) or (int(m.group(1)) if (m := re.match(r"(\d{1,2})\b", cam[2])) else 0)
            if 1 <= mes <= 12:
                out.append((int(cam[0]), mes, cod))
    return sorted(out, key=lambda x: (x[0], x[1]), reverse=True)


class Aam:
    def __init__(self, http: Sessao | None = None):
        self.http = http or Sessao()

    def pagina(self, orgao: str) -> str:
        st, corpo = self.http.pedir(PAGINA.format(orgao=orgao))
        if st == 404:
            raise SemConsulta(f"o órgão '{orgao}' não existe no portal AAM (404)")
        if st != 200:
            raise ConnectionError(f"AAM {orgao}: página respondeu {st}")
        return corpo

    def arquivos(self, token: str, codigo: str) -> list[str]:
        st, corpo = self.http.pedir(LISTA, {"path": codigo, "_token": token})
        if st != 200:
            raise ConnectionError(f"AAM get-files-list: {st}")
        return [a.get("arquivo", "") for a in (json.loads(corpo or "{}").get("data") or [])]


def coletar(orgao: dict, meses: int, a: Aam | None = None) -> tuple[list[Linha], dict]:
    """Confere o órgão no portal e levanta SemConsulta com o motivo: o portal só tem a folha em PDF."""
    a = a or Aam()
    nome = codigo_do_orgao(orgao["link"])
    pagina = a.pagina(nome)
    m = re.search(r'name="_token" value="([^"]+)"', pagina)
    pastas = pastas_da_folha(arvore(pagina))
    if not m or not pastas:
        raise SemConsulta(f"AAM {nome}: a página não tem pasta de folha de pagamento")
    hoje = date.today()
    for ano, mes, cod in pastas:
        if ano < hoje.year - 1 or (ano, mes) > (hoje.year, hoje.month):
            continue
        pdfs = [x for x in a.arquivos(m.group(1), cod) if x.lower().endswith(".pdf")]
        if pdfs:
            quando = f"{ano}-{mes:02d}" if mes else f"{ano} (PDFs soltos na pasta do ano)"
            raise SemConsulta(f"AAM {nome}: só PDF da folha, sem consulta nem planilha; último mês publicado {quando}")
    raise SemConsulta(f"AAM {nome}: só PDF; nenhum PDF de folha em {hoje.year - 1} ou {hoje.year}")
