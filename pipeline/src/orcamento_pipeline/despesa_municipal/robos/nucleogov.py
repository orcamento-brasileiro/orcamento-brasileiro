"""Robô de despesa da Núcleo Gov (portais acessoainformacao.<cidade>.<uf>.gov.br), quase todos em Goiás.

O portal é da Núcleo Gov, mas a despesa vem do sistema de contabilidade da prefeitura, por um módulo do portal. A
página inicial liga para o módulo em uso (visto em 16/12/2026 em 253 prefeituras; ver
docs/levantamento-fonte-recurso-portais.md):

- `mgdespesas` (Megasoft): `megasoft/empenhos` aceita {dataInicial, dataFinal (dd/mm/aaaa), pagina,
  tamanhoDaPagina (até 1000)} e, sem `codigoDoOrgao`, devolve os empenhos de todos os órgãos da cidade (prefeitura,
  fundos, Câmara, autarquias). Cada empenho traz `cnpjENomeDoFornecedor` ("13.369.492/0001-39/NOME"; o CPF da
  pessoa física vem inteiro, e é jogado fora aqui), empenhado, liquidado e pago (com as anulações), `tituloDaFonte`
  ("1.81.000 - Emendas Parlamentares Individuais"), natureza, modalidade de licitação e histórico. Um ano de uma
  cidade pequena: ~7 pedidos.
- `cntdespesas` (Centi): `centi/empenhos` aceita {data_inicio, data_fim (dd/mm/aaaa)} e devolve o período de uma
  vez, sem paginação: o robô pede mês a mês e divide ao meio o mês que vier vazio (ver _centi_periodo). Traz
  `CpfCnpjCredor` (CPF já mascarado), `FonteRecurso` ("1.00 - Recursos Ordinários") e `DestinacaoRecurso`
  ("000 - ..."), que juntos dão o código no formato do TCM-GO.
- `sgdespesas` (as cidades grandes: Anápolis, Aparecida de Goiânia, Formosa...): `sgdespesas/listar` devolve os
  MOVIMENTOS (empenho, liquidação, pagamento, cada um na sua data) sem a fonte, mas aceita o filtro `fonte` com o
  id de `sgdespesas/fontes` ("180.000", "137.000"...). O robô lê só as fontes de emenda, uma por vez, com
  {fonte, periodo_inicial, periodo_final (aaaa-mm-dd), limit "início, tamanho"}, e soma os movimentos do ano por
  empenho. Aqui o pago é o que saiu no ano (inclusive de empenho de ano anterior), e o resto da despesa da cidade
  fica de fora (o estado diz "só emendas").

Tudo vai por POST <portal>/api com {"multi_request": true, "params": "<JSON>"}, sem captcha e sem login, como na
folha (robos/nucleogov.py da folha municipal). O nginx recusa (403) User-Agent que não seja de navegador; o
comum.Http da folha já manda o de navegador.

A data é a do empenho: o pago é o que saiu daquele empenho até hoje. Os restos a pagar de anos anteriores, pagos no
ano, ficam no arquivo do ano em que foram empenhados.
"""

from __future__ import annotations

import calendar
import json
import re
from datetime import date, timedelta
from urllib.parse import urlsplit

from ..comum import (Despesa, Http, SemConsulta, credor, data_iso, ehemenda, historico_limpo, numero, origem,
                     sem_acento)
from ..comum import FONTES

EMPRESAS = ("nucleogov",)
MODULOS = ("mgdespesas", "cntdespesas", "sgdespesas")
PAGINA = 1000
_RE_MODULO = re.compile(r"cidadao/transparencia/(mgdespesas|cntdespesas|sgdespesas)\b")
# "13.369.492/0001-39/NOME" ou "<CPF>/NOME" (o CPF vem inteiro): o documento tem barra, então o corte é depois dele
_RE_DOC_NOME = re.compile(r"^\s*(\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}|[\dxX*]{3}\.?[\dxX*]{3}\.?[\dxX*]{3}-?[\dxX*]{2})"
                          r"\s*/\s*(.*)$", re.S)


def base_do_link(link: str) -> str:
    p = urlsplit((link or "").strip())
    if not p.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"https://{p.netloc}"


class Portal:
    def __init__(self, base: str, http: Http | None = None):
        self.base = base
        self.http = http or Http(pausa=1.5, tempo=90)

    def api(self, acao: str, **params):
        st, corpo = self.http.chamar(self.base + "/api",
                                     {"multi_request": True, "params": json.dumps({"a": {"acao": acao, **params}})})
        if st == 403:
            raise ConnectionError("o portal recusou a visita (403)")
        if st >= 400:
            raise ConnectionError(f"{self.base}/api: {st} {corpo[:80]!r}")
        try:
            return (json.loads(corpo or b"null") or {}).get("a")
        except (ValueError, AttributeError):
            raise SemConsulta(f"{self.base}/api não é a API da Núcleo Gov (resposta não é JSON)") from None

    def modulo(self) -> str:
        """O módulo de despesa que a página inicial liga (o primeiro que aparecer, na ordem de MODULOS)."""
        st, html = self.http.chamar(self.base + "/", None, {"Accept": "text/html,*/*"})
        if st >= 400:
            raise ConnectionError(f"{self.base}/: {st}")
        achados = set(_RE_MODULO.findall(html.decode("utf-8", "replace")))
        for m in MODULOS:
            if m in achados:
                return m
        raise SemConsulta("a página inicial não liga para um módulo de despesa conhecido")


def _fonte_dividida(titulo: str) -> tuple[str, str]:
    """"1.81.000 - Emendas Parlamentares Individuais" -> ("1.81.000", "Emendas Parlamentares Individuais")."""
    cod, _, desc = (titulo or "").partition(" - ")
    return (cod.strip(), desc.strip()) if desc else ("", (titulo or "").strip())


def linha_megasoft(r: dict, orgao: dict, consulta: str) -> Despesa:
    m = _RE_DOC_NOME.match(r.get("cnpjENomeDoFornecedor") or "")
    doc, nome = (m.group(1), m.group(2)) if m else ("", r.get("nomeDoFornecedor") or "")
    tipo, nome, cnpj = credor(doc, nome or r.get("nomeDoFornecedor") or "")
    cod, desc = _fonte_dividida(r.get("tituloDaFonte") or "")
    return Despesa(
        ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
        empresa="nucleogov", unidade=(r.get("codigoENomeDoOrgao") or "").strip(),
        empenho=str(r.get("numeroDoTcm") or r.get("codigo") or ""), data=data_iso(r.get("data") or ""),
        tipo_credor=tipo, credor=nome, cnpj=cnpj,
        empenhado=round(numero(r.get("valorDoEmpenho")) - numero(r.get("valorDaAnulacaoDoEmpenho")), 2),
        liquidado=round(numero(r.get("valorDaLiquidacao")) - numero(r.get("valorDaAnulacaoDaLiquidacao")), 2),
        pago=round(numero(r.get("valorDoPagamento")) - numero(r.get("valorAnulacaoDoPagamento")), 2),
        fonte_codigo=cod, fonte=desc, origem=FONTES[origem(cod, desc)],
        elemento=(r.get("codigoENomeDaNaturezaDespesa") or "").strip(),
        modalidade=(r.get("codigoENomeDaModalidade") or "").strip(),
        historico=historico_limpo(r.get("historico") or "", tipo), consulta=consulta)


def linha_centi(r: dict, orgao: dict, consulta: str) -> Despesa:
    tipo, nome, cnpj = credor(r.get("CpfCnpjCredor") or "", r.get("Fornecedor") or "")
    fonte_cod, fonte_desc = _fonte_dividida(r.get("FonteRecurso") or "")
    dest_cod, dest_desc = _fonte_dividida(r.get("DestinacaoRecurso") or "")
    cod = f"{fonte_cod}.{dest_cod}" if fonte_cod and dest_cod else fonte_cod
    desc = fonte_desc if not dest_cod or dest_cod.strip("0") == "" else f"{fonte_desc} / {dest_desc}"
    return Despesa(
        ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
        empresa="nucleogov", unidade=(r.get("OrgaoGestor") or "").strip(),
        empenho=str(r.get("Numero") or r.get("Id") or ""), data=data_iso(r.get("Data") or ""),
        tipo_credor=tipo, credor=nome, cnpj=cnpj,
        empenhado=round(numero(r.get("ValorEmpenhado")) - numero(r.get("ValorAnulacao")), 2),
        liquidado=numero(r.get("ValorLiquidado")), pago=numero(r.get("ValorPago")),
        fonte_codigo=cod, fonte=desc, origem=FONTES[origem(cod, desc)],
        elemento=(r.get("Elemento") or "").strip(), modalidade=(r.get("LicitacaoModalidade") or "").strip(),
        historico=historico_limpo(r.get("Historico") or "", tipo), consulta=consulta)


def _megasoft(p: Portal, orgao: dict, ano: int) -> list[Despesa]:
    consulta = f"{p.base}/cidadao/transparencia/mgdespesas"
    filtro = {"dataInicial": f"01/01/{ano}", "dataFinal": f"31/12/{ano}", "tamanhoDaPagina": PAGINA}
    out, pagina, total = [], 1, None
    while True:
        r = p.api("megasoft/empenhos", pagina=pagina, **filtro) or {}
        regs = r.get("registros") or []
        total = int(r.get("total") or 0) if total is None else total
        out += [linha_megasoft(x, orgao, consulta) for x in regs]
        if not regs or len(out) >= total:
            break
        pagina += 1
    if total and len(out) < total:
        raise ConnectionError(f"megasoft: vieram {len(out)} de {total} empenhos")
    return out


def _centi_periodo(p: Portal, ini: date, fim: date) -> list[dict]:
    """Os empenhos de ini a fim. Quando o período tem empenhos demais, o Centi devolve a lista VAZIA, sem erro
    (Panamá-GO, abril de 2025: o mês veio vazio e a primeira quinzena veio cheia); então lista vazia num período
    de mais de um dia é dividida ao meio, até o dia."""
    regs = p.api("centi/empenhos", data_inicio=ini.strftime("%d/%m/%Y"), data_fim=fim.strftime("%d/%m/%Y")) or []
    if not isinstance(regs, list):
        raise ConnectionError(f"centi {ini}–{fim}: resposta inesperada {str(regs)[:80]}")
    total = max((int(x.get("TotalRegistros") or 0) for x in regs), default=0)
    if total > len(regs):   # nunca visto: o módulo devolve o período inteiro; se um dia paginar, melhor saber
        raise ConnectionError(f"centi {ini}–{fim}: vieram {len(regs)} de {total} empenhos")
    if regs or ini >= fim:
        return regs
    meio = ini + (fim - ini) // 2
    return _centi_periodo(p, ini, meio) + _centi_periodo(p, meio + timedelta(days=1), fim)


def _centi(p: Portal, orgao: dict, ano: int) -> list[Despesa]:
    consulta = f"{p.base}/cidadao/transparencia/cntdespesas"
    out, hoje = [], date.today()
    for mes in range(1, 13):
        ini = date(ano, mes, 1)
        if ini > hoje:
            break
        fim = min(date(ano, mes, calendar.monthrange(ano, mes)[1]), hoje)
        out += [linha_centi(x, orgao, consulta) for x in _centi_periodo(p, ini, fim)]
    return out


def _sg_movimentos(p: Portal, fonte: str, ano: int) -> list[dict]:
    out, total = [], None
    while total is None or len(out) < total:
        r = p.api("sgdespesas/listar", fonte=fonte, periodo_inicial=f"{ano}-01-01", periodo_final=f"{ano}-12-31",
                  limit=f"{len(out)}, {PAGINA}") or {}
        dados = r.get("dados") or []
        total = int(r.get("total") or 0) if total is None else total
        if not dados:
            break
        out += dados
    if total and len(out) < total:
        raise ConnectionError(f"sgdespesas fonte {fonte}: vieram {len(out)} de {total} movimentos")
    return out


def _sg(p: Portal, orgao: dict, ano: int) -> list[Despesa]:
    """As fontes de emenda, uma por vez: os movimentos do ano somados por empenho."""
    consulta = f"{p.base}/cidadao/transparencia/sgdespesas"
    fontes = [f for f in (p.api("sgdespesas/fontes") or []) if isinstance(f, dict) and f.get("id")]
    out = []
    for f in fontes:
        cod, desc = str(f["id"]), (f.get("valor") or "").strip()
        o = origem(cod, desc)
        if not ehemenda(o):
            continue
        por_empenho: dict[str, dict] = {}
        for m in _sg_movimentos(p, cod, ano):
            e = por_empenho.setdefault(m.get("chave_empenho") or m.get("empenho") or "", {
                "m": m, "empenhado": 0.0, "liquidado": 0.0, "pago": 0.0, "data": m.get("data") or ""})
            mov = sem_acento(m.get("movimento") or "")
            sinal = -1 if "ANULA" in mov or "ESTORNO" in mov else 1
            campo = "pago" if "PAGAMENTO" in mov else "liquidado" if "LIQUIDA" in mov else "empenhado"
            e[campo] += sinal * numero(m.get("valor"))
            if campo == "empenhado" and sinal == 1:
                e["data"] = m.get("data") or e["data"]
        for e in por_empenho.values():
            m = e["m"]
            tipo, nome, cnpj = credor(m.get("cpf_cnpj") or "", m.get("fornecedor") or "")
            out.append(Despesa(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                empresa="nucleogov", unidade=str(m.get("orgao_empenho") or ""), empenho=str(m.get("empenho") or ""),
                data=data_iso(e["data"]), tipo_credor=tipo, credor=nome, cnpj=cnpj,
                empenhado=round(e["empenhado"], 2), liquidado=round(e["liquidado"], 2), pago=round(e["pago"], 2),
                fonte_codigo=cod, fonte=desc, origem=FONTES[o], elemento="",
                modalidade=(m.get("licitacao_label") or "").strip(), historico="", consulta=consulta))
    return out


def coletar(orgao: dict, ano: int, http: Http | None = None) -> tuple[list[Despesa], dict]:
    p = Portal(base_do_link(orgao.get("link") or ""), http)
    mod = p.modulo()
    consulta = f"{p.base}/cidadao/transparencia/{mod}"
    if mod == "sgdespesas":
        return _sg(p, orgao, ano), {"consulta": consulta, "parcial": "só as fontes de emenda"}
    linhas = _megasoft(p, orgao, ano) if mod == "mgdespesas" else _centi(p, orgao, ano)
    return linhas, {"consulta": consulta}
