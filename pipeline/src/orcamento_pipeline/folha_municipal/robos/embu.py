"""Robô do portal da Prefeitura de Embu das Artes (`portaldatransparencia.cidadeembudasartes.sp.gov.br/remuneracao/`).

O portal é um SPA que consulta a remuneração **por nome completo** e devolve só o mês mais recente de cada pessoa. A
consulta é protegida por Cloudflare Turnstile: o `POST /api/transparencia/remuneracao` responde 403
`{"verificacao": true}` até o navegador resolver o widget (action `consulta_publica`) e mandar o token para
`POST /api/verificar-consulta` no cabeçalho `X-Turnstile-Token`; esse POST deixa o cookie `elicitacoes_consulta`, que
libera a consulta seguinte. O sitekey sai de `GET /api/turnstile` (o mesmo em toda a prefeitura).

O robô resolve o Turnstile no CapSolver (`AntiTurnstileTaskProxyless`) e mantém o cookie com uma `Sessao` da stdlib.
Depois pede um nome por vez (os eleitos de 2024 do TSE: prefeito e vice na prefeitura, vereadores na Câmara) e lê
`itens[]`, que traz `nome`, `funcao` ("PREFEITO", "VICE PREFEITO"), `mes`, `ano`, `bruto` e `liquido`. Como o portal
não deixa escolher o mês, a coleta traz o último mês publicado (por isso `meses_publicados` costuma ser 1).
"""

from __future__ import annotations

import json
import os
import time
from datetime import date
from urllib.parse import urlsplit

from ..comum import Linha, SemConsulta, eleitos_2024, mandato
from ._mensal import Sessao, num
from .recife import nome_compativel

EMPRESAS = ("embu",)
# A barreira do portal, para o índice de transparência verificada (comum.BARREIRAS): Cloudflare Turnstile na consulta.
BARREIRA = "captcha"
EMPRESA = "embu"
CAPSOLVER = "https://api.capsolver.com"
ACTION = "consulta_publica"
SITEKEY_PADRAO = "0x4AAAAAAF6V3w51MGFScWPk"
DO_ORGAO = {"prefeitura": {"prefeito", "vice-prefeito"}, "camara": {"vereador"}}


def _json(corpo: bytes):
    try:
        return json.loads(corpo or b"null")
    except ValueError:
        return None


def _capsolver_token(chave: str, url: str, sitekey: str, action: str = ACTION, prazo: int = 180) -> str:
    api = Sessao(pausa=0.0, tempo=60)
    st, _, corpo = api.pedir(f"{CAPSOLVER}/createTask", json_corpo={
        "clientKey": chave,
        "task": {"type": "AntiTurnstileTaskProxyless", "websiteURL": url, "websiteKey": sitekey,
                 "action": action, "metadata": {"action": action}}})
    r = _json(corpo) or {}
    tarefa = r.get("taskId")
    if st >= 400 or not tarefa:
        raise ConnectionError(f"CapSolver não criou a tarefa: {r}")
    limite = time.monotonic() + prazo
    while time.monotonic() < limite:
        time.sleep(3)
        st, _, corpo = api.pedir(f"{CAPSOLVER}/getTaskResult", json_corpo={"clientKey": chave, "taskId": tarefa})
        r = _json(corpo) or {}
        if r.get("status") == "ready":
            token = (r.get("solution") or {}).get("token")
            if token:
                return token
            raise ConnectionError(f"CapSolver não devolveu token: {r}")
        if r.get("status") == "failed":
            raise ConnectionError(f"CapSolver falhou: {r}")
    raise ConnectionError("CapSolver: tempo esgotado esperando o Turnstile")


class Embu:
    def __init__(self, link: str, s: Sessao | None = None):
        u = urlsplit((link or "").strip())
        if not u.netloc:
            raise SemConsulta(f"link sem endereço: {link}")
        self.origem = f"{u.scheme or 'https'}://{u.netloc}"
        self.pagina = link.rstrip("/") + "/"
        self.s = s or Sessao(pausa=0.4, tempo=60)

    def _get_json(self, caminho: str):
        st, _, corpo = self.s.pedir(self.origem + caminho, cabecalhos={"Accept": "application/json"})
        if st >= 400:
            raise ConnectionError(f"{self.origem}{caminho}: {st}")
        return _json(corpo)

    def sitekey(self) -> str:
        return (self._get_json("/api/turnstile") or {}).get("sitekey") or SITEKEY_PADRAO

    def _cabecalhos(self, extra: dict | None = None) -> dict:
        # O servidor recusa o POST sem a origem certa ("Origem inválida").
        h = {"Accept": "application/json", "Origin": self.origem, "Referer": self.pagina}
        return h | (extra or {})

    def liberar(self, chave_capsolver: str) -> None:
        token = _capsolver_token(chave_capsolver, self.pagina, self.sitekey())
        st, _, corpo = self.s.pedir(self.origem + "/api/verificar-consulta", json_corpo={},
                                    cabecalhos=self._cabecalhos({"X-Turnstile-Token": token}))
        if st >= 400:
            raise ConnectionError(f"{self.origem}/api/verificar-consulta: {st} {corpo[:150]!r}")

    def consultar(self, nome: str) -> list[dict]:
        st, _, corpo = self.s.pedir(self.origem + "/api/transparencia/remuneracao",
                                    json_corpo={"nome": nome}, cabecalhos=self._cabecalhos())
        if st == 403:
            raise ConnectionError(f"{self.origem}: 403 na consulta ({corpo[:120]!r})")
        if st >= 400:
            raise ConnectionError(f"{self.origem}: consulta de {nome} respondeu {st}")
        return (_json(corpo) or {}).get("itens") or []


def coletar(orgao: dict, meses: int, e: Embu | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    hoje = hoje or date.today()
    chave = os.environ.get("CAPSOLVER_API_KEY")
    if not chave:
        raise SemConsulta("a consulta de Embu das Artes exige o Cloudflare Turnstile; falta CAPSOLVER_API_KEY")
    e = e or Embu(orgao["link"])
    e.liberar(chave)
    quero = DO_ORGAO[orgao["orgao"]]
    eleitos = [(c, n) for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if mandato(c) in quero]
    if not eleitos:
        raise SemConsulta("não há eleitos de 2024 do TSE para procurar pelo nome")

    itens: dict[tuple[str, str, str], dict] = {}
    for _cargo_tse, nome in eleitos:
        for item in e.consultar(nome):
            funcao = item.get("funcao") or ""
            if not nome_compativel(item.get("nome") or "", nome):
                continue
            m = mandato(funcao)
            if not m or m not in quero:
                continue
            mes, ano = item.get("mes"), item.get("ano")
            if not mes or not ano:
                continue
            comp = f"{int(ano)}-{int(mes):02d}"
            itens[(comp, item.get("nome") or nome, funcao)] = {**item, "mandato": m, "comp": comp}

    if not itens:
        raise SemConsulta(f"o portal de Embu das Artes não devolveu remuneração para {len(eleitos)} eleitos")
    competencias = sorted({k[0] for k in itens}, reverse=True)[:meses]
    out: list[Linha] = []
    cargos: set[str] = set()
    for (comp, nome, funcao), item in sorted(itens.items()):
        if comp not in competencias:
            continue
        cargos.add(funcao)
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
            orgao=orgao["orgao"], empresa=EMPRESA, mandato=item["mandato"], nome=nome, cargo=funcao,
            competencia=comp, bruto=num(item.get("bruto")), liquido=num(item.get("liquido")),
            situacao=item.get("situacao") or "", fonte=e.pagina, coletado_em=hoje.isoformat()))
    return out, {"consulta": f"API {e.origem}/api/transparencia/remuneracao (por nome, Turnstile via CapSolver)",
                 "ultimo_mes": competencias[0], "meses_publicados": len(competencias),
                 "cargos": "; ".join(sorted(cargos))}
