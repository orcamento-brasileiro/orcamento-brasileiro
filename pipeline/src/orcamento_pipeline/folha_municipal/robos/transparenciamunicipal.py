"""Robô dos portais transparenciamunicipal.online: prefeituras e Câmaras de Pernambuco.

Cada órgão tem um subdomínio (`<cidade>.pe.transparenciamunicipal.online/app/pe/<cidade>/<1|2>/...`; 1 é a
prefeitura, 2 a Câmara). Em 12/2026 todos esses endereços respondem 403 com o desafio anti-robô da Cloudflare
("Just a moment...", cabeçalho `cf-mitigated: challenge`) em qualquer caminho, para o cliente HTTP e para o curl; só
passa executando o JavaScript do desafio num navegador. O robô abre a página de remuneração no **Bright Data Scraping
Browser** (Playwright via CDP, `BRIGHTDATA_BROWSER_WSS`): a Cloudflare cai em ~30 s e as chamadas seguintes saem
dentro da página (`fetch`), no mesmo IP e com os cookies (`cf_clearance`) da sessão. Sem o Bright Data, o órgão fica
`sem-consulta` com o motivo.

A página `/servidores/remuneracao-dos-servidores` já vem renderizada no servidor (os ~50 primeiros servidores) e o
resto chega por `POST /get_remuneracaoservidores` (o DataTables da página), com os tokens `_token`/`snife` tirados do
HTML e os campos `ano`, `mes`, `tipofolha` e `do_search=true`. A resposta é
`{"result": true, "dados": [{"nome", "cargo", "total_bruto", "total_liquido", ...}]}`; `total_bruto` é o bruto
("Vantagens") e `total_liquido` o líquido. A resposta também traz o CPF — que o robô nunca lê nem guarda.

Alguns órgãos publicam em domínio próprio (`transparencia.<cidade>.pe.gov.br` ou `*.pe.leg.br`). O mesmo portal está
em `<cidade>.pe.transparenciamunicipal.online` (o slug do caminho sem hífens), que é o host que o robô usa: o
`.gov.br`/`.leg.br` exige KYC no Bright Data e fica bloqueado. O Cabo de Santo Agostinho usa outro relatório ("Folha
dos Servidores e Estagiários") nessa empresa e fica `sem-consulta`.

Google Chrome real (14/12/2026): em alguns órgãos a Cloudflare bloqueia o Bright Data ("Attention Required", Vitória
de Santo Antão em 12/12). Só nos órgãos de `CHROME_REAL`, que o usuário liberou um a um, o robô abre então o Google
Chrome instalado, conectado por CDP como no robô de Ilhéus (`ilheus._chrome`): o desafio cai sozinho num navegador
normal, e as consultas seguem pelo mesmo `fetch` dentro da página. Vale quando o Bright Data falha ou não está
configurado; nos outros órgãos nada muda. Precisa de display e do Chrome instalado (no Mac, o caminho padrão).

O CPF que a resposta traz é descartado dentro da página: só nome, cargo, bruto e líquido chegam ao Python.
"""

from __future__ import annotations

import os
import re
import time
from urllib.parse import urlsplit, urlunsplit

from ...fontes import CONTEXTO_TLS
from ..comum import Http, Linha, SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:transparenciamunicipal.online",)
# A barreira do portal, para o índice de transparência verificada (comum.BARREIRAS): desafio da Cloudflare antes da página.
BARREIRA = "anti-robo"
EMPRESA = "transparenciamunicipal"

# Órgãos em que o usuário liberou passar a Cloudflare num Google Chrome real (14/12/2026), um a um. Nos outros, o
# robô segue só com o Bright Data (ou fica sem-consulta sem ele).
CHROME_REAL = {
    ("PE", "Vitória de Santo Antão", "prefeitura"),
    ("PE", "São Lourenço da Mata", "prefeitura"),
    ("PE", "São Lourenço da Mata", "camara"),
}
DESAFIO = ("desafio anti-robô da Cloudflare ('Just a moment...', 403) em todo o portal; só passa com o JavaScript do "
           "desafio num navegador real (Bright Data Scraping Browser, defina BRIGHTDATA_BROWSER_WSS)")

# Marcas da página de desafio ou de bloqueio da Cloudflare (cliente HTTP).
_MARCAS = (b"Just a moment", b"_cf_chl_opt", b"challenge-platform", b"cf-challenge", b"Attention Required",
           b"Sorry, you have been blocked")

# O caminho do órgão no portal: /app/pe/<slug>/<1|2>/...
_APP = re.compile(r"/app/pe/([^/]+)/([12])(?:/|$)")

# Títulos que o navegador ainda mostra enquanto a Cloudflare verifica (há que esperar) e os que são bloqueio duro.
_ESPERA = ("just a moment", "um momento")
_BLOQUEIO = ("attention required", "access denied", "sorry, you have been blocked")

# Os tokens CSRF que a página embute no `$.post` de /get_remuneracaoservidores.
_TOKENS = """
() => {
    for (const s of document.scripts) {
        const t = s.textContent || "";
        const a = t.match(/_token\\s*:\\s*'([^']+)'/);
        const b = t.match(/snife\\s*:\\s*'([^']+)'/);
        if (a && b) return {_token: a[1], snife: b[1]};
    }
    return null;
}
"""

# O POST que a própria página faz, agora dentro da página (mesmos cookies/IP da sessão que venceu o desafio).
_POST = """
async (p) => {
    const d = new URLSearchParams(p);
    const r = await fetch('/get_remuneracaoservidores', {
        method: 'POST', credentials: 'include',
        headers: {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
                  'X-Requested-With': 'XMLHttpRequest'},
        body: d.toString()
    });
    const texto = await r.text();
    let j;
    try { j = JSON.parse(texto); }
    catch (e) { return {status: r.status, dados: null, texto: texto.slice(0, 200)}; }
    // só os campos que o robô usa: o CPF (e o resto) não sai da página
    if (j && Array.isArray(j.dados)) {
        j.dados = j.dados.map(x => ({nome: x.nome, cargo: x.cargo, total_bruto: x.total_bruto,
                                     total_liquido: x.total_liquido}));
    }
    return {status: r.status, dados: j};
}
"""


def desafio(status: int, corpo: bytes) -> bool:
    """A resposta é o desafio (ou o bloqueio) da Cloudflare, e não a página do portal?"""
    return status in (403, 429, 503) and any(m in corpo[:20000] for m in _MARCAS)


def url_remuneracao(link: str) -> str:
    """A página de remuneração do órgão no host público (`<slug>.pe.transparenciamunicipal.online`)."""
    u = urlsplit((link or "").strip())
    m = _APP.search(u.path or "")
    if not m:
        raise SemConsulta(f"link sem o caminho /app/pe/<cidade>/<1|2>/: {link!r}")
    slug, unidade = m.group(1), m.group(2)
    host = f"{slug.replace('-', '')}.pe.transparenciamunicipal.online"
    return urlunsplit(("https", host, f"/app/pe/{slug}/{unidade}/servidores/remuneracao-dos-servidores", "", ""))


class _HttpTLS:
    """`chamar` como o de `comum.Http`, com a lista de raízes da Mozilla (certifi): alguns portais de prefeitura
    (certificado "Cloudflare TLS Issuing ECC CA 4") não fecham a cadeia com as raízes do sistema."""

    def __init__(self):
        self.s = Sessao(pausa=1.0, tentativas=2, tempo=60, tls=CONTEXTO_TLS)

    def chamar(self, url: str, corpo=None, cabecalhos: dict | None = None) -> tuple[int, bytes]:
        st, _, c = self.s.pedir(url, cabecalhos=cabecalhos)
        return st, c


class BrightData:
    """O portal pelos olhos do Bright Data Scraping Browser: navega até a página (passa a Cloudflare) e faz cada
    consulta com `fetch` dentro dela — mesmo IP, mesmos cookies e mesma sessão do desafio."""

    NOME = "Bright Data"

    def __init__(self, wss: str, tempo: int = 120):
        from playwright.sync_api import sync_playwright   # grupo opcional `atende`

        self.tempo = tempo
        self._pw = sync_playwright().start()
        self._br = self._pw.chromium.connect_over_cdp(wss)
        self._ctx = self._br.contexts[0] if self._br.contexts else self._br.new_context()
        self._usar(self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page())

    def _usar(self, page) -> None:
        self._page = page
        self._page.set_default_timeout(self.tempo * 1000)
        self.tokens: dict = {}

    def abrir(self, url: str) -> None:
        """Abre a página de remuneração e espera o desafio cair (o Bright Data o resolve sozinho, ~20-40 s)."""
        self._page.goto(url, wait_until="domcontentloaded", timeout=self.tempo * 1000)
        prazo = time.monotonic() + self.tempo
        limpo_desde = None
        while time.monotonic() < prazo:
            try:
                titulo = (self._page.title() or "").lower()
                if any(m in titulo for m in _BLOQUEIO):
                    raise ConnectionError(f"a Cloudflare bloqueou o acesso do {self.NOME} a este portal: " + url)
                if not any(m in titulo for m in _ESPERA):
                    info = self._page.evaluate(_TOKENS)
                    if info and info.get("_token"):
                        self.tokens = info
                        return
                    if limpo_desde is None:
                        limpo_desde = time.monotonic()
                    elif time.monotonic() - limpo_desde > 8:
                        raise SemConsulta("a página do órgão não abriu a consulta de remuneração dos servidores "
                                          f"(talvez seja outro relatório): {url}")
            except (SemConsulta, ConnectionError):
                raise
            except Exception:  # noqa: BLE001 — a página recarregou no meio da verificação
                pass
            self._page.wait_for_timeout(1000)
        raise ConnectionError(f"a Cloudflare não liberou a página do órgão via {self.NOME} a tempo: " + url)

    def post(self, params: dict) -> dict:
        r = self._page.evaluate(_POST, params)
        if r.get("status") != 200 or not isinstance(r.get("dados"), dict):
            raise ConnectionError(f"get_remuneracaoservidores: HTTP {r.get('status')} {r.get('texto', '')!r}")
        return r["dados"]

    def fechar(self) -> None:
        for alvo in (self._br.close, self._pw.stop):
            try:
                alvo()
            except Exception:  # noqa: BLE001 — encerrar é melhor-esforço
                pass


class ChromeReal(BrightData):
    """O mesmo leitor do Bright Data, mas num Google Chrome real aberto aqui e conectado por CDP (`ilheus._chrome`)."""

    NOME = "Google Chrome"

    def __init__(self, tempo: int = 120):
        from contextlib import ExitStack

        from .ilheus import _chrome

        self.tempo = tempo
        self._pilha = ExitStack()
        self._usar(self._pilha.enter_context(_chrome()))

    def fechar(self) -> None:
        try:
            self._pilha.close()
        except Exception:  # noqa: BLE001 — encerrar é melhor-esforço
            pass


def caminhos(orgao: dict, wss: str) -> list[str]:
    """Os navegadores a tentar, em ordem: o Bright Data, se configurado, e o Chrome real só nos órgãos liberados."""
    out = ["brightdata"] if wss else []
    if (orgao.get("uf"), orgao.get("municipio"), orgao.get("orgao")) in CHROME_REAL:
        out.append("chrome")
    return out


def coletar(orgao: dict, meses: int, http: Http | None = None,
            navegadores: dict | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    url = url_remuneracao(orgao.get("link"))
    wss = os.environ.get("BRIGHTDATA_BROWSER_WSS", "").strip()
    ordem = caminhos(orgao, wss)
    if not ordem:
        status, corpo = (http or _HttpTLS()).chamar(url, cabecalhos={"Accept": "text/html,application/xhtml+xml,*/*"})
        if desafio(status, corpo):
            raise SemConsulta(DESAFIO)
        if status >= 400:
            raise ConnectionError(f"{url}: {status}")
        raise RuntimeError("o portal abriu sem o desafio da Cloudflare, mas o robô ainda não sabe lê-lo sem "
                           f"navegador: olhar {url}")
    abrir = navegadores or {"brightdata": lambda: BrightData(wss), "chrome": ChromeReal}
    erro: Exception | None = None
    for nome in ordem:
        br = abrir[nome]()
        try:
            return _coletar(orgao, meses, br, url)
        except ConnectionError as e:   # a Cloudflare bloqueou ou não liberou: tenta o próximo navegador
            erro = e
        finally:
            br.fechar()
    raise erro


def _coletar(orgao: dict, meses: int, br, url: str) -> tuple[list[Linha], dict]:
    br.abrir(url)
    tokens = dict(br.tokens)

    def buscar(ano: int, mes: int) -> list[dict]:
        r = br.post({**tokens, "ano": str(ano), "mes": str(mes), "tipofolha": "0", "do_search": "true"})
        if not r.get("result") or not r.get("dados"):
            return []
        return [{"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": x.get("total_bruto"),
                 "liquido": x.get("total_liquido"), "situacao": "Folha Normal"} for x in r["dados"]]

    return percorrer(orgao, EMPRESA, url, meses, buscar)
