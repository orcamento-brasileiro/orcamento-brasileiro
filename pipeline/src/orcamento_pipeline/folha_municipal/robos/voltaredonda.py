"""Robô do portal próprio da Prefeitura de Volta Redonda (RJ): www2.voltaredonda.rj.gov.br/transparencia/mod/_funcionarios/.

O PNTP guardou o site da CR2 (transparenciavr.cr2.net.br), que só aponta para esta página. Ela é uma tabela DataTables
que lê duas URLs, sem captcha nem login (as respostas vêm em gzip):
- `get-filtros.php`: as listas de cargos, lotações, investiduras, situações e competências ("2026-10", 36 meses);
- `POST get-funcionarios.php` com os filtros (nome, cargo, lotacao, investidura, situacao, competencia; "%" = todos) e
  os parâmetros do DataTables (draw, start, length, columns[i][data], order): `{"recordsFiltered", "data": [...]}` com
  CPF (mascarado), MATRICULA, NOME (abreviado: "ANTONIO F. NETO"), CARGO ("PREFEITO / PREFEITO"), EMPRESA (a lotação),
  INVESTIDURA, SITUACAO, REMUNERACAO e COMPETENCIA.
O robô pede só os cargos de mandato (PREFEITO e VICE-PREFEITO), mês a mês. A Câmara não está neste portal.
REMUNERACAO vira o bruto; o portal não mostra o líquido na tabela. O CPF nunca é lido.
"""

from __future__ import annotations

import gzip
import http.cookiejar
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Linha, SemConsulta, mandato

EMPRESAS = ("voltaredonda",)
BASE = "https://www2.voltaredonda.rj.gov.br/transparencia/mod/_funcionarios/"
COLUNAS = ["CPF", "MATRICULA", "NOME", "CARGO", "EMPRESA", "INVESTIDURA", "SITUACAO", "REMUNERACAO", "COMPETENCIA",
           "LINK"]
POR_PAGINA = 100


class Sessao:
    def __init__(self, pausa: float = 0.6, tentativas: int = 3, tempo: int = 60):
        self.pausa, self.tentativas, self.tempo, self._ultima = pausa, tentativas, tempo, 0.0
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def pedir(self, url: str, form: dict | None = None) -> bytes:
        h = {"User-Agent": UA, "X-Requested-With": "XMLHttpRequest", "Referer": BASE, "Accept-Encoding": "gzip"}
        dados = urllib.parse.urlencode(form).encode() if form is not None else None
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    corpo = r.read()
                return gzip.decompress(corpo) if corpo[:2] == b"\x1f\x8b" else corpo
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    raise ConnectionError(f"{url}: {e.code}") from e
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


def _num(s) -> float | None:
    s = str(s or "").strip().replace("R$", "").replace(".", "").replace(",", ".").strip()
    try:
        return float(s)
    except ValueError:
        return None


def formulario(cargo: str, competencia: str, inicio: int = 0) -> dict:
    f = {"draw": "1", "start": str(inicio), "length": str(POR_PAGINA), "nome": "", "cargo": cargo, "lotacao": "%",
         "investidura": "%", "situacao": "%", "competencia": competencia,
         "order[0][column]": "8", "order[0][dir]": "desc"}
    for i, c in enumerate(COLUNAS):
        f[f"columns[{i}][data]"] = c
    return f


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list[Linha], dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Prefeitura de Volta Redonda não tem a folha da Câmara")
    s = s or Sessao()
    s.pedir(BASE)   # a sessão (cookie), como o navegador
    filtros = json.loads(s.pedir(BASE + "get-filtros.php"))
    cargos = [c for c in filtros.get("cargos") or [] if mandato(c) in ("prefeito", "vice-prefeito")]
    if not cargos:
        raise SemConsulta("a lista de cargos do portal não tem prefeito nem vice-prefeito")
    competencias = sorted(filtros.get("competencias") or [], reverse=True)
    hoje = date.today().isoformat()
    out, publicados, vistos = [], [], set()
    for comp in competencias:
        if len(publicados) >= meses:
            break
        achou = False
        for cargo in cargos:
            inicio = 0
            while True:
                r = json.loads(s.pedir(BASE + "get-funcionarios.php", formulario(cargo, comp, inicio)))
                dados = r.get("data") or []
                for x in dados:
                    c = str(x.get("CARGO") or "").strip()
                    m = mandato(c)
                    if m not in ("prefeito", "vice-prefeito") or str(x.get("COMPETENCIA")) != comp:
                        continue
                    nome = str(x.get("NOME") or "").strip()
                    chave = (comp, nome, c, x.get("REMUNERACAO"))
                    if chave in vistos:
                        continue
                    vistos.add(chave)
                    achou = True
                    out.append(Linha(
                        ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                        municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="voltaredonda", mandato=m,
                        nome=nome, cargo=c, competencia=comp, bruto=_num(x.get("REMUNERACAO")), liquido=None,
                        situacao=str(x.get("SITUACAO") or "").strip(), fonte=BASE, coletado_em=hoje))
                inicio += POR_PAGINA
                if inicio >= int(r.get("recordsFiltered") or 0) or not dados:
                    break
        if achou:
            publicados.append(comp)
    if not publicados:
        raise SemConsulta("nenhuma competência com prefeito ou vice-prefeito")
    return out, {"consulta": BASE, "ultimo_mes": publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted({x.cargo for x in out}))}
