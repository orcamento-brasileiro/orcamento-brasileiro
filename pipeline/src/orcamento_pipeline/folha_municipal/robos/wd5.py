"""Robô da WD5 (Laravel/Livewire, `<órgão>/transparencia/servidores`), em Roraima.

A lista é renderizada no servidor pelo Livewire, mas trocar o mês/ano e abrir "proventos e descontos" são chamadas que
dependem do estado da sessão (o `_token`/snapshot da página). Por isso o robô abre a página num Chromium headless
(Playwright, grupo opcional `atende`), filtra pelo cargo de mandato no campo "Buscar por cargo" (que reduz a lista e
evita paginar os outros servidores) e lê a tabela mês a mês.

O valor da coluna "Remuneração" é o líquido. Para ter o bruto, o robô abre a página de cada eleito e o modal
"Detalhar" da competência, que mostra "Total de proventos" e "Salário líquido". Só nome, cargo e valores são lidos; o
CPF (mascarado) que aparece na página nunca é lido.

Para os meses, o estado do componente (`publico.transparencia.servidor.servidores`) traz `competencias` (as que têm
folha) e o ano selecionado; o robô navega pelos anos com `navegarAno` e escolhe o mês com `selecionarMes`.
"""

from __future__ import annotations

import html as _html
import json
import re
from datetime import date
from urllib.parse import urlsplit

from ..comum import Linha, SemConsulta, mandato

EMPRESAS = ("wd5",)
TEMPO = 90_000
_CARGO_BUSCA = {"camara": "VEREAD", "prefeitura": "PREFEIT"}
_RE_SNAPSHOT = re.compile(r'wire:snapshot="([^"]+)"')
_RE_PROVENTOS = re.compile(r"Total de proventos\s*R\$\s*([\d.]+,\d{2})")
_RE_LIQUIDO = re.compile(r"Sal[áa]rio l[íi]quido\s*R\$\s*([\d.]+,\d{2})")


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    s = str(v).replace("R$", "").strip()
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def _dados_lista(pagina) -> dict:
    """O `data` do componente da lista (ano, competências, filtros) no snapshot do Livewire."""
    for m in _RE_SNAPSHOT.finditer(pagina.content()):
        try:
            d = json.loads(_html.unescape(m.group(1)))
        except ValueError:
            continue
        data = d.get("data")
        if isinstance(data, dict) and "competencias" in data:
            return data
    return {}


def _esperar_filtro(pagina, termo: str, tentativas: int = 60) -> bool:
    """Espera o `searchCargo` do componente ficar com o termo (o debounce/live do Livewire pode demorar)."""
    for _ in range(tentativas):
        if str(_dados_lista(pagina).get("searchCargo") or "").strip().upper() == termo.upper():
            return True
        pagina.wait_for_timeout(200)
    return False


def _estado(pagina) -> tuple[int | None, list[tuple[int, int]]]:
    """(ano selecionado, competências com folha) do snapshot do componente da lista."""
    data = _dados_lista(pagina)
    if not data:
        return None, []
    ano = data.get("ano")
    comps = []
    for x in (data.get("competencias") or [[]])[0]:
        try:  # o Livewire serializa cada item como [{"ano", "mes"}, {"s": "arr"}]
            comp = x[0] if isinstance(x, list) else x
            comps.append((int(comp["ano"]), int(comp["mes"])))
        except (KeyError, TypeError, ValueError, IndexError):
            continue
    try:
        return int(ano), comps
    except (TypeError, ValueError):
        return None, comps


def _ir_para_ano(pagina, ano: int) -> bool:
    for _ in range(8):
        atual, _ = _estado(pagina)
        if atual == ano:
            return True
        delta = -1 if (atual or 0) > ano else 1
        sel = f'button[wire\\:click="navegarAno({delta})"]'
        if not pagina.query_selector(sel):
            return False
        pagina.eval_on_selector(sel, "el => el.click()")
        pagina.wait_for_timeout(700)
    return _estado(pagina)[0] == ano


def _tem_mes(pagina, ano: int, mes: int) -> bool:
    return bool(pagina.evaluate(
        "([ano,mes]) => { const k = '-' + String(mes).padStart(2,'0') + '/' + ano;"
        " return Array.from(document.querySelectorAll('tr'))"
        ".some(e => ((e.getAttribute('wire:key')||'').endsWith(k))); }", [ano, mes]))


def _ler_pagina(pagina) -> list[dict]:
    return pagina.eval_on_selector_all("tr", """els => els
        .filter(e => (e.getAttribute('wire:key')||'').startsWith('servidor-'))
        .map(e => {
            const tds = e.querySelectorAll('td');
            const linha = t => (t ? (t.innerText||'').split('\\n')[0].trim() : '');
            return {
                id: ((e.getAttribute('onclick')||'').match(/servidores\\/(\\d+)/)||[])[1],
                nome: linha(tds[0] && tds[0].querySelector('a')),
                cargo: linha(tds[1]),
                vinculo: linha(tds[2]),
                situacao: linha(tds[3]),
                liquido: (tds[4] && (tds[4].innerText||'').split('\\n')[0].trim()) || '',
            };
        })""")


def _ler_mes(pagina) -> list[dict]:
    regs, vistos = [], set()
    for _ in range(60):
        novos = [r for r in _ler_pagina(pagina) if r["id"] and r["id"] not in vistos]
        for r in novos:
            vistos.add(r["id"])
        regs += novos
        botao = pagina.query_selector('button[wire\\:click^="nextPage"]')
        if not botao:
            break
        if pagina.evaluate("el => !!el.disabled || el.getAttribute('disabled') !== null || "
                           "el.classList.contains('disabled')", botao):
            break
        botao.evaluate("el => el.click()")
        pagina.wait_for_timeout(900)
        if not novos:
            break
    return regs


def _abrir_detalhe(pagina, ano: int, mes: int) -> tuple[float | None, float | None]:
    """Clica o "Detalhar" da competência e devolve (bruto, líquido) do modal."""
    rotulo = f"Competência {mes:02d}/{ano}"
    alvo = pagina.locator("button", has_text=rotulo)
    if alvo.count() == 0:
        return None, None
    alvo.first.click()
    try:
        pagina.wait_for_function("() => document.body.innerText.includes('Total de proventos')", timeout=20_000)
    except Exception:  # noqa: BLE001 (o modal não abriu: a competência não estava na página)
        return None, None
    texto = pagina.inner_text("body")
    m_b, m_l = _RE_PROVENTOS.search(texto), _RE_LIQUIDO.search(texto)
    bruto = _num(m_b.group(1)) if m_b else None
    liquido = _num(m_l.group(1)) if m_l else None
    pagina.keyboard.press("Escape")
    pagina.wait_for_timeout(400)
    return bruto, liquido


def coletar(orgao: dict, meses: int) -> tuple[list[Linha], dict]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as erro:
        raise RuntimeError("o WD5 exige o grupo opcional `atende` (playwright)") from erro

    link = (orgao.get("link") or "").strip()
    if "/transparencia/servidores" not in link:
        raise SemConsulta(f"o link não é a lista de servidores do WD5: {link}")
    p = urlsplit(link)
    base = f"{p.scheme}://{p.netloc}"
    busca = _CARGO_BUSCA.get(orgao["orgao"], "PREFEIT")
    do_orgao = {"vereador"} if orgao["orgao"] == "camara" else {"prefeito", "vice-prefeito"}
    hoje = date.today().isoformat()

    with sync_playwright() as pw:
        navegador = pw.chromium.launch(headless=True)
        contexto = navegador.new_context(locale="pt-BR")
        try:
            pagina = contexto.new_page()
            pagina.goto(link, wait_until="networkidle", timeout=TEMPO)
            pagina.wait_for_timeout(800)
            _, competencias = _estado(pagina)
            if not competencias:
                raise SemConsulta(f"{link} não é a lista de servidores do WD5 (sem competências no Livewire)")
            alvo = competencias[:meses]

            campo = pagina.query_selector("#busca-cargo")
            if campo:
                campo.fill(busca)
                _esperar_filtro(pagina, busca)

            por_pessoa: dict[str, dict] = {}
            for ano, mes in alvo:
                if not _ir_para_ano(pagina, ano):
                    continue
                sel = f'button[wire\\:click="selecionarMes(\'{mes}\')"]'
                if not pagina.query_selector(sel):
                    continue
                pagina.eval_on_selector(sel, "el => el.click()")
                for _ in range(30):
                    if _tem_mes(pagina, ano, mes):
                        break
                    pagina.wait_for_timeout(300)
                pagina.wait_for_timeout(500)
                if str(_dados_lista(pagina).get("searchCargo") or "").strip().upper() != busca.upper():  # o mês pode limpar o filtro
                    campo = pagina.query_selector("#busca-cargo")
                    if campo:
                        campo.fill(busca)
                        _esperar_filtro(pagina, busca)
                for r in _ler_mes(pagina):
                    m = mandato(r["cargo"])
                    if m not in do_orgao:
                        continue
                    pessoa = por_pessoa.setdefault(r["id"], {"nome": r["nome"], "cargo": r["cargo"],
                                                             "mandato": m, "meses": {}})
                    pessoa["meses"][(ano, mes)] = _num(r["liquido"])

            out: list[Linha] = []
            for pid, pessoa in por_pessoa.items():
                pagina.goto(f"{base}/transparencia/servidores/{pid}", wait_until="networkidle", timeout=TEMPO)
                pagina.wait_for_timeout(500)
                for (ano, mes), liquido_lista in sorted(pessoa["meses"].items(), reverse=True):
                    bruto, liquido = _abrir_detalhe(pagina, ano, mes)
                    out.append(Linha(
                        ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                        municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="wd5",
                        mandato=pessoa["mandato"], nome=pessoa["nome"], cargo=pessoa["cargo"],
                        competencia=f"{ano}-{mes:02d}", bruto=bruto,
                        liquido=liquido if liquido is not None else liquido_lista,
                        situacao="", fonte=link, coletado_em=hoje))
        finally:
            contexto.close()
            navegador.close()

    if not out:
        ultimo = f"{alvo[0][0]}-{alvo[0][1]:02d}" if alvo else ""
        return [], {"consulta": "livewire", "ultimo_mes": ultimo, "meses_publicados": 0, "cargos": ""}
    ultimo = max(x.competencia for x in out)
    resumo = {"consulta": "livewire", "ultimo_mes": ultimo,
              "meses_publicados": len({x.competencia for x in out}),
              "cargos": "; ".join(sorted({x.cargo for x in out}))}
    return out, resumo
