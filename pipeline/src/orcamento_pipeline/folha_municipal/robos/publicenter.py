"""Robô do "Transparência RH" da Publicenter (achado em 05/12/2026 na Prefeitura de Marabá/PA:
transparenciarh.maraba.pa.gov.br/#/servidores).

A página é um app Quasar (Vue) que lê uma API JSON no mesmo endereço, sem captcha nem login. O nome do fornecedor
(publicenter.com.br) aparece na configuração do sistema que acompanha as respostas.
1. `GET /publico/buscarEntidades`: as entidades da folha (`codAdministracao`: Administração, Saúde, Educação...).
2. `GET /publico/servidor?elementosPorPagina=&pagina=&termoBase64=&indTipoClassificacao=AGE&codCargo=0
   &indSituacao=null&datAberturaInicio=AAAA-MM-01&datAberturaFim=AAAA-MM-<último dia>&codAdministracao=<entidade>`:
   `{"content": [...], "totalElements"}`, uma linha por pessoa e folha, com nome, cargo, mês de referência
   (`mesReferencia` = AAAAMM), rotina (`indRotina`: FOL é a folha mensal), bruto e líquido. O tipo AGE é o dos
   "Agentes Políticos" (prefeito, vice e ex-prefeitos pensionistas); sem o tipo, a API não devolve nada.
A janela de datas escolhe o mês. Só a rotina FOL entra.

Cuidado: cada linha da resposta traz dados pessoais além dos usados aqui. O robô lê só nome, cargo, mês, rotina,
situação e valores, e não guarda a resposta.
"""

from __future__ import annotations

import calendar
import json
import ssl
import urllib.parse

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:publicenter.com.br",)
EMPRESA = "publicenter"
POR_PAGINA = 100
TIPO = "AGE"
# Câmaras e prefeituras de Minas servem o portal com a cadeia do certificado incompleta (Araporã, 06/12/2026): o urllib
# não acha o intermediário e recusa. Os dados são públicos e nada é enviado além dos filtros.
_TLS = ssl.create_default_context()
_TLS.check_hostname = False
_TLS.verify_mode = ssl.CERT_NONE


def base(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{u.scheme or 'https'}://{u.netloc}"


def linhas(resposta: dict, ano: int, mes: int) -> list[dict]:
    """Só nome, cargo, situação e valores da folha mensal (FOL) do mês pedido."""
    out = []
    for x in resposta.get("content") or []:
        if str(x.get("mesReferencia")) != f"{ano}{mes:02d}" or (x.get("indRotina") or "FOL") != "FOL":
            continue
        out.append({"nome": x.get("nomServidor"), "cargo": x.get("nomCargo"), "situacao": x.get("desSituacao") or "",
                    "bruto": x.get("vlrSalarioBruto"), "liquido": x.get("vlrSalarioLiquido")})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    b = base(orgao["link"])
    s = s or Sessao(cabecalhos={"Accept": "application/json"}, tls=_TLS)

    def api(caminho: str, **q):
        st, _, corpo = s.pedir(b + caminho + ("?" + urllib.parse.urlencode(q) if q else ""))
        if st == 404:
            raise SemConsulta(f"{b} não tem a API do Transparência RH ({caminho})")
        if st >= 400:
            raise ConnectionError(f"{b}{caminho}: {st}")
        return json.loads(corpo or b"null")

    entidades = [e["codAdministracao"] for e in api("/publico/buscarEntidades") or [] if e.get("codAdministracao")]
    if not entidades:
        raise SemConsulta(f"{b}: a lista de entidades da folha está vazia")

    def buscar(ano: int, mes: int) -> list[dict]:
        fim = calendar.monthrange(ano, mes)[1]
        out = []
        for ent in entidades:
            pagina = 1
            while True:
                r = api("/publico/servidor", elementosPorPagina=POR_PAGINA, pagina=pagina, termoBase64="",
                        indTipoClassificacao=TIPO, codCargo=0, indSituacao="null",
                        datAberturaInicio=f"{ano}-{mes:02d}-01", datAberturaFim=f"{ano}-{mes:02d}-{fim:02d}",
                        codAdministracao=ent) or {}
                out += linhas(r, ano, mes)
                if r.get("last", True) or pagina >= int(r.get("totalPages") or 1):
                    break
                pagina += 1
        return out

    linhas_, resumo = percorrer(orgao, EMPRESA, b + "/publico/servidor (tipo AGE)", meses, buscar)
    return linhas_, resumo
