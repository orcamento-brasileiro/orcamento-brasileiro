"""Partes comuns dos robôs pequenos (um portal ou um produto com poucos órgãos), que consultam a folha mês a mês.

Não é um robô (o nome começa com "_"): `robos.carregar` o pula.

- `Sessao`: GET/POST com cookie, pausa entre chamadas e novas tentativas em erro de rede ou 5xx; devolve
  (status, content-type, corpo).
- `num`: valor em reais escrito de qualquer jeito ("R$ 1.234,56", "1234.56", "4097,5", 32718.4).
- `percorrer`: anda do mês atual para trás pedindo a folha de cada mês a uma função do robô, guarda só os eleitos do
  órgão (prefeito e vice na prefeitura, vereadores na Câmara) e monta o resumo do estado.
"""

from __future__ import annotations

import http.cookiejar
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from typing import Callable, Iterable

from ..comum import UA, Linha, SemConsulta, mandato

DO_ORGAO = {"prefeitura": {"prefeito", "vice-prefeito"}, "camara": {"vereador"}}
VOLTA = 24          # meses para trás (a partir do atual) em que se procura folha publicada
MESES_VAZIOS = 6    # meses seguidos sem folha, depois do primeiro publicado, antes de desistir


class Sessao:
    def __init__(self, pausa: float = 0.6, tentativas: int = 3, tempo: int = 90, cabecalhos: dict | None = None,
                 tls: ssl.SSLContext | None = None):
        """`tls`: contexto TLS próprio (por exemplo `fontes.CONTEXTO_TLS`, com a lista de raízes da Mozilla)."""
        self.pausa, self.tentativas, self.tempo, self._ultima = pausa, tentativas, tempo, 0.0
        self.url_final = ""   # endereço depois dos redirecionamentos (sessões sem cookie põem o id no caminho)
        self.cabecalhos = cabecalhos or {}
        self.cookies = http.cookiejar.CookieJar()
        extra = [urllib.request.HTTPSHandler(context=tls)] if tls else []
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies), *extra)

    def pedir(self, url: str, form: dict | None = None, json_corpo=None,
              cabecalhos: dict | None = None) -> tuple[int, str, bytes]:
        h = {"User-Agent": UA, "Accept": "text/html,application/json;q=0.9,*/*;q=0.8"} | self.cabecalhos
        h |= cabecalhos or {}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
        elif json_corpo is not None:
            dados = json.dumps(json_corpo).encode()
            h["Content-Type"] = "application/json"
        erro = None
        self.url_final = url
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    self.url_final = r.geturl() or url
                    return r.status, r.headers.get("Content-Type", ""), r.read()
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, "", e.read()
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")

    def texto(self, url: str, form: dict | None = None, **kw) -> str:
        st, _, corpo = self.pedir(url, form, **kw)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return corpo.decode("utf-8", "replace")


def num(v) -> float | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^\d,.\-]", "", str(v))
    if not s:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):   # "1.000" é mil
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def antes(ano: int, mes: int) -> tuple[int, int]:
    return (ano - 1, 12) if mes == 1 else (ano, mes - 1)


def percorrer(orgao: dict, empresa: str, fonte: str, meses: int,
              buscar: Callable[[int, int], Iterable[dict] | None], hoje: date | None = None,
              volta: int = VOLTA, vazios_max: int = MESES_VAZIOS) -> tuple[list[Linha], dict]:
    """`buscar(ano, mes)` devolve as linhas da folha daquele mês ({nome, cargo, bruto, liquido, situacao?}), lista
    vazia (ou None) se o mês não foi publicado. Ficam só os eleitos do órgão; os do outro órgão são contados."""
    hoje = hoje or date.today()
    ano, mes = hoje.year, hoje.month
    quero = DO_ORGAO[orgao["orgao"]]
    out, publicados, cargos, vazios, fora, vistos = [], [], set(), 0, 0, set()
    for _ in range(volta):
        if len(publicados) >= meses or (publicados and vazios >= vazios_max):
            break
        regs = list(buscar(ano, mes) or [])
        if not regs:
            vazios += 1
            ano, mes = antes(ano, mes)
            continue
        vazios = 0
        publicados.append((ano, mes))
        comp = f"{ano}-{mes:02d}"
        for r in regs:
            cargo = re.sub(r"\s+", " ", str(r.get("cargo") or "")).strip()
            m = mandato(cargo)
            if not m:
                continue
            if m not in quero:
                fora += 1
                continue
            nome = re.sub(r"\s+", " ", str(r.get("nome") or "")).strip()
            chave = (comp, nome, cargo, r.get("bruto"), r.get("liquido"))
            if not nome or chave in vistos:
                continue
            vistos.add(chave)
            cargos.add(cargo)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                orgao=orgao["orgao"], empresa=empresa, mandato=m, nome=nome, cargo=cargo, competencia=comp,
                bruto=num(r.get("bruto")), liquido=num(r.get("liquido")), situacao=str(r.get("situacao") or ""),
                fonte=fonte, coletado_em=hoje.isoformat()))
        ano, mes = antes(ano, mes)
    if not publicados:
        raise SemConsulta(f"nenhuma folha publicada nos últimos {volta} meses em {fonte}")
    consulta = fonte + (f"; {fora} linhas de mandato do outro órgão ficaram de fora" if fora else "")
    return out, {"consulta": consulta, "ultimo_mes": "%d-%02d" % publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted(cargos))}
