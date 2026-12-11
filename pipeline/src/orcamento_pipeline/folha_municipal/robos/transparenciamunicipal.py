"""Robô dos portais transparenciamunicipal.online: 13 prefeituras e Câmaras de Pernambuco.

Cada órgão tem um subdomínio (`<cidade>.pe.transparenciamunicipal.online/app/pe/<cidade>/<1|2>/...`; 1 é a
prefeitura, 2 a Câmara). O Cabo de Santo Agostinho usa o mesmo sistema no domínio próprio
(`transparencia.cabo.pe.gov.br`).

Em 05/12/2026 todos esses endereços, em qualquer caminho (página inicial, `/api/`, a página de remuneração),
respondiam 403 com o desafio anti-robô da Cloudflare ("Just a moment...", cabeçalho `cf-mitigated: challenge`), que
só passa executando o JavaScript do desafio num navegador. Isso vale para o cliente HTTP do Python e para o curl,
com o mesmo user-agent. Só o `robots.txt` abre. Com navegador real (Playwright) o desafio pode ser vencido; sem isso,
o órgão fica `sem-consulta` com o motivo.

Se um dia o portal abrir sem o desafio, o robô não sabe ler a página (nunca foi vista): devolve `erro` com esse
aviso, para alguém olhar a página e ensinar o robô.
"""

from __future__ import annotations

from ...fontes import CONTEXTO_TLS
from ..comum import Http, Linha, SemConsulta
from ._mensal import Sessao

EMPRESAS = ("outra:transparenciamunicipal.online",)
DESAFIO = ("desafio anti-robô da Cloudflare ('Just a moment...', 403) em todo o portal; só passa com o JavaScript "
           "do desafio num navegador real (Playwright)")

# Marcas da página de desafio ou de bloqueio da Cloudflare.
_MARCAS = (b"Just a moment", b"_cf_chl_opt", b"challenge-platform", b"cf-challenge", b"Attention Required",
           b"Sorry, you have been blocked")


def _link(s: str) -> str:
    s = (s or "").strip()
    return "https://" + s.split("://")[-1] if s and not s.lower().startswith("http") else s


def desafio(status: int, corpo: bytes) -> bool:
    """A resposta é o desafio (ou o bloqueio) da Cloudflare, e não a página do portal?"""
    return status in (403, 429, 503) and any(m in corpo[:20000] for m in _MARCAS)


class _HttpTLS:
    """`chamar` como o de `comum.Http`, com a lista de raízes da Mozilla (certifi): o portal da Prefeitura de
    Paulista (transparencia.paulista.pe.gov.br, certificado "Cloudflare TLS Issuing ECC CA 4") não fecha a cadeia
    com as raízes do sistema e dava erro de certificado antes de chegar ao desafio."""

    def __init__(self):
        self.s = Sessao(pausa=1.0, tentativas=2, tempo=60, tls=CONTEXTO_TLS)

    def chamar(self, url: str, corpo=None, cabecalhos: dict | None = None) -> tuple[int, bytes]:
        st, _, c = self.s.pedir(url, cabecalhos=cabecalhos)
        return st, c


def coletar(orgao: dict, meses: int, http: Http | None = None) -> tuple[list[Linha], dict]:
    http = http or _HttpTLS()
    link = _link(orgao.get("link"))
    if not link.startswith("http"):
        raise SemConsulta("sem link para o portal")
    status, corpo = http.chamar(link, cabecalhos={"Accept": "text/html,application/xhtml+xml,*/*"})
    if desafio(status, corpo):
        raise SemConsulta(DESAFIO)
    if status >= 400:
        raise ConnectionError(f"{link}: {status}")
    raise RuntimeError("o portal abriu sem o desafio da Cloudflare, mas o robô ainda não sabe ler a página de "
                       f"remuneração: olhar {link} e ensinar o robô")
