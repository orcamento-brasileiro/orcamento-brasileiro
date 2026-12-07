"""Robô da Digifred (sim.digifred.net.br): prefeituras e Câmaras do Rio Grande do Sul.

O "Plano de Quadros e Salários dos Servidores" é uma página PHP (CodeIgniter) com sessão (cookie `sim`), sem captcha
e sem login. Cada órgão tem uma pasta: `sim.digifred.net.br/<órgão>/contas/relatorios/` nas prefeituras e
`.../<órgão>/camara/camara/` na maioria das Câmaras.
1. `quadro_salario_servidores` (GET) mostra o filtro: ano (`filtroAno`), mês (`filtroMes`, 1 a 12 e 13 = 13º) e
   cargo (`filtroCargo`, com código). O mês que já vem marcado é o último publicado.
2. O mesmo endereço, por POST com ano, mês e cargo, devolve a lista das pessoas do cargo naquele mês, cada uma com um
   link `quadro_salario_servidores_step3/<código>/<n>`.
3. A página do link mostra o detalhe da pessoa no mês que está na sessão (o do último POST): cargo, nome, salário
   bruto e líquido.

Só os cargos de mandato são pedidos (um POST por cargo e mês, depois uma página por pessoa). O 13º (mês 13) fica de
fora. A página não mostra CPF.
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

from ..comum import UA, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:digifred.net.br",)   # valores da coluna `empresa` do orgaos.csv que este robô atende
SITE = "https://sim.digifred.net.br/"
PAGINA = "quadro_salario_servidores"


class Sessao:
    """GET e POST de formulário com cookie, pausa entre chamadas e novas tentativas (o comum.Http só manda JSON e
    não guarda cookie; aqui o mês da consulta fica na sessão)."""

    def __init__(self, pausa: float = 0.5, tentativas: int = 3, tempo: int = 90):
        self.pausa, self.tentativas, self.tempo = pausa, tentativas, tempo
        self._ultima = 0.0
        self.abridor = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str]:
        dados = urllib.parse.urlencode(form).encode() if form is not None else None
        h = {"User-Agent": UA, "Accept": "text/html,*/*;q=0.8"}
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self.abridor.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, _decodificar(r.read(), r.headers.get_content_charset())
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, _decodificar(e.read(), None)
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


def _decodificar(b: bytes, charset: str | None) -> str:
    """As páginas vêm em ISO-8859-1 (o cabeçalho às vezes não diz)."""
    if not charset:
        m = re.search(rb"charset=([\w\-]+)", b[:3000], re.I)
        charset = m.group(1).decode() if m else "iso-8859-1"
    try:
        return b.decode(charset, "replace")
    except LookupError:
        return b.decode("iso-8859-1", "replace")


# --- endereços ---

# A pasta do quadro de salários quando o link do PNTP é outra página do mesmo órgão (o "Portal do Servidor",
# `<órgão>/servidor/servidor`, ou a página inicial da Câmara, `<órgão>/camara/camara`): achado em Iraí e Saldanha
# Marinho em 07/12/2026.
PASTA_PADRAO = {"camara": "camara/camara", "prefeitura": "contas/relatorios"}


def base(orgao: dict) -> str:
    """A pasta do órgão, de qualquer link do quadro de salários do orgaos.csv:
    '.../cmfrederico/camara/camara/quadro_salario_servidores_step3/2379/3' -> '.../cmfrederico/camara/camara/'.
    Link de outra página do órgão na Digifred: a pasta padrão do tipo de órgão. A pasta `rpps<cidade>` é a do
    fundo de previdência; a da prefeitura é `<cidade>` (Alpestre)."""
    for campo in ("link", "site"):
        m = re.match(r"https?://sim\.digifred\.net\.br/([^/]+)/(.+?)/quadro_sal", orgao.get(campo) or "")
        if m:
            return f"{SITE}{m.group(1)}/{m.group(2)}/"
    m = re.match(r"https?://sim\.digifred\.net\.br/([a-z0-9_-]+)(?:/|$)", orgao.get("link") or "", re.I)
    if m and orgao.get("orgao") in PASTA_PADRAO:
        pasta = m.group(1).lower()
        if orgao["orgao"] == "prefeitura" and pasta.startswith("rpps") and len(pasta) > 4:
            pasta = pasta[4:]
        return f"{SITE}{pasta}/{PASTA_PADRAO[orgao['orgao']]}/"
    raise SemConsulta("link sem o quadro de salários da Digifred")


# --- leitura do HTML ---

def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def opcoes(pagina: str, campo: str) -> list[tuple[str, str, bool]]:
    """[(valor, rótulo, marcado)] de um <select name=campo>."""
    m = re.search(r'<select[^>]*\bname="%s"[^>]*>(.*?)</select>' % re.escape(campo), pagina, re.S | re.I)
    if not m:
        return []
    return [(html.unescape(v), _texto(t), "selected" in attrs.lower())
            for v, attrs, t in re.findall(r'<option\s+value="([^"]*)"([^>]*)>([^<]*)', m.group(1), re.I)]


def marcado(pagina: str, campo: str) -> str | None:
    return next((v for v, _, sel in opcoes(pagina, campo) if sel), None)


def pessoas(pagina: str) -> list[tuple[str, str]]:
    """[(link do detalhe, nome)] da lista do cargo, sem repetir o link."""
    vistos, out = set(), []
    for link, nome in re.findall(r'<a href="([^"]*quadro_salario_servidores_step3/\d+/\d+)"[^>]*>(.*?)</a>', pagina,
                                 re.S | re.I):
        if link not in vistos:
            vistos.add(link)
            out.append((html.unescape(link), _texto(nome)))
    return out


def _campo(pagina: str, rotulo: str) -> str:
    """O valor da célula ao lado de '<td>rótulo</td>' na tabela do detalhe."""
    m = re.search(r"<td[^>]*>\s*%s[^<]*</td>\s*<td[^>]*>(.*?)</td>" % rotulo, pagina, re.S | re.I)
    return _texto(m.group(1)) if m else ""


def detalhe(pagina: str) -> dict:
    """{cargo, competencia (AAAA-MM), nome, situacao, bruto, liquido} da página do servidor. A situação só aparece
    quando não é a normal ('Rescindido')."""
    comp = re.search(r"(\d{1,2})/(\d{4})", _campo(pagina, r"Compet[^<]*ncia/Ano:"))
    return {"cargo": _campo(pagina, r"Cargo:"), "nome": _campo(pagina, r"Nome completo:"),
            "situacao": _campo(pagina, r"Situa[^<:]*o:"),
            "competencia": f"{comp.group(2)}-{int(comp.group(1)):02d}" if comp else "",
            "bruto": _num(_campo(pagina, r"Valor do sal[^<]*rio bruto:")),
            "liquido": _num(_campo(pagina, r"Valor do sal[^<]*rio l[^<]*quido"))}


def _num(v) -> float | None:
    s = str(v or "").replace("R$", "").strip()
    if not re.search(r"\d", s):
        return None
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def mandato_do_cargo(cargo: str) -> str | None:
    """comum.mandato, aceitando também 'P. Do Leg No Cargo de Prefeito' (o presidente da Câmara no lugar do
    prefeito, Barra do Rio Azul) e 'VEREADORES'."""
    m = mandato(cargo)
    if m:
        return m
    c = sem_acento(cargo)
    if re.search(r"\bNO\s+CARGO\s+DE\s+PREFEIT", c):
        return "prefeito"
    return None


def _meses_para_tras(ano: int, mes: int, n: int) -> list[tuple[int, int]]:
    out = []
    for _ in range(n):
        out.append((ano, mes))
        ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
    return out


class Digifred:
    def __init__(self, sessao: Sessao | None = None):
        self.s = sessao or Sessao()

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str]:
        return self.s.pedir(url, form)

    def abrir(self, pasta: str) -> str:
        st, pagina = self.pedir(pasta + PAGINA)
        if st >= 400:
            raise ConnectionError(f"Digifred {pasta}: {st}")
        if 'name="filtroCargo"' not in pagina:
            raise SemConsulta("a página do quadro de salários não tem o filtro por cargo")
        return pagina

    def buscar(self, pasta: str, ano: int, mes: int, cargo: str) -> list[tuple[str, str]]:
        st, pagina = self.pedir(pasta + PAGINA, {"filtroAno": str(ano), "filtroMes": str(mes), "filtroNome": "",
                                                 "filtroCargo": cargo, "enviar": "Pesquisar"})
        if st >= 400:
            raise ConnectionError(f"Digifred busca {pasta}: {st}")
        return pessoas(pagina)

    def ver(self, link: str) -> dict:
        st, pagina = self.pedir(link)
        if st >= 400:
            raise ConnectionError(f"Digifred detalhe {link}: {st}")
        return detalhe(pagina)


# Antes do primeiro mês com eleitos, quantos meses vazios aceitar (o mês marcado pode ainda não ter folha).
VAZIOS_NO_COMECO = 3


def coletar(orgao: dict, meses: int, d: Digifred | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    d = d or Digifred()  # uma sessão por órgão
    pasta = base(orgao)
    pagina = d.abrir(pasta)
    cargos = [(v, r) for v, r, _ in opcoes(pagina, "filtroCargo") if v and mandato_do_cargo(r)]
    ano, mes = marcado(pagina, "filtroAno"), marcado(pagina, "filtroMes")
    resumo = {"consulta": pasta + PAGINA, "meses_publicados": 0, "ultimo_mes": "",
              "cargos": "; ".join(sorted({r for _, r in cargos}))}
    if not cargos:
        return [], resumo
    if not (ano and mes and ano.isdigit() and mes.isdigit()):
        raise SemConsulta("o filtro não traz o ano e o mês da última folha")
    a, m = int(ano), int(mes)
    if m > 12:  # 13º marcado: começa em dezembro
        m = 12

    hoje = date.today().isoformat()
    out: list[Linha] = []
    com_eleitos: list[str] = []
    lista = _meses_para_tras(a, m, meses + VAZIOS_NO_COMECO)
    for i, (ano_i, mes_i) in enumerate(lista):
        if not com_eleitos and i >= VAZIOS_NO_COMECO:
            break  # nenhum eleito nos primeiros meses: o órgão não tem eleitos na folha
        if com_eleitos and i >= lista.index(_ym(com_eleitos[0])) + meses:
            break  # `meses` meses contados a partir do primeiro com eleitos
        achou = False
        for v_cargo, rotulo in cargos:
            for link, nome in d.buscar(pasta, ano_i, mes_i, v_cargo):
                r = d.ver(link)  # o detalhe mostra o mês do último POST, que é este
                cargo = r["cargo"] or rotulo
                mand = mandato_do_cargo(cargo)
                if not mand or r["competencia"] != f"{ano_i}-{mes_i:02d}":
                    continue
                achou = True
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="digifred", mandato=mand,
                    nome=r["nome"] or nome, cargo=cargo.strip(), competencia=r["competencia"],
                    bruto=r["bruto"], liquido=r["liquido"], situacao=r["situacao"], fonte=pasta + PAGINA, coletado_em=hoje))
        if achou:
            com_eleitos.append(f"{ano_i}-{mes_i:02d}")
    resumo["meses_publicados"] = len(com_eleitos)
    resumo["ultimo_mes"] = com_eleitos[0] if com_eleitos else ""
    return out, resumo


def _ym(comp: str) -> tuple[int, int]:
    a, m = comp.split("-")
    return int(a), int(m)
