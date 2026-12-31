"""Robô da Portal Fácil (Actcon.net): portais de prefeituras e Câmaras, quase todos em Minas.

Há três jeitos de o órgão aparecer no mapa, e o robô trata os três:
- domínio próprio (`www.<cidade>.mg.gov.br/servidores-por-nomes`, `empresa = portal-facil`): o portal ASP.NET de
  sempre, aberto, sem captcha;
- `<órgão>portaltransparencia.portalfacil.com.br` ou `<órgão>tp.portalfacil.com.br` (`outra:portalfacil.com.br`):
  o mesmo portal, mas atrás de um desafio da Cloudflare ("Just a moment...", 403) que derruba o cliente HTTP. Nesse
  caso o robô abre a página no **Bright Data Scraping Browser** (Playwright via CDP, `BRIGHTDATA_BROWSER_WSS`) e faz
  as chamadas da API **dentro da página** (`fetch`), no mesmo IP e com os cookies (`cf_clearance`) da sessão; sem o
  Bright Data configurado, fica `sem-consulta`;
- a versão nova (Next.js, `/transparencia/servidores-por-nomes/`, dados por GraphQL com chave do cliente): ainda sem
  robô, fica `sem-consulta`.

Como a página do portal ASP.NET busca a folha (scripts/transparencia/servidor/serv_nome_lis.js):
1. Abrir `/servidores-por-cargos` dá o cookie de sessão; sem ele a API devolve `"data": 0`.
2. `POST transparencia/tpc_geral_data.ashx?metodo=GetEntidade` lista as entidades do portal ([] quando é uma só).
   Alguns portais de prefeitura trazem a Câmara junto (Sete Lagoas: idEntidade 2).
3. `POST transparencia/servidor/tpc_servidor_data.ashx?metodo=ServidorGetCompetencia&entidade=` lista os meses
   ("MM/AAAA"; "13/AAAA" é o 13º em alguns portais e fica de fora).
4. `ServidorGetCargoGrid` (DataTables do lado do servidor, no máximo 25 por página; a busca é por trecho do nome do
   cargo) dá os cargos do mês; só os de mandato seguem.
5. `ServidorGetNomeGrid` com `cargo` traz as pessoas (cdContraCheque, nome, cargo, tipo da folha, valor).
6. `ServidorDetalhes&cdContraCheque=` dá o contracheque: proventos (bruto) e líquido. Também traz o CPF mascarado,
   que o robô não lê nem guarda.

As respostas vêm em latin-1 (`charset=iso-8859-1`).
"""

from __future__ import annotations

import http.cookiejar
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date

from ..comum import BUSCA_CARGOS, UA, Http, Linha, SemConsulta, anotar_barreira, mandato, sem_acento

EMPRESAS = ("portal-facil", "outra:portalfacil.com.br")   # valores da coluna `empresa` do orgaos.csv
EMPRESA = "portal-facil"
POR_PAGINA = 25          # o portal devolve vazio para páginas maiores
DADOS = "transparencia/servidor/tpc_servidor_data.ashx?metodo="
GERAL = "transparencia/tpc_geral_data.ashx?metodo="
# Tipos de folha que não são a mensal: ficam de fora e o resumo diz quantos.
FOLHA_EXTRA = re.compile(r"13|DECIMO|FERIAS|COMPLEMENT|RESCIS|ADIANT|ABONO")
DO_ORGAO = {"camara": {"vereador"}, "prefeitura": {"prefeito", "vice-prefeito"}}
ENTIDADE = {"camara": re.compile(r"CAMARA|LEGISLATIV"), "prefeitura": re.compile(r"PREFEITURA|MUNICIPIO|EXECUTIVO")}


class Sessao(Http):
    """O `comum.Http` com cookies: a API do Portal Fácil só responde dentro da sessão aberta pela página."""

    def __init__(self, pausa: float = 0.4, tentativas: int = 2, tempo: int = 20):
        super().__init__(pausa, tentativas, tempo)
        self.abridor = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def chamar(self, url: str, corpo=None, cabecalhos: dict | None = None) -> tuple[int, bytes]:
        h = {"User-Agent": UA, "Accept": "application/json"} | (cabecalhos or {})
        dados = None
        if corpo is not None:
            dados = json.dumps(corpo).encode()
            h["Content-Type"] = "application/json; charset=utf-8"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self.abridor.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read()
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


DESAFIO = re.compile(rb"Just a moment|Um momento|challenge-platform|cf_chl|verifica\xc3\xa7\xc3\xa3o de seguran|"
                     rb"security verification|checking your browser", re.I)
# O `fetch` roda na própria página do portal: mesma origem (os cookies vão junto) e o mesmo IP do browser.
FETCH = """
async (pedido) => {
    const opcoes = {method: pedido.metodo, credentials: 'include', headers: pedido.cabecalhos || {}};
    if (pedido.corpo !== null && pedido.corpo !== undefined) opcoes.body = pedido.corpo;
    const r = await fetch(pedido.url, opcoes);
    return {status: r.status, texto: await r.text()};
}
"""


class SessaoBrightData:
    """O `Http` pelos olhos do Bright Data Scraping Browser: navega até a página (passa a Cloudflare) e faz cada
    chamada com `fetch` dentro dela — mesmo IP, mesmos cookies e mesma sessão do desafio."""

    def __init__(self, wss: str):
        from playwright.sync_api import sync_playwright

        self.pausa, self.tentativas, self.tempo = 0.4, 3, 120
        self._ultima = 0.0
        self._pw = sync_playwright().start()
        self._br = self._pw.chromium.connect_over_cdp(wss)
        self._ctx = self._br.contexts[0] if self._br.contexts else self._br.new_context()
        self._page = self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page()
        self._page.set_default_timeout(self.tempo * 1000)

    def navegar(self, url: str) -> None:
        """Abre `url` e espera o desafio da Cloudflare cair (o Bright Data o resolve sozinho, ~20-25 s)."""
        self._page.goto(url, wait_until="domcontentloaded", timeout=self.tempo * 1000)
        prazo = time.monotonic() + self.tempo
        while time.monotonic() < prazo:
            try:
                titulo = self._page.title() or ""
                corpo = self._page.inner_text("body")
            except Exception:  # noqa: BLE001 — a página recarregou no meio da verificação
                self._page.wait_for_timeout(1000)
                continue
            if not _desafio((titulo + "\n" + corpo).encode("utf-8")):
                return
            self._page.wait_for_timeout(1000)
        raise SemConsulta("a Cloudflare não liberou a navegação do Portal Fácil via Bright Data")

    def chamar(self, url: str, corpo=None, cabecalhos: dict | None = None) -> tuple[int, bytes]:
        espera = self.pausa - (time.monotonic() - self._ultima)
        if espera > 0:
            time.sleep(espera)
        self._ultima = time.monotonic()
        h = {"Accept": "application/json"} | (cabecalhos or {})
        if corpo is not None:
            h["Content-Type"] = "application/json; charset=utf-8"
        pedido = {"url": url, "metodo": "POST" if corpo is not None else "GET",
                  "corpo": json.dumps(corpo) if corpo is not None else None, "cabecalhos": h}
        erro = None
        for i in range(self.tentativas):
            try:
                r = self._page.evaluate(FETCH, pedido)
                return int(r["status"]), str(r["texto"]).encode("utf-8")
            except Exception as e:  # noqa: BLE001 — página ocupada/recarregando: tenta de novo
                erro = e
            time.sleep(1.5 * (i + 1))
        raise ConnectionError(f"Bright Data {url}: {erro}")

    def fechar(self) -> None:
        try:
            self._br.close()
        except Exception:  # noqa: BLE001 — encerrar é melhor-esforço
            pass
        try:
            self._pw.stop()
        except Exception:  # noqa: BLE001
            pass


def _desafio(corpo: bytes) -> bool:
    return bool(DESAFIO.search(corpo or b""))


def _texto(corpo: bytes) -> str:
    """O portal diz `charset=iso-8859-1`; se o texto for UTF-8 válido, é UTF-8."""
    try:
        return corpo.decode("utf-8")
    except UnicodeDecodeError:
        return corpo.decode("latin-1")


def _conserta(s: str) -> str:
    """Desfaz o UTF-8 lido como latin-1 na origem ("SALÃ\x81RIO" -> "SALÁRIO"), quando dá."""
    if "Ã" in s or "Â" in s:
        try:
            return s.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    if "ã\x81" in s or "ã\x89" in s:   # o portal ainda passou o texto estragado para "Title Case": "Salã\x81Rio"
        try:
            return s.upper().encode("latin-1").decode("utf-8").title()
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return s


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    s = str(v).replace("R$", "").replace("\xa0", "").strip()
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def _mes(competencia: str) -> tuple[int, int] | None:
    m = re.fullmatch(r"(\d{1,2})/(\d{4})", (competencia or "").strip())
    if not m or not 1 <= int(m.group(1)) <= 12:
        return None
    return int(m.group(2)), int(m.group(1))


def eleito(cargo: str) -> str | None:
    """`comum.mandato` e mais três jeitos que aparecem nos portais: "AGENTE POLITICO (PREFEITO)", "51-VEREADOR" e
    "Odontologo (Prefeito)"."""
    m = mandato(cargo)
    if m:
        return m
    dentro = re.match(r"\s*AGENTE\s+POLITIC\w*\s*\w{0,3}\s*\(([^)]*)\)", sem_acento(cargo or ""))
    if dentro and (m := mandato(dentro.group(1))):
        return m
    # Servidor de carreira eleito: "Odontologo (Prefeito)". Só prefeito e vice; "Assessor (Vereador)" não é.
    dentro = re.search(r"\(\s*((VICE[\s\-_.]*)?PREFEIT[OA])(\s+MUNICIPAL)?\s*\)\s*$", sem_acento(cargo or ""))
    if dentro:
        return mandato(dentro.group(1))
    return mandato(re.sub(r"^\s*\d+\s*[-.]\s*", "", cargo or ""))


VINCULO_ELEITO = re.compile(r"ELEIT|ELETIV|MANDATO|POLITIC|PREFEIT|VEREAD")


def eleito_pelo_vinculo(cargo: str, vinculo: str) -> str | None:
    """O mandato pelo vínculo quando o cargo não diz: "AGENTES POLÍTICOS PREFEITO", ou "Eletivo" com o mandato entre
    parênteses no cargo ("Odontologo (Prefeito)")."""
    m = eleito(cargo) or mandato(re.sub(r"^\s*AGENTES?\s+POLITICOS?\s*", "", sem_acento(vinculo)))
    if m:
        return m
    dentro = re.search(r"\(([^)]*)\)", cargo or "")
    if dentro and re.search(r"ELEIT|ELETIV|MANDATO|POLITIC", sem_acento(vinculo)):
        return mandato(dentro.group(1))
    return None


def base_do_link(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{u.scheme or 'https'}://{u.netloc}"


def _dt(colunas: list[str], inicio: int, busca: str = "") -> dict:
    """Os parâmetros que o DataTables manda ao servidor."""
    return {"draw": 1, "columns": [{"data": c, "name": "", "searchable": True, "orderable": True,
                                    "search": {"value": "", "regex": False}} for c in colunas],
            "order": [{"column": 0, "dir": "asc"}], "start": inicio, "length": POR_PAGINA,
            "search": {"value": busca, "regex": False}}


class PortalFacil:
    def __init__(self, base: str, http: Http | None = None):
        self.base, self.http = base.rstrip("/"), http or Sessao()

    def fechar(self) -> None:
        """Encerra a sessão do Bright Data, quando ela foi aberta."""
        if isinstance(self.http, SessaoBrightData):
            self.http.fechar()

    def _pegar(self, url: str) -> tuple[int, bytes]:
        """GET na página; se a Cloudflare derrubar o cliente HTTP, refaz pelo Bright Data (e continua nele)."""
        st, corpo = self.http.chamar(url, cabecalhos={"Accept": "text/html"})
        if isinstance(self.http, SessaoBrightData):
            return st, corpo
        if _desafio(corpo):
            anotar_barreira("anti-robo")   # vale para o índice mesmo sem o Bright Data
        if (st == 403 or _desafio(corpo)) and os.environ.get("BRIGHTDATA_BROWSER_WSS", "").strip():
            anotar_barreira("anti-robo")
            print("    portalfacil: Cloudflare; abrindo pelo Bright Data Scraping Browser", flush=True)
            self.http = SessaoBrightData(os.environ["BRIGHTDATA_BROWSER_WSS"].strip())
            self.http.navegar(url)
            st, corpo = self.http.chamar(url, cabecalhos={"Accept": "text/html"})
        return st, corpo

    def abrir(self, link: str = "") -> None:
        """Abre a página dos servidores (dá o cookie) e diz se é o portal que o robô sabe ler."""
        st, corpo = self._pegar(self.base + "/servidores-por-cargos")
        if st == 404 and link and link.rstrip("/") != self.base:
            st, corpo_link = self._pegar(link)
            if b"/_next/static/" in corpo_link:
                corpo = corpo_link
        if st == 403:
            if _desafio(corpo):
                raise SemConsulta("a Cloudflare pede verificação de navegador (403) e o Bright Data não resolveu; "
                                  "defina BRIGHTDATA_BROWSER_WSS")
            raise SemConsulta("o portal recusa o robô (403)")
        if b"/_next/static/" in corpo and b"/ajaxpro/" not in corpo:   # o ASP.NET antigo carrega o ajaxpro
            raise SemConsulta("versão nova do Portal Fácil (Next.js e GraphQL com chave do cliente), ainda sem robô")
        if st >= 400:
            raise SemConsulta(f"sem a página de servidores do Portal Fácil ({st})")
        self.http.tempo, self.http.tentativas = 60, 3   # o portal respondeu: as próximas chamadas podem esperar mais

    def api(self, caminho: str, corpo=None):
        st, dados = self.http.chamar(f"{self.base}/{caminho}", corpo if corpo is not None else {},
                                     {"Referer": self.base + "/servidores-por-cargos"})
        if st == 404:
            raise SemConsulta("o portal não tem a API de servidores do Portal Fácil (404)")
        if st >= 400:
            raise ConnectionError(f"Portal Fácil {caminho}: {st} {dados[:150]!r}")
        try:
            return json.loads(_texto(dados) or "null")
        except json.JSONDecodeError as e:
            raise SemConsulta(f"a API de servidores não devolve JSON ({caminho.split('=')[-1][:40]})") from e

    def grade(self, metodo: str, colunas: list[str], extra: dict, busca: str = "") -> list[dict]:
        out, inicio = [], 0
        while True:
            d = self.api(DADOS + metodo, {"parameters": _dt(colunas, inicio, busca)} | extra) or {}
            linhas = d.get("data") if isinstance(d.get("data"), list) else []
            out += linhas
            inicio += POR_PAGINA
            total = max(int(d.get("recordsTotal") or 0), int(d.get("recordsFiltered") or 0))
            if not linhas or inicio >= total or inicio >= 5000:
                return out

    # --- o que a página faz ---

    def entidade(self, orgao: str, do_link: str | None) -> str:
        ents = self.api(GERAL + "GetEntidade") or []
        if not ents:
            return ""
        rx = ENTIDADE.get(orgao)
        certas = [e for e in ents if rx and rx.search(sem_acento(e.get("nome") or ""))]
        for e in certas:
            if str(e.get("id")) == str(do_link):
                return str(e["id"])
        if certas:
            return str(certas[0]["id"])
        raise SemConsulta("o portal não tem a entidade do órgão: " + "; ".join(str(e.get("nome")) for e in ents)[:200])

    def competencias(self, entidade: str) -> list[tuple[int, int]]:
        r = self.api(DADOS + "ServidorGetCompetencia&entidade=" + urllib.parse.quote(entidade)) or []
        return sorted({m for m in (_mes(c.get("id") or "") for c in r) if m}, reverse=True)

    def cargos(self, entidade: str, competencia: str, termos=BUSCA_CARGOS) -> list[str]:
        extra = {"entidade": entidade, "competencia": competencia, "vlInicio": "0", "vlFim": "0"}
        nomes = set()
        for termo in termos:
            nomes |= {r.get("nmCargo") or "" for r in self.grade("ServidorGetCargoGrid", ["nmCargo"], extra, termo)}
        return sorted(n for n in nomes if eleito(n))

    def vinculos(self, entidade: str, competencia: str) -> list[str]:
        """Os vínculos que podem ser de mandato ("Eletivo", "Eleito", "AGENTES POLÍTICOS PREFEITO")."""
        try:
            r = self.api(DADOS + "ServidorGetVinculo&entidade=" + urllib.parse.quote(entidade) + "&competencia="
                         + urllib.parse.quote(competencia)) or []
        except SemConsulta:
            return []
        return [str(v["id"]) for v in r if v.get("id") and VINCULO_ELEITO.search(sem_acento(v["id"]))
                and not re.search(r"SECRETAR|COMISSION|ASSESS", sem_acento(v["id"]))]

    def pessoas(self, entidade: str, competencia: str, cargo: str, vinculo: str = "") -> list[dict]:
        extra = {"entidade": entidade, "competencia": competencia, "unidade": "", "cargo": cargo, "funcao": "",
                 "vinculo": vinculo, "vlInicio": "0", "vlFim": "0", "grupocalculo": "", "covid": None}
        return self.grade("ServidorGetNomeGrid", ["nmMatricula", "nmServidor"], extra)

    def detalhe(self, cd: str) -> dict:
        return self.api(DADOS + "ServidorDetalhes&cdContraCheque=" + urllib.parse.quote(str(cd))) or {}


def coletar(orgao: dict, meses: int, p: PortalFacil | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    criado = p is None
    p = p or PortalFacil(base_do_link(orgao["link"]))
    try:
        return _coletar(orgao, meses, p)
    finally:
        if criado:
            p.fechar()


def _coletar(orgao: dict, meses: int, p: PortalFacil) -> tuple[list[Linha], dict]:
    p.abrir(orgao["link"])
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(orgao["link"]).query)
    ent = p.entidade(orgao["orgao"], (q.get("idEntidade") or [None])[0])
    todos = p.competencias(ent)[:meses]
    consulta = p.base + "/servidores-por-cargos" + (f"?idEntidade={ent}" if ent else "")
    resumo = {"consulta": consulta, "meses_publicados": len(todos),
              "ultimo_mes": f"{todos[0][0]}-{todos[0][1]:02d}" if todos else "", "cargos": ""}
    if not todos:
        raise SemConsulta("o portal não tem nenhum mês de folha publicado")
    validos = DO_ORGAO.get(orgao["orgao"], {"prefeito", "vice-prefeito", "vereador"})
    hoje = date.today().isoformat()
    out: list[Linha] = []
    vistos_cargos: set[str] = set()
    fora: Counter = Counter()
    # O servidor é lento (de 1 a 60 s por chamada): todas as palavras só no mês mais novo; nos outros, a principal
    # ("PREFEIT" ou "VEREAD") e os cargos já vistos.
    principal = {"camara": ["VEREAD"], "prefeitura": ["PREFEIT"]}.get(orgao["orgao"], BUSCA_CARGOS)
    conhecidos: set[str] = set()
    principal_mandato = "vereador" if orgao["orgao"] == "camara" else "prefeito"
    pelo_vinculo = False
    for i, (ano, mes) in enumerate(todos):
        comp = f"{mes:02d}/{ano}"
        ja: Counter = Counter()
        lidos: set[str] = set()   # cdContraCheque já lidos neste mês

        def ler(r: dict, m: str) -> None:
            cd = str(r.get("cdContraCheque") or "")
            if cd in lidos:
                return
            lidos.add(cd)
            tipo = _conserta(str(r.get("nmTipo") or "").strip())
            if FOLHA_EXTRA.search(sem_acento(tipo)):
                fora[tipo] += 1
                return
            d = p.detalhe(cd)
            nome = _conserta(str(d.get("nmServidor") or r.get("nmServidor") or "").strip())
            ja[nome] += 1
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=EMPRESA, mandato=m, nome=nome,
                cargo=_conserta(str(r.get("nmCargo") or "").strip()), competencia=f"{ano}-{mes:02d}",
                bruto=_num(d.get("nuProventos")), liquido=_num(d.get("nuValorLiquido")),
                situacao=tipo + ("; outra folha no mês" if ja[nome] > 1 else ""),
                fonte=f"{p.base}/tpc_serv_vis.aspx?cd={cd}&competencia=" + urllib.parse.quote(comp, safe=""),
                coletado_em=hoje))

        achados = {c for c in p.cargos(ent, comp, BUSCA_CARGOS if i == 0 else principal) if eleito(c) in validos}
        conhecidos |= achados
        mandatos = set()
        for cargo in sorted(conhecidos if i else achados):
            vistos_cargos.add(cargo.strip())
            for r in p.pessoas(ent, comp, cargo):
                m = eleito(str(r.get("nmCargo") or cargo))
                if m in validos:
                    mandatos.add(m)
                    ler(r, m)
        # Faltou algum mandato? Há portais em que o cargo é o do concurso ("Odontologo (Prefeito)") e o mandato
        # está no vínculo ("Eletivo", "AGENTES POLÍTICOS PREFEITO"). Só então a busca pelo vínculo.
        # Nos meses seguintes, só se o mês mais novo precisou dela ou se faltar o mandato principal (um vice que
        # não recebe pela folha não custa uma busca por mês).
        falta = validos - mandatos
        if falta and (i == 0 or pelo_vinculo or principal_mandato in falta):
            for v in p.vinculos(ent, comp):
                for r in p.pessoas(ent, comp, "", v):
                    m = eleito_pelo_vinculo(str(r.get("nmCargo") or ""), v)
                    if m in falta:
                        pelo_vinculo = pelo_vinculo or i == 0
                        vistos_cargos.add(f"{str(r.get('nmCargo') or '').strip()} (vínculo {v})")
                        ler(r, m)
    resumo["cargos"] = "; ".join(sorted(vistos_cargos))
    if fora:
        resumo["consulta"] += " (fora: " + ", ".join(f"{t} {n}" for t, n in fora.most_common()) + ")"
    return out, resumo
