"""Robô do Transparência Oficial BA (<órgão>.transparenciaoficialba.com.br): prefeituras e Câmaras da Bahia.

É um site de documentos (PHP, sem captcha nem login): cada item da Lei de Acesso é uma página
`pagina?ref=transparencia&pg=<item>`. Os da folha ficam no menu "Pessoal" (`pagina?ref=pessoal`):
`pg=rdf` (Remuneração e Dados Funcionais), `pg=rfpg` (Resumo Folha de Pagamento), `pg=recursoshumanos` e `pg=sc`
(Servidores - Contracheque). Cada item lista anos (`&ano=AAAA`) e, em cada ano, os arquivos enviados pelo órgão
(`documentosoficiais/documento?arquivo=...pdf`, uma página com o PDF num iframe em adm.transparenciaoficial.com.br).
Não há consulta da folha no próprio portal: o que há são PDFs ou links para o sistema de folha da prefeitura.

Em 12/2026 (7 órgãos):
- São Miguel das Matas e São Felipe põem no "Resumo Folha de Pagamento" o link para a folha da Fator Sistemas
  (`transparencia.fatorsistemas.com.br/dados/folhapag.php?id=pm_...`); Varzedo, no "Contracheque", o Fator RH
  (`fatorrh/index.php?pm=pmvarzedo`), cujo código no portal da Fator é `pm_varzedo`.
- São Gonçalo dos Campos (prefeitura) põe em "Recursos Humanos" os links para o portal PTP da Sudoeste Informática.
- Pedrão não publica nada no portal, mas a folha dele está no portal da Fator com o código do padrão (`pm_pedrao`).
- Os PDFs de Varzedo são imagem ("Microsoft: Print To PDF", sem texto); os de São Miguel das Matas têm texto (a
  "Relação de Funcionários" com salário base e bruto), mas a mesma folha está na Fator, com o líquido.
- Cabaceiras do Paraguaçu e a Câmara de São Gonçalo dos Campos: "Ainda não há registro publicado" em todos os itens.

Por isso este robô não lê PDF. Ele junta os links das páginas de pessoal e usa o robô da empresa da folha:
1. Fator (robos/fator.py): os códigos dos links, depois o código do padrão (pm_<cidade> ou cm_<cidade>); o código só
   vale se o nome do órgão no portal da Fator for o deste órgão (`fator.confere`).
2. Sudoeste (robos/sudoeste.py): o `dataConnection` e o `numerotc` dos links para o PTP.
Sem nenhum dos dois: `SemConsulta`, dizendo se o portal tem só PDF ou nada publicado.
As linhas saem com empresa "transpoficialba" e a fonte da empresa da folha; a `consulta` do estado diz qual foi.
"""

from __future__ import annotations

import html
import re
import urllib.parse
from dataclasses import replace
from datetime import date

from ..comum import Http, Linha, SemConsulta, sem_acento
from . import fator, sudoeste

EMPRESAS = ("outra:transparenciaoficialba.com.br",)
EMPRESA = "transpoficialba"
DOMINIO = "transparenciaoficialba.com.br"
# As páginas do menu "Pessoal" onde ficam a folha, os PDFs e os links para o sistema de folha.
ITENS = ("rdf", "rfpg", "recursoshumanos", "sc")
ANOS_POR_ITEM = 2   # anos mais recentes de cada item que também são abertos (o link da Fator pode estar só neles)

_ANO = re.compile(r"""href=["'][^"']*?[?&]ref=transparencia&(?:amp;)?pg=(\w+)&(?:amp;)?ano=(\d{4})["']""", re.I)
_PDF = re.compile(r"""documentosoficiais/documento\?arquivo=([^"'&\s]+\.pdf)""", re.I)
_VAZIO = "Ainda não há registro publicado"


def raiz(link: str) -> str:
    """https://<órgão>.transparenciaoficialba.com.br a partir do link do PNTP (qualquer página do portal)."""
    host = urllib.parse.urlsplit((link or "").strip()).netloc.lower()
    if not host.endswith("." + DOMINIO):
        raise SemConsulta(f"link fora do Transparência Oficial BA: {link}")
    return "https://" + host


def _conteudo(pagina: str) -> str:
    """Só o miolo da página (sem o menu e o "Mapa do Site", que se repetem em todas)."""
    i = pagina.find('id="conteudo-repetivivos"')
    j = pagina.find('id="mapadosite"', i if i >= 0 else 0)
    return pagina[i if i >= 0 else 0: j if j >= 0 else len(pagina)]


def _slug(municipio: str) -> str:
    return re.sub(r"[^a-z]", "", sem_acento(municipio).lower())


def candidatos_fator(texto: str, orgao: dict) -> tuple[list[str], list[str]]:
    """(códigos da Fator citados nos links, códigos do padrão pm_<cidade>/cm_<cidade> que ainda não estão lá)."""
    dos_links = fator.codigos_da_pagina(texto)
    pref = "cm" if orgao["orgao"] == "camara" else "pm"
    dos_links.sort(key=lambda c: not c.lower().startswith(pref))
    padrao = [c for c in (f"{pref}_{_slug(orgao['municipio'])}",) if c not in dos_links]
    return dos_links, padrao


def pdfs(texto: str) -> list[str]:
    return list(dict.fromkeys(_PDF.findall(texto)))


class Portal:
    """As páginas de pessoal de um órgão no Transparência Oficial BA."""

    def __init__(self, base: str, http: Http | None = None):
        self.base, self.http = base, http or Http()

    def pagina(self, caminho: str) -> str:
        st, corpo = self.http.chamar(self.base + "/" + caminho.lstrip("/"), cabecalhos={"Accept": "text/html,*/*"})
        if st >= 400:
            raise ConnectionError(f"{self.base}/{caminho}: {st}")
        return corpo.decode("utf-8", "replace")

    def paginas_de_pessoal(self, link: str) -> dict[str, str]:
        """{caminho: miolo da página} do link do PNTP, do menu Pessoal, dos itens da folha e dos anos mais recentes."""
        out: dict[str, str] = {}
        u = urllib.parse.urlsplit(link)
        caminhos = [(u.path.lstrip("/") or "pagina") + (f"?{u.query}" if u.query else ""), "pagina?ref=pessoal"]
        caminhos += [f"pagina?ref=transparencia&pg={i}" for i in ITENS]
        for c in dict.fromkeys(caminhos):
            out[c] = _conteudo(self.pagina(c))
            anos: dict[str, list[str]] = {}
            for pg, ano in _ANO.findall(out[c]):
                if pg in ITENS:
                    anos.setdefault(pg, []).append(ano)
            for pg, lista in anos.items():
                for ano in sorted(set(lista), reverse=True)[:ANOS_POR_ITEM]:
                    ca = f"pagina?ref=transparencia&pg={pg}&ano={ano}"
                    if ca not in out:
                        out[ca] = _conteudo(self.pagina(ca))
        return out


def _nosso(linhas: list[Linha]) -> list[Linha]:
    return [replace(x, empresa=EMPRESA) for x in linhas]


def pela_fator(orgao: dict, meses: int, codigos: list[str], f: fator.Fator | None = None,
               hoje: date | None = None) -> tuple[list[Linha], dict] | str:
    """A folha pela Fator com o primeiro código que for deste órgão; senão, o motivo (texto)."""
    f = f or fator.Fator()
    vistos = []
    for c in codigos:
        t = f.tela(c)
        if t is None:
            continue
        if not fator.confere(t[0], orgao):
            vistos.append(f"{c}={t[0]}")
            continue
        try:
            linhas, resumo = fator.coletar({**orgao, "link": fator.TELA.format(id=c)}, meses, f, hoje)
        except SemConsulta as e:
            return f"Fator {c}: {e}"
        return _nosso(linhas), resumo | {"consulta": f"fator:{c}"}
    return "Fator: nenhum código deste órgão" + (f" (vistos: {'; '.join(vistos)})" if vistos else "")


def pela_sudoeste(orgao: dict, meses: int, conexao: tuple[str, str], p=None) -> tuple[list[Linha], dict] | str:
    """A folha pelo portal PTP da Sudoeste; senão, o motivo (texto)."""
    link = f"{sudoeste.BASE}form.jsp?sys=PTP&action=openform&dataConnection={conexao[0]}&numerotc={conexao[1]}"
    try:
        linhas, resumo = sudoeste.coletar({**orgao, "link": link}, meses, p)
    except SemConsulta as e:
        return f"Sudoeste {conexao[0]} {conexao[1]}: {e}"
    return _nosso(linhas), resumo | {"consulta": f"sudoeste:{conexao[0]} numerotc={conexao[1]}"}


def coletar(orgao: dict, meses: int, portal: Portal | None = None, f: fator.Fator | None = None,
            sud=None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados, pela empresa da folha que o portal indica."""
    base = raiz(orgao["link"])
    p = portal or Portal(base)
    paginas = p.paginas_de_pessoal(orgao["link"])
    texto = html.unescape("\n".join(paginas.values()))
    motivos = []

    dos_links, padrao = candidatos_fator(texto, orgao)
    if dos_links:
        r = pela_fator(orgao, meses, dos_links, f, hoje)
        if not isinstance(r, str):
            return r
        motivos.append(r)
    conexao = sudoeste.conexao_do_link(texto)
    if conexao:
        r = pela_sudoeste(orgao, meses, conexao, sud)
        if not isinstance(r, str):
            return r
        motivos.append(r)
    if padrao:
        r = pela_fator(orgao, meses, padrao, f, hoje)
        if not isinstance(r, str):
            linhas, resumo = r
            return linhas, resumo | {"consulta": resumo["consulta"] + " (código do padrão; o portal não tem o link)"}
        if "nenhum código" not in r:
            motivos.append(r)

    arquivos = pdfs(texto)
    if arquivos:
        motivo = f"só PDF da folha no portal ({len(arquivos)} arquivos nas páginas de pessoal, sem consulta)"
    elif _VAZIO in texto:
        motivo = "o portal não publica a folha (os itens de pessoal dizem 'Ainda não há registro publicado')"
    else:
        motivo = "nenhuma folha nem link para sistema de folha nas páginas de pessoal"
    raise SemConsulta("; ".join([motivo] + motivos))
