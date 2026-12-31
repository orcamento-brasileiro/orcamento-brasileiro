"""Robô da folha da Prefeitura de Santos (SP): painel QlikView (AccessPoint) com exportação para Excel.

A folha nominal está em `folha.santos.sp.gov.br/QvAJAXZfc/opendoc.htm?document=TRANSPARENCIA - SERVIDORES.qvw
&anonymous=true&sheet=FOLHA`, um painel QlikView anônimo. A página desenha uma tabela ("Folha de Pagamento") com as
colunas Cargo, Nome do Servidor, Salário Bruto, Total Mês, Salário Base e Total Líquido, e tem dois seletores de uma
linha (MultiBox) à esquerda: o ano (2015 em diante) e o mês (13° Salário, Janeiro...Dezembro). O mês mais recente
publicado já vem selecionado.

Não há arquivo nem API pública: a exportação é feita pelo próprio cliente AJAX do QlikView. Ao clicar no ícone
"Enviar para Excel" da tabela, o cliente manda uma mensagem XML (`<set name="Document.19.XL"/>`) para
`QvAJAXZfc/QvsViewClient.aspx` e recebe o XLSX do recorte selecionado (sem CPF). Por isso o robô abre a página no
Chromium local (Playwright, grupo opcional `atende`), escolhe ano e mês pelos seletores e captura o download de cada
mês. O texto do painel de Santos só carrega com o navegador de verdade (sem Bright Data, que bloqueia `.gov.br`).

De cada XLSX lê só as colunas cargo, nome, Salário Bruto e Total Líquido; a linha "Total" de cada cargo é ignorada.
O prefeito e o vice são achados cruzando o nome com os eleitos de 2024 do TSE (`comum.eleitos_2024`, por
`comum.so_letras`) e o cargo do mandato é o do TSE (`comum.mandato`). Quando a mesma pessoa aparece em mais de uma
linha no mês (a vice de 2025-2026 também é secretária municipal), fica a linha cujo cargo é o do mandato (VICE-PREFEITO,
com o subsídio do mandato); só se ela não existir usa-se a outra. Os vereadores são a Câmara e não estão nesta folha.
"""

from __future__ import annotations

import io
import re
from datetime import date

from ..comum import Linha, SemConsulta, eleitos_2024, mandato, sem_acento, so_letras

EMPRESAS = ("santos",)
CONSULTA = ("https://folha.santos.sp.gov.br/QvAJAXZfc/opendoc.htm?document=TRANSPARENCIA%20-%20SERVIDORES.qvw"
            "&anonymous=true&sheet=FOLHA")
OBJ_ANO, OBJ_MES, OBJ_TABELA = "33", "32", "19"
MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro"]   # como o seletor do painel escreve
UA_ELETOS = ("PREFEITO", "VICE-PREFEITO")

# Colunas do XLSX exportado (como aparecem com acento), normalizadas por sem_acento para achar o índice.
_COLUNAS = {"cargo": "CARGO", "nome": "NOME DO SERVIDOR", "bruto": "SALARIO BRUTO", "liquido": "TOTAL LIQUIDO"}


def _chave(s) -> str:
    return re.sub(r"[^A-Z0-9]+", " ", sem_acento(s or "")).strip()


def _num(v) -> float | None:
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    s = str(v if v is not None else "").replace("R$", "").replace("\xa0", "").strip()
    s = s.replace(".", "").replace(",", ".")
    if not s:
        return None
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def _indices(cab: list) -> dict[str, int]:
    chaves = {_chave(c): i for i, c in enumerate(cab)}
    try:
        return {k: chaves[_chave(v)] for k, v in _COLUNAS.items()}
    except KeyError as e:
        raise SemConsulta(f"o XLSX do QlikView mudou de colunas: {list(cab)[:10]}") from e


def eleitos_da_planilha(conteudo: bytes, cargos: dict[str, str]) -> list[dict]:
    """As linhas do XLSX exportado cujo nome é de um eleito (chave: so_letras do nome do TSE).

    `cargos` liga o nome normalizado do eleito ao cargo do TSE ("PREFEITO", "VICE-PREFEITO"). Lê só as colunas cargo,
    nome e valores; a planilha não tem CPF. Quando o nome aparece em mais de uma linha (a mesma pessoa em outro cargo),
    vale a linha cujo cargo é o do mandato; empatando, a que tem valor. A linha "Total" de cada cargo fica de fora.
    """
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True)
    ws = wb.worksheets[0]
    leitor = ws.iter_rows(values_only=True)
    ix = _indices(list(next(leitor, [])))
    n = max(ix.values())
    achados: dict[str, tuple[tuple, dict]] = {}
    for r in leitor:
        if len(r) <= n:
            continue
        nome = str(r[ix["nome"]] or "").strip()
        cargo = str(r[ix["cargo"]] or "").strip()
        if not nome or _chave(nome) == "TOTAL":
            continue
        k = so_letras(nome)
        cargo_tse = cargos.get(k)
        if cargo_tse is None:
            continue
        bruto, liquido = _num(r[ix["bruto"]]), _num(r[ix["liquido"]])
        peso = (mandato(cargo) == mandato(cargo_tse), bool(bruto), bool(liquido))
        if k not in achados or peso > achados[k][0]:
            achados[k] = (peso, {"nome": nome, "cargo_tse": cargo_tse, "bruto": bruto, "liquido": liquido})
    wb.close()
    return [x for _, x in achados.values()]


def _ultimos_meses(ano: int, mes: int, meses: int) -> list[tuple[int, str]]:
    """[(ano, MÊS)] do mês (ano, mes) para trás, `meses` meses de calendário."""
    out = []
    for _ in range(max(1, meses)):
        out.append((ano, MESES[mes - 1]))
        mes -= 1
        if mes == 0:
            ano, mes = ano - 1, 12
    return out


def _numero_mes(nome: str) -> int | None:
    alvo = sem_acento(nome).strip()
    for i, m in enumerate(MESES, 1):
        if sem_acento(m) == alvo:
            return i
    return None


def _esperar_folha(pg) -> None:
    pg.wait_for_selector(f'[id="{OBJ_TABELA}"] [title="Enviar para Excel"]', timeout=90000)
    pg.wait_for_function("() => { const a = document.getElementById('33'), m = document.getElementById('32');"
                         " return a && a.innerText.trim() && m && m.innerText.trim(); }", timeout=30000)
    pg.wait_for_timeout(3000)   # o cliente AJAX liga os cliques depois de desenhar os objetos


def _selecao_atual(pg) -> tuple[int, str]:
    """(ano, MÊS) como o painel mostra agora (o mês mais recente publicado já vem selecionado)."""
    ano = int(re.sub(r"\D", "", pg.locator(f'[id="{OBJ_ANO}"]').inner_text()) or 0)
    mes = pg.locator(f'[id="{OBJ_MES}"]').inner_text().strip()
    n = _numero_mes(mes)
    if not ano or n is None:
        raise SemConsulta("não consegui ler o ano e o mês selecionados no painel do QlikView")
    return ano, MESES[n - 1]


def _escolher(pg, obj: str, valor: str) -> bool:
    """Abre a lista do seletor e clica no valor. False se o valor não está na lista (mais antigo que o publicado)."""
    from playwright.sync_api import Error as PlaywrightError

    for tentativa in range(3):
        pg.keyboard.press("Escape")
        pg.locator(f'[id="{obj}"] .cell-ODDC-icon').first.click()
        try:
            pg.wait_for_selector("#DS", state="visible", timeout=10000)
            break
        except PlaywrightError:
            if tentativa == 2:
                raise SemConsulta(f"o seletor {obj} do QlikView de Santos não abriu a lista de {valor}") from None
            pg.wait_for_timeout(1000)
    alvo = pg.locator("#DS").get_by_title(valor, exact=True)
    if alvo.count() == 0:
        pg.keyboard.press("Escape")
        return False
    alvo.first.click()
    pg.wait_for_timeout(800)
    return True


def _esperar_mes(pg, mes: str, ano: int) -> None:
    pg.wait_for_function(
        "(arg) => { const o = document.getElementById('19');"
        " const e = (o && o.querySelector('.QvCaption')) || o;"
        " return e && e.innerText.includes(arg[0]) && e.innerText.includes(arg[1]); }",
        arg=[mes, str(ano)], timeout=90000)
    pg.wait_for_timeout(2000)   # a tabela ainda redesenha depois do título


def _baixar_xlsx(pg) -> bytes:
    from pathlib import Path
    from playwright.sync_api import Error as PlaywrightError

    erro = None
    for _ in range(3):
        try:
            with pg.expect_download(timeout=45000) as info:
                pg.locator(f'[id="{OBJ_TABELA}"]').get_by_title("Enviar para Excel", exact=True).click()
            caminho = info.value.path()
            if caminho:
                return Path(caminho).read_bytes()
        except PlaywrightError as e:
            erro = e
            pg.wait_for_timeout(2000)
    raise SemConsulta(f"o QlikView de Santos não entregou o XLSX do mês: {erro}")


def _linha(orgao: dict, comp: str, x: dict, hoje: str) -> Linha:
    return Linha(ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                 municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="santos",
                 mandato=mandato(x["cargo_tse"]), nome=x["nome"], cargo=x["cargo_tse"], competencia=comp,
                 bruto=x["bruto"], liquido=x["liquido"], situacao="ATIVO", fonte=CONSULTA,
                 coletado_em=hoje)


def coletar(orgao: dict, meses: int, hoje: date | None = None) -> tuple[list[Linha], dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("a folha da Prefeitura de Santos não tem a Câmara (os vereadores estão no robô portaltp)")
    cargos = {so_letras(nome): cargo for cargo, nome in eleitos_2024(orgao["uf"], orgao["municipio"])
              if cargo in UA_ELETOS}
    if not cargos:
        raise SemConsulta("sem a lista de eleitos de 2024 do TSE para Santos")
    from playwright.sync_api import sync_playwright   # só depois das checagens, que não precisam do navegador

    hoje = (hoje or date.today()).isoformat()
    linhas: list[Linha] = []
    competencias: list[str] = []
    with sync_playwright() as pw:
        navegador = pw.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled",
                                                            "--no-sandbox"])
        pg = navegador.new_page(locale="pt-BR")
        try:
            pg.goto(CONSULTA, wait_until="domcontentloaded", timeout=90000)
            _esperar_folha(pg)
            ano_atual, mes_atual = _selecao_atual(pg)
            for ano, mes in _ultimos_meses(ano_atual, _numero_mes(mes_atual), meses):
                if ano != ano_atual:
                    if not _escolher(pg, OBJ_ANO, str(ano)):
                        break   # o painel não guarda anos antes deste
                    ano_atual = ano
                if mes != mes_atual:
                    if not _escolher(pg, OBJ_MES, mes):
                        continue
                    mes_atual = mes
                _esperar_mes(pg, mes, ano)
                comp = f"{ano}-{MESES.index(mes) + 1:02d}"
                for x in eleitos_da_planilha(_baixar_xlsx(pg), cargos):
                    linhas.append(_linha(orgao, comp, x, hoje))
                competencias.append(comp)
        finally:
            navegador.close()

    if not competencias:
        raise SemConsulta("o QlikView de Santos não deixou selecionar nenhum mês da folha")
    if not linhas:
        raise SemConsulta("o prefeito e o vice de Santos não aparecem na folha dos meses lidos")
    return linhas, {"consulta": CONSULTA, "ultimo_mes": max(competencias), "meses_publicados": len(competencias),
                    "cargos": "; ".join(sorted({x.cargo for x in linhas}))}
