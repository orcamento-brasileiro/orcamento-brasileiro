"""Robô da e-Pública (transparencia.e-publica.net/epublica-portal): 70 órgãos no PNTP 2026, quase todos em SC, PR,
RN e PE.

Dois caminhos, conforme o link do PNTP:

1. **Portal e-Pública** (`<host>/epublica-portal/#/<cidade>/portal/...?entidade=N`). É o mesmo programa em
   transparencia.e-publica.net e nos endereços próprios (transparencia.bc.sc.gov.br, transparencia.joinville.sc.gov.br,
   portaltransparencia.itajai.sc.gov.br). A tela "Gestão de pessoal > Servidores" chama uma API JSON, sem login:
   - `GET  rest/<cidade>/gestaoDePessoal/servidores/listAll?ano=A&entidade=N` devolve os filtros: o mês mais novo
     (`listFolha.data`, valor padrão) e as unidades gestoras com o tipo (PREFEITURA, CAMARA, FUNDO...);
   - `POST` no mesmo endereço com `{"pagination": {...}, "searchBean": {"searchProperties": {...}}}` filtra por mês
     e por palavra do cargo ("VEREAD", "PREFEIT") e traz nome, cargo, unidade gestora, vantagens e líquido.
   Sem `entidade` o portal abre a entidade principal (em geral a prefeitura). Muitas vezes a prefeitura e a Câmara
   ficam na mesma entidade: a unidade gestora de tipo CAMARA separa uma da outra.
   O CPF vem mascarado na resposta e nunca é lido.
2. **Site próprio feito pela SIASP** (RN). O PNTP achou a marca e-Pública na página porque a contabilidade é dela,
   mas a folha está no próprio site:
   - versão nova: `/servidores_nominal/export?exp=json&ano=A&mes=MMFN` lista quem recebeu no mês (sem valores) e
     `/recursoshumanos/<matrícula>_<MM>_<AAAA>_FN_` mostra o histórico do ano da pessoa (remuneração e líquido);
   - versão antiga: `recursoshumanos.php?ANO=A&MES=MMFN&funcao=<código do cargo>` já traz os valores na tabela.
   Só a "FOLHA NORMAL" (FN) entra; 13º, adiantamentos e folhas complementares ficam de fora.
   Se o site não for SIASP, mas tiver links para o portal e-Pública, o robô segue pelo caminho 1.

Portais atrás de captcha (Balneário Camboriú usa o WAF da Amazon com desafio) ficam `sem-consulta` até ter navegador real + CapSolver.
"""

from __future__ import annotations

import calendar
import json
import re
from collections import Counter
from datetime import date
from html import unescape
from urllib.parse import urlsplit

from ..comum import Http, Linha, SemConsulta, sem_acento
from ..comum import mandato as _mandato_comum

EMPRESAS = ("e-publica",)   # valores da coluna `empresa` do orgaos.csv que este robô atende

LINK = re.compile(r"(?:h?t?tps?://)?([A-Za-z0-9.-]+\.[a-z]{2,})/epublica-portal/#/([A-Za-z0-9_]+)([^\s\"'<>]*)")
SAAS = "transparencia.e-publica.net"   # o domínio SaaS da e-Pública serve os mesmos clientes sem o WAF dos portais próprios
HTML = {"Accept": "text/html,application/json;q=0.9,*/*;q=0.8"}
# Palavras pedidas à busca do e-Pública (ela procura o trecho no nome do cargo). "POLITIC" pega
# "AGENTE POLITICO (PREFEITO)".
PALAVRAS = {"prefeitura": ["PREFEIT", "POLITIC"], "camara": ["VEREAD", "EDIL", "PRESIDENTE", "POLITIC"]}
MANDATOS = {"prefeitura": {"prefeito", "vice-prefeito"}, "camara": {"vereador"}}
MESES_NOME = {"JANEIRO": 1, "FEVEREIRO": 2, "MARCO": 3, "MARÇO": 3, "ABRIL": 4, "MAIO": 5, "JUNHO": 6, "JULHO": 7,
              "AGOSTO": 8, "SETEMBRO": 9, "OUTUBRO": 10, "NOVEMBRO": 11, "DEZEMBRO": 12}
FOLGA = 12  # meses vazios aceitos além dos pedidos (o mais novo vem vazio até a folha fechar; há portal parado há meses)


def mandato(cargo: str) -> str | None:
    """comum.mandato, aceitando um código numérico antes do cargo ("01 PREFEITO", "51-VEREADOR", "00.00 - PREFEITO MUNICIPAL").
    (Vale levar para o comum.mandato; a sessão da CR2 pediu o mesmo.)"""
    return _mandato_comum(cargo) or _mandato_comum(re.sub(r"^\s*\d[\d.]*\s*-?\s*", "", cargo or ""))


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


def _antes(ano: int, mes: int, k: int) -> tuple[int, int]:
    i = ano * 12 + (mes - 1) - k
    return i // 12, i % 12 + 1


def _texto(html: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()


def _cpf_fora(s: str) -> str:
    """Garantia: nenhum pedaço de CPF (mascarado ou não) passa adiante em nome ou cargo."""
    return re.sub(r"[\d*]{3}\.[\d*]{3}\.[\d*]{3}-[\d*]{2}", "", s).strip()


def _linha(orgao: dict, m: str, nome: str, cargo: str, ano: int, mes: int, bruto, liquido, situacao: str,
           fonte: str) -> Linha:
    return Linha(ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                 orgao=orgao["orgao"], empresa="e-publica", mandato=m, nome=_cpf_fora(nome), cargo=_cpf_fora(cargo),
                 competencia=f"{ano}-{mes:02d}", bruto=bruto, liquido=liquido, situacao=situacao, fonte=fonte,
                 coletado_em=date.today().isoformat())


# ---------------------------------------------------------------- portal e-Pública

class EPublica:
    def __init__(self, host: str, alias: str, entidade: str | None, http: Http):
        self.host, self.alias, self.entidade, self.http = host, alias, entidade, http
        self._filtros: dict[int, dict] = {}

    @property
    def fonte(self) -> str:
        return (f"https://{self.host}/epublica-portal/#/{self.alias}/portal/gestaoDePessoal/servidoresTable"
                + (f"?entidade={self.entidade}" if self.entidade else ""))

    def _url(self, ano: int) -> str:
        return (f"https://{self.host}/epublica-portal/rest/{self.alias}/gestaoDePessoal/servidores/listAll?ano={ano}"
                + (f"&entidade={self.entidade}" if self.entidade else ""))

    def chamar(self, ano: int, corpo=None):
        st, dados = self.http.chamar(self._url(ano), corpo)
        if b"captcha" in dados[:5000].lower() or st in (403, 405, 429):
            raise SemConsulta(f"o portal {self.host} pede captcha ou recusa o robô ({st})")
        if st == 404:
            raise SemConsulta(f"o portal {self.host}/{self.alias} não tem a consulta de servidores (404)")
        if st >= 400:
            raise ConnectionError(f"e-Pública {self.host}/{self.alias}: {st} {dados[:150]!r}")
        try:
            r = json.loads(dados)
        except ValueError:
            raise ConnectionError(f"e-Pública {self.host}/{self.alias}: resposta não é JSON {dados[:120]!r}") from None
        # o portal respondeu: daqui em diante dá para esperar mais (Joinville passa de 30 s num ano inteiro)
        self.http.tempo = max(getattr(self.http, "tempo", 0), 90)
        return r

    def filtros(self, ano: int) -> dict:
        """{"componentes": [...], "padrao": (ano, mes) | None, "ugs": {id: tipo}} do exercício."""
        if ano not in self._filtros:
            r = self.chamar(ano) or {}
            comps = []
            for grupo in ((r.get("searchBean") or {}).get("searchAdvanced") or []):
                comps += [dict(c, _grupo=grupo.get("name") or "") for c in grupo.get("components") or []]
            padrao, ugs = None, {}
            for c in comps:
                if c.get("property") == "listFolha.data" and c.get("defaultValue"):
                    a, m = str(c["defaultValue"])[:7].split("-")
                    padrao = (int(a), int(m))
                if c.get("property") == "unidadeGestora":
                    for v in (c.get("params") or {}).get("values") or []:
                        val = v.get("value") or {}
                        ugs[val.get("id")] = val.get("tipoUnidadeGestora") or ""
            if not any(c.get("property") == "listFolha.data" for c in comps):
                raise SemConsulta(f"o portal {self.alias} não tem o filtro de mês na consulta de servidores")
            self._filtros[ano] = {"componentes": comps, "padrao": padrao, "ugs": ugs}
        return self._filtros[ano]

    def buscar(self, ano: int, mes: int, palavra: str | None, por_pagina: int = 300) -> tuple[int, list[dict]]:
        """(total, linhas) do mês; com `palavra`, só os cargos que têm o trecho. Com por_pagina pequeno, só conta."""
        props = {}
        for c in self.filtros(ano)["componentes"]:
            p = c.get("property") or ""
            if p == "listFolha.data":
                valor = {"value": f"{ano}-{mes:02d}-01",
                         "valueCompare": f"{ano}-{mes:02d}-{calendar.monthrange(ano, mes)[1]}"}
            elif p.endswith("cargo.denominacao") and palavra:
                valor = {"value": palavra}
            else:
                continue
            props[c["_grupo"] + p] = {"property": p, "key": p, "searchType": c.get("searchType"),
                                      "searchRestrictionType": c.get("searchRestrictionType"),
                                      "condition": c.get("condition"), "params": c.get("params"), "childs": [],
                                      **valor}
        if palavra and len(props) < 2:
            raise SemConsulta(f"o portal {self.alias} não deixa filtrar por cargo")
        out, pagina, total = [], 1, 0
        while True:
            r = self.chamar(ano, {"pagination": {"page": pagina, "count": por_pagina, "paginate": True},
                                  "searchBean": {"searchProperties": props}}) or {}
            linhas = r.get("rows") or []
            total = int((r.get("pagination") or {}).get("size") or 0)
            out += linhas
            if por_pagina < 50 or not linhas or len(out) >= total or pagina >= 40:
                return total, out
            pagina += 1


def coletar_epublica(orgao: dict, meses: int, ep: EPublica) -> tuple[list[Linha], dict]:
    tipo = "camara" if orgao["orgao"] == "camara" else "prefeitura"
    hoje = date.today()
    f = ep.filtros(hoje.year)
    ano0, mes0 = f["padrao"] or (hoje.year, hoje.month)
    vistos, out, cargos, publicados = set(), [], set(), []
    for k in range(meses + FOLGA):
        ano, mes = _antes(ano0, mes0, k)
        if len(publicados) >= meses or (k >= FOLGA and not publicados):
            break
        total, _ = ep.buscar(ano, mes, None, por_pagina=1)
        if not total:
            continue
        publicados.append((ano, mes))
        ugs = ep.filtros(ano)["ugs"]
        camaras = {i for i, t in ugs.items() if t == "CAMARA"}
        for palavra in PALAVRAS[tipo]:
            for r in ep.buscar(ano, mes, palavra)[1]:
                cargo = str(r.get("cargo") or "").strip()
                m = mandato(cargo)
                ug = (r.get("unidadeGestora") or {}).get("id")
                da_camara = ug in camaras if camaras else tipo == "camara"
                if m not in MANDATOS[tipo] or da_camara != (tipo == "camara"):
                    continue
                chave = r.get("id") or (r.get("matricula"), ug, ano, mes)
                if chave in vistos:
                    continue
                vistos.add(chave)
                cargos.add(cargo)
                bruto = _num(r.get("valorVantagens"))
                liq = _num(r.get("valorSalarioLiquido"))
                if liq is None and bruto is not None and _num(r.get("valorDescontos")) is not None:
                    liq = round(bruto - _num(r.get("valorDescontos")), 2)
                out.append(_linha(orgao, m, str(r.get("nome") or "").strip(), cargo, ano, mes, bruto, liq,
                                  str(r.get("situacao") or ""), ep.fonte))
    resumo = {"consulta": f"{ep.host}/{ep.alias}" + (f"?entidade={ep.entidade}" if ep.entidade else ""),
              "meses_publicados": len(publicados),
              "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}" if publicados else "",
              "cargos": "; ".join(sorted(cargos))}
    return out, resumo


# ---------------------------------------------------------------- sites da SIASP

def _opcoes(html: str, nome: str) -> list[tuple[str, str]]:
    m = re.search(rf"<select[^>]*name=['\"]{nome}['\"][^>]*>(.*?)</select", html, re.S | re.I)
    if not m:
        m = re.search(rf"<select[^>]*name=['\"]{nome}['\"][^>]*>(.*?)<select", html, re.S | re.I)
    if not m:
        return []
    return [(v, _texto(t)) for v, t in re.findall(r"<option[^>]*value=['\"]([^'\"]*)['\"][^>]*>(.*?)</option",
                                                  m.group(1) + "</option", re.S | re.I)]


def _meses_fn(html: str, nome: str) -> list[int]:
    """Os meses com 'FOLHA NORMAL' (valor MMFN) no seletor de competência."""
    return sorted({int(v[:2]) for v, _ in _opcoes(html, nome) if re.fullmatch(r"\d{2}FN", v)}, reverse=True)


def _anos(html: str, nome: str) -> list[int]:
    return sorted({int(v) for v, _ in _opcoes(html, nome) if re.fullmatch(r"\d{4}", v)}, reverse=True)


class Siasp:
    """Sites de prefeitura e Câmara feitos pela SIASP (folha no próprio site)."""

    def __init__(self, base: str, http: Http):
        self.base, self.http = base.rstrip("/"), http

    def get(self, caminho: str) -> str:
        st, dados = self.http.chamar(self.base + caminho, cabecalhos=HTML)
        if st >= 400:
            raise ConnectionError(f"SIASP {self.base}{caminho}: {st}")
        return dados.decode("utf-8", "replace")


def _competencia(s: str) -> tuple[int, int] | None:
    m = re.fullmatch(r"\s*([A-ZÇa-zç]+)\s*/\s*(\d{4})\s*", s)
    if not m or m.group(1).upper() not in MESES_NOME:
        return None
    return int(m.group(2)), MESES_NOME[m.group(1).upper()]


def coletar_siasp(orgao: dict, meses: int, s: Siasp) -> tuple[list[Linha], dict]:
    tipo = "camara" if orgao["orgao"] == "camara" else "prefeitura"
    este_ano = date.today().year
    pagina = s.get(f"/servidores_nominal?ano={este_ano}")
    anos = _anos(pagina, "ano") or [este_ano]
    alvo: list[tuple[int, int]] = []
    for ano in anos:
        html = pagina if ano == este_ano else s.get(f"/servidores_nominal?ano={ano}")
        alvo += [(ano, m) for m in _meses_fn(html, "mes")]
        if len(alvo) >= meses:
            break
    alvo = alvo[:meses]
    # quem é eleito em cada mês (a lista não tem valores)
    pessoas: dict[tuple[str, int], dict] = {}   # (matrícula, ano) -> {nome, cargo, meses}
    for ano, mes in alvo:
        st, dados = s.http.chamar(f"{s.base}/servidores_nominal/export?exp=json&ano={ano}&mes={mes:02d}FN")
        if st >= 400:
            raise ConnectionError(f"SIASP {s.base} export {ano}-{mes:02d}: {st}")
        for r in json.loads(dados or b"[]") or []:
            cargo = str(r.get("Cargo") or "").strip()
            if mandato(cargo) not in MANDATOS[tipo]:
                continue
            p = pessoas.setdefault((str(r.get("Matrícula") or "").strip(), ano),
                                   {"nome": str(r.get("Funcionário") or "").strip(), "cargo": cargo, "meses": set()})
            p["meses"].add(mes)
    out, cargos = [], set()
    for (mat, ano), p in sorted(pessoas.items()):
        if not re.fullmatch(r"[\w.-]+", mat):
            continue
        ultimo = max(p["meses"])
        caminho = f"/recursoshumanos/{mat}_{ultimo:02d}_{ano}_FN_"
        html = s.get(caminho)
        i = html.upper().find("HISTÓRICO FUNCIONAL")
        tabela = re.search(r"<table.*?</table>", html[i:], re.S) if i >= 0 else None
        tabela = tabela.group(0) if tabela else ""
        # as colunas mudam de um site para outro (algumas Câmaras não mostram o líquido): ler pelo cabeçalho
        cab = [sem_acento(_texto(th)) for th in re.findall(r"<th.*?</th>", tabela, re.S)]
        col = {n: next((k for k, c in enumerate(cab) if c.startswith(n)), None)
               for n in ("COMPET", "TIPO", "REMUNERA", "LIQUIDO")}
        if col["COMPET"] is None or col["REMUNERA"] is None:
            continue
        for tr in re.findall(r"<tr.*?</tr>", tabela, re.S):
            tds = [_texto(td) for td in re.findall(r"<td.*?</td>", tr, re.S)]
            if len(tds) <= max(c for c in col.values() if c is not None):
                continue
            comp = _competencia(tds[col["COMPET"]])
            tipo_folha = tds[col["TIPO"]].upper() if col["TIPO"] is not None else "FOLHA NORMAL"
            if not comp or comp[0] != ano or comp[1] not in p["meses"] or "NORMAL" not in tipo_folha:
                continue
            cargos.add(p["cargo"])
            out.append(_linha(orgao, mandato(p["cargo"]), p["nome"], p["cargo"], ano, comp[1],
                              _num(tds[col["REMUNERA"]]),
                              _num(tds[col["LIQUIDO"]]) if col["LIQUIDO"] is not None else None, "", s.base + caminho))
    resumo = {"consulta": f"{s.base}/servidores_nominal (SIASP)", "meses_publicados": len(alvo),
              "ultimo_mes": f"{alvo[0][0]}-{alvo[0][1]:02d}" if alvo else "", "cargos": "; ".join(sorted(cargos))}
    return out, resumo


def coletar_siasp_antigo(orgao: dict, meses: int, s: Siasp, pagina: str) -> tuple[list[Linha], dict]:
    """Versão antiga (recursoshumanos.php): a tabela já traz proventos e líquido, filtrada pelo código do cargo."""
    tipo = "camara" if orgao["orgao"] == "camara" else "prefeitura"
    codigos = [(v, re.sub(r"^\s*\d+\s*-\s*", "", t)) for v, t in _opcoes(pagina, "funcao") if v]
    codigos = [(v, t) for v, t in codigos if mandato(t) in MANDATOS[tipo]]
    anos = _anos(pagina, "ANO") or [date.today().year]
    alvo: list[tuple[int, int]] = []
    for ano in anos:
        html = pagina if ano == anos[0] else s.get(f"/recursoshumanos.php?ANO={ano}")
        alvo += [(ano, m) for m in _meses_fn(html, "MES")]
        if len(alvo) >= meses:
            break
    alvo = alvo[:meses]
    out, cargos = [], set()
    for ano, mes in alvo:
        for cod, _ in codigos:
            caminho = f"/recursoshumanos.php?ANO={ano}&MES={mes:02d}FN&funcao={cod}"
            html = s.get(caminho)
            tabela = re.search(r"<table.*?</table>", html, re.S)
            linhas = re.findall(r"<tr.*?</tr>", tabela.group(0) if tabela else "", re.S)
            cab = [_texto(th).upper() for th in re.findall(r"<t[hd].*?</t[hd]>", linhas[0], re.S)] if linhas else []
            col = {n: next((i for i, c in enumerate(cab) if c.startswith(n)), None)
                   for n in ("FUNCION", "CARGO", "SITUA", "PROVENTOS", "LÍQ")}
            if col["FUNCION"] is None or col["CARGO"] is None or col["PROVENTOS"] is None:
                continue
            for tr in linhas[1:]:
                tds = [_texto(td) for td in re.findall(r"<td.*?</td>", tr, re.S)]
                if len(tds) <= col["PROVENTOS"]:
                    continue
                cargo = tds[col["CARGO"]]
                m = mandato(cargo)
                if m not in MANDATOS[tipo]:
                    continue
                cargos.add(cargo)
                out.append(_linha(orgao, m, tds[col["FUNCION"]], cargo, ano, mes, _num(tds[col["PROVENTOS"]]),
                                  _num(tds[col["LÍQ"]]) if col["LÍQ"] is not None else None,
                                  tds[col["SITUA"]] if col["SITUA"] is not None else "", s.base + caminho))
    resumo = {"consulta": f"{s.base}/recursoshumanos.php (SIASP antigo)", "meses_publicados": len(alvo),
              "ultimo_mes": f"{alvo[0][0]}-{alvo[0][1]:02d}" if alvo else "", "cargos": "; ".join(sorted(cargos))}
    return out, resumo


# ---------------------------------------------------------------- entrada

def ler_link(texto: str) -> tuple[str, str, str | None] | None:
    """(host, cidade, entidade) do link do portal e-Pública mais citado no texto; None se não houver."""
    achados = Counter()
    for host, alias, resto in LINK.findall(texto or ""):
        e = re.search(r"entidade=(\d+)", resto)
        achados[(host.lower(), alias, e.group(1) if e else None)] += 1
    if not achados:
        return None
    (host, alias, _), _ = achados.most_common(1)[0]
    # a entidade mais citada para essa cidade (links sem entidade abrem a principal)
    ents = Counter({e: n for (h, a, e), n in achados.items() if h == host and a == alias and e})
    return host, alias, ents.most_common(1)[0][0] if ents else None


def coletar(orgao: dict, meses: int, http: Http | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    http = http or Http(pausa=0.5, tentativas=2, tempo=30)  # um cliente por órgão; portal fora do ar não prende
    link = (orgao.get("link") or "").strip()
    if link.startswith("ttps://"):
        link = "h" + link
    direto = ler_link(link) if "/epublica-portal/" in link else None
    if direto:
        host, alias, entidade = direto
        try:
            return coletar_epublica(orgao, meses, EPublica(host, alias, entidade, http))
        except (SemConsulta, ConnectionError) as erro:
            if host == SAAS:
                raise
            print(f"    e-Pública: {host} bloqueado ({erro}); tentando {SAAS}", flush=True)
            try:
                return coletar_epublica(orgao, meses, EPublica(SAAS, alias, entidade, http))
            except (SemConsulta, ConnectionError):
                raise erro from None
    # site próprio: SIASP (folha no site) ou links para o portal e-Pública
    if not re.match(r"https?://", link):
        link = "https://" + link
    partes = urlsplit(link)
    base = f"{partes.scheme}://{partes.netloc}"
    st, dados = http.chamar(link, cabecalhos=HTML)
    if st >= 400:
        raise ConnectionError(f"site {link}: {st}")
    pagina = dados.decode("utf-8", "replace")
    s = Siasp(base, http)
    if re.search(r"name=['\"]funcao['\"]", pagina) and "recursoshumanos.php" in pagina:
        return coletar_siasp_antigo(orgao, meses, s, pagina)
    if "SIASP" in pagina or "servidores_nominal" in pagina:
        st, nominal = http.chamar(base + "/servidores_nominal", cabecalhos=HTML)
        if st == 200 and b"servidores_nominal/export" in nominal:
            return coletar_siasp(orgao, meses, s)
    achado = ler_link(pagina)
    if achado:
        return coletar_epublica(orgao, meses, EPublica(*achado, http))
    raise SemConsulta(f"site {base}: sem folha SIASP nem link para o portal e-Pública")
