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

Bloqueio: o nginx da Núcleo Gov responde 403 a qualquer User-Agent que não seja de navegador, inclusive o `comum.UA`
(não é o IP: daqui, de IP brasileiro, o Chrome abre normal). Fingir ser navegador seria contornar a proteção do site,
então o robô usa o UA honesto do comum (decisão de 04/12/2026).

Caminho direto pela Megasoft: quando a Núcleo Gov recusa, o robô tenta o portal da própria Megasoft, de onde a Núcleo
Gov puxa a folha ("FONTE DOS DADOS" na página): <cidade>.megasofttransparencia.com.br para a prefeitura e
camara<cidade> para a Câmara. A configuração do portal (`/api/configuracao/carregamento-inicial`, sem login) confirma
cidade, UF e se é prefeitura ou Câmara, e traz o token público que a página manda a todo visitante; com ele,
`/api/combo/?filtro=CARGO` lista os cargos e `/api/orgaos-e-servidores/servidor/paginado` dá a folha (ano e mês são
obrigatórios). A API, chamada sem o token, pede que se solicite um token ao órgão; o usuário autorizou em 04/12/2026
usar o token que a página entrega. Sem endereço Megasoft que confirme o órgão, fica `sem-consulta` com o motivo do 403.
"""

from __future__ import annotations

import json
import re
from datetime import date
from urllib.parse import urlencode, urlsplit

from ..comum import BUSCA_CARGOS, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("nucleogov",)
PAGINA = 100
MODULOS = {"megasoft": "mgservidores", "servidores_cnt": "servidores_cnt", "servidores_frl": "servidores_frl"}
_AGENTE = re.compile(r"^\s*AGENTE\s+POLITICO\b[^(]*\(\s*([^)]*)\)")
_MENSAL = re.compile(r"MENSAL|NORMAL", re.I)


def eleito(cargo: str) -> str | None:
    """comum.mandato, mais o "AGENTE POLITICO (PREFEITO)" e o "AGENTE POLITICO I (VICE-PREFEITO)" da Megasoft."""
    m = mandato(cargo or "")
    if m:
        return m
    a = _AGENTE.search(sem_acento(cargo or ""))
    return mandato(a.group(1)) if a else None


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


class MegasoftDireto:
    """O portal da Megasoft (<sub>.megasofttransparencia.com.br), com a mesma interface que NucleoGov usa para a folha."""

    def __init__(self, sub: str, http: Http | None = None, hoje: date | None = None):
        self.base = f"https://{sub}.megasofttransparencia.com.br"
        self.http = http or Http()
        self.hoje = hoje or date.today()
        self._token = None

    def fonte(self, modulo: str) -> str:
        return f"{self.base}/orgaos-e-servidores/servidor"

    def config(self) -> dict | None:
        """A configuração pública do portal (None se o endereço não existe). Guarda o token que a página usa."""
        st, corpo = self.http.chamar(self.base + "/api/configuracao/carregamento-inicial")
        if st == 404:
            return None
        if st >= 400:
            raise ConnectionError(f"{self.base}: configuração {st}")
        try:  # alguns endereços redirecionam para a página inicial (HTML): o portal existe, mas sem a API
            cfg = json.loads(corpo or b"null")
        except ValueError:
            return None
        if not isinstance(cfg, dict) or not cfg.get("cidade"):
            return None
        self._token = cfg.get("tokenPortal")
        return cfg

    def get(self, caminho: str, params: dict):
        for tentativa in range(2):
            if not self._token:
                self.config()
            h = {"Authorization": f"Bearer {self._token}", "cliente-integrado": "megasoft-portal-da-transparencia"}
            st, corpo = self.http.chamar(f"{self.base}/api{caminho}?{urlencode(params)}", None, h)
            if st >= 400 and tentativa == 0 and b"token" in corpo:
                self._token = None  # o token venceu: pega outro na configuração
                continue
            if st >= 400:
                raise ConnectionError(f"{self.base}/api{caminho}: {st} {corpo[:100]!r}")
            return json.loads(corpo or b"null")

    def um(self, acao: str, **params):
        if acao == "megasoft/cargos":
            return (self.get("/combo/", {"filtro": "CARGO"}) or {}).get("cargo") or []
        if acao == "megasoft/servidores":
            return self.get("/orgaos-e-servidores/servidor/paginado", params)
        raise ValueError(acao)

    def varios(self, pedidos: dict[str, dict]) -> dict:
        return {k: self.um(**p) for k, p in pedidos.items()}  # um de cada vez, com a pausa do Http

    def ultimo_megasoft(self) -> tuple[int, int] | None:
        """A API exige ano e mês: volta do mês atual até achar um mês com folha paga."""
        for ano, mes in _antes(self.hoje.year, self.hoje.month, 4):
            r = self.um("megasoft/servidores", ano=str(ano), mes=f"{mes:02d}", pagina=1, tamanhoDaPagina=5) or {}
            if any(x.get("situacaoPagamento") == "PAGO" for x in r.get("registros") or []):
                return ano, mes
        return None


def _slug(municipio: str) -> str:
    return re.sub(r"[^a-z0-9]", "", sem_acento(municipio).lower())


def achar_megasoft(orgao: dict, http: Http | None = None) -> MegasoftDireto | None:
    """O portal Megasoft do órgão, confirmado pela configuração (cidade, UF, prefeitura ou Câmara)."""
    s = _slug(orgao["municipio"])
    camara = orgao["orgao"] == "camara"
    subs = ["camara" + s, "cm" + s, s] if camara else [s, "cidadede" + s, "prefeitura" + s]
    for sub in subs:
        m = MegasoftDireto(sub, http)
        cfg = m.config()
        if not cfg:
            continue
        titulo = sem_acento(cfg.get("tituloDoTopo") or "")
        cidade = re.sub(r"\s*-\s*[A-Za-z]{2}\s*$", "", cfg.get("cidade") or "")  # "ADELÂNDIA - GO"
        if (_slug(cidade) == s and (cfg.get("uf") or "").upper() == orgao["uf"]
                and ("CAMARA" in titulo) == camara and ("CAMARA" in titulo or "PREFEITURA" in titulo)):
            return m
    return None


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


def _megasoft(ng, meses: int, cargos: list[dict]):
    codigos = [c["value"] for c in cargos if eleito(c.get("label", ""))]
    ultimo = ng.ultimo_megasoft()
    if not ultimo:
        raise SemConsulta("megasoft: nenhum mês com folha paga")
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
        ultimo, por_mes = _megasoft(ng, meses, primeira)
    else:
        ultimo, por_mes = _cnt_frl(ng, meses, modulo, primeira)
    hoje = date.today().isoformat()
    fonte = ng.fonte(modulo)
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
