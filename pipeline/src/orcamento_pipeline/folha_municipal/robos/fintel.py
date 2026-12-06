"""Robô da Fintel (portal2.<cidade>.fintel.com.br): portal da transparência em Vue, hoje só em Paracambi (RJ).

A página `/remuneracaoServidores` (e `/remuneracaoServidores/entidade/<código>`, já com o órgão escolhido) é um
aplicativo Vue sem dados no HTML. Ele chama uma API JSON pública noutro servidor, cujo nome está no código do
aplicativo (`/assets/index-<hash>.js`: `us="gestao.paracambi.ccanet.com.br"`, com `https://<us>/api/<rota>`):
- `GET transparencia/listarEntidades`: os órgãos (cod_entidade, nom_entidade): a Câmara e a prefeitura (e fundos);
- `GET transparencia/listarExercicio/<entidade>` e `transparencia/listarMeses/<ano>`: os anos e meses;
- `POST transparencia/remuneracaoServidores` (formulário: entidade, exercicio, mes) devolve a folha do mês inteira,
  sem paginação: nom_cgm (nome), descricao_cargo, provento (bruto), total_desconto e liquido.
Sem captcha nem login.

O cargo vem sempre "-": o robô reconhece os eleitos pelo nome, comparando com os eleitos de 2024 do TSE
(`comum.eleitos_2024`). O nome pode vir abreviado ("GUILHERME PROVENCANO DOS R LEAL"): vale a regra de
`recife.nome_compativel` (mesmas palavras; uma letra só vale pela palavra que ela abrevia). O cargo guardado diz de
onde veio: "VEREADOR (pelo nome, TSE 2024)". Ficam de fora o suplente que assumiu e quem mudou de nome.
Na prefeitura só entram prefeito e vice; um vereador que aparece na folha da prefeitura (licenciado para secretaria)
fica de fora, e na Câmara só entram os vereadores.
"""

from __future__ import annotations

import json
import re
from datetime import date
from urllib.parse import urlsplit

from ..comum import SemConsulta, eleitos_2024, sem_acento
from ._mensal import Sessao, num, percorrer
from .recife import nome_compativel

EMPRESAS = ("outra:fintel.com.br",)
EMPRESA = "fintel"
_API = re.compile(r'VITE_PSSWD,\w+="([a-z0-9.\-]+)"')
_ENTIDADE = re.compile(r"/entidade/(\d+)")


def portal(link: str) -> str:
    p = urlsplit((link or "").strip())
    if not p.netloc.endswith("fintel.com.br"):
        raise SemConsulta(f"link fora da Fintel: {link}")
    return f"https://{p.netloc}"


def host_da_api(js: str) -> str:
    m = _API.search(js) or re.search(r'"([a-z0-9.\-]+\.ccanet\.com\.br)"', js)
    if not m:
        raise SemConsulta("o aplicativo da Fintel não diz o endereço da API")
    return m.group(1)


def escolher_entidade(entidades: list[dict], orgao: str, do_link: str | None) -> dict:
    if do_link:
        for e in entidades:
            if str(e.get("cod_entidade")) == do_link:
                return e
    quer = re.compile(r"CAMARA|LEGISLATIV" if orgao == "camara" else r"^PREFEITURA|^MUNICIPIO")
    achou = [e for e in entidades if quer.search(sem_acento(e.get("nom_entidade") or "").strip())]
    if not achou:
        raise SemConsulta(f"a lista de entidades do portal não tem a {orgao}")
    return achou[0]


def cargo_pelo_nome(nome: str, eleitos: list[tuple[str, str]], quero: set[str]) -> str:
    for cargo, n in eleitos:
        if cargo in quero and nome_compativel(nome, n):
            return f"{cargo} (pelo nome, TSE 2024)"
    return ""


class Fintel:
    def __init__(self, link: str, s: Sessao | None = None):
        self.portal = portal(link)
        self.s = s or Sessao(tempo=60)
        self._api = ""

    def api(self) -> str:
        if not self._api:
            pagina = self.s.texto(self.portal + "/remuneracaoServidores")
            m = re.search(r'src="(/assets/index-[^"]+\.js)"', pagina)
            if not m:
                raise SemConsulta(f"{self.portal} não carrega o aplicativo da Fintel")
            self._api = f"https://{host_da_api(self.s.texto(self.portal + m.group(1)))}/api/transparencia/"
        return self._api

    def dados(self, rota: str, form: dict | None = None):
        r = json.loads(self.s.texto(self.api() + rota, form) or "null") or {}
        return r.get("data") or []

    def entidades(self) -> list[dict]:
        return self.dados("listarEntidades")

    def folha(self, entidade: str, ano: int, mes: int) -> list[dict]:
        return self.dados("remuneracaoServidores", {"entidade": entidade, "exercicio": ano, "mes": f"{mes:02d}"})


def coletar(orgao: dict, meses: int, f: Fintel | None = None, eleitos: list | None = None,
            hoje: date | None = None) -> tuple:
    f = f or Fintel(orgao["link"])
    m = _ENTIDADE.search(orgao.get("link") or "")
    ent = escolher_entidade(f.entidades(), orgao["orgao"], m.group(1) if m else None)
    cod = str(ent["cod_entidade"])
    quero = {"PREFEITO", "VICE-PREFEITO"} if orgao["orgao"] == "prefeitura" else {"VEREADOR"}
    eleitos = eleitos if eleitos is not None else eleitos_2024(orgao["uf"], orgao["municipio"])
    if not [c for c, _ in eleitos if c in quero]:
        raise SemConsulta("a folha não diz o cargo, e não há eleitos de 2024 do TSE para achar pelo nome")
    anos = {int(x["exercicio"]) for x in f.dados(f"listarExercicio/{cod}") if str(x.get("exercicio")).isdigit()}

    def buscar(ano: int, mes: int):
        if ano not in anos:
            return []
        return [{"nome": x.get("nom_cgm"), "cargo": cargo_pelo_nome(x.get("nom_cgm") or "", eleitos, quero),
                 "bruto": num(x.get("provento")), "liquido": num(x.get("liquido"))}
                for x in f.folha(cod, ano, mes)]

    fonte = f"{f.portal}/remuneracaoServidores/entidade/{cod}"
    linhas, resumo = percorrer(orgao, EMPRESA, fonte, meses, buscar, hoje=hoje)
    return linhas, {**resumo, "consulta": f"API {f.api()} ({ent.get('nom_entidade')}); {resumo['consulta']}"}
