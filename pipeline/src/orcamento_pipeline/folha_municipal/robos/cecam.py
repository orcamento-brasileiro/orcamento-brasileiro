"""Robô da Cecam (<cidade>-<órgão>.cecam.com.br e domínios próprios): portais de prefeituras e Câmaras de SP.

O portal é ASP.NET WebForms com componentes DevExpress (o estado vai em `__VIEWSTATE`/`__EVENTVALIDATION`). Cada órgão
tem a sua pasta (CECAM_TRANSPARENCIA, PORTAL_TRANSPARENCIA, CECAM_SISTEMAS_PORT, TRANSPARENCIA...), e o link do PNTP
aponta para qualquer página dela (a folha, a lista de arquivos da folha, o painel inicial). A folha tem quatro telas em
`Pages/Geral/`: wfFolhaPagamento, wfFolhaPagamentoServidor, wfFolhaPagamentoCargoFuncao e
wfDespesaFolhaPagamentoExibicao (arquivos).

Todas abrem com a janela "VALIDAÇÃO CAPTCHA" na frente (`cphConteudo_captcha_popupcaptcha`, `showOnPageLoad=true`,
sem botão de fechar): uma imagem de 4 letras (`controle/ImageHandler.ashx`) que é preciso digitar antes de pesquisar. A
página vem com a grade vazia ("No data to display") e o `__VIEWSTATE` não traz nome, cargo nem valor.

Por ora o robô só abre a tela da folha por servidor, confere que é a folha e que o captcha está lá, e devolve
`SemConsulta`; para coletar, precisa resolver o CAPTCHA com navegador real + CapSolver. Se um dia a tela vier sem captcha, o robô levanta erro para alguém olhar de
novo (não tenta adivinhar a pesquisa).

Em 05/12/2026 os 10 órgãos em cecam.com.br tinham o captcha nas quatro telas, e também os portais Cecam em domínio
próprio que responderam (Câmara de Barueri e outros, trocados para este robô em correcoes.csv).
"""

from __future__ import annotations

import re
import urllib.parse

from ..comum import Http, Linha, SemConsulta

EMPRESAS = ("outra:cecam.com.br",)
TELA = "Pages/Geral/wfFolhaPagamentoServidor.aspx"
_CAPTCHA = re.compile(r"ASPxClientPopupControl\('cphConteudo_captcha_popupcaptcha'\)(.{0,2000}?)AfterCreate\(\)", re.S)


def ler_link(link: str) -> str:
    """A tela da folha por servidor, a partir de qualquer página do portal: <host>/<pasta>/Pages/Geral/...

    Em cecam.com.br qualquer pasta serve. Em domínio próprio do órgão (portal.barueri.sp.leg.br/portaldatransparencia,
    um IP com porta...) o link tem de ter o formato da Cecam, `/<pasta>/Pages/...` ou `/<pasta>/Shared/...`, ou o
    portal na raiz do domínio, `/Pages/Geral/wfFolhaPagamento....aspx` (Câmara de Itu: transparencia.camaraitu.sp.gov.br).
    """
    u = urllib.parse.urlsplit((link or "").strip())
    host = (u.hostname or "").lower()
    partes = [p for p in u.path.split("/") if p]
    if (host and not host.endswith(".cecam.com.br") and len(partes) >= 3 and partes[0].lower() == "pages"
            and partes[1].lower() == "geral" and partes[2].lower().startswith(("wffolhapagamento", "wfdespesafolha"))):
        return urllib.parse.urlunsplit((u.scheme or "https", u.netloc, f"/{TELA}", "", ""))
    if not host or not partes or partes[0].lower() in ("pages", "shared"):
        raise SemConsulta(f"link sem a pasta do portal da Cecam: {link}")
    if not host.endswith(".cecam.com.br") and (len(partes) < 2 or partes[1].lower() not in ("pages", "shared")):
        raise SemConsulta(f"link fora do formato da Cecam (<pasta>/Pages/...): {link}")
    return urllib.parse.urlunsplit((u.scheme or "https", u.netloc, f"/{partes[0]}/{TELA}", "", ""))


def tem_captcha(pagina: str) -> bool:
    """A janela do captcha abre junto com a página?"""
    m = _CAPTCHA.search(pagina)
    return bool(m and "showOnPageLoad=true" in m.group(1))


def examinar(status: int, pagina: str, url: str) -> None:
    """Decide o que fazer com a tela: sempre levanta (SemConsulta, ConnectionError ou RuntimeError)."""
    if status == 404:
        raise SemConsulta(f"o portal da Cecam não tem a tela da folha ({url} dá 404)")
    if status >= 500:
        raise ConnectionError(f"{url}: {status} (o portal da Cecam está fora do ar)")
    if status != 200:
        raise ConnectionError(f"{url}: {status}")
    # A versão 1.35 (Câmara de Mogi das Cruzes, 06/12/2026) não traz a grade na página, só o título da tela.
    if "gvwFolhaPagamento" not in pagina and "Folha de Pagamento por Servidor" not in pagina:
        raise SemConsulta("a tela da folha da Cecam não tem a grade da folha de pagamento")
    if tem_captcha(pagina):
        raise SemConsulta("a folha de pagamento da Cecam abre com captcha de imagem (é preciso digitá-lo para pesquisar)")
    raise RuntimeError("a tela da folha da Cecam veio sem captcha: rever o robô")


def coletar(orgao: dict, meses: int, http: Http | None = None) -> tuple[list[Linha], dict]:
    url = ler_link(orgao["link"])
    status, corpo = (http or Http(tempo=60)).chamar(url, cabecalhos={"Accept": "text/html,*/*"})
    examinar(status, corpo.decode("utf-8", "replace"), url)
    return [], {"consulta": url}   # não chega aqui: examinar() sempre levanta
