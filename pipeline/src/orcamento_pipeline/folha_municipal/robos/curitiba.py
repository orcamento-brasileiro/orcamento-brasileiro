"""Robô da folha da Prefeitura de Curitiba (PR): a consulta "Remuneração dos Servidores" do portal Meta4.

A página de pessoal (`/conteudo/gestaodepessoal.aspx`) lista os arquivos de pessoal: "Remuneração dos Servidores" leva a
`/meta4/servidores.aspx?quadro=`, um formulário ASP.NET (WebForms + UpdatePanel) com Ano (5 anos), Mês, Situação
(Ativo/Inativo), Nome e Cargo. A grid mostra Nome, Cargo, Lotação, Remuneração Bruta e Remuneração Líquida, e o ícone
"Exportar para CSV" (`ExportarGrid(2)`) baixa o recorte atual como CSV `;` em latin-1. Não há arquivo estático: o "arquivo"
da folha é essa exportação do mês.

O portal fica atrás de duas barreiras:

1. **SafeLine** (WAF da Chaitin, `waf.chaitin.com/challenge/v2/challenge.js`): uma tela "Confirm You Are Human". O
   desafio funciona, mas o detector de devtools do próprio desafio acusa "Debugging Detected" com o Playwright, porque
   o Chromium de automação faz o `console.table` do detector demorar. O robô baixa o `challenge.js` e desliga só esse
   detector (`checkers:[]`), deixando o desafio humano (o clique/confirm) funcionar; não se usa CapSolver.
2. **ICI Captcha** (`TransparenciaCaptcha.aspx`, Altcha em `ici-captcha.ici.tec.br`): um checkbox "Não sou um robô" que
   resolve a prova de trabalho do Altcha sozinho. O robô clica no rótulo do checkbox e espera o cookie `PortalCaptcha`.

O prefeito e o vice são achados pelo nome: para cada eleito de 2024 do TSE (`comum.eleitos_2024`, por `comum.so_letras`)
o robô busca pelo nome no formulário (o campo Nome filtra a grid) e exporta o CSV daquele mês. O cargo/mandato é o do
TSE (o portal mostra a função administrativa, como "CEDIDO DE OUTROS ORGÃOS" para o vice). A busca é por eleito, então
o arquivo baixado é pequeno; o portal só é consultado para prefeito e vice (vereadores são a Câmara e não estão aqui).
O CSV não tem CPF; mesmo que tivesse, só são lidas as colunas nome, cargo, lotação e valores.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date

from ..comum import Linha, SemConsulta, eleitos_2024, mandato, sem_acento, so_letras

EMPRESAS = ("curitiba",)
# A barreira do portal, para o índice de transparência verificada (comum.BARREIRAS): WAF SafeLine ("Confirm You Are Human") e ICI Captcha ("Não sou um robô").
BARREIRA = "captcha; anti-robo"
CONSULTA = "https://www.transparencia.curitiba.pr.gov.br/meta4/servidores.aspx?quadro="
WAF_JS = "https://waf.chaitin.com/challenge/v2/challenge.js"
UA_ELETOS = ("PREFEITO", "VICE-PREFEITO")
MAX_ANOS = 5   # o portal guarda a folha dos últimos 5 anos

ANO = "#cphMasterPrincipal_ddlAno"
MES = "#cphMasterPrincipal_ddlMes"
NOME = "#cphMasterPrincipal_txtNome"
PESQUISAR = "#cphMasterPrincipal_lnkPesquisarModal"
GRID = "#cphMasterPrincipal_gdvPesquisaServidores"
EXPORTAR_CSV = 'img[title="Exportar para CSV"]'
CAPTCHA = "captchaPortalQuadro"

# Só as colunas necessárias (normalizadas por sem_acento). Um CPF eventual fica de fora: nunca é lido.
_COLUNAS = {"nome": "NOME", "cargo": "CARGO", "lotacao": "LOTACAO", "bruto": "REMUNERACAO BRUTA",
            "liquido": "REMUNERACAO LIQUIDA"}

# O detector de devtools do SafeLine vira "checkers:[]": o resto do desafio (clique/confirm) continua igual.
_DETECTOR_DEVTOOLS = re.compile(r"checkers:\[[^\]]*\]")


def _chave(s) -> str:
    return re.sub(r"[^A-Z0-9]+", " ", sem_acento(s or "")).strip()


def _num(v) -> float | None:
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    s = str(v if v is not None else "").replace("R$", "").replace("\xa0", "").strip()
    if not s:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+", s):   # "1.234" é mil, não 1,234
        s = s.replace(".", "")
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def _indices(cab: list[str]) -> dict[str, int]:
    chaves = {_chave(c): i for i, c in enumerate(cab)}
    try:
        return {k: chaves[_chave(v)] for k, v in _COLUNAS.items()}
    except KeyError as e:
        raise SemConsulta(f"a exportação do Meta4 mudou de colunas: {cab[:10]}") from e


def linhas_do_csv(texto: str) -> list[dict]:
    """As linhas do CSV exportado, só com as colunas usadas (nome, cargo, lotação e valores brutos como texto).

    Lê somente as colunas de `_COLUNAS`; qualquer CPF (que a folha não tem) fica de fora por não ser indexado."""
    leitor = csv.reader(io.StringIO(texto), delimiter=";")
    ix = _indices(next(leitor, []))
    n = max(ix.values())
    out = []
    for r in leitor:
        if len(r) <= n:
            continue
        out.append({"nome": r[ix["nome"]].strip(), "cargo": r[ix["cargo"]].strip(),
                    "lotacao": r[ix["lotacao"]].strip(), "bruto": r[ix["bruto"]], "liquido": r[ix["liquido"]]})
    return out


def _melhor(regs: list[dict], chave: str, cargo_tse: str) -> dict | None:
    """A linha do eleito `chave` (so_letras) que melhor representa o mandato.

    Quando o mesmo nome aparece em mais de uma linha no mês (a pessoa em outra função), vale a linha cujo cargo do
    portal casa com o mandato do TSE, depois a que tem a lotação do gabinete, e por fim a que tem os dois valores."""
    melhor: tuple[tuple, dict] | None = None
    for r in regs:
        if so_letras(r["nome"]) != chave:
            continue
        m = mandato(cargo_tse)
        peso = (mandato(r["cargo"]) == m, "PREFEIT" in sem_acento(r["lotacao"]) or "VICE" in sem_acento(r["lotacao"]),
                bool(_num(r["bruto"])), bool(_num(r["liquido"])))
        if melhor is None or peso > melhor[0]:
            melhor = (peso, r)
    if melhor is None:
        return None
    r = melhor[1]
    return {"nome": r["nome"], "cargo_tse": cargo_tse, "cargo_portal": r["cargo"],
            "bruto": _num(r["bruto"]), "liquido": _num(r["liquido"])}


def eleitos_do_csv(texto: str, cargos: dict[str, str]) -> list[dict]:
    """Os eleitos (chave: so_letras do nome do TSE) que aparecem no CSV exportado, com o melhor vínculo do mês."""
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


def _linha(orgao: dict, comp: str, x: dict, hoje: str) -> Linha:
    return Linha(ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                 municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="curitiba",
                 mandato=mandato(x["cargo_tse"]), nome=x["nome"], cargo=x["cargo_tse"], competencia=comp,
                 bruto=x["bruto"], liquido=x["liquido"], situacao="ATIVO", fonte=CONSULTA, coletado_em=hoje)


# --- navegador (Playwright) ---

def _rota_safeline(route) -> None:
    """Serve o challenge.js do SafeLine sem o detector de devtools (que acusa o Chromium de automação à toa)."""
    try:
        resp = route.fetch()
        js = resp.text()
        novo = _DETECTOR_DEVTOOLS.sub("checkers:[]", js)
        if novo != js:
            route.fulfill(response=resp, body=novo.encode())
        else:
            route.fulfill(response=resp)
    except Exception:  # noqa: BLE001  (se não der para ajustar, segue com o original)
        route.continue_()


def _passar_waf(pg) -> None:
    """Abre a consulta e passa a tela "Confirm You Are Human" do SafeLine, se ela aparecer."""
    pg.goto(CONSULTA, wait_until="domcontentloaded", timeout=90000)
    try:
        pg.wait_for_selector("button#sl-check", timeout=8000)
        pg.locator("button#sl-check").first.click(timeout=5000)
    except Exception:  # noqa: BLE001  (sem desafio, ou já resolvido sozinho)
        pass
    pg.wait_for_selector(ANO, timeout=90000)


def _liberou(ctx) -> bool:
    return any(c["name"] == "PortalCaptcha" for c in ctx.cookies())


def _quadro_captcha(pg):
    return next((f for f in pg.frames if "TransparenciaCaptcha" in (f.url or "")), None)


def _passar_captcha(pg, ctx) -> None:
    """Marca "Não sou um robô" no widget Altcha do ICI Captcha e espera o cookie de liberação.

    O Altcha resolve uma prova de trabalho (busca o desafio em ici-captcha.ici.tec.br) e às vezes demora ou falha; por
    isso o "Recarregar verificação" e uma nova tentativa antes de desistir."""
    try:
        pg.wait_for_selector("dialog#captchaPortal[open]", timeout=20000)
    except Exception:  # noqa: BLE001  (sem modal de captcha: segue)
        if pg.locator("dialog#captchaPortal[open]").count():
            raise SemConsulta("o modal do ICI Captcha de Curitiba abriu, mas não apareceu")
        return
    for tentativa in range(3):
        if tentativa:   # recarrega o quadro do captcha e tenta de novo
            try:
                pg.locator("#captchaPortalRecarregar").click(timeout=5000)
            except Exception:  # noqa: BLE001
                pass
            pg.wait_for_timeout(2500)
        fr = None
        for _ in range(20):
            fr = _quadro_captcha(pg)
            if fr is not None:
                break
            pg.wait_for_timeout(500)
        if fr is None:
            continue
        try:
            # o widget é um módulo (jsdelivr); sem ele carregado o clique no checkbox não resolve nada
            fr.wait_for_function("() => !!customElements.get('altcha-widget')", timeout=15000)
        except Exception:  # noqa: BLE001
            pass
        try:
            if tentativa < 2:
                fr.locator("label[for=altchaWidget_checkbox]").click(timeout=8000)
            else:   # última tentativa: dispara o clique direto no input do Altcha
                fr.evaluate("() => document.getElementById('altchaWidget_checkbox')?.click()")
        except Exception:  # noqa: BLE001  (o checkbox pode já ter sido marcado)
            pass
        for _ in range(60):   # até 30s pela prova de trabalho
            if _liberou(ctx):
                break
            pg.wait_for_timeout(500)
        if _liberou(ctx):
            break
    if not _liberou(ctx):
        raise SemConsulta("o ICI Captcha de Curitiba não liberou a sessão (o checkbox não resolveu)")
    # com o cookie, o modal já pode ser fechado (às vezes ele fica aberto e cobre o formulário)
    pg.evaluate("() => { const d = document.getElementById('captchaPortal'); if (d && d.open) d.close(); }")
    pg.wait_for_timeout(500)


def _posicao(pg) -> tuple[int, int]:
    return int(pg.locator(ANO).input_value()), int(pg.locator(MES).input_value())


def _preparar_postback(pg) -> None:
    """Conta os postbacks AJAX terminados, para saber quando a grid já foi atualizada."""
    pg.evaluate("""() => {
        const prm = window.Sys && Sys.WebForms && Sys.WebForms.PageRequestManager &&
                    Sys.WebForms.PageRequestManager.getInstance();
        if (!prm || window.__folhaPostbacks !== undefined) return;
        window.__folhaPostbacks = 0;
        prm.add_endRequest(() => { window.__folhaPostbacks += 1; });
    }""")


def _postback(pg, acao) -> None:
    """Executa uma ação que dispara postback AJAX do UpdatePanel e espera o fim (grid já redesenhada)."""
    antes = pg.evaluate("() => window.__folhaPostbacks || 0")
    acao()
    try:
        pg.wait_for_function("n => (window.__folhaPostbacks || 0) > n", arg=antes, timeout=45000)
    except Exception:  # noqa: BLE001  (postback completo recarrega a página e zera o contador)
        pg.wait_for_timeout(2000)
    pg.wait_for_timeout(200)


def _ir_para(pg, ano: int, mes: int) -> bool:
    """Seleciona o ano/mês no formulário. False quando o mês não está publicado (não aparece na lista)."""
    anos = [o.get_attribute("value") for o in pg.locator(f"{ANO} option").all()]
    if str(ano) not in anos:
        return False
    if int(pg.locator(ANO).input_value()) != ano:
        _postback(pg, lambda: pg.select_option(ANO, value=str(ano)))
    meses = [o.get_attribute("value") for o in pg.locator(f"{MES} option").all()]
    if str(mes) not in meses:
        return False
    if int(pg.locator(MES).input_value()) != mes:
        _postback(pg, lambda: pg.select_option(MES, value=str(mes)))
    return _posicao(pg) == (ano, mes)


def _buscar(pg, nome: str) -> list[dict]:
    """Filtra a grid pelo nome do eleito e devolve as linhas do recorte."""
    pg.fill(NOME, nome)
    _postback(pg, lambda: pg.click(PESQUISAR))
    out = []
    for tr in pg.locator(f"{GRID} tr").all():
        tds = [td.inner_text().strip() for td in tr.locator("td").all()]
        if len(tds) >= 5:
            out.append({"nome": tds[0], "cargo": tds[1], "lotacao": tds[2], "bruto": tds[3], "liquido": tds[4]})
    return out


def _exportar_csv(pg) -> bytes:
    from pathlib import Path
    from playwright.sync_api import Error as PlaywrightError

    erro = None
    for _ in range(3):
        try:
            with pg.expect_download(timeout=60000) as info:
                pg.locator(EXPORTAR_CSV).click()
            caminho = info.value.path()
            if caminho:
                return Path(caminho).read_bytes()
        except PlaywrightError as e:
            erro = e
            pg.wait_for_timeout(1500)
    raise SemConsulta(f"o Meta4 de Curitiba não entregou o CSV da folha: {erro}")


def coletar(orgao: dict, meses: int, hoje: date | None = None) -> tuple[list[Linha], dict]:
    from playwright.sync_api import sync_playwright

    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("a folha da Prefeitura de Curitiba não tem a Câmara (os vereadores estão na Câmara)")
    alvos = [(nome, cargo) for cargo, nome in eleitos_2024(orgao["uf"], orgao["municipio"])
             if cargo in UA_ELETOS]
    if not alvos:
        raise SemConsulta("sem a lista de eleitos de 2024 do TSE para Curitiba")

    hoje = (hoje or date.today()).isoformat()
    linhas: list[Linha] = []
    competencias: list[str] = []
    with sync_playwright() as pw:
        navegador = pw.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled",
                                                             "--no-sandbox"])
        ctx = navegador.new_context(
            locale="pt-BR", accept_downloads=True,
            user_agent=("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/131.0.0.0 Safari/537.36"))
        ctx.route(WAF_JS, _rota_safeline)
        pg = ctx.new_page()
        try:
            _passar_waf(pg)
            _passar_captcha(pg, ctx)
            _preparar_postback(pg)
            ano, mes = _posicao(pg)
            min_ano = min(int(o.get_attribute("value")) for o in pg.locator(f"{ANO} option").all())
            for _ in range(MAX_ANOS * 12 + 12):
                if len(competencias) >= max(1, meses) or ano < min_ano:
                    break
                if _ir_para(pg, ano, mes):   # mês não publicado não aparece na lista: pula sem contar
                    comp = f"{ano}-{mes:02d}"
                    competencias.append(comp)
                    for nome, cargo_tse in alvos:
                        chave = so_letras(nome)
                        x = _melhor(_buscar(pg, nome), chave, cargo_tse)
                        if x is None:
                            continue
                        # o CSV é o recorte filtrado (pequeno); confere o valor no arquivo antes de gravar
                        x = _melhor(linhas_do_csv(_exportar_csv(pg).decode("latin-1", "replace")), chave,
                                    cargo_tse) or x
                        linhas.append(_linha(orgao, comp, x, hoje))
                ano, mes = _mes_anterior(ano, mes)
        finally:
            navegador.close()

    if not competencias:
        raise SemConsulta("o Meta4 de Curitiba não tem nenhum mês da folha na janela de 5 anos")
    if not linhas:
        raise SemConsulta("o prefeito e o vice de Curitiba não aparecem na folha dos meses lidos")
    return linhas, {"consulta": CONSULTA, "ultimo_mes": max(competencias), "meses_publicados": len(competencias),
                    "cargos": "; ".join(sorted({x.cargo for x in linhas}))}
