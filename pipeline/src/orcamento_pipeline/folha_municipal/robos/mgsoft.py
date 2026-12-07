"""Robô do portal "Salários e Subsídios" da RS Developer (fazenda.<cidade>.mgsoft.srv.br): prefeituras de Alagoas.

O mesmo sistema (Laravel, tabela DataTables) aparece em mais de um endereço: fazenda.marvermelho.mgsoft.srv.br
(Mar Vermelho) e fazenda.senadorruipalmeira.net.br (Senador Rui Palmeira). O robô aceita qualquer endereço cujo
caminho seja `/transparencia/salarios-subsidios`; o do orgaos.csv é o que vale.

Sem captcha nem login. Os pedidos, os mesmos que a página faz para qualquer visitante:
1. `GET <link>`: a página traz o filtro (cargo com código, mês e ano), o cookie de sessão e o token CSRF escrito na
   própria página (`<meta name="csrf-token">`).
2. `GET <link>?draw=1&start=0&length=100&servidor=&cargo=<código>&mes=MM&ano=AAAA` com `X-Requested-With:
   XMLHttpRequest`: JSON da DataTables com nome, matrícula, cargo, líquido ("R$ 9.297,64"), competência
   ("11/2026/000") e o link "Saiba Mais" com um código (hash) da linha. Um pedido por cargo de mandato e mês
   (em Mar Vermelho, PREFEITO = 0071 e VICE - PREFEITO = 0065); sem mês, o portal devolve só o último.
3. `POST <link>/<código>` (corpo vazio, cookie e `X-CSRF-TOKEN`): o detalhe da linha, com proventos (bruto),
   descontos e líquido e a situação ("ADMITIDO").

Ficam o nome, o cargo, o bruto do detalhe, o líquido e a situação. A lista e o detalhe trazem pedaço do CPF e a data
de admissão: o robô não lê esses campos. Só a parcela "000" (a folha do mês) entra.

Em Senador Rui Palmeira o diagnóstico viu a lista sem prefeito e vice (só servidores), e a consulta de 07/12/2026
recebeu "406 Not Acceptable" do Mod_Security: nos dois casos o robô levanta SemConsulta, sem tentar contornar.

Visto em 07/12/2026: Mar Vermelho com folha de 01/2015 a 11/2026.
"""

from __future__ import annotations

import html
import json
import re
from urllib.parse import urlencode, urlsplit

from ..comum import SemConsulta, mandato
from ._mensal import DO_ORGAO, Sessao, num, percorrer

EMPRESAS = ("outra:mgsoft.srv.br",)
EMPRESA = "mgsoft"
CAMINHO = "/transparencia/salarios-subsidios"


def opcoes(pagina: str, campo: str) -> list[tuple[str, str]]:
    """[(valor, rótulo)] de um <select name=campo>."""
    m = re.search(r'<select[^>]*\bname="%s"[^>]*>(.*?)</select>' % re.escape(campo), pagina, re.S | re.I)
    if not m:
        return []
    return [(html.unescape(v).strip(), re.sub(r"\s+", " ", html.unescape(t)).strip())
            for v, t in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', m.group(1), re.I)]


def codigo_detalhe(detalhar: str) -> str | None:
    """O código do "Saiba Mais": `detalhar('687b...')` -> '687b...'."""
    m = re.search(r"detalhar\(\s*'([0-9A-Za-z]+)'", detalhar or "")
    return m.group(1) if m else None


class Portal:
    def __init__(self, link: str, s: Sessao | None = None):
        p = urlsplit(link)
        if not p.netloc or CAMINHO not in p.path:
            raise SemConsulta(f"link fora do portal de salários e subsídios da RS Developer: {link}")
        self.url = f"{p.scheme or 'https'}://{p.netloc}{p.path[:p.path.index(CAMINHO) + len(CAMINHO)]}"
        self.s = s or Sessao(pausa=0.6, tempo=60)
        self.token = ""

    def abrir(self) -> str:
        st, _, corpo = self.s.pedir(self.url)
        texto = corpo.decode("utf-8", "replace")
        if st == 406 or "Mod_Security" in texto:
            raise SemConsulta(f"o portal recusa a consulta (Mod_Security, {st}) em {self.url}")
        if st >= 400:
            raise ConnectionError(f"{self.url}: {st}")
        m = re.search(r'name="csrf-token"\s+content="([^"]+)"', texto)
        if not m or not opcoes(texto, "cargo"):
            raise SemConsulta(f"{self.url} não tem a tabela de salários e subsídios")
        self.token = m.group(1)
        return texto

    def lista(self, cargo: str, ano: int, mes: int) -> list[dict]:
        q = urlencode({"draw": 1, "start": 0, "length": 100, "servidor": "", "cargo": cargo, "mes": f"{mes:02d}",
                       "ano": ano})
        st, _, corpo = self.s.pedir(f"{self.url}?{q}", cabecalhos={"X-Requested-With": "XMLHttpRequest",
                                                                   "Accept": "application/json"})
        if st >= 400:
            raise ConnectionError(f"{self.url} (lista): {st}")
        return json.loads(corpo).get("data") or []

    def detalhe(self, codigo: str) -> dict:
        st, _, corpo = self.s.pedir(f"{self.url}/{codigo}", form={},
                                    cabecalhos={"X-Requested-With": "XMLHttpRequest", "X-CSRF-TOKEN": self.token,
                                                "Accept": "application/json"})
        if st >= 400:
            raise ConnectionError(f"{self.url}/<código> (detalhe): {st}")
        r = json.loads(corpo)
        return (r[0] if isinstance(r, list) and r else r) or {}


def coletar(orgao: dict, meses: int, p: Portal | None = None, hoje=None) -> tuple:
    p = p or Portal(orgao["link"])
    pagina = p.abrir()
    quero = DO_ORGAO[orgao["orgao"]]
    cargos = [(v, r) for v, r in opcoes(pagina, "cargo") if v and mandato(r) in quero]
    if not cargos:
        raise SemConsulta("a lista de cargos do portal não tem " + " nem ".join(sorted(quero))
                          + " (agentes políticos fora da consulta)")
    anos = {int(v) for v, _ in opcoes(pagina, "ano") if v.isdigit()}

    def buscar(ano: int, mes: int):
        if anos and ano not in anos:
            return []
        out = []
        for codigo_cargo, _ in cargos:
            for r in p.lista(codigo_cargo, ano, mes):
                # só a folha do mês (parcela 000) e só o mês pedido
                if str(r.get("parcela") or "000") != "000":
                    continue
                if (str(r.get("ano")), str(r.get("mes")).zfill(2)) != (str(ano), f"{mes:02d}"):
                    continue
                cod = codigo_detalhe(r.get("detalhar"))
                d = p.detalhe(cod) if cod else {}
                out.append({"nome": r.get("nome"), "cargo": r.get("cargo"), "bruto": num(d.get("valor_bruto")),
                            "liquido": num(r.get("valor_liquido") or d.get("valor_liquido")),
                            "situacao": (d.get("situacao") or "").strip()})
        return out

    linhas, resumo = percorrer(orgao, EMPRESA, p.url, meses, buscar, hoje=hoje)
    resumo["cargos"] = resumo["cargos"] or "; ".join(sorted(r for _, r in cargos))
    return linhas, resumo
