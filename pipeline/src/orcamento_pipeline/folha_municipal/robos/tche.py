"""Robô dos portais da transparência da Tche (GeneXus Java, `com.tche.transparencia`), de prefeituras e Câmaras do RS.

Visto em 06/12/2026 em Barra Funda, Sarandi, Balneário Pinhal, Coqueiros do Sul e outros: o portal fica num Tomcat do
município (`.../TransparenciaJavaEnvironment/` para a prefeitura, `.../TransparenciaJavaEnvironmentCM/` para a
Câmara) e a folha é a página `com.tche.transparencia.wfolha`. Sem captcha nem login.

A página vem vazia; a grade só se enche pelo AJAX do GeneXus (um POST `wfolha?gx-no-cache=...` com `GXEvent` cifrado
pela chave da página e os parâmetros `GXParm0...`), disparado quando se muda um filtro. Os parâmetros na URL
(`wfolha?2026,10,1,0,0`) não valem. Por isso o robô usa um Chromium headless (Playwright, do grupo opcional `atende`:
`uv run --extra atende ...`), como o `varzeagrande`:
1. abre a `wfolha` e escreve o Exercício (`vEXERCICIOANO`), o Mês (`vFOLHAMES`) e o Tipo da folha
   (`vFOLHAFOLHA` = 1, "Mensal");
2. sem filtro de cargo, vê se o mês tem folha ("Não houve movimentações para o período selecionado" = não publicado);
3. filtra o Cargo (`vFOLHACARGONOME`, que é por começo do nome: "PREFEIT" acha "PREFEITO", não "VICE-PREFEITO")
   por "PREFEIT" e "VICE" na prefeitura, e por "VEREAD", "PRESIDENT" e "EDIL" na Câmara, e lê a grade
   (`GridContainerTbl`) página a página.
A barra da grade diz o filtro aplicado ("Filtrando por Exercício (2026), Cargo (PREFEIT), Mês da folha de pagamento
(Outubro) e Tipo da folha (Mensal)"): o robô espera esse texto para saber que a grade é do pedido.

Colunas: Exercício, Mês, Matrícula, Nome do funcionário, Ente (Executivo/Legislativo), Departamento, Cargo, Vínculo,
Tipo da folha, Valor base, Valor bruto, Valor da previdência, Valor do Irf, Admissão... O bruto é o "Valor bruto"; o
portal não mostra o líquido (os outros descontos não aparecem), então o líquido fica vazio. Não há CPF.
Quando o mesmo ambiente serve aos dois órgãos, a coluna Ente separa a prefeitura ("Executivo") da Câmara
("Legislativo").
"""

from __future__ import annotations

import re

from ..comum import UA, SemConsulta, sem_acento
from ._mensal import num, percorrer

EMPRESAS = ("tche",)
PAGINA = "com.tche.transparencia.wfolha"
MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro"]
PROCURAS = {"prefeitura": ("PREFEIT", "VICE"), "camara": ("VEREAD", "PRESIDENT", "EDIL")}
OUTRO_ENTE = {"prefeitura": "LEGISLATIV", "camara": "EXECUTIV"}
VAZIO = "NAO HOUVE MOVIMENTACOES"
LER_GRADE = """() => {
  const t = document.getElementById('GridContainerTbl');
  const barra = (document.getElementById('GRIDPAGINATIONBARContainer') || {}).innerText || '';
  if (!t) return {cab: [], linhas: [], barra};
  const cab = [...t.querySelectorAll('thead th, tr:first-child th')].map(th => th.innerText.trim());
  const linhas = [...t.querySelectorAll('tbody tr')].map(tr => [...tr.children].map(td => td.innerText.trim()));
  return {cab, linhas, barra};
}"""
# Uma linha que só marca "o mês tem folha, mas nenhum cargo de mandato" (o `percorrer` não a guarda: não é mandato).
MES_SEM_MANDATO = {"nome": "-", "cargo": "(folha publicada sem cargo de mandato)", "bruto": None, "liquido": None}


def endereco(link: str) -> str:
    """O endereço da `wfolha` a partir de qualquer página do portal (`wtransparencia`, `wfolha`...)."""
    link = (link or "").strip()
    m = re.match(r"(https?://[^?#]+?/(?:servlet/)?com\.tche\.transparencia\.)\w+", link)
    if not m:
        raise SemConsulta(f"o link não é de um portal Tche (com.tche.transparencia): {link}")
    return m.group(1) + "wfolha"


def filtro_aplicado(barra: str, ano: int, mes: int, cargo: str) -> bool:
    """A barra da grade já mostra o filtro pedido?"""
    b = re.sub(r"\s+", " ", barra or "")
    if f"Exercício ({ano})" not in b or f"({MESES[mes - 1]})" not in b or "Tipo da folha (Mensal)" not in b:
        return False
    return f"Cargo ({cargo})" in b if cargo else "Cargo (" not in b


def paginas(barra: str) -> tuple[int, int]:
    """(página atual, total) de "Página 1 de 29"; (1, 0) se a grade está vazia."""
    m = re.search(r"P[áa]gina\s+(\d+)\s+de\s+(\d+)", barra or "")
    return (int(m.group(1)), int(m.group(2))) if m else (1, 0)


def registros(grade: dict, orgao: str) -> list[dict]:
    """As linhas da grade como {nome, cargo, bruto, liquido, situacao}, pelos títulos; sem as do outro ente."""
    cab = [sem_acento(c).strip() for c in (grade or {}).get("cab") or []]

    def col(*nomes):
        return next((i for i, c in enumerate(cab) if any(c.startswith(n) for n in nomes)), None)

    i_nome, i_cargo = col("NOME DO FUNC", "NOME"), col("CARGO")
    i_ente = cab.index("ENTE") if "ENTE" in cab else None   # "Ente:" (sem o nome) é o código do ente
    i_bruto, i_vinc = col("VALOR BRUTO"), col("VINCULO")
    if i_nome is None or i_cargo is None or i_bruto is None:
        if (grade or {}).get("linhas"):
            raise SemConsulta(f"a grade da folha não tem nome, cargo e valor bruto: {cab}")
        return []
    out = []
    for ln in grade.get("linhas") or []:
        if len(ln) <= max(i_nome, i_cargo, i_bruto):
            continue
        if i_ente is not None and OUTRO_ENTE[orgao] in sem_acento(ln[i_ente]):
            continue
        out.append({"nome": ln[i_nome], "cargo": ln[i_cargo], "bruto": num(ln[i_bruto]), "liquido": None,
                    "situacao": ln[i_vinc] if i_vinc is not None and i_vinc < len(ln) else ""})
    return out


def juntar(regs: list[dict]) -> list[dict]:
    """Uma linha por pessoa e cargo no mês: soma os pagamentos repetidos da folha mensal."""
    out: dict[tuple[str, str], dict] = {}
    for r in regs:
        k = (re.sub(r"\s+", " ", r["nome"]).strip(), re.sub(r"\s+", " ", r["cargo"]).strip())
        if k not in out:
            out[k] = dict(r)
            continue
        a = out[k]
        a["bruto"] = None if a["bruto"] is None or r["bruto"] is None else round(a["bruto"] + r["bruto"], 2)
        a["situacao"] = (a["situacao"].split(";")[0] + "; pagamentos do mês somados").strip("; ")
    return list(out.values())


class Portal:
    """A `wfolha` aberta num Chromium headless."""

    def __init__(self, url: str, tempo_ms: int = 90_000):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as e:   # o grupo opcional não foi instalado
            raise SemConsulta("o robô tche precisa do Playwright: uv run --extra atende ...") from e
        self.url = url
        self._pw = sync_playwright().start()
        self._nav = self._pw.chromium.launch(headless=True)
        self.pagina = self._nav.new_page(user_agent=UA, ignore_https_errors=True)
        self.pagina.set_default_timeout(tempo_ms)
        self.pagina.goto(url, wait_until="networkidle")
        if not self.pagina.query_selector("#vFOLHACARGONOME"):
            raise SemConsulta(f"{url} não tem a consulta da folha (campo Cargo)")

    def _aplicar(self, ano: int, mes: int, cargo: str) -> dict:
        p = self.pagina
        p.fill("#vEXERCICIOANO", str(ano))
        p.select_option("#vFOLHAMES", str(mes))
        p.select_option("#vFOLHAFOLHA", "1")
        p.fill("#vFOLHACARGONOME", cargo)
        p.press("#vFOLHACARGONOME", "Tab")
        p.wait_for_function(
            """([ano, mes, cargo]) => {
                const b = ((document.getElementById('GRIDPAGINATIONBARContainer') || {}).innerText || '').replace(/\\s+/g, ' ');
                if (!b.includes('Exercício (' + ano + ')') || !b.includes('(' + mes + ')')) return false;
                return cargo ? b.includes('Cargo (' + cargo + ')') : !b.includes('Cargo (');
            }""", arg=[str(ano), MESES[mes - 1], cargo])
        p.wait_for_load_state("networkidle")
        return p.evaluate(LER_GRADE)

    def _todas(self, grade: dict, orgao: str) -> list[dict]:
        out = registros(grade, orgao)
        atual, total = paginas(grade["barra"])
        while atual < total:
            self.pagina.locator("#GRIDPAGINATIONBARContainer a", has_text=re.compile(r"^\s*Seg\s*$")).first.click()
            self.pagina.wait_for_function(
                "(n) => ((document.getElementById('GRIDPAGINATIONBARContainer') || {}).innerText || '')"
                ".replace(/\\s+/g, ' ').includes('Página ' + n + ' de')", arg=atual + 1)
            self.pagina.wait_for_load_state("networkidle")
            grade = self.pagina.evaluate(LER_GRADE)
            out += registros(grade, orgao)
            atual, total = paginas(grade["barra"])
        return out

    def mes(self, ano: int, mes: int, orgao: str) -> list[dict]:
        grade = self._aplicar(ano, mes, "")
        if not grade["linhas"] or VAZIO in sem_acento(grade["barra"]) or paginas(grade["barra"])[1] == 0:
            return []
        regs = []
        for cargo in PROCURAS[orgao]:
            regs += self._todas(self._aplicar(ano, mes, cargo), orgao)
        return juntar(regs) or [MES_SEM_MANDATO]

    def fechar(self) -> None:
        self._nav.close()
        self._pw.stop()


def coletar(orgao: dict, meses: int, portal: Portal | None = None) -> tuple[list, dict]:
    url = endereco(orgao.get("link", ""))
    p = portal or Portal(url)
    try:
        return percorrer(orgao, orgao.get("empresa") or EMPRESAS[0], url, meses,
                         lambda a, m: p.mes(a, m, orgao["orgao"]))
    finally:
        if portal is None:
            p.fechar()
