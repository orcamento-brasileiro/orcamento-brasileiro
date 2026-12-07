"""Robô do Transparência Cidadão (transparenciacidadao.com.br): prefeituras e Câmaras do sudoeste paulista.

O domínio é registrado pela Gemmap Sistemas Ltda. O portal é JSF/PrimeFaces e todos os órgãos ficam no mesmo
endereço, separados por `idCidade` (alguns têm pasta própria, ex.: /cam-aguas-santa-barbara/).

Como a página faz, sem captcha nem login:
1. `GET /faces/paginas/rh_novo.xhtml?idCidade=N` abre a sessão (cookie JSESSIONID) e traz o formulário `formRh`
   com o tipo de folha, o ano e o mês, e a tabela `tblColaboradores` (nome, função, matrícula, vínculo).
   Mesmo quando o link do PNTP aponta para `rh.xhtml` (a tela antiga, só com PDFs), a `rh_novo.xhtml` existe.
2. Trocar o mês é um pedido AJAX do PrimeFaces (`Faces-Request: partial/ajax`) que redesenha a tabela; a resposta
   traz o novo `javax.faces.ViewState`, que vai no pedido seguinte.
3. O filtro da coluna "Função" (busca por trecho) deixa pedir só os cargos de mandato.
4. O botão "Detalhes" de cada linha abre o pagamento do mês: proventos, INSS/IRRF e líquido. Não há CPF na tela.
"""

from __future__ import annotations

import html
import http.cookiejar
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import BUSCA_CARGOS, UA, Http, Linha, SemConsulta, mandato

EMPRESAS = ("outra:transparenciacidadao.com.br",)
RAIZ = "https://www.transparenciacidadao.com.br"
PAGINA = "/faces/paginas/rh_novo.xhtml"
P = "formRh:tabViewEmpenhos:"
TABELA = P + "tblColaboradores"
POR_PAGINA = 20
MESES_VAZIOS = 24  # meses seguidos sem folha antes de desistir (a Câmara de Ubirajara parou em 2025)
# Pastas antigas que hoje dão 404, com o idCidade que o site do próprio órgão aponta hoje (05/12/2026: o site da
# Câmara de Águas de Santa Bárbara leva a /camaguasdesantabarbara, que abre o portal com idCidade=33).
PASTAS = {"/cam-aguas-santa-barbara": "33"}   # meses seguidos sem folha antes de desistir de achar o último publicado


class Sessao(Http):
    """O `comum.Http` (pausa e novas tentativas) com cookie de sessão e formulário (o JSF precisa dos dois)."""

    def __init__(self, pausa: float = 0.4, tentativas: int = 3, tempo: int = 60):
        super().__init__(pausa, tentativas, tempo)
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def pedir(self, url: str, form: dict | None = None, ajax: bool = False) -> tuple[int, str]:
        h = {"User-Agent": UA, "Accept": "text/html,application/xml,*/*"}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
        if ajax:
            h |= {"Faces-Request": "partial/ajax", "X-Requested-With": "XMLHttpRequest"}
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read().decode("utf-8", "replace")
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


# --- ler o HTML ---

def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _num(s: str) -> float | None:
    s = (s or "").replace("R$", "").replace("\xa0", "").strip()
    if not re.fullmatch(r"-?[\d.]+(,\d+)?", s):
        return None
    return float(s.replace(".", "").replace(",", "."))


def ler_link(link: str) -> str:
    """O endereço da tela de folha do órgão, a partir do link do PNTP (rh.xhtml, rh_novo.xhtml, receitas, início)."""
    u = urllib.parse.urlsplit((link or "").strip())
    if "transparenciacidadao.com.br" not in u.netloc:
        raise SemConsulta(f"link fora do Transparência Cidadão: {link}")
    cid = urllib.parse.parse_qs(u.query).get("idCidade", [""])[0]
    pasta = re.match(r"(/[\w-]+)?/(faces|$)", u.path or "/")
    pasta = pasta.group(1) or "" if pasta else ""
    if pasta.lower() in ("/faces", "/portaldatransparencia"):
        pasta = ""
    if pasta in PASTAS and not cid:
        pasta, cid = "", PASTAS[pasta]
    if not cid and not pasta:
        raise SemConsulta(f"link sem idCidade: {link}")
    return RAIZ + pasta + PAGINA + (f"?idCidade={cid}" if cid else "")


def _selects(pagina: str) -> list[tuple[str, list[tuple[str, str]]]]:
    """[(id do componente, [(valor, rótulo)])] dos selects do formRh, na ordem da página."""
    out = []
    for m in re.finditer(r'<select id="(formRh:tabViewEmpenhos:[\w]+)_input"[^>]*>(.*?)</select>', pagina, re.S):
        opts = [(v, _texto(t)) for v, t in re.findall(r'<option value="([^"]*)"[^>]*>(.*?)</option>', m.group(2), re.S)]
        out.append((m.group(1), opts))
    return out


def _viewstate(texto: str) -> str | None:
    m = (re.search(r'name="javax\.faces\.ViewState"[^>]*value="([^"]+)"', texto)
         or re.search(r'javax\.faces\.ViewState[^>]*><!\[CDATA\[(.*?)\]\]>', texto, re.S))
    return m.group(1) if m else None


def _linhas_tabela(texto: str) -> list[dict]:
    """As linhas da tabela de servidores: índice, as células e o id do botão "Detalhes"."""
    out = []
    for ri, corpo in re.findall(r'<tr data-ri="(\d+)"[^>]*>(.*?)</tr>', texto, re.S):
        tds = [_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", re.sub(r"<script.*?</script>", "", corpo,
                                                                            flags=re.S), re.S)]
        botao = re.search(r'id="(' + re.escape(TABELA) + r':\d+:\w+)"', corpo)
        if len(tds) >= 8:
            out.append({"ri": int(ri), "tipo": tds[0], "matricula": tds[1], "nome": tds[2], "demissao": tds[4],
                        "contrato": tds[5], "vinculo": tds[6], "funcao": tds[7], "botao": botao.group(1) if botao else None})
    return out


def _total(texto: str) -> int | None:
    m = re.search(r'type="args">([^<]*)<', texto)
    if m:
        try:
            return int(json.loads(html.unescape(m.group(1))).get("totalRecords"))
        except (ValueError, TypeError):
            pass
    m = re.search(r"rowCount:(\d+)", texto)
    return int(m.group(1)) if m else None


def _detalhe(texto: str) -> dict:
    """{rótulo: valor} do diálogo de detalhe (Seção, Tipo Folha, Proventos, INSS/IRRF, Líquido...)."""
    pares = re.findall(r"<tr>\s*<td>\s*<span[^>]*>(.*?)</span>\s*</td>\s*<td>(.*?)</td>\s*</tr>", texto, re.S)
    return {_texto(k): _texto(v) for k, v in pares}


class Portal:
    """Uma sessão aberta na tela de folha de um órgão."""

    def __init__(self, url: str, s: Sessao | None = None):
        self.url, self.s = url, s or Sessao()
        st, pag = self.s.pedir(url)
        if st != 200:
            raise ConnectionError(f"{url}: {st}")
        if "Erro na conex" in pag:   # o portal busca a folha no servidor do próprio órgão, e ele não respondeu
            raise ConnectionError("o portal avisa que não conseguiu buscar os dados no servidor do órgão")
        if f'id="{TABELA}"' not in pag:
            raise SemConsulta("a tela de folha (rh_novo.xhtml) não tem a tabela de servidores")
        acao = re.search(r'<form id="formRh"[^>]*action="([^"]+)"', pag)
        self.acao = urllib.parse.urljoin(url, html.unescape(acao.group(1))) if acao else url
        self.vs = _viewstate(pag)
        sel = _selects(pag)
        if len(sel) < 3:
            raise SemConsulta("a tela de folha não tem os filtros de ano e mês")
        (self.c_tipo, tipos), (self.c_ano, anos), (self.c_mes, _) = sel[0], sel[1], sel[2]
        self.anos = {int(v) for v, _ in anos if v.isdigit()}
        if not tipos:
            raise SemConsulta("a tela de folha não lista nenhum tipo de folha")
        # A folha mensal (sem 13º, férias, avulsas); sem essa opção, o que a página mostrar.
        self.tipo = next((v for v, t in tipos if re.fullmatch(r"folha mensal", t, re.I)), tipos[0][0])
        self.filtros = re.findall(r'name="(' + re.escape(TABELA) + r':\w+:filter)"', pag)
        if len(self.filtros) < 3:
            raise SemConsulta("a tabela de servidores não tem o filtro de função")
        self.form = {"formRh": "formRh", self.c_tipo + "_input": self.tipo, P[:-1] + "_activeIndex": "0"}
        self.form |= {f: "" for f in self.filtros}

    def ajax(self, fonte: str, desenhar: str, extra: dict, executar: str | None = None) -> str:
        d = {"javax.faces.partial.ajax": "true", "javax.faces.source": fonte,
             "javax.faces.partial.execute": executar or fonte, "javax.faces.partial.render": desenhar}
        d |= self.form | extra | {"javax.faces.ViewState": self.vs or ""}
        st, r = self.s.pedir(self.acao, d, ajax=True)
        if st != 200 or "<partial-response" not in r:
            raise ConnectionError(f"{self.acao}: {st} {r[:150]!r}")
        if "<error>" in r:
            raise ConnectionError(f"{self.acao}: erro do JSF {_texto(r)[:200]}")
        self.vs = _viewstate(r) or self.vs
        return r

    def abrir_mes(self, ano: int, mes: int) -> int:
        """Escolhe o mês (1-12) e devolve quantas pessoas há na folha dele (0 = não publicado)."""
        self.form |= {self.c_ano + "_input": str(ano), self.c_mes + "_input": str(mes - 1)}
        self.ajax(self.c_mes, TABELA, {"javax.faces.behavior.event": "valueChange", "javax.faces.partial.event": "change"},
                  executar=f"{self.c_tipo} {self.c_ano} {self.c_mes}")
        # Depois de um filtro, a tabela redesenhada na troca de mês ainda mostra a lista filtrada do mês anterior.
        # Filtrar de novo com os campos vazios refaz a lista a partir da folha do mês novo.
        self.form |= {f: "" for f in self.filtros}
        r = self.ajax(TABELA, TABELA, {TABELA + "_filtering": "true", TABELA + "_encodeFeature": "true"})
        if "Não existe folha" in r or "N&#227;o existe folha" in r:
            return 0
        return _total(r) or len(_linhas_tabela(r))

    def buscar(self, coluna: int, termo: str, aceitar, vistos: set) -> list[dict]:
        """As linhas em que a coluna filtrável `coluna` (0 nome, 1 tipo de contrato, 2 função) contém `termo`,
        com o detalhe de pagamento das que `aceitar(linha)` diz serem de mandato e ainda não estão em `vistos`."""
        self.form |= {f: "" for f in self.filtros}
        self.form[self.filtros[coluna]] = termo
        r = self.ajax(TABELA, TABELA, {TABELA + "_filtering": "true", TABELA + "_encodeFeature": "true"})
        total = _total(r) or 0
        linhas = _linhas_tabela(r)
        por_pagina = len(linhas) or POR_PAGINA
        out = self._detalhar(linhas, aceitar, vistos)
        primeiro = len(linhas)
        while linhas and primeiro < total:
            r = self.ajax(TABELA, TABELA, {TABELA + "_pagination": "true", TABELA + "_first": str(primeiro),
                                           TABELA + "_rows": str(por_pagina), TABELA + "_encodeFeature": "true"})
            linhas = _linhas_tabela(r)
            out += self._detalhar(linhas, aceitar, vistos)
            primeiro += len(linhas)
        return out

    def _detalhar(self, linhas: list[dict], aceitar, vistos: set) -> list[dict]:
        out = []
        for ln in linhas:
            chave = (ln["matricula"], ln["nome"], ln["tipo"])
            m = aceitar(ln)
            if not m or not ln["botao"] or chave in vistos:
                continue
            vistos.add(chave)
            r = self.ajax(ln["botao"], "frmdlgDetalhePagamento", {ln["botao"]: ln["botao"]})
            out.append(ln | {"mandato": m, "detalhe": _detalhe(r)})
        return out


def _eleito_da_camara(ln: dict) -> str | None:
    """Na Câmara, quem tem contrato "ELETIVO" é vereador, mesmo com a função só "PRESIDENTE" ou "1º SECRETÁRIO"
    (a Mesa). Na prefeitura não vale: lá o conselheiro tutelar também é eletivo."""
    if mandato(ln["funcao"]):
        return mandato(ln["funcao"])
    return "vereador" if re.search(r"ELETIV", ln["contrato"], re.I) else None


def _meses_para_tras(hoje: date):
    a, m = hoje.year, hoje.month
    while True:
        yield a, m
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)


def coletar(orgao: dict, meses: int, portal: Portal | None = None, hoje: date | None = None
            ) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    url = ler_link(orgao["link"])
    p = portal or Portal(url)
    hoje = hoje or date.today()
    publicados, vazios = [], 0
    out: list[Linha] = []
    cargos: set[str] = set()
    for ano, mes in _meses_para_tras(hoje):
        if len(publicados) >= meses or vazios >= MESES_VAZIOS or (p.anos and ano < min(p.anos)):
            break
        if p.anos and ano not in p.anos:
            vazios += 1
            continue
        if not p.abrir_mes(ano, mes):
            vazios += 1
            continue
        vazios = 0
        publicados.append((ano, mes))
        vistos: set = set()
        achados = []
        for termo in BUSCA_CARGOS:
            achados += p.buscar(2, termo, lambda ln: mandato(ln["funcao"]), vistos)
        if orgao.get("orgao") == "camara":
            achados += p.buscar(1, "ELETIV", _eleito_da_camara, vistos)
        for ln in achados:
            d = ln["detalhe"]
            cargos.add(ln["funcao"])
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="tcidadao",
                mandato=ln["mandato"], nome=ln["nome"], cargo=ln["funcao"],
                competencia=f"{ano}-{mes:02d}", bruto=_num(d.get("Proventos", "")),
                liquido=_num(d.get("Líquido", "")), situacao=ln["tipo"], fonte=url,
                coletado_em=date.today().isoformat()))
    resumo = {"consulta": url, "meses_publicados": len(publicados),
              "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}" if publicados else "",
              "cargos": "; ".join(sorted(cargos))}
    return out, resumo
