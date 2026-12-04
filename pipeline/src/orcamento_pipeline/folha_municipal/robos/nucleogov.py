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

Tudo vai por POST <portal>/api com {"multi_request": true, "params": "<JSON com um ou mais pedidos>"}; vários pedidos
podem ir na mesma chamada. Sem captcha e sem login. Fica de fora a "folha" que é só um link para outro sistema
(municipioonline, fenix...) e o módulo Unidata (1 Câmara): esses viram `sem-consulta`.

Guarda uma linha por pessoa e mês: a folha mensal (as outras folhas, como auxílio e 13º, ficam de fora). O CPF que a
API devolve (mascarado) nunca é lido.

Identificação de navegador: o nginx da Núcleo Gov responde 403 a qualquer User-Agent que não seja de navegador,
inclusive o `comum.UA` (o IP brasileiro passa; o Chrome abre normal). O usuário autorizou em 04/12/2026 usar um
User-Agent de navegador só neste robô. O resto não muda: pausa do comum.Http, `--paralelo 4` no máximo, só eleitos,
sem CPF, sem captcha nem login.
"""

from __future__ import annotations

import json
import re
from datetime import date
from urllib.parse import urlsplit

from ..comum import BUSCA_CARGOS, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("nucleogov",)
PAGINA = 100
MODULOS = {"megasoft": "mgservidores", "servidores_cnt": "servidores_cnt", "servidores_frl": "servidores_frl"}
_AGENTE = re.compile(r"^\s*AGENTE\s+POLITICO\b[^(]*\(\s*([^)]*)\)")
_MENSAL = re.compile(r"MENSAL|NORMAL", re.I)
# Só neste robô (ver a docstring): o portal recusa qualquer outra identificação.
UA_NAVEGADOR = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36")


def eleito(cargo: str) -> str | None:
    """comum.mandato, mais o "AGENTE POLITICO (PREFEITO)" e o "AGENTE POLITICO I (VICE-PREFEITO)" da Megasoft."""
    m = mandato(cargo or "")
    if m:
        return m
    a = _AGENTE.search(sem_acento(cargo or ""))
    return mandato(a.group(1)) if a else None


class NucleoGov:
    def __init__(self, base: str, http: Http | None = None):
        self.base = base.rstrip("/")
        self.http = http or Http()

    def varios(self, pedidos: dict[str, dict]) -> dict:
        """Manda vários pedidos numa chamada só; devolve {chave: resposta}."""
        st, corpo = self.http.chamar(self.base + "/api", {"multi_request": True, "params": json.dumps(pedidos)},
                                     {"User-Agent": UA_NAVEGADOR})
        if st == 403:  # o nginx da Núcleo Gov recusa quem não se apresenta como navegador (o IP brasileiro passa)
            raise ConnectionError(f"403: o portal recusa visita automática (user-agent) ({self.base}/api)")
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


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("R$", "").strip()
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def _antes(ano: int, mes: int, n: int) -> list[tuple[int, int]]:
    """Os n meses até (ano, mes), do mais novo ao mais velho."""
    out = []
    for _ in range(n):
        out.append((ano, mes))
        ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
    return out


# --- cada módulo devolve (último mês, {mês: [linhas cruas]}), pedindo só os cargos de mandato ---


def _megasoft(ng: NucleoGov, meses: int, cargos: list[dict]):
    codigos = [c["value"] for c in cargos if eleito(c.get("label", ""))]
    ult = ng.um("megasoft/servidores", pagina=1, tamanhoDaPagina=1) or {}
    if not ult.get("ano"):
        raise SemConsulta("megasoft: a API não diz o último mês")
    ultimo = (int(ult["ano"]), int(ult["mes"]))
    por_mes = {}
    for ano, mes in _antes(*ultimo, meses) if codigos else []:
        pedidos = {f"c{c}": {"acao": "megasoft/servidores", "ano": str(ano), "mes": f"{mes:02d}",
                             "codigoDoCargo": c, "pagina": 1, "tamanhoDaPagina": PAGINA} for c in codigos}
        resp = ng.varios(pedidos)
        regs = []
        for k, ped in pedidos.items():
            r = resp.get(k) or {}
            regs += r.get("registros") or []
            pagina = 1
            while len(r.get("registros") or []) == PAGINA and pagina * PAGINA < int(r.get("total") or 0):
                pagina += 1
                r = ng.um("megasoft/servidores", **{**{x: y for x, y in ped.items() if x != "acao"}, "pagina": pagina}) or {}
                regs += r.get("registros") or []
        por_mes[(ano, mes)] = [{"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": x.get("proventos"),
                                "liquido": x.get("totalLiquido"), "situacao": x.get("situacao") or "",
                                "pago": x.get("situacaoPagamento") or "", "folha": "", "id": x.get("matricula")}
                               for x in regs]
    return ultimo, por_mes


def _cnt_frl(ng: NucleoGov, meses: int, modulo: str, ult: dict):
    if modulo == "servidores_frl":
        lista = ng.um("servidores_frl/listarCargos") or []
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
                chave = (x.get("matricula"), x.get("nome"), x.get("cargo"), x.get("tipo_folha"))
                if chave not in vistos:
                    vistos.add(chave)
                    regs.append(x)
        por_mes[(ano, mes)] = [{"nome": x.get("nome"), "cargo": x.get("cargo") or "", "bruto": x.get("total_proventos"),
                                "liquido": x.get("total_liquido"),
                                "situacao": x.get("situacao") or x.get("vinculo") or "", "pago": "",
                                "folha": x.get("tipo_folha") or "", "id": x.get("matricula")} for x in regs]
    return ultimo, por_mes


def achar_modulo(ng: NucleoGov) -> tuple[str, object]:
    """Qual módulo de folha tem dados neste portal: (nome, o que a pergunta devolveu)."""
    r = ng.varios({"mg": {"acao": "megasoft/cargos"},
                   "cnt": {"acao": "servidores_cnt/listar", "limit": "0, 1"},
                   "frl": {"acao": "servidores_frl/listar", "limit": "0, 1"}})
    if isinstance(r.get("mg"), list) and r["mg"]:
        return "megasoft", r["mg"]
    for chave, modulo in (("cnt", "servidores_cnt"), ("frl", "servidores_frl")):
        x = r.get(chave)
        if isinstance(x, dict) and int(x.get("total") or 0) > 0:
            return modulo, x
    raise SemConsulta("a API do portal não tem folha (nem Megasoft, nem servidores_cnt, nem servidores_frl); "
                      "a folha deve estar em outro sistema")


def coletar(orgao: dict, meses: int, ng: NucleoGov | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    ng = ng or NucleoGov(base_do_link(orgao["link"]))
    modulo, primeira = achar_modulo(ng)
    if modulo == "megasoft":
        ultimo, por_mes = _megasoft(ng, meses, primeira)
    else:
        ultimo, por_mes = _cnt_frl(ng, meses, modulo, primeira)
    hoje = date.today().isoformat()
    fonte = f"{ng.base}/cidadao/transparencia/{MODULOS[modulo]}"
    out = []
    for (ano, mes), regs in sorted(por_mes.items(), reverse=True):
        # uma linha por pessoa: a folha mensal (ou a única, quando o módulo não diz o tipo)
        grupos: dict[tuple, list[dict]] = {}
        for r in regs:
            if eleito(r["cargo"] or "") and _num(r["bruto"]) is not None and r["pago"].upper() != "NÃO PAGO":
                grupos.setdefault((r["id"], (r["nome"] or "").strip(), r["cargo"].strip()), []).append(r)
        for (_, nome, cargo), rs in grupos.items():
            mensal = [r for r in rs if not r["folha"] or _MENSAL.search(r["folha"])]
            if not mensal:
                continue
            liq = [_num(r["liquido"]) for r in mensal]
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="nucleogov", mandato=eleito(cargo),
                nome=nome, cargo=cargo, competencia=f"{ano}-{mes:02d}",
                bruto=round(sum(_num(r["bruto"]) for r in mensal), 2),
                liquido=round(sum(liq), 2) if all(v is not None for v in liq) else None,
                situacao=mensal[0]["situacao"], fonte=fonte, coletado_em=hoje))
    com_dados = sorted({x.competencia for x in out}, reverse=True)
    resumo = {"consulta": modulo, "ultimo_mes": f"{ultimo[0]}-{ultimo[1]:02d}",
              "meses_publicados": len(com_dados), "cargos": "; ".join(sorted({x.cargo for x in out}))}
    return out, resumo
