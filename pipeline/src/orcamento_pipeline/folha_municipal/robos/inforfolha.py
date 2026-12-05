"""Robô da Inforfolha (www.inforfolha.com.br/inforfolha/contracheque/remuneracao.xhtml?token=...): prefeituras e
Câmaras do Maranhão, também as que publicam pelo domínio icontroler.com.br.

O portal é JSF/PrimeFaces, sem captcha e sem login. Cada órgão tem um token (o do link do PNTP); os links
`servidornominal.xhtml?token=` do mesmo órgão abrem a mesma folha em `remuneracao.xhtml?token=`, que tem os filtros.

Como a página faz:
1. GET da página: cookie de sessão, ViewState, o nome do órgão e a lista de períodos ("NOVEMBRO - 2026",
   "13º SALÁRIO - 2020"...).
2. O filtro "Cargo" é um autocompletar: o POST ajax com `<...>cargoIdAutoComplete_query` = "PREFEIT" devolve os
   cargos do órgão que contêm o trecho, cada um com um código.
3. O botão "Buscar Servidor no Filtro" com o código do cargo (`cargoIdAutoComplete_hinput`) e o período vazio traz a
   tabela `dataTableFuncionarioLotacaoLancamento` com aquele cargo em todos os meses, do mais novo para o mais velho:
   Matrícula, CPF (mascarado; o robô descarta), Nome, Cargo, Função, Vínculo, Folha, Ano, Período, Valor Bruto,
   Desconto, Líquido. As páginas seguintes vêm pela paginação da tabela (`_first`, `_rows`).
   (A escolha do cargo na lista, o "itemSelect", dá erro no servidor; o botão aceita o código sem ela.)

Só os cargos de mandato (prefeito, vice, vereador) são pedidos. Cada mês pode ter mais de uma folha (a mensal,
"FÉRIAS", "13° SALÁRIO ..."): o robô guarda uma linha por folha, com o nome da folha em `situacao`, e deixa de fora
as folhas do 13º salário, para que o mês mostre a remuneração mensal.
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

from ..comum import BUSCA_CARGOS, UA, Http, Linha, SemConsulta, mandato, sem_acento

# O mesmo sistema também aparece no domínio icontroler.com.br (mesmo caminho /inforfolha/...); o token desses órgãos
# abre a mesma folha em www.inforfolha.com.br, que é onde o robô sempre vai.
EMPRESAS = ("outra:inforfolha.com.br", "outra:icontroler.com.br")
PAGINA = "https://www.inforfolha.com.br/inforfolha/contracheque/remuneracao.xhtml?token={token}"
FORM = "formrRemuneraoCaoadastro"
TABELA = "dataTableFuncionarioLotacaoLancamento"
POR_PAGINA = 100
MAX_PAGINAS = 40
MESES = {"JANEIRO": 1, "FEVEREIRO": 2, "MARCO": 3, "ABRIL": 4, "MAIO": 5, "JUNHO": 6, "JULHO": 7, "AGOSTO": 8,
         "SETEMBRO": 9, "OUTUBRO": 10, "NOVEMBRO": 11, "DEZEMBRO": 12}
_NOME_MES = re.compile(r"\b(" + "|".join(MESES) + r")\b")
AJAX = {"Faces-Request": "partial/ajax", "X-Requested-With": "XMLHttpRequest", "Accept": "application/xml, */*"}
# Todos os órgãos estão no mesmo servidor: uma chamada por vez, mesmo com a coleta em paralelo.
_TRAVA = threading.Lock()
_ULTIMA = [0.0]   # a hora da última chamada ao servidor (a pausa vale para todos os órgãos juntos)


class Cliente(Http):
    """O comum.Http, mas com cookie de sessão e corpo de formulário (JSF não fala JSON) e uma chamada por vez."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.abridor = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def chamar(self, url: str, corpo=None, cabecalhos: dict | None = None) -> tuple[int, bytes]:
        h = {"User-Agent": UA, "Accept": "text/html"} | (cabecalhos or {})
        dados = None
        if corpo is not None:
            dados = urllib.parse.urlencode(corpo).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
        erro = None
        for i in range(self.tentativas):
            with _TRAVA:
                espera = self.pausa - (time.monotonic() - _ULTIMA[0])
                if espera > 0:
                    time.sleep(espera)
                try:
                    with self.abridor.open(urllib.request.Request(url, data=dados, headers=h),
                                           timeout=self.tempo) as r:
                        return r.status, r.read()
                except urllib.error.HTTPError as e:
                    if e.code < 500 or i == self.tentativas - 1:
                        return e.code, e.read()
                    erro = e
                except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                    erro = e
                finally:
                    _ULTIMA[0] = time.monotonic()
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


# --- ler o HTML ---

def _texto(s: str) -> str:
    s = re.sub(r"<script.*?</script>", " ", s, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _num(v: str) -> float | None:
    s = (v or "").replace("R$", "").strip()
    if not s:
        return None
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


_LINK_NO_SITE = re.compile(r"/inforfolha/contracheque/[a-z]+\.xhtml\?token=([0-9a-fA-F-]{20,})")


def link_do_site(orgao: dict, http: Http | None = None) -> str:
    """O link com token tirado do site do órgão, quando o link do PNTP vem sem ele (ex.: Sucupira do Riachão)."""
    site = (orgao.get("site") or "").strip().rstrip("/")
    if not site:
        raise SemConsulta(f"link sem o token do órgão e sem site para procurar: {orgao.get('link')}")
    http = http or Http(pausa=0.5, tempo=20, tentativas=2)
    for caminho in ("/transparencia", ""):
        try:
            st, corpo = http.chamar(site + caminho, cabecalhos={"Accept": "text/html"})
        except ConnectionError:
            continue
        achados = set(_LINK_NO_SITE.findall(corpo.decode("utf-8", "replace"))) if st == 200 else set()
        if len(achados) == 1:
            return PAGINA.format(token=achados.pop())
    raise SemConsulta(f"link sem o token do órgão, e o site não mostra um só link da folha: {orgao.get('link')}")


def token(link: str) -> str:
    m = re.search(r"[?&]token=([0-9a-fA-F-]{20,})", link or "")
    if not m:
        raise SemConsulta(f"link sem o token do órgão: {link}")
    return m.group(1)


def mes_do_periodo(texto: str, ano: str = "") -> tuple[int, int] | None:
    """O mês de um período. Os portais escrevem de vários jeitos: "NOVEMBRO - 2026", "Outubro 2026 - 2026",
    "Janeiro-2023 - 2023", ou só "NOVEMBRO" com o ano em outra coluna (`ano`). O 13º ("13º SALÁRIO - 2020") não é mês."""
    s = sem_acento(texto)
    m = _NOME_MES.search(s)
    if not m or eh_13(s):
        return None
    anos = [a for a in (ano.strip(), *reversed(re.findall(r"\b(\d{4})\b", s))) if re.fullmatch(r"\d{4}", a)]
    return (int(anos[0]), MESES[m.group(1)]) if anos else None


def periodos(pagina: str) -> list[tuple[int, int]]:
    """Os meses da lista de períodos, do mais novo para o mais velho (sem os períodos do 13º)."""
    sel = re.search(rf'<select id="{FORM}:periodo_input".*?</select>', pagina, re.S)
    if not sel:
        return []
    meses = {m for m in (mes_do_periodo(_texto(t)) for t in
                         re.findall(r'<option value="[^"]+"[^>]*>(.*?)</option>', sel.group(0), re.S)) if m}
    return sorted(meses, reverse=True)


def eh_13(folha: str) -> bool:
    # "13º" sem acento vira "13O": não dá para usar \b13\b
    return bool(re.search(r"(?<!\d)13(?!\d)|DECIMO", sem_acento(folha)))


def atualizacoes(resposta: str) -> dict[str, str]:
    """{id: conteúdo} dos <update> de uma resposta parcial do JSF; erro do servidor vira ConnectionError."""
    if "<partial-response" not in resposta:
        raise ConnectionError(f"resposta não é ajax do JSF: {resposta[:120]!r}")
    erro = re.search(r"<error-message><!\[CDATA\[(.*?)\]\]>", resposta, re.S)
    if erro or "<redirect" in resposta:
        raise ConnectionError(f"JSF recusou: {erro.group(1) if erro else 'redirect'}"[:200])
    return {m.group(1): re.sub(r"<!\[CDATA\[|\]\]>", "", m.group(2))
            for m in re.finditer(r'<update id="([^"]+)">(.*?)</update>', resposta, re.S)}


def linhas_da_tabela(trecho: str, colunas: list[str]) -> list[dict]:
    """As linhas da tabela, pelo nome das colunas. A coluna do CPF nunca é guardada."""
    out = []
    for tr in re.finditer(r'<tr[^>]*data-ri="\d+"[^>]*>(.*?)</tr>', trecho, re.S):
        celulas = [_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr.group(1), re.S)]
        out.append({k: v for k, v in zip(colunas, celulas) if sem_acento(k) != "CPF"})
    return out


class Portal:
    """Uma visita à página de um órgão: sessão, ViewState, períodos e os nomes do formulário."""

    def __init__(self, link: str, http: Http | None = None):
        self.http = http or Cliente(pausa=0.5, tempo=90)
        self.url = PAGINA.format(token=token(link))
        st, corpo = self.http.chamar(self.url)
        texto = corpo.decode("utf-8", "replace")
        if st in (404, 410):
            raise SemConsulta(f"página da folha não existe ({st})")
        if st >= 400:
            raise ConnectionError(f"{self.url}: {st}")
        acao = re.search(rf'<form id="{FORM}"[^>]*action="([^"]+)"', texto)
        if not acao:
            raise SemConsulta("página sem o formulário da folha (token inválido?)")
        p = urllib.parse.urlsplit(self.url)
        self.acao = f"{p.scheme}://{p.netloc}" + html.unescape(acao.group(1))
        vs = re.search(r'javax\.faces\.ViewState:\d+" value="([^"]+)"', texto) or \
            re.search(r'name="javax\.faces\.ViewState"[^>]*value="([^"]+)"', texto)
        if not vs:
            raise SemConsulta("página sem ViewState (não é o portal JSF esperado)")
        self.viewstate = vs.group(1)
        org = re.search(r"Órgão:.*?<label[^>]*>(.*?)</label>", texto, re.S)
        self.orgao = _texto(org.group(1)) if org else ""
        self.periodos = periodos(texto)
        cargo = re.search(r'id="([^"]+:)cargoIdAutoComplete_input"', texto)
        tab = re.search(rf'id="([^"]+:){TABELA}"', texto)
        if not cargo or not tab:
            raise SemConsulta("página sem o filtro por cargo")
        self.cargo = cargo.group(1) + "cargoIdAutoComplete"
        self.tabela = tab.group(1) + TABELA
        self.botao = self._botao(texto)
        self.colunas = self._colunas(texto)

    def _botao(self, texto: str) -> str:
        for m in re.finditer(r'<button id="([^"]+)"[^>]*onclick="([^"]*)"[^>]*>(.*?)</button>', texto, re.S):
            if f'u:"{self.tabela}"' in html.unescape(m.group(2)) and "BUSCAR" in sem_acento(_texto(m.group(3))):
                return m.group(1)
        raise SemConsulta("página sem o botão de busca")

    def _colunas(self, texto: str) -> list[str]:
        i = texto.find(f'id="{self.tabela}"')
        cab = texto[i:texto.find("</thead>", i)]
        colunas = [html.unescape(c) for c in re.findall(r'role="columnheader" aria-label="([^"]*)"', cab)]
        if not {"Nome", "Cargo", "Valor Bruto", "Ano", "Período"} <= set(colunas):
            raise SemConsulta(f"tabela sem as colunas esperadas: {colunas}")
        return colunas

    def ajax(self, campos: dict) -> dict[str, str]:
        st, corpo = self.http.chamar(self.acao, {FORM: FORM, "javax.faces.partial.ajax": "true"} | campos
                                     | {f"{FORM}:periodo_input": "", "javax.faces.ViewState": self.viewstate}, AJAX)
        if st >= 400:
            raise ConnectionError(f"{self.acao}: {st}")
        ups = atualizacoes(corpo.decode("utf-8", "replace"))
        for k, v in ups.items():
            if "javax.faces.ViewState" in k and v.strip():
                self.viewstate = v.strip()
        return ups

    def cargos(self, termo: str) -> list[tuple[str, str]]:
        """[(código, nome)] dos cargos do órgão que contêm o termo."""
        a = self.cargo
        ups = self.ajax({"javax.faces.source": a, "javax.faces.partial.execute": a, "javax.faces.partial.render": a,
                         f"{a}_query": termo, f"{a}_input": termo})
        return [(html.unescape(v), _texto(t))
                for v, t in re.findall(r'data-item-value="([^"]*)" data-item-label="([^"]*)"', ups.get(a, ""))]

    def buscar(self, codigo: str, nome: str, ate: tuple[int, int]) -> list[dict]:
        """As linhas do cargo em todos os meses, do mais novo para o mais velho, até passar do mês `ate`."""
        a, t, b = self.cargo, self.tabela, self.botao
        filtro = {f"{a}_input": nome, f"{a}_hinput": codigo}
        ups = self.ajax({"javax.faces.source": b, "javax.faces.partial.execute": "@all",
                         "javax.faces.partial.render": t, b: b} | filtro)
        m = re.search(r"rowCount:(\d+)", ups.get(t, ""))
        total = int(m.group(1)) if m else 0
        out: list[dict] = []
        for _ in range(MAX_PAGINAS):
            if len(out) >= total:
                break
            ups = self.ajax({"javax.faces.source": t, "javax.faces.partial.execute": t,
                             "javax.faces.partial.render": t, t: t, f"{t}_pagination": "true",
                             f"{t}_first": str(len(out)), f"{t}_rows": str(POR_PAGINA),
                             f"{t}_skipChildren": "true", f"{t}_encodeFeature": "true"} | filtro)
            pagina = linhas_da_tabela(ups.get(t, ""), self.colunas)
            if not pagina:
                break
            out += pagina
            meses = [m for m in map(_mes_da_linha, pagina) if m]
            if meses and max(meses) < ate:
                break  # a página inteira já é mais velha que o último mês pedido
        return out


def _mes_da_linha(r: dict) -> tuple[int, int] | None:
    return mes_do_periodo(r.get("Período") or "", r.get("Ano") or "")


def coletar(orgao: dict, meses: int, p: Portal | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    if not p:
        link = orgao["link"] if re.search(r"[?&]token=", orgao.get("link") or "") else link_do_site(orgao)
        p = Portal(link)
    if not p.periodos:
        raise SemConsulta("a página não tem nenhum mês de folha publicado")
    janela = set(p.periodos[:meses])
    cargos: dict[str, str] = {}
    for termo in BUSCA_CARGOS:
        for codigo, nome in p.cargos(termo):
            # "AGENTE POLITICO" e "CARGO ELETIVO" são genéricos: o mandato vem da função de cada linha.
            if mandato(nome) or re.match(r"\s*(AGENTE\s+POLITIC|(CARGO\s+)?ELETIV)", sem_acento(nome)):
                cargos[codigo] = nome
    resumo = {"consulta": p.url, "meses_publicados": len(p.periodos), "ultimo_mes": "",
              "cargos": "; ".join(sorted(set(cargos.values())))}
    hoje = date.today().isoformat()
    out, vistos = [], set()
    for codigo, nome_cargo in sorted(cargos.items(), key=lambda c: c[1]):
        for r in p.buscar(codigo, nome_cargo, min(janela)):
            mes = _mes_da_linha(r)
            folha = r.get("Folha") or ""
            if mes not in janela or eh_13(folha):
                continue
            cargo, funcao = (r.get("Cargo") or "").strip(), (r.get("Função") or "").strip()
            m = mandato(cargo) or mandato(funcao)
            if not m:
                continue
            chave = (r.get("Matrícula"), r.get("Nome"), cargo, mes, folha, r.get("Valor Bruto"))
            if chave in vistos:  # o mesmo cargo pode ter dois códigos no órgão
                continue
            vistos.add(chave)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="inforfolha", mandato=m,
                nome=(r.get("Nome") or "").strip(), cargo=cargo if mandato(cargo) else f"{cargo} ({funcao})",
                competencia=f"{mes[0]}-{mes[1]:02d}", bruto=_num(r.get("Valor Bruto") or ""),
                liquido=_num(r.get("Líquido") or ""), situacao=folha.strip(), fonte=p.url, coletado_em=hoje))
    if out:
        resumo["ultimo_mes"] = max(x.competencia for x in out)
    else:
        resumo["ultimo_mes"] = f"{p.periodos[0][0]}-{p.periodos[0][1]:02d}"
    return out, resumo
