"""Robô da administracaotransparente.com.br: 12 prefeituras e Câmaras do PI.

Outra empresa, não a administracaopublica.com.br (robô `admpublica`). O portal é JSF/PrimeFaces, um órgão por
parâmetro `p=` (ex.: `?p=GUARIBAS`, `?p=CAXINGO_CAMARA`), às vezes na porta 8443.

Como a página faz, sem captcha nem login:
- `GET /portaltransparencia/faces/v2/recursos_humanos/folha_pagamento_listar.xhtml?p=<órgão>` abre a folha de todos
  os meses (mais recente primeiro), 15 por página. O robô usa sempre essa página, mesmo quando o link do PNTP aponta
  para `servidor_pensionista_listar.xhtml` ou `recursos_humanos.xhtml` do mesmo órgão.
- O formulário de filtros (`filtrosLL`) tem "Cargo Descrição" (busca por trecho), "Mês" e "Ano". O botão "Buscar" é
  um POST parcial do JSF (`javax.faces.partial.ajax`) com o `javax.faces.ViewState` da página e a sessão
  (cookie JSESSIONID). Com só o cargo preenchido, volta a folha desse cargo em todos os meses.
- A paginação (`tbPrincipal:tabela_pagination`) aceita `tabela_rows` grande: o robô pede 200 por vez.
- Colunas: Ano, Mês, Servidor, CPF (escondido), Matrícula, Cargo, Venc. Base, Venc. Total (o bruto), Venc. Líquido.
  O robô copia de cada linha só ano, mês, nome, cargo, bruto e líquido; CPF e matrícula ficam para trás.

O portal não diz o tipo de folha. Num mês com mais de uma linha da mesma pessoa e cargo (13º, adiantamento do 13º,
férias: Guaribas 07/2026 tem 8.270 + 4.135 para a vice), fica a linha da folha gerada primeiro no mês (o menor
`data-rk`, o número do registro): nos meses conferidos é a mensal, e as outras vêm depois. Linha de R$ 0 ou
R$ 0,01 só fica se não houver outra. As linhas de fora são contadas no resumo.
"""

from __future__ import annotations

import html
import http.cookiejar
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import BUSCA_CARGOS, UA, Linha, SemConsulta, mandato

EMPRESAS = ("outra:administracaotransparente.com.br",)
CAMINHO = "/portaltransparencia/faces/v2/recursos_humanos/folha_pagamento_listar.xhtml"
TABELA = "tbPrincipal:tabela"
POR_PAGINA = 200
PAUSA, TENTATIVAS, TEMPO = 1.0, 3, 90

_TRAVA = threading.Lock()   # todos os órgãos no mesmo servidor: uma chamada por vez
_ultima = [0.0]


class Sessao:
    """Uma sessão JSF (cookie JSESSIONID), com pausa entre chamadas e novas tentativas em erro de rede ou 5xx."""

    def __init__(self):
        self.abridor = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def _chamar(self, url: str, campos: dict | None) -> tuple[str, str]:
        h = {"User-Agent": UA, "Accept": "text/html,application/xml"}
        dados = None
        if campos is not None:
            dados = urllib.parse.urlencode(campos).encode()
            h |= {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8", "Faces-Request": "partial/ajax",
                  "X-Requested-With": "XMLHttpRequest"}
        erro = None
        for i in range(TENTATIVAS):
            with _TRAVA:
                espera = PAUSA - (time.monotonic() - _ultima[0])
                if espera > 0:
                    time.sleep(espera)
                try:
                    with self.abridor.open(urllib.request.Request(url, data=dados, headers=h), timeout=TEMPO) as r:
                        return r.geturl(), r.read().decode("utf-8", "replace")
                except urllib.error.HTTPError as e:
                    if e.code < 500 or i == TENTATIVAS - 1:
                        raise ConnectionError(f"{e.code} em {url}") from None
                    erro = e
                except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                    erro = e
                finally:
                    _ultima[0] = time.monotonic()
            time.sleep(3 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")

    def get(self, url: str) -> tuple[str, str]:
        """(endereço final, depois dos redirecionamentos: a porta 8443 manda para o endereço sem porta; página)."""
        return self._chamar(url, None)

    def post(self, url: str, campos: dict) -> str:
        return self._chamar(url, campos)[1]


def ler_link(link: str) -> tuple[str, str]:
    """(endereço da página da folha, órgão `p=`) a partir do link do PNTP."""
    u = urllib.parse.urlparse(link or "")
    p = urllib.parse.parse_qs(u.query).get("p")
    if "administracaotransparente.com.br" not in u.netloc or not p:
        raise SemConsulta(f"link sem órgão (p=): {link}")
    return f"https://{u.netloc}{CAMINHO}?p={urllib.parse.quote(p[0])}", p[0]


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _num(v: str) -> float | None:
    v = (v or "").replace("R$", "").strip()
    if not v:
        return None
    try:
        return float(v.replace(".", "").replace(",", "."))
    except ValueError:
        return None


def _viewstate(texto: str) -> str | None:
    m = re.search(r'name="javax\.faces\.ViewState"[^>]*value="([^"]+)"', texto) or \
        re.search(r'<update id="[^"]*javax\.faces\.ViewState[^"]*"><!\[CDATA\[([^\]]+)\]\]>', texto)
    return m.group(1) if m else None


def ler_formulario(texto: str) -> dict:
    """Os campos do filtro (pelo rótulo), o botão Buscar, o action do formulário e as colunas da tabela."""
    i = texto.find('id="filtrosLL"')
    if i < 0:
        raise SemConsulta("a página não tem o filtro da folha (filtrosLL)")
    form = texto[texto.rfind("<form", 0, i):texto.find("</form>", i)]
    acao = re.search(r'action="([^"]+)"', form)
    campos = {}
    for rotulo, nome in re.findall(r'<label[^>]*>([^<]*)</label>\s*<input id="([^"]+)"', form):
        campos[_texto(rotulo).upper()] = nome
    buscar = re.search(r'<button id="([^"]+)"[^>]*>(?:(?!</button>).)*Buscar', form, re.S)
    cargo = next((n for r, n in campos.items() if r.startswith("CARGO DESC")), None)
    if not cargo or not buscar:
        raise SemConsulta("o filtro da folha não tem busca por cargo")
    cab = [_texto(c) for c in re.findall(r'role="columnheader"[^>]*><span>([^<]*)', texto)]
    return {"acao": html.unescape(acao.group(1)) if acao else CAMINHO, "campos": list(campos.values()),
            "cargo": cargo, "buscar": buscar.group(1), "colunas": cab, "viewstate": _viewstate(texto)}


def _indices(colunas: list[str]) -> dict:
    """Posição de cada coluna que interessa (pelo título; sem título, a ordem conhecida)."""
    padrao = {"ano": 0, "mes": 1, "nome": 2, "cargo": 5, "bruto": 7, "liquido": 8}
    norm = [re.sub(r"[^A-Z. ]", "", c.upper().replace("Ê", "E").replace("Í", "I")).strip() for c in colunas]
    achar = {"ano": "ANO", "mes": "MES", "nome": "SERVIDOR", "cargo": "CARGO", "bruto": "VENC. TOTAL",
             "liquido": "VENC. LIQUIDO"}
    out = {}
    for k, t in achar.items():
        out[k] = norm.index(t) if t in norm else padrao[k]
    return out


def ler_linhas(texto: str, idx: dict) -> list[dict]:
    """As linhas da tabela: só ano, mês, nome, cargo, bruto, líquido e o número do registro (data-rk)."""
    out = []
    for m in re.finditer(r'<tr data-ri="\d+"(?: data-rk="(\d+)")?[^>]*role="row"', texto):
        fim = texto.find("<tr data-ri=", m.end())
        trecho = texto[m.end():fim if fim > 0 else len(texto)]
        celulas = [_texto(c) for c in re.split(r'<td role="gridcell"[^>]*>', trecho)[1:]]
        if len(celulas) <= max(idx.values()):
            continue
        try:
            ano, mes = int(celulas[idx["ano"]]), int(celulas[idx["mes"]])
        except ValueError:
            continue
        out.append({"rk": int(m.group(1)) if m.group(1) else 0, "ano": ano, "mes": mes, "nome": celulas[idx["nome"]],
                    "cargo": celulas[idx["cargo"]], "bruto": _num(celulas[idx["bruto"]]),
                    "liquido": _num(celulas[idx["liquido"]])})
    return out


def total(texto: str) -> int | None:
    m = re.search(r'"totalRecords"\s*:\s*(\d+)', texto) or re.search(r"no total de (\d+)", texto)
    return int(m.group(1)) if m else None


def buscar_cargo(sessao: Sessao, url: str, form: dict, termo: str, idx: dict) -> list[dict]:
    """Todas as linhas (todos os meses) cujo cargo contém `termo`."""
    acao = urllib.parse.urljoin(url, form["acao"])
    vs = form["viewstate"] or ""
    campos = {"javax.faces.partial.ajax": "true", "javax.faces.source": form["buscar"],
              "javax.faces.partial.execute": "filtrosLL", "javax.faces.partial.render": "tbPrincipal",
              form["buscar"]: form["buscar"], "filtrosLL": "filtrosLL"}
    campos |= {c: "" for c in form["campos"]} | {form["cargo"]: termo, "javax.faces.ViewState": vs}
    resp = sessao.post(acao, campos)
    vs = _viewstate(resp) or vs
    n = total(resp)
    if n is None:
        raise ConnectionError(f"resposta sem tabela ao buscar o cargo {termo}")
    linhas = ler_linhas(resp, idx) if n <= 15 else []
    primeiro = len(linhas)
    while primeiro < n:
        resp = sessao.post(acao, {
            "javax.faces.partial.ajax": "true", "javax.faces.source": TABELA, "javax.faces.partial.execute": TABELA,
            "javax.faces.partial.render": TABELA, TABELA: TABELA, f"{TABELA}_pagination": "true",
            f"{TABELA}_first": str(primeiro), f"{TABELA}_rows": str(POR_PAGINA), f"{TABELA}_skipChildren": "true",
            f"{TABELA}_encodeFeature": "true", "tbPrincipal": "tbPrincipal", "javax.faces.ViewState": vs})
        vs = _viewstate(resp) or vs
        novas = ler_linhas(resp, idx)
        if not novas:
            raise ConnectionError(f"página vazia em {primeiro} de {n} (cargo {termo})")
        linhas += novas
        primeiro += len(novas)
    return linhas


def _menos(ano: int, mes: int, n: int) -> tuple[int, int]:
    k = ano * 12 + (mes - 1) - n
    return k // 12, k % 12 + 1


def coletar(orgao: dict, meses: int, sessao: Sessao | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos `meses` meses até o último publicado."""
    sessao = sessao or Sessao()
    url, p = ler_link(orgao["link"])
    url, texto = sessao.get(url)
    if 'id="tbPrincipal' not in texto:
        raise SemConsulta(f"a página da folha não abriu para p={p}")
    form = ler_formulario(texto)
    idx = _indices(form["colunas"])
    primeiras = ler_linhas(texto, idx)
    if not primeiras:
        raise SemConsulta(f"folha vazia (p={p})")
    ultimo = max((r["ano"], r["mes"]) for r in primeiras)
    desde = _menos(*ultimo, meses - 1)

    achadas: dict[tuple, dict] = {}
    for termo in BUSCA_CARGOS:
        for r in buscar_cargo(sessao, url, form, termo, idx):
            if mandato(r["cargo"]):
                achadas[(r["rk"], r["ano"], r["mes"], r["nome"], r["cargo"])] = r
    pub = sorted({(r["ano"], r["mes"]) for r in achadas.values()}, reverse=True)
    if pub and pub[0] > ultimo:
        ultimo, desde = pub[0], _menos(*pub[0], meses - 1)
    resumo = {"consulta": f"folha_pagamento_listar (p={p})", "meses_publicados": len(pub),
              "ultimo_mes": f"{ultimo[0]}-{ultimo[1]:02d}", "cargos": ""}

    # Uma linha por pessoa, cargo e mês: a de menor data-rk (a folha gerada primeiro, a mensal), passando à frente
    # as linhas com valor de verdade (Bom Jesus 02/2025 tem uma linha de R$ 0,01 gerada antes da mensal).
    hoje = date.today().isoformat()
    juntas: dict[tuple, tuple[int, Linha]] = {}
    extras = 0
    for r in sorted(achadas.values(), key=lambda r: ((r["bruto"] or 0) <= 1, r["rk"])):
        if (r["ano"], r["mes"]) < desde or (r["ano"], r["mes"]) > ultimo:
            continue
        chave = (r["nome"], r["cargo"], r["ano"], r["mes"])
        if chave in juntas:
            extras += 1
            continue
        juntas[chave] = (r["rk"], Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
            orgao=orgao["orgao"], empresa="administracaotransparente", mandato=mandato(r["cargo"]), nome=r["nome"],
            cargo=r["cargo"], competencia=f"{r['ano']}-{r['mes']:02d}", bruto=r["bruto"], liquido=r["liquido"],
            situacao="", fonte=url, coletado_em=hoje))
    if extras:
        resumo["consulta"] += f" ({extras} linhas a mais no mesmo mês ficaram de fora: 13º/férias)"
    out = [l for _, l in juntas.values()]
    resumo["cargos"] = "; ".join(sorted({x.cargo for x in out}))
    return out, resumo
