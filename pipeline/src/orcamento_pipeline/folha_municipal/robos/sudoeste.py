"""Robô da Sudoeste Informática (portaldatransparencia.sudoesteinformatica.com.br): prefeituras e Câmaras da Bahia.

O portal é feito no Webrun (Softwell Maker), sistema "PTP". Cada órgão abre o mesmo formulário com dois parâmetros:
`dataConnection` (o banco do município, ex. `PM_Guanambi`) e `numerotc` (o número do órgão no TCM-BA; a Câmara usa o
mesmo banco da prefeitura com outro número). A consulta "Remuneração dos Funcionários" é o formulário 464568161:

1. `form.jsp` e `openform.do` abrem o formulário e a sessão (cookie). O `openform.do` traz o nome da regra de consulta,
   os componentes que ela lê (Ano, Mês, Órgão, filtros) e o código da grade.
2. `executeRule.do` com a regra "Portal Remuneração Servidores - Ao Entrar" e o `numerotc` diz à sessão qual é o
   órgão (é o que o formulário faz ao carregar; sem ela a consulta falha).
3. `executeRule.do` com a regra de consulta, Ano e Mês preenchidos e o resto vazio: o servidor monta a folha do mês e
   responde com o total de linhas (`setTotalRows(N)`).
4. `navigate.do?componentID=<grade>&param=first` devolve a grade inteira (uma página de 99999999 linhas) como objetos
   JavaScript: matrícula, nome, cargo, vínculo, unidade, proventos, descontos, líquido, ano e mês. Não há CPF.

O filtro de cargo da tela depende de outro combo e vem vazio por fora; por isso a folha do mês vem toda e só os
cargos de mandato (comum.mandato) são guardados. Só nome, cargo, vínculo, proventos (bruto) e líquido são lidos.

Alguns links do PNTP são só a página inicial do portal ou do site da prefeitura: aí o `dataConnection` e o
`numerotc` vêm dos links da página do site para o portal. Botuporã aponta para outro sistema da Sudoeste (FPG,
`fpg-pmbotupora...`), que recusa acesso de fora ("O formulário não pode ser acessado externamente").

Em alguns órgãos o portal PTP da Sudoeste não tem a base de pessoal: a regra de consulta falha no servidor
(`ebfOpenWFREConnection`) e o menu "Recursos Humanos > Remuneração Servidor" leva a outro portal (em 12/2026: Anguera
na Realiza Informática, Mansidão na Fator Sistemas, Teixeira de Freitas na KBF). Esses viram `sem-consulta`.
"""

from __future__ import annotations

import html
import http.cookiejar
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Http, Linha, SemConsulta, mandato

EMPRESAS = ("outra:sudoesteinformatica.com.br",)
BASE = "https://portaldatransparencia.sudoesteinformatica.com.br/webrun5/"
FORM = "464568161"   # Remuneração dos Funcionários
REGRA_ENTRAR = "Portal Remuneração Servidores - Ao Entrar"
MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro"]

_CONEXAO = re.compile(r"dataConnection=([A-Za-z0-9_]+)", re.I)
_NUMEROTC = re.compile(r"numerotc=(\d+)", re.I)
_LINK_PTP = re.compile(r"https?://[a-z0-9.-]*sudoesteinformatica\.com\.br/webrun5?/form\.jsp\?[^\"'\s<>]*", re.I)


class Sessao(Http):
    """O `comum.Http` (pausa e novas tentativas) com cookie de sessão, corpo de formulário e texto em ISO-8859-1."""

    def __init__(self, pausa: float = 0.5, tentativas: int = 3, tempo: int = 120):
        super().__init__(pausa, tentativas, tempo)
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def pedir(self, url: str, form: list[tuple[str, str]] | None = None) -> tuple[int, str]:
        h = {"User-Agent": UA, "Accept": "text/html,application/javascript,*/*;q=0.9"}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form, encoding="latin1").encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.read().decode("latin1")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read().decode("latin1", "replace")
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


def conexao_do_link(texto: str) -> tuple[str, str] | None:
    """(dataConnection, numerotc) do primeiro link do PTP da Sudoeste com os dois parâmetros, se houver."""
    for link in [texto] + _LINK_PTP.findall(html.unescape(texto or "")):
        if "sys=FPG" in link:
            continue
        c, n = _CONEXAO.search(link), _NUMEROTC.search(link)
        if c and n:
            return c.group(1), n.group(1)
    return None


def _link(s: str) -> str:
    s = (s or "").strip()
    return "https://" + s.split("://")[-1] if s and not s.lower().startswith("http") else s


def achar_conexao(s: Sessao, orgao: dict) -> tuple[str, str]:
    link = _link(orgao.get("link"))
    if c := conexao_do_link(link):
        return c
    for url in dict.fromkeys(u for u in (link, _link(orgao.get("site"))) if u.startswith("http")):
        try:
            st, pagina = s.pedir(url)
        except ConnectionError:
            continue
        if st < 400 and (c := conexao_do_link(pagina)):
            return c
    if "sys=FPG" in link:
        raise SemConsulta("o link é do sistema FPG da Sudoeste, que recusa acesso de fora ('O formulário não pode "
                          "ser acessado externamente'), e o site não tem link para o portal PTP")
    raise SemConsulta(f"nenhum link para o portal PTP da Sudoeste (dataConnection e numerotc) em {link}")


def formulario(pagina: str) -> dict:
    """Do `openform.do`: a regra de consulta, os componentes que ela lê, os de Ano e Mês e o código da grade."""
    ano = re.search(r"d\.c_(\d+) = new HTMLLookup\('PTP', \d+, \d+, [\d, ]+'Ano'", pagina)
    mes = re.search(r"d\.c_(\d+) = new HTMLLookup\('PTP', \d+, \d+, [\d, ]+'M.s'", pagina)
    grade = re.search(r"new HTMLGrid\('PTP', \d+, (\d+),", pagina)
    if not (ano and mes and grade):
        raise SemConsulta("o formulário de remuneração não tem os campos de Ano e Mês e a grade")
    regra = re.search(rf"d\.c_{mes.group(1)}\.onchange = +function\(\) \{{ return executeRule\('PTP', \d+, "
                      r"'([^']+)', \[([^\]]*)\], \[([^\]]*)\]", pagina)
    if not regra:
        raise SemConsulta("o campo Mês do formulário de remuneração não chama a regra de consulta")
    lista = lambda s: [x.strip() for x in s.split(",") if x.strip()]   # noqa: E731
    return {"ano": ano.group(1), "mes": mes.group(1), "grade": grade.group(1), "regra": regra.group(1),
            "params": lista(regra.group(2)), "campos": lista(regra.group(3))}


def corpo_consulta(f: dict, ano: int, mes: int) -> list[tuple[str, str]]:
    """O que o `executeRule(...)` do campo Mês manda: P_i são os parâmetros, F_i_<código> os campos do formulário."""
    valores = {f["ano"]: str(ano), f["mes"]: str(mes)}
    corpo = [("iframeId", "RULE1"), ("sys", "PTP"), ("formID", FORM), ("action", "executeRule"),
             ("ruleName", f["regra"])]
    corpo += [(f"P_{i}", valores.get(p, "")) for i, p in enumerate(f["params"])]
    corpo += [(f"F_{i}_{c}", valores.get(c, "")) for i, c in enumerate(f["campos"])]
    return corpo


def corpo_entrar(numerotc: str) -> list[tuple[str, str]]:
    corpo = [("action", "executeRule"), ("pType", "2"), ("ruleName", REGRA_ENTRAR), ("sys", "PTP"),
             ("formID", FORM), ("parentRID", "")]
    return corpo + [(f"P_{i}", "") for i in range(11)] + [("P_11", numerotc), ("P_12", "")]


def total_de_linhas(resposta: str) -> int | None:
    m = re.search(r"setTotalRows\((\d+)\)", resposta)
    return int(m.group(1)) if m else None


def _js(s: str) -> str:
    return re.sub(r"\\(.)", r"\1", s)


def grade(texto: str) -> list[dict]:
    """As linhas da grade do `navigate.do`, com o título da coluna como chave."""
    cols = re.search(r"cols_\d+ = (\[.*?\]);", texto, re.S)
    if not cols:
        return []
    titulo = {m.group(1): _js(m.group(2))
              for m in re.finditer(r"'name':'(field\d+)','title':'((?:[^'\\]|\\.)*)'", cols.group(1))}
    linhas = []
    for m in re.finditer(r"^\{(.*),row:\d+\},?\s*$", texto, re.M):
        linhas.append({titulo.get(k, k): _js(v).strip()
                       for k, v in re.findall(r"'(field\d+)':'((?:[^'\\]|\\.)*)'", m.group(1))})
    return linhas


def _num(v) -> float | None:
    s = str(v or "").replace("R$", "").strip()
    if not s:
        return None
    try:
        return float(s.replace(".", "").replace(",", ".")) if "," in s else float(s)
    except ValueError:
        return None


def _antes(ano: int, mes: int, n: int) -> tuple[int, int]:
    i = ano * 12 + (mes - 1) - n
    return i // 12, i % 12 + 1


class Portal:
    def __init__(self, sessao: Sessao | None = None):
        self.s = sessao or Sessao()
        self.f: dict | None = None

    def abrir(self, conexao: str, numerotc: str) -> str:
        q = urllib.parse.urlencode({"sys": "PTP", "action": "openform", "formID": FORM, "dataConnection": conexao,
                                    "numerotc": numerotc})
        st, _ = self.s.pedir(f"{BASE}form.jsp?{q}")
        if st >= 400:
            raise ConnectionError(f"Sudoeste form.jsp: {st}")
        st, pagina = self.s.pedir(f"{BASE}openform.do?{q}")
        if st >= 400 or "HTMLGrid" not in pagina:
            raise SemConsulta(f"o formulário de remuneração não abre para {conexao} (numerotc={numerotc})")
        self.f = formulario(pagina)
        self.s.pedir(f"{BASE}executeRule.do", corpo_entrar(numerotc))
        return f"{BASE}form.jsp?{q}"

    def folha(self, ano: int, mes: int) -> list[dict]:
        st, resp = self.s.pedir(f"{BASE}executeRule.do", corpo_consulta(self.f, ano, mes))
        if "ebfOpenWFREConnection" in resp:
            # o servidor não acha a base de pessoal do órgão; no menu, "Remuneração Servidor" leva a outro portal
            raise SemConsulta("o portal da Sudoeste não tem a folha deste órgão (a regra de consulta não acha a base "
                              "de pessoal; o menu Recursos Humanos > Remuneração Servidor aponta para outro portal)")
        if st >= 400:
            raise ConnectionError(f"Sudoeste consulta {mes:02d}/{ano}: {st}")
        n = total_de_linhas(resp)
        if not n:
            if n is None and "interactionError" in resp:
                raise ConnectionError(f"Sudoeste consulta {mes:02d}/{ano}: a regra falhou no servidor")
            return []
        st, texto = self.s.pedir(f"{BASE}navigate.do?sys=PTP&formID={FORM}&componentID={self.f['grade']}"
                                 "&action=navigate&param=first&inner=true&gt=0")
        if st >= 400:
            raise ConnectionError(f"Sudoeste grade {mes:02d}/{ano}: {st}")
        # a grade fica na sessão: só valem as linhas do mês pedido
        return [r for r in grade(texto) if r.get("Ano", str(ano)) == str(ano)
                and r.get("Mês", MESES[mes - 1]) == MESES[mes - 1]]


def coletar(orgao: dict, meses: int, p: Portal | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    p = p or Portal()
    conexao, numerotc = achar_conexao(p.s, orgao)
    fonte = p.abrir(conexao, numerotc)
    resumo = {"consulta": f"{conexao} numerotc={numerotc}", "ultimo_mes": "", "meses_publicados": 0, "cargos": ""}

    # o último mês com folha: de hoje para trás
    hoje = date.today()
    por_mes, ultimo = {}, None
    for n in range(15):
        a, m = _antes(hoje.year, hoje.month, n)
        linhas = p.folha(a, m)
        if linhas:
            ultimo, por_mes[(a, m)] = (a, m), linhas
            break
    if not ultimo:
        raise SemConsulta("a consulta de remuneração abre, mas não tem folha publicada em nenhum dos últimos 15 meses")
    for n in range(1, meses):
        a, m = _antes(*ultimo, n)
        por_mes[(a, m)] = p.folha(a, m)

    publicados = sorted((k for k, v in por_mes.items() if v), reverse=True)
    resumo["ultimo_mes"] = f"{ultimo[0]}-{ultimo[1]:02d}"
    resumo["meses_publicados"] = len(publicados)
    coletado = date.today().isoformat()
    out, cargos = [], set()
    for ano, mes in publicados:
        for r in por_mes[(ano, mes)]:
            cargo = r.get("Descrição do Cargo", "")
            mand = mandato(cargo)
            if not mand:
                continue
            cargos.add(cargo)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="sudoeste", mandato=mand,
                nome=r.get("Nome", ""), cargo=cargo, competencia=f"{ano}-{mes:02d}",
                bruto=_num(r.get("Total de Proventos")), liquido=_num(r.get("Líquido")),
                situacao=r.get("Vínculo", ""), fonte=fonte, coletado_em=coletado))
    resumo["cargos"] = "; ".join(sorted(cargos))
    return out, resumo
