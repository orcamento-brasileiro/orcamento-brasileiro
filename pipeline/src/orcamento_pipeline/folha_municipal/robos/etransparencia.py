"""Robô do "Portal TDA" da W5 Datacenters (leideacesso.etransparencia.com.br/<cidade>.<prefeitura|camara>.sp).

O portal é feito em GeneXus e monta cada quadro do painel com um único pedido, sem captcha nem login:

    POST <base>/awsgetcontentareas.aspx   (formulário: LayerInfo = [{"id", "env": "WEB", "info": "<JSON do quadro>"}])

O "info" diz qual quadro (a "visão") e os filtros: sitccod (site, 2), susccod (o órgão), visccod (a visão) e os
filtros do painel de Recursos Humanos (exe = ano, mes, orh = secretaria, car = cargos, lct, cnd, tpr = tipo de regime,
funds = nome). Os painéis são um modelo comum a todos os órgãos, então os números são sempre os mesmos:
- a visão 2311 é "Servidores - Detalhe": uma linha por pessoa e tipo de folha, com matrícula, nome, cargo, regime,
  tipo de folha, salário bruto e líquido (sem CPF; algumas Câmaras mostram só "Remuneração", que vira o bruto);
- um quadro do tipo "filter" do painel 296 com esses filtros devolve as opções: os anos, os meses publicados do ano e os cargos
  com código. O robô pede ao detalhe só os códigos dos cargos de mandato (comum.mandato).
O código do órgão (susccod, "Usuario_SubSite") está na página inicial do portal.

Fica a folha do mês ("Pagamento Mensal"); férias, adiantamentos e 13º saem. Quando o filtro "Tipo de Regime" tem
"Ativo", só os ativos são pedidos (inativos e pensionistas com cargo de vereador não entram).

Na Prefeitura de Itu os cargos de mandato vêm com o prefixo de código "CC-" ("CC-PREFEITO", "CC-VICE-PREFEITO");
`mandato_cargo` os reconhece como prefeito e vice-prefeito.
"""

from __future__ import annotations

import html
import http.cookiejar
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

import certifi

from ..comum import UA, Http, Linha, SemConsulta, mandato

EMPRESAS = ("outra:etransparencia.com.br",)
PAINEL_RH = "296"        # o painel "Recursos humanos - onde estão lotados os servidores públicos?" (modelo comum)
VISAO_DETALHE = "2311"   # o quadro "Servidores - Detalhe" desse painel
_MENSAL = re.compile(r"mensal|normal", re.I)
# Alguns servidores levam 10 a 30 s por quadro (Itapevi, Tietê: uns 5 min por órgão). Passado este tempo, o órgão
# vira "erro" com o motivo, em vez de prender a coleta.
LIMITE_ORGAO = 20 * 60


class Sessao(Http):
    """comum.Http com cookies e POST de formulário (o portal só abre a página inicial com o cookie da sessão)."""

    def __init__(self, pausa: float = 0.5, tentativas: int = 3, tempo: int = 120):
        super().__init__(pausa, tentativas, tempo)
        # A raiz do certificado (GlobalSign Root R46) não está em todo sistema; a lista do certifi tem. A
        # verificação continua ligada.
        tls = ssl.create_default_context(cafile=certifi.where())
        self._abridor = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
                                                    urllib.request.HTTPSHandler(context=tls))

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str]:
        h = {"User-Agent": UA, "Accept": "text/html,application/json,*/*"}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._abridor.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read().decode("utf-8", "replace")
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


def base_do_link(link: str) -> str:
    """https://leideacesso.etransparencia.com.br/itapeva.prefeitura.sp/tdaportalclient.aspx?418 -> .../itapeva.prefeitura.sp/"""
    m = re.match(r"https?://([^/]*etransparencia\.com\.br)/([^/?#]+)", (link or "").strip(), re.I)
    if m:
        return f"https://{m.group(1).lower()}/{m.group(2)}/"
    # O mesmo Portal TDA no domínio da prefeitura ou da Câmara: https://transparencia.itu.sp.gov.br/tdaportalclient.aspx?418
    m = re.match(r"(https?://[^/?#]+/(?:[^?#]*/)?)tdaportalclient\.aspx", (link or "").strip(), re.I)
    if m:
        return m.group(1)
    raise SemConsulta(f"link fora do etransparencia.com.br: {link}")


def _sistema(alias: str, valor: str) -> dict:
    ids = {"sitccod": "1", "susccod": "2", "type": "3", "visccod": "4", "dshccod": "4"}
    return {"id": ids[alias], "seq": "0", "aliasFilter": alias, "description": alias, "type": "system",
            "filterType": "", "updatedField": False, "valueforall": "", "stateAllQuery": False, "stateQuery": False,
            "enable": False, "updatedParm": False, "valueSource": "", "values": [valor], "descriptionValues": ""}


def _filtro(alias: str, id_: str, seq: str, tipo: str, valores: list[str], todos: str = "ALL",
            filhos: tuple[str, ...] = ("exe",)) -> dict:
    return {"id": id_, "seq": seq, "aliasFilter": alias, "description": alias, "type": "application",
            "filterType": tipo, "updatedField": False, "valueforall": todos, "stateAllQuery": True,
            "stateQuery": False, "enable": False, "updatedParm": False, "valueSource": "", "values": valores,
            "descriptionValues": "", "FilterChildrens": [{"Id": f} for f in filhos]}


def filtros_rh(ano: str, mes: str, cargos: list[str], regime: str = "ALL") -> list[dict]:
    """Os filtros do painel de Recursos Humanos (ids e ordem como a página manda)."""
    return [_filtro("exe", "1", "1", "COMBO", [ano], "", ()),
            _filtro("mes", "4", "2", "COMBO", [mes], ""),
            _filtro("orh", "2", "3", "COMBO", ["ALL"]),
            _filtro("car", "3", "4", "MULTI", cargos or ["ALL"]),
            _filtro("lct", "6", "5", "MULTI", ["ALL"]),
            _filtro("cnd", "5", "6", "COMBO", ["ALL"]),
            _filtro("tpr", "7", "7", "COMBO", [regime], "ALL", ()),
            _filtro("funds", "8", "8", "EDIT", [""], "", ())]


def _quadro(id_: str, tipo: str, origem: str, formato: str, parms: list[dict]) -> dict:
    info = {"AreaId": id_, "AreaDivId": id_, "AreaType": tipo, "AreaFormat": "", "AreaAgg": "", "AreaDashOrder": 0,
            "AreaOriginalType": formato, "AreaShowingType": formato, "AreaOriginalTop": 0, "AreaShowingTop": 0,
            "AreaName": "", "AreaOrigin": origem, "AreaLayerJson": "", "AreaFilterRendered": "false",
            "AreaNewDebugId": 0, "AreaShowButtonFilter": True, "AreaExternal": False, "AreaShowFilter": 0,
            "AreaDuplicate": False, "Parms": parms, "Links": []}
    return {"id": id_, "env": "WEB", "info": json.dumps(info)}


def _texto(celula: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", celula)).strip()


def ler_opcoes(h: str) -> dict[str, list[tuple[str, str]]]:
    """{filtro: [(valor, rótulo)]} do HTML do quadro de filtros."""
    out = {}
    for m in re.finditer(r'<select[^>]*id="FILTER(?:COMBO|MULTI)_[^"_]+_([a-z_]+)"[^>]*>(.*?)</select>', h, re.S):
        out[m.group(1)] = [(v, _texto(t)) for v, t in re.findall(r'<option value="([^"]*)"[^>]*>([^<]*)', m.group(2))]
    return out


def ler_grade(h: str) -> list[dict]:
    """As linhas da grade "Servidores - Detalhe" como {coluna: texto}; a linha de total (sem nome) sai."""
    cab = re.search(r'<tr class="Grid_title">(.*?)</tr>', h, re.S)
    titulos = [_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", cab.group(1), re.S)] if cab else []
    linhas = []
    for tr in re.findall(r'<tr class="Grid_line[^"]*">(.*?)</tr>', h, re.S):
        cel = [_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        r = dict(zip(titulos, cel))
        if r.get("Nome"):
            linhas.append(r)
    return linhas


class Portal:
    def __init__(self, link: str, sessao: Sessao | None = None, limite: float = LIMITE_ORGAO):
        self.base = base_do_link(link)
        self.s = sessao or Sessao()
        self.site, self.orgao = "2", None
        # A página nova (Portal/Dash.html?<site>,<órgão>,<painel>,1) já traz os códigos no link.
        m = re.search(r"/Dash\.html\?(\d+),(\d+),", link or "", re.I)
        if m:
            self.site, self.orgao = m.group(1), m.group(2)
        self.fim = time.monotonic() + limite

    def abrir(self) -> None:
        """A página inicial dá o código do órgão (Usuario_SubSite) e do site (SITCCOD)."""
        if self.orgao:
            return
        st, pg = self.s.pedir(self.base + "login.aspx")
        if st >= 400:
            raise ConnectionError(f"etransparencia {self.base}: {st}")
        if re.search(r"captcha", pg, re.I) and not re.search(r"Usuario_SubSite", pg):
            raise SemConsulta("o portal pede captcha")
        m = re.search(r'"Usuario_SubSite":(\d+)', pg)
        if not m:
            raise SemConsulta(f"página sem código do órgão (Usuario_SubSite): {self.base}")
        self.orgao = m.group(1)
        s = re.search(r'"SITCCOD":"(\d+)"', pg)
        if s:
            self.site = s.group(1)

    def quadros(self, quadros: list[dict]) -> list[dict]:
        if time.monotonic() > self.fim:
            raise TimeoutError(f"etransparencia {self.base}: o portal passou de {LIMITE_ORGAO // 60} min sem terminar "
                               "(servidor lento)")
        st, txt = self.s.pedir(self.base + "awsgetcontentareas.aspx", {"LayerInfo": json.dumps(quadros)})
        if st >= 400:
            raise ConnectionError(f"etransparencia awsgetcontentareas: {st} {txt[:150]!r}")
        try:
            return json.loads(txt)
        except ValueError:
            raise ConnectionError(f"etransparencia awsgetcontentareas: resposta sem JSON {txt[:150]!r}")

    def _sist(self, tipo: str, cod: str) -> list[dict]:
        chave = "visccod" if tipo == "VIS" else "dshccod"
        return [_sistema("sitccod", self.site), _sistema("susccod", self.orgao), _sistema("type", tipo),
                _sistema(chave, cod)]

    def opcoes(self, ano: str, mes: str = "1") -> dict[str, list[tuple[str, str]]]:
        q = _quadro("F1", "filter", f"{self.site}_{self.orgao}_guestuser_{PAINEL_RH}_Dsa_Dsl_Dash", "",
                    self._sist("DSH", PAINEL_RH) + filtros_rh(ano, mes, ["ALL"]))
        r = self.quadros([q])
        return ler_opcoes(html.unescape(r[0].get("info", ""))) if r else {}

    def detalhe(self, ano: str, mes: str, cargos: list[str], regime: str) -> list[dict]:
        q = _quadro("X1", "content", f"{self.site}_{self.orgao}_guestuser_{PAINEL_RH}_3_DSL0_VIS{VISAO_DETALHE}", "2_1_0",
                    self._sist("VIS", VISAO_DETALHE) + filtros_rh(ano, mes, cargos, regime))
        r = self.quadros([q])
        if not r or not re.search(r"Servidores", r[0].get("title") or "", re.I):
            raise SemConsulta(f"o quadro {VISAO_DETALHE} (Servidores - Detalhe) não veio: {(r or [{}])[0].get('title')!r}")
        return ler_grade(html.unescape(r[0].get("info", "")))


# "Salário Bruto" e "Salário Líquido" na maioria; algumas Câmaras (Cajuru, Ferraz de Vasconcelos) só têm
# "Remuneração", que fica como bruto (o líquido fica vazio).
_BRUTO = re.compile(r"bruto|^remunera", re.I)
_LIQUIDO = re.compile(r"l[ií]quido", re.I)


def _coluna(linha: dict, rx: re.Pattern) -> str | None:
    return next((v for k, v in linha.items() if rx.search(k)), None)


# Alguns portais põem um código antes do cargo: "CC-PREFEITO" e "CC-VICE-PREFEITO" (Prefeitura de Itu).
_PREFIXO_CC = re.compile(r"^\s*CC(?=[\s.\-\u2013])[\s.\-\u2013]+")


def mandato_cargo(cargo: str) -> str | None:
    """comum.mandato, também para os cargos com o prefixo de código "CC-" (Itu)."""
    return mandato(cargo) or mandato(_PREFIXO_CC.sub("", cargo or ""))


def _num(v) -> float | None:
    s = str(v or "").replace("R$", "").strip()
    if not s:
        return None
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def coletar(orgao: dict, meses: int, p: Portal | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    p = p or Portal(orgao["link"])
    p.abrir()
    primeira = p.opcoes(str(date.today().year))
    anos = sorted((int(v) for v, _ in primeira.get("exe", []) if v.isdigit()), reverse=True)
    if not anos:
        raise SemConsulta("o painel de Recursos Humanos não tem anos publicados")
    hoje = date.today().isoformat()
    out: list[Linha] = []
    publicados: list[tuple[int, int]] = []   # meses com a folha mensal dos eleitos
    cargos_vistos: set[str] = set()
    vazios = 0   # meses seguidos sem eleitos: depois de um ano inteiro assim, para de procurar
    for ano in anos:
        if len(publicados) >= meses or vazios >= 12:
            break
        op = primeira if ano == date.today().year else p.opcoes(str(ano))   # o ano corrente já veio
        lista = sorted((int(v) for v, _ in op.get("mes", []) if v.isdigit()), reverse=True)
        cargos = [(v, t) for v, t in op.get("car", []) if v and mandato_cargo(t)]
        cargos_vistos |= {t for _, t in cargos}
        regime = "A" if "A" in {v for v, _ in op.get("tpr", [])} else "ALL"
        if not cargos:
            continue
        for mes in lista:
            if len(publicados) >= meses or vazios >= 12:
                break
            linhas = [r for r in p.detalhe(str(ano), str(mes), [v for v, _ in cargos], regime)
                      if _MENSAL.search(r.get("Tipo Folha", "")) and mandato_cargo(r.get("Cargo", ""))]
            if not linhas:
                vazios += 1
                continue
            vazios = 0
            publicados.append((ano, mes))
            # uma linha por pessoa: duas matrículas da mesma pessoa no mês somam (e o estado avisa)
            por_nome: dict[str, list[dict]] = {}
            for r in linhas:
                por_nome.setdefault(r["Nome"].strip().upper(), []).append(r)
            for rs in por_nome.values():
                r = rs[0]
                bruto = [_num(_coluna(x, _BRUTO)) for x in rs]
                liq = [_num(_coluna(x, _LIQUIDO)) for x in rs]
                situacao = r.get("Condição", "")
                if len(rs) > 1:
                    situacao = (situacao + "; " if situacao else "") + f"soma de {len(rs)} matrículas"
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=EMPRESAS[0],
                    mandato=mandato_cargo(r["Cargo"]), nome=r["Nome"].strip(), cargo=r["Cargo"].strip(),
                    competencia=f"{ano}-{mes:02d}",
                    bruto=round(sum(b for b in bruto if b is not None), 2) if any(b is not None for b in bruto) else None,
                    liquido=round(sum(x for x in liq if x is not None), 2) if any(x is not None for x in liq) else None,
                    situacao=situacao, fonte=orgao["link"], coletado_em=hoje))
    ultimo = max(publicados) if publicados else None
    resumo = {"consulta": f"susccod {p.orgao}, visão {VISAO_DETALHE}", "meses_publicados": len(publicados),
              "ultimo_mes": f"{ultimo[0]}-{ultimo[1]:02d}" if ultimo else "",
              "cargos": "; ".join(sorted(cargos_vistos))}
    return out, resumo
