"""Robô da Núcleo Gov (portais acessoainformacao.<cidade>.go.gov.br / .go.leg.br), quase todos em Goiás e Tocantins.

O portal é da Núcleo Gov, mas a folha vem do sistema de folha da prefeitura ou da Câmara, por um módulo do portal.
Os links do PNTP apontam para vários módulos (mgservidores, sgservidores, servidores_cnt, servidores_sgp...), e o
portal redireciona os antigos para o que está em uso. Por isso o robô pergunta à API qual módulo tem dados:

- `megasoft` (link mgservidores/sgservidores): `megasoft/cargos` lista os cargos com código; `megasoft/servidores`
  aceita {ano, mes, codigoDoCargo, pagina, tamanhoDaPagina}. Sem ano e mês, devolve o último mês publicado. Meses
  ainda sem folha voltam com situacaoPagamento "NÃO PAGO" e sem valor.
- `servidores_cnt` (link servidores_cnt/servidores_sgp): `servidores_cnt/listar` aceita {ano, mes, cargo (trecho do
  nome), limit "início, tamanho"} e devolve o `ultimoMes`. Há uma linha por folha (MENSAL, AUXILIO ALIMENTAÇÃO...).
- `servidores_frl` (Fiorilli): igual ao cnt, com `servidores_frl/listarCargos`. Folhas "Folha Mensal", 13º...
- `sgservidores` (link "folhas"/sgservidores; achado em 05/12/2026 em Anápolis, Aparecida de Goiânia, Palmas...):
  `sgservidores/cargos` lista os cargos ({id, valor}); `sgservidores/listar` aceita {ano, mes, cargo (o id exato),
  limit} e devolve o `ultimoMes`. Valores em `proventos` e `liquido`; a folha em `tipo` ("Folha Normal"...).

Tudo vai por POST <portal>/api com {"multi_request": true, "params": "<JSON com um ou mais pedidos>"}; vários pedidos
podem ir na mesma chamada. Sem captcha e sem login. Fica de fora a "folha" que é só um link para outro sistema
(municipioonline, fenix...) e o módulo Unidata (1 Câmara): esses viram `sem-consulta`.

Guarda uma linha por pessoa e mês: a folha mensal (as outras folhas, como auxílio e 13º, ficam de fora). O CPF que a
API devolve (mascarado) nunca é lido.

Bloqueio: o nginx da Núcleo Gov responde 403 a qualquer User-Agent que não seja de navegador, inclusive o `comum.UA`
(não é o IP: daqui, de IP brasileiro, o Chrome abre normal). Fingir ser navegador seria contornar a proteção do site,
então o robô usa o UA honesto do comum (decisão de 04/12/2026).

Caminho direto pela Megasoft: quando a Núcleo Gov recusa, o robô tenta o portal da própria Megasoft, de onde a Núcleo
Gov puxa a folha ("FONTE DOS DADOS" na página), com o cliente de `robos/megasoft.py` (ver lá o token público e a
confirmação do órgão): <cidade>.megasofttransparencia.com.br para a prefeitura e camara<cidade> para a Câmara. Sem
portal Megasoft que confirme o órgão, fica `sem-consulta` com o motivo do 403.
"""

from __future__ import annotations

import json
from urllib.parse import urlsplit

from ..comum import BUSCA_CARGOS, Http, Linha, SemConsulta
from .megasoft import PAGINA, _antes, achar_por_nome, eleito, ler_folha, montar
from .megasoft import Megasoft as MegasoftDireto  # noqa: F401  (nome antigo, usado nos testes)

achar_megasoft = achar_por_nome

EMPRESAS = ("nucleogov",)
MODULOS = {"megasoft": "mgservidores", "servidores_cnt": "servidores_cnt", "servidores_frl": "servidores_frl",
           "sgservidores": "sgservidores"}


class Recusado(SemConsulta):
    """O portal da Núcleo Gov recusou o robô (403)."""


class NucleoGov:
    def __init__(self, base: str, http: Http | None = None):
        self.base = base.rstrip("/")
        self.http = http or Http()

    def fonte(self, modulo: str) -> str:
        return f"{self.base}/cidadao/transparencia/{MODULOS[modulo]}"

    def ultimo_megasoft(self) -> tuple[int, int] | None:
        ult = self.um("megasoft/servidores", pagina=1, tamanhoDaPagina=1) or {}
        return (int(ult["ano"]), int(ult["mes"])) if ult.get("ano") else None

    def varios(self, pedidos: dict[str, dict]) -> dict:
        """Manda vários pedidos numa chamada só; devolve {chave: resposta}."""
        st, corpo = self.http.chamar(self.base + "/api", {"multi_request": True, "params": json.dumps(pedidos)})
        if st == 403:  # o nginx da Núcleo Gov recusa quem não se apresenta como navegador (o IP brasileiro passa)
            raise Recusado("o portal recusa visitas automáticas (403 por user-agent)")
        if st == 404:  # o link do PNTP aponta para o site da cidade, não para o portal acessoainformacao.*
            raise SemConsulta(f"{self.base} não tem a API da Núcleo Gov (404); o link não é do portal de transparência")
        if st >= 400:
            raise ConnectionError(f"{self.base}/api: {st} {corpo[:80]!r}")
        try:
            r = json.loads(corpo or b"null")
        except ValueError:
            raise SemConsulta(f"{self.base}/api não é a API da Núcleo Gov (resposta não é JSON)") from None
        return r if isinstance(r, dict) else {}

    def um(self, acao: str, **params):
        return self.varios({"a": {"acao": acao, **params}}).get("a")


def base_do_link(link: str) -> str:
    p = urlsplit((link or "").strip())
    if not p.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"https://{p.netloc}"


# --- cada módulo devolve (último mês, {mês: [linhas cruas]}), pedindo só os cargos de mandato ---


def _cnt_frl(ng: NucleoGov, meses: int, modulo: str, ult: dict):
    if modulo in ("servidores_frl", "sgservidores"):  # a lista de cargos dá o id exato de cada cargo de mandato
        lista = ng.um("servidores_frl/listarCargos" if modulo == "servidores_frl" else "sgservidores/cargos") or []
        termos = sorted({c.get("id") for c in lista if isinstance(c, dict) and eleito(c.get("valor") or "")})
    else:
        termos = BUSCA_CARGOS  # busca por trecho do nome do cargo
    um = ult.get("ultimoMes") or {}
    if not um.get("ano"):
        raise SemConsulta(f"{modulo}: a API não diz o último mês")
    ultimo = (int(um["ano"]), int(um["mes"]))
    por_mes = {}
    for ano, mes in _antes(*ultimo, meses) if termos else []:
        pedidos = {f"t{i}": {"acao": f"{modulo}/listar", "ano": str(ano), "mes": f"{mes:02d}", "cargo": t,
                             "limit": f"0, {PAGINA}"} for i, t in enumerate(termos)}
        resp = ng.varios(pedidos)
        regs, vistos = [], set()
        for k, ped in pedidos.items():
            r = resp.get(k) or {}
            dados, ini = list(r.get("dados") or []), PAGINA
            while len(dados) < int(r.get("total") or 0) and ini < int(r.get("total") or 0):
                mais = (ng.um(f"{modulo}/listar", **{**{x: y for x, y in ped.items() if x != "acao"},
                                                     "limit": f"{ini}, {PAGINA}"}) or {}).get("dados") or []
                if not mais:
                    break
                dados += mais
                ini += PAGINA
            for x in dados:  # o mesmo servidor pode vir em dois termos ("VEREADOR PRESIDENTE")
                chave = (x.get("matricula"), x.get("nome"), x.get("cargo"), x.get("tipo_folha") or x.get("tipo"))
                if chave not in vistos:
                    vistos.add(chave)
                    regs.append(x)
        por_mes[(ano, mes)] = [{"nome": x.get("nome"), "cargo": x.get("cargo") or "",
                                "bruto": x.get("total_proventos", x.get("proventos")),
                                "liquido": x.get("total_liquido", x.get("liquido")),
                                "situacao": x.get("situacao") or x.get("situacao_servidor") or x.get("vinculo") or "",
                                "pago": "", "folha": x.get("tipo_folha") or x.get("tipo") or "",
                                "id": x.get("matricula")} for x in regs]
    return ultimo, por_mes


def achar_modulo(ng: NucleoGov) -> tuple[str, object]:
    """Qual módulo de folha tem dados neste portal: (nome, o que a pergunta devolveu)."""
    r = ng.varios({"mg": {"acao": "megasoft/cargos"},
                   "cnt": {"acao": "servidores_cnt/listar", "limit": "0, 1"},
                   "frl": {"acao": "servidores_frl/listar", "limit": "0, 1"},
                   "sg": {"acao": "sgservidores/listar", "limit": "0, 1"}})
    if isinstance(r.get("mg"), list) and r["mg"]:
        return "megasoft", r["mg"]
    for chave, modulo in (("cnt", "servidores_cnt"), ("frl", "servidores_frl"), ("sg", "sgservidores")):
        x = r.get(chave)
        if isinstance(x, dict) and int(x.get("total") or 0) > 0:
            return modulo, x
    raise SemConsulta("a API do portal não tem folha (nem Megasoft, nem servidores_cnt, servidores_frl ou sgservidores); "
                      "a folha deve estar em outro sistema")


def coletar(orgao: dict, meses: int, ng: NucleoGov | None = None,
            http_megasoft: Http | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    ng = ng or NucleoGov(base_do_link(orgao["link"]))
    try:
        modulo, primeira = achar_modulo(ng)
    except Recusado as recusa:  # a Núcleo Gov recusou: tenta o portal da própria Megasoft
        ng = achar_megasoft(orgao, http_megasoft)
        if not ng:
            raise SemConsulta(f"{recusa}; e não há portal Megasoft que confirme o órgão") from None
        modulo, primeira = "megasoft-direto", ng.um("megasoft/cargos")
    if modulo in ("megasoft", "megasoft-direto"):
        ultimo, por_mes = ler_folha(ng, meses, primeira)
    else:
        ultimo, por_mes = _cnt_frl(ng, meses, modulo, primeira)
    return montar(orgao, "nucleogov", modulo, ultimo, por_mes, ng.fonte(modulo))
