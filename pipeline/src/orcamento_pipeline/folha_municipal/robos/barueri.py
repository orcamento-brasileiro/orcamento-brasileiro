"""Robô do Barueri/SP (Portal da Transparência, "Remuneração de Agentes Públicos").

O portal só mostra a folha depois de uma **identificação do requerente** (CPF, nome, e-mail e telefone) e de um
**código de 6 dígitos** enviado por e-mail. O usuário autorizou usar a identidade dele (é o CPF dele); os dados vêm
de `~/.config/orcamento-br/identidade.env` (REQUERENTE_*), só entram no POST e nunca são gravados/logados.

O código é lido pela **Integration API do Homerow** (caixa `orcamento@agents.inout.email`), de qualquer máquina:
`GET {HOMEROW_API_BASE}/v1/agents/me/messages` com `HOMEROW_AGENT_KEY` (sem IMAP). Antes de clicar, guardamos os ids
já existentes e pegamos só a mensagem **nova** (o código é amarrado à sessão da identificação).

Depois vem `Demonstrativos.aspx` com Ano/Mês e uma grade paginada (Ref., Matr., Nome, CPF, Provimento, Cargo/Função,
Situação, Folha, Dt. Pagto, Proventos, Descontos, Líquido). A grade lista **todos** os servidores; salvamos todos
(sem a coluna CPF) em `data/folha-municipal/barueri-todos.csv` para uso posterior, e devolvemos os **eleitos**
(prefeito/vice/vereador) como `Linha`. A coluna "Folha" distingue a mensal ("FOLHA") de adiantamentos/13º.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from datetime import date

from ..comum import Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("barueri",)
# A barreira do portal, para o índice de transparência verificada (comum.BARREIRAS): identificação do requerente (CPF, nome, e-mail, telefone) e código por e-mail.
BARREIRA = "cpf"
URL_ID = "https://www.barueri.sp.gov.br/Transparencia/Identificacao.aspx"
CAMPOS = {"cpf": "ctl00$ContentPlaceHolder1$txtCPF", "nome": "ctl00$ContentPlaceHolder1$txtNome",
          "email": "ctl00$ContentPlaceHolder1$txtEmail", "telefone": "ctl00$ContentPlaceHolder1$txtTelefone",
          "codigo": "ctl00$ContentPlaceHolder1$txtCodigo"}
MESES = ["JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]


def _env(nome: str) -> str:
    return (os.environ.get(nome) or "").strip()


def _homerow() -> tuple[str, str]:
    base, chave = _env("HOMEROW_API_BASE"), _env("HOMEROW_AGENT_KEY")
    if not base or not chave:
        raise SemConsulta("Barueri exige código por e-mail; configure HOMEROW_API_BASE e HOMEROW_AGENT_KEY")
    return base.rstrip("/"), chave


def _mensagens() -> list[dict]:
    base, chave = _homerow()
    req = urllib.request.Request(f"{base}/v1/agents/me/messages?unacked=0&limit=40",
                                 headers={"X-Api-Key": chave, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"{}").get("messages") or []


def _codigo_de(msg: dict) -> str | None:
    texto = json.dumps(msg)
    m = re.search(r"c[oó]digo\s+(\d{4,8})", texto, re.I) or re.search(r"\b(\d{6})\b", texto)
    return m.group(1) if m else None


def _codigo_novo(antes: set[str], tentativas: int = 15) -> str | None:
    for _ in range(tentativas):
        for msg in _mensagens():
            if msg.get("id") not in antes and "barueri" in json.dumps(msg).lower():
                codigo = _codigo_de(msg)
                if codigo:
                    return codigo
        time.sleep(3)
    return None


def _num(texto: str) -> float | None:
    texto = (texto or "").strip()
    if texto in ("", "-"):
        return None
    try:
        return float(texto.replace(".", "").replace(",", "."))
    except ValueError:
        return None


def _requerente() -> tuple[str, str, str, str]:
    """Nome, CPF, e-mail e telefone do requerente; só existem na memória, a caminho do POST."""
    nome, cpf, email, tel = (_env("REQUERENTE_NOME"), _env("REQUERENTE_CPF"), _env("REQUERENTE_EMAIL"),
                             _env("REQUERENTE_TELEFONE"))
    if not (nome and cpf and email and tel):
        raise SemConsulta("Barueri exige nome/CPF/e-mail/telefone do requerente (identidade.env)")
    return nome, cpf, email, tel


def _identificar(pg, requerente: tuple[str, str, str, str]) -> None:
    nome, cpf, email, tel = requerente
    pg.goto(URL_ID, wait_until="domcontentloaded", timeout=90000)
    pg.wait_for_timeout(1500)
    antes = {m.get("id") for m in _mensagens()}
    pg.fill(f"input[name='{CAMPOS['cpf']}']", cpf)
    pg.fill(f"input[name='{CAMPOS['nome']}']", nome)
    pg.fill(f"input[name='{CAMPOS['email']}']", email)
    pg.fill(f"input[name='{CAMPOS['telefone']}']", tel)
    pg.click("#ctl00_ContentPlaceHolder1_btnProsseguir")
    pg.wait_for_timeout(2500)
    codigo = _codigo_novo(antes)
    if not codigo:
        raise SemConsulta("Barueri enviou o código, mas ele não chegou à caixa do Homerow")
    pg.fill(f"input[name='{CAMPOS['codigo']}']", codigo)
    pg.click("#ctl00_ContentPlaceHolder1_btnProsseguir2")
    pg.wait_for_timeout(4000)
    if "Demonstrativos" not in pg.url:
        raise SemConsulta("Barueri recusou a identificação (código ou dados do requerente)")


def _ultimos_meses(meses: int) -> list[tuple[str, str]]:
    hoje = date.today()
    out = []
    ano, mes = hoje.year, hoje.month
    for _ in range(meses):
        out.append((str(ano), MESES[mes - 1]))
        mes -= 1
        if mes == 0:
            ano, mes = ano - 1, 12
    return out


def _pagina(pg) -> None:
    total = pg.eval_on_selector_all("#ctl00_ContentPlaceHolder1_wucPaginador1_ddlPages option", "os=>os.length")
    limite = int(_env("BARUERI_MAX_PAGINAS") or 0) or total
    for pagina in range(1, min(total, limite) + 1):
        if pagina > 1:
            try:
                pg.select_option("#ctl00_ContentPlaceHolder1_wucPaginador1_ddlPages", label=str(pagina))
            except Exception:  # noqa: BLE001 — alguns portais usam value
                pg.select_option("#ctl00_ContentPlaceHolder1_wucPaginador1_ddlPages", value=str(pagina))
            pg.wait_for_timeout(800)


def _linhas(pg, orgao: dict, competencia: str, fonte: str, hoje: str) -> tuple[list[Linha], list[dict]]:
    eleitos, todos = [], []
    total = pg.eval_on_selector_all("#ctl00_ContentPlaceHolder1_wucPaginador1_ddlPages option", "os=>os.length")
    limite = int(_env("BARUERI_MAX_PAGINAS") or 0) or total
    for pagina in range(1, min(total, limite) + 1):
        if pagina > 1:
            for seletor in ("label", "value"):
                try:
                    pg.select_option("#ctl00_ContentPlaceHolder1_wucPaginador1_ddlPages", **{seletor: str(pagina)})
                    break
                except Exception:  # noqa: BLE001
                    pass
            pg.wait_for_timeout(700)
        for celulas in pg.eval_on_selector_all(
                "table tr", "rs=>rs.map(tr=>[...tr.querySelectorAll('td')].map(td=>td.innerText.trim())).filter(c=>c.length>=10)"):
            ref, _mat, nome, _cpf, prov, cargo, sit, folha = celulas[0], celulas[1], celulas[2], celulas[3], celulas[4], celulas[5], celulas[6], celulas[7]
            proventos, descontos, liquido = (_num(celulas[9]) if len(celulas) > 9 else None,
                                             _num(celulas[10]) if len(celulas) > 10 else None,
                                             _num(celulas[11]) if len(celulas) > 11 else None)
            if "FOLHA" not in sem_acento(folha):
                continue
            todos.append({"competencia": competencia, "nome": nome, "cargo": cargo, "provimento": prov,
                          "situacao": sit, "proventos": proventos, "descontos": descontos, "liquido": liquido,
                          "ref": ref})
            m = mandato(cargo)
            if m:
                eleitos.append(Linha(ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                                     municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="barueri", mandato=m,
                                     nome=nome, cargo=cargo, competencia=competencia, bruto=proventos, liquido=liquido,
                                     situacao=sit, fonte=fonte, coletado_em=hoje))
    return eleitos, todos


def coletar(orgao: dict, meses: int) -> tuple[list[Linha], dict]:
    requerente = _requerente()   # falta identidade ou Homerow: avisa antes de abrir o navegador
    _homerow()
    from playwright.sync_api import sync_playwright

    linhas, todos, publicados = [], [], 0
    hoje = date.today().isoformat()
    with sync_playwright() as pw:
        navegador = pw.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled", "--no-sandbox"])
        pg = navegador.new_page(locale="pt-BR")
        try:
            _identificar(pg, requerente)
            for ano, mes in _ultimos_meses(max(1, meses)):
                try:
                    pg.select_option("#ctl00_ContentPlaceHolder1_ddlAno", label=ano)
                    pg.wait_for_timeout(1200)
                    pg.select_option("#ctl00_ContentPlaceHolder1_ddlMes", label=mes)
                    pg.wait_for_timeout(1500)
                except Exception as erro:  # noqa: BLE001
                    raise SemConsulta(f"Barueri: não consegui escolher {mes}/{ano}: {erro}") from erro
                competencia = f"{ano}-{MESES.index(mes) + 1:02d}"
                e, t = _linhas(pg, orgao, competencia, pg.url, hoje)
                linhas += e
                todos += t
                publicados += 1
        finally:
            navegador.close()
    if not todos and not linhas:
        raise SemConsulta("Barueri: a folha não voltou linhas (mês sem pagamento ou grade vazia)")
    _salvar_todos(orgao, todos)
    return linhas, {"consulta": URL_ID, "meses_publicados": publicados,
                    "ultimo_mes": max((t["competencia"] for t in todos), default=""), "cargos": "TODOS"}


def _salvar_todos(orgao: dict, todos: list[dict]) -> None:
    import csv
    from ..comum import PASTA_DADOS

    pasta = PASTA_DADOS / "barueri"
    pasta.mkdir(parents=True, exist_ok=True)
    arq = pasta / "todos.csv"
    campos = ["ibge", "uf", "municipio", "competencia", "nome", "cargo", "provimento", "situacao", "proventos",
              "descontos", "liquido", "ref"]
    existe = arq.exists()
    with arq.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos)
        if not existe:
            w.writeheader()
        for t in todos:
            w.writerow({**t, "ibge": orgao.get("ibge"), "uf": orgao["uf"], "municipio": orgao["municipio"]})
