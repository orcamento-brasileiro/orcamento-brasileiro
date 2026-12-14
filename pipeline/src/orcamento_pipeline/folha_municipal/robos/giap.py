"""Robô do GIAP (Sisvetor), portais em Oracle APEX/ORDS: `<cidade>.giap.com.br/ords/<cidade>/f?p=839:8` e
`<cidade>.meumunicipio.digital/ords/<cidade>/f?p=839:97`. Os hosts `*.giap.com.br` redirecionam para
`*.sisvetor.com.br`.

Como o portal funciona (sem login; o captcha que existe no app 839 não aparece nesta consulta):
- O APEX guarda a sessão num cookie e no número que vai na URL (`f?p=<app>:<página>:<sessão>:...`). O robô abre a
  página inicial (`f?p=<app>:1`) para ter uma sessão nova e nunca reaproveita a sessão do link do PNTP.
- Um host pode servir vários órgãos (Cotia: prefeitura, Câmara, previdência e "consolidado"), escolhidos no item de
  aplicação INSTITUICAO. A escolha só vale depois de enviar a página (o "submit" que o navegador faz ao trocar o
  item); o robô envia a página inicial com a instituição do tipo certo (Câmara ou prefeitura).
- O ano é o item de aplicação GLOBAL_EXERCICIO, posto pela URL da página inicial (`...::::GLOBAL_EXERCICIO:2025`).
- A página de RH (a do link: 8 na prefeitura de São Carlos e na Câmara de Salto, 13 na Câmara de Cotia) aceita os
  itens pela URL, como o próprio portal faz nos seus links:
  `f?p=<app>:<p>:<sessão>:PESQUISAR:::P<p>_PESQUISA,P<p>_MES,P<p>_TIPO_INFO:1,<mês>,1` traz a lista de cargos do mês
  (TIPO_INFO 1 = por cargo), cada um com um link "DETALHAR" para os servidores do cargo
  (`P<p>_PESQUISA,P<p>_CARGO,...:2,<código do cargo>,...`). Só os cargos de mandato são abertos.
- Os relatórios são "classic reports"; em alguns portais vêm de 15 em 15 linhas e as páginas seguintes saem pelo
  AJAX do relatório (`wwv_flow.ajax`, `p_widget_action=paginate`), como faz o botão "Próximo".
- Colunas do detalhe: nome, local de trabalho, tipo de folha, cargo, regime ou vínculo e valores. Em São Carlos e
  Salto há "Salário Bruto" e "Salário Líquido"; na Câmara de Cotia o bruto vem repartido (remuneração, plano de
  carreira, adicionais, gratificações, funções, férias, 13º, outros créditos) e o líquido não vem: bruto = soma das
  partes e líquido = bruto − descontos. Matrícula e datas de admissão e demissão não são guardadas.
- Na Câmara de Salto o presidente vem com cargo "PRESIDENTE" e regime "VEREADORES": é vereador.
- O APEX guarda na sessão a página do relatório em que se parou: sem "RP" (reset pagination) no link, o detalhe do
  mês seguinte reabria na linha 16. Todos os links levam RP.
- Só a folha normal do mês entra: as de 13º ("Segunda Parcela 13"), férias, rescisão e adiantamento ficam de fora.
  Uma folha "Suplementar" entra junto da normal (o tipo vai em `situacao`), mas um mês sem a folha normal dos eleitos
  não conta como publicado (Cotia: dez/2026 só tem 13º; dez/2025, 13º, rescisões e uma suplementar).
- Um órgão por vez em cada host (trava): com a prefeitura e a Câmara de Cotia coletadas ao mesmo tempo, a Câmara saiu
  vazia.
- Capivari-SP (`outra:obaratec.com.br`) usa o mesmo sistema: a prefeitura funciona com este robô (prefeito e vice de
  out/2026); a Câmara está na instituição 2 do mesmo host, mas o link do PNTP é a página inicial e a página de RH
  dela não é a 8.

- São Luís (SIARH, app 1618): a consulta "Cargos e Salários" (f?p=1618:5) pede um captcha de imagem, mas a imagem é
  um SVG com os caracteres no próprio texto; o robô abre a página num Chromium (Playwright), lê o código no SVG,
  valida e baixa o CSV do mês (Ações → Fazer Download). A coluna de CPF do CSV nunca é lida; só saem prefeito, vice e
  vereador. Em 12/12/2026 só o prefeito estava na folha (a vice não aparece).

- Prefeitura de Cotia (app 1839, página 8): o detalhe da folha não mostra o nome do servidor, só matrícula, cargo e
  valores. Como cada mês tem uma única linha de PREFEITO e uma de VICE PREFEITO (matrículas fixas), o nome vem dos
  eleitos de 2024 do TSE (`nomes_eleitos`). Se um mês tiver mais de uma linha do mesmo mandato (interino), a linha
  fica sem nome.

Órgãos que este robô não cobre (SemConsulta ou erro, com o motivo):
- Taubaté (meumunicipio.digital): em 05/12/2026 todos os apps do host respondiam "Aplicativo Não Disponível".
"""

from __future__ import annotations

import csv
import html
import http.cookiejar
import io
import json
import os
import re
import ssl
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Linha, SemConsulta, eleitos_2024, mandato, sem_acento

EMPRESAS = ("outra:giap.com.br", "outra:meumunicipio.digital",
            "outra:obaratec.com.br")   # obaratec: o mesmo ORDS/APEX em capivari.obaratec.com.br (05/12/2026)   # valores da coluna `empresa` do orgaos.csv

_LINK = re.compile(r"^(https?://[^/]+/ords/[^/]+/)f\?p=(\d+):(\d+)", re.I)
# Partes do bruto quando o portal não traz a coluna "Salário Bruto" (modelo da Câmara de Cotia)
_CREDITOS = ("REMUNERACAO", "PLANO_CARREIRA", "ADICIONAIS", "GRATIFICACOES", "FUNCOES_COMISSIONADAS", "FERIAS",
             "DECIMO_SALARIO", "OUTROS_CREDITOS")
_FORA = re.compile(r"APOSENT|PENSION|INATIV")
# Um órgão por vez em cada host: em Cotia, com a prefeitura e a Câmara coletadas ao mesmo tempo (sessões APEX
# diferentes), a escolha da instituição de uma vazou para a outra e a Câmara saiu vazia.
_TRAVAS: dict[str, threading.Lock] = {}
_TRAVA_DAS_TRAVAS = threading.Lock()
# Folhas que não são o mês normal: 13º ("Segunda Parcela 13"), férias, rescisão, adiantamento
_FOLHA_EXTRA = re.compile(r"\b13\b|DECIMO|PARCELA|FERIAS|RESCIS|ADIANT")
# A folha normal do mês (nos portais vistos, "Pagamento"); sem tipo de folha, a linha vale como normal
_FOLHA_NORMAL = re.compile(r"^$|PAGAMENTO|MENSAL|NORMAL")


class Apex:
    """Uma sessão APEX: cookie, número da sessão, pausa entre chamadas e novas tentativas."""

    def __init__(self, base: str, pausa: float = 0.4, tentativas: int = 3, tempo: int = 150):
        self.base, self.pausa, self.tentativas, self.tempo = base, pausa, tentativas, tempo
        self._ultima = 0.0
        self.sessao, self.pagina, self.url = "", "", ""
        cookies = urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        self.abridor = urllib.request.build_opener(cookies)
        # *.meumunicipio.digital manda o certificado sem o intermediário. Os dados são públicos e só vão filtros:
        # nesse caso o robô repete sem conferir o certificado (como o fiorilli.py e o aos.py).
        sem = ssl.create_default_context()
        sem.check_hostname, sem.verify_mode = False, ssl.CERT_NONE
        self.abridor_sem_conferir = urllib.request.build_opener(cookies, urllib.request.HTTPSHandler(context=sem))
        self.conferir = True

    def _pedir(self, url: str, form: dict | None = None, ajax: bool = False) -> tuple[str, str]:
        h = {"User-Agent": UA, "Accept": "text/html,application/json;q=0.9,*/*;q=0.8"}
        if ajax:
            h["X-Requested-With"] = "XMLHttpRequest"
        dados = urllib.parse.urlencode(form).encode() if form is not None else None
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            abridor = self.abridor if self.conferir else self.abridor_sem_conferir
            try:
                with abridor.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.geturl(), r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    raise ConnectionError(f"{url}: HTTP {e.code}") from None
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                if self.conferir and isinstance(getattr(e, "reason", None), ssl.SSLCertVerificationError):
                    self.conferir = False
                    continue
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")

    def abrir(self, caminho: str) -> str:
        """GET de `f?p=...` (relativo à base). Guarda a página, a URL final e o número da sessão."""
        url, t = self._pedir(self.base + caminho)
        self.url, self.pagina = url, t
        if "/ords/" in url and "f?p=" in url:
            self.base = url.split("f?p=")[0]   # giap.com.br -> sisvetor.com.br
        if m := re.search(r'name="p_instance" value="(\d+)"', t):
            self.sessao = m.group(1)
        if "Aplicativo Não Disponível" in t or "Aplicativo N&#xE3;o Dispon&#xED;vel" in t:
            raise ConnectionError(f"{url}: o portal responde 'Aplicativo Não Disponível'")
        return t

    def enviar(self, pedido: str, mudar: dict[str, str]) -> str:
        """Envia a página aberta (o 'submit' do APEX) com os itens trocados e segue o redirecionamento."""
        t = self.pagina
        app, pag = _hidden(t, "p_flow_id"), _hidden(t, "p_flow_step_id")
        itens = itens_da_pagina(t) | mudar
        pj = {"pageItems": {"itemsToSubmit": [{"n": k, "v": v} for k, v in itens.items()],
                            "protected": _protegidos(t), "rowVersion": "", "formRegionChecksums": []},
              "salt": _sal(t)}
        form = {"p_flow_id": app, "p_flow_step_id": pag, "p_instance": self.sessao, "p_debug": "",
                "p_request": pedido, "p_reload_on_submit": "S",
                "p_page_submission_id": _hidden(t, "p_page_submission_id"), "p_json": json.dumps(pj)}
        _, corpo = self._pedir(f"{self.base}wwv_flow.accept?p_context={app}:{pag}:{self.sessao}", form)
        try:
            destino = json.loads(corpo).get("redirectURL") or ""
        except ValueError:
            self.pagina = corpo
            return corpo
        return self.abrir(destino.split("/")[-1] if destino else f"f?p={app}:{pag}:{self.sessao}")

    def paginar(self, pagina: str, minimo: int, maximo: int, lidas: int) -> str:
        """As linhas seguintes de um classic report (o que o botão "Próximo" pede por AJAX)."""
        m = re.search(r'apex\.widget\.report\.init\("[^"]+","([^"]+)"', pagina)
        if not m:
            return ""
        pj = {"pageItems": {"itemsToSubmit": [], "protected": _protegidos(pagina), "rowVersion": ""},
              "salt": _sal(pagina)}
        form = {"p_flow_id": _hidden(pagina, "p_flow_id"), "p_flow_step_id": _hidden(pagina, "p_flow_step_id"),
                "p_instance": self.sessao, "p_debug": "", "p_request": "PLUGIN=" + _js(m.group(1)),
                "p_widget_action": "paginate", "p_pg_min_row": str(minimo), "p_pg_max_rows": str(maximo),
                "p_pg_rows_fetched": str(lidas), "p_json": json.dumps(pj)}
        return self._pedir(self.base + "wwv_flow.ajax", form, ajax=True)[1]


# --- leitura do HTML do APEX ---

def _js(s: str) -> str:
    return s.replace("\\u002F", "/")


def _hidden(t: str, nome: str) -> str:
    m = re.search(r'name="%s" value="([^"]*)"' % re.escape(nome), t)
    return html.unescape(m.group(1)) if m else ""


def _sal(t: str) -> str:
    m = re.search(r'value="([^"]*)" id="pSalt"', t)
    return m.group(1) if m else ""


def _protegidos(t: str) -> str:
    m = re.search(r'id="pPageItemsProtected" value="([^"]*)"', t)
    return html.unescape(m.group(1)) if m else ""


def itens_da_pagina(t: str) -> dict[str, str]:
    """Os itens que o navegador mandaria ao enviar a página: inputs com nome e o valor marcado de cada select."""
    itens: dict[str, str] = {}
    for m in re.finditer(r"<(input|select|textarea)\b([^>]*)>", t):
        nome = re.search(r'\bname="([A-Z][A-Z0-9_]*)"', m.group(2))
        if not nome or nome.group(1) in itens:
            continue
        if m.group(1) == "select":
            corpo = t[m.end():t.find("</select>", m.end())]
            sel = re.search(r'<option[^>]*value="([^"]*)"[^>]*selected', corpo)
            v = sel.group(1) if sel else ""
        else:
            v = re.search(r'\bvalue="([^"]*)"', m.group(2))
            v = v.group(1) if v else ""
        itens[nome.group(1)] = html.unescape(v)
    return itens


def opcoes(t: str, item: str) -> list[tuple[str, str, bool]]:
    """(valor, texto, marcado) das opções de um select."""
    m = re.search(r'<select[^>]*\bid="%s"[^>]*>(.*?)</select>' % re.escape(item), t, re.S)
    if not m:
        return []
    return [(html.unescape(v), html.unescape(x).strip(), "selected" in (a + b))
            for a, v, b, x in re.findall(r'<option([^>]*?)value="([^"]*)"([^>]*)>([^<]*)', m.group(1))]


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def tabela(t: str) -> tuple[dict[str, str], list[dict[str, str]], list[tuple[int, int, int]]]:
    """O classic report: {id da coluna: título}, as linhas ({id: texto}, com '_href' do primeiro link) e os blocos
    de linhas (min, max, fetched) dos botões de paginação ("Próximo", "Anterior")."""
    cab = {i: _texto(x) for i, x in re.findall(r'<th\b[^>]*\bid="([^"]+)"[^>]*>(.*?)</th>', t, re.S)}
    linhas = []
    for tr in re.findall(r"<tr[^>]*>\s*(<td\b[^>]*\bheaders=.*?)</tr>", t, re.S):
        cel = {html.unescape(h).strip("'"): v
               for h, v in re.findall(r'<td\b[^>]*\bheaders="([^"]+)"[^>]*>(.*?)</td>', tr, re.S)}
        if not cel:
            continue
        linha = {k: _texto(v) for k, v in cel.items()}
        if href := re.search(r'href="(f[^"]+)"', tr):
            linha["_href"] = html.unescape(href.group(1))
        linhas.append(linha)
    u = html.unescape(t)
    blocos = [tuple(map(int, g)) for g in re.findall(r"paginate\?min=(\d+)&max=(\d+)&fetched=(\d+)", u)]
    blocos += [tuple(map(int, g)) for g in
               re.findall(r"paginate\([^)]*?min\D+(\d+)\D+max\D+(\d+)\D+fetched\D+(\d+)", u)]
    return cab, linhas, blocos


def todas_as_linhas(a: Apex, pagina: str) -> tuple[dict[str, str], list[dict[str, str]]]:
    """As linhas de um relatório, seguindo o "Próximo" até o fim."""
    cab, linhas, blocos = tabela(pagina)
    vistos = {1}
    for _ in range(200):
        seguintes = [b for b in blocos if b[0] not in vistos and b[0] > len(linhas)]
        if not seguintes:
            break
        mn, mx, lidas = min(seguintes)
        vistos.add(mn)
        parte = a.paginar(pagina, mn, mx, lidas)
        _, novas, blocos = tabela(parte)
        if not novas:
            break
        linhas += novas
    return cab, linhas


def _num(s: str | None) -> float | None:
    s = (s or "").replace("R$", "").strip()
    if not re.fullmatch(r"-?[\d.]+(,\d+)?", s):
        return None
    return float(s.replace(".", "").replace(",", "."))


def _mesa(cargo: str) -> bool:
    """Cargo da Mesa da Câmara que pode ser de vereador (o regime confirma): PRESIDENTE, 1º SECRETARIO..."""
    c = sem_acento(cargo)
    return bool(re.search(r"PRESIDENTE|SECRETARI|MESA", c)) and not re.search(
        r"ASSESSOR|CHEFE|GABINETE|DIRETOR|AGENTE|AUXILIAR|ANALISTA|TECNICO|ASSISTENTE|OFICIAL", c)


def cargo_de_interesse(cargo: str, camara: bool) -> bool:
    c = sem_acento(cargo)
    if _FORA.search(c):
        return False
    return bool(mandato(cargo) or re.search(r"AGENTE\s+POLITIC|ELETIV", c) or (camara and _mesa(cargo)))


def _col(cab: dict[str, str], *ids: str, titulo: str = "") -> str | None:
    for i in ids:
        if i in cab:
            return i
    if titulo:
        for i, x in cab.items():
            if re.search(titulo, sem_acento(x)):
                return i
    return None


def nomes_eleitos(orgao: dict) -> dict[str, str]:
    """{mandato: nome} dos eleitos de 2024 no município, para as folhas que não mostram o nome (Cotia)."""
    out: dict[str, str] = {}
    try:
        for cargo, nome in eleitos_2024(orgao.get("uf", ""), orgao.get("municipio", "")):
            m = mandato(cargo)
            if m in ("prefeito", "vice-prefeito") and m not in out:
                out[m] = nome
    except OSError:
        pass   # sem o arquivo do TSE no checkout: a coleta fica sem nome
    return out


def eleitos(cab: dict[str, str], linhas: list[dict[str, str]], camara: bool,
            sem_nome: bool = False) -> tuple[list[dict], int]:
    """As linhas do detalhe de um cargo que são de mandato ({nome, cargo, mandato, bruto, liquido, situacao}) e
    quantas de mandato ficaram de fora por serem de outra folha (13º, férias, rescisão).

    `sem_nome` vale para o detalhe que não traz a coluna do nome (Cotia): a linha entra sem nome (ele é posto depois
    pelos eleitos do TSE), e só o cargo é exigido."""
    c_nome = _col(cab, "NOME")
    c_cargo = _col(cab, "CARGO", "DESC_CARGO")
    c_local = _col(cab, "LOCAL_TRABALHO", "DESC_LOCAL")
    c_reg = _col(cab, "REGIME", "VINCULO")
    c_tipo = _col(cab, "TIPO_FOLHA")
    c_bruto = _col(cab, titulo=r"BRUTO")
    c_liq = _col(cab, "LIQUIDO", titulo=r"LIQUIDO")
    c_desc = _col(cab, "DESCONTO", "DESCONTOS")
    out, extras, vistas = [], 0, set()
    for r in linhas:
        chave = tuple(sorted((k, v) for k, v in r.items() if k != "_href"))
        if chave in vistas:
            continue
        vistas.add(chave)
        nome = r.get(c_nome or "", "").strip()
        cargo = r.get(c_cargo or "", "").strip()
        if not cargo or (not nome and not sem_nome):
            continue   # a linha de total
        regime, local = r.get(c_reg or "", "").strip(), r.get(c_local or "", "").strip()
        if _FORA.search(sem_acento(f"{cargo} {regime} {local}")):
            continue
        mand = mandato(cargo)
        if not mand and camara and re.search(r"VEREAD", sem_acento(f"{regime} {local}")):
            mand = "vereador"
        if not mand or (mand == "vereador") != camara:
            continue   # prefeito na folha de uma Câmara (ou vereador na da prefeitura) é a folha do órgão errado
        tipo = r.get(c_tipo or "", "").strip()
        if _FOLHA_EXTRA.search(sem_acento(tipo)):
            extras += 1
            continue
        if c_bruto:
            bruto = _num(r.get(c_bruto))
        else:
            partes = [_num(r.get(k)) for k in _CREDITOS if k in cab]
            bruto = round(sum(p or 0 for p in partes), 2) if any(p is not None for p in partes) else None
        if c_liq:
            liquido = _num(r.get(c_liq))
        else:
            desc = _num(r.get(c_desc or ""))
            liquido = round(bruto - desc, 2) if bruto is not None and desc is not None else None
        situacao = "; ".join(x for x in (tipo, regime) if x and x != "-")
        out.append({"nome": nome, "cargo": cargo, "mandato": mand, "bruto": bruto, "liquido": liquido,
                    "situacao": situacao, "normal": bool(_FOLHA_NORMAL.search(sem_acento(tipo)))})
    return out, extras


# --- o órgão ---

def _abrir_orgao(orgao: dict, apex: Apex | None = None) -> tuple[Apex, str, str]:
    link = (orgao.get("link") or "").strip()
    m = _LINK.match(link)
    if not m:
        raise SemConsulta(f"link fora do padrão do APEX (/ords/<cidade>/f?p=<app>:<página>): {link}")
    a = apex or Apex(m.group(1))
    app, pag = m.group(2), m.group(3)
    if pag == "1":
        if orgao["orgao"] == "camara":   # em Cotia a Câmara tem página própria (13); a 8 é a da prefeitura
            raise SemConsulta(f"o link é a página inicial do portal ({link}) e não diz qual é a página de RH da Câmara")
        pag = "8"   # o link é a página inicial: a de RH da prefeitura é a 8 (como em São Carlos)
    inicio = a.abrir(f"f?p={app}:1")
    if "SIARH" in inicio:
        raise SemConsulta("portal SIARH (app 1618): a consulta da remuneração (f?p=1618:5) pede captcha; os dados "
                          "abertos da página 6 (sem captcha) não trazem prefeito nem vice-prefeito")
    camara = orgao["orgao"] == "camara"
    inst = [(v, x) for v, x, _ in opcoes(inicio, "INSTITUICAO") if v]
    if len(inst) > 1:
        alvo = [v for v, x in inst if bool(re.search(r"CAMARA|LEGISLAT", sem_acento(x))) == camara
                and re.search(r"CAMARA|PREFEITURA|MUNICIPIO", sem_acento(x))
                and not re.search(r"PREV|CONSOLID", sem_acento(x))]
        if not alvo:
            raise SemConsulta(f"nenhuma instituição do portal é {'a Câmara' if camara else 'a prefeitura'}: "
                              + "; ".join(x for _, x in inst))
        marcada = [v for v, _, s in opcoes(inicio, "INSTITUICAO") if s]
        if marcada != alvo[:1]:
            t = a.enviar("INSTITUICAO", {"INSTITUICAO": alvo[0]})
            if [v for v, _, s in opcoes(t, "INSTITUICAO") if s] != alvo[:1]:
                raise ConnectionError(f"o portal não trocou a instituição para {alvo[0]}")
    return a, app, pag


def _ano(a: Apex, app: str, ano: int) -> None:
    t = a.abrir(f"f?p={app}:1:{a.sessao}::::GLOBAL_EXERCICIO:{ano}")
    marcado = [v for v, _, s in opcoes(t, "GLOBAL_EXERCICIO") if s]
    anos = [v for v, _, _ in opcoes(t, "GLOBAL_EXERCICIO")]
    if anos and str(ano) not in anos:
        raise LookupError(ano)
    if marcado and marcado != [str(ano)]:
        raise ConnectionError(f"o portal não trocou o ano para {ano} (ficou {marcado[0]})")


def _cargos_do_mes(a: Apex, app: str, pag: str, mes: int) -> tuple[str, list[dict[str, str]]]:
    p = f"P{pag}_"
    # RP no lugar do "limpar cache" zera a paginação que o APEX guarda na sessão (senão o relatório reabre na
    # página em que ficou no mês anterior)
    t = a.abrir(f"f?p={app}:{pag}:{a.sessao}:PESQUISAR::RP:{p}PESQUISA,{p}MES,{p}TIPO_INFO:1,{mes},1")
    if f'id="{p}TIPO_INFO"' not in t:
        raise SemConsulta(f"a página {app}:{pag} não é a consulta de RH por cargo do GIAP")
    cab, linhas = todas_as_linhas(a, t)
    return t, [r for r in linhas if r.get("DESC_CARGO") and r.get("_href")]


def _detalhe(a: Apex, href: str) -> tuple[dict[str, str], list[dict[str, str]]]:
    # O link do portal às vezes vem sem a sessão (f?p=839:8::PESQUISAR...): põe a sessão atual
    partes = href.split(":")
    if len(partes) > 2 and not partes[2]:
        partes[2] = a.sessao
    if len(partes) > 5 and not partes[5]:
        partes[5] = "RP"
    return todas_as_linhas(a, a.abrir(":".join(partes)))


def _antes(ano: int, mes: int, n: int) -> tuple[int, int]:
    i = ano * 12 + (mes - 1) - n
    return i // 12, i % 12 + 1


# --- SIARH (app 1618, São Luís): captcha de imagem (SVG) + "Cargos e Salários" --------------------------------
#
# A consulta de remuneração do SIARH (f?p=1618:5) pede um captcha de imagem. A imagem é um SVG cujo texto são os
# próprios caracteres do código (`<text>`), então não precisa de serviço de captcha: o navegador lê o SVG e digita.
# Depois de validado, o relatório "Cargos e Salários" traz a folha do mês; o download em CSV (Ações → Fazer
# Download) tem nome, cargo, proventos, descontos e líquido. A coluna de CPF nunca é lida: só são tiradas as colunas
# de nome, cargo e valores, e ainda assim só as linhas de prefeito, vice e vereador.

_SIARH = re.compile(r"[?&]p=1618:", re.I)
_SIARH_CODIGO = re.compile(r'<text[^>]*>([^<]+)</text>')
_SIARH_COLUNAS = {"nome": "Funcionário", "cargo": "Cargo Origem", "bruto": "Proventos", "liquido": "Liquido"}


def _siarh_pagina5(pg, url5: str) -> None:
    pg.goto(url5, wait_until="domcontentloaded", timeout=90_000)
    try:
        pg.wait_for_selector("#P5_INSTITUICAO", timeout=30_000)
    except Exception:  # noqa: BLE001 — a página inicial do SIARH pode vir sem a consulta
        raise SemConsulta(f"o SIARH não abriu a consulta 'Cargos e Salários' ({url5})") from None


def _siarh_instituicao(pg, orgao: dict) -> str:
    """O valor do select P5_INSTITUICAO do órgão (a prefeitura, não a companhia de limpeza)."""
    opcoes = pg.eval_on_selector_all(
        "#P5_INSTITUICAO option",
        "els => els.map(e => ({v: e.value, t: (e.textContent || '').toUpperCase()}))")
    alvo = "CAMARA" if orgao.get("orgao") == "camara" else "PREFEITURA"
    for o in opcoes:
        if o["v"] and alvo in o["t"]:
            return o["v"]
    return next((o["v"] for o in opcoes if o["v"]), "")


def _siarh_baixar_csv(pg) -> str:
    reg = pg.evaluate("() => { const e = document.querySelector('input[type=search]');"
                      " return e ? e.id.replace('_search_field', '') : ''; }")
    if not reg:
        return ""
    pg.locator(f"#{reg}_actions_button").click()
    pg.wait_for_timeout(700)
    pg.get_by_text("Fazer Download", exact=True).first.click()
    pg.wait_for_timeout(1200)
    dialogo = pg.locator("[role=dialog]:visible")
    with pg.expect_download(timeout=90_000) as espera:
        dialogo.get_by_role("button", name="Fazer Download").last.click()
    baixado = espera.value
    caminho = tempfile.mktemp(suffix=".csv")
    baixado.save_as(caminho)
    try:
        with open(caminho, "rb") as arquivo:
            return arquivo.read().decode("latin-1", "replace")
    finally:
        try:
            os.unlink(caminho)
        except OSError:
            pass


def _siarh_folha_mes(pg, base: str, app: str, inst: str, ano: int, mes: int) -> list[dict]:
    """A folha do mês no SIARH: abre a consulta, resolve o captcha e baixa o CSV. Vazio se o mês não publicou."""
    url5 = f"{base}f?p={app}:5"
    for _ in range(3):
        _siarh_pagina5(pg, url5)
        try:
            pg.select_option("#P5_INSTITUICAO", inst)
            pg.select_option("#P5_EXERCICIO", str(ano))
            pg.select_option("#P5_MES", str(mes))
        except Exception:  # noqa: BLE001 — o ano/mês não existe no portal
            return []
        pg.get_by_title("Pesquisar").first.click()
        try:
            pg.wait_for_selector("#P5_CAPTCHA_DIGITADO", state="visible", timeout=15_000)
        except Exception:  # noqa: BLE001
            continue
        svg = pg.request.get(f"{base}f?p={app}:0::APPLICATION_PROCESS%3DCAPTCHA_IMAGE").text()
        codigo = "".join(_SIARH_CODIGO.findall(svg))
        if not codigo:
            continue
        pg.fill("#P5_CAPTCHA_DIGITADO", codigo)
        try:
            with pg.expect_navigation(timeout=60_000):
                pg.get_by_role("button", name="Validar").click()
        except Exception:  # noqa: BLE001 — captcha errado: a página não navega
            continue
        pg.wait_for_timeout(1000)
        try:
            bruto = _siarh_baixar_csv(pg)
        except Exception:  # noqa: BLE001 — captcha recusado ou relatório sem download
            continue
        if bruto:
            return _siarh_ler_csv(bruto)
    return []


def _siarh_ler_csv(texto: str) -> list[dict]:
    """As linhas do CSV, sem nunca tocar na coluna de CPF."""
    leitor = csv.reader(io.StringIO(texto), delimiter=";")
    try:
        cab = next(leitor)
    except StopIteration:
        return []
    col = {campo: next((i for i, c in enumerate(cab) if c.strip() == nome), None)
           for campo, nome in _SIARH_COLUNAS.items()}
    if any(v is None for v in col.values()):
        return []
    out = []
    for linha in leitor:
        if len(linha) <= max(col.values()):
            continue
        out.append({campo: linha[i].strip() for campo, i in col.items()})
    return out


def _coletar_siarh(orgao: dict, meses: int, hoje: date) -> tuple[list[Linha], dict]:
    try:
        from playwright.sync_api import sync_playwright   # grupo opcional `atende`
    except ImportError as erro:
        raise SemConsulta("o SIARH (app 1618) tem captcha e exige navegador (grupo opcional `atende`)") from erro

    link = (orgao.get("link") or "").strip()
    quero = {"camara": {"vereador"}, "prefeitura": {"prefeito", "vice-prefeito"}}.get(
        orgao["orgao"], {"prefeito", "vice-prefeito", "vereador"})
    out: list[Linha] = []
    publicados: list[tuple[int, int]] = []
    cargos: set[str] = set()
    vistos: set[tuple[int, int, str, str]] = set()
    coletado_em = date.today().isoformat()
    with sync_playwright() as pw:
        navegador = pw.chromium.launch(headless=True)
        pg = navegador.new_page(accept_downloads=True)
        try:
            pg.goto(link, wait_until="domcontentloaded", timeout=90_000)
            achado = re.search(r"f\?p=(\d+):", pg.url or "")
            app = achado.group(1) if achado else "1618"
            base = (pg.url or "").split("f?p=")[0]
            if not base:
                raise SemConsulta(f"o SIARH não abriu o endereço do portal: {link}")
            _siarh_pagina5(pg, f"{base}f?p={app}:5")
            inst = _siarh_instituicao(pg, orgao)
            for i in range(max(1, meses) + 3):
                if len(publicados) >= meses and out:
                    break
                ano, mes = _antes(hoje.year, hoje.month, i)
                regs = _siarh_folha_mes(pg, base, app, inst, ano, mes)
                eleitos = []
                for r in regs:
                    m = mandato(r["cargo"])
                    if m not in quero:
                        continue
                    chave = (ano, mes, r["nome"], r["cargo"])
                    if chave in vistos:
                        continue
                    vistos.add(chave)
                    cargos.add(r["cargo"])
                    eleitos.append(r)
                if not regs:
                    continue
                publicados.append((ano, mes))
                for r in eleitos:
                    out.append(Linha(
                        ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                        municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="giap",
                        mandato=mandato(r["cargo"]), nome=r["nome"], cargo=r["cargo"],
                        competencia=f"{ano}-{mes:02d}", bruto=_num(r["bruto"]), liquido=_num(r["liquido"]),
                        situacao="", fonte=f"{base}f?p={app}:5", coletado_em=coletado_em))
        finally:
            navegador.close()
    if not publicados:
        raise SemConsulta(f"o SIARH ({link}) não publicou folha nos últimos meses")
    ultimo = max(publicados)
    resumo = {"consulta": f"SIARH (Cargos e Salários, captcha de imagem SVG): {link}",
              "ultimo_mes": f"{ultimo[0]}-{ultimo[1]:02d}", "meses_publicados": len(publicados),
              "cargos": "; ".join(sorted(cargos))}
    return out, resumo


def coletar(orgao: dict, meses: int, hoje: date | None = None, apex: Apex | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    if apex is None and _SIARH.search(orgao.get("link") or ""):
        return _coletar_siarh(orgao, meses, hoje or date.today())
    host = urllib.parse.urlsplit((orgao.get("link") or "").strip()).netloc.lower()
    with _TRAVA_DAS_TRAVAS:
        trava = _TRAVAS.setdefault(host, threading.Lock())
    with trava:
        return _coletar(orgao, meses, hoje, apex)


def _coletar(orgao: dict, meses: int, hoje: date | None, apex: Apex | None) -> tuple[list[Linha], dict]:
    hoje = hoje or date.today()
    a, app, pag = _abrir_orgao(orgao, apex)
    camara = orgao["orgao"] == "camara"
    resumo = {"consulta": f"{a.base}f?p={app}:{pag}", "ultimo_mes": "", "meses_publicados": 0, "cargos": ""}
    fonte = f"{a.base}f?p={app}:{pag}"
    por_mes: dict[tuple[int, int], list[dict]] = {}
    ano_aberto, conferiu_nome, sem_nome, tse, vazios = None, False, False, {}, 0
    for n in range(meses + 18):
        ano, mes = _antes(hoje.year, hoje.month, n)
        if ano != ano_aberto:
            try:
                _ano(a, app, ano)
            except LookupError:
                break   # o portal não tem este exercício
            ano_aberto = ano
        _, cargos = _cargos_do_mes(a, app, pag, mes)
        if not cargos:
            if por_mes:
                vazios += 1
                if vazios >= 3:
                    break
            continue
        vazios = 0
        if not conferiu_nome:   # com um cargo de mandato, se houver (o detalhe dele é aberto de qualquer jeito)
            prova = [c for c in cargos if cargo_de_interesse(c["DESC_CARGO"], camara)] or cargos
            cab, _ = _detalhe(a, prova[0]["_href"])
            if "NOME" not in cab:
                if camara:
                    raise SemConsulta(f"o detalhe da folha (f?p={app}:{pag}) não mostra o nome do servidor, só "
                                      "matrícula, cargo e valores")
                # Prefeitura de Cotia: o detalhe não traz o nome; prefeito e vice saem dos eleitos de 2024 do TSE.
                sem_nome = True
            conferiu_nome = True
        achados, extras = [], 0
        for c in cargos:
            if cargo_de_interesse(c["DESC_CARGO"], camara):
                cab, linhas = _detalhe(a, c["_href"])
                e, x = eleitos(cab, linhas, camara, sem_nome)
                achados += e
                extras += x
        if sem_nome and achados:
            if not tse:
                tse = nomes_eleitos(orgao)
            por_mandato: dict[str, int] = {}
            for e in achados:
                por_mandato[e["mandato"]] = por_mandato.get(e["mandato"], 0) + 1
            for e in achados:   # só dá nome quando há uma única linha daquele mandato no mês
                if not e["nome"] and por_mandato[e["mandato"]] == 1:
                    e["nome"] = tse.get(e["mandato"], "")
        if (achados or extras) and not any(e["normal"] for e in achados):
            continue   # o mês só tem a folha do 13º, de férias ou uma suplementar: a folha do mês não saiu
        por_mes[(ano, mes)] = achados
        if len(por_mes) >= meses:
            break
    if not por_mes:
        return [], resumo
    ultimo = max(por_mes)
    resumo["ultimo_mes"] = f"{ultimo[0]}-{ultimo[1]:02d}"
    resumo["meses_publicados"] = len(por_mes)
    out, cargos_vistos = [], set()
    coletado_em = date.today().isoformat()
    for (ano, mes), achados in sorted(por_mes.items(), reverse=True):
        for e in achados:
            cargos_vistos.add(e["cargo"])
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                orgao=orgao["orgao"], empresa="giap", mandato=e["mandato"], nome=e["nome"], cargo=e["cargo"],
                competencia=f"{ano}-{mes:02d}", bruto=e["bruto"], liquido=e["liquido"], situacao=e["situacao"],
                fonte=fonte, coletado_em=coletado_em))
    resumo["cargos"] = "; ".join(sorted(cargos_vistos))
    return out, resumo
