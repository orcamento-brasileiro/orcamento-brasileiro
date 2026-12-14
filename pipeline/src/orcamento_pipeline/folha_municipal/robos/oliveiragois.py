"""Robô do portal da Oliveira Góis Tecnologia (Laravel + Inertia): Câmara de Manacapuru (AM).

A página `/transparencia/recursos-humanos/remuneracao` (vista no navegador em 14/12/2026) traz no atributo `data-page`
o JSON do Inertia: `version`, e em `props` os filtros (`opcoes.anos`, `opcoes.cargos`, `opcoes.tiposFolha`: Normal
"M", Extra "E", Décimo terceiro "D") e a lista do mês em `registros` (paginada como no Laravel, 15 por página:
`current_page`, `last_page`, `data`). Cada linha tem `nome`, `cargo`, `folha` ("Normal", "Extra"...),
`competencia` ("Novembro/2026"), `base`, `vantagens` (o bruto daquela folha), `descontos` e `liquido`. A linha traz
também o CPF: o robô nunca o lê. A exportação (`/export/json`) responde 500, por isso o robô lê a lista:
`GET ...?ano=AAAA&mes=M&cargo=<valor do cargo>&page=N` com os cabeçalhos `X-Inertia: true` e `X-Inertia-Version`
devolve o mesmo JSON da página (`props.registros`).

Barreira: o site responde 403 a quem chega sem o cookie dele, com um cookie novo e uma página que só faz
`window.location.href = "/"`. O navegador guarda o cookie e repete o pedido. Liberado pelo usuário só para a Câmara
de Manacapuru (14/12/2026): o robô guarda o cookie e repete o pedido uma vez, nada além disso. Se vier outra coisa
(captcha, desafio do Cloudflare, Turnstile), levanta `SemConsulta` com o motivo e não tenta resolver.

Bruto e líquido são os da folha "Normal" do mês. A folha "Extra" (R$ 11.000,00 a cada vereador em novembro de 2026)
e o 13º ficam fora do bruto e vão citados na `situacao` com o valor. Pausa de 1,5 s entre pedidos, sem paralelo.
"""

from __future__ import annotations

import html
import json
import re
import urllib.parse

from ..comum import SemConsulta, mandato, sem_acento
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("oliveiragois",)
EMPRESA = "oliveiragois"
CAMINHO = "/transparencia/recursos-humanos/remuneracao"
PAUSA = 1.5
MAX_PAGINAS = 20
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
_DATA_PAGE = re.compile(r'data-page="([^"]*)"')
_REDIRECIONA = re.compile(r"window\.location\.href\s*=", re.I)
_DESAFIO = re.compile(r"captcha|turnstile|cf-chl|challenge-platform|just a moment|cf_chl_opt", re.I)


def raiz(link: str) -> str:
    p = urllib.parse.urlsplit(link or "")
    if not p.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{p.scheme or 'https'}://{p.netloc}"


def competencia(texto) -> tuple[int, int] | None:
    """"Novembro/2026" → (2026, 11)."""
    mes, _, ano = sem_acento(str(texto or "")).strip().upper().partition("/")
    if mes.strip() not in MESES or not ano.strip().isdigit():
        return None
    return int(ano), MESES.index(mes.strip()) + 1


def _pagina_inertia(corpo: str) -> dict | None:
    m = _DATA_PAGE.search(corpo)
    return json.loads(html.unescape(m.group(1))) if m else None


class Portal:
    def __init__(self, link: str, s: Sessao | None = None):
        self.base = raiz(link) + CAMINHO
        self.s = s or Sessao(pausa=PAUSA)
        self.versao: str | None = None
        self.cargos: list[str] = []

    def abrir(self) -> dict:
        """O primeiro GET da página; com a barreira do cookie, repete uma vez com o cookie que ela deu."""
        for tentativa in range(2):
            st, _, corpo = self.s.pedir(self.base)
            texto = corpo.decode("utf-8", "replace")
            pagina = _pagina_inertia(texto) if st == 200 else None
            if pagina:
                self.versao = pagina.get("version")
                opcoes = (pagina.get("props") or {}).get("opcoes") or {}
                self.cargos = [str(c.get("valor")) for c in opcoes.get("cargos") or []
                               if mandato(str(c.get("rotulo") or "")) == "vereador"]
                if not self.cargos:
                    raise SemConsulta("a lista de cargos da página não tem vereador")
                return pagina
            if _DESAFIO.search(texto):
                raise SemConsulta(f"o portal pede um desafio anti-robô (captcha ou verificação interativa, {st}); "
                                  "não resolvido")
            if not (st == 403 and _REDIRECIONA.search(texto)) or tentativa:
                break
        raise SemConsulta(f"a página de remuneração não abriu ({st}) nem depois de repetir o pedido com o cookie "
                          "do portal; nada além disso foi tentado")

    def registros(self, ano: int, mes: int, cargo: str, pagina: int) -> dict:
        q = urllib.parse.urlencode({"ano": ano, "mes": mes, "cargo": cargo, "page": pagina})
        h = {"X-Inertia": "true", "X-Inertia-Version": self.versao or "", "X-Requested-With": "XMLHttpRequest",
             "Accept": "text/html, application/xhtml+xml"}
        for tentativa in range(2):
            st, _, corpo = self.s.pedir(f"{self.base}?{q}", cabecalhos=h)
            if st == 409 and not tentativa:  # versão do Inertia mudou: abre a página de novo e repete
                self.abrir()
                h["X-Inertia-Version"] = self.versao or ""
                continue
            if st != 200:
                if _DESAFIO.search(corpo.decode("utf-8", "replace")):
                    raise SemConsulta("o portal pediu um desafio anti-robô no meio da coleta; não resolvido")
                raise ConnectionError(f"{self.base}?{q}: {st}")
            try:
                d = json.loads(corpo)
            except ValueError:
                raise ConnectionError(f"{self.base}?{q}: resposta não é o JSON do Inertia") from None
            return ((d.get("props") or {}).get("registros")) or {}
        raise ConnectionError(f"{self.base}?{q}: a versão do Inertia mudou duas vezes")

    def mes(self, ano: int, mes: int) -> list[dict]:
        """As linhas cruas do mês (todas as folhas) dos cargos de vereador, sem o CPF."""
        out = []
        for cargo in self.cargos:
            pagina = 1
            while pagina <= MAX_PAGINAS:
                r = self.registros(ano, mes, cargo, pagina)
                for x in r.get("data") or []:
                    out.append({k: x.get(k) for k in ("nome", "cargo", "folha", "competencia", "vantagens",
                                                       "liquido")})
                if pagina >= int(r.get("last_page") or 1):
                    break
                pagina += 1
        return out


def _brl(v: float) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def juntar(linhas: list[dict], ano: int, mes: int) -> list[dict]:
    """Uma linha por pessoa: bruto e líquido da folha Normal; as outras folhas citadas na situação."""
    pessoas: dict[tuple[str, str], dict] = {}
    for x in linhas:
        comp = competencia(x.get("competencia"))
        if comp and comp != (ano, mes):   # mês pedido sem folha: o portal pode mandar outro
            continue
        chave = (str(x.get("nome") or "").strip(), str(x.get("cargo") or "").strip())
        p = pessoas.setdefault(chave, {"nome": chave[0], "cargo": chave[1], "bruto": None, "liquido": None,
                                       "outras": []})
        folha = str(x.get("folha") or "").strip()
        if sem_acento(folha).upper() == "NORMAL":
            p["bruto"] = (p["bruto"] or 0) + (num(x.get("vantagens")) or 0)
            p["liquido"] = (p["liquido"] or 0) + (num(x.get("liquido")) or 0)
        else:
            p["outras"].append(f"folha {folha or 'sem nome'} {_brl(num(x.get('vantagens')) or 0)} fora do bruto")
    out = []
    for p in pessoas.values():
        if p["bruto"] is None:   # só folha extra ou 13º no mês: não é o valor do mês comum
            continue
        out.append({"nome": p["nome"], "cargo": p["cargo"], "bruto": round(p["bruto"], 2),
                    "liquido": round(p["liquido"], 2), "situacao": "; ".join(p["outras"])})
    return out


def coletar(orgao: dict, meses: int, portal: Portal | None = None, hoje=None) -> tuple[list, dict]:
    if orgao.get("orgao") != "camara":
        raise SemConsulta("o robô da Oliveira Góis só está ligado à Câmara de Manacapuru")
    p = portal or Portal(orgao.get("link"))
    pagina = p.abrir()
    anos = {int(a["valor"]) for a in ((pagina.get("props") or {}).get("opcoes") or {}).get("anos") or []
            if str(a.get("valor") or "").isdigit()}

    def buscar(ano: int, mes: int):
        if anos and ano not in anos:
            return []
        return juntar(p.mes(ano, mes), ano, mes)

    return percorrer(orgao, EMPRESA, p.base, meses, buscar, hoje=hoje)
