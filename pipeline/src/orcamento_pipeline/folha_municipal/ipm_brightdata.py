"""Consulta a folha na interface pública da IPM pelo navegador da Bright Data."""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
import webbrowser
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from urllib.parse import urlsplit

from . import comum, ipm_exportacao
from .ipm_folha_aberta import CAMPOS, Verificacao, entidade_do_orgao
from .robos.ipm import meses_mais_recentes, url_do_relatorio


def arquivo_tentativas():
    return comum.PASTA_DADOS / "ipm-servidores-mensal" / "brightdata.csv"


def fonte_mensal(orgao):
    origem = urlsplit(orgao["link"])
    host = origem.hostname or ""
    so_atende = os.environ.get("IPM_SO_ATENDE", "").strip().lower() in ("1", "sim", "true")
    portal = host.endswith(".atende.net") or (not so_atende and host.endswith(".gov.br"))
    if not portal or origem.username or origem.password:
        raise comum.SemConsulta("órgão sem link de relatório da IPM no domínio público cadastrado")
    itens = {"relacao-funcionario-x-salario", "relacao-funcionario-x-salario-liquido",
             "relacao-funcionario-x-pagamentos", "salario-bruto"}
    item = origem.path.rstrip("/").split("/")[-1]
    return url_do_relatorio("https://" + origem.netloc, item if item in itens else "relacao-funcionario-x-salario")


def normalizar_pagina(itens, orgao, competencia, fonte, hoje):
    linhas = []
    for item in itens:
        v = item.get("valor") if isinstance(item, dict) else None
        if not isinstance(v, dict) or not {"provento", "bruto", "liquido", "valorLiquido"}.intersection(v):
            raise ValueError("a grade não contém os campos da folha mensal")
        mes = v.get("PeriodoFolha.odoMesAno") or v.get("odomesano")
        if mes and str(mes).strip() not in (competencia, competencia.replace("-", ""),
                                            competencia[5:] + "/" + competencia[:4]):
            raise ValueError("a competência devolvida difere do mês selecionado")
        cargo = v.get("cardescricao") or v.get("cargo") or v.get("descricao")
        if not isinstance(cargo, str) or not cargo.strip():
            raise ValueError("cargo ausente na grade mensal")
        linha = ipm_exportacao.linha_mensal(orgao, competencia, fonte, hoje, v.get("uninomerazao") or v.get("nome"),
                                            cargo, v.get("provento") if v.get("provento") is not None else v.get("bruto"),
                                            v.get("liquido") if v.get("liquido") is not None else v.get("valorLiquido"))
        if linha is not None:
            linha["situacao"] = str(v.get("PeriodoFolha.odoSituacao") or "")
            linhas.append(linha)
    return linhas


def com_verificacao(page):
    for frame in page.frames:
        if urlsplit(frame.url).hostname == "challenges.cloudflare.com":
            caixa = frame.frame_element().bounding_box()
            if caixa and caixa["width"] > 50 and caixa["height"] > 20:
                return True
    return False


def esperar(page, verificar, etapa, assistir, segundos=40):
    limite = time.monotonic() + segundos
    avisou = False
    while time.monotonic() < limite:
        resultado = verificar()
        if resultado is not None:
            return resultado
        if not avisou and com_verificacao(page):
            if assistir is None:
                raise Verificacao(f"{etapa} exige verificação humana")
            assistir(etapa)
            limite = time.monotonic() + 180
            avisou = True
        page.wait_for_timeout(300)
    if avisou:
        raise Verificacao(f"{etapa} continua pendente após a espera pela verificação manual")
    raise ValueError(f"{etapa} não retornou o resultado no prazo")


def consultar_mes(page, frame, orgao, competencia, fonte, hoje, assistir):
    origem = urlsplit(frame.url).netloc
    respostas = deque()
    requisicoes = set()

    def enviada(req):
        url = urlsplit(req.url)
        if (url.netloc == origem and req.resource_type in ("xhr", "fetch") and
                re.search(r"/(?:atende\.php|processaDados)(?:/|$)", url.path, re.I) and req.frame == frame):
            requisicoes.add(req)

    def recebido(r):
        if r.request in requisicoes:
            requisicoes.discard(r.request)
            respostas.append(r)

    def proxima_grade():
        while respostas:
            r = respostas.popleft()
            if r.status in (401, 403, 429):
                if com_verificacao(page):
                    return None
                raise ValueError(f"o portal respondeu HTTP {r.status} à consulta")
            if not r.ok:
                raise ValueError(f"erro HTTP {r.status} ao receber a grade")
            try:
                dados = r.json()
            except ValueError:
                continue
            if isinstance(dados, dict) and isinstance(dados.get("dados"), list):
                return dados
        return None

    linhas, vistos, quantidade, total = [], set(), 0, None
    page.on("request", enviada)
    page.on("response", recebido)
    try:
        frame.get_by_text("Consultar", exact=True).first.click(timeout=15000)
        while True:
            grade = esperar(page, proxima_grade, f"consulta de {competencia}", assistir)
            itens = grade["dados"]
            if not re.fullmatch(r"[0-9]+", str(grade.get("total", ""))):
                raise ValueError("a grade não informou o total de registros da competência")
            anunciado = int(grade["total"])
            if total is None:
                total = anunciado
            if total != anunciado or quantidade + len(itens) > total:
                raise ValueError("a contagem do portal mudou durante a consulta")
            chaves = {hashlib.sha256(json.dumps(item, sort_keys=True).encode()).digest() for item in itens}
            if vistos.intersection(chaves):
                raise ValueError("a paginação repetiu registros de uma página anterior")
            vistos.update(chaves)
            linhas.extend(normalizar_pagina(itens, orgao, competencia, fonte, hoje))
            quantidade += len(itens)
            if quantidade == total:
                if quantidade and not linhas:
                    raise ValueError("sem valores nominais do órgão na grade")
                return linhas
            avancar = frame.locator('[rel="next"]:visible, [title^="Próxima" i]:visible, '
                                    '[aria-label^="Próxima" i]:visible').first
            if not itens or not avancar.count() or not avancar.is_enabled():
                raise ValueError(f"grade incompleta ({quantidade} de {total} registros)")
            avancar.click(timeout=8000)
    finally:
        page.remove_listener("request", enviada)
        page.remove_listener("response", recebido)


def consultar_pagina(page, orgao, fonte, meses, ao_receber=None, assistir=None):
    resposta = page.goto(fonte, wait_until="domcontentloaded", timeout=90000)
    if resposta and resposta.status >= 400:
        raise ValueError(f"o portal respondeu HTTP {resposta.status} ao abrir o relatório")

    def formulario():
        for f in page.frames:
            u = urlsplit(f.url)
            oficial = u.netloc == urlsplit(fonte).netloc or (u.hostname or "").endswith(".atende.net")
            if (oficial and "/item/embed/" in u.path and
                    f.get_by_role("combobox", name="Entidade", exact=True).is_visible()):
                return f
        return None

    frame = esperar(page, formulario, "abertura do formulário", assistir, segundos=60)
    ent = frame.get_by_role("combobox", name="Entidade", exact=True)
    mes = frame.get_by_role("combobox", name="Mês/Ano", exact=True)
    alvo = entidade_do_orgao(ent.locator("option").all_text_contents(), orgao)
    if ent.locator("option:checked").inner_text() != alvo:
        ent.select_option(label=alvo)
    ofertas = esperar(page, lambda: meses_mais_recentes(mes.locator("option").all_text_contents(), meses) or None,
                      "listagem de competências", assistir)
    cookies = page.get_by_text("Rejeitar não necessários", exact=True).first
    if cookies.is_visible():
        cookies.click(timeout=8000)
    eleitos = []
    hoje = date.today().isoformat()
    for rotulo, competencia in ofertas:
        mes.select_option(label=rotulo, timeout=12000)
        if (ent.locator("option:checked").inner_text().strip() != alvo.strip() or
                mes.locator("option:checked").inner_text().strip() != rotulo):
            raise ValueError("o formulário não confirmou a entidade ou a competência")
        dados = consultar_mes(page, frame, orgao, competencia, fonte, hoje, assistir)
        if ao_receber:
            ao_receber(competencia, dados, fonte)
        for linha in dados:
            if linha["mandato"]:
                eleitos.append(comum.Linha(**{**linha, "ibge": int(linha["ibge"]),
                                             "bruto": float(linha["bruto"]) if linha["bruto"] is not None else None,
                                             "liquido": float(linha["liquido"]) if linha["liquido"] is not None else None}))
    return eleitos, {"consulta": fonte, "ultimo_mes": ofertas[0][1], "meses_publicados": len(ofertas),
                     "cargos": "; ".join(sorted({r.cargo for r in eleitos}))}


def falha_navegador(exc):
    # Somente códigos conhecidos e nomes de etapas. Mensagens brutas podem conter a URL autenticada.
    mensagem = str(exc)
    etapa = "abertura do relatório" if "Page.goto:" in mensagem else "consulta no navegador"
    codigo = re.search(r"\b(?:net::ERR_[A-Z0-9_]+|HTTP [45][0-9]{2})\b", mensagem)
    detalhe = codigo.group() if codigo else type(exc).__name__
    return RuntimeError(f"falha na {etapa} ({detalhe})")


def consultar(orgao, meses, *, ao_receber=None):
    from playwright.sync_api import Error, sync_playwright

    fonte = fonte_mensal(orgao)
    wss = os.environ.get("BRIGHTDATA_BROWSER_WSS", "").strip()
    if not wss.startswith("wss://"):
        raise ValueError("configure BRIGHTDATA_BROWSER_WSS para usar o navegador da Bright Data")
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.connect_over_cdp(wss, timeout=35000)
        except Error:
            raise RuntimeError("falha ao conectar ao navegador da Bright Data") from None
        try:
            ctx = browser.contexts[0]
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            sessao = ctx.new_cdp_session(page)
            sessao.send("Captcha.setAutoSolve", {"autoSolve": False})

            def abrir_janela(etapa):
                quadro = sessao.send("Page.getFrameTree")["frameTree"]["frame"]["id"]
                url = sessao.send("Page.inspect", {"frameId": quadro})["url"]
                if urlsplit(url).scheme != "https" or not webbrowser.open(url):
                    raise Verificacao("não foi possível abrir a janela da sessão para verificação manual")
                print(f"{orgao['municipio']} — {etapa}. Faça a verificação na janela aberta. Aguardando 3 minutos.",
                      flush=True)

            assistir = abrir_janela if os.environ.get("IPM_VERIFICACAO_MANUAL") == "1" else None
            return consultar_pagina(page, orgao, fonte, meses, ao_receber, assistir)
        except Error as exc:
            raise falha_navegador(exc) from None
        finally:
            try:
                browser.close()
            except Error:
                pass


def coletar_lote(orgaos, meses, paralelo, coletor):
    if min(meses, paralelo) < 1:
        raise ValueError("--meses e --paralelo precisam ser positivos")
    if os.environ.get("IPM_VERIFICACAO_MANUAL") == "1" and paralelo != 1:
        raise ValueError("use --paralelo 1 para acompanhar a verificação manual")
    arquivo = arquivo_tentativas()
    est = {(r["ibge"], r["orgao"]): r for r in comum.ler_csv(arquivo)}
    gravacao = threading.Lock()

    def um(o):
        e = {**{k: o[k] for k in ("ibge", "uf", "municipio", "orgao")}, "fonte": "", "competencias": "",
             "eleitos": 0, "demais": 0, "consultado_em": date.today().isoformat(), "detalhe": ""}
        periodos = []

        def gravar(mes, dados, fonte):
            with gravacao:
                eleitos, demais = ipm_exportacao.incorporar(dados, o, mes, fonte, e["consultado_em"])
            periodos.append(mes)
            e["eleitos"] += eleitos
            e["demais"] += demais

        try:
            e["fonte"] = fonte_mensal(o)
            coletor(o, meses, ao_receber=gravar)
            e["situacao"] = "coletado" if e["eleitos"] or e["demais"] else "sem-dados"
        except Exception as exc:
            if periodos:
                e["situacao"] = "parcial"
            elif isinstance(exc, Verificacao):
                e["situacao"] = "verificacao-humana"
            elif isinstance(exc, comum.SemConsulta):
                e["situacao"] = "sem-consulta"
            else:
                e["situacao"] = "erro"
            e["detalhe"] = type(exc).__name__
            if isinstance(exc, (ValueError, RuntimeError, Verificacao, comum.SemConsulta)) and str(exc):
                e["detalhe"] = comum.sem_credencial(str(exc)).splitlines()[0][:180]
        e["competencias"] = " ".join(periodos)
        with gravacao:
            est[o["ibge"], o["orgao"]] = e
            comum.gravar_csv(arquivo, [est[k] for k in sorted(est)], CAMPOS)
        print(e["uf"], e["municipio"], e["orgao"], e["situacao"], e["eleitos"], e["demais"], e["detalhe"], flush=True)

    grupos = defaultdict(list)
    for o in orgaos:
        grupos[urlsplit(o["link"]).hostname].append(o)

    def grupo(orgaos_do_portal):
        for o in orgaos_do_portal:
            um(o)

    with ThreadPoolExecutor(paralelo) as ex:
        list(ex.map(grupo, grupos.values()))
