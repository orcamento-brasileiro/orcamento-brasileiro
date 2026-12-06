"""Robô do portal de transparência da SH3 Informática ("Folha Salarial"), achado em 06/12/2026 no lote G2 na Câmara
de Barão do Monte Alto (MG), em http://transparencia.cmbaraodomontealto.mg.gov.br/Folha.

Sem captcha nem login. A página /Folha traz no próprio JavaScript dois tokens (SHA1_TOKEN e INT_TOKEN). A busca é
feita em quatro passos, como o navegador faz:
1. POST /gerar_relatorio.php?Data=<ms>&SHA1_TOKEN=..&INT_TOKEN=.. com INT_PAG=1, Mes, INT_EXR (ano), LG_ALT_PAG=N e
   URL=Folha; a resposta é "001 - <thread>";
2. GET /gerar_relatorio.php?INT_THREAD=<thread>&tokens, que põe o relatório na fila;
3. POST /Aguarda_Resultado_Thread.php?INT_THREAD=<thread> até a resposta ser "001 - /Dados/<arquivo>.html" (ou
   "000 - " quando não há nada);
4. GET /Dados/<arquivo>.html, com um bloco por pessoa ("Nome:", "Cargo:", "Competência: MM/AAAA",
   "Remuneração Bruta: R$", "Total da Remuneração Após Deduções: R$").
O bloco também traz o CPF mascarado, que o robô não lê. Sem filtro de cargo a Câmara inteira cabe numa página (13
pessoas em 01/2026).
"""

from __future__ import annotations

import html
import re
import time
import urllib.parse

from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:sh3",)
_TOKEN = re.compile(r"SHA1_TOKEN=(\w+)&INT_TOKEN=(\d+)")
_BLOCO = re.compile(r"Folha Salarial\s*-")


def _texto(pagina: str) -> str:
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", pagina, flags=re.S | re.I)
    t = html.unescape(re.sub(r"<[^>]+>", "|", t)).replace("\xa0", " ")
    return re.sub(r"\s*(\|\s*)+", "|", re.sub(r"[ \t\r\n]+", " ", t))


def _campo(bloco: str, rotulo: str) -> str:
    m = re.search(rf"\|\s*{rotulo}\s*:\s*\|?\s*(?:R\$\s*)?([^|]*)", bloco)
    return m.group(1).strip() if m else ""


def ler(pagina: str) -> list[dict]:
    out = []
    for bloco in _BLOCO.split(_texto(pagina))[1:]:
        nome = _campo(bloco, "Nome")
        if nome:
            out.append({"nome": nome, "cargo": _campo(bloco, "Cargo"), "competencia": _campo(bloco, "Competência"),
                        "bruto": _campo(bloco, "Remuneração Bruta"),
                        "liquido": _campo(bloco, "Total da Remuneração Após Deduções")})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, espera: float = 2.0) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    link = (orgao.get("link") or "").strip()
    base = "{0.scheme}://{0.netloc}".format(urllib.parse.urlsplit(link))
    st, _, corpo = s.pedir(base + "/Folha")
    if st >= 400:
        raise ConnectionError(f"{base}/Folha: {st}")
    m = _TOKEN.search(corpo.decode("latin-1"))
    if not m:
        raise ConnectionError(f"{base}/Folha: a página não trouxe os tokens da busca")
    tokens = f"SHA1_TOKEN={m.group(1)}&INT_TOKEN={m.group(2)}"

    def texto(url, form=None):
        st, _, corpo = s.pedir(url, form=form)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return corpo.decode("latin-1").strip()

    def buscar(ano, mes):
        r = texto(f"{base}/gerar_relatorio.php?Data={int(time.time() * 1000)}&{tokens}",
                  {"INT_PAG": "1", "Mes": str(mes), "INT_EXR": str(ano), "LG_ALT_PAG": "N", "URL": "Folha"})
        if not r.startswith("001 - "):
            raise ConnectionError(f"{base}: a busca de {mes:02d}/{ano} não começou ({r[:80]!r})")
        th = r[6:].strip()
        texto(f"{base}/gerar_relatorio.php?INT_THREAD={th}&{tokens}")
        for _ in range(30):
            a = texto(f"{base}/Aguarda_Resultado_Thread.php?INT_THREAD={th}&DataHora={int(time.time() * 1000)}", {})
            if a.startswith("000 - "):
                return []
            if a.startswith("001 - "):
                regs = ler(texto(base + a[6:].strip()))
                return [x for x in regs if x["competencia"] in ("", f"{mes:02d}/{ano}")]
            time.sleep(espera)
        raise ConnectionError(f"{base}: o relatório de {mes:02d}/{ano} não ficou pronto")

    return percorrer(orgao, "outra:sh3", link, meses, buscar)
