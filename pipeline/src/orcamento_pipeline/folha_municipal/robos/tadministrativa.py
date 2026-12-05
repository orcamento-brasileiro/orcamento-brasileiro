"""Robô da transparenciadministrativa.com.br: 25 prefeituras e Câmaras do MA.

Quem faz: a Workcenter Consultoria (J W Carneiro Lopes, São Luís), a mesma empresa da administracaopublica.com.br e
da inforfolha.com.br (os três domínios estão no nome dela ou da família no registro.br). O sistema da folha é o
InforFolha (página JSF/PrimeFaces `/inforfolha/contracheque/remuneracao.xhtml?token=<órgão>`).

O que achamos em 05/12/2026:
- `www.transparenciadministrativa.com.br` responde 503 em todas as páginas (o servidor está fora do ar).
- A maioria dos órgãos mudou para o portal novo da Workcenter: a página de transparência do site do órgão
  (`<site>/transparencia`) traz o link `administracaopublica.com.br/v2/folhadomaranhao?token=...`. Nesse caso este
  robô usa o robô `admpublica` com esse link (mesma leitura, mesmo cuidado com o CPF).
- Os outros ficam no InforFolha antigo. O mesmo token abre em `www.inforfolha.com.br` (outro servidor da empresa),
  às vezes só com meses antigos (parados em 2023) ou sem nenhum mês.

Como a página do InforFolha faz, sem captcha nem login:
- O GET já traz o mês mais recente inteiro na tabela "Relação nominal" (`...RelacaoNominal_data`): matrícula, CPF
  escondido (***.123.456.**-**), nome, admissão, cargo, função, lotação, vínculo, folha, carga horária, vencimento,
  desconto e líquido. A lista de meses está no `<select ...periodo_input>` (valor = um UUID, texto "Julho - 2023").
- Outro mês: POST parcial do JSF (`itemSelect` no período) para o `action` do formulário (que leva o
  `;jsessionid=`), com o `javax.faces.ViewState` da página. A resposta traz a mesma tabela para o mês escolhido.
- A coluna "Folha" diz o tipo: fica só a folha mensal ("Folha de Pagamento Mensal", "... FOLHA NORMAL"); férias,
  13º, complementar e piso da enfermagem ficam de fora. Duas linhas mensais do mesmo eleito no mês são somadas.
Do CPF escondido nada é guardado: o robô copia de cada linha só nome, cargo, folha e valores.
"""

from __future__ import annotations

import html
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Http, Linha, SemConsulta, mandato
from . import admpublica

EMPRESAS = ("outra:transparenciadministrativa.com.br",)
HOSTS = ("www.transparenciadministrativa.com.br", "www.inforfolha.com.br")
PAGINA = "http://{host}/inforfolha/contracheque/remuneracao.xhtml?token={token}"
FORM = "formrRemuneraoCaoadastro"
TABELA = f"{FORM}:j_idt28:dataTableFuncionarioLotacaoLancamentoRelacaoNominal_data"
LANCAMENTOS = f"{FORM}:j_idt28:dataTableFuncionarioLotacaoLancamento_data"   # 10 por página, com ano e mês
NOVO = re.compile(r"administracaopublica\.com\.br/v2/(folhado[a-z]+)(?:/relacao-nominal)?\?token=([0-9A-Za-z]+)")
MENSAL = re.compile(r"MENSAL|NORMAL", re.I)
MESES = {m: i for i, m in enumerate(
    ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
     "NOVEMBRO", "DEZEMBRO"], 1)}

_TRAVA = threading.Lock()   # uma chamada por vez nos servidores do InforFolha


class HttpForm(Http):
    """comum.Http com corpo de formulário (application/x-www-form-urlencoded), que o JSF pede."""

    def formulario(self, url: str, campos: dict, cabecalhos: dict | None = None) -> tuple[int, bytes]:
        h = {"User-Agent": UA, "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"} | (cabecalhos or {})
        dados = urllib.parse.urlencode(campos).encode()
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read()
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


_HTTP = HttpForm(pausa=1.5, tentativas=2, tempo=90)
_HTTP_SITE = Http(pausa=1.0, tentativas=2, tempo=30)


class Portal:
    """O InforFolha: GET da página do órgão e POST da troca de mês, uma chamada por vez."""

    def __init__(self, http: HttpForm | None = None):
        self.http = http or _HTTP

    def get(self, url: str) -> tuple[int, str]:
        with _TRAVA:
            st, corpo = self.http.chamar(url, cabecalhos={"Accept": "text/html"})
        return st, corpo.decode("utf-8", "replace")

    def post(self, url: str, campos: dict) -> str:
        with _TRAVA:
            st, corpo = self.http.formulario(url, campos, {"Faces-Request": "partial/ajax",
                                                          "X-Requested-With": "XMLHttpRequest"})
        if st >= 400:
            raise ConnectionError(f"{st} ao trocar o mês em {url}")
        return corpo.decode("utf-8", "replace")


class Site:
    """O site do próprio órgão (para achar o link do portal novo)."""

    def __init__(self, http: Http | None = None):
        self.http = http or _HTTP_SITE

    def pagina(self, url: str) -> str:
        try:
            st, corpo = self.http.chamar(url, cabecalhos={"Accept": "text/html"})
        except ConnectionError:
            return ""
        return corpo.decode("utf-8", "replace") if st < 400 else ""


def _variantes(site: str) -> list[str]:
    """O site como está no orgaos.csv e com/sem 'www.' (há site cujo www não existe no DNS)."""
    s = (site or "").strip().rstrip("/")
    if not s:
        return []
    u = urllib.parse.urlparse(s if "://" in s else "https://" + s)
    host = u.netloc
    outro = host[4:] if host.startswith("www.") else "www." + host
    return [f"{u.scheme}://{host}", f"{u.scheme}://{outro}"]


def link_novo(orgao: dict, site: Site) -> str | None:
    """O link da folha no portal novo (administracaopublica.com.br), se o site do órgão apontar para ele."""
    for base in _variantes(orgao.get("site", "")):
        for caminho in ("/transparencia", ""):
            m = NOVO.search(site.pagina(base + caminho))
            if m:
                return f"https://administracaopublica.com.br/v2/{m.group(1)}?token={m.group(2)}"
    return None


def ler_token(link: str) -> str:
    t = re.search(r"[?&]token=([0-9A-Za-z-]+)", link or "")
    if not t:
        raise SemConsulta(f"link sem token: {link}")
    return t.group(1)


def _texto(celula: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", celula))).strip()


def _periodo(texto: str) -> tuple[int, int] | None:
    m = re.match(r"\s*([A-Za-zÇç]+)\s*-\s*(\d{4})", texto)
    if not m:
        return None
    mes = MESES.get(m.group(1).upper().replace("Ç", "C").replace("ç", "C"))
    return (int(m.group(2)), mes) if mes else None


def ler_pagina(texto: str) -> dict:
    """Meses, campos do formulário e as pessoas da tabela "Relação nominal" (sem CPF nem matrícula)."""
    periodos = []
    sel = re.search(r'name="' + re.escape(FORM) + r':periodo_input"[^>]*>(.*?)</select>', texto, re.S)
    for valor, rotulo in re.findall(r'<option value="([^"]+)"[^>]*>([^<]*)</option>', sel.group(1) if sel else ""):
        p = _periodo(rotulo)
        if p:
            periodos.append((p, valor))
    vs = re.search(r'name="javax\.faces\.ViewState"[^>]*value="([^"]+)"', texto) or \
        re.search(r'<update id="[^"]*javax\.faces\.ViewState[^"]*"><!\[CDATA\[([^\]]+)\]\]>', texto)
    acao = re.search(r'<form id="' + re.escape(FORM) + r'"[^>]*action="([^"]+)"', texto)
    sel_u = re.search(r'e:"itemSelect",p:"' + re.escape(FORM) + r':periodo",u:"([^"]+)"', texto)
    pessoas = []
    i = texto.find(f'id="{TABELA}"')
    if i >= 0:
        corpo = texto[i:texto.find("</tbody>", i)]
        for linha in re.findall(r"<tr data-ri=\"\d+\"[^>]*>(.*?)</tr>", corpo, re.S):
            c = [_texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", linha, re.S)]
            if len(c) < 13:
                continue
            # 0 matrícula, 1 CPF (escondido), 2 nome, 3 admissão, 4 cargo, 5 função, 6 lotação, 7 vínculo, 8 folha,
            # 9 carga horária, 10 vencimento, 11 desconto, 12 líquido. Só o que serve é copiado.
            pessoas.append({"nome": c[2], "cargo": c[4], "funcao": c[5], "folha": c[8],
                            "bruto": _num(c[10]), "liquido": _num(c[12])})
    mostrado = None
    i = texto.find(f'id="{LANCAMENTOS}"')
    if i >= 0:
        linha = re.search(r"<tr data-ri=\"\d+\"[^>]*>(.*?)</tr>", texto[i:texto.find("</tbody>", i)], re.S)
        c = [_texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", linha.group(1), re.S)] if linha else []
        if len(c) >= 14:   # ... 11 folha, 12 ano, 13 período (nome do mês)
            mostrado = _periodo(f"{c[13]} - {c[12]}")
    return {"periodos": periodos, "mostrado": mostrado, "viewstate": vs.group(1) if vs else None,
            "acao": html.unescape(acao.group(1)) if acao else None, "render": sel_u.group(1) if sel_u else None,
            "orgao": (re.search(r'j_idt23" class="ui-outputlabel[^>]*>([^<]*)', texto) or [None, ""])[1].strip(),
            "pessoas": pessoas}


def _num(v: str) -> float | None:
    v = (v or "").strip()
    if not v:
        return None
    try:
        return float(v.replace(".", "").replace(",", "."))
    except ValueError:
        return None


def _cargo_eleito(p: dict) -> str | None:
    for c in (p["cargo"], p["funcao"]):
        if mandato(c):
            return c
    return None


def coletar(orgao: dict, meses: int, site: Site | None = None, portal: Portal | None = None,
            portal_novo: admpublica.Portal | None = None) -> tuple[list[Linha], dict]:
    novo = link_novo(orgao, site or Site())
    if novo:
        try:
            linhas, resumo = admpublica.coletar({**orgao, "link": novo}, meses, portal_novo)
        except SemConsulta as e:
            # portal novo ainda vazio (Santo Amaro do Maranhão, 12/2026): fica o InforFolha, se tiver meses
            try:
                linhas, resumo = coletar_inforfolha(orgao, meses, portal or Portal())
            except (SemConsulta, ConnectionError):
                raise SemConsulta(f"mudou para {novo}, mas lá: {e}") from None
            resumo["consulta"] += f"; o portal novo {novo} está sem meses"
            return linhas, resumo
        resumo["consulta"] = f"mudou para {novo} ({resumo['consulta']})"
        return linhas, resumo
    return coletar_inforfolha(orgao, meses, portal or Portal())


def coletar_inforfolha(orgao: dict, meses: int, portal: Portal) -> tuple[list[Linha], dict]:
    token = ler_token(orgao["link"])
    falhas = []
    for host in HOSTS:
        url = PAGINA.format(host=host, token=token)
        try:
            st, texto = portal.get(url)
        except ConnectionError as e:
            falhas.append(f"{host}: {e}")
            continue
        if st >= 400 or f'id="{FORM}"' not in texto:
            falhas.append(f"{host}: {st}")
            continue
        return _coletar_pagina(orgao, meses, portal, url, host, texto)
    raise ConnectionError("InforFolha fora do ar: " + "; ".join(falhas))


def _coletar_pagina(orgao, meses, portal, url, host, texto):
    primeira = ler_pagina(texto)
    periodos = sorted(primeira["periodos"], reverse=True)
    if not periodos:
        raise SemConsulta(f"InforFolha ({host}) sem nenhum mês publicado")
    alvo = periodos[:meses]
    resumo = {"consulta": f"inforfolha ({host})", "meses_publicados": len(periodos),
              "ultimo_mes": f"{alvo[0][0][0]}-{alvo[0][0][1]:02d}", "cargos": ""}
    acao = urllib.parse.urljoin(url, primeira["acao"] or "")
    viewstate = primeira["viewstate"]
    mostrado = primeira["mostrado"]   # o mês que o GET já traz (o mais recente)
    hoje = date.today().isoformat()
    juntas: dict[tuple, Linha] = {}
    fora: set[str] = set()
    for (ano, mes), valor in alvo:
        if (ano, mes) == mostrado:
            pag = primeira
        else:
            resp = portal.post(acao, {
                "javax.faces.partial.ajax": "true", "javax.faces.source": f"{FORM}:periodo",
                "javax.faces.partial.execute": f"{FORM}:periodo", "javax.faces.partial.render": primeira["render"] or "",
                "javax.faces.behavior.event": "itemSelect", "javax.faces.partial.event": "itemSelect",
                FORM: FORM, f"{FORM}:periodo_input": valor, "javax.faces.ViewState": viewstate or ""})
            pag = ler_pagina(resp)
            if pag["mostrado"] not in (None, (ano, mes)):
                raise ConnectionError(f"pedi {mes:02d}/{ano} e o portal mostrou {pag['mostrado']}")
            viewstate = pag["viewstate"] or viewstate
        for p in pag["pessoas"]:
            cargo = _cargo_eleito(p)
            if not cargo:
                continue
            if not MENSAL.search(p["folha"]):
                fora.add(p["folha"])
                continue
            chave = (p["nome"], cargo, ano, mes)
            if chave in juntas:
                j = juntas[chave]
                j.bruto = None if j.bruto is None and p["bruto"] is None else round((j.bruto or 0) + (p["bruto"] or 0), 2)
                j.liquido = None if j.liquido is None and p["liquido"] is None else \
                    round((j.liquido or 0) + (p["liquido"] or 0), 2)
                continue
            juntas[chave] = Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                orgao=orgao["orgao"], empresa="inforfolha", mandato=mandato(cargo), nome=p["nome"], cargo=cargo,
                competencia=f"{ano}-{mes:02d}", bruto=p["bruto"], liquido=p["liquido"], situacao="", fonte=url,
                coletado_em=hoje)
    if fora:
        resumo["consulta"] += f" (fora: {', '.join(sorted(fora))})"
    out = list(juntas.values())
    resumo["cargos"] = "; ".join(sorted({x.cargo for x in out}))
    return out, resumo
