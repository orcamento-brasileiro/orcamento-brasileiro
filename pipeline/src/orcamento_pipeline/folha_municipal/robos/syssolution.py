"""Robô do portal da transparência da Syssolution / Eddydata (`app.<cidade>.sp.gov.br/transparencia/<entidade>/`),
de prefeituras (entidade 020000) e Câmaras (010000) de SP.

Visto em 06/12/2026 em Restinga, Cristais Paulista, Caconde, Pedregulho e outros: é um aplicativo Angular, sem
captcha nem login para o cidadão. A folha é a rota `#/transparencia/folha-pagamento/pesquisa/<página>/<mês>/<ano>/
<cálculo>` (cálculo FOLHA, 13 SALARIO, FERIAS ou TODAS). A tabela da tela (25 por página, em ordem de nome, sem filtro
de nome ou cargo) mostra Nome, Cargo/Departamento, Cálculo, Valor Bruto, Descontos e Valor Líquido; o botão
"gerar xls" baixa o mês inteiro numa planilha (`funcionarios.xlsx`: calculo, data_admissao, nome, cargo,
carga_horaria, departamento, valor_bruto, valor_liquido), sem CPF.

Os dados vêm de uma API (`reinf.eddydata.com/api/v1/<cidade>/...`) com um token que a página pede sozinha. O robô
não chama a API: abre a página num Chromium headless (Playwright, do grupo opcional `atende`:
`uv run --extra atende ...`), espera a tabela do mês e baixa a planilha pelo botão, como um visitante. A resposta
da API traz dados pessoais (CPF, RG, filiação) que a tela não mostra: o robô não os lê nem guarda.

Mês sem folha: a tela diz "NÃO HÁ LANÇAMENTOS EFETUADOS NESTE PERÍODO!" (esse aviso aparece também enquanto a
tabela carrega, por isso o robô espera a resposta da consulta do mês antes de olhar a tela).
Na Câmara, o cargo "PRESIDENTE" sozinho é o vereador presidente (Restinga).

As Câmaras de MG da Syssolution (`cm<cidade>.mg.gov.br/transparencia/<id>`) não têm esse aplicativo: publicam a
folha em PDF na página "Gestão de Pessoas" (ver `_syssolution_anexos.py`).
"""

from __future__ import annotations

import os
import re
import tempfile

from ..comum import UA, SemConsulta, mandato, sem_acento
from . import _syssolution_anexos as anexos
from ._mensal import num, percorrer

EMPRESAS = ("syssolution",)
ROTA = "#/transparencia/folha-pagamento/pesquisa/1/{mes}/{ano}/FOLHA"
VAZIO = "NAO HA LANCAMENTOS"
NA_CAMARA = {"PRESIDENTE": "PRESIDENTE DA CAMARA", "PRESIDENTE DA CAMARA MUNICIPAL": "PRESIDENTE DA CAMARA"}
MES_SEM_MANDATO = {"nome": "-", "cargo": "(folha publicada sem cargo de mandato)", "bruto": None, "liquido": None}
LINHAS_DA_TABELA = "() => [...document.querySelectorAll('table tbody tr')].filter(r => r.cells.length >= 6).length"


def endereco(link: str) -> str:
    """`https://app.restinga.sp.gov.br/transparencia/020000/` a partir de qualquer rota do portal.

    A entidade vem depois de `/transparencia/` (Restinga) ou antes (Franca, Eddydata:
    `https://eddydata.franca.sp.gov.br/010000/transparencia/`)."""
    m = re.match(r"(https?://[^#?]+?/(?:transparencia/\d{6}|\d{6}/transparencia))(?:/|#|$)", (link or "").strip())
    if not m:
        raise SemConsulta(f"o link não é de um portal Syssolution (/transparencia/<entidade>/ ou "
                          f"/<entidade>/transparencia/): {link}")
    return m.group(1) + "/"


def planilha(caminho: str) -> list[dict]:
    """As linhas da planilha baixada, pelos títulos."""
    import openpyxl
    wb = openpyxl.load_workbook(caminho, read_only=True)
    try:
        linhas = list(wb.worksheets[0].iter_rows(values_only=True))
    finally:
        wb.close()
    if not linhas:
        return []
    cab = [sem_acento(str(c or "")).strip().lower() for c in linhas[0]]
    if not {"nome", "cargo", "valor_bruto", "valor_liquido"} <= set(cab):
        raise SemConsulta(f"a planilha da folha não tem nome, cargo, valor_bruto e valor_liquido: {cab}")
    return [{c: ("" if v is None else str(v).strip()) for c, v in zip(cab, ln)} for ln in linhas[1:] if any(ln)]


def registros(linhas: list[dict], orgao: str) -> list[dict]:
    """{nome, cargo, bruto, liquido, situacao} das linhas de mandato (só o cálculo FOLHA)."""
    out = []
    for ln in linhas:
        if ln.get("calculo") and sem_acento(ln["calculo"]) != "FOLHA":
            continue
        cargo = re.sub(r"\s+", " ", ln.get("cargo", "")).strip()
        if orgao == "camara" and sem_acento(cargo) in NA_CAMARA:
            cargo = f"{NA_CAMARA[sem_acento(cargo)]} (no relatório: {cargo})"
        if not mandato(cargo):
            continue
        out.append({"nome": ln.get("nome", ""), "cargo": cargo, "bruto": num(ln.get("valor_bruto")),
                    "liquido": num(ln.get("valor_liquido")), "situacao": ln.get("departamento", "")})
    return out


class Portal:
    """O portal aberto num Chromium headless."""

    def __init__(self, base: str, tempo_ms: int = 90_000):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as e:   # o grupo opcional não foi instalado
            raise SemConsulta("o robô syssolution precisa do Playwright: uv run --extra atende ...") from e
        self.base = base
        self._pw = sync_playwright().start()
        self._nav = self._pw.chromium.launch(headless=True)
        self._ctx = self._nav.new_context(user_agent=UA, ignore_https_errors=True, accept_downloads=True)
        self.tempo_ms = tempo_ms

    def _planilha(self, ano: int, mes: int) -> list[dict] | None:
        """As linhas do mês (None se o mês não tem folha)."""
        p = self._ctx.new_page()
        p.set_default_timeout(self.tempo_ms)
        try:
            alvo = f"referencia.mes={mes}&"
            with p.expect_response(lambda r: "/holerites/" in r.url and alvo in r.url
                                   and f"referencia.ano={ano}" in r.url):
                p.goto(self.base + ROTA.format(mes=mes, ano=ano), wait_until="domcontentloaded")
            p.wait_for_load_state("networkidle")
            p.wait_for_timeout(800)
            if not p.evaluate(LINHAS_DA_TABELA):
                if VAZIO in sem_acento(p.inner_text("body")):
                    return None
                raise SemConsulta(f"{self.base}: a tela da folha de {mes}/{ano} não mostrou a tabela nem o aviso "
                                  f"de mês sem lançamento")
            with p.expect_download() as d:
                p.click("img[title='gerar xls']")
            fd, caminho = tempfile.mkstemp(suffix=".xlsx")
            os.close(fd)
            try:
                d.value.save_as(caminho)
                return planilha(caminho)
            finally:
                os.remove(caminho)
        finally:
            p.close()

    def mes(self, ano: int, mes: int, orgao: str) -> list[dict]:
        linhas = self._planilha(ano, mes)
        if linhas is None:
            return []
        return registros(linhas, orgao) or [MES_SEM_MANDATO]

    def fechar(self) -> None:
        self._nav.close()
        self._pw.stop()


def _pelos_anexos(orgao: dict, meses: int, a: anexos.Anexos | None) -> tuple[list, dict]:
    a = a or anexos.Anexos(orgao["link"])

    def buscar(ano, mes):
        regs = a.folha(ano, mes)
        if regs is None:
            return []
        for r in regs:
            if orgao["orgao"] == "camara" and sem_acento(r["cargo"]) in NA_CAMARA:
                r["cargo"] = f"{NA_CAMARA[sem_acento(r['cargo'])]} (no relatório: {r['cargo']})"
        return [r for r in regs if mandato(r["cargo"])] or [MES_SEM_MANDATO]

    return percorrer(orgao, orgao.get("empresa") or EMPRESAS[0], orgao["link"], meses, buscar)


def coletar(orgao: dict, meses: int, portal=None) -> tuple[list, dict]:
    if anexos.e_link(orgao.get("link", "")):
        return _pelos_anexos(orgao, meses, portal)
    base = endereco(orgao.get("link", ""))
    p = portal or Portal(base)
    try:
        return percorrer(orgao, orgao.get("empresa") or EMPRESAS[0], base + ROTA.split("pesquisa")[0] + "pesquisa",
                         meses, lambda a, m: p.mes(a, m, orgao["orgao"]))
    finally:
        if portal is None:
            p.fechar()
