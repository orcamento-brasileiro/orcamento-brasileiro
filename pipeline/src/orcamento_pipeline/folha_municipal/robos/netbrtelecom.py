"""Robô da NetBR Telecom (<órgão>.netbrtelecom.com.br:<porta>): portais da transparência de órgãos do interior de SP.

O portal da NetBR (ASP.NET MVC) tem o menu "Gestão Pessoal" (`/G1?IDMENU=7`) e, nele, a lista "Gestão Pessoal"
(`/G1/GA?idMenu=7&idSubMenu=<n>&tipo=GDP`): uma tabela de arquivos (exercício, mês, descrição e link para um PDF em
`/Content/Arquivos/GDP/<ano>/<mês>/...pdf`). Não há consulta da folha por pessoa e mês.

O que achamos em 06/12/2026:
- Câmara de Nova Castilho (`pmnc.netbrtelecom.com.br:6780`): a lista só tem editais anuais de "publicação dos
  subsídios e remuneração" e leis de subsídios, em PDF, um por ano (2021, 2022, 2024, 2026): tabela de valores por
  cargo, não a folha mensal nominal. Fica `sem-consulta`.
- Prefeitura de Sebastianópolis do Sul: o site (`sebastianopolisdosul.sp.gov.br`) separa o portal "até 2025" (NetBR,
  `pms.netbrtelecom.com.br:6565`, fora do ar: a conexão não abre) do portal "a partir de 2026", que redireciona
  (`<meta http-equiv="refresh">`) para a Betha. O robô passa a coleta ao robô `betha`.

Como o robô faz: lê a página de entrada do site do órgão (coluna `site`) e as páginas de transparência que ela cita
(seguindo o `meta refresh`); se uma delas leva à Betha (ou a outro portal com robô), repassa a coleta; senão abre a
lista "Gestão Pessoal" do portal NetBR e, se só houver PDFs anuais, deixa o órgão `sem-consulta`.
"""

from __future__ import annotations

import html
import re
from urllib.parse import urljoin, urlsplit

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao
from ._repasse import links, refresh, repassar, sistema

EMPRESAS = ("outra:netbrtelecom.com.br",)
EMPRESA = "netbrtelecom"
MAX_PAGINAS = 15


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def paginas_de_transparencia(pagina: str, base: str) -> list[str]:
    """Os links da página cujo texto ou endereço falam de transparência (do mesmo site ou da NetBR)."""
    out = []
    host = urlsplit(base).netloc
    for h, t in re.findall(r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', pagina or "", re.S):
        u = urljoin(base, html.unescape(h).strip())
        alvo = sem_acento(_texto(t) + " " + u)
        if "TRANSPAREN" in alvo and (urlsplit(u).netloc in (host, "") or "netbrtelecom" in u) and u not in out:
            out.append(u)
    # primeiro os que dizem "Portal da Transparência"
    return sorted(out, key=lambda u: 0 if any("PORTAL" in sem_acento(_texto(t)) for h, t in
                                              re.findall(r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', pagina, re.S)
                                              if urljoin(base, html.unescape(h).strip()) == u) else 1)


def arquivos_gdp(pagina: str) -> list[tuple[str, str, str]]:
    """[(exercício, mês, descrição)] da tabela "Gestão Pessoal"."""
    t = _texto(re.sub(r"</t[dr]>", " | ", pagina or ""))
    return re.findall(r"\b(20\d\d) \| (\d{1,2}) \| ([^|]+?) \|", t)


def coletar(orgao: dict, meses: int, s: Sessao | None = None, robos: dict | None = None) -> tuple:
    s = s or Sessao(tempo=60)
    site = (orgao.get("site") or "").strip()
    vistos, fila, netbr = set(), [site] if site else [], []
    link = orgao.get("link") or ""
    if "netbrtelecom" in link:
        p = urlsplit(link)
        netbr.append(f"{p.scheme}://{p.netloc}")
    while fila and len(vistos) < MAX_PAGINAS:
        u = fila.pop(0)
        if u in vistos:
            continue
        vistos.add(u)
        if "netbrtelecom" in u:
            p = urlsplit(u)
            if f"{p.scheme}://{p.netloc}" not in netbr:
                netbr.append(f"{p.scheme}://{p.netloc}")
            continue
        try:
            pagina = s.texto(u)
        except ConnectionError:
            continue
        destino = refresh(pagina, u)
        for d in ([destino] if destino else []) + links(pagina, u):
            if sistema(d):
                return repassar(orgao, meses, d, EMPRESA, robos)
        if destino:
            fila.insert(0, destino)
        fila += [x for x in paginas_de_transparencia(pagina, u) if x not in vistos]
    for raiz in netbr:
        try:
            menu = s.texto(f"{raiz}/G1?IDMENU=7")
            m = re.search(r'href="([^"]*/G1/GA\?[^"]*tipo=GDP[^"]*)"', menu)
            g = s.texto(urljoin(raiz + "/", html.unescape(m.group(1)))) if m else ""
        except ConnectionError as e:
            raise ConnectionError(f"o portal da NetBR ({raiz}) não responde: {e}") from None
        arqs = arquivos_gdp(g)
        if arqs:
            anos = sorted({a for a, _, _ in arqs}, reverse=True)
            raise SemConsulta(f"o portal da NetBR ({raiz}) só publica arquivos em PDF na Gestão Pessoal "
                              f"({len(arqs)} arquivos de {', '.join(anos)}: editais e leis de subsídios), "
                              "sem a folha mensal nominal")
        raise SemConsulta(f"o portal da NetBR ({raiz}) não tem a folha na Gestão Pessoal")
    raise SemConsulta("o site não leva a um portal com a folha")
