"""Robô da Centi (<órgão>.centi.com.br): prefeituras e Câmaras de MT, GO e TO.

O portal é ASP.NET MVC. A tela `/servidor/remuneracao` tem o formulário de busca (órgão, mês, ano, nome, cargo) e,
logo abaixo, um widget hCaptcha. A busca é um pedido AJAX que leva o token do captcha no cabeçalho
`X-HCaptcha-Response`; sem ele o servidor responde 403 `{captcha, captchaMensagem}` (é o que diz o
`/js/hcaptcha-helper.js` da própria página, e outra sessão viu o captcha pedido até no Chrome). Não há exportação
nem PDF fora da busca.

Por ora o robô só abre a tela, confere que ela existe e que pede o captcha, e devolve `SemConsulta`; para coletar,
precisa resolver o hCaptcha com navegador real + CapSolver. Se um dia a tela vier sem captcha, o robô levanta erro para alguém olhar de novo (não tenta adivinhar
o formato da busca).

Em 05/12/2026: 9 dos 12 órgãos com a tela e o captcha; as Câmaras de Matrinchã e São Domingos (GO) não têm a tela
(404, o portal não publica a remuneração); a Câmara de Luciara (MT) responde 500 em todo o site.
"""

from __future__ import annotations

import urllib.parse

from ..comum import Http, Linha, SemConsulta

EMPRESAS = ("outra:centi.com.br",)
CAMINHO = "/servidor/remuneracao"


def ler_link(link: str) -> str:
    """A tela de remuneração do órgão, a partir do link do PNTP (mantém o `?idorgao=N`, se houver)."""
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc.endswith(".centi.com.br"):
        raise SemConsulta(f"link fora da Centi: {link}")
    return urllib.parse.urlunsplit(("https", u.netloc, CAMINHO, u.query, ""))


def examinar(status: int, pagina: str, url: str) -> None:
    """Decide o que fazer com a tela: sempre levanta (SemConsulta, ConnectionError ou RuntimeError)."""
    if status == 404:
        raise SemConsulta(f"o portal da Centi não tem a tela de remuneração ({url} dá 404)")
    if status >= 500:
        raise ConnectionError(f"{url}: {status} (o portal da Centi está fora do ar)")
    if status != 200:
        raise ConnectionError(f"{url}: {status}")
    if 'id="form-table"' not in pagina:
        raise SemConsulta("a tela de remuneração não tem o formulário de busca")
    if "h-captcha" in pagina or "hcaptcha" in pagina:
        raise SemConsulta("a busca de remuneração da Centi pede hCaptcha (o servidor recusa a busca sem ele)")
    raise RuntimeError("a tela de remuneração da Centi veio sem hCaptcha: rever o robô")


def coletar(orgao: dict, meses: int, http: Http | None = None) -> tuple[list[Linha], dict]:
    url = ler_link(orgao["link"])
    status, corpo = (http or Http(tempo=30)).chamar(url, cabecalhos={"Accept": "text/html,*/*"})
    examinar(status, corpo.decode("utf-8", "replace"), url)
    return [], {"consulta": url}   # não chega aqui: examinar() sempre levanta
