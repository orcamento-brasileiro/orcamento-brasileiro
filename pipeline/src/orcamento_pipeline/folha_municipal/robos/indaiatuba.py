"""Robô da Prefeitura de Indaiatuba (SP): a Folha de Pagamento atrás de identidade e captcha de imagem.

A página `www.indaiatuba.sp.gov.br/administracao/rh/pessoal/folha-de-pagamento/` só mostra a folha depois de um POST
com **CPF, data de nascimento e nome da mãe de quem consulta** ("de acordo com os dados cadastrados na Receita
Federal") e um **captcha de imagem** (`/_includes/captcha/captcha.php`, campo `lg_captcha`). O usuário autorizou usar
a identidade dele (é o CPF dele); os dados vêm de `~/.config/orcamento-br/identidade.env` (REQUERENTE_*), entram só
no POST e nunca são gravados nem aparecem nas mensagens de erro.

O captcha é do tipo "letras pretas sobre letras cinza": os caracteres de verdade são desenhados em preto, girados e
espalhados, e um monte de letras cinza (175) faz o ruído. O `ImageToTextTask` do CapSolver (testado em 11/12/2026)
não dá conta: lê 5 dos 6 caracteres, pula os estreitos nas bordas ("i", "j") e às vezes troca letra; o `VisionEngine`
devolve só ângulo. O caminho que funcionou foi separar os glifos pretos por componentes conexos e ler cada um com o
`ddddocr` (ver `_captcha_glyphs.py`): as duas amostras conferidas saíram certas e o portal aceitou o token. Como o
`onnxruntime` do `ddddocr` ainda não tem roda para o Python 3.15 do pipeline, o robô o roda num Python 3.13 via
`uv run` (o `uv` já é a ferramenta do repositório); sem o `uv`, cai no CapSolver (`CAPSOLVER_API_KEY`).

**Estado em 12/12/2026:** a identidade é aceita. O captcha é lido por glifos com boa taxa, mas como o OCR erra uma
letra de vez em quando e o captcha é de uso único, o login roda num laço: cada tentativa recarrega a página (imagem
nova) e só desiste depois de `MAX_CAPTCHAS`; o sucesso é reconhecido pela presença de `#pesquisa_mes` na tela. Depois
de entrar, o robô usa "Listar Todos" mês a mês, que devolve a tabela inteira de servidores numa página só (não há
paginação real), e filtra prefeito, vice e vereador por `comum.mandato`. Cada mês volta antes à URL, porque o
resultado substitui o formulário (mês sem folha some com os seletores). `INDAIATUBA_MES=AAAA-MM` fixa um mês; sem
ele, lê os últimos `meses`. O CPF do servidor não é lido.

Sem identidade, o órgão continua `sem-consulta` com o motivo da recusa; com ela, os arquivos saem como os dos outros
robôs.
"""

from __future__ import annotations

import base64
import csv
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from datetime import date
from pathlib import Path

from ..comum import Linha, SemConsulta, UA, mandato, sem_acento

EMPRESAS = ("indaiatuba",)
# A barreira do portal, para o índice de transparência verificada (comum.BARREIRAS): CPF, data de nascimento e nome da mãe de quem consulta, mais captcha de imagem.
BARREIRA = "cpf; captcha"
URL = "https://www.indaiatuba.sp.gov.br/administracao/rh/pessoal/folha-de-pagamento/"
_IMG_CAPTCHA = "img[src*='captcha.php']"
CAPSOLVER = "https://api.capsolver.com"
MAX_CAPTCHAS = 12
_CAMPO_CPF = "input[name='cpf_p']"
_CAMPO_NASCIMENTO = "input[name='data_nascimento']"
_CAMPO_MAE = "input[name='nome_mae']"
_CAMPO_CAPTCHA = "input[name='lg_captcha']"
_BOTAO = "input[name='acessar']"
_ERRO_CAPTCHA = "Código de Verificação inválido"
_ERRO_IDENTIDADE = "CPF não encontrado ou inválido"
_ERRO = re.compile(r'alert-heading">([^<]+)</h4>\s*<p>(.*?)</p>', re.S)


def _env(nome: str) -> str:
    return (os.environ.get(nome) or "").strip()


def _identidade() -> tuple[str, str, str]:
    """O CPF, o nascimento e o nome da mãe do requerente; só existem na memória, a caminho do POST."""
    cpf, nascimento, mae = _env("REQUERENTE_CPF"), _env("REQUERENTE_NASCIMENTO"), _env("REQUERENTE_MAE")
    if not (cpf and nascimento and mae):
        raise SemConsulta("Indaiatuba exige CPF, data de nascimento e nome da mãe de quem consulta "
                          "(a identidade do requerente fica em identidade.env)")
    return cpf, nascimento, mae


def _cpf_formatado(cpf: str) -> str:
    """O CPF com a máscara que o `onkeypress` do formulário aplica (a mesma que o navegador enviaria)."""
    digitos = re.sub(r"\D", "", cpf or "")
    return f"{digitos[:3]}.{digitos[3:6]}.{digitos[6:9]}-{digitos[9:]}" if len(digitos) == 11 else cpf


def _so_glifos(imagem: bytes) -> bytes:
    """Só os caracteres pretos, o resto branco (para OCRs de imagem inteira)."""
    from PIL import Image

    original = Image.open(io.BytesIO(imagem)).convert("L")
    cinza = original.point(lambda p: 0 if p < 110 else 255)
    quadro = Image.new("L", (cinza.width + 40, cinza.height + 40), 255)
    quadro.paste(cinza, (20, 20))
    buf = io.BytesIO()
    quadro.save(buf, format="PNG")
    return buf.getvalue()


def _uv() -> str | None:
    return shutil.which("uv")


def _ler_glifos(imagem: bytes) -> str | None:
    """O texto do captcha pelo `_captcha_glyphs.py` (ddddocr), no Python atual ou num 3.13 via `uv run`."""
    helper = Path(__file__).with_name("_captcha_glyphs.py")
    if not helper.exists():
        return None
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as arq:
        arq.write(imagem)
        caminho = arq.name
    try:
        try:
            import ddddocr  # noqa: F401 — existe quando o ambiente já tem o ddddocr
            comando = [sys.executable, str(helper), caminho]
        except ImportError:
            uv = _uv()
            if not uv:
                return None
            comando = [uv, "run", "--quiet", "--no-project", "--python", "3.13", "--with", "ddddocr",
                       "--with", "numpy", "--with", "pillow", "python", str(helper), caminho]
        feito = subprocess.run(comando, capture_output=True, text=True, timeout=240)
        texto = feito.stdout.strip().splitlines()
        return texto[-1].strip() if feito.returncode == 0 and texto else None
    except (OSError, subprocess.SubprocessError):
        return None
    finally:
        try:
            os.unlink(caminho)
        except OSError:
            pass


def _capsolver(imagem: bytes) -> str | None:
    """O texto pelo `ImageToTextTask` do CapSolver (falha neste captcha; fica como último recurso)."""
    chave = _env("CAPSOLVER_API_KEY")
    if not chave:
        return None
    tarefa = {"type": "ImageToTextTask", "module": "common", "websiteURL": URL,
              "body": base64.b64encode(_so_glifos(imagem)).decode()}
    pedido = urllib.request.Request(f"{CAPSOLVER}/createTask",
                                    data=json.dumps({"clientKey": chave, "task": tarefa}).encode(),
                                    headers={"Content-Type": "application/json", "User-Agent": UA})
    try:
        with urllib.request.urlopen(pedido, timeout=60) as r:
            resposta = json.loads(r.read() or b"{}")
    except OSError:
        return None
    texto = str((resposta.get("solution") or {}).get("text") or "").strip()
    return texto.lower() if texto and not resposta.get("errorId") else None


def _resolver(imagem: bytes) -> str | None:
    return _ler_glifos(imagem) or _capsolver(imagem)


def _entrar(pg, cpf: str, nascimento: str, mae: str) -> str:
    """Preenche a identificação com o captcha e devolve o HTML da tela da folha; recusa vira `SemConsulta`.

    O captcha é de uso único: cada laço recarrega a página para pegar uma imagem nova. Uma leitura errada do OCR
    (o caso comum) só custa mais uma volta; só desistimos depois de `MAX_CAPTCHAS`. O sucesso é reconhecido pela
    presença do formulário da folha (`#pesquisa_mes`), não pela ausência de erro.
    """
    ultimo = ""
    for _ in range(MAX_CAPTCHAS):
        pg.goto(URL, wait_until="domcontentloaded", timeout=90000)
        try:
            pg.wait_for_selector(_IMG_CAPTCHA, state="visible", timeout=30000)
            for _ in range(20):   # a imagem do captcha pode demorar a carregar
                if pg.eval_on_selector(_IMG_CAPTCHA, "e=>e.complete && e.naturalWidth>0"):
                    break
                pg.wait_for_timeout(200)
        except Exception as erro:  # noqa: BLE001
            raise SemConsulta("Indaiatuba: não carregou a imagem do captcha") from erro
        elemento = pg.query_selector(_IMG_CAPTCHA)
        if not elemento:
            raise SemConsulta("Indaiatuba: a tela de identificação mudou (não achei a imagem do captcha)")
        token = _resolver(elemento.screenshot())
        if not token:
            ultimo = "não consegui ler o captcha"
            continue
        pg.fill(_CAMPO_CPF, _cpf_formatado(cpf))
        pg.fill(_CAMPO_NASCIMENTO, nascimento)
        pg.fill(_CAMPO_MAE, mae)
        pg.fill(_CAMPO_CAPTCHA, token)
        with pg.expect_navigation(wait_until="domcontentloaded", timeout=90000):
            pg.click(_BOTAO)
        pg.wait_for_timeout(1500)
        html, texto = pg.content(), pg.inner_text("body")
        if pg.query_selector("#pesquisa_mes") or pg.query_selector("#pesquisa_ano"):
            return html   # entrou: a tela da folha tem os seletores de mês/ano
        if _ERRO_IDENTIDADE in texto:
            raise SemConsulta("Indaiatuba recusou a identidade autorizada: o portal respondeu "
                              f"'{_ERRO_IDENTIDADE}' mesmo com o captcha aceito (não dá para contornar sem outra "
                              "identidade)")
        if _ERRO_CAPTCHA in texto:
            ultimo = "o captcha foi recusado"
            continue
        erro = _ERRO.search(html)
        if erro:
            titulo = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", erro.group(1))).strip()
            detalhe = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", erro.group(2))).strip()
            raise SemConsulta(f"Indaiatuba recusou a consulta: {titulo}: {detalhe}")
        ultimo = "a tela não confirmou o login"
    raise SemConsulta(f"Indaiatuba: não passei o captcha de imagem em {MAX_CAPTCHAS} tentativas"
                      + (f" ({ultimo})" if ultimo else ""))


def _numero(texto: str | None) -> float | None:
    """O valor em reais ("1.234,56" ou "1234.56")."""
    s = (texto or "").strip()
    if not s or s in ("-", "--"):
        return None
    s = s.replace("R$", "").replace("\xa0", "").strip()
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _competencia(texto: str) -> str | None:
    """A competência AAAA-MM que aparecer no texto/endereço (MM/AAAA, AAAA-MM ou MM-AAAA)."""
    m = re.search(r"\b(\d{4})[-/](\d{1,2})\b", texto) or re.search(r"\b(\d{1,2})[-/](\d{4})\b", texto)
    if not m:
        return None
    a, b = m.groups()
    ano, mes = (a, b) if len(a) == 4 else (b, a)
    if not 1 <= int(mes) <= 12:
        return None
    return f"{int(ano)}-{int(mes):02d}"


def _linha(orgao: dict, nome: str, cargo: str, competencia: str, bruto, liquido, fonte: str, hoje: str) -> Linha | None:
    eleito = mandato(cargo)
    if not eleito or not nome.strip():
        return None
    return Linha(ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                 municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=EMPRESAS[0], mandato=eleito,
                 nome=" ".join(nome.split()), cargo=cargo.strip(), competencia=competencia, bruto=bruto,
                 liquido=liquido, situacao="", fonte=fonte, coletado_em=hoje)


def _de_csv(conteudo: bytes, orgao: dict, competencia: str, hoje: str) -> list[Linha]:
    texto = conteudo.decode("utf-8-sig", "replace")
    if "\ufffd" in texto:
        texto = conteudo.decode("latin-1", "replace")
    primeira = texto.splitlines()[0] if texto else ""
    leitor = csv.DictReader(io.StringIO(texto), delimiter=";" if primeira.count(";") >= primeira.count(",") else ",")
    if not leitor.fieldnames:
        return []
    colunas = {sem_acento(c).strip(): c for c in leitor.fieldnames}
    nome = next((colunas[c] for c in colunas if "NOME" in c), None)
    cargo = next((colunas[c] for c in colunas if "CARGO" in c or "FUNCAO" in c), None)
    bruto = next((colunas[c] for c in colunas if "BRUTO" in c or "BRUTA" in c or "PROVENTO" in c
                             or "VENCIMENTO" in c), None)
    liquido = next((colunas[c] for c in colunas if "LIQUIDO" in c), None)
    if not (nome and cargo):
        return []
    out = []
    for registro in leitor:
        linha = _linha(orgao, str(registro.get(nome) or ""), str(registro.get(cargo) or ""), competencia,
                       _numero(registro.get(bruto)) if bruto else None,
                       _numero(registro.get(liquido)) if liquido else None, URL, hoje)
        if linha:
            out.append(linha)
    return out


MESES = ["JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]


def _ultimos(pg, meses: int) -> list[tuple[int, int]]:
    anos = [int(t) for t in pg.eval_on_selector_all("#pesquisa_ano option", "os=>os.map(o=>o.text.trim())")
            if t.strip().isdigit()]
    hoje, out, ano, mes = date.today(), [], date.today().year, date.today().month
    for _ in range(max(1, meses)):
        if ano in anos:
            out.append((ano, mes))
        mes -= 1
        if mes == 0:
            ano, mes = ano - 1, 12
    return out


def _meses(pg, meses: int) -> list[tuple[int, int]]:
    """Os meses a listar; `INDAIATUBA_MES=AAAA-MM` fixa um só (útil para pegar a última folha publicada)."""
    fixo = _env("INDAIATUBA_MES")
    m = re.fullmatch(r"(\d{4})[-/](\d{1,2})", fixo) if fixo else None
    if m and 1 <= int(m.group(2)) <= 12:
        return [(int(m.group(1)), int(m.group(2)))]
    return _ultimos(pg, meses)


def _tabela_toda(pg, orgao: dict, competencia: str, hoje: str) -> tuple[list[Linha], list[dict]]:
    tabelas = pg.eval_on_selector_all(
        "table", "ts=>ts.map(t=>[...t.querySelectorAll('tr')].map(tr=>[...tr.querySelectorAll('th,td')]"
                 ".map(c=>c.innerText.trim())))")
    eleitos: list[Linha] = []
    todos: list[dict] = []
    for linhas in tabelas:
        if len(linhas) < 2:
            continue
        cabecalho = [sem_acento(c) for c in linhas[0]]
        i_nome = next((i for i, c in enumerate(cabecalho) if "NOME" in c), None)
        i_cargo = next((i for i, c in enumerate(cabecalho) if "CARGO" in c or "FUNCAO" in c), None)
        if i_nome is None or i_cargo is None:
            continue
        i_sal = next((i for i, c in enumerate(cabecalho) if "SALARIO" in c or "VENCIMENTO" in c), None)
        i_vant = next((i for i, c in enumerate(cabecalho) if "VANTAGEM" in c), None)
        i_prov = next((i for i, c in enumerate(cabecalho) if "PROVENTO" in c), None)
        i_provimento = next((i for i, c in enumerate(cabecalho) if "PROVIMENTO" in c), None)

        def valor(celulas, i):
            return _numero(celulas[i]) if i is not None and i < len(celulas) else None

        for celulas in linhas[1:]:
            if len(celulas) <= max(i_nome, i_cargo):
                continue
            salario, vantagens, proventos = valor(celulas, i_sal), valor(celulas, i_vant), valor(celulas, i_prov)
            valores = [v for v in (salario, vantagens, proventos) if v is not None]
            bruto = sum(valores) if valores else None
            nome, cargo = celulas[i_nome], celulas[i_cargo]
            todos.append({"competencia": competencia, "nome": nome, "cargo": cargo, "salario_base": salario,
                          "vantagens": vantagens, "proventos": proventos, "bruto": bruto,
                          "provimento": celulas[i_provimento] if i_provimento is not None and i_provimento < len(celulas) else ""})
            m = mandato(cargo)
            if m:
                eleitos.append(Linha(ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                                     municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="indaiatuba",
                                     mandato=m, nome=nome, cargo=cargo, competencia=competencia, bruto=bruto,
                                     liquido=None, situacao="", fonte=URL, coletado_em=hoje))
    return eleitos, todos


def _salvar_todos(orgao: dict, todos: list[dict]) -> None:
    import csv
    from ..comum import PASTA_DADOS

    pasta = PASTA_DADOS / "indaiatuba"
    pasta.mkdir(parents=True, exist_ok=True)
    arq = pasta / "todos.csv"
    campos = ["ibge", "uf", "municipio", "competencia", "nome", "cargo", "salario_base", "vantagens", "proventos",
              "bruto", "provimento"]
    existe = arq.exists()
    with arq.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos)
        if not existe:
            w.writeheader()
        for t in todos:
            w.writerow({**t, "ibge": orgao.get("ibge"), "uf": orgao["uf"], "municipio": orgao["municipio"]})


def _coletar_folha(pg, html: str, orgao: dict, meses: int) -> tuple[list[Linha], dict]:
    """Lê CSV(s) se houver; senão usa "Listar Todos" mês a mês e pagina a tabela, salvando todos os servidores."""
    hoje = date.today().isoformat()
    vistos: list[Linha] = []
    todos: list[dict] = []
    links = pg.eval_on_selector_all("a", "as=>as.map(a=>({href:a.href, texto:a.innerText, classe:a.className}))")
    csvs = [x for x in links if ".csv" in x["href"].lower() or "csv" in str(x["classe"]).lower()]
    for link in csvs:
        competencia = _competencia(f"{link['texto']} {link['href']}") or date.today().strftime("%Y-%m")
        try:
            resposta = pg.request.get(link["href"])
            if resposta.ok:
                vistos += _de_csv(resposta.body(), orgao, competencia, hoje)
        except Exception:  # noqa: BLE001
            continue
    if not vistos:
        max_paginas = max(1, int(_env("INDAIATUBA_MAX_PAGINAS") or 1))
        for ano, mes in _meses(pg, meses):
            # O resultado de um mês substitui a página e some com o formulário (principalmente quando o mês não
            # tem folha); voltar à URL (a sessão continua valendo) restaura os seletores de mês/ano.
            try:
                pg.goto(URL, wait_until="domcontentloaded", timeout=90000)
                pg.wait_for_selector("#pesquisa_mes", timeout=30000)
                pg.select_option("#pesquisa_mes", label=MESES[mes - 1].title())
                pg.select_option("#pesquisa_ano", label=str(ano))
                pg.click("input[name='pesquisar_todos']")
            except Exception:  # noqa: BLE001
                continue
            pg.wait_for_timeout(2500)
            competencia, paginas, anterior = f"{ano}-{mes:02d}", 0, None
            while paginas < max_paginas:
                e, t = _tabela_toda(pg, orgao, competencia, hoje)
                assinatura = (len(t), t[0]["nome"] if t else "", t[-1]["nome"] if t else "")
                if assinatura == anterior:
                    break   # "Listar Todos" já mostrou tudo; #next não trouxe nada novo
                vistos += e
                todos += t
                anterior, paginas = assinatura, paginas + 1
                if paginas >= max_paginas:
                    break
                seguinte = pg.query_selector("#next")
                if not seguinte or seguinte.get_attribute("disabled") is not None:
                    break
                try:
                    seguinte.click()
                    pg.wait_for_timeout(700)
                except Exception:  # noqa: BLE001
                    break
    _salvar_todos(orgao, todos)
    unicos, chaves = [], set()
    for linha in vistos:
        chave = (sem_acento(linha.nome), linha.competencia, linha.mandato)
        if chave not in chaves:
            chaves.add(chave)
            unicos.append(linha)
    if not unicos:
        raise SemConsulta(f"Indaiatuba: leu a folha ({len(todos)} linhas) mas não achou prefeito/vice/vereador")
    competencias = sorted({x.competencia for x in unicos})
    return unicos, {"consulta": URL, "ultimo_mes": competencias[-1], "meses_publicados": len(competencias),
                    "cargos": "; ".join(sorted({x.cargo for x in unicos if x.cargo}))}


def coletar(orgao: dict, meses: int) -> tuple[list[Linha], dict]:
    cpf, nascimento, mae = _identidade()   # falha antes de abrir o navegador se faltar a identidade
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        navegador = pw.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled",
                                                            "--no-sandbox"])
        pg = navegador.new_page(locale="pt-BR")
        try:
            html = _entrar(pg, cpf, nascimento, mae)
            return _coletar_folha(pg, html, orgao, meses)
        finally:
            navegador.close()
