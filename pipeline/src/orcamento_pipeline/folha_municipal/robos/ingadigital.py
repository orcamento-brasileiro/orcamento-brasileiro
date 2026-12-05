"""Robô da Ingá Digital (www.ingadigital.com.br/transparencia/?id_cliente=N): prefeituras e Câmaras do Paraná.

O portal da Ingá é um índice: não tem a folha, só aponta para o sistema de folha de outra empresa. Como a página faz:
1. A página inicial (`?id_cliente=N`) tem o menu "Pessoal" com "Servidores / Salários", "Remuneração Agentes
   Públicos", "Servidores"... Os endereços levam um `sessao=` que muda a cada visita, por isso o robô segue os links
   da própria página em vez de montar o endereço.
2. Cada item do menu é uma página com a lista de links para o outro sistema (Assis Chateaubriand: cidade360) ou uma
   página de passagem (`...&origem=servidor_salario&redir=link`) que só faz `window.open('<endereço>', '_self')`.
3. O endereço encontrado vai para o robô da empresa dele (Betha, Equiplano, cidade360, Agili...), que lê a folha.
   O portal Elotech instalado no servidor do próprio órgão (http://<IP>:8090/portaltransparencia/2/servidores) não tem
   "elotech" no endereço: é reconhecido pelo caminho e lido com o robô da Elotech, mantendo o http do link.

As linhas saem com empresa "inga-digital" (a do orgaos.csv) e a fonte é o endereço do sistema de folha.
O portal da Ingá não mostra CPF; os outros robôs já descartam o que não é nome, cargo, vínculo e valores.
"""

from __future__ import annotations

import html
import re
import urllib.parse

from ..comum import Http, Linha, SemConsulta

EMPRESAS = ("inga-digital",)   # valores da coluna `empresa` do orgaos.csv que este robô atende
EMPRESA = "inga-digital"
HOST = "ingadigital.com.br"

# Itens do menu que levam à folha, na ordem em que são tentados.
MENU = [
    re.compile(r"^Servidores\s*/\s*Sal[aá]rios$", re.I),
    re.compile(r"^Remunera[cç][aã]o\s+(dos\s+)?Agentes\s+P[uú]blicos$", re.I),
    re.compile(r"^Servidores$", re.I),
    re.compile(r"^Servidores\s+(Ativos|Efetivos)$", re.I),
    re.compile(r"^Folha\s+de\s+Pagamento$|^Sal[aá]rios?\b", re.I),
]
_A = re.compile(r'<a\b[^>]*href="([^"]*)"[^>]*>(.*?)</a>', re.S | re.I)
_ABRE = re.compile(r"""window\.open\(\s*['"]([^'"]+)['"]""", re.I)
_HREF = re.compile(r'href="(https?://[^"]+)"', re.I)
_ARQUIVO = re.compile(r"\.(pdf|xlsx?|ods|csv|docx?|zip|rar)(\?|$)", re.I)
_ELOTECH = re.compile(r"/portaltransparencia/\d+(/|$)")


def _texto(s: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s or "")).split())


def _host(u: str) -> str:
    return urllib.parse.urlsplit(u).netloc.lower()


def itens_do_menu(pagina: str) -> list[str]:
    """Os links da página inicial que levam à folha, na ordem de MENU (sem repetir)."""
    achados = []
    for href, rotulo in _A.findall(pagina):
        t = _texto(rotulo)
        for i, rx in enumerate(MENU):
            if rx.search(t):
                achados.append((i, html.unescape(href).strip()))
                break
    out = []
    for _, u in sorted(achados, key=lambda x: x[0]):
        if u.startswith("http") and u not in out:
            out.append(u)
    return out


def _centro(pagina: str) -> str:
    """O miolo da página (sem os menus, que repetem os links de todas as seções)."""
    i = pagina.find("coluna_centro")
    if i < 0:
        return ""
    fim = pagina.find("Fale Conosco", i)
    return pagina[i:fim if fim > 0 else len(pagina)]


def destinos(pagina: str, site: str = "") -> list[str]:
    """Os endereços de fora para onde uma página do menu manda: o window.open da página de passagem e os links do
    miolo. Ficam de fora os da própria Ingá, o site do órgão e os arquivos (PDF, planilha)."""
    proprio = _host(site if "//" in site else "http://" + site) if site else ""
    out = []
    for u in _ABRE.findall(pagina) + _HREF.findall(_centro(pagina)):
        u = html.unescape(u).strip()
        h = _host(u)
        if not h or HOST in h or "controlemunicipal.com.br" in h or (proprio and h == proprio):
            continue
        if u not in out:
            out.append(u)
    return out


def arquivos(pagina: str) -> list[str]:
    return [u for u in _HREF.findall(_centro(pagina)) if _ARQUIVO.search(u)]


_ROBOS: dict | None = None


def robo_do_link(link: str):
    """(nome, módulo) do robô que lê o link, ou None. Nunca este robô."""
    global _ROBOS
    from ..mapa import empresa_do_link
    from . import carregar
    if _ROBOS is None:
        _ROBOS = {e: (nome, m) for nome, m in carregar().items() if nome != "ingadigital"
                  for e in getattr(m, "EMPRESAS", ())}
    if _ELOTECH.search(urllib.parse.urlsplit(link).path):
        return _ROBOS.get("elotech")
    if _ARQUIVO.search(link):
        return None
    return _ROBOS.get(empresa_do_link(link))


def _chave(nome: str, link: str) -> tuple:
    """Dois links que o mesmo robô leria do mesmo jeito (o mesmo portal) valem uma tentativa só."""
    if nome == "betha":
        m = re.search(r"#/([^/]+)", link)
        return nome, m.group(1) if m else link
    return nome, _host(link)


def _coletar_com(nome: str, modulo, orgao: dict, link: str, meses: int):
    if nome == "elotech":
        # O robô da Elotech monta https://<host>; o portal no servidor do órgão só responde em http.
        p = urllib.parse.urlsplit(link)
        base = f"{p.scheme}://{p.netloc}"
        linhas, resumo = modulo.coletar({**orgao, "link": link}, meses, modulo.Elotech(base))
        for li in linhas:
            li.fonte = re.sub(r"^https?://[^/]+", base, li.fonte)
        return linhas, resumo
    return modulo.coletar({**orgao, "link": link}, meses)


def coletar(orgao: dict, meses: int, http: Http | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    http = http or Http(pausa=0.5, tempo=60)

    def pagina(url: str) -> str:
        st, corpo = http.chamar(url, cabecalhos={"Accept": "text/html,*/*"})
        if st >= 400:
            raise ConnectionError(f"Ingá Digital {url}: {st}")
        return corpo.decode("utf-8", "replace")

    inicio = pagina(orgao["link"])
    itens = itens_do_menu(inicio)
    if not itens:
        raise SemConsulta("o portal da Ingá Digital não tem item de servidores ou salários no menu")
    links, soltos = [], []
    for u in itens:
        p = pagina(u)
        links += [x for x in destinos(p, orgao.get("site") or "") if x not in links]
        soltos += arquivos(p)
    if not links:
        if soltos:
            raise SemConsulta("o portal da Ingá Digital só tem arquivos (PDF/planilha) na parte de pessoal")
        raise SemConsulta("o portal da Ingá Digital não aponta para nenhum sistema de folha")

    tentar, vistos = [], set()
    for u in links:
        r = robo_do_link(u)
        if r and _chave(r[0], u) not in vistos:
            vistos.add(_chave(r[0], u))
            tentar.append((u, *r))
    if not tentar:
        hosts = ", ".join(list(dict.fromkeys(_host(u) for u in links))[:5])
        raise SemConsulta(f"folha em outro site, sem robô: {hosts}")

    falhas, ultimo = [], None
    for link, nome, modulo in tentar:
        try:
            linhas, resumo = _coletar_com(nome, modulo, orgao, link, meses)
        except (SemConsulta, ConnectionError, KeyError, ValueError) as e:
            falhas.append(SemConsulta(f"{nome}: {e}") if isinstance(e, SemConsulta) else e)
            continue
        for li in linhas:
            li.empresa = orgao.get("empresa") or EMPRESA
        resumo = {**resumo, "consulta": f"{nome}: {link}"}
        if not linhas:   # o sistema tem folha mas sem eleitos (ou é de outro órgão): tenta o próximo
            ultimo = (linhas, resumo)
            continue
        return linhas, resumo
    if ultimo:
        return ultimo
    if all(isinstance(f, SemConsulta) for f in falhas):
        raise SemConsulta("; ".join(str(f) for f in falhas)[:250])
    raise next(f for f in falhas if not isinstance(f, SemConsulta))
