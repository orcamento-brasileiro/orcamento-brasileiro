"""Robô da Seticons (e-TICons, siteseticons.com.br): portais de prefeituras e Câmaras da Paraíba, de Pernambuco e de MT.

Todos os órgãos ficam no mesmo servidor, numa página JSF (PrimeFaces), sem captcha nem login. Como a página faz:
1. O órgão é o CNPJ em base64 no endereço: `siteseticons.com.br/api/portal/<base64 do CNPJ>/servidores` abre a
   "Despesas com Servidores" do órgão e guarda o órgão na sessão (cookie JSESSIONID). `/portal/ws/empresa/<...>/`
   faz o mesmo. Quando o link do PNTP não tem o código (só `.../inicio.xhtml` ou `.../pessoal.xhtml`), o robô usa a
   busca de instituição da página inicial do portal (`form_inicial:empresa`, por nome) e, se não achar, o site do
   órgão (os sites da Seticons têm links com o código).
2. A página traz os anos (`exercicios`). Ao trocar o ano (chamada ajax "change"), a página devolve os meses e os
   cargos daquele ano ("2 - 40 Hrs VEREADOR"); o robô fica só com os cargos de mandato (comum.mandato).
3. "Aplicar Filtro" (ajax) com ano, mês e cargo devolve a tabela: matrícula, nome, CPF, cargo, vínculo, lotação,
   admissão, vantagens (bruto), descontos e líquido. A tabela mostra 20 por página; quando há mais, a paginação do
   PrimeFaces (`_pagination`, `_first`, `_rows`) traz até 100 de uma vez.
   O mês 13 ("Décimo Terceiro") fica de fora.

Dois casos sem consulta, conferidos em 05/12/2026 pelas duas rotas (`/api/portal` e `/portal/ws/empresa`):
- Página vazia, sem nenhum ano: a página diz "Quadro de Pessoal (*Dados obtidos pelo Sistema de Folha de Pagamento
  da e-TICons)"; o órgão que faz a folha em outro sistema fica sem lista (Taperoá, Junco do Seridó...).
- Lista sem valores: o órgão escolheu mostrar só matrícula, nome, cargo, vínculo e lotação (Câmara de Malta, Aguiar,
  Mataraca...). Nem o detalhe do servidor nem a exportação CSV trazem valor; a aba "Valores por Cargos/Funções" só
  dá o total do mês, não o valor de cada pessoa.

O CPF vem mascarado (`***.048.054-**`) e não é lido nem guardado.
Todas as chamadas passam por uma trava, uma por vez no servidor da Seticons, com pausa, mesmo com `--paralelo`.
"""

from __future__ import annotations

import base64
import html
import http.cookiejar
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:siteseticons.com.br",)   # valores da coluna `empresa` do orgaos.csv que este robô atende
BASE = "https://siteseticons.com.br"
SERVIDORES = BASE + "/api/portal/{codigo}/servidores"
ACAO = BASE + "/portal/faces/pages/despesa/servidor/inicio.xhtml"
INICIO = BASE + "/portal/faces/pages/inicio.xhtml"
INICIO_ACAO = BASE + "/portal/faces/index.xhtml"
F = "form_listagem_servidores"
TABELA = F + ":listagem_servidores"
POR_PAGINA = 100
CODIGO = re.compile(r"siteseticons\.com\.br/(?:api/portal|portal/ws/empresa)/([A-Za-z0-9+/]{12,}={0,2})")

# Uma chamada por vez ao servidor da Seticons (todos os órgãos estão nele), com pausa entre elas.
_TRAVA = threading.Lock()
_ULTIMA = [0.0]
PAUSA = 0.6


class Sessao(Http):
    """comum.Http com cookie de sessão, formulário (x-www-form-urlencoded) e uma chamada por vez à Seticons."""

    def __init__(self, tentativas: int = 3, tempo: int = 60):
        super().__init__(pausa=0.0, tentativas=tentativas, tempo=tempo)
        self.abridor = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def pedir(self, url: str, form: dict | None = None, ajax: bool = False) -> tuple[int, str]:
        h = {"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
        if ajax:
            h |= {"Faces-Request": "partial/ajax", "X-Requested-With": "XMLHttpRequest", "Accept": "application/xml"}
        erro = None
        for i in range(self.tentativas):
            with _TRAVA:
                espera = PAUSA - (time.monotonic() - _ULTIMA[0])
                if espera > 0:
                    time.sleep(espera)
                try:
                    with self.abridor.open(urllib.request.Request(url, data=dados, headers=h),
                                           timeout=self.tempo) as r:
                        return r.status, r.read().decode("utf-8", "replace")
                except urllib.error.HTTPError as e:
                    if e.code < 500 or i == self.tentativas - 1:
                        return e.code, e.read().decode("utf-8", "replace")
                    erro = e
                except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                    erro = e
                finally:
                    _ULTIMA[0] = time.monotonic()
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


# --- ler o HTML ---

def _viewstate(texto: str) -> str | None:
    m = re.search(r'name="javax\.faces\.ViewState"[^>]*value="([^"]+)"', texto) or \
        re.search(r'<update id="[^"]*javax\.faces\.ViewState[^"]*"><!\[CDATA\[([^\]]*)\]\]>', texto)
    return m.group(1) if m else None


def opcoes(texto: str, campo: str) -> list[tuple[str, str]]:
    """As opções (valor, texto) de um <select> do formulário; sem a primeira ("Selecione ...")."""
    m = re.search(rf'<select id="{re.escape(F)}:{campo}_input"[^>]*>(.*?)</select>', texto, re.S)
    if not m:
        return []
    return [(html.unescape(v), html.unescape(t).strip())
            for v, t in re.findall(r'<option value="([^"]*)"[^>]*>([^<]*)', m.group(1)) if v]


def limpar_cargo(texto: str) -> str:
    """'2 - 40 Hrs VEREADOR' e '40 HrsVEREADOR' -> 'VEREADOR'."""
    s = re.sub(r"^\s*\d+\s+-\s+", "", texto)
    s = re.sub(r"^\s*\d+\s*Hrs?\.?\s*", "", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip()


def _texto(celula: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", celula))).strip()


def colunas(texto: str) -> dict[str, int]:
    """Posição das colunas pelo título (aria-label dos <th>). O CPF não entra."""
    titulos = [sem_acento(html.unescape(t)) for t in re.findall(
        rf'<th id="{re.escape(TABELA)}:[^"]*"[^>]*aria-label="([^"]*)"', texto)]
    c = {}
    for i, t in enumerate(titulos):
        for chave, rx in (("nome", r"^NOME"), ("cargo", r"^CARGO"), ("vinculo", r"^VINCULO"),
                          ("bruto", r"^(VANTAGE|BRUTO|PROVENTO|REMUNERACAO)"), ("liquido", r"^LIQUIDO")):
            if chave not in c and re.search(rx, t):
                c[chave] = i
    return c


def linhas_da_tabela(texto: str) -> list[list[str]]:
    """As células de cada linha de dados da tabela (sem a linha "Nenhum registro encontrado")."""
    t = html.unescape(texto) if "<![CDATA[" in texto else texto
    m = re.search(rf'id="{re.escape(TABELA)}_data"[^>]*>(.*?)</tbody>', t, re.S)
    corpo = m.group(1) if m else t
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", corpo, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(tds) > 1:
            out.append([_texto(x) for x in tds])
    return out


def total_paginas(texto: str) -> int:
    m = re.search(r"P[aá]ginas?\s+\d+\s+de\s+(\d+)", html.unescape(texto))
    return int(m.group(1)) if m else 1


def _erro_jsf(texto: str) -> str | None:
    m = re.search(r'ui-messages-error[^>]*>(.*?)</div>', html.unescape(texto), re.S)
    return _texto(m.group(1))[:200] if m else None


def _num(v: str) -> float | None:
    s = (v or "").replace("R$", "").replace(".", "").replace(",", ".").strip()
    try:
        return float(s)
    except ValueError:
        return None


# --- o portal ---

class Seticons:
    def __init__(self, sessao: Sessao | None = None):
        self.sessao = sessao or Sessao()
        self.vs: str | None = None

    def pedir(self, url: str, form: dict | None = None, ajax: bool = False) -> tuple[int, str]:
        return self.sessao.pedir(url, form, ajax)

    # achar o órgão

    def buscar_instituicao(self, orgao: dict) -> str | None:
        """O código (base64 do CNPJ) pela busca de instituição da página inicial do portal."""
        st, texto = self.pedir(INICIO)
        vs = _viewstate(texto)
        if not vs:
            return None
        q = orgao["municipio"]
        st, r = self.pedir(INICIO_ACAO, {
            "javax.faces.partial.ajax": "true", "javax.faces.source": "form_inicial:empresa",
            "javax.faces.partial.execute": "form_inicial:empresa", "javax.faces.partial.render": "form_inicial:empresa",
            "form_inicial:empresa_query": q, "form_inicial": "form_inicial", "form_inicial:empresa_input": q,
            "javax.faces.ViewState": vs}, ajax=True)
        tipo = "PREFEITURA" if orgao["orgao"] == "prefeitura" else "CAMARA"
        mun, uf = re.escape(sem_acento(orgao["municipio"]).strip()), re.escape(orgao["uf"].upper())
        for cnpj, rotulo in re.findall(r'data-item-value="(\d{14})"[^>]*data-item-label="([^"]*)"',
                                       html.unescape(r)):
            r_ = re.sub(r"\s+", " ", sem_acento(rotulo)).strip()
            if re.match(rf"{tipo}\b.*\b{mun}\s*-\s*{uf}\b", r_) and not re.search(r"FUNDO|INSTITUTO|PREVID", r_):
                return base64.b64encode(cnpj.encode()).decode()
        return None

    def codigo(self, orgao: dict) -> str:
        m = CODIGO.search(orgao.get("link") or "")
        if m:
            return m.group(1)
        c = self.buscar_instituicao(orgao)
        if c:
            return c
        if orgao.get("site"):
            try:
                st, texto = self.pedir(orgao["site"])
                m = CODIGO.search(texto) if st == 200 else None
                if m:
                    return m.group(1)
            except ConnectionError:
                pass
        raise SemConsulta("não achei o código do órgão no portal da Seticons (link, busca por nome e site)")

    # consultar

    def abrir(self, codigo: str) -> str:
        st, texto = self.pedir(SERVIDORES.format(codigo=codigo))
        self.vs = _viewstate(texto)
        if st != 200 or not self.vs or f'id="{F}"' not in texto:
            raise SemConsulta(f"a página de servidores não abriu ({st})")
        return texto

    def _ajax(self, campos: dict, extra: dict) -> str:
        form = {F: F, f"{F}:nome": "", f"{F}:matricula": "", f"{F}:cargos_input": "", f"{F}:lotacoes_input": "",
                f"{F}:vinculo_input": "", f"{F}:exercicios_input": "", f"{F}:meses_input": "",
                "javax.faces.partial.ajax": "true", "javax.faces.ViewState": self.vs} | campos | extra
        st, r = self.pedir(ACAO, form, ajax=True)
        if st != 200 or "<partial-response" not in r:
            raise ConnectionError(f"Seticons: resposta inesperada ({st}) {r[:150]!r}")
        self.vs = _viewstate(r) or self.vs
        return r

    def ano(self, ano: str) -> tuple[list[int], list[tuple[str, str]]]:
        """Troca o ano: devolve os meses (sem o 13º) e os cargos (código, texto) daquele ano."""
        r = self._ajax({f"{F}:exercicios_input": ano}, {
            "javax.faces.source": f"{F}:exercicios", "javax.faces.partial.execute": f"{F}:exercicios",
            "javax.faces.partial.render": f"{F}:meses {F}:cargos {F}:lotacoes",
            "javax.faces.behavior.event": "change", "javax.faces.partial.event": "change"})
        t = html.unescape(r)
        meses = sorted({int(v) for v, _ in opcoes(t, "meses") if v.isdigit() and 1 <= int(v) <= 12}, reverse=True)
        return meses, opcoes(t, "cargos")

    def buscar(self, botao: str, ano: str, mes: int, cargo: str) -> tuple[dict[str, int], list[list[str]]]:
        campos = {f"{F}:exercicios_input": ano, f"{F}:meses_input": str(mes), f"{F}:cargos_input": cargo}
        r = self._ajax(campos, {"javax.faces.source": botao, "javax.faces.partial.execute": "@all",
                                "javax.faces.partial.render": f"{F}:servidores", botao: botao})
        erro = _erro_jsf(r)
        if erro:
            raise ConnectionError(f"Seticons {ano}-{mes:02d} cargo {cargo}: {erro}")
        col, linhas = colunas(html.unescape(r)), linhas_da_tabela(r)
        if total_paginas(r) > 1:
            linhas, primeiro = [], 0
            while True:
                p = self._ajax(campos, {
                    "javax.faces.source": TABELA, "javax.faces.partial.execute": TABELA,
                    "javax.faces.partial.render": TABELA, f"{TABELA}_pagination": "true",
                    f"{TABELA}_first": str(primeiro), f"{TABELA}_rows": str(POR_PAGINA),
                    f"{TABELA}_skipChildren": "true", f"{TABELA}_encodeFeature": "true"})
                novas = linhas_da_tabela(p)
                linhas += novas
                primeiro += POR_PAGINA
                if len(novas) < POR_PAGINA:
                    break
        return col, linhas


def coletar(orgao: dict, meses: int, s: Seticons | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    s = s or Seticons()  # uma sessão por órgão: o órgão fica guardado na sessão do portal
    codigo = s.codigo(orgao)
    pagina = s.abrir(codigo)
    b = re.search(rf'<button id="({re.escape(F)}:[^"]+)"[^>]*>(?:(?!</button>).)*?Aplicar Filtro', pagina, re.S)
    if not b:
        raise SemConsulta("página de servidores sem o botão de filtro")
    botao = b.group(1)
    anos = sorted({v for v, _ in opcoes(pagina, "exercicios") if re.fullmatch(r"\d{4}", v)}, reverse=True)
    try:
        cnpj = base64.b64decode(codigo).decode()
    except ValueError:
        cnpj = codigo
    resumo = {"consulta": cnpj, "meses_publicados": 0, "ultimo_mes": "", "cargos": ""}
    if not anos:
        raise SemConsulta("a página de servidores está vazia, sem nenhum ano (ela só mostra a folha feita no "
                          "sistema da e-TICons)")
    hoje = date.today().isoformat()
    fonte = SERVIDORES.format(codigo=codigo)
    out, vistos, cargos_vistos, cargos_portal = [], [], set(), set()
    for ano in anos:
        if len(vistos) >= meses:
            break
        meses_ano, cargos = s.ano(ano)
        alvo = {}  # código -> texto, só os de mandato (o mesmo código aparece com textos um pouco diferentes)
        for v, t in cargos:
            if mandato(limpar_cargo(t)):
                alvo.setdefault(v, limpar_cargo(t))
                cargos_portal.add(limpar_cargo(t))
        for mes in meses_ano:
            if len(vistos) >= meses:
                break
            vistos.append((int(ano), mes))
            for cod in alvo:
                col, linhas = s.buscar(botao, ano, mes, cod)
                if "nome" in col and "cargo" in col and "bruto" not in col:
                    # Ex.: Prefeitura de Aguiar (PB): só matrícula, nome, cargo e lotação; nem no detalhe do
                    # servidor nem na exportação há valor (a aba por cargo só dá o total do mês).
                    raise SemConsulta("a lista de servidores não mostra valores por pessoa (só nome, cargo e "
                                      "lotação; o portal dá só o total do mês)")
                if "nome" not in col or "cargo" not in col or "bruto" not in col:
                    raise ConnectionError(f"tabela sem as colunas esperadas: {col}")
                for cel in linhas:
                    cargo = limpar_cargo(cel[col["cargo"]])
                    m = mandato(cargo)
                    if not m:
                        continue
                    cargos_vistos.add(cargo)
                    out.append(Linha(
                        ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                        municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="seticons", mandato=m,
                        nome=cel[col["nome"]], cargo=cargo, competencia=f"{ano}-{mes:02d}",
                        bruto=_num(cel[col["bruto"]]),
                        liquido=_num(cel[col["liquido"]]) if "liquido" in col else None,
                        situacao=cel[col["vinculo"]] if "vinculo" in col else "", fonte=fonte, coletado_em=hoje))
    vistos.sort(reverse=True)
    resumo |= {"meses_publicados": len(vistos),
               "ultimo_mes": f"{vistos[0][0]}-{vistos[0][1]:02d}" if vistos else "",
               "cargos": "; ".join(sorted(cargos_vistos or cargos_portal))}
    return out, resumo
