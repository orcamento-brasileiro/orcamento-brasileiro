"""A consulta de servidores do GCASP lida na tela, para os portais em que o CSV não traz valor. Não é um robô.

Visto em 06/12/2026 na Câmara de Andradina: o CSV (`prgeracsvrh.aspx`) só tem matrícula, nome, organograma, função,
vínculo e horas, mas a grade de `resultado-recursoshumanos` mostra Salário Bruto, Desconto Total e Salário Líquido.
O filtro e a grade só andam pelo AJAX do GeneXus, então isto usa um Chromium headless (Playwright, do grupo opcional
`atende`: `uv run --extra atende ...`):
1. `filtros-recursoshumanos`: o Exercício é o `<select id="vEXERCICIO_MPAGE">` do topo; o Mês e a Função são combos
   DVelop (`#W0012COMBO_MESContainer`, `#W0012COMBO_FUNCAOContainer`), com uma opção `<a dsc="NOVEMBRO">` por item.
   O combo do Mês só lista os meses publicados do exercício (e o "13º SALÁRIO", que fica de fora);
   As opções dos combos só entram na página quando o combo é aberto.
2. escolhe o mês e cada função de mandato (`comum.mandato`: "VEREADOR", "PRESIDENTE DA CAMARA", "PREFEITO
   MUNICIPAL"...) e clica em Confirmar (`#W0012BTNENTER`);
3. espera a grade se encher (por AJAX, ~1 s depois da página) e lê `GridContainerTbl` (5 linhas por página; "Seg" passa a página, "Página 1 de 3" diz o total).
Portal sem o combo Função (Câmaras de Pereiras e Tupi Paulista, 06/12/2026): a grade não tem cargo, só Matrícula,
Nome (escondido em janela estreita), Organograma, Vínculo, Proventos e Descontos. O robô lê a grade inteira do mês (sem
filtro) e fica com as linhas cujo nome é igual, sem acento, ao de um eleito de 2024 do órgão (TSE); o cargo gravado diz
de onde veio ("VEREADOR (pelo nome, TSE 2024)"). Quem a folha escreve diferente do TSE fica de fora.
As linhas voltam como as do CSV (os títulos sem acento e em maiúsculas: NOME, FUNCAO, VINCULO, SALARIO BRUTO...), para
o `gcasp.para_percorrer`. Não há CPF na grade.
"""

from __future__ import annotations

import re

from ..comum import UA, SemConsulta, mandato, sem_acento, so_letras

FILTROS = "/filtros-recursoshumanos"
MESES = ["JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
LER_GRADE = """() => {
  const t = document.getElementById('GridContainerTbl');
  const barra = (document.getElementById('GRIDPAGINATIONBARContainer') || {}).innerText || '';
  if (!t) return {linhas: [], barra};
  return {linhas: [...t.rows].map(r => [...r.cells].map(c => c.innerText.trim())), barra};
}"""
GRADE_PRONTA = """() => {
  const t = document.getElementById('GridContainerTbl'), b = document.getElementById('GRIDPAGINATIONBARContainer');
  return (t && t.rows.length > 1) || (b && b.innerText.trim().length > 0);
}"""
OPCOES = "(sel) => [...document.querySelectorAll(sel + ' a[dsc]')].map(a => a.getAttribute('dsc'))"
_APOSENTADO = re.compile(r"APOSENTAD|PENSION|INATIV")
VOLTA = re.compile(r"/(?:resultado-recursoshumanos|home)(?:[/?#]|$)")   # o resultado, ou a página inicial


def titulo(c: str) -> str:
    return re.sub(r"[\s.]+$", "", re.sub(r"\s+", " ", sem_acento(c))).strip()


def grade_em_linhas(linhas: list[list[str]]) -> list[dict]:
    """[{título: valor}] da grade: a 1ª linha é o título; as colunas sem título (escondidas) e as linhas vazias saem."""
    if not linhas:
        return []
    cab = [titulo(c) for c in linhas[0]]
    out = []
    for ln in linhas[1:]:
        if not any(x.strip() for x in ln):
            continue
        out.append({c: v.strip() for c, v in zip(cab, ln) if c})
    return out


def paginas(barra: str) -> tuple[int, int]:
    m = re.search(r"P[áa]gina\s+(\d+)\s+de\s+(\d+)", barra or "")
    return (int(m.group(1)), int(m.group(2))) if m else (1, 1)


def eleitos_na_grade(linhas: list[dict], eleitos: dict[str, str]) -> list[dict]:
    """As linhas da grade cujo NOME é igual, sem acento, ao de um eleito ({so_letras(nome): cargo}), com a FUNCAO do
    eleito. Mês sem nenhum: uma linha só com a marca, para o mês contar como publicado."""
    if linhas and "NOME" not in linhas[0]:
        raise SemConsulta("a grade da consulta de servidores não mostra a função nem o nome")
    out = [{**ln, "FUNCAO": eleitos[so_letras(ln["NOME"])]} for ln in linhas if so_letras(ln.get("NOME", "")) in eleitos]
    return out or [{"NOME": "-", "FUNCAO": "(mês publicado; nenhum nome de eleito de 2024 na grade)"}]


def funcoes_de_mandato(opcoes: list[str], quero: set[str]) -> list[str]:
    return [f for f in opcoes if mandato(f) in quero and not _APOSENTADO.search(sem_acento(f))]


class Tela:
    """A consulta de servidores de um portal GCASP num Chromium headless."""

    def __init__(self, base: str, tempo_ms: int = 90_000):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as e:   # o grupo opcional não foi instalado
            raise SemConsulta("o CSV do portal GCASP não traz valor, e ler a tela precisa do Playwright: "
                              "uv run --extra atende ...") from e
        self.base = base
        self._pw = sync_playwright().start()
        self._nav = self._pw.chromium.launch(headless=True)
        self.pagina = self._nav.new_page(user_agent=UA)
        self.pagina.set_default_timeout(tempo_ms)
        self._opcoes: dict[int, tuple[list[str], list[str]]] = {}

    def _filtros(self, ano: int) -> None:
        p = self.pagina
        p.goto(self.base + FILTROS, wait_until="networkidle")
        if p.query_selector("#vEXERCICIO_MPAGE") is None or p.query_selector("#W0012BTNENTER") is None:
            raise SemConsulta(f"{self.base}{FILTROS} não tem o filtro de servidores do GCASP")
        if p.eval_on_selector("#vEXERCICIO_MPAGE", "e => e.value") != str(ano):
            if str(ano) not in p.eval_on_selector_all("#vEXERCICIO_MPAGE option", "os => os.map(o => o.value)"):
                return
            p.select_option("#vEXERCICIO_MPAGE", str(ano))
            p.wait_for_load_state("networkidle")
            p.wait_for_function("(a) => document.getElementById('vEXERCICIO_MPAGE').value == a", arg=str(ano))
            p.wait_for_timeout(500)

    def opcoes(self, ano: int) -> tuple[list[str], list[str]]:
        """(meses publicados, funções) do exercício; [] para o combo que o portal não tem."""
        if ano not in self._opcoes:
            self._filtros(ano)
            self._opcoes[ano] = tuple(self._lista(c) if self.pagina.query_selector(
                f"#W0012COMBO_{c}Container_btnGroupDrop") else [] for c in ("MES", "FUNCAO"))
        return self._opcoes[ano]

    def _lista(self, combo: str) -> list[str]:
        """As opções de um combo: só aparecem na página depois de abrir o combo."""
        p = self.pagina
        p.click(f"#W0012COMBO_{combo}Container_btnGroupDrop")
        p.wait_for_selector(f"#W0012COMBO_{combo}Container a[dsc]", state="attached")
        out = p.evaluate(OPCOES, f"#W0012COMBO_{combo}Container")
        p.click(f"#W0012COMBO_{combo}Container_btnGroupDrop")   # fecha
        return out

    def _escolher(self, combo: str, dsc: str) -> None:
        p = self.pagina
        p.click(f"#W0012COMBO_{combo}Container_btnGroupDrop")
        p.click(f'#W0012COMBO_{combo}Container a[dsc="{dsc}"]')
        p.wait_for_load_state("networkidle")

    def _grade(self) -> list[dict]:
        """A grade do resultado, página a página. Ela se enche por AJAX ~1 s depois de a página carregar: espera a
        grade ter linhas ou a barra de páginas ter texto (até 20 s; sem isso, lê o que houver)."""
        p = self.pagina
        try:
            p.wait_for_function(GRADE_PRONTA, timeout=20_000)
        except Exception:   # noqa: BLE001  (TimeoutError do Playwright: grade vazia)
            pass
        p.wait_for_timeout(300)
        g = p.evaluate(LER_GRADE)
        out = grade_em_linhas(g["linhas"])
        atual, total = paginas(g["barra"])
        while atual < total:
            p.locator("#GRIDPAGINATIONBARContainer a", has_text=re.compile(r"^\s*Seg\s*$")).first.click()
            p.wait_for_function(
                "(n) => ((document.getElementById('GRIDPAGINATIONBARContainer') || {}).innerText || '')"
                ".replace(/\\s+/g, ' ').includes('Página ' + n + ' de')", arg=atual + 1)
            p.wait_for_load_state("networkidle")
            g = p.evaluate(LER_GRADE)
            out += grade_em_linhas(g["linhas"])
            atual, total = paginas(g["barra"])
        return out

    def folha(self, ano: int, mes: int, quero: set[str], eleitos=None) -> list[dict]:
        """As linhas das funções de mandato no mês; [] se o mês não foi publicado. Mês publicado sem nenhuma função de
        mandato: uma linha só com a marca, para o mês contar como publicado. Sem o combo Função, a grade inteira do mês
        e só os nomes dos eleitos (`eleitos()` dá {so_letras(nome): cargo}; só é chamado nesse caso)."""
        meses, funcoes = self.opcoes(ano)
        nome_mes = MESES[mes - 1]
        if nome_mes not in meses:
            return []
        if not funcoes:
            return eleitos_na_grade(self._consulta(ano, nome_mes), eleitos() if eleitos else {})
        alvo = funcoes_de_mandato(funcoes, quero)
        if not alvo:
            return [{"NOME": "-", "FUNCAO": "(mês publicado, sem função de mandato no filtro)"}]
        out = []
        for f in alvo:
            out += self._consulta(ano, nome_mes, "FUNCAO", f)
        return out

    def _consulta(self, ano: int, nome_mes: str, combo: str | None = None, valor: str = "") -> list[dict]:
        """A grade do mês, com um valor escolhido num combo (a Função) ou sem filtro."""
        self._filtros(ano)
        self._escolher("MES", nome_mes)
        if combo:
            self._escolher(combo, valor)
        self.pagina.click("#W0012BTNENTER")
        # a Câmara de Rafard (06/12/2026) volta para /home ao confirmar, também no navegador: é falha do portal
        self.pagina.wait_for_url(VOLTA)
        if "resultado-recursoshumanos" not in self.pagina.url:
            raise ConnectionError(f"{self.base}: ao confirmar a consulta de servidores, o portal volta para a "
                                  f"página inicial em vez de mostrar o resultado (também no navegador)")
        self.pagina.wait_for_load_state("networkidle")
        return self._grade()

    def fechar(self) -> None:
        self._nav.close()
        self._pw.stop()
