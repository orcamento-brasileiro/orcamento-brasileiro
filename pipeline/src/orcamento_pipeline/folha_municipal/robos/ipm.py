"""Robô da IPM/Atende.Net (`<órgão>.atende.net/transparencia/item/relacao-funcionario-x-salario`).

A IPM é a 3ª/4ª maior empresa de portal no PNTP 2026 (400 órgãos). O relatório "Relação Funcionário x Salário" dá
nome, cargo, bruto, descontos e líquido por mês, que é o que o projeto precisa dos eleitos. A consulta é protegida por
Cloudflare Turnstile (o mesmo `sitekey` em todas as prefeituras Atende.Net) e o `turnstile_token` é de uso único e
**validado contra o IP de quem resolveu**. Esta é a ÚNICA exceção à regra "não contornar captcha" (decisão de
05/12/2026): o token é resolvido pelo CapSolver, sem ação humana, e a carga é rodada à mão.

Para o token valer, o Chrome que faz a consulta e o CapSolver que resolve o Turnstile têm de sair **pelo mesmo IP**.
Por isso o robô abre uma conexão sticky na Floppydata (residencial, BR, sessão própria) por órgão e usa esse proxy nos
dois: no Playwright (`proxy=` com usuário/senha) e na task `AntiTurnstileTask` do CapSolver. É usada uma sessão nova a
cada órgão (rotaciona o IP).

Como funciona:
1. Abre o relatório num Chromium headless (Playwright) pelo proxy; entra no iframe se a consulta estiver nele.
2. Injeta um gancho no XHR da própria página: reescreve `registros` para 5000 (o mês inteiro numa requisição), troca
   o `turnstile_token` por um token nosso e guarda a resposta JSON.
3. Descobre a `action` do Turnstile (`rot_aca_processaDados`, ex.: `3344_101_processaDados`) interceptando a 1ª
   requisição sem enviá-la; sem a action o Cloudflare recusa o token.
4. Para cada `Mês/Ano`, resolve um token novo no CapSolver **pelo mesmo proxy** e consulta; guarda só prefeito, vice
   e vereador (`comum.mandato`).

Precisa de `CAPSOLVER_API_KEY`, `FLOPPY_API_KEY` e do grupo opcional `atende` (playwright + requests), mais
`uv run playwright install chromium`. Sem `FLOPPY_API_KEY` cai para "direto" (sem proxy), que costuma ser recusado
porque o token foi resolvido noutro IP. Rodar com `--paralelo 1` e em lotes. Só os eleitos são gravados; CPF nunca é
lido.
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import date
from urllib.parse import parse_qsl, urlsplit, urlunsplit

from ..comum import Linha, SemConsulta, mandato

EMPRESAS = ("ipm", "outra:ipmbrasil.org.br", "outra:atende.")
RELATORIO = "/transparencia/item/relacao-funcionario-x-salario"
FORMULARIO = "article.consulta_padrao"
MES = 'select[aria-label="Mês/Ano"]'
CONSULTAR = 'span[name="consultar"]'
REGISTROS = 5000
ACTION = "3344_101_processaDados"
CAPSOLVER = "https://api.capsolver.com"
FLOPPY = "https://api.floppydata.net/v2"
ESPERA_CAPTCHA = 60
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")

# Reescreve o `registros` do processaDados, injeta o token e guarda a resposta. Roda no contexto da consulta.
GANCHO = """
(function () {
    if (window.__rhWrapped) return;
    window.__rhWrapped = true;
    var abrir = XMLHttpRequest.prototype.open;
    var enviar = XMLHttpRequest.prototype.send;
    XMLHttpRequest.prototype.open = function (metodo, url) {
        var args = Array.prototype.slice.call(arguments);
        this.__rhUrl = url;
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
            if (xhr.__rhUrl && String(xhr.__rhUrl).indexOf("processaDados") !== -1) {
                if (window.__rhAbort) {
                    window.__rhLearn = { url: xhr.__rhUrl };
                    return;
                }
                if (window.__rhToken) {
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


def url_do_relatorio(link: str) -> str:
    partes = urlsplit(link or "")
    if not partes.netloc:
        raise SemConsulta(f"link sem endereço: {link!r}")
    return urlunsplit((partes.scheme or "https", partes.netloc, RELATORIO, "", ""))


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
        valor = item.get("valor") or {}
        cargo = str(valor.get("cardescricao") or "").strip()
        m = mandato(cargo)
        if not m:
            continue
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None,
            uf=orgao["uf"], municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="ipm",
            mandato=m, nome=str(valor.get("uninomerazao") or "").strip(), cargo=cargo,
            competencia=competencia or _mes_iso(valor.get("PeriodoFolha.odoMesAno") or valor.get("odomesano")),
            bruto=_num(valor.get("provento")), liquido=_num(valor.get("liquido")),
            situacao=str(valor.get("PeriodoFolha.odoSituacao") or ""), fonte=fonte, coletado_em=hoje))
    return out


def proxy_floppydata() -> dict | None:
    """Uma conexão residencial sticky; None se não houver FLOPPY_API_KEY. Repete em 429/5xx."""
    chave = os.environ.get("FLOPPY_API_KEY")
    if not chave:
        print("    sem FLOPPY_API_KEY: seguindo direto (o token pode ser recusado por IP)", flush=True)
        return None
    import secrets

    import requests

    corpo = {
        "type": os.environ.get("IPM_PROXY_TIPO", "residential"),
        "country": os.environ.get("IPM_PAIS", "BR"),
        "protocol": "http",
        "rotation": 15,
        "session": secrets.token_hex(6),
    }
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
              prazo: int = 180) -> str:
    import requests

    tipo = "AntiTurnstileTask" if proxy else "AntiTurnstileTaskProxyLess"
    tarefa = {"type": tipo, "websiteURL": pagina, "websiteKey": sitekey}
    if action:
        tarefa["metadata"] = {"action": action}
    if proxy:
        tarefa["proxy"] = (f"{proxy['protocol']}:{proxy['host']}:{proxy['port']}:"
                           f"{proxy['username']}:{proxy['password']}")
    for tentativa in range(2):
        resposta = requests.post(f"{CAPSOLVER}/createTask", json={"clientKey": chave, "task": tarefa},
                                 timeout=30).json()
        tarefa_id = resposta.get("taskId")
        if not tarefa_id:
            raise RuntimeError(f"CapSolver createTask: {resposta}")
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
                raise RuntimeError(f"CapSolver: {resultado}")
        else:
            raise RuntimeError("CapSolver: tempo esgotado")
    raise RuntimeError("CapSolver: não resolveu o Turnstile")


def _lancar(pw, proxy: dict | None):
    opcoes = {"headless": True, "args": ["--disable-blink-features=AutomationControlled"]}
    if proxy:
        opcoes["proxy"] = {
            "server": f"http://{proxy['host']}:{proxy['port']}",
            "username": proxy["username"], "password": proxy["password"],
        }
    navegador = pw.chromium.launch(**opcoes)
    contexto = navegador.new_context(user_agent=UA, locale="pt-BR")
    pagina = contexto.new_page()
    return navegador, pagina


def _achar_frame(page):
    for _ in range(120):
        for frame in page.frames:
            try:
                if frame.query_selector(f"{FORMULARIO} {MES}"):
                    return frame
            except Exception:  # noqa: BLE001
                pass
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


def _consultar_mes(frame, texto_mes, chave, pagina, sitekey, action, proxy) -> dict:
    frame.evaluate("() => { window.__rhResp = null; window.__rhPedeToken = false; window.__rhToken = null; }")
    frame.select_option(MES, label=texto_mes)
    _clicar(frame)
    # O portal só pede Turnstile a cada ~6 consultas; esperamos ele pedir (render/execute) ou já responder.
    pediu = False
    for _ in range(60):
        if frame.evaluate("window.__rhPedeToken === true"):
            pediu = True
            break
        if frame.evaluate("window.__rhResp || null"):
            break
        frame.wait_for_timeout(250)
    if pediu:
        token = _resolver(chave, pagina, sitekey, action, proxy)
        frame.evaluate("t => { window.__rhToken = t; }", token)
        frame.evaluate("t => { if (window.__rhRenderCallback) { try { window.__rhRenderCallback(t); } catch (e) {} } }", token)
    return _esperar_resposta(frame)


def _executar(orgao, meses, chave, proxy):
    from playwright.sync_api import sync_playwright

    url = url_do_relatorio(orgao.get("link"))
    with sync_playwright() as pw:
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
            page.goto(url, wait_until="domcontentloaded", timeout=120000)
            frame = _achar_frame(page)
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

            sitekey = frame.evaluate("window.__sTurnstileSiteKey || null")
            if not sitekey:
                raise SemConsulta("a consulta não tem o sitekey do Turnstile")
            pagina = frame.evaluate("location.href")
            action = ACTION

            out = []
            for texto_mes, iso in escolhidos:
                dados = _consultar_mes(frame, texto_mes, chave, pagina, sitekey, action, proxy)
                out += linhas_da_resposta(orgao, dados, iso, url)
            return out, resumo
        finally:
            navegador.close()


def coletar(orgao: dict, meses: int, chave: str | None = None) -> tuple[list[Linha], dict]:
    chave = chave or os.environ.get("CAPSOLVER_API_KEY")
    if not chave:
        raise RuntimeError("IPM/Atende.Net exige captcha: defina CAPSOLVER_API_KEY")

    tentativas = max(1, int(os.environ.get("IPM_TENTATIVAS", "4")))
    proxy, ultimo = None, None
    for _ in range(tentativas):
        if proxy is None:
            try:
                proxy = proxy_floppydata()
            except _Transitorio as erro:
                ultimo = erro
                print(f"    Floppydata indisponível ({erro}); tentando de novo", flush=True)
                continue
        print("    proxy: " + (f"{proxy['host']}:{proxy['port']}" if proxy else "direto"), flush=True)
        try:
            return _executar(orgao, meses, chave, proxy)
        except (_CaptchaRecusado, _Transitorio) as erro:
            ultimo = erro
            print(f"    falha transitória ({erro}); rotacionando IP e refazendo o órgão", flush=True)
            proxy = _com_nova_sessao(proxy) if proxy else None
            continue
    raise RuntimeError(f"não consegui depois de {tentativas} tentativas: {ultimo}")
