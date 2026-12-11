"""Robô da ASP (Assessor Público, `*.asp.srv.br`): portais "e-transparência" feitos em GeneXus, sem captcha.

Há duas versões do portal, e as duas são páginas GeneXus: o formulário leva um campo `GXState` (JSON) e cada botão é
um "evento". O robô faz o que o navegador faz sem JavaScript: manda o formulário de volta com `_EventName` no
`GXState` e lê a resposta, que é a página inteira de novo.

1. Versão antiga (`s2.asp.srv.br/etransparencia.<pm|cm>.<cidade>.<uf>/servlet/...`):
   - Alguns órgãos põem antes uma tela de LGPD (`wpcontrolelgpd`): a consulta só abre depois de informar nome, CPF e
     e-mail de quem consulta. O robô preenche com `REQUERENTE_NOME`/`REQUERENTE_CPF`/`REQUERENTE_EMAIL` do ambiente e
     manda o evento `ENTER`; esses dados só vão no POST e nunca são lidos de volta nem gravados.
   - `wppessoalconsulta` tem o campo do exercício e o evento `'SERVIDOR'`, que leva (redirecionando) à
     `wwpessoalservidor?<parâmetros cifrados>` daquele ano ("Relação de Servidores").
   - Na `wwpessoalservidor`, o evento `ENTER` com `vMES` e `vSERVIDORCARGOID` filtra o mês e o cargo; a lista de
     cargos do ano está no `GXState` (`vSERVIDORCARGOID_Values`). A grade (`Grid1ContainerDataV`) mostra 10 linhas;
     o evento `GRID1PAGING` com `GRID1PAGING=NEXT` traz as seguintes até `GRID1_nEOF`.
   - Cada linha é uma folha (FOLHA NORMAL, ADIANTAMENTO, AUXÍLIO TRANSPORTE, 13º...): uma pessoa pode ter várias
     no mesmo mês. A folha vai em `situacao`.
2. Versão nova (`sNN.asp.srv.br/adm[web].<cidade>.<uf>/com.asp.transparencia.*`):
   - `wpconsultafuncionario?ExtraParm=<JSON>` é a "Relação de Servidores"; o ano é a chave "2" do JSON. Quando o link
     do PNTP é a página do módulo (`wpmodulodescricao`) ou o portal, o JSON sai de lá.
   - O evento `VMES.CONTROLVALUECHANGED` devolve os cargos do mês (`vCARGO_Values`); `'DOSEARCH'` com `vMES` e
     `vCARGO` devolve as linhas em `vSDSAIDAFUNCIONARIOS` (nome, cargo, folha, bruto, líquido). Páginas de 10, pelo
     evento `GRIDPAGINATIONBAR.CHANGEPAGE`.
   - A resposta traz o CPF mascarado (***.123.456-**); o robô não o lê.

Só os cargos de mandato do órgão (prefeito e vice na prefeitura, vereador na Câmara) são pedidos ao portal.
"""

from __future__ import annotations

import html
import http.cookiejar
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:asp.srv.br",)
POR_ORGAO = {"prefeitura": {"prefeito", "vice-prefeito"}, "camara": {"vereador"}}
MAX_PAGINAS = 30


class Sessao(Http):
    """O `comum.Http` (pausa e novas tentativas) com cookie de sessão e formulário."""

    def __init__(self, pausa: float = 0.4, tentativas: int = 3, tempo: int = 60):
        super().__init__(pausa, tentativas, tempo)
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.url_final = ""

    def pedir(self, url: str, form: dict | None = None, referer: str | None = None) -> tuple[int, str]:
        h = {"User-Agent": UA, "Accept": "text/html,*/*"}
        if referer:
            h["Referer"] = referer
        dados = urllib.parse.urlencode(form).encode() if form is not None else None
        if dados is not None:
            h["Content-Type"] = "application/x-www-form-urlencoded"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:  # o POST de um evento que muda de página volta 301; o urllib segue com GET, como o navegador
                with self._op.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    self.url_final = r.geturl()
                    return r.status, r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read().decode("utf-8", "replace")
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


# --- página GeneXus ---

class Pagina:
    """Uma página GeneXus: os campos do formulário, o GXState e o endereço para onde o formulário vai."""

    def __init__(self, texto: str, url: str):
        self.texto, self.url = texto, url
        m = re.search(r"name=\"GXState\" value='([^']*)'", texto)
        if not m:
            raise SemConsulta(f"página sem formulário GeneXus: {url}")
        self.estado: dict = json.loads(html.unescape(m.group(1)))
        a = re.search(r'<form[^>]*\baction="([^"]*)"', texto)
        self.acao = urllib.parse.urljoin(url, html.unescape(a.group(1))) if a else url

    def campos(self) -> dict[str, str]:
        f: dict[str, str] = {}
        for m in re.finditer(r"<input\b[^>]*>", self.texto):
            t = m.group(0)
            n = re.search(r'\bname="([^"]*)"', t)
            tipo = (re.search(r'\btype="([^"]*)"', t) or [None, "text"])[1].lower()
            if not n or tipo in ("button", "submit", "image", "file"):
                continue
            if tipo in ("checkbox", "radio") and "checked" not in t:
                continue
            v = re.search(r"\bvalue=\"([^\"]*)\"|\bvalue='([^']*)'", t)
            f[n.group(1)] = html.unescape(next(x for x in v.groups() if x is not None)) if v else ""
        for m in re.finditer(r'<select\b[^>]*\bname="([^"]*)"[^>]*>(.*?)</select>', self.texto, re.S):
            opcoes = re.findall(r"<option([^>]*)>", m.group(2))
            valores = [(re.search(r'value="([^"]*)"', o), "selected" in o) for o in opcoes]
            escolhido = [v.group(1) for v, sel in valores if v and sel] or [v.group(1) for v, _ in valores if v]
            f[m.group(1)] = html.unescape(escolhido[0]) if escolhido else ""
        return f

    def opcoes(self, campo: str) -> list[tuple[str, str]]:
        """As opções de uma caixa de seleção, do GXState (`<campo>_Values`)."""
        v = self.estado.get(f"{campo}_Values")
        if isinstance(v, str):
            v = json.loads(v)
        return [(str(a), str(b).strip()) for a, b in (v or {}).get("v", [])]

    def json_estado(self, chave: str):
        v = self.estado.get(chave)
        return json.loads(v) if isinstance(v, str) and v[:1] in "[{" else v


def evento(s: Sessao, p: Pagina, nome: str, campos: dict | None = None, estado: dict | None = None) -> Pagina:
    """Manda o formulário com o evento `nome` (ex.: "ENTER", "'DOSEARCH'") e devolve a página da resposta."""
    f = p.campos() | {k: str(v) for k, v in (campos or {}).items()}
    g = dict(p.estado) | {"_EventName": f"E{nome}.", "_EventGridId": "", "_EventRowId": ""} | (estado or {})
    f["GXState"] = json.dumps(g, ensure_ascii=False)
    st, texto = s.pedir(p.acao, f, referer=p.url)
    if st >= 400:
        raise ConnectionError(f"ASP {nome}: {st} em {p.acao}")
    return Pagina(texto, s.url_final or p.acao)


def abrir(s: Sessao, url: str) -> Pagina:
    st, texto = s.pedir(url)
    if st >= 400:
        raise ConnectionError(f"ASP: {st} em {url}")
    return Pagina(texto, s.url_final or url)


def _num(v) -> float | None:
    if v is None or str(v).strip() == "":
        return None
    t = str(v).replace("R$", "").strip()
    t = t.replace(".", "").replace(",", ".") if "," in t else t
    try:
        return float(t)
    except ValueError:
        return None


def _cargos(opcoes: list[tuple[str, str]], orgao: str) -> list[tuple[str, str]]:
    quer = POR_ORGAO.get(orgao, {"prefeito", "vice-prefeito", "vereador"})
    vistos, out = set(), []
    for cid, nome in opcoes:
        if cid not in ("", "0") and mandato(nome) in quer and cid not in vistos:
            vistos.add(cid)
            out.append((cid, nome))
    return out


def _meses_para_tras(hoje: date, n: int):
    a, m = hoje.year, hoje.month
    for _ in range(n):
        yield a, m
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)


def _identidade() -> dict[str, str]:
    """Nome, CPF e e-mail de quem consulta, para o formulário de LGPD de alguns órgãos.

    Vêm do ambiente (`REQUERENTE_NOME`, `REQUERENTE_CPF`, `REQUERENTE_EMAIL`) e são usados só no POST do formulário:
    nunca são gravados em arquivo, estado, cache ou log."""
    nomes = ("REQUERENTE_NOME", "REQUERENTE_CPF", "REQUERENTE_EMAIL")
    d = {n: (os.environ.get(n) or "").strip() for n in nomes}
    if not all(d.values()):
        raise SemConsulta("o portal pede nome, CPF e e-mail de quem consulta para mostrar a folha (LGPD) e a "
                          "identidade (REQUERENTE_NOME/REQUERENTE_CPF/REQUERENTE_EMAIL) não está configurada")
    return d


def _eh_lgpd(p: Pagina) -> bool:
    """A tela de LGPD: o formulário de identificação com os campos de CPF e e-mail de quem consulta."""
    return 'name="vCPF"' in p.texto and 'name="vEMAIL"' in p.texto


# --- versão antiga: etransparencia ---

class Antigo:
    def __init__(self, s: Sessao, link: str):
        m = re.match(r"https?://([^/]+)/(etransparencia\.[^/]+)/", link)
        if not m:
            raise SemConsulta(f"link fora do padrão etransparencia: {link}")
        self.s = s
        self.base = f"https://{m.group(1)}/{m.group(2)}/servlet/"
        self.anos: dict[int, Pagina | None] = {}

    def _lgpd(self, p: Pagina) -> Pagina:
        """Preenche a tela de LGPD (nome, CPF e e-mail de quem consulta) e segue para a folha."""
        i = _identidade()
        r = evento(self.s, p, "ENTER", {"vNOME": i["REQUERENTE_NOME"], "vCPF": i["REQUERENTE_CPF"],
                                        "vEMAIL": i["REQUERENTE_EMAIL"]})
        if _eh_lgpd(r):
            raise SemConsulta("o portal recusou a identificação no formulário de LGPD")
        return r

    def pagina_do_ano(self, ano: int) -> Pagina | None:
        if ano not in self.anos:
            st, texto = self.s.pedir(self.base + "wppessoalconsulta")
            if st == 404:
                raise SemConsulta("o portal não existe mais neste endereço (404)")
            if st >= 400:
                raise ConnectionError(f"ASP: {st} em {self.base}wppessoalconsulta")
            consulta = Pagina(texto, self.s.url_final)
            if _eh_lgpd(consulta):
                consulta = self._lgpd(consulta)
            if "TXBSERVIDOR" not in consulta.texto:
                raise SemConsulta("o portal não tem a Relação de Servidores")
            p = evento(self.s, consulta, "'SERVIDOR'", {"vUNIDADEGESTORARHEXERCICIO": ano, "vEXERCICIO": ano})
            if _eh_lgpd(p):
                p = self._lgpd(p)
            ok = "wwpessoalservidor" in p.url and "vSERVIDORCARGOID" in p.texto
            self.anos[ano] = p if ok and str(p.campos().get("vUNIDADEGESTORARHEXERCICIO")) == str(ano) else None
        return self.anos[ano]

    def linhas(self, ano: int, mes: int, cargo_id: str) -> list[dict]:
        filtro = {"vMES": mes, "vSERVIDORCARGOID": cargo_id, "vSERVIDORREGIMEID": "0"}
        p = self.pagina_do_ano(ano)
        if p is None:
            return []
        r = evento(self.s, p, "ENTER", filtro)
        # Alguns portais (Tambaú) reabrem a tela de LGPD a cada consulta e voltam ao filtro padrão. Refazer a
        # navegação (consulta → Relação de Servidores → LGPD) e repetir a busca costuma resolver na 2ª/3ª vez.
        for _ in range(6):
            if not _eh_lgpd(r):
                break
            self.anos.pop(ano, None)
            p = self.pagina_do_ano(ano)
            if p is None:
                return []
            r = evento(self.s, p, "ENTER", filtro)
        out, vistas = [], set()
        for _ in range(MAX_PAGINAS):
            if _eh_lgpd(r):
                break
            novas = ler_grade_antiga(r)
            chave = tuple(json.dumps(x, sort_keys=True) for x in novas)
            if chave in vistas:
                break
            vistas.add(chave)
            out += novas
            if str(r.estado.get("GRID1_nEOF")) == "1" or len(novas) < int(r.estado.get("GRID1_Rows") or 10):
                break
            r = evento(self.s, r, "GRID1PAGING", {"GRID1PAGING": "NEXT"})
        return [x for x in out if x["mes"] in (None, mes) and x["ano"] in (None, ano)]


def ler_grade_antiga(p: Pagina) -> list[dict]:
    """As linhas da grade da `wwpessoalservidor`, com os nomes das colunas tirados do GXState."""
    m = re.search(r"name=\"Grid1ContainerDataV\" value='([^']*)'", p.texto)
    linhas = json.loads(html.unescape(m.group(1))) if m else []
    if not linhas:
        return []
    grade = p.json_estado("Grid1ContainerData") or {}
    props = (grade.get("0") or {}).get("Props") or []
    nomes = []
    for pr in props:
        n = pr[0] if isinstance(pr[0], str) else pr[1]
        nomes.append(re.sub(r"_\d{4}$", "", str(n)))
    vis = lambda c: str(p.estado.get(f"{c}_Visible", "1")) == "1"  # noqa: E731
    col_bruto = next((c for c in ("CALCULOSALARIOBRUTO", "CALCULOREMUNERACAO", "CALCULOVENCIMENTO")
                      if c in nomes and vis(c)), "CALCULOSALARIOBRUTO")
    out = []
    for lin in linhas:
        d = dict(zip(nomes, lin))
        mes = d.get("SERVIDORMES") or d.get("FOLHAMES")
        ano = d.get("FOLHAEXERCICIO") or d.get("UNIDADEGESTORARHEXERCICIO")
        out.append({"nome": str(d.get("SERVIDORNOME") or "").strip(),
                    "cargo": str(d.get("SERVIDORCARGODESC") or "").strip(),
                    "folha": str(d.get("FOLHADESCRICAO") or "").strip(),
                    "bruto": _num(d.get(col_bruto)), "liquido": _num(d.get("CALCULOSALARIOLIQUIDO")),
                    "mes": int(mes) if str(mes or "").strip().isdigit() else None,
                    "ano": int(ano) if str(ano or "").strip().isdigit() else None})
    return out


# --- versão nova: com.asp.transparencia ---

def _extra(url: str) -> dict | None:
    m = re.search(r"[?&]ExtraParm=([^&]+)", url)
    if not m:
        return None
    t = m.group(1)
    for _ in range(3):
        if t.lstrip().startswith("{"):
            break
        t = urllib.parse.unquote(t)
    try:
        return json.loads(t)
    except ValueError:
        return None


def _url_extra(base: str, extra: dict) -> str:
    j = json.dumps(extra, separators=(",", ":"), ensure_ascii=False)
    return (base + "com.asp.transparencia.wpconsultafuncionario?ExtraParm="
            + urllib.parse.quote(urllib.parse.quote(j, safe=""), safe="") + "&TipoRedirecionamento=0")


class Novo:
    def __init__(self, s: Sessao, link: str):
        m = re.match(r"(https?://[^/]+/[^/]+/)", link)
        if not m:
            raise SemConsulta(f"link fora do padrão: {link}")
        self.s, self.base, self.link = s, m.group(1), link
        self.extra = self._achar_extra()
        self.anos: dict[int, Pagina | None] = {}

    def _achar_extra(self) -> dict:
        extra = _extra(self.link) if "wpconsultafuncionario" in self.link else None
        if extra:
            return extra
        p = abrir(self.s, self.link)
        e = self._extra_do_modulo(p)
        if e:
            return e
        raise SemConsulta("o módulo do link não tem a Relação de Servidores")

    @staticmethod
    def _extra_do_modulo(p: Pagina) -> dict | None:
        for k, v in p.estado.items():
            if not k.endswith("vSDEXTRAPARMTRANSPARENCIA"):
                continue
            extra = json.loads(v) if isinstance(v, str) else dict(v)
            grade = next((g for kk, g in p.estado.items() if kk.endswith("GridmoduloContainerDataV")), None)
            m = re.search(r"name=\"(\w*GridmoduloContainerDataV)\" value='([^']*)'", p.texto)
            linhas = json.loads(html.unescape(m.group(2))) if m else (json.loads(grade) if grade else [])
            for lin in linhas:
                txt = [str(x) for x in lin]
                if any(re.search(r"rela..o de servidores", sem_acento(t), re.I) for t in txt):
                    nums = [t for t in txt if t.strip().isdigit()]
                    if nums:  # [id da consulta, tipo, sequência, módulo]
                        extra.update({"50": int(nums[0]), "124": int(nums[1]) if len(nums) > 1 else 1})
                        return extra
        return None

    def pagina_do_ano(self, ano: int) -> Pagina | None:
        if ano not in self.anos:
            extra = dict(self.extra) | {"2": ano, "Mes": 0}
            p = abrir(self.s, _url_extra(self.base, extra))
            self.anos[ano] = p if "vCARGO" in p.texto and str(p.estado.get("vEXERCICIO")) == str(ano) else None
        return self.anos[ano]

    def cargos(self, ano: int, mes: int) -> tuple[Pagina, list[tuple[str, str]]]:
        p = evento(self.s, self.pagina_do_ano(ano), "VMES.CONTROLVALUECHANGED", {"vMES": mes})
        return p, p.opcoes("vCARGO")

    def linhas(self, p_mes: Pagina, mes: int, cargo_id: str) -> list[dict]:
        # O portal guarda a página da grade na sessão: a busca pode voltar na página 2 da busca anterior. Por isso
        # cada página é pedida pelo número, e a da busca só vale pelo número que ela diz ser.
        r = evento(self.s, p_mes, "'DOSEARCH'", {"vMES": mes, "vCARGO": cargo_id})
        paginas = min(int(r.estado.get("vGRIDPAGECOUNT") or 1), MAX_PAGINAS)
        lidas = {int(r.estado.get("vGRIDCURRENTPAGE") or 0) or 1: ler_novo(r)}
        for pag in range(1, paginas + 1):
            if pag not in lidas:
                lidas[pag] = ler_novo(evento(self.s, r, "GRIDPAGINATIONBAR.CHANGEPAGE", {"vMES": mes, "vCARGO": cargo_id},
                                             {"GRIDPAGINATIONBAR_Selectedpage": str(pag)}))
        return [x for pag in sorted(lidas) if pag <= paginas for x in lidas[pag]]


def ler_novo(p: Pagina) -> list[dict]:
    sd = p.json_estado("vSDSAIDAFUNCIONARIOS") or {}
    return [{"nome": str(f.get("FuncionarioNome") or "").strip(), "cargo": str(f.get("FuncionarioCargoDesc") or "").strip(),
             "folha": str(f.get("FuncionarioFolhaDesc") or "").strip(), "bruto": _num(f.get("FuncionarioTotalBruto")),
             "liquido": _num(f.get("FuncionarioTotalLiquido")), "mes": None, "ano": None}
            for f in sd.get("Funcionario") or []]


# --- coletar ---

PESSOAL = re.compile(r"GESTAO DE PESSOAS|PESSOAL|RECURSOS HUMANOS|FOLHA DE PAGAMENTO")


def resolver(s: Sessao, link: str) -> "Antigo | Novo":
    """O portal do órgão: a versão antiga (etransparencia) ou a nova (com.asp.transparencia).

    Na versão nova, o link pode ser a página inicial: o módulo "Gestão de Pessoas" ou aponta para a versão antiga
    (algumas prefeituras usam as duas) ou é um módulo da nova, aberto por `wpmodulodescricao?pModuloId=`."""
    if "/etransparencia." in link:
        return Antigo(s, link)
    if "com.asp.transparencia" not in link:
        raise SemConsulta(f"link fora dos dois padrões da ASP: {link}")
    if "wpconsultafuncionario" in link or "wpmodulodescricao" in link:
        return Novo(s, link)
    p = abrir(s, link)
    m = re.search(r"name=\"GridmoduloContainerDataV\" value='([^']*)'", p.texto)
    config = (p.json_estado("vSDCONFIGTRANSPARENCIA") or {}).get("ConfigTransparenciaId", 1)
    base = re.match(r"(https?://[^/]+/[^/]+/)", p.url).group(1)
    for lin in json.loads(html.unescape(m.group(1))) if m else []:
        txt = [str(x) for x in lin]
        if not any(PESSOAL.search(sem_acento(t)) for t in txt if "<" not in t):
            continue
        url = next((t for t in txt if t.startswith("http")), None)
        if url:
            return resolver(s, url)
        modulo = next((t for t in txt if re.fullmatch(r"\d{4}", t)), None)
        if modulo:
            return Novo(s, f"{base}com.asp.transparencia.cadastros.wpmodulodescricao?pModuloId={modulo}&pExercicio=0"
                           f"&pVisualizacao=1&ModuloAnexoId=0&pGestoraId=0&pConfigTransparenciaId={config}")
    raise SemConsulta("o portal não tem o módulo Gestão de Pessoas")


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None
            ) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    s = s or Sessao()
    hoje = hoje or date.today()
    link = (orgao.get("link") or "").strip()
    portal = resolver(s, link)

    achados: dict[tuple[int, int], list[dict]] = {}
    todos_cargos: set[str] = set()
    folha_no_ar = False  # algum mês com a lista de cargos preenchida
    vazios_seguidos = 0
    for ano, mes in _meses_para_tras(hoje, meses + 6):
        if len(achados) >= meses or (achados and vazios_seguidos >= 6):
            break
        if portal.pagina_do_ano(ano) is None:
            vazios_seguidos += 1
            continue
        linhas: list[dict] = []
        if isinstance(portal, Antigo):
            opcoes = portal.pagina_do_ano(ano).opcoes("vSERVIDORCARGOID")
            cargos = _cargos(opcoes, orgao["orgao"])
            for cid, _ in cargos:
                linhas += portal.linhas(ano, mes, cid)
        else:
            p_mes, opcoes = portal.cargos(ano, mes)
            cargos = _cargos(opcoes, orgao["orgao"])
            for cid, _ in cargos:
                linhas += portal.linhas(p_mes, mes, cid)
        todos_cargos |= {n for _, n in cargos}
        folha_no_ar |= any(cid not in ("", "0") for cid, _ in opcoes)
        quer = POR_ORGAO.get(orgao["orgao"], {"prefeito", "vice-prefeito", "vereador"})
        linhas = [x for x in linhas if mandato(x["cargo"]) in quer]
        # Mês publicado = alguém com valor. Em dezembro alguns portais já têm só o auxílio de transporte zerado.
        if any((x["bruto"] or 0) > 0 or (x["liquido"] or 0) > 0 for x in linhas):
            achados[(ano, mes)] = linhas
            vazios_seguidos = 0
        else:
            vazios_seguidos += 1

    if not achados and not folha_no_ar:
        raise SemConsulta(f"a Relação de Servidores está vazia nos últimos {meses + 6} meses")
    ordem = sorted(achados, reverse=True)
    resumo = {"consulta": getattr(portal, "base", ""), "meses_publicados": len(ordem),
              "ultimo_mes": f"{ordem[0][0]}-{ordem[0][1]:02d}" if ordem else "",
              "cargos": "; ".join(sorted(todos_cargos))}
    hoje_txt = date.today().isoformat()
    out = []
    for ano, mes in ordem:
        p = portal.pagina_do_ano(ano)
        fonte = p.url if p else link
        for x in achados[(ano, mes)]:
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                orgao=orgao["orgao"], empresa=orgao.get("empresa") or EMPRESAS[0], mandato=mandato(x["cargo"]),
                nome=x["nome"], cargo=x["cargo"], competencia=f"{ano}-{mes:02d}", bruto=x["bruto"],
                liquido=x["liquido"], situacao=x["folha"], fonte=fonte, coletado_em=hoje_txt))
    return out, resumo
