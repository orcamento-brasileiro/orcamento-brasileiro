"""Robô do TransparenciaWeb (Tectrilha Software), o portal `Pessoal.Servidor.aspx` de prefeituras e Câmaras do ES.

A página `Pessoal.Servidor.aspx?ctbUnidadeGestoraId=N&exercicio=AAAA&periodicidade=Mensal&periodo=tpAbril` (ASP.NET
WebForms, sem captcha nem login) lista a folha do mês: matrícula, servidor, lotação, quadro, cargo, admissão,
remuneração bruta, descontos e líquida, 15 por página. Ela guarda num campo escondido (`hfUrlAPI`) o endereço da API
pública do mesmo portal ("Acesso Direto", `https://wstransparencia.<cidade>.es.gov.br/api`), que o robô usa:

- `GET <api>/pessoal/servidor?exercicio=AAAA&mes=M` devolve, em JSON, a folha inteira do mês: ServidorNome, CargoNome,
  QuadroNome, LotacaoServidorNome, RemuneracaoBruta, RemuneracaoLiquida... sem CPF. Mês sem folha vem `[]`. O robô
  guarda só quem tem cargo de mandato (comum.mandato): prefeito e vice na prefeitura, vereador na Câmara.
- Em Vila Velha (prefeitura) a API responde erro 500 a qualquer mês. Aí o robô usa a própria página: abre o mês e
  filtra pelo nome (a caixa "Filtrar" busca pelo começo do nome), com o primeiro nome de cada eleito de 2024 (TSE) e
  todos os itens numa página só (`ddlItens=9999`); da lista guarda só quem tem cargo de mandato. A página só existe
  com o mês e o ano do endereço: `exercicio` e `periodo` (tpJaneiro...tpDezembro) vão na URL. Mês ainda sem folha
  redireciona para o último publicado; o robô confere o mês no endereço do formulário e conta esse mês como vazio.

Bruto = RemuneracaoBruta, líquido = RemuneracaoLiquida (na página, "Remuneração Bruta" e "Remuneração Líquida").
O portal publica só o total pago no mês, sem separar folhas: dezembro traz o 13º somado (o bruto do vereador dobra)
e o mês de férias traz o terço. A outra API (`/pessoal?exercicio&periodo`, por rubrica) também não diz a folha e traz
CPF; o robô não a usa.
A Prefeitura de Vitória usa o mesmo sistema, mas a página responde com o desafio anti-robô F5 (TSPD) a quem não roda
JavaScript: precisa de navegador real; sem isso, devolve sem-consulta.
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

from ..comum import UA, Linha, SemConsulta, eleitos_2024, mandato, sem_acento

EMPRESAS = ("transparenciaweb",)
PERIODOS = ["tpJaneiro", "tpFevereiro", "tpMarco", "tpAbril", "tpMaio", "tpJunho", "tpJulho", "tpAgosto",
            "tpSetembro", "tpOutubro", "tpNovembro", "tpDezembro"]
MESES_VAZIOS = 6
P = "ctl00$ctl00$ContentPlaceHolder1$ContentPlaceHolder1$"


class Sessao:
    """GET/POST com cookie, pausa entre chamadas e novas tentativas em erro de rede ou 5xx (menos o 500 da API, que
    é resposta: devolve o código)."""

    def __init__(self, pausa: float = 0.5, tentativas: int = 3, tempo: int = 180):
        self.pausa, self.tentativas, self.tempo, self._ultima = pausa, tentativas, tempo, 0.0
        # O certificado de *.vilavelha.es.gov.br vem da raiz GlobalSign R46, que falta na lista do macOS: as chamadas
        # usam a lista da Mozilla (certifi), e a verificação continua ligada.
        tls = ssl.create_default_context(cafile=certifi.where())
        self.cookies = http.cookiejar.CookieJar()
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies),
                                               urllib.request.HTTPSHandler(context=tls))

    def esquecer(self) -> None:
        """Começa outra sessão no portal: ele guarda nela o "itens por página" do último filtro."""
        self.cookies.clear()

    def pedir(self, url: str, form: dict | None = None, repetir_5xx: bool = True) -> tuple[int, str]:
        h = {"User-Agent": UA, "Accept": "text/html,application/json,*/*;q=0.9"}
        dados = urllib.parse.urlencode(form).encode() if form is not None else None
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1 or not repetir_5xx:
                    return e.code, e.read().decode("utf-8", "replace")
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


def _num(s) -> float | None:
    if isinstance(s, (int, float)):
        return float(s)
    s = str(s or "").replace("R$", "").strip()
    if re.fullmatch(r"-?[\d.]*,\d+", s):
        return float(s.replace(".", "").replace(",", "."))
    return None


def _limpo(s) -> str:
    return re.sub(r"\s+", " ", html.unescape(str(s or ""))).strip()


def url_do_mes(link: str, ano: int, mes: int) -> str:
    """O link com o exercício, a periodicidade e o período do mês trocados."""
    u = urllib.parse.urlsplit(link)
    q = dict(urllib.parse.parse_qsl(u.query))
    q |= {"exercicio": str(ano), "periodicidade": "Mensal", "periodo": PERIODOS[mes - 1]}
    return urllib.parse.urlunsplit(("https", u.netloc, u.path, urllib.parse.urlencode(q), ""))


def ler_api(pagina: str) -> str | None:
    """O endereço da API (campo hfUrlAPI), com a barra certa (Vila Velha escreve `...es.gov.br\\api`)."""
    m = re.search(r'<input[^>]*name="[^"]*hfUrlAPI"[^>]*value="([^"]*)"', pagina) or \
        re.search(r'<input[^>]*value="([^"]*)"[^>]*name="[^"]*hfUrlAPI"', pagina)
    return html.unescape(m.group(1)).replace("\\", "/").rstrip("/") if m and m.group(1) else None


def campos_do_form(pagina: str) -> dict:
    """Os campos que o navegador manda de volta no postback (inputs e o valor escolhido de cada select)."""
    f = {}
    for m in re.finditer(r"<input[^>]*>", pagina):
        t = m.group(0)
        n, v = re.search(r'name="([^"]+)"', t), re.search(r'value="([^"]*)"', t)
        if n and not re.search(r'type="(submit|checkbox|image|button)"', t):
            f[html.unescape(n.group(1))] = html.unescape(v.group(1)) if v else ""
    for sel in re.finditer(r'(?s)<select name="([^"]+)".*?</select>', pagina):
        o = re.search(r'<option selected="selected" value="([^"]*)"', sel.group(0))
        f[html.unescape(sel.group(1))] = html.unescape(o.group(1)) if o else ""
    return f


def mes_da_pagina(pagina: str) -> tuple[int, int] | None:
    """(ano, mês) que a página mostra de fato. Pedido um mês ainda sem folha, o portal redireciona para o último
    publicado (Vila Velha: dezembro → novembro → outubro), e só o endereço do formulário diz qual veio."""
    m = re.search(r'<form[^>]*action="([^"]*)"', pagina)
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(html.unescape(m.group(1))).query)) if m else {}
    if not q.get("periodo"):
        p = re.search(r'(?s)<select name="[^"]*ddlPeriodo".*?<option selected="selected" value="([^"]*)"', pagina)
        q["periodo"] = p.group(1) if p else ""
    if q.get("periodo") not in PERIODOS or not str(q.get("exercicio", "")).isdigit():
        return None
    return int(q["exercicio"]), PERIODOS.index(q["periodo"]) + 1


def total_servidores(pagina: str) -> int | None:
    m = re.search(r'lblValorTotalServidores">([\d.]*)<', pagina)
    return int(m.group(1).replace(".", "") or 0) if m else None


def ler_tabela(pagina: str) -> list[dict]:
    """As linhas da grade gvVencimentoServidor, {título: texto}."""
    m = re.search(r'(?s)<table[^>]*id="[^"]*gvVencimentoServidor"[^>]*>(.*?)</table>', pagina)
    if not m:
        return []
    linhas = re.findall(r"(?s)<tr[^>]*>(.*?)</tr>", m.group(1))
    if not linhas:
        return []
    titulos = [_limpo(re.sub(r"<[^>]+>", " ", c)) for c in re.findall(r"(?s)<th[^>]*>(.*?)</th>", linhas[0])]
    out = []
    for ln in linhas[1:]:
        cel = [_limpo(re.sub(r"<[^>]+>", " ", c)) for c in re.findall(r"(?s)<td[^>]*>(.*?)</td>", ln)]
        if len(cel) == len(titulos) and any(cel):
            out.append(dict(zip(titulos, cel)))
    return out


def _col(ln: dict, *nomes: str) -> str:
    for n in nomes:
        for k, v in ln.items():
            if sem_acento(k).startswith(n):
                return v
    return ""


def _mandato(cargo: str, orgao: str) -> str | None:
    m = mandato(cargo)
    if orgao == "camara":
        return m if m == "vereador" else None
    return m if m in ("prefeito", "vice-prefeito") else None


class Portal:
    def __init__(self, link: str, s: Sessao | None = None):
        u = urllib.parse.urlsplit((link or "").strip())
        if not u.path.endswith("Pessoal.Servidor.aspx"):
            raise SemConsulta(f"link sem Pessoal.Servidor.aspx: {link}")
        self.link, self.s = link.strip(), s or Sessao()
        st, pag = self.s.pedir(self.link)
        if "aspnetForm" not in pag:
            if re.search(r"TSPD|window\[\"bobcmn\"\]|/TSbd/", pag):
                raise SemConsulta("o portal responde com o desafio anti-robô F5 (TSPD) a quem não roda JavaScript: "
                                  "precisa de navegador real")
            raise ConnectionError(f"{self.link}: {st}, sem o formulário da folha")
        self.api = ler_api(pag)
        self.api_ok = bool(self.api)

    def da_api(self, ano: int, mes: int) -> list[dict] | None:
        """A folha inteira do mês pela API ([] = mês sem folha); None se a API falhar (aí vale a página)."""
        if not self.api_ok:
            return None
        # O 500 da API de Vila Velha não passa com novas tentativas: vai direto para a página.
        st, txt = self.s.pedir(f"{self.api}/pessoal/servidor?exercicio={ano}&mes={mes}", repetir_5xx=False)
        if st != 200 or not txt.lstrip().startswith("["):
            self.api_ok = False
            return None
        return [{"nome": _limpo(r.get("ServidorNome")), "cargo": _limpo(r.get("CargoNome")),
                 "quadro": _limpo(r.get("QuadroNome")), "bruto": _num(r.get("RemuneracaoBruta")),
                 "liquido": _num(r.get("RemuneracaoLiquida"))} for r in json.loads(txt)]

    def da_pagina(self, ano: int, mes: int, nomes: list[str]) -> tuple[bool, list[dict]]:
        """(o mês tem folha?, as linhas da página filtrada por cada nome)."""
        url = url_do_mes(self.link, ano, mes)
        # Sem isto, o mês seguinte abriria já com "Todos" (o servidor lembra o ddlItens=9999 na sessão): 28 MB de
        # página e um __VIEWSTATE do mesmo tamanho no postback, que o servidor de Vila Velha derruba (broken pipe).
        if hasattr(self.s, "esquecer"):
            self.s.esquecer()
        st, pag = self.s.pedir(url)
        if st != 200 or "aspnetForm" not in pag:
            raise ConnectionError(f"{url}: {st}")
        visto = mes_da_pagina(pag)
        if visto is not None and visto != (ano, mes):
            return False, []  # redirecionou para outro mês: este ainda não tem folha
        if not total_servidores(pag):
            return False, []
        acao = urllib.parse.urljoin(url, html.unescape(re.search(r'<form[^>]*action="([^"]*)"', pag).group(1)))
        base = campos_do_form(pag)
        out = []
        for nome in nomes:
            f = base | {"__EVENTTARGET": P + "lkbFiltrar", "__EVENTARGUMENT": "", P + "txbPesquisa": nome,
                        P + "ucpServidor$ddlItens": "9999"}
            st, r = self.s.pedir(acao, f)
            if st != 200:
                raise ConnectionError(f"filtro por nome: {st}")
            for ln in ler_tabela(r):
                out.append({"nome": _col(ln, "SERVIDOR"), "cargo": _col(ln, "CARGO"), "quadro": _col(ln, "QUADRO"),
                            "bruto": _num(_col(ln, "REMUNERACAO BRUTA")),
                            "liquido": _num(_col(ln, "REMUNERACAO LIQUIDA"))})
        return True, out


def _primeiros_nomes(orgao: dict) -> list[str]:
    cargos = ("VEREADOR",) if orgao.get("orgao") == "camara" else ("PREFEITO", "VICE-PREFEITO")
    return sorted({n.split()[0] for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if c in cargos and n})


def _meses_para_tras(hoje: date):
    a, m = hoje.year, hoje.month
    while True:
        yield a, m
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)


def coletar(orgao: dict, meses: int, portal: Portal | None = None, hoje: date | None = None
            ) -> tuple[list[Linha], dict]:
    org = orgao.get("orgao", "")
    p = portal or Portal(orgao["link"])
    nomes: list[str] | None = None
    hoje = hoje or date.today()
    publicados, vazios, out = [], 0, []
    for ano, mes in _meses_para_tras(hoje):
        if len(publicados) >= meses or vazios >= (MESES_VAZIOS if publicados else 2 * MESES_VAZIOS):
            break
        folha = p.da_api(ano, mes)
        tem_folha = bool(folha)
        if folha is None:
            if nomes is None:
                nomes = _primeiros_nomes(orgao)
                if not nomes:
                    raise SemConsulta("a API do portal falha e não há eleitos de 2024 para filtrar a página pelo nome")
            tem_folha, folha = p.da_pagina(ano, mes, nomes)
        if not tem_folha:
            vazios += 1
            continue
        vazios = 0
        publicados.append(f"{ano}-{mes:02d}")
        vistos = set()
        for r in folha:
            m = _mandato(r["cargo"], org)
            chave = (r["nome"], r["cargo"], r["bruto"])
            if not m or chave in vistos:
                continue
            vistos.add(chave)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=org, empresa="transparenciaweb", mandato=m, nome=r["nome"],
                cargo=r["cargo"], competencia=f"{ano}-{mes:02d}", bruto=r["bruto"], liquido=r["liquido"],
                situacao=r["quadro"], fonte=url_do_mes(p.link, ano, mes), coletado_em=date.today().isoformat()))
    if not publicados:
        raise SemConsulta(f"o portal não tem folha em nenhum dos últimos {2 * MESES_VAZIOS} meses")
    return out, {"consulta": p.api if p.api_ok else p.link, "ultimo_mes": publicados[0],
                 "meses_publicados": len(publicados), "cargos": "; ".join(sorted({x.cargo for x in out}))}
