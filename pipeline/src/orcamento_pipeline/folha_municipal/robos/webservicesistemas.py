"""Robô da Web Service Sistemas (webservicesistemas.com.br): sites de prefeituras e Câmaras do Maranhão.

O site do órgão (Nuxt) monta o menu da transparência por uma API: `GET <site>/api/prefeitura` dá o órgão e o endereço do
portal (`link_transparencia`), e `GET <site>/api/transparencia?link_transparencia=<endereço>` dá os grupos do menu, cada
um com itens {description, url}. O item "Folha De Pagamento" (grupo RECURSOS HUMANOS) leva:

- ao portal da própria Web Service, em Adianti (PHP): `https://transparencia.<site>/index.php?class=folhaPagamentoList`,
  lido aqui (abaixo); ou
- ao portal SCPI da Fiorilli (`http://<servidor>:<porta>/transparencia/Default.aspx?...`): `robos/fassil.py`.
Quando o portal Adianti não tem folha nenhuma nos últimos dois anos (Prefeitura de Senador Alexandre Costa), o robô tenta
o SCPI que aparece nos outros itens do menu.

Adianti: `GET engine.php?class=folhaPagamentoList` abre a sessão (os selects `meses`, 1 a 12, e `anos`, com os anos que
há); `POST engine.php?class=folhaPagamentoList&method=onSearch` com {nome, meses, anos, ...} filtra e dá a 1ª página (10
linhas), e `GET engine.php?class=folhaPagamentoList&method=onReload&offset=..&limit=10&page=..` dá as outras (o filtro
fica na sessão). Cada linha: nome; um bloco com "Competência: 10/2026 ... Cargo: VEREADOR (A) Local de Trabalho: ...";
bruto, descontos e líquido. O formulário não filtra por cargo:
- na Câmara, o robô lê o mês inteiro (de 3 a 8 páginas);
- na prefeitura (mais de 150 páginas por mês), procura pelo nome o prefeito e o vice eleitos em 2024 (TSE,
  `comum.eleitos_2024`) e fica com as linhas cujo cargo é de prefeito ou vice (o vice que é secretário não entra).

O portal repete linhas: iguais (ficam uma) e, em novembro, uma segunda linha da mesma pessoa no mesmo mês com outros
valores (o 13º, sem nome de folha). Fica a linha cujo bruto é o de costume da pessoa (o mais frequente nos outros meses)
e, sem isso, a de maior bruto. As linhas saem com `empresa="webservicesistemas"`.
"""

from __future__ import annotations

import html
import json
import re
from collections import Counter
from datetime import date
from urllib.parse import quote, urlsplit

from ..comum import Linha, SemConsulta, eleitos_2024, sem_acento
from . import fassil
from ._mensal import Sessao, percorrer
from ._repasse import repassar

EMPRESAS = ("outra:webservicesistemas.com.br",)
EMPRESA = "webservicesistemas"
POR_PAGINA = 10       # o portal ignora outro limite
PAGINAS_MAX = 60      # uma Câmara com mais que isso no mês é outra coisa
CLASSE = "folhaPagamentoList"
_SCPI = re.compile(r"^(https?://[^/]+/transparencia/)", re.I)
_TR = re.compile(r'<tr id="row_\d+">(.*?)</tr>', re.S)


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _json(s: Sessao, url: str):
    st, _, corpo = s.pedir(url, cabecalhos={"Accept": "application/json"})
    if st >= 400:
        raise ConnectionError(f"{url}: {st}")
    try:
        return json.loads(corpo)
    except ValueError:
        raise ConnectionError(f"{url}: a API não devolveu JSON") from None


def menu(s: Sessao, orgao: dict) -> list[tuple[str, str, str]]:
    """[(grupo, descrição, url)] do menu da transparência do site, pela API do site."""
    u = urlsplit(orgao.get("link") or orgao.get("site") or "")
    if not u.netloc:
        raise SemConsulta(f"órgão sem endereço: {orgao.get('link')!r}")
    site = f"https://{u.netloc}"
    p = _json(s, site + "/api/prefeitura")
    p = p.get("data", p) if isinstance(p, dict) else p
    p = (p[0] if p else {}) if isinstance(p, list) else p
    lt = (p or {}).get("link_transparencia")
    if not lt:
        raise SemConsulta(f"{site}/api/prefeitura não traz o endereço do portal da transparência")
    d = _json(s, f"{site}/api/transparencia?link_transparencia={quote(lt, safe='')}")
    out = []
    for g in ((d or {}).get("data") or {}).values():
        for it in (g or {}).get("items") or []:
            if it.get("url"):
                out.append((g.get("nome") or "", it.get("description") or "", it["url"].strip()))
    return out


# --- o portal Adianti ---

def linhas_adianti(pagina: str) -> list[dict]:
    out = []
    for tr in _TR.findall(pagina or ""):
        c = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S)
        if len(c) < 5:
            continue
        bloco = _texto(c[1])
        comp = re.search(r"Compet[êe]ncia:\s*(\d{1,2})/(\d{4})", bloco)
        cargo = re.search(r"Cargo:\s*(.*?)\s*(?:Local de Trabalho:|$)", bloco)
        out.append({"nome": _texto(c[0]), "cargo": cargo.group(1) if cargo else "",
                    "competencia": (int(comp.group(2)), int(comp.group(1))) if comp else None,
                    "bruto": _texto(c[2]), "liquido": _texto(c[4])})
    return out


class Adianti:
    def __init__(self, s: Sessao, url: str):
        u = urlsplit(url)
        self.s = s
        self.base = f"{u.scheme}://{u.netloc}{u.path.rsplit('/', 1)[0]}"
        self.fonte = f"{self.base}/index.php?class={CLASSE}"
        self._anos: set[int] | None = None

    def anos(self) -> set[int]:
        if self._anos is None:
            h = self.s.texto(f"{self.base}/engine.php?class={CLASSE}")
            sel = re.search(r'<select[^>]*name="anos"[^>]*>(.*?)</select>', h, re.S)
            if not sel:
                raise ConnectionError(f"{self.fonte}: a página não tem o select de anos da folha")
            self._anos = {int(a) for a in re.findall(r'value="(\d{4})"', sel.group(1))}
        return self._anos

    def buscar(self, ano: int, mes: int, nome: str = "") -> list[dict]:
        """As linhas do mês (com o filtro de nome), todas as páginas."""
        if ano not in self.anos():
            return []
        form = {"nome": nome, "unidadeNome": "", "meses": str(mes), "anos": str(ano), "valorBruto": "",
                "valor_liquido": "", "data_admissao": "", "carga_horaria": "", "current_tab": ""}
        pagina = self.s.texto(f"{self.base}/engine.php?class={CLASSE}&method=onSearch", form)
        out = linhas_adianti(pagina)
        n = 1
        while len(out) == n * POR_PAGINA and n < PAGINAS_MAX:
            n += 1
            pagina = self.s.texto(f"{self.base}/engine.php?class={CLASSE}&method=onReload&offset={(n - 1) * POR_PAGINA}"
                                  f"&limit={POR_PAGINA}&direction=asc&page={n}&first_page=1&order=nome")
            novas = linhas_adianti(pagina)
            if not novas or novas[0] == out[-POR_PAGINA]:
                break
            out += novas
        return [r for r in out if r["competencia"] in (None, (ano, mes))]


def uma_por_mes(linhas: list[Linha]) -> list[Linha]:
    """Uma linha por pessoa e mês: a do bruto de costume da pessoa ou, sem isso, a de maior bruto."""
    grupos: dict[tuple[str, str], list[Linha]] = {}
    for x in linhas:
        grupos.setdefault((x.nome, x.competencia), []).append(x)
    costume: dict[str, Counter] = {}
    for (nome, _), g in grupos.items():
        if len(g) == 1:
            costume.setdefault(nome, Counter())[g[0].bruto] += 1
    out = []
    for (nome, _), g in grupos.items():
        if len(g) > 1:
            c = costume.get(nome)
            habitual = [x for x in g if c and x.bruto == c.most_common(1)[0][0]]
            g = habitual or sorted(g, key=lambda x: x.bruto or 0, reverse=True)
        out.append(g[0])
    return out


def coletar_adianti(orgao: dict, meses: int, s: Sessao, url: str, hoje: date | None = None
                    ) -> tuple[list[Linha], dict]:
    a = Adianti(s, url)
    if orgao["orgao"] == "camara":
        def mes(ano: int, m: int) -> list[dict]:
            return a.buscar(ano, m)
    else:
        nomes = [n for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if c in ("PREFEITO", "VICE-PREFEITO")]
        if not nomes:
            raise SemConsulta("a folha da prefeitura não filtra por cargo e não há a lista de eleitos do TSE")

        def mes(ano: int, m: int) -> list[dict]:
            if not a.buscar(ano, m):   # mês sem folha (a 1ª página vem vazia)
                return []
            achadas = [r for n in nomes for r in a.buscar(ano, m, n)]
            # mês com folha e sem o prefeito/vice: uma linha sem cargo, que `percorrer` conta como publicado e pula
            return achadas or [{"nome": "", "cargo": ""}]
    try:
        linhas, resumo = percorrer(orgao, EMPRESA, a.fonte, meses, mes, hoje=hoje)
    except SemConsulta as e:
        if a.anos():
            raise SemConsulta(f"{e} (o último ano do portal é {max(a.anos())})") from None
        raise
    return uma_por_mes(linhas), resumo


def scpi(url: str) -> str | None:
    """A pasta do portal SCPI (Fiorilli) de um link, ou None."""
    m = _SCPI.match(url or "")
    return m.group(1) if m and urlsplit(url).port else None


def coletar(orgao: dict, meses: int, s: Sessao | None = None, robos: dict | None = None, hoje: date | None = None
            ) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados, pelo item de folha do menu do site."""
    s = s or Sessao(tempo=60)
    scpi_coletar = (robos or {}).get("scpi", fassil.coletar)
    itens = menu(s, orgao)
    # o item às vezes se chama "Relação Nominal dos Servidores" (Câmara de Vitorino Freire): vale também pelo endereço
    folha = [u for _, d, u in itens if "FOLHA" in sem_acento(d) or f"class={CLASSE}" in u]
    motivos = []
    for url in dict.fromkeys(folha):
        if f"class={CLASSE}" in url:
            try:
                return coletar_adianti(orgao, meses, s, url, hoje)
            except SemConsulta as e:
                motivos.append(f"portal da Web Service ({url}): {e}")
        elif pasta := scpi(url):
            return repassar(orgao, meses, pasta + "Default.aspx?AcessoIndividual=LnkServidores", scpi_coletar,
                            "SCPI (Fiorilli)", EMPRESA)
        else:
            motivos.append(f"o item de folha leva a {url}, que este robô não lê")
    if not folha:
        motivos.append("o menu da transparência do site não tem item de folha de pagamento")
    # sem folha no portal próprio: o SCPI dos outros itens do menu, se houver
    for pasta in dict.fromkeys(p for _, _, u in itens if (p := scpi(u))):
        try:
            return repassar(orgao, meses, pasta + "Default.aspx?AcessoIndividual=LnkServidores", scpi_coletar,
                            "SCPI (Fiorilli)", EMPRESA)
        except SemConsulta as e:
            motivos.append(str(e))
    raise SemConsulta("; ".join(motivos))

