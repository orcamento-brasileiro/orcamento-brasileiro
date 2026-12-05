"""Robô do portal antigo da Abaco (GeneXus) da Prefeitura de Várzea Grande (MT):
vg.abaco.com.br/transparencia/servlet/wmservidores?0 (o link "Servidores" de www.varzeagrande.mt.gov.br/transparencia).

Sem captcha nem login, mas a busca só funciona pelo JavaScript da página: o botão "Buscar" manda um POST AJAX do
GeneXus (`wmservidores?<parâmetros cifrados com a chave da página>,gx-no-cache=...`, com AJAX_SECURITY_TOKEN e
X-GXAUTH-TOKEN) e o POST comum do formulário fica sem resposta. Por isso o robô usa um Chromium headless
(Playwright, do grupo opcional `atende`: `uv run --extra atende ...`):
1. abre a página;
2. para cada mês escolhe Tipo = "Eletivo" (W0044vFILTROSITFUNCIONAL = 5), o ano e o mês e clica em "Buscar";
3. lê a grade `W0044Grid1ContainerTbl` (Ano/Mês, Matrícula, Nome, Cargo, Tipo, Situação, Lotação, Vencimentos,
   Bruto, Previdência, Desconto, IRRF, Líquido), página a página.
Ficam as linhas de cargo de mandato ("PREFEITO", "VICE-PREFEITO"). O bruto e o líquido são os da grade. Em 12/2025
e 01/2026 a prefeita tem dois pagamentos no mês na mesma matrícula (o subsídio e R$ 20.000,00 sem vencimento nem
desconto); de 02/2026 em diante o portal mostra os dois numa linha só (bruto R$ 38.576,09). Para valer a regra de uma
linha por pessoa e mês, as linhas da mesma pessoa e cargo no mês são somadas (`juntar`). Não há CPF.
O robô `abaco` é do portal novo (REST) da Abaco; este portal antigo não tem aquela API. A Câmara de Várzea Grande é
da Fiorilli.
"""

from __future__ import annotations

from ..comum import UA, SemConsulta, sem_acento
from ._mensal import num, percorrer

EMPRESAS = ("varzeagrande",)
URL = "https://vg.abaco.com.br/transparencia/servlet/wmservidores?0"
ELETIVO = "5"
LER_GRADE = """() => {
  const t = document.getElementById('W0044Grid1ContainerTbl');
  if (!t) return {cab: [], linhas: []};
  const cab = [...t.querySelectorAll('th')].map(th => th.innerText.trim());
  const linhas = [...t.querySelectorAll('tbody tr')].map(tr => [...tr.children].map(td => td.innerText.trim()));
  return {cab, linhas, paginas: (document.getElementById('W0044vNPAGINAS') || {}).value || '1'};
}"""


def registros(grade: dict) -> list[dict]:
    """As linhas da grade como {nome, cargo, bruto, liquido, situacao, ano_mes}, pelos títulos das colunas."""
    cab = [sem_acento(c).strip() for c in (grade or {}).get("cab") or []]
    i = {c: k for k, c in enumerate(cab)}
    precisa = ("NOME", "CARGO", "BRUTO", "LIQUIDO", "ANO/MES")
    if not all(c in i for c in precisa):
        return []
    out = []
    for linha in (grade or {}).get("linhas") or []:
        if len(linha) < len(cab) or not linha[i["NOME"]].strip():
            continue
        out.append({"nome": linha[i["NOME"]], "cargo": linha[i["CARGO"]], "bruto": linha[i["BRUTO"]],
                    "liquido": linha[i["LIQUIDO"]], "situacao": linha[i["SITUACAO"]] if "SITUACAO" in i else "",
                    "ano_mes": linha[i["ANO/MES"]]})
    return out


def juntar(regs: list[dict]) -> list[dict]:
    """Soma o bruto e o líquido das linhas da mesma pessoa e cargo (vários pagamentos no mesmo mês)."""
    out: dict[tuple[str, str], dict] = {}
    for r in regs:
        k = (r["nome"].strip(), r["cargo"].strip())
        if k not in out:
            out[k] = dict(r, bruto=num(r["bruto"]), liquido=num(r["liquido"]))
            continue
        a = out[k]
        for c in ("bruto", "liquido"):
            v = num(r[c])
            a[c] = None if a[c] is None or v is None else round(a[c] + v, 2)
        a["situacao"] = (a["situacao"].split(";")[0] + "; pagamentos do mês somados").strip("; ")
    return list(out.values())


class Portal:
    """A página aberta num Chromium headless."""

    def __init__(self, tempo_ms: int = 90_000):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as e:   # o grupo opcional não foi instalado
            raise SemConsulta("o robô varzeagrande precisa do Playwright: uv run --extra atende ...") from e
        self._pw = sync_playwright().start()
        self._nav = self._pw.chromium.launch(headless=True)
        self.pagina = self._nav.new_page(user_agent=UA)
        self.pagina.set_default_timeout(tempo_ms)
        self.pagina.goto(URL, wait_until="networkidle")

    def _esperar(self, acao) -> None:
        with self.pagina.expect_response(lambda r: "wmservidores?" in r.url and r.request.method == "POST"):
            acao()
        self.pagina.wait_for_load_state("networkidle")

    def mes(self, ano: int, mes: int) -> list[dict]:
        p = self.pagina
        p.select_option("#W0044vFILTROSITFUNCIONAL", ELETIVO)
        p.select_option("#W0044vFILTROANO", str(ano))
        p.select_option("#W0044vFILTROMES", str(mes))
        self._esperar(lambda: p.click("#W0044BTNBUSCAR1"))
        grade = p.evaluate(LER_GRADE)
        out = registros(grade)
        for _ in range(int(grade.get("paginas") or 1) - 1):   # mais de 10 eletivos no mês: as outras páginas
            self._esperar(lambda: p.click("#W0044vIMGPROXIMO"))
            out += registros(p.evaluate(LER_GRADE))
        return juntar([r for r in out if r["ano_mes"] == f"{ano}/{mes}"])

    def fechar(self) -> None:
        self._nav.close()
        self._pw.stop()


def coletar(orgao: dict, meses: int, portal: Portal | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Abaco de Várzea Grande é da Prefeitura; a Câmara é da Fiorilli")
    p = portal or Portal()
    try:
        return percorrer(orgao, "varzeagrande", URL, meses, p.mes)
    finally:
        if portal is None:
            p.fechar()
