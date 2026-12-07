"""Robô da Damsete (damsete.com.br/portal_transparencia): prefeituras e uma Câmara do Rio Grande do Norte.

Um órgão por CNPJ: `https://damsete.com.br/portal_transparencia/empresa/<CNPJ>` ("Remuneração de Servidores"). O
portal é JSF/RichFaces (Mojarra), sem captcha nem login; só a sessão anônima (cookie JSESSIONID) e o
`javax.faces.ViewState` da página, como faz o navegador.

Como a página faz:
- O formulário `formConsultaPortalTransparencia` tem "Tipo de Folha" (1 - NORMAL, pensão, previdência), "Competência"
  (uma opção por folha gerada, mais recente primeiro: o mesmo MM/AAAA pode vir duas vezes, e 13/AAAA é o 13º) e
  "Servidor" (busca por nome, não por cargo). A página já abre com a folha NORMAL e a competência mais recente.
- O botão "Consultar" é um POST comum do formulário. O formulário de exportação está aninhado dentro dele, então o
  navegador manda também os campos da exportação e da paginação; sem eles o servidor responde 500. O robô manda os
  campos que a página tem, como o navegador.
- Depois da consulta, o botão "Baixar Excel (CSV)" devolve a folha inteira do mês (todas as páginas) em CSV com
  `;`: Nome; CPF (mascarado); Secretaria; Função; Carga Horária; Lotação; Vínculo; Vantagens; Descontos; Líquido.
  O robô lê de cada linha só nome, função (o cargo), vínculo, vantagens (o bruto) e líquido; o CPF fica para trás.

Folhas do mês: só a NORMAL entra, sem 13/AAAA. Quando o mês tem mais de uma folha (ex.: Brejinho 04/2026, uma com
~730 pessoas e outra com ~20), fica a maior, que é a mensal; um eleito que só aparece na outra entra com a
`situacao` marcada "(outra folha do mês)".
"""

from __future__ import annotations

import csv
import html
import http.cookiejar
import io
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:damsete.com.br",)   # valores da coluna `empresa` do orgaos.csv
BASE = "https://damsete.com.br/portal_transparencia/empresa/{cnpj}"
F = "formConsultaPortalTransparencia"
PAUSA, TENTATIVAS, TEMPO = 0.8, 3, 90

_TRAVA = threading.Lock()   # todos os órgãos no mesmo servidor: uma chamada por vez
_ultima = [0.0]


class Sessao:
    """Uma sessão JSF (cookie JSESSIONID), com pausa entre chamadas e novas tentativas em erro de rede ou 5xx."""

    def __init__(self):
        self.abridor = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def chamar(self, url: str, campos: dict | None = None) -> str:
        h = {"User-Agent": UA, "Accept": "text/html,text/csv,*/*"}
        dados = None
        if campos is not None:
            dados = urllib.parse.urlencode(campos).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        erro = None
        for i in range(TENTATIVAS):
            with _TRAVA:
                espera = PAUSA - (time.monotonic() - _ultima[0])
                if espera > 0:
                    time.sleep(espera)
                try:
                    with self.abridor.open(urllib.request.Request(url, data=dados, headers=h), timeout=TEMPO) as r:
                        return r.read().decode("utf-8", "replace")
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


def endereco(link: str) -> str:
    """O endereço da consulta (sempre https) a partir do link do PNTP, pelo CNPJ do órgão."""
    m = re.search(r"damsete\.com\.br/portal_transparencia/empresa/(\d{14})", link or "")
    if not m:
        raise SemConsulta(f"link sem CNPJ do órgão: {link}")
    return BASE.format(cnpj=m.group(1))


def _atributo(tag: str, nome: str) -> str | None:
    m = re.search(rf'\b{nome}="([^"]*)"', tag)
    return html.unescape(m.group(1)) if m else None


def ler_formulario(pagina: str, url: str) -> dict:
    """O que a página tem do formulário: action, campos (como o navegador mandaria), tipos de folha, competências
    [(valor, rótulo)] e o nome do botão do CSV."""
    i = pagina.find(f'<form id="{F}"')
    if i < 0:
        raise SemConsulta("a página não tem o formulário de consulta da remuneração")
    j = pagina.find('id="popupConsultaDetalhes"', i)
    trecho = pagina[i:j if j > 0 else len(pagina)]
    action = _atributo(re.match(r"<form[^>]*>", trecho).group(0), "action")
    campos, selects, csv_botao = {}, {}, None
    for tag in re.findall(r"<input\b[^>]*>", trecho):
        nome, tipo = _atributo(tag, "name"), (_atributo(tag, "type") or "text").lower()
        if not nome:
            continue
        if tipo == "hidden":
            campos.setdefault(nome, _atributo(tag, "value") or "")
        elif tipo == "text":
            campos.setdefault(nome, _atributo(tag, "value") or "")
        elif tipo == "submit" and "CSV" in (_atributo(tag, "value") or "").upper():
            csv_botao = (nome, _atributo(tag, "value"))
    for abre, corpo in re.findall(r"(<select\b[^>]*>)(.*?)</select>", trecho, re.S):
        nome = _atributo(abre, "name")
        opcoes = [(_atributo(o, "value") or "", html.unescape(t).strip(), "selected" in o)
                  for o, t in re.findall(r"(<option\b[^>]*>)([^<]*)", corpo)]
        selects[nome] = opcoes
        escolhida = next((o for o in opcoes if o[2]), opcoes[0] if opcoes else None)
        if escolhida:
            campos[nome] = escolhida[0]
    return {"action": urllib.parse.urljoin(url, action or url), "campos": campos,
            "tipos": selects.get(f"{F}:tipoFolha", []), "competencias": selects.get(f"{F}:competencia", []),
            "csv": csv_botao}


def _viewstate(pagina: str) -> str | None:
    m = re.search(r'name="javax\.faces\.ViewState"[^>]*value="([^"]+)"', pagina)
    return m.group(1) if m else None


def _num(v: str) -> float | None:
    v = (v or "").replace("R$", "").strip()
    if not v:
        return None
    if "," in v:
        v = v.replace(".", "").replace(",", ".")
    try:
        return float(v)
    except ValueError:
        return None


def ler_csv_folha(texto: str) -> tuple[str | None, list[dict]]:
    """(competência 'MM/AAAA' do título, linhas {nome, cargo, vinculo, bruto, liquido}). O CPF não é lido."""
    m = re.search(r"FOLHA\s+(\S[^\n]*?)\s+-\s+COMPET[ÊE]NCIA:\s*(\d{2}/\d{4})", texto)
    competencia = m.group(2) if m and sem_acento(m.group(1)) == "NORMAL" else None
    linhas = texto.splitlines()
    k = next((n for n, l in enumerate(linhas) if sem_acento(l).startswith("NOME;")), None)
    if k is None:
        return competencia, []
    cab = [sem_acento(c).strip() for c in linhas[k].split(";")]
    col = {c: cab.index(c) for c in ("NOME", "FUNCAO", "VINCULO", "VANTAGENS", "LIQUIDO") if c in cab}
    if len(col) < 5:
        raise ValueError(f"colunas inesperadas no CSV: {cab}")
    out = []
    for r in csv.reader(io.StringIO("\n".join(linhas[k + 1:])), delimiter=";"):
        if len(r) < len(cab):
            continue
        out.append({"nome": r[col["NOME"]].strip(), "cargo": r[col["FUNCAO"]].strip(),
                    "vinculo": r[col["VINCULO"]].strip(), "bruto": _num(r[col["VANTAGENS"]]),
                    "liquido": _num(r[col["LIQUIDO"]])})
    return competencia, out


def meses_da_lista(competencias: list[tuple], meses: int) -> list[tuple[str, list[str]]]:
    """[(MM/AAAA, [valores das opções desse mês])] dos `meses` meses mais recentes, sem 13/AAAA."""
    por_mes: dict[str, list[str]] = {}
    for valor, rotulo, _ in competencias:
        m = re.fullmatch(r"(\d{2})/(\d{4})", rotulo)
        if not m or not 1 <= int(m.group(1)) <= 12:
            continue
        por_mes.setdefault(rotulo, []).append(valor)
    ordem = sorted(por_mes, key=lambda r: (r[3:], r[:2]), reverse=True)
    return [(r, por_mes[r]) for r in ordem[:meses]]


class Portal:
    def __init__(self, url: str, sessao: Sessao | None = None):
        self.url, self.s = url, sessao or Sessao()
        pagina = self.s.chamar(url)
        self.form = ler_formulario(pagina, url)
        self.vs = _viewstate(pagina)

    def folha(self, valor: str) -> tuple[str | None, list[dict]]:
        """Consulta a folha NORMAL da competência (valor da opção) e baixa o CSV."""
        base = dict(self.form["campos"]) | {f"{F}:tipoFolha": self.tipo, f"{F}:competencia": valor,
                                             f"{F}:nomeServidor": ""}
        base["javax.faces.ViewState"] = self.vs
        pagina = self.s.chamar(self.form["action"], base | {f"{F}:consultar": "Consultar"})
        self.vs = _viewstate(pagina) or self.vs
        form = ler_formulario(pagina, self.url)
        base = dict(form["campos"]) | {f"{F}:tipoFolha": self.tipo, f"{F}:competencia": valor,
                                       "javax.faces.ViewState": self.vs}
        nome, rotulo = form["csv"] or self.form["csv"]
        return ler_csv_folha(self.s.chamar(form["action"], base | {nome: rotulo}))

    @property
    def tipo(self) -> str:
        normal = [v for v, t, _ in self.form["tipos"] if re.search(r"\bNORMAL\b", sem_acento(t))]
        if not normal:
            raise SemConsulta("o portal não tem a folha NORMAL")
        return normal[0]


def coletar(orgao: dict, meses: int, portal: Portal | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    url = endereco(orgao.get("link"))
    p = portal or Portal(url)
    if not p.form["csv"]:
        raise SemConsulta("a página não tem a exportação em CSV")
    tipo_escolhido = p.form["campos"].get(f"{F}:tipoFolha")
    if tipo_escolhido != p.tipo:   # as competências da lista são as do tipo escolhido na página
        raise SemConsulta(f"a página abre com outro tipo de folha ({tipo_escolhido}), não a NORMAL")
    lista = meses_da_lista(p.form["competencias"], meses)
    resumo = {"consulta": url, "ultimo_mes": "", "meses_publicados": 0, "cargos": ""}
    if not lista:
        return [], resumo

    hoje = date.today().isoformat()
    out, cargos, publicados = [], set(), []
    for rotulo, valores in lista:
        folhas = []
        for v in valores:
            comp, linhas = p.folha(v)
            if comp != rotulo:
                raise ValueError(f"pedi {rotulo} (opção {v}) e veio {comp}")
            folhas.append(linhas)
        folhas.sort(key=len, reverse=True)   # a maior é a mensal
        if any(folhas):
            publicados.append(rotulo)
        vistos = set()
        for n, linhas in enumerate(folhas):
            for r in linhas:
                mand = mandato(r["cargo"])
                if not mand:
                    continue
                chave = (r["nome"], r["cargo"])
                if chave in vistos:
                    continue
                vistos.add(chave)
                cargos.add(r["cargo"])
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="damsete", mandato=mand,
                    nome=r["nome"], cargo=r["cargo"], competencia=f"{rotulo[3:]}-{rotulo[:2]}",
                    bruto=r["bruto"], liquido=r["liquido"],
                    situacao=r["vinculo"] + (" (outra folha do mês)" if n else ""), fonte=url, coletado_em=hoje))
    if publicados:
        resumo["ultimo_mes"] = f"{publicados[0][3:]}-{publicados[0][:2]}"
    resumo["meses_publicados"] = len(publicados)
    resumo["cargos"] = "; ".join(sorted(cargos))
    return out, resumo
