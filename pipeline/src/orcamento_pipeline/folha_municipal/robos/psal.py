"""Robô da PSAL (app.psal.com.br/transparencia_<cidade><módulo>), visto em 07/12/2026 na Câmara de Petrolândia (PE).

O portal é um site WebDev (PC SOFT) sem captcha e sem login. A página da folha
(`app.psal.com.br/transparencia_petrolandiafolhapagamento`) é um formulário `PAGE_SERVIDORES` cujo `action` traz um
código de sessão que muda a cada resposta (`/PAGE_Servidores/oBAAAMAz...`). O navegador faz:
1. GET no link do órgão: a página com o formulário e o primeiro `action`.
2. POST no `action` da última resposta, como o botão "Pesquisar": `WD_BUTTON_CLICK_=A53`, `A21` (órgão/entidade),
   `A16` (o índice do ano na lista: 8 = 2026), `A17` (mês 1-12), `A29` (cargo: 1 = todos), `A30` (nome).
   A resposta é a página inteira, com a tabela num XML dentro do JavaScript (`clA3.Init(-1,"<LISTE NOMBRE=...>")`,
   `<COLONNE ALIAS TITRE>` no cabeçalho e `<LIGNE><COLONNE>` por pessoa) e o novo `action`.

A tabela só manda as primeiras 62 linhas (o resto vem quando se rola a tela); por isso o robô pede cada cargo de
mandato da lista `A29` (em Petrolândia, "VEREADOR"), que cabe numa página, e confere `NOMBRE` com o que veio.
Colunas lidas: NOME, CARGO, TOTAL DE VANTAGENS (bruto), VALOR LÍQUIDO e TIPO_FOLHA; a de CPF (mascarado) e a
MATRÍCULA não são guardadas. O mês não publicado volta a tabela vazia.

No mês em que há 13º (TIPO_FOLHA "DEC", em dezembro), a pessoa vem duas vezes (MEN e DEC) com os mesmos valores, que
são a soma das duas folhas (em 12/2025 o vencimento de R$ 10.400 aparece como R$ 20.800): como não dá para separar o
mês do 13º, essa pessoa fica de fora naquele mês. Só entra a folha mensal ("MEN"); linhas sem tipo de folha (com
tudo zerado) também ficam de fora. Os valores estranhos da fonte ficam como estão (em 10/2026 um vereador tem bruto
de R$ 15.600 e líquido de R$ 140,89).
"""

from __future__ import annotations

import html
import re
from datetime import date

from ..comum import SemConsulta, mandato, sem_acento
from ._mensal import DO_ORGAO, Sessao, percorrer

EMPRESAS = ("outra:psal.com.br",)
RAIZ = "https://app.psal.com.br"
# Marca de "mês publicado, mas sem eleito aproveitável": o percorrer conta o mês e ignora a linha (cargo vazio).
_SO_13 = {"nome": "", "cargo": "", "bruto": None, "liquido": None}


def aplicativo(link: str) -> str:
    """'app.psal.com.br/transparencia_petrolandiafolhapagamento' -> 'transparencia_petrolandiafolhapagamento'."""
    m = re.search(r"app\.psal\.com\.br/(transparencia_[A-Za-z0-9_]+)", link or "", re.I)
    if not m:
        raise SemConsulta(f"o link não diz o aplicativo da PSAL: {link}")
    return m.group(1)


def acao(pagina: str) -> str | None:
    m = re.search(r'<form name="PAGE_SERVIDORES" action="([^"]+)"', pagina, re.I)
    return html.unescape(m.group(1)) if m else None


def opcoes(pagina: str, campo: str) -> list[tuple[str, str]]:
    """[(valor, rótulo)] do <select NAME=campo>."""
    m = re.search(r'<select NAME="%s".*?</select>' % re.escape(campo), pagina, re.S | re.I)
    if not m:
        return []
    return [(v, html.unescape(t).strip())
            for v, t in re.findall(r'<option[^>]*VALUE="([^"]*)"[^>]*>([^<\r\n]*)', m.group(0), re.I)]


def _js(s: str) -> str:
    """Desfaz o escape da string JavaScript em que vem o XML da tabela."""
    return re.sub(r"\\(x[0-9A-Fa-f]{2}|.)",
                  lambda m: chr(int(m.group(1)[1:], 16)) if m.group(1)[0] == "x" and len(m.group(1)) == 3
                  else {"n": "\n", "r": "\r", "t": "\t"}.get(m.group(1), m.group(1)), s)


def tabela(pagina: str) -> tuple[list[dict], int]:
    """As linhas da tabela A3 ({título da coluna: texto}) e o total que o servidor diz ter (NOMBRE)."""
    m = re.search(r'clA3\.Init\(-1,"((?:[^"\\]|\\.)*)"', pagina, re.S)
    if not m:
        raise SemConsulta("a página da folha da PSAL não tem a tabela de servidores")
    xml = _js(m.group(1))
    total = re.search(r'<LISTE NOMBRE="(\d+)"', xml)
    titulos = [t for t in re.findall(r'<COLONNE ALIAS="\w+"[^>]*?TITRE="([^"]*)"', xml)]
    out = []
    for corpo in re.findall(r"<LIGNE NUMERO=\"\d+\"[^>]*>(.*?)</LIGNE>", xml, re.S):
        corpo = re.sub(r"<COLONNE><DEBUT>.*?</FIN></COLONNE>", "<COLONNE></COLONNE>", corpo, flags=re.S)
        celulas = [html.unescape(re.sub(r"<[^>]+>", " ", c)).strip()
                   for c in re.findall(r"<COLONNE>(.*?)</COLONNE>", corpo, re.S)]
        out.append({sem_acento(t).strip(): re.sub(r"\s+", " ", c)
                    for t, c in zip(titulos, celulas) if t and sem_acento(t).strip() != "CPF"})
    return out, int(total.group(1)) if total else len(out)


def registros(linhas: list[dict]) -> list[dict]:
    """As pessoas da folha mensal ({nome, cargo, bruto, liquido}); quem tem 13º somado no mês fica de fora."""
    tipos: dict[str, set[str]] = {}
    for r in linhas:
        tipos.setdefault(r.get("MATRICULA") or r.get("NOME", ""), set()).add((r.get("TIPO_FOLHA") or "").upper())
    out, so_13 = [], False
    for r in linhas:
        t = tipos[r.get("MATRICULA") or r.get("NOME", "")] - {""}
        if not t:
            continue   # sem folha no mês (tudo zerado)
        if t != {"MEN"}:
            so_13 = True   # mês com 13º: os valores das duas folhas vêm somados
            continue
        out.append({"nome": r.get("NOME", ""), "cargo": r.get("CARGO", ""), "bruto": r.get("TOTAL DE VANTAGENS"),
                    "liquido": r.get("VALOR LIQUIDO"), "situacao": ""})
    return out or ([_SO_13] if so_13 else [])


class Psal:
    def __init__(self, link: str, s: Sessao | None = None):
        self.app = aplicativo(link)
        self.fonte = f"{RAIZ}/{self.app}"
        self.s = s or Sessao(pausa=0.6, tempo=60)
        self.pagina = ""
        self.acao = None

    def abrir(self) -> str:
        st, _, corpo = self.s.pedir(self.fonte)
        if st == 404:
            raise SemConsulta(f"a PSAL não tem o aplicativo {self.app} ({self.fonte} dá 404)")
        if st >= 400:
            raise ConnectionError(f"{self.fonte}: {st}")
        self.pagina = corpo.decode("utf-8", "replace")
        self.acao = acao(self.pagina)
        if not self.acao or 'NAME="A16"' not in self.pagina:
            raise SemConsulta(f"a página {self.fonte} não tem o formulário da folha (PAGE_SERVIDORES)")
        return self.pagina

    def pesquisar(self, form: dict) -> str:
        st, _, corpo = self.s.pedir(RAIZ + self.acao, {"WD_BUTTON_CLICK_": "A53", "WD_ACTION_": ""} | form)
        if st >= 400:
            raise ConnectionError(f"{RAIZ}{self.acao}: {st}")
        pagina = corpo.decode("utf-8", "replace")
        nova = acao(pagina)
        if not nova:
            raise ConnectionError(f"{self.fonte}: a resposta da pesquisa veio sem o formulário")
        self.acao = nova
        return pagina


def _do_orgao(rotulo: str, orgao: str) -> bool:
    r = sem_acento(rotulo)
    if orgao == "camara":
        return bool(re.search(r"\bCAMARA\b|LEGISLATIV", r))
    return bool(re.search(r"PREFEITURA|PODER EXECUTIVO", r))


def coletar(orgao: dict, meses: int, p: Psal | None = None, hoje: date | None = None) -> tuple[list, dict]:
    p = p or Psal(orgao.get("link") or "")
    pagina = p.abrir()
    entidades = [v for v, r in opcoes(pagina, "A21") if _do_orgao(r, orgao["orgao"])]
    entidade = entidades[0] if entidades else "1"   # "1" = Todos
    anos = {r: v for v, r in opcoes(pagina, "A16") if re.fullmatch(r"\d{4}", r)}
    quero = DO_ORGAO[orgao["orgao"]]
    cargos = [v for v, r in opcoes(pagina, "A29") if mandato(r) in quero] or ["1"]

    def buscar(ano: int, mes: int) -> list[dict]:
        if str(ano) not in anos:
            return []
        out = []
        for cargo in cargos:
            linhas, total = tabela(p.pesquisar({"A21": entidade, "A16": anos[str(ano)], "A17": str(mes),
                                                "A29": cargo, "A30": ""}))
            if total > len(linhas):
                raise RuntimeError(f"{p.fonte} {ano}-{mes:02d}: a tabela veio cortada ({len(linhas)} de {total}); "
                                   "rever o robô")
            out += registros(linhas)
        return out

    return percorrer(orgao, EMPRESAS[0], p.fonte, meses, buscar, hoje=hoje)
