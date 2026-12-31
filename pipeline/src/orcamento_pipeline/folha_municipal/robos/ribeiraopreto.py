"""Robô da Prefeitura de Ribeirão Preto (SP): a consulta de remuneração do site tem captcha (Cloudflare Turnstile).

Visto em 05/12/2026 e refeito em 12/12/2026:
- www.ribeiraopreto.sp.gov.br/administracao/quadro-funcional-salarios-completo (o link do PNTP) é um formulário JSF
  (PrimeFaces) com empresa, secretaria, local, cargo, vínculo, nome, mês e ano. O botão de busca só responde com o
  Cloudflare Turnstile resolvido: sem token o servidor devolve "Captcha não informado. Por favor, tente novamente."
- A página irmã sem captcha (.../quadro-funcional-salarios, só empresa e nome) acha o nome no autocompletar, mas
  responde "Nenhum funcionário encontrado" para qualquer pessoa, até para o prefeito.
- Com o Turnstile resolvido (CapSolver `AntiTurnstileTaskProxyLess`) e o token posto no campo `cf-turnstile-response`
  do formulário, a busca devolve a tabela (Nome, Tipo de vínculo, Função 1, Função 2, Secretaria, Local, Referência,
  Remuneração Bruta, Total de Descontos, Valor Líquido). O cargo do mandato aparece em "Função 1" ou "Função 2".
- Em out/2026 o prefeito está na folha (CARGO ELETIVO) e a vice não aparece (a busca por VICE-PREFEITO volta vazia).
  Os "AGENTE POLITICO" da folha são secretários, não eleitos.

O robô abre a página num Chromium local (Playwright), resolve um Turnstile novo a cada busca (o token é de uso
único e o formulário é re-renderizado a cada AJAX), seleciona o cargo/mês, clica na busca e lê a tabela da resposta.
Só os cargos de mandato entram. O CPF não aparece nesta consulta.

A Câmara de Ribeirão Preto publica a folha noutro servidor (transparencia.camararibeiraopreto.sp.gov.br/vencimentos/,
num iframe de www.camararibeiraopreto.sp.gov.br/consulta-remuneracao), que estava fora do ar (sem resposta na porta
443) em 05/12/2026; a Câmara não está ligada a este robô.

Revisto em 14/12/2026 (segunda, ~19h30 de Brasília): todos os servidores próprios da Câmara (177.74.191.x e
177.91.63.x: transparencia., transparencia.servicos., publico., legislativo., plenario., agenda.) não respondem na
porta 443, nem daqui nem de outra rede de fora do Brasil; pode ser bloqueio a quem acessa de fora. O portal Betha da
Câmara (transparencia.betha.cloud/#/NWABC_zThx6uYB0XNmLHJg==) só tem dados de mai-dez/2022 e não tem folha. As despesas
desde 2023 ficam no portal da Prefeitura (detalhamento-despesas?unidade_gestora=1), com o mesmo Turnstile. A consulta
desta tela tem a empresa "CMRP - Câmara Municipal de Ribeirão Preto": escolhida ela, o formulário fica só com nome,
mês, ano e tipo de folha (sem cargo) e o Turnstile continua. Ligar a Câmara aqui seria resolver um Turnstile por mês,
buscando com o nome em branco: decisão do usuário, ainda não tomada.
"""

from __future__ import annotations

import os
import re
from datetime import date

from ..comum import Linha, SemConsulta, mandato

EMPRESAS = ("ribeiraopreto",)
# A barreira do portal, para o índice de transparência verificada (comum.BARREIRAS): Cloudflare Turnstile na consulta.
BARREIRA = "captcha"
LINK = "https://www.ribeiraopreto.sp.gov.br/administracao/quadro-funcional-salarios-completo"
SITEKEY = "0x4AAAAAAB7KxngfLBxIiUpv"   # o Turnstile da tela (12/12/2026)
FOLGA = 4                              # meses vazios aceitos além dos pedidos
CARGOS = {"prefeitura": ("PREFEITO(A) MUNICIPAL", "VICE-PREFEITO"), "camara": ("VEREADOR",)}


def _num(v) -> float | None:
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v or "").replace("R$", "").replace("\xa0", "").strip()
    if not s:
        return None
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def _tabela(pagina: str) -> list[dict]:
    """As linhas da tabela da busca: nome, cargo, bruto e líquido (o CPF não existe aqui)."""
    for tabela in re.findall(r"<table.*?</table>", pagina, re.S | re.I):
        if "Remunera" not in tabela or "Valor L" not in tabela:
            continue
        cabecalhos = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)).strip()
                      for h in re.findall(r"<th[^>]*>(.*?)</th>", tabela, re.S)]
        if not any("Remunera" in h for h in cabecalhos):
            continue
        col = {}
        for i, h in enumerate(cabecalhos):
            if h == "Nome":
                col["nome"] = i
            elif h.startswith("Remunera"):
                col["bruto"] = i
            elif h.startswith("Valor L"):
                col["liquido"] = i
            elif h in ("Função 1", "Função 2"):
                col[h] = i
        if "nome" not in col or "bruto" not in col:
            continue
        out = []
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", tabela, re.S):
            cel = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", x)).strip()
                   for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
            if len(cel) <= col["bruto"] or not cel[col["nome"]]:
                continue
            cargos = [cel[col[k]] for k in ("Função 1", "Função 2") if k in col and cel[col[k]]]
            cargo = next((c for c in cargos if mandato(c)), cargos[-1] if cargos else "")
            out.append({"nome": cel[col["nome"]], "cargo": cargo,
                        "bruto": _num(cel[col["bruto"]]),
                        "liquido": _num(cel[col["liquido"]]) if "liquido" in col and len(cel) > col["liquido"]
                        else None})
        return out
    return []


def _selecionar(pg, seletor: str, texto: str) -> bool:
    opcoes = pg.eval_on_selector_all(
        f"{seletor} option", "els => els.map(o => ({v: o.value, t: (o.textContent || '').trim().toUpperCase()}))")
    alvo = texto.upper()
    valor = next((o["v"] for o in opcoes if o["t"] == alvo), None)
    if valor is None:
        valor = next((o["v"] for o in opcoes if o["v"] and alvo in o["t"]), None)
    if valor is None:
        return False
    pg.select_option(seletor, valor)
    return True


class _Consulta:
    def __init__(self, pagina):
        self.pg = pagina
        self.chave = os.environ.get("CAPSOLVER_API_KEY", "").strip()

    def preparar(self) -> None:
        self.pg.goto(LINK, wait_until="domcontentloaded", timeout=120_000)
        self.pg.wait_for_selector("#formfiltro\\:comboCargo", timeout=60_000)
        self.pg.wait_for_timeout(1500)

    def buscar(self, cargo: str, ano: int, mes: int) -> list[dict]:
        """Um mês/cargo: resolve um Turnstile novo, põe o token no formulário e lê a tabela da resposta."""
        from . import ipm
        for _ in range(2):
            token = ipm._resolver(self.chave, LINK, SITEKEY, "", prazo=180)
            self.pg.evaluate("(t) => { document.querySelectorAll('input[name=\"cf-turnstile-response\"]')"
                             ".forEach(e => e.value = t); }", token)
            if not _selecionar(self.pg, "#formfiltro\\:comboCargo", cargo):
                return []
            _selecionar(self.pg, "#formfiltro\\:comboVinculo", "TODOS")
            self.pg.select_option("#formfiltro\\:mes", str(mes))
            self.pg.fill("#formfiltro\\:ano", str(ano))
            with self.pg.expect_response(
                    lambda r: r.request.method == "POST" and "quadroFuncionalSalariosCompleto.xhtml" in r.url,
                    timeout=90_000) as espera:
                self.pg.click("#formfiltro\\:j_idt116")
            resposta = espera.value.text()
            if re.search(r"Captcha n[ãa]o informado|captcha.{0,40}inv[áa]lid", resposta, re.I):
                continue
            return _tabela(resposta)
        return []


def coletar(orgao: dict, meses: int) -> tuple[list[Linha], dict]:
    if orgao.get("orgao") == "camara":
        raise SemConsulta("o portal de vencimentos da Câmara de Ribeirão Preto não respondia em 05/12 e 14/12/2026; "
                          "a folha da CMRP nesta tela pede o mesmo Turnstile")
    if not os.environ.get("CAPSOLVER_API_KEY", "").strip():
        raise SemConsulta("a consulta de remuneração de Ribeirão Preto pede Cloudflare Turnstile; defina "
                          "CAPSOLVER_API_KEY (o robô abre um Chromium local)")
    try:
        from playwright.sync_api import sync_playwright   # grupo opcional `atende`
    except ImportError as erro:
        raise SemConsulta("a consulta de Ribeirão Preto exige navegador (grupo opcional `atende`)") from erro

    hoje = date.today()
    coletado_em = hoje.isoformat()
    out: list[Linha] = []
    publicados: list[tuple[int, int]] = []
    vistos: set[tuple[int, int, str, str]] = set()
    cargos: set[str] = set()
    with sync_playwright() as pw:
        navegador = pw.chromium.launch(
            headless=True, args=["--disable-blink-features=AutomationControlled", "--no-sandbox"])
        pg = navegador.new_page()
        try:
            consulta = _Consulta(pg)
            consulta.preparar()
            for i in range(max(1, meses) + FOLGA):
                if len(publicados) >= meses:
                    break
                n = hoje.year * 12 + hoje.month - 1 - i
                ano, mes = n // 12, n % 12 + 1
                do_mes = []
                for termo in CARGOS["prefeitura"]:
                    for r in consulta.buscar(termo, ano, mes):
                        m = mandato(r["cargo"])
                        chave = (ano, mes, r["nome"], r["cargo"])
                        if not m or chave in vistos:
                            continue
                        vistos.add(chave)
                        cargos.add(r["cargo"])
                        do_mes.append((m, r))
                if not do_mes:
                    continue
                publicados.append((ano, mes))
                for m, r in do_mes:
                    out.append(Linha(
                        ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                        municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=EMPRESAS[0], mandato=m,
                        nome=r["nome"], cargo=r["cargo"], competencia=f"{ano}-{mes:02d}",
                        bruto=r["bruto"], liquido=r["liquido"], situacao="", fonte=LINK, coletado_em=coletado_em))
        finally:
            navegador.close()
    if not publicados:
        raise SemConsulta("a consulta de remuneração de Ribeirão Preto não devolveu nenhum mês publicado")
    ultimo = max(publicados)
    resumo = {"consulta": f"{LINK} (Cloudflare Turnstile via CapSolver; Chromium local)",
              "ultimo_mes": f"{ultimo[0]}-{ultimo[1]:02d}", "meses_publicados": len(publicados),
              "cargos": "; ".join(sorted(cargos))}
    return out, resumo
