"""Robô da Centi (<órgão>.centi.com.br): prefeituras e Câmaras de MT, GO e TO.

O portal é ASP.NET MVC. A tela `/servidor/remuneracao` tem o formulário de busca (órgão, mês, ano, nome, cargo) e um
widget hCaptcha (sitekey `75fe64cc-53ce-4838-ba1a-8130a498d7c4`, o mesmo em todos os portais Centi). A busca é um
POST do próprio formulário (form-urlencoded, para a URL da página) e leva o token em dois lugares, como o navegador
faz: no campo `h-captcha-response` e no cabeçalho `X-HCaptcha-Response`. Sem token o servidor responde 403
`{"success":false,"captcha":"necessario"}`; com token inválido, 403 `{"captcha":"invalido"}`.

**Bloqueio em 11/12/2026:** o CapSolver não resolve hCaptcha. A API (`/createTask` com `HCaptchaTaskProxyLess`,
`HCaptchaTask`, `HCaptchaEnterpriseTask...`) responde `ERROR_INVALID_TASK_DATA: We don't support this service`, e a
lista oficial de cobertura do CapSolver não tem hCaptcha (só reCAPTCHA, Turnstile, Cloudflare, AWS WAF, GeeTest,
MTCaptcha, DataDome, BotDeflector, ImageToText e VisionEngine). O hCaptcha da Centi é um desafio interativo
(seleção de imagens ou "arraste a peça", em canvas), não um token que se resolva por API. Por isso, sem
`CENTI_HCAPTCHA_TOKEN` (token obtido à mão ou por outro provedor), os órgãos ficam `sem-consulta` com esse motivo.

Se um dia houver um solucionador de hCaptcha, o resto do robô já está pronto: ele resolve o captcha, faz o POST com
o token, lê a tabela HTML (nome, cargo, bruto e líquido) e guarda só prefeito, vice e vereador. O token do Centi vale
por ~1 minuto no servidor (o próprio `/js/hcaptcha-helper.js` diz que o ticket de 1 min dispensa o token seguinte),
então um token atende vários meses seguidos; quando vence, o robô pede outro.

Em 05/12/2026: 9 dos 12 órgãos com a tela e o captcha; as Câmaras de Matrinchã e São Domingos (GO) não têm a tela
(404, o portal não publica a remuneração); a Câmara de Luciara (MT) responde 500 em todo o site.
"""

from __future__ import annotations

import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import Http, Linha, SemConsulta, UA, mandato

EMPRESAS = ("outra:centi.com.br",)
CAMINHO = "/servidor/remuneracao"
SITEKEY = "75fe64cc-53ce-4838-ba1a-8130a498d7c4"   # o mesmo em todos os portais Centi (11/12/2026)
CAPSOLVER = "https://api.capsolver.com"
ESPERA_CAPTCHA = 180
ITENS_POR_PAGINA = 200

_TAG = re.compile(r"<[^>]+>")
_ESPACO = re.compile(r"\s+")


def ler_link(link: str) -> str:
    """A tela de remuneração do órgão, a partir do link do PNTP (mantém o `?idorgao=N`, se houver)."""
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc.endswith(".centi.com.br"):
        raise SemConsulta(f"link fora da Centi: {link}")
    return urllib.parse.urlunsplit(("https", u.netloc, CAMINHO, u.query, ""))


def examinar(status: int, pagina: str, url: str) -> None:
    """Confere a tela. Levanta SemConsulta/ConnectionError; se houver hCaptcha, volta para o coletor resolver."""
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


def _http_json(caminho: str, corpo: dict, prazo: int = 30) -> dict:
    req = urllib.request.Request(CAPSOLVER + caminho, data=json.dumps(corpo).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=prazo) as r:
        return json.loads(r.read() or b"{}")


def _capsolver(website_url: str, sitekey: str) -> str:
    """Token do hCaptcha pelo CapSolver. Hoje ele não oferece hCaptcha (ver o docstring): vira SemConsulta."""
    chave = os.environ.get("CAPSOLVER_API_KEY", "").strip()
    if not chave:
        raise SemConsulta("a busca da Centi pede hCaptcha e não há CAPSOLVER_API_KEY definida")
    tarefa = {"type": "HCaptchaTaskProxyLess", "websiteURL": website_url, "websiteKey": sitekey}
    try:
        resposta = _http_json("/createTask", {"clientKey": chave, "task": tarefa})
    except urllib.error.HTTPError as e:
        try:
            resposta = json.loads(e.read() or b"{}")
        except ValueError:
            raise ConnectionError(f"CapSolver createTask: HTTP {e.code}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise ConnectionError(f"CapSolver indisponível: {e}") from e
    mensagem = str(resposta.get("errorDescription") or "")
    if not resposta.get("taskId"):
        if "support" in mensagem.lower() or "hcaptcha" in mensagem.lower() or not mensagem:
            raise SemConsulta("a busca da Centi pede hCaptcha e o CapSolver não resolve hCaptcha "
                              f"({mensagem or resposta.get('errorCode') or resposta})")
        raise ConnectionError(f"CapSolver createTask: {resposta}")
    tarefa_id = resposta["taskId"]
    inicio = time.time()
    while time.time() - inicio < ESPERA_CAPTCHA:
        time.sleep(2)
        try:
            resultado = _http_json("/getTaskResult", {"clientKey": chave, "taskId": tarefa_id})
        except (urllib.error.URLError, TimeoutError):
            continue
        if resultado.get("status") == "ready":
            solucao = resultado.get("solution") or {}
            return solucao.get("gRecaptchaResponse") or solucao.get("token") or solucao.get("answer") or ""
        if resultado.get("status") == "failed" or resultado.get("errorId"):
            raise ConnectionError(f"CapSolver: {resultado}")
    raise ConnectionError("CapSolver: tempo esgotado")


def _token(website_url: str, sitekey: str) -> str:
    """O token do hCaptcha: o do `CENTI_HCAPTCHA_TOKEN` (manual/outro solucionador) ou o do CapSolver."""
    manual = os.environ.get("CENTI_HCAPTCHA_TOKEN", "").strip()
    if manual:
        return manual
    return _capsolver(website_url, sitekey)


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


def coletar(orgao: dict, meses: int, http: Http | None = None) -> tuple[list[Linha], dict]:
    url = ler_link(orgao["link"])
    http = http or Http(tempo=30)
    status, corpo = http.chamar(url, cabecalhos={"Accept": "text/html,*/*"})
    pagina = corpo.decode("utf-8", "replace")
    examinar(status, pagina, url)
    sitekey = _sitekey(pagina)
    idorgao = _idorgao(url, pagina)
    token = _token(url, sitekey)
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
        if st == 403 and b'"captcha"' in resp:
            # O token venceu (o servidor dá ~1 min): pede outro e repete o mês uma vez.
            token = _token(url, sitekey)
            dados["h-captcha-response"] = token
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
