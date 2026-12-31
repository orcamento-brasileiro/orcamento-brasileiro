"""Robô da IPM/Atende.Net (`<órgão>.atende.net/transparencia/item/relacao-funcionario-x-salario`).

A IPM é a 3ª/4ª maior empresa de portal no PNTP 2026 (~400 órgãos). O relatório "Relação Funcionário x Salário" dá
nome, cargo, bruto, descontos e líquido por mês, que é o que o projeto precisa dos eleitos. A consulta é protegida por
Cloudflare Turnstile (o mesmo `sitekey` em todas as prefeituras Atende.Net) e o `turnstile_token` é de uso único: o
token é resolvido pelo CapSolver e a carga é rodada à mão.

Testado em 10/12/2026: o caminho **direto** (Chrome no IP do Guilherme + CapSolver `AntiTurnstileTaskProxyLess`)
funciona — o token não foi recusado por IP em Itabirito/MG nem em 3 órgãos de SC. O proxy Floppydata (sticky, no mesmo
IP do Chrome, task `AntiTurnstileTask`) continua disponível para quando o IP local for bloqueado: ligue com
`IPM_USAR_PROXY=1`. É usada uma sessão nova a cada órgão (rotaciona o IP).

**Melhor caminho (10/12/2026):** `IPM_CAPTCHA_NATIVO=1` deixa o widget do Turnstile resolver sozinho, sem CapSolver e
sem injeção de token — e sem "atividade incomum". Combinado com o Cloud Browser (`IPM_BROWSER_NUVEM=1`, Chrome real em
IP residencial), foi o que coletou Aurora e Balneário Arroio do Silva com 0 recusas do WAF. Nesse modo o CapSolver é
dispensável.

Como funciona:
1. Abre o relatório num Chromium headless (Playwright); entra no iframe se a consulta estiver nele.
2. Injeta um gancho no XHR da própria página: reescreve `registros` para 5000 (o mês inteiro numa requisição), troca
   o `turnstile_token` por um token nosso e guarda a resposta JSON.
3. Descobre a `action` do Turnstile (`rot_aca_processaDados`, ex.: `3344_101_processaDados`) interceptando a 1ª
   requisição sem enviá-la; sem a action o Cloudflare recusa o token.
4. Para cada `Mês/Ano`, resolve um token novo no CapSolver e consulta; guarda só prefeito, vice e vereador
   (`comum.mandato`).

Precisa de `CAPSOLVER_API_KEY` e do grupo opcional `atende` (playwright + requests), mais
`uv run playwright install chromium`. Três modos de browser:
- padrão: Chromium local + proxy residencial Floppydata, com o CapSolver resolvendo o Turnstile **no mesmo IP**;
- `IPM_USAR_PROXY=0`: Chromium local direto (CapSolver ProxyLess), só para teste;
- `IPM_BROWSER_NUVEM=1`: Chromium hospedado no Cloud Browser da Floppydata via CDP — sessões grátis, paga só o
  tráfego do proxy residencial BR (não precisa de browser local nem de servidor); ProxyLess.
Rodar com `--paralelo 1` e em lotes. Só os eleitos são gravados; CPF nunca é lido.
"""

from __future__ import annotations

import base64
import json
import os
import re
import secrets
import time
import urllib.request
from datetime import date
from urllib.parse import parse_qsl, urlsplit, urlunsplit

from ..comum import Linha, SemConsulta, mandato, sem_credencial, ver_colunas

EMPRESAS = ("ipm", "outra:ipmbrasil.org.br", "outra:atende.")
# A barreira do portal, para o índice de transparência verificada (comum.BARREIRAS): Cloudflare Turnstile em todos os portais Atende.Net.
BARREIRA = "captcha"
RELATORIO = "/transparencia/item/relacao-funcionario-x-salario"
FORMULARIO = "article.consulta_padrao"
MES = 'select[aria-label="Mês/Ano"]'
CONSULTAR = 'span[name="consultar"]'
REGISTROS = 5000
ACTION = "3344_101_processaDados"
CAPSOLVER = "https://api.capsolver.com"
FLOPPY = "https://api.floppydata.net/v2"
BROWSER_API = FLOPPY + "/browser/sessions"
ESPERA_CAPTCHA = 60
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")

# Reescreve o `registros` do processaDados, injeta o token e guarda a resposta. Roda no contexto da consulta.
GANCHO = """
(function () {
    if (window.__rhWrapped) return;
    window.__rhWrapped = true;
    function eDados(u) {
        return !!u && (String(u).indexOf("processaDados") !== -1 || String(u).indexOf("atende.php") !== -1);
    }
    var abrir = XMLHttpRequest.prototype.open;
    var enviar = XMLHttpRequest.prototype.send;
    XMLHttpRequest.prototype.open = function (metodo, url) {
        var args = Array.prototype.slice.call(arguments);
        this.__rhUrl = url;
        this.__rhDados = eDados(url);
        try {
            if (window.__rhReg && url && String(url).indexOf("processaDados") !== -1) {
                var trocado = String(url).replace(/([?&]registros=)\\d+/, "$1" + window.__rhReg);
                if (trocado !== String(url)) { args[1] = trocado; this.__rhUrl = trocado; }
            }
        } catch (erro) {}
        return abrir.apply(this, args);
    };
    XMLHttpRequest.prototype.send = function (corpo) {
        var xhr = this;
        try {
            if (xhr.__rhDados) {
                if (window.__rhAbort) {
                    window.__rhLearn = { url: xhr.__rhUrl };
                    return;
                }
                if (window.__rhToken && String(xhr.__rhUrl).indexOf("processaDados") !== -1) {
                    var texto = (corpo == null) ? "" : String(corpo);
                    texto = texto.split("&").filter(function (p) {
                        return p.indexOf("turnstile_token=") !== 0;
                    }).join("&");
                    corpo = (texto ? texto + "&" : "") + "turnstile_token=" + encodeURIComponent(window.__rhToken);
                }
                xhr.addEventListener("load", function () {
                    try { window.__rhResp = xhr.responseText; } catch (erro) {}
                });
            }
        } catch (erro) {}
        return enviar.call(this, corpo);
    };
    if (window.fetch && !window.__rhFetch) {
        window.__rhFetch = true;
        var buscar0 = window.fetch;
        window.fetch = function (entrada, init) {
            try {
                var url = (typeof entrada === "string") ? entrada : ((entrada && entrada.url) || "");
                if (eDados(url)) {
                    if (window.__rhReg) {
                        url = String(url).replace(/([?&]registros=)\\d+/, "$1" + window.__rhReg);
                    }
                    if (window.__rhAbort) {
                        window.__rhLearn = { url: url };
                        return Promise.resolve(new Response("", { status: 200 }));
                    }
                    init = init || {};
                    if (window.__rhToken && String(url).indexOf("processaDados") !== -1) {
                        var texto = (init.body == null) ? "" : String(init.body);
                        texto = texto.split("&").filter(function (p) {
                            return p.indexOf("turnstile_token=") !== 0;
                        }).join("&");
                        init = Object.assign({}, init, {
                            body: (texto ? texto + "&" : "") + "turnstile_token=" + encodeURIComponent(window.__rhToken)
                        });
                    }
                    var alvo = (typeof entrada === "string") ? url : new Request(url, entrada);
                    return buscar0.call(this, alvo, init).then(function (resp) {
                        try { resp.clone().text().then(function (t) { window.__rhResp = t; }); } catch (erro) {}
                        return resp;
                    });
                }
            } catch (erro) {}
            return buscar0.apply(this, arguments);
        };
    }
    function enfeita() {
        if (!window.turnstile || window.__rhTurnstile) return;
        window.__rhTurnstile = true;
        try {
            if (typeof window.turnstile.render === "function") {
                var render0 = window.turnstile.render;
                window.turnstile.render = function (cont, params) {
                    window.__rhPedeToken = true;
                    try {
                        var p = params || {};
                        window.__rhRenderParams = { sitekey: p.sitekey, action: p.action, cdata: p.cdata };
                        if (typeof p.callback === "function") window.__rhRenderCallback = p.callback;
                    } catch (erro) {}
                    return render0.apply(this, arguments);
                };
            }
            if (typeof window.turnstile.execute === "function") {
                var ex0 = window.turnstile.execute;
                window.turnstile.execute = function () {
                    window.__rhPedeToken = true;
                    return ex0.apply(this, arguments);
                };
            }
            if (typeof window.turnstile.getResponse === "function") {
                var gr = window.turnstile.getResponse;
                window.turnstile.getResponse = function () {
                    return window.__rhToken || gr.apply(this, arguments);
                };
            }
            if (typeof window.turnstile.isExpired === "function") {
                window.turnstile.isExpired = function () { return false; };
            }
        } catch (erro) {}
    }
    enfeita();
    var ciclo = setInterval(function () {
        enfeita();
        if (window.__rhTurnstile) clearInterval(ciclo);
    }, 200);
})();
"""

# Evasões básicas contra detecção de automação (navigator.webdriver, chrome runtime, plugins, WebGL).
STEALTH = """
(function () {
    try {
        Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
        Object.defineProperty(navigator, 'languages', {get: () => ['pt-BR', 'pt', 'en-US', 'en']});
        Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
        window.chrome = window.chrome || {runtime: {}};
        var q = navigator.permissions && navigator.permissions.query;
        if (q) navigator.permissions.query = function (p) {
            return p.name === 'notifications' ? Promise.resolve({state: 'denied'}) : q(p);
        };
        var gp = WebGLRenderingContext.prototype.getParameter;
        WebGLRenderingContext.prototype.getParameter = function (p) {
            if (p === 37445) return 'Intel Inc.';
            if (p === 37446) return 'Intel Iris OpenGL Engine';
            return gp.apply(this, arguments);
        };
    } catch (e) {}
})();
"""


RELATORIOS = ["relacao-funcionario-x-salario", "relacao-funcionario-x-pagamentos",
              "relacao-funcionario-x-salario-liquido", "relacao-de-funcionarios",
              "agente-publico", "salario-bruto", "relacao-matricula-x-cargo-x-salario"]


def candidatos(link: str) -> list[str]:
    """Itens de folha a tentar, começando pelo item do link do PNTP (que às vezes aponta para o lugar errado)."""
    m = re.search(r"/transparencia/item/([A-Za-z0-9\-_]+)", urlsplit(link or "").path or "")
    vistos, unicos = set(), []
    for x in (([m.group(1)] if m else []) + RELATORIOS):
        if x not in vistos:
            vistos.add(x)
            unicos.append(x)
    return unicos


def url_do_relatorio(link: str, relatorio: str | None = None) -> str:
    partes = urlsplit(link or "")
    if not partes.netloc:
        raise SemConsulta(f"link sem endereço: {link!r}")
    if relatorio:
        caminho = f"/transparencia/item/{relatorio}"
    else:
        m = re.search(r"/transparencia/item/([A-Za-z0-9\-_]+)", partes.path or "")
        caminho = f"/transparencia/item/{m.group(1)}" if m and m.group(1) in RELATORIOS else RELATORIO
    return urlunsplit((partes.scheme or "https", partes.netloc, caminho, "", ""))


def acao_do_item(url: str) -> tuple[str, str] | None:
    """A rotina e a ação do item de folha, lidas dos componentes da página (`dados="<base64>"`).

    A action do Turnstile é `<rotina>_<ação>_processaDados` e varia por portal (3344 na maioria, mas 3493 no
    Colombo, 3442 no Alvorada, 3200 no Gravataí...). Com a action errada o token é recusado como
    "atividade incomum"."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
            pagina = r.read()
    except Exception:  # noqa: BLE001  (sem a página, fica a action padrão)
        return None
    slug = urlsplit(url).path.rstrip("/").split("/")[-1]
    corpo = pagina[pagina.find(b"<body>"):] if b"<body>" in pagina else pagina
    for blob in re.findall(rb'\bdados="([A-Za-z0-9+/=]+)"', corpo):
        try:
            d = json.loads(base64.b64decode(blob))
        except (ValueError, TypeError):
            continue
        if not (isinstance(d, dict) and d.get("rotina") and d.get("acao")):
            continue
        alvo = urlsplit(str(d.get("url") or "")).path.rstrip("/").split("/")[-1]
        if not slug or alvo == slug:   # o componente do próprio item (a página traz o menu inteiro também)
            return str(d["rotina"]), str(d["acao"])
    return None


def meses_mais_recentes(textos: list[str], meses: int) -> list[tuple[str, str]]:
    vistos = set()
    for texto in textos:
        m = re.fullmatch(r"(\d{2})/(\d{4})", (texto or "").strip())
        if m:
            vistos.add((int(m.group(2)), int(m.group(1))))
    return [(f"{mes:02d}/{ano}", f"{ano}-{mes:02d}") for ano, mes in sorted(vistos, reverse=True)[:meses]]


def _num(valor) -> float | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    texto = str(valor).replace("R$", "").strip()
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    try:
        return float(texto)
    except ValueError:
        return None


def _mes_iso(valor) -> str:
    digitos = re.sub(r"\D", "", str(valor or ""))
    return f"{digitos[:4]}-{digitos[4:6]}" if len(digitos) >= 6 else ""


def linhas_da_resposta(orgao: dict, dados: dict, competencia: str, fonte: str,
                       hoje: str | None = None) -> list[Linha]:
    hoje = hoje or date.today().isoformat()
    out = []
    for item in (dados or {}).get("dados") or []:
        if not isinstance(item, dict):   # alguns relatórios vêm com lista de strings, não de objetos
            continue
        valor = item.get("valor") or {}
        if not isinstance(valor, dict):
            continue
        ver_colunas(valor, completo=True)
        cargo = str(valor.get("cardescricao") or valor.get("cargo") or valor.get("descricao") or "").strip()
        m = mandato(cargo)
        if not m or (m == "vereador") != (orgao["orgao"] == "camara"):
            continue
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None,
            uf=orgao["uf"], municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="ipm",
            mandato=m, nome=str(valor.get("uninomerazao") or valor.get("nome") or "").strip(), cargo=cargo,
            competencia=competencia or _mes_iso(valor.get("PeriodoFolha.odoMesAno") or valor.get("odomesano")),
            bruto=_num(next((valor.get(k) for k in ("provento", "bruto", "salariobruto", "total_proventos",
                                                      "brutototal") if valor.get(k) is not None), None)),
            liquido=_num(next((valor.get(k) for k in ("liquido", "valorLiquido", "salarioliquido", "total_liquido",
                                                        "liquidototal") if valor.get(k) is not None), None)),
            situacao=str(valor.get("PeriodoFolha.odoSituacao") or ""), fonte=fonte, coletado_em=hoje))
    return out


def proxy_floppydata() -> dict | None:
    """Uma conexão residencial sticky; None se não houver FLOPPY_API_KEY. Repete em 429/5xx."""
    chave = os.environ.get("FLOPPY_API_KEY")
    if not chave:
        print("    sem FLOPPY_API_KEY: seguindo direto (CapSolver ProxyLess)", flush=True)
        return None
    import secrets

    import requests

    corpo = {
        "type": os.environ.get("IPM_PROXY_TIPO", "residential"),
        "country": os.environ.get("IPM_PAIS", "BR"),
        "protocol": os.environ.get("IPM_PROXY_PROTOCOLO", "http"),
        "rotation": 15,
        "session": secrets.token_hex(6),
    }
    # ASNs brasileiros para espalhar o tráfego; sem isso o pool cai na Claro (28573), que o Atende marca.
    asns = [a.strip() for a in os.environ.get("IPM_PROXY_ASNS", "").split(",") if a.strip()]
    if asns:
        corpo["asn"] = secrets.choice(asns)
    elif os.environ.get("IPM_PROXY_ASN"):
        corpo["asn"] = os.environ["IPM_PROXY_ASN"]
    ultimo = None
    for tentativa in range(4):
        try:
            resposta = requests.post(f"{FLOPPY}/proxy/rotating/connections",
                                     headers={"X-Api-Key": chave, "Content-Type": "application/json"},
                                     json=corpo, timeout=30)
            if resposta.status_code in (429, 500, 502, 503, 504):
                raise _Transitorio(f"Floppydata HTTP {resposta.status_code}")
            resposta.raise_for_status()
            c = resposta.json()["connection"]
            return {"protocol": c.get("protocol", "http"), "host": c["host"], "port": int(c["port"]),
                    "username": c["username"], "password": c["password"]}
        except (requests.RequestException, KeyError, ValueError) as erro:
            ultimo = erro
            time.sleep(3 * (tentativa + 1))
    raise _Transitorio(f"Floppydata indisponível: {ultimo}")


def _com_nova_sessao(proxy: dict) -> dict:
    """Troca só o `session-<id>` do usuário: novo IP sem criar outra conexão na API."""
    import secrets

    novo = f"session-{secrets.token_hex(4)}"
    usuario = proxy["username"]
    if re.search(r"session-[^-]+", usuario):
        usuario = re.sub(r"session-[^-]+", novo, usuario)
    else:
        usuario = usuario + "-" + novo
    return {**proxy, "username": usuario}


def _resolver(chave: str, pagina: str, sitekey: str, action: str, proxy: dict | None = None,
              capsolver_proxy: str | None = None, prazo: int = 180, cdata: str | None = None) -> str:
    import requests

    tipo = "AntiTurnstileTask" if (proxy or capsolver_proxy) else "AntiTurnstileTaskProxyLess"
    tarefa = {"type": tipo, "websiteURL": pagina, "websiteKey": sitekey}
    meta = {}
    if action:
        meta["action"] = action
    if cdata:
        meta["cdata"] = cdata
    if meta:
        tarefa["metadata"] = meta
    if capsolver_proxy:
        tarefa["proxy"] = capsolver_proxy
    elif proxy:
        tarefa["proxy"] = (f"{proxy['protocol']}:{proxy['host']}:{proxy['port']}:"
                           f"{proxy['username']}:{proxy['password']}")
    for tentativa in range(2):
        resposta = requests.post(f"{CAPSOLVER}/createTask", json={"clientKey": chave, "task": tarefa},
                                 timeout=30).json()
        tarefa_id = resposta.get("taskId")
        if not tarefa_id:
            raise _Transitorio(f"CapSolver createTask: {resposta}")
        inicio = time.time()
        while time.time() - inicio < prazo:
            time.sleep(1)
            resultado = requests.post(f"{CAPSOLVER}/getTaskResult",
                                      json={"clientKey": chave, "taskId": tarefa_id}, timeout=30).json()
            if resultado.get("status") == "ready":
                return resultado["solution"]["token"]
            if resultado.get("errorCode") == "ERROR_TASK_NOT_FOUND":
                if time.time() - inicio < 20:
                    continue
                if tentativa == 0:
                    break
            if resultado.get("status") == "failed" or resultado.get("errorId"):
                raise _Transitorio(f"CapSolver: {resultado}")
        else:
            raise _Transitorio("CapSolver: tempo esgotado")
    raise _Transitorio("CapSolver: não resolveu o Turnstile")


def _lancar(pw, proxy: dict | None):
    headless = os.environ.get("IPM_HEADLESS", "1").strip().lower() not in ("0", "nao", "no", "false")
    opcoes = {"headless": headless, "args": ["--disable-blink-features=AutomationControlled", "--no-sandbox"]}
    canal = os.environ.get("IPM_CHANNEL", "").strip()
    if canal:   # ex.: "chrome" usa o Chrome instalado (mais parecido com um navegador de verdade)
        opcoes["channel"] = canal
    if proxy:
        opcoes["proxy"] = {
            "server": f"{proxy['protocol']}://{proxy['host']}:{proxy['port']}",
            "username": proxy["username"], "password": proxy["password"],
        }
    navegador = pw.chromium.launch(**opcoes)
    contexto = navegador.new_context(user_agent=UA, locale="pt-BR")
    if os.environ.get("IPM_STEALTH", "1").strip().lower() not in ("0", "nao", "no", "false"):
        contexto.add_init_script(STEALTH)
    contexto.add_init_script(GANCHO)   # roda antes do JS do site: pega o turnstile.render/execute já no começo
    pagina = contexto.new_page()
    return navegador, pagina


def _nuvem_navegador() -> tuple[str, str]:
    """Cria uma sessão do Cloud Browser da Floppydata (Chromium hospedado, proxy residencial BR).

    Devolve (id da sessão, connectUrl para `connect_over_cdp`). As sessões são grátis; paga-se só o tráfego do proxy.
    """
    import requests

    chave = os.environ.get("FLOPPY_API_KEY")
    if not chave:
        raise RuntimeError("Cloud Browser da Floppydata exige FLOPPY_API_KEY")
    corpo = {
        "proxy": {"type": os.environ.get("IPM_NUVEM_REDE", "residential"),
                  "location": {"countryCode": os.environ.get("IPM_PAIS", "BR")},
                  "rotation": {"mode": "sticky", "stickyKey": secrets.token_hex(8)}},
        "browser": {"fingerprint": {"strategy": "custom", "locale": "pt-BR",
                                    "timezone": "America/Sao_Paulo",
                                    "os": os.environ.get("IPM_NUVEM_SO", "windows"),
                                    "masking": {"canvas": "noise", "webgl": {"mode": "noise"},
                                                "audioContext": "noise", "clientRects": "noise",
                                                "webrtc": "proxy"}}},
        "runtime": {"timeoutSeconds": int(os.environ.get("IPM_SESSAO_SEGUNDOS", "900"))},
    }
    try:
        resposta = requests.post(BROWSER_API, headers={"X-Api-Key": chave}, json=corpo, timeout=60)
    except requests.RequestException as erro:
        raise _Transitorio(f"Cloud Browser: {erro}") from erro
    if resposta.status_code == 402:
        raise RuntimeError("Cloud Browser: sem saldo de tráfego de proxy (insufficient_balance)")
    if resposta.status_code in (429, 500, 502, 503, 504):
        raise _Transitorio(f"Cloud Browser: HTTP {resposta.status_code} (concorrência/limite)")
    resposta.raise_for_status()
    dados = resposta.json()
    return dados["id"], dados["connectUrl"]


def _nuvem_parar(sessao: str) -> None:
    """Encerra a sessão do Cloud Browser (sincroniza o estado e para a cobrança de tráfego)."""
    import requests

    try:
        requests.post(f"{BROWSER_API}/{sessao}/stop",
                      headers={"X-Api-Key": os.environ.get("FLOPPY_API_KEY", "")}, timeout=30)
    except Exception:  # noqa: BLE001 — encerrar é melhor-esforço
        pass


def _keepalive(alvo) -> None:
    """Um request leve para o Browser API não matar a sessão por inatividade (300 s de rede)."""
    try:
        alvo.evaluate("() => { try { fetch(location.href, {method: 'HEAD', cache: 'no-store'}); } catch (e) {} }")
    except Exception:  # noqa: BLE001
        pass


def _achar_frame(page, limite: int = 120):
    for _ in range(limite):
        if _ % 30 == 0:
            _keepalive(page)
        for frame in page.frames:
            try:
                if frame.query_selector(f"{FORMULARIO} {MES}"):
                    return frame
            except Exception:  # noqa: BLE001
                pass
        corpo = _texto(page).lower()
        if "página não foi encontrada" in corpo or "página que você procura não existe" in corpo:
            raise _PaginaNaoExiste("página não encontrada")
        page.wait_for_timeout(1000)
    raise _Transitorio("não carregou a consulta (proxy/página)")


def _clicar(frame) -> None:
    try:
        frame.locator(CONSULTAR).click(timeout=5000, force=True)
    except Exception:  # noqa: BLE001
        frame.evaluate("document.querySelector('span[name=\"consultar\"]').click()")


def _texto(frame) -> str:
    try:
        return frame.evaluate("document.body ? document.body.innerText : ''") or ""
    except Exception:  # noqa: BLE001
        return ""


def _descobrir_action(frame) -> str:
    frame.evaluate("() => { window.__rhAbort = true; window.__rhLearn = null; window.__rhRenderParams = null; }")
    frame.evaluate("t => { window.__rhToken = t; }", "0." + "A" * 1000)
    _clicar(frame)
    info = None
    for _ in range(240):
        info = frame.evaluate(
            "() => (window.__rhRenderParams || window.__rhLearn) ? "
            "{params: window.__rhRenderParams || null, learn: window.__rhLearn || null} : null"
        )
        if info:
            break
        frame.wait_for_timeout(250)
    frame.evaluate("() => { window.__rhAbort = false; window.__rhToken = null; }")
    if not info:
        raise SemConsulta("não capturei o widget do Turnstile para descobrir a action")
    action = (info.get("params") or {}).get("action")
    if not action and info.get("learn"):
        q = dict(parse_qsl(urlsplit(info["learn"]["url"]).query))
        action = f"{q.get('rot', '')}_{q.get('aca', '')}_{q.get('processo', '')}"
    if not action:
        raise SemConsulta("não consegui descobrir a action do Turnstile")
    origem = "render" if (info.get("params") or {}).get("action") else "url"
    print(f"    action {action} ({origem})", flush=True)
    return action


def _disparar_callback(frame, token) -> bool:
    for _ in range(40):
        feito = frame.evaluate(
            "t => { if (window.__rhRenderCallback) { try { window.__rhRenderCallback(t); return true; } "
            "catch (e) { return false; } } return false; }", token)
        if feito:
            return True
        frame.wait_for_timeout(250)
    return False


class _Transitorio(Exception):
    """A página não carregou (proxy lento/bloqueado); vale rotacionar e tentar de novo."""


class _PaginaNaoExiste(Exception):
    """O item não existe neste portal; passa para o próximo relatório candidato."""


class _CaptchaRecusado(Exception):
    """A WAF recusou o token; vale rotacionar o proxy (novo IP) e refazer o órgão."""


def _esperar_resposta(frame) -> dict:
    ultimo = ""
    for _ in range(240):
        corpo = _texto(frame)
        if "atividade incomum" in corpo or "restrito temporariamente" in corpo:
            raise _CaptchaRecusado("atividade incomum")
        texto = frame.evaluate("window.__rhResp || null")
        if texto:
            ultimo = texto
            try:
                dados = json.loads(texto)
            except ValueError:
                dados = None
            if isinstance(dados, dict):
                if "dados" in dados:
                    return dados
                msg = str((dados.get("retorno") or {}).get("msg", ""))
                if "atividade incomum" in msg or "captcha" in msg.lower() or "restrito" in msg.lower():
                    raise _CaptchaRecusado(msg[:160])
                raise RuntimeError(f"o portal recusou a consulta: {msg[:200]}")
        frame.wait_for_timeout(500)
    corpo = _texto(frame).replace("\n", " ")[:160]
    raise RuntimeError(f"a consulta não respondeu (resp={ultimo[:160]!r}; tela={corpo!r})")


def _consultar_mes(frame, texto_mes, chave, pagina, sitekey, action, proxy, capsolver_proxy=None,
                   nativo=False, cdata=None) -> dict:
    frame.evaluate("() => { window.__rhResp = null; window.__rhPedeToken = false; window.__rhToken = null; }")
    frame.select_option(MES, label=texto_mes)
    _clicar(frame)
    if nativo:
        # Deixa o widget do Turnstile resolver sozinho e a própria página mandar o token (sem CapSolver).
        for i in range(360):   # até ~3 min
            if i % 80 == 0:
                _keepalive(frame)
            if frame.evaluate("window.__rhResp || null"):
                return _esperar_resposta(frame)
            corpo = _texto(frame)
            if "atividade incomum" in corpo or "restrito temporariamente" in corpo:
                raise _CaptchaRecusado("atividade incomum")
            if i == 60:        # ~30 s: o widget pode ter resolvido depois do clique; tenta de novo
                _clicar(frame)
            frame.wait_for_timeout(500)
        return _esperar_resposta(frame)
    # O portal só pede Turnstile a cada ~6 consultas; esperamos ele pedir (render/execute) ou já responder.
    pediu = False
    for _ in range(60):
        if frame.evaluate("window.__rhPedeToken === true"):
            pediu = True
            break
        if frame.evaluate("window.__rhResp || null"):
            break
        frame.wait_for_timeout(250)
    if pediu or not frame.evaluate("window.__rhResp || null"):
        # Às vezes o portal não marca render/execute: força um token e dispara o callback.
        token = _resolver(chave, pagina, sitekey, action, proxy, capsolver_proxy, cdata=cdata)
        frame.evaluate("t => { window.__rhToken = t; }", token)
        frame.evaluate("t => { if (window.__rhRenderCallback) { try { window.__rhRenderCallback(t); } catch (e) {} } }", token)
        # Alguns portais só disparam a busca num novo clique depois do token no lugar.
        frame.wait_for_timeout(1000)
        if not frame.evaluate("window.__rhResp || null"):
            _clicar(frame)
    return _esperar_resposta(frame)


def _executar(orgao, meses, chave, proxy, capsolver_proxy=None, nuvem=False, nativo=False):
    try:
        from rebrowser_playwright.sync_api import sync_playwright
    except ImportError:
        from playwright.sync_api import sync_playwright

    url = url_do_relatorio(orgao.get("link"))
    sessao = None
    with sync_playwright() as pw:
        if nuvem:
            sessao, conecta = _nuvem_navegador()
            navegador = pw.chromium.connect_over_cdp(conecta)
            contexto = navegador.contexts[0] if navegador.contexts else navegador.new_context()
            try:
                if os.environ.get("IPM_STEALTH", "1").strip().lower() not in ("0", "nao", "no", "false"):
                    contexto.add_init_script(STEALTH)
                contexto.add_init_script(GANCHO)
            except Exception:  # noqa: BLE001 — contexto remoto pode recusar
                pass
            page = contexto.pages[0] if contexto.pages else contexto.new_page()
        else:
            navegador, page = _lancar(pw, proxy)
        try:
            if proxy and os.environ.get("IPM_DEBUG"):
                import requests
                try:
                    r = requests.post(f"{FLOPPY}/proxy/check",
                                      headers={"X-Api-Key": os.environ.get("FLOPPY_API_KEY", "")},
                                      json={"host": proxy["host"], "port": proxy["port"],
                                            "username": proxy["username"], "password": proxy["password"],
                                            "protocol": "http"}, timeout=30)
                    print("    debug /proxy/check:", r.text[:160], flush=True)
                except Exception as erro:  # noqa: BLE001
                    print("    debug /proxy/check falhou:", erro, flush=True)
                page.goto("https://api.ipify.org/?format=json", timeout=60000)
                print("    debug browser ip:", page.inner_text("body")[:160], flush=True)
            try:
                from rebrowser_playwright.sync_api import Error as PlaywrightError
            except ImportError:
                from playwright.sync_api import Error as PlaywrightError

            frame = None
            falhou_carregar = False
            for item in candidatos(orgao.get("link")):
                url = url_do_relatorio(orgao.get("link"), item)
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=120000)
                except PlaywrightError:
                    falhou_carregar = True
                    continue
                try:
                    frame = _achar_frame(page, limite=60)   # 60 s por item: o unblocking do Browser API pode demorar
                    break
                except _PaginaNaoExiste:
                    frame = None
                except _Transitorio:
                    frame = None
                    falhou_carregar = True
            if frame is None:
                if falhou_carregar:
                    raise _Transitorio("não carregou a consulta em nenhum item candidato")
                raise SemConsulta("o portal não tem o relatório de remuneração por mês (itens candidatos não existem)")
            frame.evaluate(GANCHO)
            frame.evaluate("r => { window.__rhReg = r; }", REGISTROS)

            textos = frame.eval_on_selector_all(
                f"{MES} option", "opcoes => opcoes.map(o => (o.textContent || '').trim())")
            publicados = len([t for t in textos if re.fullmatch(r"\d{2}/\d{4}", t)])
            escolhidos = meses_mais_recentes(textos, max(meses, 1))
            if not escolhidos:
                raise SemConsulta("o relatório Relação Funcionário x Salário não tem meses publicados")
            resumo = {"consulta": url, "meses_publicados": publicados,
                      "ultimo_mes": escolhidos[0][1], "cargos": "PREFEITO; VICE; VEREADOR"}

            sitekey = None
            rotina_acao = acao_do_item(url)   # a rotina certa do item: a action do Turnstile depende dela
            action = f"{rotina_acao[0]}_{rotina_acao[1]}_processaDados" if rotina_acao else ACTION
            cdata = None
            if not nativo:
                # Lê o que o widget do Turnstile realmente renderizou: action/cdata/sitekey variam por portal.
                for _ in range(40):   # até ~10 s
                    info = frame.evaluate("() => window.__rhRenderParams || null")
                    if info:
                        sitekey = info.get("sitekey") or sitekey
                        action = info.get("action") or action
                        cdata = info.get("cdata") or cdata
                        if sitekey:
                            break
                    frame.wait_for_timeout(250)
                if not sitekey:
                    sitekey = frame.evaluate("window.__sTurnstileSiteKey || null")
                if not sitekey:
                    raise SemConsulta("a consulta não tem o sitekey do Turnstile")
            pagina = frame.evaluate("location.href")

            out = []
            for texto_mes, iso in escolhidos:
                dados = _consultar_mes(frame, texto_mes, chave, pagina, sitekey, action, proxy, capsolver_proxy,
                                       nativo, cdata)
                out += linhas_da_resposta(orgao, dados, iso, url)
            return out, resumo
        finally:
            try:
                navegador.close()
            except Exception:  # noqa: BLE001 — pode já ter caído
                pass
            if sessao:
                _nuvem_parar(sessao)


def usa_brightdata():
    return os.environ.get("IPM_BROWSER_BRIGHTDATA", "").strip().lower() in ("1", "sim", "true")


def coletar(orgao: dict, meses: int, chave: str | None = None, *, ao_receber=None) -> tuple[list[Linha], dict]:
    if usa_brightdata():
        from .. import ipm_brightdata
        return ipm_brightdata.consultar(orgao, meses, ao_receber=ao_receber)
    chave = chave or os.environ.get("CAPSOLVER_API_KEY")
    nativo = os.environ.get("IPM_CAPTCHA_NATIVO", "").strip().lower() in ("1", "sim", "true")
    if not chave and not nativo:
        raise RuntimeError("IPM/Atende.Net exige captcha: defina CAPSOLVER_API_KEY (ou IPM_CAPTCHA_NATIVO=1)")
    if os.environ.get("IPM_SO_ATENDE", "").strip().lower() in ("1", "sim", "true"):
        host = (urlsplit(orgao.get("link") or "").hostname or "").lower()
        if not host.endswith(".atende.net"):
            raise SemConsulta(f"link fora do *.atende.net ({host}); tratar à parte")

    tentativas = max(1, int(os.environ.get("IPM_TENTATIVAS", "4")))
    capsolver_proxy = os.environ.get("IPM_CAPSOLVER_PROXY", "").strip() or None
    nuvem = os.environ.get("IPM_BROWSER_NUVEM", "").strip().lower() in ("1", "sim", "true")
    # Padrão: proxy residencial compartilhado por browser e CapSolver (o token do Turnstile casa com o IP).
    # `IPM_USAR_PROXY=0` desliga (vai direto); `IPM_BROWSER_NUVEM=1` usa o Cloud Browser.
    usar_proxy = os.environ.get("IPM_USAR_PROXY", "1").strip().lower() not in ("0", "nao", "no", "false")
    proxy, ultimo = None, None
    if usar_proxy and not capsolver_proxy and not nuvem:
        try:
            proxy = proxy_floppydata()
        except _Transitorio as erro:
            print(f"    Floppydata indisponível ({sem_credencial(str(erro))}); seguindo direto", flush=True)
            proxy = None
    for _ in range(tentativas):
        if nativo:
            print("    captcha: widget nativo (sem CapSolver)", flush=True)
        if nuvem:
            print("    browser: Floppydata Cloud Browser (CDP, proxy residencial)", flush=True)
        elif capsolver_proxy:
            print("    proxy: CapSolver via " + capsolver_proxy.split(":")[0] + ":... (browser direto)", flush=True)
        else:
            print("    proxy: " + (f"{proxy['host']}:{proxy['port']}" if proxy else "direto"), flush=True)
        try:
            return _executar(orgao, meses, chave, proxy, capsolver_proxy, nuvem, nativo)
        except (_CaptchaRecusado, _Transitorio) as erro:
            ultimo = erro
            print(f"    falha transitória ({sem_credencial(str(erro))}); rotacionando IP e refazendo o órgão", flush=True)
            proxy = _com_nova_sessao(proxy) if (proxy and not nuvem) else None
            continue
    raise RuntimeError(f"não consegui depois de {tentativas} tentativas: {ultimo}")
