"""Coleta o CSV que o órgão oferece no botão público “Dados Abertos” da folha mensal."""

from __future__ import annotations

import base64
import json
import re
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

from . import comum, ipm_exportacao
from .ipm_salario_base import nomes_municipio, tipo_entidade
from .robos.ipm import meses_mais_recentes, url_do_relatorio


CAMPOS = ["uf", "ibge", "municipio", "orgao", "fonte", "situacao", "competencias", "eleitos", "demais",
          "detalhe", "consultado_em"]


def componentes(fonte):
    with urlopen(Request(fonte, headers={"Accept": "text/html"}), timeout=25) as r:
        pagina = r.read()
    # Os atributos dos componentes públicos da página contêm o item e as opções do menu.
    return [json.loads(base64.b64decode(blob)) for blob in
            re.findall(rb'\bdados="([A-Za-z0-9+/=]+)"', pagina[pagina.find(b"<body>"):])]


def item_mensal(item):
    nome = comum.so_letras(item.get("nome") or "")
    descricao = comum.so_letras(item.get("descricao") or "")
    if re.search(r"PADRAO|PLANO DE CARGOS|SALARIO BASE|SALARIO DO CARGO|TABELA|MATRICULA X CARGO", nome):
        return False
    return bool(re.search(r"FUNCIONARIO|SERVIDOR|NOMINAL|SALARIO BRUTO|SALARIO LIQUIDO", nome + " " + descricao)
                and re.search(r"SALARIO|REMUNERA|PAGAMENTOS|PROVENTOS", nome))


def oferece_csv(fonte):
    for d in componentes(fonte):
        if isinstance(d, dict) and "item" in d and "dados_abertos" in d:
            return str(d["dados_abertos"]) == "1"
    return False


def fonte_aberta(link):
    origem = url_do_relatorio(link)
    mensal = re.compile(r"relacao-(?:funcionario|servidor)-x-(?:salario(?:-liquido)?|pagamentos)$")
    primeira = origem if mensal.search(urlsplit(origem).path) else url_do_relatorio(link, "relacao-funcionario-x-salario")
    try:
        if oferece_csv(primeira):
            return primeira
    except HTTPError as e:
        if e.code != 404:
            raise

    def itens(obj):
        if isinstance(obj, list):
            for v in obj:
                yield from itens(v)
        if isinstance(obj, dict):
            if isinstance(obj.get("url"), str):
                if item_mensal(obj) or mensal.search(urlsplit(obj["url"]).path):
                    yield obj["url"]
            else:
                for v in obj.values():
                    yield from itens(v)

    grupo = urljoin(origem, "/transparencia/grupo/pessoal")
    for url in dict.fromkeys(itens(componentes(grupo))):
        url = urljoin(grupo, url).split("#")[0]
        if url == primeira or urlsplit(url).netloc != urlsplit(grupo).netloc or "/transparencia/item/" not in urlsplit(url).path:
            continue
        try:
            if oferece_csv(url):
                return url
        except HTTPError as e:
            if e.code != 404:
                raise
    return None


def entidade_do_orgao(opcoes, o):
    nomes = nomes_municipio(o)
    cand = []
    for texto in opcoes:
        entidade = comum.so_letras(texto)
        if not any(re.search(r"\b" + re.escape(n) + r"\b", entidade) for n in nomes):
            continue
        if tipo_entidade(texto) == o["orgao"]:
            cand.append(texto)
    if len(cand) != 1:
        raise ValueError("o seletor de entidades não identifica um único órgão do município")
    return cand[0]


class Verificacao(Exception):
    pass


def checar_pagina(page):
    if any(urlsplit(f.url).hostname == "challenges.cloudflare.com" for f in page.frames):
        raise Verificacao("o portal solicita verificação humana para o download")


def baixar(o, meses, gravacao):
    from playwright.sync_api import sync_playwright

    fonte = url_do_relatorio(o["link"])
    e = {**{k: o[k] for k in ("uf", "ibge", "municipio", "orgao")}, "fonte": fonte, "competencias": "",
         "eleitos": 0, "demais": 0, "detalhe": "", "consultado_em": date.today().isoformat()}
    periodos = []
    try:
        fonte = fonte_aberta(o["link"])
        if not fonte:
            return {**e, "situacao": "sem-exportacao", "detalhe": "item sem botão público Dados Abertos"}
        e["fonte"] = fonte
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = browser.new_page()
            page.goto(fonte, wait_until="domcontentloaded", timeout=45000)
            frame = page.frame_locator('iframe[src*="/item/embed/"]').first
            seletor = frame.get_by_role("combobox", name="Entidade", exact=True)
            seletor.wait_for(timeout=30000)
            seletor.select_option(label=entidade_do_orgao(seletor.locator("option").all_text_contents(), o))
            mes = frame.get_by_role("combobox", name="Mês/Ano", exact=True)
            mes.wait_for(timeout=10000)
            ofertas = meses_mais_recentes(mes.locator("option").all_text_contents(), meses)
            if not ofertas:
                raise ValueError("sem competências publicadas no seletor")
            cookies = page.get_by_text("Rejeitar não necessários", exact=True)
            if cookies.first.is_visible():
                cookies.first.click()
            downloads = []
            def recebido(arquivo):
                downloads.append(arquivo)

            page.on("download", recebido)
            page.context.on("page", lambda aba: aba.on("download", recebido))
            for rotulo, competencia in ofertas:
                checar_pagina(page)
                mes.select_option(label=rotulo)
                page.get_by_title("Download de Dados Abertos").click(timeout=8000)
                confirmar = frame.get_by_text("Confirmar", exact=True).first
                confirmar.wait_for(timeout=15000)
                checar_pagina(page)
                confirmar.click()
                limite = time.monotonic() + 35
                while not downloads and time.monotonic() < limite:
                    checar_pagina(page)
                    page.wait_for_timeout(300)
                if not downloads:
                    raise ValueError("o portal não entregou o arquivo após confirmar o download")
                arquivo = downloads.pop(0)
                try:
                    if arquivo.failure():
                        raise OSError("download do CSV interrompido")
                    with gravacao:
                        n, outros = ipm_exportacao.importar(arquivo.path(), o["ibge"], o["orgao"], competencia, fonte)
                finally:
                    arquivo.delete()
                e["eleitos"] += n
                e["demais"] += outros
                periodos.append(competencia)
                fechar = frame.get_by_text("Fechar", exact=True).first
                if confirmar.is_visible() and fechar.is_visible():
                    fechar.click()
        e["situacao"] = "coletado"
    except Exception as exc:
        e.update(situacao="verificacao-humana" if isinstance(exc, Verificacao) else "erro",
                 detalhe=comum.sem_credencial(str(exc)).splitlines()[0][:180] or type(exc).__name__)
    e["competencias"] = " ".join(periodos)
    return e


def coletar(ufs, meses, paralelo, so_falhas=False):
    if meses < 1 or paralelo < 1:
        raise ValueError("--meses e --paralelo precisam ser positivos")
    # Requisições do mesmo portal são sequenciais, inclusive quando oferece os dois poderes.
    arquivo = comum.PASTA_DADOS / "ipm-servidores-mensal" / "coleta.csv"
    gravacao = threading.Lock()

    def grupo(orgaos):
        return [baixar(o, meses, gravacao) for o in orgaos]

    with comum.trava_gravacao(comum.PASTA_DADOS, ".ipm.lock"), ThreadPoolExecutor(paralelo) as ex:
        est = {(r["ibge"], r["orgao"]): r for r in comum.ler_csv(arquivo)}
        grupos = defaultdict(list)
        for o in comum.ler_csv(comum.ORGAOS):
            if o["uf"] not in ufs or o["empresa"] != "ipm" or not o["link"]:
                continue
            anterior = est.get((o["ibge"], o["orgao"]))
            host = urlsplit(o["link"]).hostname
            if so_falhas and anterior and anterior["situacao"] in ("coletado", "verificacao-humana") and urlsplit(anterior["fonte"]).hostname == host:
                continue
            grupos[host].append(o)
        for f in as_completed([ex.submit(grupo, orgaos) for orgaos in grupos.values()]):
            for e in f.result():
                est[e["ibge"], e["orgao"]] = e
                print(e["uf"], e["municipio"], e["orgao"], e["situacao"], e["eleitos"], e["demais"], flush=True)
            comum.gravar_csv(arquivo, [est[k] for k in sorted(est)], CAMPOS)
    return arquivo
