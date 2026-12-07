"""Robô da administracaopublica.com.br (Workcenter Consultoria, São Luís): 61 prefeituras e Câmaras do MA e do PI.

Como a página faz, sem captcha nem login:
- `administracaopublica.com.br/v2/folhadomaranhao?token=<órgão>` (ou `folhadopiaui`) é um site Next.js que já vem
  pronto do servidor. A lista de meses está no `<select name="PERIODO">` (valores "10-2026"); as pessoas do mês vêm
  nos dados da página (`self.__next_f.push(...)`), 50 por página, com `meta` = {page, totalPages, total}.
- Parâmetros: `periodo=10-2026`, `page=2` e `q=<trecho do nome>` (a busca é só pelo nome, não pelo cargo).
- O link `/relacao-nominal?token=...` do PNTP mostra a mesma folha sem paginação; o robô usa sempre a página da folha
  (`/v2/<folhadoXX>?token=...`), que pagina. O token do órgão vale em todas as páginas do portal: quando o link é
  outra página (a tabela remuneratória) ou o site próprio do órgão, que liga o portal com o token em todo link (lgpd,
  e-SIC, leis), o robô monta a folha do estado (MA ou PI) com esse token.
- Sem `tipo_folha`, a página traz a folha mensal ("Folha Mensal" no MA, "Normal" no PI). As outras folhas (13º,
  complementar, rescisão) ficam de fora e são anotadas no resumo.

CPF: a tela mostra o CPF escondido, mas os dados da página trazem o CPF inteiro de todo mundo (avisado em 04/12/2026).
Este robô copia de cada pessoa só os campos da lista CAMPOS e larga a página na hora: o CPF nunca é guardado, gravado
nem impresso. Para passar pelo menor número de páginas possível, numa folha grande o robô lê o mês mais recente
inteiro, acha os eleitos e, nos outros meses, procura só pelo nome deles (`q=`).

Todos os órgãos estão no mesmo servidor: uma chamada por vez (trava do módulo), com pausa entre elas.
"""

from __future__ import annotations

import json
import re
import threading
import urllib.parse
from collections import Counter
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato

EMPRESAS = ("outra:administracaopublica.com.br",)
BASE = "https://administracaopublica.com.br/v2/{caminho}?token={token}"
CAMPOS = ("nome", "descricao", "valor_bruto", "valor_liquido", "mes", "ano", "tipo_folha", "tipo_folha_descricao")
MENSAL = re.compile(r"^\s*(folha\s+)?(mensal|normal)\s*$", re.I)
VARRER_ATE = 4      # folha com até tantas páginas: lida inteira todo mês (Câmaras)
VARREDURAS = 2      # folha grande: quantos meses, no máximo, lidos inteiros procurando os eleitos

_TRAVA = threading.Lock()
_HTTP = Http(pausa=1.5, tentativas=2, tempo=30)
_dec = json.JSONDecoder()


class Portal:
    """Pede páginas ao servidor, uma por vez entre todos os órgãos."""

    def __init__(self, http: Http | None = None):
        self.http = http or _HTTP

    def pagina(self, url: str) -> str:
        with _TRAVA:
            st, corpo = self.http.chamar(url, cabecalhos={"Accept": "text/html"})
        if st in (401, 403, 429):
            raise ConnectionError(f"o portal recusou o robô ({st})")
        if st >= 400:
            raise ConnectionError(f"{st} em {url}")
        return corpo.decode("utf-8", "replace")


# Página da folha de cada estado. O token do órgão é o mesmo em todas as páginas do portal: o link do PNTP pode ser
# outra página (`/admpublica/tabela-remuneratoria-dos-cargos-e-funcoes?token=...`) e a folha sai pelo estado.
FOLHA_DA_UF = {"MA": "folhadomaranhao", "PI": "folhadopiaui"}


def ler_link(link: str, uf: str = "") -> tuple[str, str]:
    """(caminho, token): 'folhadomaranhao' e o token do órgão."""
    c = re.search(r"/v2/(folhado[a-z]+)", link or "")
    t = re.search(r"[?&]token=([0-9A-Za-z]+)", link or "")
    caminho = c.group(1) if c else None
    if not caminho and "administracaopublica.com.br" in (link or ""):
        caminho = FOLHA_DA_UF.get((uf or "").upper())
    if not caminho or not t:
        raise SemConsulta(f"link sem folha ou sem token: {link}")
    return caminho, t.group(1)


_TOKEN_NO_SITE = re.compile(r"administracaopublica\.com\.br/[^\"'\s<>]*?[?&](?:amp;|#038;)?token=([0-9a-f]{20,})", re.I)


def token_do_site(html: str) -> str | None:
    """O token do órgão tirado dos links do site próprio para o portal (lgpd, e-SIC, leis...): o site o mostra a todo
    visitante. Se houver mais de um, vale o mais citado. Os modelos `token={*}` do menu não contam."""
    tokens = Counter(t.lower() for t in _TOKEN_NO_SITE.findall(html or ""))
    return tokens.most_common(1)[0][0] if tokens else None


def link_da_folha(orgao: dict, portal: Portal) -> str:
    """O link do orgaos.csv, ou, quando ele é o site próprio do órgão (sem token), a folha do estado com o token que o
    site usa nos links para o portal."""
    link = (orgao.get("link") or "").strip()
    caminho = FOLHA_DA_UF.get((orgao.get("uf") or "").upper())
    if "administracaopublica.com.br" in link or not caminho or not re.match(r"https?://", link):
        return link
    try:
        token = token_do_site(portal.pagina(link))
    except ConnectionError as e:
        raise SemConsulta(f"site próprio não abriu: {e}") from e
    if not token:
        raise SemConsulta(f"link sem folha ou sem token: {link} (o site não liga o portal com token)")
    return BASE.format(caminho=caminho, token=token)


def _so_campos(o: dict) -> dict:
    """Copia só o que interessa. O CPF (e o resto) fica para trás."""
    return {k: o.get(k) for k in CAMPOS}


def ler_pagina(html: str) -> dict:
    """Meses publicados, mês mostrado, paginação, folhas e pessoas (só CAMPOS) de uma página do portal."""
    periodos = []
    for v in re.findall(r'<option value="(\d{1,2})-(\d{4})"', html):
        p = (int(v[1]), int(v[0]))
        if p not in periodos:
            periodos.append(p)
    fluxo = "".join(json.loads(p) for p in re.findall(r'self\.__next_f\.push\(\[1,(".*?")\]\)</script>', html, re.S))

    def valor(chave):
        m = re.search(rf'"{chave}"\s*:\s*', fluxo)
        return _dec.raw_decode(fluxo, m.end())[0] if m else None

    pessoas = []
    for m in re.finditer(r'(?m)^[0-9a-f]+:(\{")', fluxo):
        try:
            o = _dec.raw_decode(fluxo, m.start(1))[0]
        except ValueError:
            continue
        if isinstance(o, dict) and "nome" in o and "descricao" in o and "valor_bruto" in o:
            pessoas.append(_so_campos(o))
    meta = valor("meta") or {}
    return {"periodos": periodos, "pessoas": pessoas, "total_paginas": int(meta.get("totalPages") or 1),
            "folhas": [(t.get("tipo_folha") or "", t.get("total") or "") for t in (valor("tipos") or [])]}


def _num(v) -> float | None:
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _mensal(p: dict) -> bool:
    t = p.get("tipo_folha_descricao") or p.get("tipo_folha")
    return t is None or t == 0 or bool(MENSAL.match(str(t)))


def _busca(nome: str) -> str:
    """O trecho do nome para a busca: o maior pedaço sem letra quebrada (o portal manda '�' em alguns nomes)."""
    return max(re.split(r"[�?]", nome), key=len).strip()


def coletar(orgao: dict, meses: int, portal: Portal | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    portal = portal or Portal()
    caminho, token = ler_link(link_da_folha(orgao, portal), orgao.get("uf", ""))
    base = BASE.format(caminho=caminho, token=token)
    primeira = ler_pagina(portal.pagina(base))
    periodos = sorted(primeira["periodos"], reverse=True)
    if not periodos:
        raise SemConsulta("portal sem meses publicados")
    fora = sorted({f for f, _ in primeira["folhas"] if f and not MENSAL.match(f)})
    alvo = periodos[:meses]
    resumo = {"consulta": caminho + (f" (fora: {', '.join(fora)})" if fora else ""), "meses_publicados": len(periodos),
              "ultimo_mes": f"{alvo[0][0]}-{alvo[0][1]:02d}", "cargos": ""}

    def pessoas_do_mes(ano, mes, q=None) -> list[dict]:
        url = f"{base}&periodo={mes}-{ano}" + (f"&q={urllib.parse.quote(q)}" if q else "")
        pag = ler_pagina(portal.pagina(url))
        out = list(pag["pessoas"])
        for n in range(2, pag["total_paginas"] + 1):
            out += ler_pagina(portal.pagina(f"{url}&page={n}"))["pessoas"]
        return [p for p in out if p.get("ano") in (None, ano) and p.get("mes") in (None, mes)]

    def eleitos(pessoas):
        return [p for p in pessoas if mandato(str(p.get("descricao") or "")) and _mensal(p)]

    grande = primeira["total_paginas"] > VARRER_ATE
    achados: list[tuple[int, int, dict]] = []
    nomes: set[str] = set()
    varreduras = 0
    for ano, mes in alvo:
        if not grande or not nomes:
            if grande and varreduras >= VARREDURAS:
                break  # folha grande sem eleitos nos meses lidos inteiros: não vale ler o resto
            varreduras += 1
            doms = eleitos(pessoas_do_mes(ano, mes))
            nomes |= {p["nome"] for p in doms if p.get("nome")}
        else:
            doms = []
            for nome in sorted(nomes):
                doms += [p for p in eleitos(pessoas_do_mes(ano, mes, _busca(nome))) if p.get("nome") == nome]
        achados += [(ano, mes, p) for p in doms]

    # Um por pessoa e mês. Às vezes a folha mensal paga o mesmo eleito em duas linhas no mesmo mês (Barra do Corda,
    # 03/2026: R$ 11.900 + R$ 800 = os R$ 12.700 dos outros meses): as linhas são somadas.
    hoje = date.today().isoformat()
    juntas: dict[tuple, Linha] = {}
    for ano, mes, p in achados:
        cargo = str(p.get("descricao") or "").strip()
        nome = str(p.get("nome") or "").strip()
        bruto, liquido = _num(p.get("valor_bruto")), _num(p.get("valor_liquido"))
        chave = (nome, cargo, ano, mes)
        if chave in juntas:
            j = juntas[chave]
            j.bruto = None if j.bruto is None and bruto is None else round((j.bruto or 0) + (bruto or 0), 2)
            j.liquido = None if j.liquido is None and liquido is None else round((j.liquido or 0) + (liquido or 0), 2)
            continue
        juntas[chave] = Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
            orgao=orgao["orgao"], empresa="administracaopublica", mandato=mandato(cargo), nome=nome, cargo=cargo,
            competencia=f"{ano}-{mes:02d}", bruto=bruto, liquido=liquido, situacao="", fonte=base, coletado_em=hoje)
    out = list(juntas.values())
    resumo["cargos"] = "; ".join(sorted({x.cargo for x in out}))
    return out, resumo
