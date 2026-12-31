"""Robô da Centi (<órgão>.centi.com.br): prefeituras e Câmaras de MT, GO e TO.

O portal é ASP.NET MVC. A tela `/servidor/remuneracao` tem o formulário de busca (órgão, mês, ano, nome, cargo) e um
widget hCaptcha (sitekey `75fe64cc-53ce-4838-ba1a-8130a498d7c4`, o mesmo em todos os portais Centi). A busca é um
POST do próprio formulário (form-urlencoded, para a URL da página) e leva o token em dois lugares, como o navegador
faz: no campo `h-captcha-response` e no cabeçalho `X-HCaptcha-Response`. Sem token o servidor responde 403
`{"success":false,"captcha":"necessario"}`; com token inválido, 403 `{"captcha":"invalido"}`.

**Caminho novo (11/12/2026): Bright Data Browser API.** O CapSolver não resolve hCaptcha
(`ERROR_INVALID_TASK_DATA: We don't support this service`), então a coleta usa o Scraping Browser da Bright Data: o
navegador remoto abre a tela, o resolvedor de CAPTCHA embutido resolve o hCaptcha (`Captcha.solve` via CDP) e o robô
submete a consulta pelo próprio formulário/JS da página, sem POST por HTTP cru. Para cada mês ele troca Mês/Ano,
clica em Pesquisar, espera a tabela e amplia a paginação para 1000 linhas. O token do Centi vale por ~1 minuto no
servidor; quando vence, o próprio portal avisa e o robô pede outro ao Bright Data e repete o mês.

Precisa de `BRIGHTDATA_BROWSER_WSS` e do grupo opcional `atende` (playwright). Rodar com `--paralelo 1`: cada órgão
abre uma sessão do navegador remoto e o hCaptcha pode levar ~1-2 minutos para resolver.

Se houver `CENTI_HCAPTCHA_TOKEN` (token obtido à mão ou por outro provedor), o robô usa o caminho direto antigo, sem
navegador. O parser da tabela lê nome, cargo, bruto (Total proventos) e, quando existir, líquido; CPF nunca é lido.
"""

from __future__ import annotations

import html
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import Http, Linha, SemConsulta, UA, mandato, sem_acento, sem_credencial

EMPRESAS = ("outra:centi.com.br",)
# A barreira do portal, para o índice de transparência verificada (comum.BARREIRAS): hCaptcha em todos os portais Centi.
BARREIRA = "captcha"
CAMINHO = "/servidor/remuneracao"
SITEKEY = "75fe64cc-53ce-4838-ba1a-8130a498d7c4"   # o mesmo em todos os portais Centi (11/12/2026)
ESPERA_CAPTCHA = 180          # segundos que o Bright Data pode levar para resolver o hCaptcha (fallback manual)
ESPERA_AUTO = 60              # segundos esperando o solver automático antes de pedir `Captcha.solve`
ITENS_POR_PAGINA = 1000       # o maior "itens por página" que a tela oferece
TEMPO_NAVEGACAO = 90_000      # ms

_TAG = re.compile(r"<[^>]+>")
_ESPACO = re.compile(r"\s+")


def ler_link(link: str) -> str:
    """A tela de remuneração do órgão, a partir do link do PNTP (mantém o `?idorgao=N`, se houver)."""
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc.endswith(".centi.com.br"):
        raise SemConsulta(f"link fora da Centi: {link}")
    return urllib.parse.urlunsplit(("https", u.netloc, CAMINHO, u.query, ""))


def examinar(status: int, pagina: str, url: str) -> None:
    """Confere a tela. Levanta SemConsulta/ConnectionError; se houver hCaptcha, o navegador resolve."""
    if status == 404:
        raise SemConsulta(f"o portal da Centi não tem a tela de remuneração ({url} dá 404)")
    if status >= 500:
        raise ConnectionError(f"{url}: {status} (o portal da Centi está fora do ar)")
    if status != 200:
        raise ConnectionError(f"{url}: {status}")
    if 'id="form-table"' not in pagina:
        raise SemConsulta("a tela de remuneração não tem o formulário de busca")
    if "h-captcha" not in pagina and "hcaptcha" not in pagina:
        raise RuntimeError("a tela de remuneração da Centi veio sem hCaptcha: rever o robô")


def _sitekey(pagina: str) -> str:
    m = re.search(r'data-sitekey="([^"]+)"', pagina)
    return m.group(1) if m else SITEKEY


def _idorgao(url: str, pagina: str) -> str:
    """O órgão que o formulário está pedindo: o `<option selected>` da tela (o que o navegador envia) ou o
    `?idorgao=N` do link."""
    bloco = re.search(r'<select[^>]*id="idorgao"[^>]*>(.*?)</select>', pagina, re.S)
    if bloco:
        sel = re.search(r'<option[^>]*value="(\d+)"[^>]*selected', bloco.group(1))
        if sel:
            return sel.group(1)
        primeiro = re.search(r'<option[^>]*value="(\d+)"', bloco.group(1))
        if primeiro:
            return primeiro.group(1)
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
    return q.get("idorgao", "") if q.get("idorgao", "").isdigit() else ""


def _opcoes_orgao(pagina: str) -> list[tuple[str, str]]:
    """[(value, texto)] do select de órgão da tela."""
    bloco = re.search(r'<select[^>]*id="idorgao"[^>]*>(.*?)</select>', pagina, re.S)
    if not bloco:
        return []
    return [(v, _texto(t)) for v, t in re.findall(r'<option[^>]*value="(\d+)"[^>]*>(.*?)</option>',
                                                  bloco.group(1), re.S)]


def _escolher_orgao(url: str, pagina: str, tipo: str) -> str:
    """O `idorgao` que o link pede: o `?idorgao=N`, senão o option que casa com o órgão (Câmara/Prefeitura).

    Vários portais da Centi servem prefeitura e Câmara no mesmo domínio e o primeiro option é a prefeitura; sem esta
    escolha, a Câmara de Itumbiara (link sem `idorgao`) seria coletada como prefeitura. Quando o portal não lista o
    órgão pedido (ex.: a Prefeitura de São Félix do Araguaia só tem Câmara, Previdência e Fundo de Educação), levanta
    SemConsulta em vez de coletar o órgão errado."""
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
    if q.get("idorgao", "").isdigit():
        return q["idorgao"]
    opcoes = _opcoes_orgao(pagina)
    alvos = ("CAMARA", "LEGISLATIV") if tipo == "camara" else ("PREFEITURA", "MUNICIPIO", "EXECUTIVO")
    for valor, texto in opcoes:
        if any(a in sem_acento(texto) for a in alvos):
            return valor
    if not opcoes:   # portal sem select de órgão: fica o que a tela escolheu
        return _idorgao(url, pagina)
    nomes = "; ".join(t for _, t in opcoes)[:300]
    raise SemConsulta(f"o portal da Centi não lista o órgão '{tipo}' (opções: {nomes})")


def _post(url: str, dados: dict, token: str, prazo: int = 60) -> tuple[int, bytes]:
    """O POST do formulário, form-urlencoded como o navegador, com o token no campo e no cabeçalho."""
    corpo = urllib.parse.urlencode(dados).encode()
    u = urllib.parse.urlsplit(url)
    req = urllib.request.Request(url, data=corpo, headers={
        "User-Agent": UA, "Accept": "text/html, */*; q=0.01",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "X-Requested-With": "XMLHttpRequest", "X-HCaptcha-Response": token,
        "Referer": url, "Origin": f"{u.scheme}://{u.netloc}",
    })
    try:
        with urllib.request.urlopen(req, timeout=prazo) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def _texto(markup: str) -> str:
    return _ESPACO.sub(" ", html.unescape(_TAG.sub(" ", markup or ""))).strip()


def _num(valor) -> float | None:
    s = _texto(str(valor or "")).replace("R$", "").replace("\xa0", " ").strip()
    if not s or s in ("-", "—", "--"):
        return None
    s = re.sub(r"[^\d,.\-]", "", s)
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _indice(cabecalhos: list[str], *termos: str) -> int | None:
    for i, h in enumerate(cabecalhos):
        alvo = _texto(h).lower()
        if any(t in alvo for t in termos):
            return i
    return None


def tabela(pagina: str) -> list[dict]:
    """As linhas da tabela de remuneração: nome, cargo, bruto e líquido (sem CPF)."""
    tabelas = re.findall(r"<table\b[^>]*>.*?</table>", pagina or "", re.S | re.I)
    if not tabelas:
        return []
    tabela_html = next((t for t in tabelas if "data-result" in t or "<tbody" in t.lower()), tabelas[0])
    cabs = re.findall(r"<th\b[^>]*>(.*?)</th>", tabela_html, re.S | re.I)
    i_nome = _indice(cabs, "nome", "servidor")
    i_cargo = _indice(cabs, "cargo", "função", "funcao")
    i_bruto = _indice(cabs, "brut", "provento", "vencimento", "total")
    i_liquido = _indice(cabs, "líquid", "liquid")
    linhas = []
    for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", tabela_html, re.S | re.I):
        cels = [_texto(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S | re.I)]
        if not cels:
            continue
        cargo = cels[i_cargo] if i_cargo is not None and i_cargo < len(cels) else ""
        if not cargo:   # sem cabeçalho de cargo: o cargo é a célula que o `comum.mandato` reconhece
            cargo = next((c for c in cels if mandato(c)), "")
        if i_nome is not None and i_nome < len(cels):
            nome = cels[i_nome]
        else:
            nome = next((c for c in cels if c != cargo and re.search(r"[A-Za-zÀ-ÿ]{2}", c)
                         and not _num(c) and not re.fullmatch(r"[\d/.,\s-]+", c)), "")
        bruto = _num(cels[i_bruto]) if i_bruto is not None and i_bruto < len(cels) else None
        liquido = _num(cels[i_liquido]) if i_liquido is not None and i_liquido < len(cels) else None
        linhas.append({"nome": nome, "cargo": cargo, "bruto": bruto, "liquido": liquido})
    return linhas


def _mes_atras(hoje: date, i: int) -> tuple[int, int]:
    n = hoje.year * 12 + hoje.month - 1 - i
    return n // 12, n % 12 + 1


def _competencias(pagina, hoje: date, meses: int) -> list[tuple[int, int]]:
    """Os (ano, mês) a consultar, do mais novo para o mais antigo, limitados aos anos que o select `#ano` oferece.

    O select é populado por AJAX (`/servidor/anos`) quando a tela carrega o órgão; alguns portais param de publicar
    (o `#ano` de São Félix do Araguaia tinha só 2024 e 2025), então não dá para assumir o ano corrente. Sem o select,
    volta à caminhada a partir do mês atual (`meses + 3` tentativas)."""
    anos = pagina.eval_on_selector_all("#ano option", "els => els.map(e => e.value).filter(Boolean)")
    anos = sorted({int(a) for a in anos if str(a).strip().isdigit()}, reverse=True)
    if not anos:
        return [_mes_atras(hoje, i) for i in range(max(1, meses) + 3)]
    limite = hoje.year * 12 + hoje.month
    piso = limite - 23   # o mesmo horizonte de 24 meses dos outros robôs
    out = []
    for ano in anos:
        for mes in range(12, 0, -1):
            n = ano * 12 + mes
            if piso <= n <= limite:
                out.append((ano, mes))
    return out


# --- caminho direto (só com um token manual em CENTI_HCAPTCHA_TOKEN) -------------------------------------------

def _coletar_manual(orgao: dict, meses: int, http: Http | None = None) -> tuple[list[Linha], dict]:
    token = os.environ.get("CENTI_HCAPTCHA_TOKEN", "").strip()
    if not token:
        raise RuntimeError("sem CENTI_HCAPTCHA_TOKEN: use o Bright Data Browser API (BRIGHTDATA_BROWSER_WSS)")
    url = ler_link(orgao["link"])
    http = http or Http(tempo=30)
    status, corpo = http.chamar(url, cabecalhos={"Accept": "text/html,*/*"})
    pagina = corpo.decode("utf-8", "replace")
    examinar(status, pagina, url)
    idorgao = _escolher_orgao(url, pagina, orgao.get("orgao", ""))
    hoje = date.today()
    fonte = url
    hoje_iso = hoje.isoformat()
    linhas: list[Linha] = []
    ultimo_mes = ""
    publicados = 0
    cargos: set[str] = set()
    for i in range(max(1, meses)):
        ano, mes = _mes_atras(hoje, i)
        competencia = f"{ano}-{mes:02d}"
        dados = {"idorgao": idorgao, "mes": str(mes), "ano": str(ano), "nome": "", "cargo": "",
                 "decreto": "", "admissao": "", "pagina": "1", "itensporpagina": str(ITENS_POR_PAGINA),
                 "h-captcha-response": token}
        st, resp = _post(url, dados, token)
        if st != 200:
            continue
        regs = tabela(resp.decode("utf-8", "replace"))
        if not regs:
            continue
        publicados += 1
        if not ultimo_mes:
            ultimo_mes = competencia
        for r in regs:
            m = mandato(r["cargo"])
            if not m:
                continue
            linhas.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="outra:centi.com.br",
                mandato=m, nome=r["nome"], cargo=r["cargo"], competencia=competencia,
                bruto=r["bruto"], liquido=r["liquido"], situacao="", fonte=fonte, coletado_em=hoje_iso))
            cargos.add(r["cargo"])
    resumo = {"consulta": url, "ultimo_mes": ultimo_mes, "meses_publicados": publicados,
              "cargos": "; ".join(sorted(cargos))}
    return linhas, resumo


# --- caminho Bright Data (CDP + Playwright) --------------------------------------------------------------------

class _FalhaTransitoria(Exception):
    """A sessão do Bright Data caiu, o captcha não resolveu ou a tabela não carregou: vale abrir outra sessão."""


def _token_widget(pagina) -> str:
    """O token do hCaptcha que o widget deixou na página."""
    try:
        return pagina.evaluate(
            "() => { try { return window.hcaptcha && hcaptcha.getResponse(); } catch (e) { return ''; } }") or ""
    except Exception:  # noqa: BLE001 — página pode estar navegando
        return ""


def _resolver_captcha(pagina, cliente) -> str:
    """Pede explicitamente ao Bright Data para resolver o hCaptcha (fallback do solver automático)."""
    inicio = time.time()
    print("    captcha: pedindo ao Bright Data para resolver o hCaptcha...", flush=True)
    try:
        resultado = cliente.send("Captcha.solve", {"detectTimeout": ESPERA_CAPTCHA * 1000})
    except Exception as erro:  # noqa: BLE001 — CDP remoto
        raise _FalhaTransitoria(f"Bright Data não resolveu o hCaptcha: {erro}") from erro
    status = (resultado or {}).get("status")
    token = _token_widget(pagina)
    if not token and status != "solve_finished":
        raise _FalhaTransitoria(f"o Bright Data não resolveu o hCaptcha ({status})")
    for _ in range(20):
        if token:
            break
        pagina.wait_for_timeout(500)
        token = _token_widget(pagina)
    if not token:
        raise _FalhaTransitoria(f"o hCaptcha foi resolvido ({status}) mas o widget ficou sem token")
    print(f"    captcha: resolvido em {time.time() - inicio:.0f}s", flush=True)
    return token


def _esperar_captcha(pagina, cliente) -> str:
    """Espera o solver automático do Bright Data; se ele não vier, pede a resolução explícita."""
    inicio = time.time()
    print("    captcha: esperando o Bright Data resolver o hCaptcha...", flush=True)
    while time.time() - inicio < ESPERA_AUTO:
        token = _token_widget(pagina)
        if token:
            print(f"    captcha: resolvido em {time.time() - inicio:.0f}s", flush=True)
            return token
        pagina.wait_for_timeout(1000)
    return _resolver_captcha(pagina, cliente)


def _limpar_tabela(pagina) -> None:
    pagina.evaluate("() => { const t = document.querySelector('#table'); if (t) t.innerHTML = ''; }")


def _submeter(pagina) -> None:
    """Dispara o submit do próprio formulário (o handler jQuery da página põe o token e faz o AJAX)."""
    pagina.evaluate("() => { window.jQuery('#form-table').submit(); }")


def _mensagem_captcha(pagina) -> str:
    try:
        return pagina.evaluate("() => { const e = document.querySelector('#recaptchaErrorMessage'); "
                               "return e ? (e.textContent || '').trim() : ''; }") or ""
    except Exception:  # noqa: BLE001
        return ""


def _uma_consulta(pagina, mes: int, ano: int) -> str:
    """Envia a busca do mês e diz o que voltou: "ok", "vazio", "captcha" ou "limite"."""
    _limpar_tabela(pagina)
    alvo = pagina.locator(f"#table table[data-params*='mes={mes}&ano={ano}']")
    try:
        with pagina.expect_response(
                lambda r: r.request.method == "POST" and "/servidor/remuneracao" in r.url,
                timeout=60_000) as espera:
            _submeter(pagina)
    except Exception:  # noqa: BLE001 — o AJAX não saiu
        return "limite"
    resposta = espera.value
    status = resposta.status
    if status == 403:
        return "captcha"
    if status >= 500:
        raise _FalhaTransitoria(f"a consulta da Centi respondeu {status}")
    if status != 200:
        return "vazio"   # 400 = mês sem folha publicada
    try:
        corpo = resposta.text() or ""
    except Exception:  # noqa: BLE001
        corpo = ""
    if "<table" not in corpo.lower():
        return "vazio"
    for _ in range(40):   # o JS da página insere a tabela logo depois da resposta
        if alvo.count():
            return "ok"
        pagina.wait_for_timeout(250)
    if _mensagem_captcha(pagina):
        return "captcha"
    return "limite"


def _ajustar_itens(pagina, loc):
    """Põe o maior "itens por página" da tela e espera a tabela recarregar."""
    try:
        select = pagina.locator("#table select").first
        if not select.count():
            return loc
        opcoes = [o.strip() for o in select.locator("option").all_inner_texts() if o.strip().isdigit()]
        if not opcoes:
            return loc
        maior = str(max(int(o) for o in opcoes))
        if select.input_value() == maior:
            return loc
        select.select_option(maior)
        for _ in range(40):
            novo = pagina.locator(f"#table table[data-params*='itensporpagina={maior}']")
            if novo.count():
                return novo.first
            pagina.wait_for_timeout(500)
    except Exception:  # noqa: BLE001 — se a paginação falhar, segue com a página de 10
        pass
    return pagina.locator("#table table").first


def _ler_tabela(pagina) -> tuple[list[dict], int]:
    """As linhas da tabela visível e o total que o portal diz ter."""
    loc = pagina.locator("#table table").first
    if not loc.count():
        return [], 0
    try:
        total = int(loc.get_attribute("data-result") or 0)
    except ValueError:
        total = 0
    return tabela(pagina.locator("#table").inner_html()), total


def _proxima_pagina(pagina, numero: int) -> bool:
    link = pagina.locator("#table .pagination .page-link").filter(has_text=re.compile(rf"^\s*{numero}\s*$"))
    if not link.count():
        return False
    try:
        link.first.click(timeout=5000)
    except Exception:  # noqa: BLE001
        return False
    for _ in range(40):
        if pagina.locator(f"#table table[data-params*='pagina={numero}&']").count():
            return True
        pagina.wait_for_timeout(500)
    return False


def _linhas_completas(pagina, loc) -> list[dict]:
    """Todas as linhas do mês: a página atual e, se houver, as seguintes (com 1000 por página)."""
    regs, total = _ler_tabela(pagina)
    numero = 1
    while len(regs) < total and numero < 100:
        numero += 1
        if not _proxima_pagina(pagina, numero):
            break
        mais, _ = _ler_tabela(pagina)
        regs += mais
    return regs


def _coletar_brightdata(orgao: dict, meses: int) -> tuple[list[Linha], dict]:
    wss = os.environ.get("BRIGHTDATA_BROWSER_WSS", "").strip()
    if not wss:
        raise RuntimeError("a Centi exige o Bright Data Browser API: defina BRIGHTDATA_BROWSER_WSS")
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError as erro:
        raise RuntimeError("a Centi exige o grupo opcional `atende` (playwright)") from erro

    url = ler_link(orgao["link"])
    hoje = date.today()
    hoje_iso = hoje.isoformat()
    fonte = url
    linhas: list[Linha] = []
    ultimo_mes = ""
    publicados = 0
    cargos: set[str] = set()

    with sync_playwright() as pw:
        try:
            navegador = pw.chromium.connect_over_cdp(wss)
        except PlaywrightError as erro:
            raise _FalhaTransitoria(f"Bright Data indisponível: {erro}") from erro
        contexto = navegador.contexts[0] if navegador.contexts else navegador.new_context()
        pagina = contexto.pages[0] if contexto.pages else contexto.new_page()
        try:
            resposta = pagina.goto(url, wait_until="domcontentloaded", timeout=TEMPO_NAVEGACAO)
            status = resposta.status if resposta else 0
            if status == 404:
                raise SemConsulta(f"o portal da Centi não tem a tela de remuneração ({url} dá 404)")
            if status >= 500:
                raise ConnectionError(f"{url}: {status} (o portal da Centi está fora do ar)")

            cliente = contexto.new_cdp_session(pagina)
            # Falha cedo se o portal não lista o órgão pedido (não vale gastar um hCaptcha para descobrir).
            _escolher_orgao(url, pagina.content(), orgao.get("orgao", ""))
            _esperar_captcha(pagina, cliente)
            try:
                pagina.wait_for_selector("#form-table", state="attached", timeout=60_000)
            except PlaywrightError:
                raise SemConsulta(f"a tela de remuneração não apareceu depois do captcha ({url})") from None

            html_pagina = pagina.content()
            examinar(200, html_pagina, url)

            idorgao = _escolher_orgao(url, html_pagina, orgao.get("orgao", ""))
            atual = pagina.evaluate("() => { const s = document.querySelector('#idorgao'); return s ? s.value : ''; }")
            if idorgao and idorgao != atual:
                try:
                    with pagina.expect_response(lambda r: "/servidor/anos" in r.url, timeout=15_000):
                        pagina.select_option("#idorgao", idorgao)
                except PlaywrightError:
                    pagina.select_option("#idorgao", idorgao)
                pagina.wait_for_timeout(500)

            # Anda para trás até achar `meses` meses publicados (o mês corrente costuma ainda estar vazio e
            # responde 400), com uma folga de 3 meses como os outros robôs.
            for ano, mes in _competencias(pagina, hoje, meses):
                if publicados >= meses:
                    break
                competencia = f"{ano}-{mes:02d}"
                try:
                    pagina.select_option("#mes", str(mes))
                    pagina.select_option("#ano", str(ano))
                except PlaywrightError:
                    continue   # o portal não publica esse ano
                resultado = _uma_consulta(pagina, mes, ano)
                if resultado == "captcha":
                    _esperar_captcha(pagina, cliente)
                    resultado = _uma_consulta(pagina, mes, ano)
                if resultado == "vazio":
                    continue
                if resultado != "ok":
                    raise _FalhaTransitoria(f"a tabela de {competencia} não carregou ({resultado})")
                loc = _ajustar_itens(pagina, pagina.locator("#table table").first)
                regs = _linhas_completas(pagina, loc)
                if not regs:
                    continue
                publicados += 1
                if not ultimo_mes:
                    ultimo_mes = competencia
                for r in regs:
                    m = mandato(r["cargo"])
                    if not m:
                        continue
                    linhas.append(Linha(
                        ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                        municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="outra:centi.com.br",
                        mandato=m, nome=r["nome"], cargo=r["cargo"], competencia=competencia,
                        bruto=r["bruto"], liquido=r["liquido"], situacao="", fonte=fonte, coletado_em=hoje_iso))
                    cargos.add(r["cargo"])
        finally:
            try:
                navegador.close()
            except Exception:  # noqa: BLE001 — a sessão remota pode já ter caído
                pass

    resumo = {"consulta": url, "ultimo_mes": ultimo_mes, "meses_publicados": publicados,
              "cargos": "; ".join(sorted(cargos))}
    return linhas, resumo


def coletar(orgao: dict, meses: int, http: Http | None = None) -> tuple[list[Linha], dict]:
    if os.environ.get("CENTI_HCAPTCHA_TOKEN", "").strip():
        return _coletar_manual(orgao, meses, http)
    tentativas = max(1, int(os.environ.get("CENTI_TENTATIVAS", "3")))
    ultimo: Exception | None = None
    for tentativa in range(1, tentativas + 1):
        try:
            return _coletar_brightdata(orgao, meses)
        except _FalhaTransitoria as erro:
            ultimo = erro
        except Exception as erro:  # noqa: BLE001 — o navegador remoto às vezes fecha no meio (Target closed)
            if "closed" not in str(erro).lower() and "target page" not in str(erro).lower():
                raise
            ultimo = erro
        if tentativa < tentativas:
            print(f"    falha transitória ({sem_credencial(str(ultimo))}); abrindo outra sessão Bright Data", flush=True)
            time.sleep(5 * tentativa)
    raise _FalhaTransitoria(f"não consegui depois de {tentativas} tentativas: {ultimo}")
