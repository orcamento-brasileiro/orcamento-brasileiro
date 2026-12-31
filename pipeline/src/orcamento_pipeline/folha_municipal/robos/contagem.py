"""Robô da folha de Contagem (MG): o portal próprio da Prefeitura (maxnet.contagem.mg.gov.br, da Horus Casa de
Softwares) e a Câmara (cmc.mg.gov.br), que não publica a folha aberta.

Prefeitura — "Remuneração de Pessoal" em `PortalTransparenciaSm/remuFunc.html?chave=<chave>`, sem captcha nem login
(achado em 05/12/2026). A página lê duas URLs com GET:
- `src/generico.jsp?acao=carregaTela&chave=<chave>`: os anos (`comboAno`), os tipos de folha e o último mês
  publicado (`atualizacaoBanco`: ano e codmes);
- `src/remuFunc.jsp?acao=filtrarPesquisa&chave=<chave>&ano=AAAA&mes=M&tipoFolha=1`: `{"tabelaRelFunc": "<JSON>"}`,
  a folha inteira do mês (cerca de 19 mil linhas e 16 MB; não há filtro de cargo). Cada linha é uma lista: atualização,
  empresa, tipo de folha, matrícula, nome, admissão, vínculo, cargo, local, cargas horárias, desligamento, oito colunas
  de proventos, TOTAL PROVENTO (20), cinco de descontos, TOTAL DESCONTO (25) e SALÁRIO LÍQUIDO (26).
O tipo de folha 1 é a "Normal (Mensal)"; o 13º, a complementar e a rescisão ficam de fora. No mês em que tira férias,
o salário inteiro da pessoa sai na folha de Férias (tipo 40), e não na Normal (o prefeito em 10/2026: 39.936,48, o
mês mais o 1/3). Quem tem mandato e não está na folha Normal do mês entra pela linha da folha de Férias, com
"folha de férias (inclui o 1/3)" na situação. O cargo vem com o código antes
("CAG15A - Prefeito", "CAG14F - Vice Prefeito"): o robô tira o código. TOTAL PROVENTO vira o bruto e SALÁRIO LÍQUIDO o
líquido. A matrícula não é guardada.

Câmara — a "Folha de pagamento" do portal da Câmara (`transparencia/control_folha/`) só abre depois de o cidadão
informar nome completo, CPF e e-mail ("Acesso Controlado"), e o portal manda um código de 6 dígitos para o e-mail.
O robô usa a identidade autorizada do requerente (é o CPF dele; os dados vêm de `~/.config/orcamento-br/identidade.env`
e só entram no POST), lê o código pela API do Homerow e consulta a folha "Agente Público" (beneficiário 5), que na
Câmara tem só os vereadores. O relatório é um grid do ScriptCase, paginado; o robô percorre as páginas. O portal mostra
a remuneração líquida; o bruto não aparece. As linhas do 13º e da rescisão ficam de fora (o mês que só tem o 13º
conta como não publicado). O contracheque (`transparencia/folha/`) pede matrícula, CPF e data de
nascimento do servidor e não é usado.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
import urllib.request
from datetime import date

from ..comum import SemConsulta, mandato
from ._mensal import Sessao, percorrer

EMPRESAS = ("contagem",)
# A barreira do portal, para o índice de transparência verificada (comum.BARREIRAS): a Câmara pede nome, CPF e e-mail ("Acesso Controlado"); a Prefeitura é aberta.
BARREIRA = {"camara": "cpf"}
BASE = "https://maxnet.contagem.mg.gov.br/PortalTransparenciaSm/"
CHAVE = "9897b1e8e133e3e774e3b5afb0b47536"
TIPO_NORMAL = "1"
TIPO_FERIAS = "40"
_CODIGO = re.compile(r"^\S+\s+-\s+")


def chave(link: str) -> str:
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(link or "").query))
    return q.get("chave") or CHAVE


def cargo_sem_codigo(cargo: str) -> str:
    """"CAG15A - Prefeito" → "Prefeito"; "DAM-12 - DAM-12" → "DAM-12"."""
    return _CODIGO.sub("", str(cargo or "").strip(), count=1)


def ler_folha(corpo: bytes, tipo: str = TIPO_NORMAL) -> list[dict]:
    """A folha de um mês: {nome, cargo, bruto, liquido, situacao} de cada linha do tipo de folha pedido."""
    d = json.loads(corpo)
    tabela = d.get("tabelaRelFunc") or "[]"
    linhas = json.loads(tabela) if isinstance(tabela, str) else tabela
    out = []
    for r in linhas:
        if len(r) < 27 or not str(r[2]).strip().startswith(tipo + " "):
            continue
        out.append({"nome": r[4], "cargo": cargo_sem_codigo(r[7]), "bruto": r[20], "liquido": r[26],
                    "situacao": str(r[6] or "").strip()})
    return out


def juntar_ferias(normal: list[dict], ferias: list[dict]) -> list[dict]:
    """A folha Normal mais as linhas de Férias de quem tem mandato e não está na Normal do mês."""
    na_normal = {(r["nome"] or "").strip().upper() for r in normal if mandato(r["cargo"])}
    extra = [{**r, "situacao": f"{r['situacao']}; folha de férias (inclui o 1/3)".lstrip("; ")} for r in ferias
             if mandato(r["cargo"]) and (r["nome"] or "").strip().upper() not in na_normal]
    return normal + extra


# --- Câmara: identificação + grid do ScriptCase ---

CAMARA = "https://www.cmc.mg.gov.br/transparencia/control_folha/"
LER_GRID = """() => [...document.querySelectorAll('tr.scGridFieldOdd, tr.scGridFieldEven')].map(tr => {
  const g = n => { const e = tr.querySelector('[id^="id_sc_field_' + n + '_"]'); return e ? e.innerText.trim() : ''; };
  return {nome: g('fol_servidor'), cargo: g('fol_funcao') || g('fol_juridico'),
          situacao: [g('fol_folha'), g('fol_beneficiario')].filter(Boolean).join('; '),
          liquido: g('fol_liquido')};
}).filter(r => r.nome)"""


def _env(nome: str) -> str:
    return (os.environ.get(nome) or "").strip()


def _mensagens() -> list[dict]:
    base, chave = _env("HOMEROW_API_BASE").rstrip("/"), _env("HOMEROW_AGENT_KEY")
    if not base or not chave:
        raise SemConsulta("a Câmara de Contagem manda o código por e-mail; configure HOMEROW_API_BASE/HOMEROW_AGENT_KEY")
    req = urllib.request.Request(f"{base}/v1/agents/me/messages?unacked=0&limit=100",
                                 headers={"X-Api-Key": chave, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"{}").get("messages") or []


def _codigo_novo(antes: set[str], desde: float, tentativas: int = 60) -> str | None:
    for _ in range(tentativas):
        for m in reversed(_mensagens()):
            if m.get("id") in antes or "cmc.mg.gov.br" not in (m.get("from") or ""):
                continue
            try:
                veio = date.fromisoformat((m.get("receivedAt") or "")[:10]).toordinal()
                if veio < date.fromtimestamp(desde).toordinal():
                    continue
            except ValueError:
                pass
            nums = re.findall(r"\b(\d{4,8})\b", m.get("text") or "")
            if nums:
                return nums[-1]
        time.sleep(3)
    return None


def _autenticar(pg) -> None:
    nome, cpf, email = _env("REQUERENTE_NOME"), _env("REQUERENTE_CPF"), _env("REQUERENTE_EMAIL")
    if not (nome and cpf and email):
        raise SemConsulta("a Câmara de Contagem pede nome, CPF e e-mail de quem consulta (identidade.env)")
    antes = {m.get("id") for m in _mensagens()}
    t0 = time.time()
    pg.goto(CAMARA, wait_until="domcontentloaded", timeout=90000)
    pg.fill("#nome", nome)
    pg.fill("#cpf", cpf)
    pg.fill("#email", email)
    pg.click("#btnEnviar")
    pg.wait_for_timeout(2000)
    codigo = _codigo_novo(antes, t0)
    if not codigo:
        raise SemConsulta("a Câmara de Contagem enviou o código, mas ele não chegou à caixa do Homerow")
    pg.fill("input[name='codigo_verificador']", codigo)
    pg.click("button[name='btn_validar']")
    pg.wait_for_timeout(2500)
    if pg.locator("select[name='beneficiario']").count() == 0:
        raise SemConsulta("a Câmara de Contagem recusou a identificação (dados do requerente ou código)")


_FORA_DO_MES = re.compile(r"13|d[ée]cimo|rescis", re.I)


def so_do_mes(linhas: list[dict]) -> list[dict]:
    """Tira as linhas do 13º e da rescisão (a folha vem no começo de `situacao`, "13º Salário; Agente Político").
    Em 11/12/2026 dezembro só tinha o 13º, e o robô gravou o 13º como se fosse o salário do mês."""
    return [r for r in linhas if not _FORA_DO_MES.search(str(r.get("situacao") or "").split(";")[0])]


def _mes(pg, ano: int, mes: int) -> list[dict]:
    """A folha de "Agente Público" (beneficiário 5) do mês, página a página, como {nome, cargo, liquido, situacao}."""
    pg.goto(CAMARA, wait_until="domcontentloaded", timeout=90000)
    pg.select_option("select[name='beneficiario']", "5")
    pg.select_option("select[name='mes']", f"{mes:02d}")
    pg.select_option("select[name='ano']", str(ano))
    with pg.expect_navigation(timeout=90000):
        pg.click("button[name='btn_finalizar']")
    pg.wait_for_timeout(1000)
    if "grid_folha" not in pg.url:
        return []
    linhas = pg.evaluate(LER_GRID)
    for pagina in range(2, 61):
        link = pg.locator("a.scGridToolbarNav", has_text=re.compile(r"^%d$" % pagina))
        if link.count() == 0:
            break
        link.first.click()
        pg.wait_for_timeout(1500)
        linhas += pg.evaluate(LER_GRID)
    vistas, out = set(), []
    for r in linhas:
        chave_ = (r["nome"], r["cargo"], r["liquido"])
        if chave_ in vistas:
            continue
        vistas.add(chave_)
        out.append(r)
    return so_do_mes(out)


def _coletar_camara(orgao: dict, meses: int, hoje: date | None) -> tuple[list, dict]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        nav = pw.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled", "--no-sandbox"])
        pg = nav.new_page(locale="pt-BR")
        try:
            _autenticar(pg)
            return percorrer(orgao, EMPRESAS[0], CAMARA, meses, lambda a, m: _mes(pg, a, m), hoje=hoje)
        finally:
            nav.close()


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") == "camara":
        return _coletar_camara(orgao, meses, hoje)
    s = s or Sessao(pausa=1.0, tempo=240)
    k = chave(orgao.get("link", ""))
    tela = json.loads(s.texto(f"{BASE}src/generico.jsp?acao=carregaTela&chave={k}"))
    anos = {int(a["chave"]) for a in json.loads(tela.get("comboAno") or "[]")}
    atual = json.loads(tela.get("atualizacaoBanco") or "[{}]")[0]
    ultimo = (int(atual.get("ano") or 0), int(atual.get("codmes") or 0))
    if not anos or not ultimo[0]:
        raise SemConsulta("o portal da Prefeitura de Contagem não lista anos nem o último mês da folha")

    def folha(ano: int, mes: int, tipo: str) -> list[dict]:
        st, _, corpo = s.pedir(f"{BASE}src/remuFunc.jsp?acao=filtrarPesquisa&chave={k}&ano={ano}&mes={mes}"
                               f"&tipoFolha={tipo}")
        if st >= 400:
            raise ConnectionError(f"remuFunc.jsp {ano}-{mes:02d} tipo {tipo}: {st}")
        return ler_folha(corpo, tipo)

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in anos or (ano, mes) > ultimo:
            return []
        regs = folha(ano, mes, TIPO_NORMAL)
        return regs and juntar_ferias(regs, folha(ano, mes, TIPO_FERIAS))

    return percorrer(orgao, EMPRESAS[0], f"{BASE}remuFunc.html?chave={k}", meses, buscar, hoje=hoje)
