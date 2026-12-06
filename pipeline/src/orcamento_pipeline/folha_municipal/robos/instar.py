"""Robô da Instar (instar.com.br): sites de prefeituras (`<site>/portal/...`) de vários estados.

O portal da transparência da Instar no próprio site (`/portal/transparencia`) só tem a "Estrutura de Pessoal" (cargos e
quantidades); onde a Instar tem a consulta da folha, ela pede login ou reCAPTCHA. A folha com nome e valor, quando há,
está no sistema de outra empresa, com link no site. O robô olha a página do link do PNTP e `/portal/transparencia`
(seguindo o `<meta refresh>`, que alguns sites usam para mandar a transparência a outro endereço) e passa a coleta ao
robô do sistema achado:

- Webrun (`folha.esocialconsultoria.com/.../form.jsp?sys=FOL...`, Solarinfo, KBF): `robos/webrun.py`;
- Elotech (`<cidade>.eloweb.net/portaltransparencia/<n>/`): `robos/elotech.py`;
- SCPI da Fiorilli (`http://<servidor>:<porta>/Transparencia/`): `robos/fassil.py`;
- Cecam, quando o link "Transparência" vai a um servidor do órgão onde também está o "CECAM.RH" (Prefeitura de
  Eldorado): `robos/cecam.py`, que devolve `sem-consulta` por causa do captcha.

O link do PNTP que já é de um desses sistemas (Prefeitura de Mirassolândia, SCPI) vai direto. Sem nenhum, o órgão fica
`sem-consulta` (Prefeitura de Bento Fernandes: só a estrutura de pessoal e o RGF). As linhas saem com `empresa="instar"`.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from ..comum import Linha, SemConsulta
from . import cecam, elotech, fassil, webrun
from ._mensal import Sessao
from ._repasse import abrir, host, links, tentar

EMPRESAS = ("outra:instar.com.br",)
EMPRESA = "instar"
_WEBRUN = re.compile(r"(kbfsistemas\.com\.br|solarinfo\.com\.br|sistemasonline\.net\.br|esocialconsultoria\.com)$")
_SCPI = re.compile(r"^(https?://[^/]+/transparencia/)", re.I)
ROBOS = {"webrun": (webrun.coletar, "Webrun"), "elotech": (elotech.coletar, "Elotech"),
         "scpi": (fassil.coletar, "SCPI (Fiorilli)"), "cecam": (cecam.coletar, "Cecam")}


def sistema(url: str) -> tuple[str, str] | None:
    """(robô, link para ele) se o endereço é de um sistema de folha conhecido."""
    u = urlsplit(url)
    h = host(url)
    if _WEBRUN.search(h) and u.path.endswith("form.jsp"):
        return "webrun", url
    if h.endswith(("eloweb.net", "elotech.com.br")) and "/portaltransparencia/" in u.path:
        return "elotech", url
    if (m := _SCPI.match(url)) and u.port:
        return "scpi", m.group(1) + "Default.aspx?AcessoIndividual=LnkServidores"
    return None


def cecam_do_site(pares: list[tuple[str, str]]) -> list[str]:
    """Os links "Transparência" que vão a um servidor onde o site também põe o "CECAM.RH" (o holerite da Cecam)."""
    hosts = {host(u) for _, u in pares if "CECAM" in u.upper()}
    out = []
    for txt, u in pares:
        p = [x for x in urlsplit(u).path.split("/") if x]
        if host(u) in hosts and "TRANSPAR" in txt.upper() and len(p) == 1:
            out.append(f"{u.split('/' + p[0])[0]}/{p[0]}/{cecam.TELA}")
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, robos: dict | None = None
            ) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados, pelo sistema de folha que o site indica."""
    s = s or Sessao(tempo=60)
    robos = robos or ROBOS
    link = orgao.get("link") or ""
    if achado := sistema(link):
        qual, url = achado
        return tentar(orgao, meses, [(url, *robos[qual])], EMPRESA)
    u = urlsplit(orgao.get("site") or link)
    if not u.netloc:
        raise SemConsulta(f"órgão sem endereço: {link!r}")
    paginas, motivos = [], []
    for url in dict.fromkeys([link, f"https://{u.netloc}/portal/transparencia", f"https://{u.netloc}/"]):
        if not url:
            continue
        try:
            pagina, visitados = abrir(s, url)
        except ConnectionError as e:
            motivos.append(f"{url} não abriu ({e})")
            continue
        paginas.append(("", visitados[-1]))
        paginas += [("", v) for v in visitados[1:]]
        paginas += links(pagina, visitados[-1])
    if not paginas:
        raise ConnectionError("; ".join(motivos))
    alvos = []
    for _, url in paginas:
        if achado := sistema(url):
            alvos.append((achado[1], *robos[achado[0]]))
    alvos += [(url, *robos["cecam"]) for url in cecam_do_site(paginas)]
    if not alvos:
        motivos.append("o site não tem link para a folha de pagamento com nome e valor (a transparência da Instar "
                       "só traz a estrutura de pessoal)")
    return tentar(orgao, meses, alvos, EMPRESA, motivos if not alvos else None)
