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
(não é o IP: daqui, de IP brasileiro, o Chrome abre normal). O robô usa o UA de navegador do `comum.UA` e, quando
receber 403, tenta o caminho direto da Megasoft (abaixo).

Caminho direto pela Megasoft: quando a Núcleo Gov recusa, o robô tenta o portal da própria Megasoft, de onde a Núcleo
Gov puxa a folha ("FONTE DOS DADOS" na página), com o cliente de `robos/megasoft.py` (ver lá o token público e a
confirmação do órgão): <cidade>.megasofttransparencia.com.br para a prefeitura e camara<cidade> para a Câmara. Sem
portal Megasoft que confirme o órgão, fica `sem-consulta` com o motivo do 403.

Portal novo em React + Supabase (Alto Horizonte, Amaralina, Campinorte, 13/12/2026): a página `/recursos-humanos` é uma
SPA servida em `<portal>/assets/index-*.js`. O JS traz a URL do Supabase (`xhbrbjkosukpuyohnhmf.supabase.co`) e a chave
publicável (`sb_publishable_...`), e a folha está em `cached_items` (mapping_key `servidores`, `payload._normalized` com
nome, cargo, proventos, totalLiquido e situacaoPagamento), por `tenant_id` do município. Quando o `/api` antigo responde
o catálogo do ColibriGov em vez dos dados, o robô lê dessa tabela: a chave é pública e o mesmo pedido que o navegador faz.
"""

from __future__ import annotations

import json
import re
import threading
from datetime import date
from urllib.parse import quote, urljoin, urlsplit

from ..comum import BUSCA_CARGOS, Http, Linha, SemConsulta, mandato, ver_colunas
from .megasoft import PAGINA, _antes, achar_por_nome, eleito, ler_folha, montar
from .megasoft import Megasoft as MegasoftDireto  # noqa: F401  (nome antigo, usado nos testes)

achar_megasoft = achar_por_nome

EMPRESAS = ("nucleogov",)
MODULOS = {"megasoft": "mgservidores", "servidores_cnt": "servidores_cnt", "servidores_frl": "servidores_frl",
           "sgservidores": "sgservidores"}

# O Supabase da Núcleo Gov é o mesmo para todos os portais novos; a chave publicável é pública (a que o navegador usa).
SUPABASE_URL = "https://xhbrbjkosukpuyohnhmf.supabase.co"
SUPABASE_CHAVE = "sb_publishable_wIc_fyJVekXHixsxtWwB-g_VHzDMLB4"
_SUPABASE: tuple[str, str] | None = None
_TRAVA_SUPABASE = threading.Lock()
_RE_SUPABASE = re.compile(r"https://[a-z0-9]+\.supabase\.co")
_RE_CHAVE = re.compile(r"sb_publishable_[A-Za-z0-9_-]+")
_RE_BUNDLE = re.compile(r'src="([^"]*assets/index-[^"]+\.js)"')
_FILTRO_CARGO = quote("payload->_raw->>cargo", safe="")


def _descobrir_supabase(orgao: dict, http: Http) -> tuple[str, str] | None:
    """(URL, chave) do Supabase que o portal novo usa, lidos do HTML/JS público; None se a página não é a SPA.

    A URL já aparece num `preconnect`; a chave está no bundle `assets/index-*.js`. Cacheia o par: é o mesmo em todos os
    portais. Se o bundle não for achado, usa a URL do HTML com a chave conhecida; sem `supabase.co` no HTML, não é o
    portal novo (o Matrinchã, em `/recursos-humanos`, ainda usa o `/api` antigo).
    """
    global _SUPABASE
    link = (orgao.get("link") or "").strip()
    st, html = http.chamar(link, None, {"Accept": "text/html,*/*"})
    if st >= 400 or b"supabase.co" not in html.lower():
        return None
    with _TRAVA_SUPABASE:
        if _SUPABASE:
            return _SUPABASE
        texto = html.decode("utf-8", "replace")
        url = (_RE_SUPABASE.search(texto) or [SUPABASE_URL])[0]
        chave = SUPABASE_CHAVE
        m = _RE_BUNDLE.search(texto)
        if m:
            st2, js = http.chamar(urljoin(link, m.group(1)), None, {"Accept": "*/*"})
            if st2 < 400:
                corpo = js.decode("utf-8", "replace")
                url = (_RE_SUPABASE.search(corpo) or [url])[0]
                achada = _RE_CHAVE.search(corpo)
                if achada:
                    chave = achada.group(0)
        _SUPABASE = (url, chave)
        return _SUPABASE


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


def _get_json(url: str, http: Http, cabecalhos: dict, o_que: str):
    st, corpo = http.chamar(url, None, cabecalhos)
    if st >= 400:
        raise ConnectionError(f"{o_que}: {st} {corpo[:100]!r}")
    try:
        return json.loads(corpo or b"null")
    except ValueError:
        raise SemConsulta(f"{o_que}: a resposta não é JSON (a página não é o portal novo)") from None


def _tenant_supabase(base: str, chave: str, orgao: dict, http: Http) -> str | None:
    """O `tenant_id` do município: pelo nome e UF; senão, pelo domínio; senão, varrendo a lista de tenants."""
    cab = {"apikey": chave, "Authorization": f"Bearer {chave}", "Accept": "application/json"}
    for filtro in (f"name=eq.{quote(orgao['municipio'])}&state=eq.{orgao['uf']}",
                   f"domain=eq.{quote(urlsplit(orgao['link']).netloc)}"):
        achados = _get_json(f"{base}/rest/v1/tenants?select=id,name,state,domain&{filtro}", http, cab,
                            "Supabase tenants")
        if isinstance(achados, list) and len(achados) == 1:
            return achados[0]["id"]
    achados = _get_json(f"{base}/rest/v1/tenants?select=id,name,state,domain&limit=1000", http, cab,
                        "Supabase tenants")
    alvo = (orgao["municipio"], orgao["uf"].upper())
    host = urlsplit(orgao["link"]).netloc.lower()
    for t in achados if isinstance(achados, list) else []:
        dominio = (t.get("domain") or "").lower().replace("https://", "").replace("http://", "").strip("/")
        if (t.get("name"), (t.get("state") or "").upper()) == alvo or dominio == host:
            return t["id"]
    return None


def _coletar_supabase(orgao: dict, meses: int, sb: tuple[str, str], http: Http) -> tuple[list[Linha], dict]:
    base, chave = sb
    tid = _tenant_supabase(base, chave, orgao, http)
    if not tid:
        raise SemConsulta(f"o Supabase da Núcleo Gov não tem tenant para {orgao['municipio']}/{orgao['uf']}")
    cab = {"apikey": chave, "Authorization": f"Bearer {chave}", "Accept": "application/json"}
    do_orgao = {"vereador"} if orgao["orgao"] == "camara" else {"prefeito", "vice-prefeito"}
    termos = ["veread", "edil", "presidente"] if orgao["orgao"] == "camara" else ["prefeit"]

    def linhas_do_mes(ano: int, mes: int) -> list[dict]:
        vistos, regs = set(), []
        for termo in termos:
            url = (f"{base}/rest/v1/cached_items?select=payload&tenant_id=eq.{tid}&mapping_key=eq.servidores"
                   f"&exercicio=eq.{ano}&external_id=like.*_{ano}_{mes:02d}_{mes:02d}"
                   f"&{_FILTRO_CARGO}=ilike.*{termo}*")
            for r in _get_json(url, http, cab, f"Supabase cached_items {ano}-{mes:02d}"):
                p = r.get("payload") or {}
                p = p.get("_normalized") or p.get("_raw") or p
                ver_colunas(p)
                cargo = (p.get("cargo") or "").strip()
                if mandato(cargo) not in do_orgao:
                    continue
                if str(p.get("situacaoPagamento") or "").upper() != "PAGO":
                    continue
                if _num(p.get("proventos")) is None:
                    continue
                chave_linha = (p.get("matricula"), (p.get("nome") or "").strip(), cargo)
                if chave_linha in vistos:
                    continue
                vistos.add(chave_linha)
                regs.append(p)
        return regs

    hoje = date.today()
    ano, mes = hoje.year, hoje.month
    publicados: list[tuple[int, int, list[dict]]] = []
    tentativas = 0
    while len(publicados) < meses and tentativas < meses + 12:
        regs = linhas_do_mes(ano, mes)
        if regs:
            publicados.append((ano, mes, regs))
        tentativas += 1
        ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
    if not publicados:
        raise SemConsulta("o Supabase da Núcleo Gov não tem mês com folha paga dos eleitos")

    out, cargos = [], set()
    for ano, mes, regs in publicados:
        for p in regs:
            cargo = (p.get("cargo") or "").strip()
            cargos.add(cargo)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="nucleogov",
                mandato=mandato(cargo), nome=(p.get("nome") or "").strip(), cargo=cargo,
                competencia=f"{ano}-{mes:02d}", bruto=_num(p.get("proventos")),
                liquido=_num(p.get("totalLiquido")),
                situacao=(p.get("situacao") or "").strip(), fonte=orgao["link"],
                coletado_em=date.today().isoformat()))
    publicados.sort(reverse=True)
    resumo = {"consulta": "supabase", "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}",
              "meses_publicados": len({x.competencia for x in out}), "cargos": "; ".join(sorted(cargos))}
    return out, resumo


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
        if modulo == "servidores_frl":
            # o Fiorilli busca por trecho: "PREFEITO " (com espaço no fim, Senador Canedo) só acha "Vice Prefeito ",
            # e o prefeito ("Prefeito") fica de fora. Sem o espaço, o trecho acha os dois (o resto sai no eleito()).
            # E a lista pode não ter o cargo que está na folha (Câmara de Santa Helena de Goiás: 15 cargos, sem
            # VEREADOR, e a folha tem VEREADOR): soma os trechos de sempre.
            termos = sorted(({(t or "").strip() for t in termos} | set(BUSCA_CARGOS)) - {""})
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
    # O Fiorilli vai numa segunda pergunta, só se os outros não tiverem folha: em Tangará da Serra/MT (14/12/2026) o
    # `servidores_frl/listar` não responde (a chamada fica parada até o tempo esgotar) e levava junto a pergunta
    # inteira, embora a folha esteja no servidores_cnt.
    r = ng.varios({"mg": {"acao": "megasoft/cargos"},
                   "cnt": {"acao": "servidores_cnt/listar", "limit": "0, 1"},
                   "sg": {"acao": "sgservidores/listar", "limit": "0, 1"}})
    if isinstance(r.get("mg"), list) and r["mg"]:
        return "megasoft", r["mg"]
    for chave, modulo in (("cnt", "servidores_cnt"), ("frl", "servidores_frl"), ("sg", "sgservidores")):
        if chave == "frl":  # a mesma ordem de antes: cnt, frl, sg
            r["frl"] = ng.um("servidores_frl/listar", limit="0, 1")
        x = r.get(chave)
        if isinstance(x, dict) and int(x.get("total") or 0) > 0:
            return modulo, x
    raise SemConsulta("a API do portal não tem folha (nem Megasoft, nem servidores_cnt, servidores_frl ou sgservidores); "
                      "a folha deve estar em outro sistema")


def coletar(orgao: dict, meses: int, ng: NucleoGov | None = None,
            http_megasoft: Http | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    ng = ng or NucleoGov(base_do_link(orgao["link"]))
    if "/recursos-humanos" in (orgao.get("link") or ""):
        sb = _descobrir_supabase(orgao, ng.http)
        if sb:
            return _coletar_supabase(orgao, meses, sb, ng.http)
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
