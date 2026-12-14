"""Robô do portal da Prefeitura de Ilhéus (`transparencia.ilheus.ba.gov.br/servidores`).

O portal é ASP.NET com AngularJS (Gaia) e todo ele está atrás do desafio interativo da Cloudflare ("Um momento…
Confirme que é humano"). O Chromium que o Playwright lança é detectado e o desafio entra em laço; já um Google Chrome
**real**, aberto normalmente com `--remote-debugging-port` e conectado por CDP (`connect_over_cdp`), passa o desafio em
~20-40s. É o que este robô faz (precisa de display e do Chrome instalado; no Mac é o caminho padrão).

Depois do desafio, o robô conversa com a mesma API da tela, por `fetch` dentro da página (para herdar o cookie de
liberação):
- `POST /transparencia/tpc_geral_data.ashx?metodo=GetEntidade`: os órgãos (prefeitura, autarquias...);
- `POST /transparencia/servidor/tpc_servidor_data.ashx?metodo=ServidorGetCompetencia&entidade=<id>`: os meses
  ("MM/AAAA");
- `POST /transparencia/servidor/tpc_servidor_data.ashx?metodo=ServidorGetNomeGrid` com
  `{parameters:{search:{value:<nome>},...}, entidade, competencia, ...}`: a folha por nome. Cada linha traz
  `nmServidor`, `nmCargo`, `nmTipo` (Normal, Adiantamento 13º, Complementar...) e `vldefault` (o valor do mês).

Entram só os eleitos de 2024 do TSE (prefeito e vice na prefeitura, vereadores na Câmara), achados pelo nome e pelo
cargo. Só a linha "Normal" é lida como bruto do mês; o portal não mostra os descontos nessa tela, então o líquido fica
vazio (`None`).
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import signal
import socket
import subprocess
import tempfile
import time
import urllib.request
from datetime import date
from urllib.parse import urlsplit

from ..comum import Linha, SemConsulta, eleitos_2024, mandato, sem_acento
from ._mensal import num
from .recife import nome_compativel

EMPRESAS = ("ilheus",)
EMPRESA = "ilheus"
DO_ORGAO = {"prefeitura": {"prefeito", "vice-prefeito"}, "camara": {"vereador"}}
ESPERA_CHALLENGE = 70
CHROME = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    shutil.which("google-chrome"),
    shutil.which("google-chrome-stable"),
    shutil.which("chromium"),
    shutil.which("chromium-browser"),
]
COLS = [("nmMatricula", 0), ("nmServidor", 1), ("nmUnidade", 2), ("nmLotacao", 3), ("nmCargo", 4),
        ("nmSituacao", 5), ("nmVinculo", 6), ("nmTipo", 7), ("vldefault", 8)]

FETCH = """
async ([url, body]) => {
    const r = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json; charset=utf-8'},
                                body: JSON.stringify(body)});
    return {status: r.status, text: await r.text()};
}
"""


def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _binario() -> str:
    for c in CHROME:
        if c and os.path.exists(c):
            return c
    raise SemConsulta("o portal de Ilhéus exige o Chrome real (Cloudflare); não achei o Google Chrome instalado")


@contextlib.contextmanager
def _chrome():
    from playwright.sync_api import sync_playwright

    perfil = tempfile.mkdtemp(prefix="folha-ilheus-")
    porta = _porta_livre()
    proc = subprocess.Popen(
        [_binario(), f"--remote-debugging-port={porta}", f"--user-data-dir={perfil}",
         "--no-first-run", "--no-default-browser-check", "--disable-blink-features=AutomationControlled",
         "--window-size=1366,900", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        fim = time.monotonic() + 20
        while time.monotonic() < fim:
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{porta}/json/version", timeout=1).read()
                break
            except Exception:
                time.sleep(0.5)
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{porta}")
            try:
                ctx = browser.contexts[0]
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                page.set_default_timeout(60_000)
                yield page
            finally:
                browser.close()
    finally:
        proc.send_signal(signal.SIGTERM)
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        shutil.rmtree(perfil, ignore_errors=True)


def _passar_challenge(page, link: str) -> None:
    page.goto(link, wait_until="domcontentloaded", timeout=60_000)
    fim = time.monotonic() + ESPERA_CHALLENGE
    while time.monotonic() < fim:
        try:
            titulo = page.title().lower()
        except Exception:
            titulo = ""
        if "um momento" not in titulo and "just a moment" not in titulo:
            try:
                if len(page.content()) > 3000:
                    return
            except Exception:
                pass
        time.sleep(2)
    raise ConnectionError("Cloudflare: o desafio 'Um momento…' não passou no Chrome real em "
                          f"{ESPERA_CHALLENGE}s (portal de Ilhéus)")


def _post(page, url: str, body) -> dict | list:
    r = page.evaluate(FETCH, [url, body])
    if r["status"] >= 400:
        raise ConnectionError(f"{url}: {r['status']} {r['text'][:150]!r}")
    try:
        return json.loads(r["text"] or "null")
    except ValueError:
        raise SemConsulta(f"{url}: resposta não é JSON") from None


def _escolher_entidade(entidades: list[dict], orgao: str) -> dict:
    import re

    rx = re.compile(r"CAMARA|LEGISLATIV" if orgao == "camara" else r"^PREFEITURA|^MUNICIPIO")
    for e in entidades:
        if rx.search(sem_acento(e.get("nome") or "")):
            return e
    if len(entidades) == 1:
        return entidades[0]
    raise SemConsulta(f"a lista de entidades do portal não tem a {orgao}")


def _corpo_grid(entidade: int, competencia: str, nome: str, length: int = 25) -> dict:
    return {
        "parameters": {
            "draw": 1,
            "columns": [{"data": d, "name": "", "searchable": True, "orderable": True,
                         "search": {"value": "", "regex": False}} for d, _ in COLS],
            "order": [{"column": 0, "dir": "desc"}, {"column": 1, "dir": "desc"}],
            "start": 0, "length": length, "search": {"value": nome, "regex": False},
        },
        "entidade": entidade, "competencia": competencia, "unidade": "", "cargo": "", "funcao": "",
        "vinculo": "", "vlInicio": "0", "vlFim": "0", "grupocalculo": "", "covid": None,
    }


def coletar(orgao: dict, meses: int, hoje: date | None = None) -> tuple[list[Linha], dict]:
    hoje = hoje or date.today()
    u = urlsplit(orgao.get("link") or "")
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {orgao.get('link')}")
    origem = f"{u.scheme or 'https'}://{u.netloc}"
    quero = DO_ORGAO[orgao["orgao"]]
    eleitos = [(c, n) for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if mandato(c) in quero]
    if not eleitos:
        raise SemConsulta("não há eleitos de 2024 do TSE para procurar pelo nome")

    with _chrome() as page:
        _passar_challenge(page, orgao["link"])
        ent = _escolher_entidade(
            _post(page, origem + "/transparencia/tpc_geral_data.ashx?metodo=GetEntidade", {}) or [],
            orgao["orgao"])
        entidade = int(ent["id"])
        comps = [c["id"] for c in _post(
            page, origem + f"/transparencia/servidor/tpc_servidor_data.ashx?metodo=ServidorGetCompetencia"
                         f"&entidade={entidade}", {}) or [] if c.get("id")]
        if not comps:
            raise SemConsulta(f"o portal de Ilhéus não lista competências para {ent.get('nome')}")

        # {competência: {(nome, cargo): bruto}}
        por_mes: dict[str, dict[tuple[str, str], float | None]] = {}
        for comp in comps:
            achou_no_mes = False
            for _cargo_tse, nome in eleitos:
                corpo = _corpo_grid(entidade, comp, sem_acento(nome))
                dados = (_post(
                    page, origem + "/transparencia/servidor/tpc_servidor_data.ashx?metodo=ServidorGetNomeGrid",
                    corpo) or {}).get("data") or []
                for r in dados:
                    if (r.get("nmTipo") or "").strip() != "Normal":
                        continue
                    cargo = (r.get("nmCargo") or "").strip()
                    m = mandato(cargo)
                    if not m or m not in quero:
                        continue
                    if not nome_compativel(r.get("nmServidor") or "", nome):
                        continue
                    valor = num(r.get("vldefault"))
                    chave = ((r.get("nmServidor") or nome).strip(), cargo)
                    atual = por_mes.setdefault(comp, {}).get(chave)
                    if chave not in por_mes[comp] or (valor or 0) > (atual or 0):
                        por_mes[comp][chave] = valor
                        achou_no_mes = True
            if not achou_no_mes:
                por_mes.pop(comp, None)
            if len(por_mes) >= meses:
                break

    if not por_mes:
        raise SemConsulta(f"o portal de Ilhéus não devolveu remuneração para os eleitos de {orgao['municipio']}")
    competencias = sorted(por_mes, key=lambda c: (c[3:], c[:2]), reverse=True)[:meses]
    out: list[Linha] = []
    cargos: set[str] = set()
    for comp in competencias:
        mes, ano = comp.split("/")
        for (nome, cargo), bruto in sorted(por_mes[comp].items()):
            cargos.add(cargo)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=EMPRESA, mandato=mandato(cargo),
                nome=nome, cargo=cargo, competencia=f"{ano}-{int(mes):02d}", bruto=bruto, liquido=None,
                situacao="Normal", fonte=origem + "/servidores-por-nomes", coletado_em=hoje.isoformat()))
    return out, {"consulta": f"API {origem}/transparencia/servidor/tpc_servidor_data.ashx ({ent.get('nome')})",
                 "ultimo_mes": f"{competencias[0][3:]}-{int(competencias[0][:2]):02d}",
                 "meses_publicados": len(competencias), "cargos": "; ".join(sorted(cargos))}
