"""Robô do SGRH da Systema Informática (sgrh2.systemainformatica.com.br): três prefeituras de Pernambuco.

A página `/ui/#/relatorio/public/remuneracoes/<órgão>` é um app React que lê uma API JSON pública, sem captcha
nem login (o `<órgão>` é o "tenant", ex.: pmbuenosaires, pmitambe, pmlimoeiro):

- `GET /public/v1/<órgão>/ficha-financeira/ultima-folha-publicada` → `{"data": {"mes": 11, "exercicio": 2026}}`
- `GET /public/v1/<órgão>/ficha-financeira?mes=M&exercicio=A&limit=L&offset=O&filter=<json>` → a folha do mês,
  `{"data": {"count": N, "list": [...]}}`. O filtro é o da tabela da página:
  `{"funcionario.funcionarioDados.cargo.cargoDados.nome": {"$ilike": "PREFEIT"}}` (trecho do cargo).
  Sem nada no filtro a resposta é `error: true` com o código 3000 ("Nenhum resultado encontrado").
  O `count` conta as linhas por rubrica, não as pessoas: a lista acaba antes dele (pagina-se até vir menos que L).

Cada item tem o cargo, a situação funcional (Eletivo, Comissionado...), o tipo de folha (Mensal), o total de
proventos e o líquido. A resposta também traz o CPF (a tela mostra mascarado; a API manda o número inteiro em
`funcionario.pessoa.cpf`): o robô lê só os campos de que precisa e não guarda mais nada.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from datetime import date

from ..comum import BUSCA_CARGOS, Http, Linha, SemConsulta, mandato

EMPRESAS = ("outra:systemainformatica.com.br",)
RAIZ = "https://sgrh2.systemainformatica.com.br"
CAMPO_CARGO = "funcionario.funcionarioDados.cargo.cargoDados.nome"
POR_PAGINA = 100
MESES_VAZIOS = 6   # meses seguidos sem nenhum eleito antes de desistir


def ler_tenant(link: str) -> str:
    """O nome do órgão no SGRH, a partir do link do PNTP (…/relatorio/public/remuneracoes/pmlimoeiro) ou do Portal do
    Servidor do mesmo órgão (…/ui/#/portal-servidor/camaratimbauba: Nazaré da Mata, Taquaritinga do Norte e Timbaúba)."""
    u = urllib.parse.urlsplit((link or "").strip())
    if "systemainformatica.com.br" not in u.netloc:
        raise SemConsulta(f"link fora do SGRH da Systema: {link}")
    m = re.search(r"/(?:relatorio/public/[\w-]+|portal-servidor)/([\w.-]+)", u.fragment or u.path)
    if not m:
        raise SemConsulta(f"link sem o órgão (tenant) do SGRH: {link}")
    return m.group(1)


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return round(float(v), 2)
    except (TypeError, ValueError):
        return None


def _pega(d, caminho: str):
    for k in caminho.split("."):
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def _enxuto(item: dict) -> dict:
    """Só o que o robô usa de um item da folha (o resto, CPF incluído, fica para trás aqui)."""
    return {"matricula": str(_pega(item, "funcionario.matricula") or ""),
            "nome": str(_pega(item, "funcionario.pessoa.pessoaFisicaDados.nome") or "").strip(),
            "cargo": str(_pega(item, CAMPO_CARGO) or "").strip(),
            "vinculo": str(_pega(item, "funcionario.situacaoFuncional.nome") or "").strip(),
            "folha": str(_pega(item, "tipoFolha.nome") or "").strip(),
            "bruto": _num(item.get("totalProventos")), "liquido": _num(item.get("valorLiquido"))}


class Api:
    """A API pública da ficha financeira de um órgão."""

    def __init__(self, tenant: str, http: Http | None = None):
        self.base = f"{RAIZ}/public/v1/{tenant}/ficha-financeira"
        self.http = http or Http(tempo=60)

    def _get(self, url: str) -> dict:
        st, corpo = self.http.chamar(url)
        if st != 200:
            raise ConnectionError(f"{url}: HTTP {st}")
        try:
            return json.loads(corpo)
        except ValueError as e:
            raise ConnectionError(f"{url}: resposta não é JSON") from e

    def ultima_folha(self) -> tuple[int, int] | None:
        d = self._get(self.base + "/ultima-folha-publicada")
        x = d.get("data") if not d.get("error") else None
        if isinstance(x, dict) and x.get("mes") and x.get("exercicio"):
            return int(x["exercicio"]), int(x["mes"])
        return None

    def buscar_cargo(self, ano: int, mes: int, termo: str) -> list[dict]:
        """Os itens da folha do mês cujo cargo contém `termo`, já enxutos."""
        filtro = json.dumps({CAMPO_CARGO: {"$ilike": termo}})
        out, offset = [], 0
        while True:
            q = urllib.parse.urlencode({"mes": mes, "exercicio": ano, "limit": POR_PAGINA, "offset": offset,
                                        "filter": filtro})
            d = self._get(f"{self.base}?{q}")
            if d.get("error"):
                codigos = {m.get("code") for m in d.get("messages") or []}
                if 3000 in codigos:   # "Nenhum resultado encontrado para esses parâmetros!"
                    return out
                raise ConnectionError(f"{self.base}: {[m.get('description') for m in d.get('messages') or []]}")
            lista = (d.get("data") or {}).get("list") or []
            out += [_enxuto(i) for i in lista]
            if len(lista) < POR_PAGINA:
                return out
            offset += len(lista)


def _meses_para_tras(ano: int, mes: int):
    while True:
        yield ano, mes
        ano, mes = (ano, mes - 1) if mes > 1 else (ano - 1, 12)


def coletar(orgao: dict, meses: int, api: Api | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    tenant = ler_tenant(orgao["link"])
    api = api or Api(tenant)
    hoje = hoje or date.today()
    consulta = f"{RAIZ}/ui/#/relatorio/public/remuneracoes/{tenant}"
    inicio = api.ultima_folha() or (hoje.year, hoje.month)
    publicados, vazios = [], 0
    out: list[Linha] = []
    cargos: set[str] = set()
    for ano, mes in _meses_para_tras(*inicio):
        if len(publicados) >= meses or vazios >= MESES_VAZIOS:
            break
        vistos, achados = set(), []
        for termo in BUSCA_CARGOS:
            for r in api.buscar_cargo(ano, mes, termo):
                m = mandato(r["cargo"])
                chave = (r["matricula"], r["nome"], r["folha"])
                # Só a folha mensal: 13º, férias e complementares viriam como uma segunda linha do mesmo mês.
                if not m or chave in vistos or not re.match(r"mensal", r["folha"], re.I):
                    continue
                vistos.add(chave)
                achados.append((m, r))
        if not achados:
            vazios += 1
            continue
        vazios = 0
        publicados.append((ano, mes))
        for m, r in achados:
            cargos.add(r["cargo"])
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="systema", mandato=m,
                nome=r["nome"], cargo=r["cargo"], competencia=f"{ano}-{mes:02d}", bruto=r["bruto"],
                liquido=r["liquido"], situacao=r["vinculo"], fonte=consulta, coletado_em=hoje.isoformat()))
    resumo = {"consulta": consulta, "meses_publicados": len(publicados),
              "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}" if publicados else "",
              "cargos": "; ".join(sorted(cargos))}
    return out, resumo
