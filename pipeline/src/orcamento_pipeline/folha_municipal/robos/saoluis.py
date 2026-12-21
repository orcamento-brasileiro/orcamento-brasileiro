"""Robô do SIARH da Prefeitura de São Luís (MA): portal da GIAP/Sisvetor em Oracle APEX (app 1618), com captcha.

O portal (`<cidade>.giap.com.br/ords/<cidade>/f?p=1618:1`) redireciona para `*.sisvetor.com.br`. A consulta
"Cargos e Salários" (`f?p=1618:5`) é a folha nominal do mês: escolhe-se a instituição, o exercício e o mês, clica-se
"Pesquisar", resolve-se o captcha e "Validar", e o Interactive Report carrega; o download `Ações → Fazer Download`
entrega o CSV (`;`, latin-1) com Lotação, Matrícula, Funcionário, Cargo Origem, Vencimento Base, Proventos, Descontos,
Líquido, Admissão, Demissão (e mais). A coluna de CPF vem mascarada e nunca é lida: só se abrem as colunas de nome,
cargo e valores.

O captcha não é imagem rasterizada: o `<img id="captcha-image">` aponta para o processo de aplicação
`f?p=1618:0::APPLICATION_PROCESS=CAPTCHA_IMAGE`, que devolve um SVG com os seis caracteres como `<text>` no próprio
texto (`<text ...>A</text>`). O robô abre a página num Chromium (Playwright), lê o SVG e digita — não precisa de
serviço de captcha nem CapSolver.

Prefeito e vice: a folha põe os dois com "Cargo Origem" = PREFEITO (a vice também aparece como PREFEITO). Por isso o
mandato não vem do portal: é o do TSE 2024 (`comum.eleitos_2024`, casado por `comum.so_letras` sobre o nome). Só
prefeito e vice interessam nesta folha — os vereadores são a Câmara, que usa outro portal. A instituição escolhida é a
"PREFEITURA MUNICIPAL DE SAO LUIS" (a outra é a COLISEU, companhia de limpeza).

Em 14/12/2026 a folha de dezembro já tinha só 10 linhas (rescisões a zerar) e sem os dois; o robô pega o último mês
publicado com eles (nov/2026: prefeito e vice).
"""

from __future__ import annotations

import csv
import html
import io
import os
import re
import tempfile
from datetime import date

from ..comum import Linha, SemConsulta, eleitos_2024, mandato, sem_acento, so_letras

EMPRESAS = ("saoluis",)   # valor da coluna `empresa` do orgaos.csv
# A barreira do portal, para o índice de transparência verificada (comum.BARREIRAS): captcha de imagem (SVG) no SIARH.
BARREIRA = "captcha"
UA_ELETOS = ("PREFEITO", "VICE-PREFEITO")

# Colunas do CSV por nome normalizado; o CPF e os demais campos nunca são lidos.
_COLUNAS = {"nome": "FUNCIONARIO", "cargo": "CARGO ORIGEM", "comissionado": "CARGO COMISSIONADO",
            "lotacao": "LOTACAO", "bruto": "PROVENTOS", "liquido": "LIQUIDO"}
_OBRIGATORIAS = ("nome", "cargo", "bruto", "liquido")

# Os seis caracteres do captcha vêm como texto no SVG.
_CODIGO = re.compile(r"<text[^>]*>([^<]+)</text>")
# O processo que devolve o SVG do captcha da sessão atual.
_PROCESSO_CAPTCHA = "APPLICATION_PROCESS%3DCAPTCHA_IMAGE"


def _num(v) -> float | None:
    s = str(v if v is not None else "").replace("R$", "").replace("\xa0", "").strip()
    if not re.fullmatch(r"-?[\d.]+(,\d+)?", s):
        return None
    return round(float(s.replace(".", "").replace(",", ".")), 2)


def codigo_do_svg(svg: str) -> str:
    """Os caracteres do captcha lidos do próprio texto do SVG, na ordem em que aparecem."""
    return "".join(html.unescape(x) for x in _CODIGO.findall(svg))


def _indices(cab: list[str]) -> dict[str, int | None]:
    ix = {}
    for campo, alvo in _COLUNAS.items():
        ix[campo] = next((i for i, c in enumerate(cab) if sem_acento(c).strip() == alvo), None)
    faltando = [c for c in _OBRIGATORIAS if ix[c] is None]
    if faltando:
        raise SemConsulta(f"a exportação do SIARH mudou de colunas (faltam {faltando}): {cab}")
    return ix


def linhas_do_csv(texto: str) -> list[dict]:
    """As linhas do CSV com só as colunas usadas (nome, cargo do portal, lotação e valores brutos como texto).

    Lê somente as colunas de `_COLUNAS`; a coluna de CPF não é indexada nem guardada."""
    leitor = csv.reader(io.StringIO(texto), delimiter=";")
    ix = _indices(next(leitor, []))
    n = max(i for i in ix.values() if i is not None)
    out = []
    for r in leitor:
        if len(r) <= n:
            continue
        out.append({campo: (r[i].strip() if i is not None else "") for campo, i in ix.items()})
    return out


def _cargo_portal(r: dict) -> str:
    return r.get("cargo") or r.get("comissionado") or ""


def _melhor(regs: list[dict], chave: str, cargo_tse: str) -> dict | None:
    """A linha do eleito `chave` (so_letras) que melhor representa o mandato.

    Quando o mesmo nome aparece em mais de uma linha (a pessoa em outra função ou lotação), vale a linha cujo cargo
    do portal casa com o mandato do TSE, depois a do gabinete, e por fim a que tem os dois valores."""
    m = mandato(cargo_tse)
    melhor: tuple[tuple, dict] | None = None
    for r in regs:
        if so_letras(r["nome"]) != chave:
            continue
        lot = sem_acento(r.get("lotacao", ""))
        cargo = _cargo_portal(r)
        peso = (mandato(cargo) == m, "PREFEIT" in lot or "VICE" in lot,
                bool(_num(r.get("bruto"))), bool(_num(r.get("liquido"))))
        if melhor is None or peso > melhor[0]:
            melhor = (peso, r)
    if melhor is None:
        return None
    r = melhor[1]
    return {"nome": r["nome"], "cargo_tse": cargo_tse, "cargo_portal": _cargo_portal(r),
            "bruto": _num(r.get("bruto")), "liquido": _num(r.get("liquido"))}


def eleitos_do_csv(texto: str, cargos: dict[str, str]) -> list[dict]:
    """Os eleitos (chave: so_letras do nome do TSE) que aparecem no CSV, com o melhor vínculo do mês."""
    if not texto:
        return []
    regs = linhas_do_csv(texto)
    presentes = {so_letras(r["nome"]) for r in regs}
    out = []
    for chave, cargo_tse in cargos.items():
        if chave in presentes:
            x = _melhor(regs, chave, cargo_tse)
            if x:
                out.append(x)
    return out


def _mes_anterior(ano: int, mes: int) -> tuple[int, int]:
    return (ano - 1, 12) if mes == 1 else (ano, mes - 1)


def _linha(orgao: dict, comp: str, x: dict, fonte: str, coletado_em: str) -> Linha:
    return Linha(ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                 municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="saoluis",
                 mandato=mandato(x["cargo_tse"]), nome=x["nome"], cargo=x["cargo_tse"], competencia=comp,
                 bruto=x["bruto"], liquido=x["liquido"], situacao=x["cargo_portal"], fonte=fonte,
                 coletado_em=coletado_em)


# --- navegador (Playwright) ---

def _abrir_consulta(pg, url5: str) -> None:
    pg.goto(url5, wait_until="domcontentloaded", timeout=90_000)
    pg.wait_for_selector("#P5_INSTITUICAO", timeout=30_000)


def _instituicao(pg) -> str:
    """O valor do select P5_INSTITUICAO da prefeitura (não a companhia de limpeza, COLISEU)."""
    opcoes = pg.eval_on_selector_all(
        "#P5_INSTITUICAO option",
        "els => els.map(e => ({v: e.value, t: (e.textContent || '').toUpperCase()}))")
    for o in opcoes:
        if o["v"] and "PREFEITURA" in o["t"]:
            return o["v"]
    return next((o["v"] for o in opcoes if o["v"]), "")


def _baixar_csv(pg) -> str:
    """Ações → Fazer Download do Interactive Report; devolve o CSV decodificado (latin-1)."""
    reg = pg.evaluate("() => { const e = document.querySelector('input[type=search]');"
                      " return e ? e.id.replace('_search_field', '') : ''; }")
    if not reg:
        return ""
    pg.locator(f"#{reg}_actions_button").click()
    pg.wait_for_timeout(700)
    pg.get_by_text("Fazer Download", exact=True).first.click()
    pg.wait_for_timeout(1200)
    dialogo = pg.locator("[role=dialog]:visible")
    with pg.expect_download(timeout=90_000) as espera:
        dialogo.get_by_role("button", name="Fazer Download").last.click()
    caminho = tempfile.mktemp(suffix=".csv")
    espera.value.save_as(caminho)
    try:
        with open(caminho, "rb") as arquivo:
            return arquivo.read().decode("latin-1", "replace")
    finally:
        try:
            os.unlink(caminho)
        except OSError:
            pass


def _folha_mes(pg, url5: str, base: str, app: str, inst: str, ano: int, mes: int) -> str:
    """A folha do mês no SIARH: abre a consulta, resolve o captcha e baixa o CSV. Vazio se o mês não publicou."""
    for _ in range(3):
        _abrir_consulta(pg, url5)
        try:
            pg.select_option("#P5_INSTITUICAO", inst)
            pg.select_option("#P5_EXERCICIO", str(ano))
            pg.select_option("#P5_MES", str(mes))
        except Exception:  # noqa: BLE001 — o ano/mês não existe no portal
            return ""
        pg.get_by_title("Pesquisar").first.click()
        try:
            pg.wait_for_selector("#P5_CAPTCHA_DIGITADO", state="visible", timeout=15_000)
        except Exception:  # noqa: BLE001
            continue
        svg = pg.request.get(f"{base}f?p={app}:0::{_PROCESSO_CAPTCHA}").text()
        codigo = codigo_do_svg(svg)
        if not codigo:
            continue
        pg.fill("#P5_CAPTCHA_DIGITADO", codigo)
        try:
            with pg.expect_navigation(timeout=60_000):
                pg.get_by_role("button", name="Validar").click()
        except Exception:  # noqa: BLE001 — captcha errado: a página não navega
            continue
        pg.wait_for_timeout(1000)
        try:
            texto = _baixar_csv(pg)
        except Exception:  # noqa: BLE001 — captcha recusado ou relatório sem download
            continue
        if texto:
            return texto
    return ""


def coletar(orgao: dict, meses: int = 1, hoje: date | None = None) -> tuple[list[Linha], dict]:
    """O prefeito e o vice de São Luís nos últimos `meses` meses publicados com eles."""
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o SIARH de São Luís só publica a folha da prefeitura; os vereadores estão na Câmara")
    from playwright.sync_api import sync_playwright   # grupo opcional `atende`
    cargos = {so_letras(nome): cargo
              for cargo, nome in eleitos_2024(orgao["uf"], orgao["municipio"]) if cargo in UA_ELETOS}
    if not cargos:
        raise SemConsulta("sem a lista de prefeito e vice de 2024 do TSE para São Luís")

    hoje_data = hoje or date.today()
    coletado_em = hoje_data.isoformat()
    link = (orgao.get("link") or "").strip()
    linhas: list[Linha] = []
    competencias: list[str] = []
    fonte = link
    with sync_playwright() as pw:
        navegador = pw.chromium.launch(headless=True)
        pg = navegador.new_page(accept_downloads=True)
        try:
            pg.goto(link, wait_until="domcontentloaded", timeout=90_000)
            atual = pg.url or ""
            achado = re.search(r"f\?p=(\d+):", atual)
            app = achado.group(1) if achado else "1618"
            base = atual.split("f?p=")[0]
            if not base:
                raise SemConsulta(f"o SIARH não abriu o endereço do portal: {link}")
            url5 = f"{base}f?p={app}:5"
            fonte = url5
            _abrir_consulta(pg, url5)
            inst = _instituicao(pg)
            ano, mes = hoje_data.year, hoje_data.month
            for _ in range(max(1, meses) + 6):
                texto = _folha_mes(pg, url5, base, app, inst, ano, mes)
                achados = eleitos_do_csv(texto, cargos)
                if achados:
                    comp = f"{ano}-{mes:02d}"
                    competencias.append(comp)
                    for x in achados:
                        linhas.append(_linha(orgao, comp, x, fonte, coletado_em))
                    if len(competencias) >= max(1, meses):
                        break
                ano, mes = _mes_anterior(ano, mes)
        finally:
            navegador.close()

    if not competencias:
        raise SemConsulta("o SIARH de São Luís não trouxe prefeito nem vice em nenhum mês da janela")
    return linhas, {"consulta": f"SIARH Cargos e Salários (captcha de imagem SVG): {fonte}",
                    "ultimo_mes": max(competencias), "meses_publicados": len(competencias),
                    "cargos": "; ".join(sorted({x.cargo for x in linhas}))}
