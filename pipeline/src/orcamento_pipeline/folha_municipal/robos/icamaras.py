"""Robô da iCâmaras (icamaras.com.br): sites de Câmaras do RS (<cidade>.rs.leg.br).

A iCâmaras faz só o site da Câmara. O "Portal da Transparência" do site é um botão
`abrePopTelaInteira('<endereço>', 'Portal da Transparência')` que abre o portal de outra empresa, de onde vem a folha.
O robô lê esse endereço no site (página do link e página de entrada) e:

- CittaWeb (`<cidade>.cittaweb.com.br/citta`, Doutor Ricardo): passa a coleta ao robô `cittaweb`;
- portal da System Desenvolvimento de Software (`sistema.<cidade>.rs.gov.br:<porta>/sys<nº>/publico/index.xhtml`,
  Vale Verde, o portal do município com a Câmara como entidade): lido aqui. A página
  `publico/remuneracao.xhtml` é um formulário JSF/PrimeFaces sem captcha nem login: entidade (Prefeitura, Câmara,
  FAP), mês e ano de referência, tipo de processamento ("Folha de Pagamento" = folha mensal) e regime jurídico
  ("Agentes Políticos" = P). O botão Pesquisar é um POST parcial do PrimeFaces (`javax.faces.partial.ajax`, com o
  `javax.faces.ViewState` da página); a resposta traz a tabela: nome, função ("Vereador(a)"), lotação, regime,
  admissão, rescisão e "Total de Proventos" (o bruto; o líquido não aparece). A tabela pagina de 10 em 10 (outro
  POST parcial, `form1:tbl_pagination`). Os nomes dos campos (`form1:j_idt109_input`...) são lidos da página, pelo
  conteúdo das listas, porque mudam quando o sistema é atualizado.

As linhas saem com `empresa="icamaras"`.
"""

from __future__ import annotations

import html
import re
from datetime import date
from urllib.parse import urljoin, urlsplit

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer
from ._repasse import links, repassar, sistema

EMPRESAS = ("outra:icamaras.com.br",)
EMPRESA = "icamaras"
AJAX = {"Faces-Request": "partial/ajax", "X-Requested-With": "XMLHttpRequest"}


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


# --- 1. Para onde o site manda -------------------------------------------------------------------------------------

def destino(paginas: list[tuple[str, str]]) -> str | None:
    """O primeiro endereço de um portal conhecido nas páginas [(url, html)]: CittaWeb ou System."""
    for url, pagina in paginas:
        for u in links(pagina, url):
            if sistema(u) == "cittaweb" or re.search(r"/sys\d+/publico/", u):
                return u
    return None


# --- 2. Portal da System (JSF) -------------------------------------------------------------------------------------

def ler_formulario(pagina: str) -> tuple[str, dict, dict]:
    """(action, campos com o valor da página, {papel: nome do campo}) do formulário `form1` da remuneração."""
    i = pagina.find('id="form1"')
    if i < 0:
        raise SemConsulta("a página da remuneração não tem o formulário de pesquisa")
    f = pagina[i:pagina.find("</form>", i)]
    action = html.unescape(re.search(r'action="([^"]+)"', f).group(1))
    campos, papeis = {"form1": "form1"}, {}
    for m in re.finditer(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', f, re.S):
        nome, ops = m.group(1), re.findall(r'<option value="([^"]*)"[^>]*>([^<]*)', m.group(2))
        sel = re.search(r'<option value="([^"]*)"[^>]*selected', m.group(2))
        campos[nome] = sel.group(1) if sel else (ops[0][0] if ops else "")
        textos = " ".join(sem_acento(html.unescape(t)) for _, t in ops)
        if "CAMARA" in textos or "PREFEITURA" in textos:
            papeis.setdefault("entidade", nome)
        elif "JANEIRO" in textos:
            papeis.setdefault("mes", nome)
        elif re.search(r"\b20\d\d\b", textos) and all(v.isdigit() for v, _ in ops):
            papeis.setdefault("ano", nome)
        elif "FOLHA DE PAGAMENTO" in textos:
            papeis.setdefault("tipo", nome)
        elif "AGENTES POLITICOS" in textos:
            papeis.setdefault("vinculo", nome)
        papeis.setdefault("_ops_" + nome, ops)
    for m in re.finditer(r"<input[^>]*>", f):
        t = m.group(0)
        n = re.search(r'name="([^"]+)"', t)
        if n and ('type="hidden"' in t or 'type="text"' in t):
            v = re.search(r'value="([^"]*)"', t)
            campos[n.group(1)] = html.unescape(v.group(1)) if v else ""
    vs = re.search(r'name="javax.faces.ViewState"[^>]*value="([^"]+)"', pagina)
    if vs:
        campos["javax.faces.ViewState"] = html.unescape(vs.group(1))
    falta = {"entidade", "mes", "ano", "tipo", "vinculo"} - set(papeis)
    if falta:
        raise SemConsulta(f"o formulário da remuneração não tem os campos {sorted(falta)}")
    return action, campos, papeis


def opcao(papeis: dict, papel: str, quer) -> str | None:
    for v, t in papeis["_ops_" + papeis[papel]]:
        if quer(sem_acento(html.unescape(t)).strip(), v):
            return v
    return None


def ler_tabela(resposta: str) -> tuple[list[dict], int]:
    """As linhas da tabela (nome, cargo, bruto) e o total de registros ("Registros: 1 - 9 / 9"). As colunas são
    achadas pelo cabeçalho ("Nome do Servidor", "Função", "Lotação", "Regime Jurídico", "Total de Proventos"); a
    primeira coluna da tabela é a do botão de abrir a linha, vazia."""
    cab = [sem_acento(_texto(x)) for x in re.findall(r"<th[^>]*>(.*?)</th>", resposta, re.S)]

    def col(*nomes, padrao):
        return next((i for i, c in enumerate(cab) if any(n in c for n in nomes)), padrao)
    i_nome, i_cargo = col("NOME", padrao=0), col("FUNCAO", "CARGO", padrao=1)
    i_lot, i_reg = col("LOTACAO", padrao=2), col("REGIME", padrao=3)
    out = []
    for tr in re.findall(r'<tr[^>]*data-ri="\d+"[^>]*>(.*?)</tr>', resposta, re.S):
        tds = [_texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(tds) <= max(i_nome, i_cargo):
            continue
        valor = next((x for x in tds if x.startswith("R$")), None)
        out.append({"nome": tds[i_nome], "cargo": tds[i_cargo], "lotacao": tds[i_lot] if len(tds) > i_lot else "",
                    "situacao": tds[i_reg] if len(tds) > i_reg else "", "bruto": valor, "liquido": None})
    m = re.search(r"Registros:\s*\d+\s*-\s*\d+\s*/\s*(\d+)", _texto(resposta))
    return out, int(m.group(1)) if m else len(out)


class System:
    def __init__(self, url: str, s: Sessao | None = None):
        p = urlsplit(url)
        m = re.search(r"(/sys\d+/publico/)", p.path)
        if not m:
            raise SemConsulta(f"endereço fora do portal da System: {url}")
        self.pagina = f"{p.scheme}://{p.netloc}{m.group(1)}remuneracao.xhtml"
        self.s = s or Sessao(tempo=60)
        self.action, self.campos, self.papeis = "", {}, {}

    def abrir(self, orgao: str) -> str:
        self.action, self.campos, self.papeis = ler_formulario(self.s.texto(self.pagina))
        quer = "CAMARA" if orgao == "camara" else "PREFEITURA"
        ent = opcao(self.papeis, "entidade", lambda t, v: quer in t)
        if ent is None:
            raise SemConsulta(f"o portal da System não tem a {orgao} entre as entidades")
        self.campos[self.papeis["entidade"]] = ent
        self.campos[self.papeis["tipo"]] = opcao(self.papeis, "tipo", lambda t, v: t == "FOLHA DE PAGAMENTO")
        self.campos[self.papeis["vinculo"]] = opcao(self.papeis, "vinculo", lambda t, v: "AGENTES POLITICOS" in t)
        return dict(self.papeis["_ops_" + self.papeis["entidade"]])[ent]

    def anos(self) -> set[int]:
        return {int(v) for v, _ in self.papeis["_ops_" + self.papeis["ano"]] if v.isdigit()}

    def _post(self, extra: dict) -> str:
        st, _, corpo = self.s.pedir(urljoin(self.pagina, self.action), {**self.campos, **extra}, cabecalhos=AJAX)
        if st >= 400:
            raise ConnectionError(f"{self.pagina}: {st}")
        return corpo.decode("utf-8", "replace")

    def mes(self, ano: int, mes: int) -> list[dict]:
        self.campos[self.papeis["mes"]] = str(mes)
        self.campos[self.papeis["ano"]] = str(ano)
        botao = "form1:btnPesquisar:btnPesquisar"
        r = self._post({"javax.faces.partial.ajax": "true", "javax.faces.source": botao,
                        "javax.faces.partial.execute": f"{botao} form1:parametros",
                        "javax.faces.partial.render": "form1:parametros form1:tabela1 form1:mensagem", botao: botao})
        linhas, total = ler_tabela(r)
        while len(linhas) < total:
            r = self._post({"javax.faces.partial.ajax": "true", "javax.faces.source": "form1:tbl",
                            "javax.faces.partial.execute": "form1:tbl", "javax.faces.partial.render": "form1:tbl",
                            "form1:tbl": "form1:tbl", "form1:tbl_pagination": "true",
                            "form1:tbl_first": str(len(linhas)), "form1:tbl_rows": "10",
                            "form1:tbl_encodeFeature": "true"})
            mais, _ = ler_tabela(r)
            if not mais:
                break
            linhas += mais
        return linhas


def coletar_system(orgao: dict, meses: int, url: str, sy: System | None = None, hoje: date | None = None) -> tuple:
    sy = sy or System(url)
    entidade = sy.abrir(orgao["orgao"])
    anos = sy.anos()

    def buscar(ano: int, mes: int):
        return sy.mes(ano, mes) if ano in anos else []

    linhas, resumo = percorrer(orgao, EMPRESA, sy.pagina, meses, buscar, hoje=hoje)
    return linhas, {**resumo, "consulta": f"portal da System ({entidade}, agentes políticos): {resumo['consulta']}"}


# --- 3. O robô ----------------------------------------------------------------------------------------------------

def coletar(orgao: dict, meses: int, s: Sessao | None = None, robos: dict | None = None) -> tuple:
    s = s or Sessao(tempo=60)
    paginas = []
    for u in dict.fromkeys(x for x in (orgao.get("link"), orgao.get("site")) if x):
        u = u if "://" in u else "https://" + u
        for alvo in (u, f"https://{urlsplit(u).netloc}/"):
            if alvo in {p for p, _ in paginas}:
                continue
            try:
                paginas.append((alvo, s.texto(alvo)))
            except ConnectionError:
                continue
    url = destino(paginas)
    if not url:
        raise SemConsulta("o site da Câmara não leva a um portal da transparência conhecido")
    if sistema(url) == "cittaweb":
        return repassar(orgao, meses, url, EMPRESA, robos)
    return coletar_system(orgao, meses, url)
