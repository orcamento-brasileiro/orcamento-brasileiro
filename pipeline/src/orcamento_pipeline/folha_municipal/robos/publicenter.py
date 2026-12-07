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

O mesmo sistema serve prefeituras e Câmaras de MG com outro visual (achado em 06/12/2026: Patos de Minas, prefeitura
em transparencia.patosdeminas.mg.gov.br e Câmara em transparencia.camarapatos.mg.gov.br; Câmara de Araxá em
transparencia.araxa.mg.leg.br). Na Câmara, o tipo AGE traz os vereadores; os da Mesa podem vir só com o cargo da Mesa
("Presidente", "Vice Presidente", "1º Secretário"), e esses entram como "VEREADOR (<cargo>)".

Os servidores de Araxá mandam a cadeia até uma raiz que não está na lista do sistema: a sessão usa a lista de raízes
da Mozilla (`fontes.CONTEXTO_TLS`), e a verificação do certificado continua. Alguns poucos portais (a Câmara de
Araporã, com certificado de outro nome; Rio Paranaíba, com a cadeia incompleta) são recusados mesmo assim: só para
esses, depois de a verificação falhar, a sessão segue sem verificar (os dados são públicos e nada é enviado além dos
filtros).

Cuidado: cada linha da resposta traz dados pessoais além dos usados aqui. O robô lê só nome, cargo, mês, rotina,
situação e valores, e não guarda a resposta.
"""

from __future__ import annotations

import calendar
import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request

from ...fontes import CONTEXTO_TLS
from ..comum import UA, SemConsulta, mandato, sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:publicenter.com.br",)
EMPRESA = "publicenter"
POR_PAGINA = 100
TIPO = "AGE"
_MESA = re.compile(r"^\s*(VICE[\s\-]*)?PRESIDENTE\b|^\s*\d*\s*[OoºªA]?\s*SECRETARI[OA]\s*$|^\s*\d+\s*[ºOª]?\s*SECRETARI")
_TLS = ssl.create_default_context()
_TLS.check_hostname = False
_TLS.verify_mode = ssl.CERT_NONE


def _contexto(b: str) -> ssl.SSLContext:
    """`CONTEXTO_TLS`, ou o contexto sem verificação se o certificado do portal for recusado (veja o começo)."""
    try:
        urllib.request.urlopen(urllib.request.Request(b, headers={"User-Agent": UA}), timeout=30,
                               context=CONTEXTO_TLS).close()
    except urllib.error.URLError as e:
        if isinstance(e.reason, ssl.SSLCertVerificationError):
            return _TLS
    except Exception:
        pass
    return CONTEXTO_TLS


def base(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{u.scheme or 'https'}://{u.netloc}"


def cargo_camara(cargo: str) -> str:
    """Na Câmara, o cargo da Mesa sem a palavra "vereador" vira "VEREADOR (<cargo>)"."""
    cargo = re.sub(r"\s+", " ", str(cargo or "")).strip()
    if not mandato(cargo) and _MESA.search(sem_acento(cargo)):
        return f"VEREADOR ({cargo})"
    return cargo


def linhas(resposta: dict, ano: int, mes: int, camara: bool = False) -> list[dict]:
    """Só nome, cargo, situação e valores da folha mensal (FOL) do mês pedido."""
    out = []
    for x in resposta.get("content") or []:
        if str(x.get("mesReferencia")) != f"{ano}{mes:02d}" or (x.get("indRotina") or "FOL") != "FOL":
            continue
        cargo = cargo_camara(x.get("nomCargo")) if camara else x.get("nomCargo")
        out.append({"nome": x.get("nomServidor"), "cargo": cargo, "situacao": x.get("desSituacao") or "",
                    "bruto": x.get("vlrSalarioBruto"), "liquido": x.get("vlrSalarioLiquido")})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    b = base(orgao["link"])
    s = s or Sessao(cabecalhos={"Accept": "application/json"}, tls=_contexto(b))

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
                out += linhas(r, ano, mes, camara=orgao["orgao"] == "camara")
                if r.get("last", True) or pagina >= int(r.get("totalPages") or 1):
                    break
                pagina += 1
        return out

    linhas_, resumo = percorrer(orgao, EMPRESA, b + "/publico/servidor (tipo AGE)", meses, buscar)
    return linhas_, resumo
