"""Robô do portal da transparência da Prefeitura de Cuiabá (MT): transparencia.cuiaba.mt.gov.br/portaltransparencia.

Sem captcha nem login (achado em 05/12/2026). A página de servidores ativos lê
`POST /portaltransparencia/servlet/aapiservidorativo` (multipart, campos `pagination` e `filters`, ambos JSON). Com
`FolhaSituacaoFunc=5` (ELETIVO) e `FolhaAno` vêm todas as folhas do ano dos agentes eleitos: nome, cargo
("PREFEITO (A) 100%", "VICE-PREFEITO"), mês (`FolhaAno`/`FolhaMes`), tipo de folha (`FolhaTipo`), bruto
(`FolhaVlrBruta`) e líquido (`FolhaVlrLiquida`). O robô fica só com a folha normal do mês (`FolhaTipo` "N"): a
"FOLHA V.I. - AGENTES POLÍTICOS" (verba indenizatória, tipo "C", paga à parte) e as folhas de 13º, férias e
acertos ficam de fora. Cada registro traz o CPF; o robô não lê esse campo.

A Câmara de Cuiabá não está neste portal (já tem robô: gp).
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
import uuid

from ..comum import UA, SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("cuiaba",)
API = "http://transparencia.cuiaba.mt.gov.br/portaltransparencia/servlet/aapiservidorativo"
FONTE = "http://transparencia.cuiaba.mt.gov.br/portaltransparencia/"
ELETIVO = "5"
POR_PAGINA = 100


class SessaoMultipart(Sessao):
    """`Sessao.pedir` manda formulário ou JSON; esta API só aceita multipart."""

    def multipart(self, url: str, partes: dict) -> bytes:
        b = uuid.uuid4().hex
        corpo = b"".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                         for k, v in partes.items()) + f"--{b}--\r\n".encode()
        h = {"User-Agent": UA, "Accept": "application/json", "Content-Type": f"multipart/form-data; boundary={b}"}
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(url, data=corpo, headers=h), timeout=self.tempo) as r:
                    return r.read()
            except urllib.error.HTTPError as e:
                if e.code < 500:
                    raise ConnectionError(f"{url}: {e.code}") from e
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


def filtros(ano: int) -> dict:
    return {"FolhaOrgaoNome": "", "FolhaLotacaoNome": "", "FolhaNome": "", "FolhaCPF": "", "FolhaMatricula": "",
            "FolhaSituacaoFunc": ELETIVO, "FolhaAno": str(ano), "FolhaMesIni": "", "FolhaMesFim": ""}


def coletar(orgao: dict, meses: int, s: SessaoMultipart | None = None, hoje=None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Prefeitura de Cuiabá não tem a folha da Câmara")
    s = s or SessaoMultipart(tempo=120)
    anos: dict[int, dict[int, list[dict]]] = {}

    def do_ano(ano):
        if ano in anos:
            return anos[ano]
        por_mes: dict[int, list[dict]] = {}
        n, vistos = 0, 0
        while True:
            d = json.loads(s.multipart(API, {
                "pagination": json.dumps({"currentPage": n, "recordsPerPage": POR_PAGINA, "totalRecords": 0,
                                          "columnOrder": ""}),
                "filters": json.dumps(filtros(ano))}) or b"[]")
            d = d[0] if isinstance(d, list) and d else (d if isinstance(d, dict) else {})
            regs = d.get("registers") or []
            vistos += len(regs)
            for r in regs:
                if str(r.get("FolhaTipo") or "").strip() != "N" or int(r.get("FolhaAno") or 0) != ano:
                    continue
                por_mes.setdefault(int(r.get("FolhaMes") or 0), []).append(
                    {"nome": r.get("FolhaNome"), "cargo": r.get("FolhaCargo"), "bruto": r.get("FolhaVlrBruta"),
                     "liquido": r.get("FolhaVlrLiquida"), "situacao": r.get("FolhaSituacaoDsc")})
            n += 1
            if not regs or vistos >= int(d.get("totalRecords") or 0):
                break
        anos[ano] = por_mes
        return por_mes

    return percorrer(orgao, "cuiaba", FONTE, meses, lambda ano, mes: do_ano(ano).get(mes), hoje=hoje)
