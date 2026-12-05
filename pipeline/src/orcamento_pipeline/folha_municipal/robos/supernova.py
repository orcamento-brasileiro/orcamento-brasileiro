"""Robô do "Contas Públicas" da Supernova (<cidade>.supernova.com.br:<porta>/contaspublicas): 4 órgãos do RJ e 1 de MG.

Cada órgão tem o seu servidor (porta 8090, 8443, 18291...), todos com o mesmo sistema JSF/PrimeFaces. O link do PNTP
às vezes aponta para `pages/relacao_funcionarios.xhtml` (que hoje abre o menu inicial) ou para `relacao_cargos.xhtml`;
a tela de folha de todos é `/contaspublicas/relacao_funcionarios.xhtml?exercicio=AAAA`.

Como a página faz, sem captcha nem login:
1. `GET relacao_funcionarios.xhtml?exercicio=AAAA` abre a sessão (cookie) no ano pedido e traz o formulário
   `formCenter`: mês (01 a 12, e 13), regime, função, cargo, secretaria, nome e o botão de busca.
2. A busca é um pedido AJAX do PrimeFaces que redesenha a tabela `tabelaFuncionarios` (matrícula, nome, CPF
   mascarado, regime, secretaria, cargo, função, bruto, líquido, contratual). Ela mostra 10 por página; o pedido de
   paginação com `rows=100` traz todas.
3. Os filtros de cargo e de função deixam pedir só os de mandato: o robô busca, mês a mês, cada opção de cargo ou de
   função cujo nome é de mandato (comum.mandato). Em Iguaba o vice só aparece na função; por isso as duas.

O mês 13 (13º salário) fica de fora. A coluna de CPF (mascarado) não é lida.
"""

from __future__ import annotations

import html
import re
import urllib.parse
from datetime import date

from ..comum import Linha, SemConsulta, mandato
from .tcidadao import Sessao

EMPRESAS = ("outra:supernova.com.br",)
PAGINA = "/contaspublicas/relacao_funcionarios.xhtml"
TABELA = "tabelaFuncionarios"
MESES_VAZIOS = 15   # meses seguidos sem eleitos antes de desistir de achar o último publicado


# --- ler o HTML ---

def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _num(s: str) -> float | None:
    s = (s or "").replace("R$", "").replace("\xa0", "").strip()
    if not re.fullmatch(r"-?[\d.]+(,\d+)?", s):
        return None
    return float(s.replace(".", "").replace(",", "."))


def endereco(link: str) -> str:
    """A tela de folha do órgão (sem o ano), a partir do link do PNTP."""
    u = urllib.parse.urlsplit((link or "").strip())
    if u.netloc.lower().split(":")[0].endswith("supernova.com.br"):
        return f"https://{u.netloc}{PAGINA}"
    # o mesmo sistema no servidor do próprio órgão (Câmara de Cabo Frio: http://cmcf.ddns.net:8090/contaspublicas/...)
    if u.netloc and u.path.lower().startswith("/contaspublicas/"):
        return f"{u.scheme or 'https'}://{u.netloc}{PAGINA}"
    raise SemConsulta(f"link fora da Supernova: {link}")


def _viewstate(texto: str) -> str | None:
    m = (re.search(r'name="javax\.faces\.ViewState"[^>]*value="([^"]+)"', texto)
         or re.search(r'javax\.faces\.ViewState[^>]*><!\[CDATA\[(.*?)\]\]>', texto, re.S))
    return m.group(1) if m else None


def _opcoes(texto: str, ident: str) -> list[tuple[str, str]]:
    m = re.search(r'<select id="' + re.escape(ident) + r'_input"[^>]*>(.*?)</select>', texto, re.S)
    if not m:
        return []
    return [(html.unescape(v), _texto(t)) for v, t in
            re.findall(r'<option(?: value="([^"]*)")?[^>]*>(.*?)</option>', m.group(1), re.S)]


def formulario(texto: str) -> dict:
    """O que a busca precisa: endereço do POST, ids do mês, do nome e do botão, e os filtros de mandato."""
    acao = re.search(r'<form id="formCenter"[^>]*action="([^"]+)"', texto)
    botao = re.search(r'<button id="([\w:]+)"[^>]*u:&quot;' + TABELA + r'&quot;', texto)
    mes = None
    for ident in re.findall(r'<select id="([\w:]+)_input"', texto):
        if {"01", "12"} <= {v for v, _ in _opcoes(texto, ident)}:
            mes = ident
            break
    if not (acao and botao and mes and TABELA in texto):
        raise SemConsulta("a página não tem a busca da relação de servidores")
    selects = re.findall(r'<select id="([\w:]+)_input"', texto)
    nome = re.findall(r'<input id="(j_idt\d+)" name="\1" type="text"', texto)
    filtros = []   # (campo, valor, rótulo)
    for campo in ("cargoMenu", "funcaoMenu"):
        filtros += [(campo, v, t) for v, t in _opcoes(texto, campo) if v and mandato(t)]
    return {"acao": html.unescape(acao.group(1)), "botao": botao.group(1), "mes": mes, "selects": selects,
            "nome": nome[0] if nome else None, "filtros": filtros}


def _cabecalho(texto: str) -> list[str]:
    return [html.unescape(x) for x in re.findall(r'<th id="' + TABELA + r':[^"]*"[^>]*aria-label="([^"]*)"', texto)]


def ler_tabela(texto: str, cabecalho: list[str]) -> list[dict]:
    """As linhas da tabela como {coluna: texto}, sem a coluna de CPF."""
    out = []
    for corpo in re.findall(r'<tr[^>]*data-ri="\d+"[^>]*>(.*?)</tr>', texto, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", re.sub(r"<script.*?</script>", "", corpo, flags=re.S), re.S)
        if len(tds) < len(cabecalho) - 1:
            continue
        out.append({c: _texto(v) for c, v in zip(cabecalho, tds) if "CPF" not in c.upper()})
    return out


def _total(texto: str) -> int | None:
    m = re.search(r"rowCount:(\d+)", texto)
    return int(m.group(1)) if m else None


def _col(r: dict, *nomes: str) -> str:
    for c, v in r.items():
        if any(sem in c.upper() for sem in nomes):
            return v
    return ""


# --- a consulta ---

class Supernova:
    def __init__(self, url: str, sessao_nova=None):
        self.url = url
        self.nova = sessao_nova or (lambda: Sessao(pausa=0.4, tempo=60))
        self.anos: dict[int, tuple] = {}

    def ano(self, ano: int) -> tuple:
        """(sessão, formulário, cabeçalho, viewstate) com o exercício `ano` aberto."""
        if ano not in self.anos:
            s = self.nova()
            st, t = s.pedir(f"{self.url}?exercicio={ano}")
            if st >= 400:
                raise ConnectionError(f"Supernova {self.url}: {st}")
            f = formulario(t)
            if not re.search(r"EXERC[IÍ]CIO\s*:\s*" + str(ano), t):
                raise ConnectionError(f"Supernova {self.url}: o exercício {ano} não abriu")
            self.anos[ano] = [s, f, _cabecalho(t), _viewstate(t)]
        return self.anos[ano]

    def buscar(self, ano: int, mes: int, campo: str, valor: str) -> list[dict]:
        """As linhas do mês com um filtro de cargo ou de função."""
        s, f, cab, vs = self.ano(ano)
        base = urllib.parse.urlsplit(self.url)
        acao = f"{base.scheme}://{base.netloc}{f['acao']}"
        form = {"formCenter": "formCenter"}
        for ident in f["selects"]:
            form[ident + "_focus"] = ""
            form[ident + "_input"] = "99999999" if ident == "regimeMenu" else ""
        form |= {f["mes"] + "_input": f"{mes:02d}", campo + "_input": valor, "javax.faces.ViewState": vs}
        if f["nome"]:
            form[f["nome"]] = ""
        st, r = s.pedir(acao, form | {"javax.faces.partial.ajax": "true", "javax.faces.source": f["botao"],
                                      "javax.faces.partial.execute": "@all", "javax.faces.partial.render": TABELA,
                                      f["botao"]: f["botao"]}, ajax=True)
        if st >= 400 or "<partial-response" not in r:
            raise ConnectionError(f"Supernova {acao}: busca {st}")
        self.anos[ano][3] = vs = _viewstate(r) or vs
        linhas, total = ler_tabela(r, cab), _total(r) or 0
        primeiro = len(linhas)
        while primeiro < total:   # mais de uma página: pede de 100 em 100
            form["javax.faces.ViewState"] = vs
            st, r = s.pedir(acao, form | {
                "javax.faces.partial.ajax": "true", "javax.faces.source": TABELA,
                "javax.faces.partial.execute": TABELA, "javax.faces.partial.render": TABELA, TABELA: TABELA,
                TABELA + "_pagination": "true", TABELA + "_first": str(primeiro), TABELA + "_rows": "100",
                TABELA + "_encodeFeature": "true"}, ajax=True)
            mais = ler_tabela(r, cab) if st < 400 else []
            if not mais:
                break
            self.anos[ano][3] = vs = _viewstate(r) or vs
            linhas += mais
            primeiro += len(mais)
        return linhas

    def eleitos(self, ano: int, mes: int) -> list[dict]:
        """Os de mandato no mês, juntando as buscas por cargo e por função (sem repetir a mesma matrícula)."""
        _, f, _, _ = self.ano(ano)
        vistos, out = set(), []
        for campo, valor, _ in f["filtros"]:
            for r in self.buscar(ano, mes, campo, valor):
                chave = (_col(r, "MATRIC"), _col(r, "NOME"))
                if chave not in vistos:
                    vistos.add(chave)
                    out.append(r)
        return out


def _antes(ano: int, mes: int, n: int) -> tuple[int, int]:
    i = ano * 12 + (mes - 1) - n
    return i // 12, i % 12 + 1


def coletar(orgao: dict, meses: int, sn: Supernova | None = None, hoje: date | None = None
            ) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    url = endereco(orgao.get("link"))
    sn = sn or Supernova(url)
    hoje = hoje or date.today()
    resumo = {"consulta": url, "ultimo_mes": "", "meses_publicados": 0, "cargos": ""}
    if not sn.ano(hoje.year)[1]["filtros"]:
        raise SemConsulta("nenhum cargo ou função de prefeito, vice ou vereador nos filtros do portal")

    por_mes, ultimo = {}, None
    for n in range(MESES_VAZIOS):
        a, m = _antes(hoje.year, hoje.month, n)
        if (linhas := sn.eleitos(a, m)):
            ultimo, por_mes[(a, m)] = (a, m), linhas
            break
    if not ultimo:
        return [], resumo
    for n in range(1, meses):
        a, m = _antes(*ultimo, n)
        por_mes[(a, m)] = sn.eleitos(a, m)

    publicados = sorted((k for k, v in por_mes.items() if v), reverse=True)
    resumo["ultimo_mes"] = f"{ultimo[0]}-{ultimo[1]:02d}"
    resumo["meses_publicados"] = len(publicados)
    out, cargos = [], set()
    for ano, mes in publicados:
        for r in por_mes[(ano, mes)]:
            cargo, funcao = _col(r, "CARGO"), _col(r, "FUN")
            if mandato(cargo):
                mand = mandato(cargo)
            elif mandato(funcao):
                mand, cargo = mandato(funcao), funcao
            else:
                continue
            cargos.add(cargo)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="supernova", mandato=mand,
                nome=_col(r, "NOME"), cargo=cargo, competencia=f"{ano}-{mes:02d}",
                bruto=_num(_col(r, "BRUTO")), liquido=_num(_col(r, "LIQUIDO", "LÍQUIDO")),
                situacao=_col(r, "REGIME"), fonte=f"{url}?exercicio={ano}", coletado_em=hoje.isoformat()))
    resumo["cargos"] = "; ".join(sorted(cargos))
    return out, resumo
