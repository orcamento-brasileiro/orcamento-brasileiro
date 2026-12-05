"""Robô do portal da transparência da Prefeitura do Natal (RN): transparencia.natal.rn.gov.br/servidores.

O endereço guardado no PNTP (www2.natal.rn.gov.br/transparencia/servidores-folha.php) saiu do ar; a folha mudou para
o portal novo, sem captcha nem login (achado em 05/12/2026). O portal é um aplicativo Next.js: a busca é uma "server
action" chamada `fetchServidoresAmplaBusca`. `POST /servidores` com o cabeçalho `next-action: <id>` e o corpo
`[{"pagina": 1, "registros_por_pagina": 50, "ano": "2026", "mes": 10, "cargo": "PREFEITO"}]` devolve, na linha
"1:" da resposta, `{"paginacao": {...}, "dados": [...]}`: nome, cargo, vínculo ("ELETIVO" para o prefeito e o vice),
`total_proventos` (bruto do mês) e `total_descontos`. O líquido é a diferença. A busca por "PREFEITO" traz também os
assessores do gabinete; ficam só os de vínculo eletivo.

O id da action muda a cada nova versão do portal: o robô o procura nos scripts da página pelo nome da função e, se
não achar, usa o último id conhecido. O endereço IPv6 do portal não responde (05/12/2026): o Python esperava o
tempo-limite inteiro em cada chamada antes de tentar o IPv4, por isso o robô conecta só por IPv4. Um mês ainda não
publicado faz a action responder 500 com um erro na linha "1:" ("1:E{...}"): o robô o trata como mês vazio.

A Câmara do Natal não está neste portal (a dela pede nome, CPF e reCAPTCHA de quem consulta: robô semconsulta).
"""

from __future__ import annotations

import http.client
import json
import re
import socket
import urllib.parse
import urllib.request

from ..comum import SemConsulta
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("natal",)
URL = "https://transparencia.natal.rn.gov.br/servidores"
ACAO = "fetchServidoresAmplaBusca"
ACAO_CONHECIDA = "40c57521d04ffb39a890237cfdb99deb4468aacdd8"   # 05/12/2026
POR_PAGINA = 50


def _conectar_ipv4(endereco, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, source_address=None):
    host, porta = endereco
    ip = socket.getaddrinfo(host, porta, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]
    return socket.create_connection((ip, porta), timeout, source_address)


class _ConexaoIPv4(http.client.HTTPSConnection):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._create_connection = _conectar_ipv4      # o certificado continua conferido pelo nome do host


class _HttpsIPv4(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_ConexaoIPv4, req, context=self._context)


class SessaoIPv4(Sessao):
    def __init__(self, **kw):
        super().__init__(**kw)
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies), _HttpsIPv4())


def achar_acao(s: Sessao) -> str:
    try:
        pagina = s.texto(URL)
        for src in dict.fromkeys(re.findall(r'src="(/_next/static/chunks/[^"]+\.js)"', pagina)):
            js = s.texto(urllib.parse.urljoin(URL, src))
            m = re.search(r'createServerReference\)\("([0-9a-f]{40,})"[^)]*"' + ACAO + '"', js)
            if m:
                return m.group(1)
    except ConnectionError:
        pass
    return ACAO_CONHECIDA


def dados(resposta: str) -> dict:
    for l in resposta.splitlines():
        if l.startswith("1:"):
            return json.loads(l[2:])
    return {}


def linha(r: dict) -> dict:
    """Só os campos que o robô usa."""
    bruto, desc = num(r.get("total_proventos")), num(r.get("total_descontos"))
    return {"nome": r.get("nome"), "cargo": r.get("cargo") or r.get("funcao"), "bruto": bruto,
            "liquido": round(bruto - (desc or 0), 2) if bruto is not None else None,
            "situacao": str(r.get("situacao_funcional") or "")}


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje=None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Prefeitura do Natal não tem a folha da Câmara")
    s = s or SessaoIPv4(tempo=180)
    acao = achar_acao(s)

    def buscar(ano, mes):
        out, pag = [], 1
        while True:
            corpo = [{"pagina": pag, "registros_por_pagina": POR_PAGINA, "ano": str(ano), "mes": mes,
                      "cargo": "PREFEITO"}]
            st, _, b = s.pedir(URL, json_corpo=corpo, cabecalhos={
                "Accept": "text/x-component", "next-action": acao, "Content-Type": "text/plain;charset=UTF-8"})
            texto = b.decode("utf-8", "replace")
            if st == 500 and re.search(r"^1:E", texto, re.M):
                return out                    # mês ainda não publicado: a action responde com erro
            if st >= 400:
                raise ConnectionError(f"{URL}: {st}")
            d = dados(texto)
            for r in d.get("dados") or []:
                if str(r.get("vinculo") or "").upper() == "ELETIVO" and r.get("ano") == ano and r.get("mes") == mes:
                    out.append(linha(r))
            if pag >= int((d.get("paginacao") or {}).get("total_paginas") or 1):
                return out
            pag += 1

    return percorrer(orgao, "natal", URL, meses, buscar, hoje=hoje)
