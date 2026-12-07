"""Robô do SIGEP da CTS Sistemas (Ceará), visto em 07/12/2026 na Câmara de Itatira (CE):
`ctssistemas-ce.com.br/SIGEP/transparencia<codesc>.asp`, em que `codesc` (três dígitos, 024 = Câmara de Itatira) escolhe
a entidade. O `codesc` vem do link do órgão.

Sem captcha nem login. O botão "AGENTES PÚBLICOS" abre `/SIGEP/mostra_servidor.asp`, por GET, com uma tabela por
exercício. O robô pede, para cada ano:
- `mostra_servidor.asp?codesc=<c>&ano_let=<ano>&ano=<ano>&opcrel=VALORES` ("Valores recebidos pelos servidores no
  exercício"): uma linha por pessoa, com o nome e um valor por mês, de janeiro a dezembro;
- `mostra_servidor.asp?codesc=<c>&ano_let=<ano>&ano=<ano>&opcrel=` ("Relação dos servidores"): nome, admissão,
  vínculo, remuneração mensal, departamento, setor, cargo e situação. Daqui saem o cargo e o vínculo, juntados à
  primeira tabela pelo nome.
A opção `opcrel=DADOS` ("Com todos os Dados") mostra endereço e nome da mãe: o robô não a pede.

Bruto ou líquido: o portal não diz. Os valores mensais batem com a "Remuneração Mensal" do cadastro e são redondos
(R$ 10.000,00 do vereador, R$ 1.621,00 = salário mínimo de 2026 do comissionado), o que não aconteceria depois do
desconto da previdência: o valor vai como bruto, e o líquido fica vazio.

Um mês só conta como publicado se alguém da tabela tem valor nele: os meses com 0,00 para todos (em 12/2026, de agosto
a dezembro) ainda não saíram. A pessoa com 0,00 num mês publicado (afastada, ou que ainda não tinha entrado) fica fora
daquele mês.
"""

from __future__ import annotations

import html as html_mod
import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("outra:ctssistemas-ce.com.br",)
EMPRESA = "ctssistemas"
BASE = "http://ctssistemas-ce.com.br/SIGEP/mostra_servidor.asp"
_TR = re.compile(r"<tr[^>]*>(.*?)(?=<tr[^>]*>|</table>|$)", re.S | re.I)
_TD = re.compile(r"<td[^>]*>(.*?)</td>", re.S | re.I)


def _limpa(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def codesc_do_link(link: str) -> str:
    """O código da entidade: `transparencia024.asp` ou `...?codesc=024`."""
    link = (link or "").strip()
    m = re.search(r"[?&]codesc=(\d+)", link) or re.search(r"/transparencia(\d+)\.asp", link, re.I)
    if not m:
        raise SemConsulta(f"o link não traz o código da entidade no SIGEP (codesc): {link}")
    return m.group(1)


def url(codesc: str, ano: int, opcrel: str) -> str:
    return BASE + "?" + urllib.parse.urlencode({"codesc": codesc, "ano_let": ano, "ano": ano, "opcrel": opcrel})


def tabela(pagina: str) -> list[list[str]]:
    """As linhas da tabela cuja primeira célula do cabeçalho é "Nome do Servidor" (cabeçalho incluído)."""
    linhas = [[_limpa(c) for c in _TD.findall(tr)] for tr in _TR.findall(pagina)]
    linhas = [c for c in linhas if c]
    for i, c in enumerate(linhas):
        if c[0].upper().startswith("NOME DO SERVIDOR"):
            return linhas[i:]
    return []


def valores(pagina: str) -> dict[str, list[float | None]]:
    """{nome: [valor de janeiro, ..., dezembro]} da tabela de valores recebidos."""
    t = tabela(pagina)
    if not t or len(t[0]) < 13:
        raise SemConsulta("o SIGEP não mostrou a tabela de valores mensais (opcrel=VALORES)")
    return {c[0]: [num(v) for v in c[1:13]] for c in t[1:] if len(c) >= 13 and c[0]}


def cadastro(pagina: str) -> dict[str, dict]:
    """{nome: {cargo, vinculo}} da relação dos servidores, pelas colunas do cabeçalho."""
    t = tabela(pagina)
    if not t:
        raise SemConsulta("o SIGEP não mostrou a relação dos servidores (cargo e vínculo)")
    cab = [c.upper() for c in t[0]]
    try:
        i_cargo = cab.index("CARGO")
    except ValueError:
        raise SemConsulta("a relação dos servidores do SIGEP não tem a coluna Cargo")
    i_vinc = next((i for i, c in enumerate(cab) if c.startswith("V") and "NCULO" in c), None)
    out = {}
    for c in t[1:]:
        if len(c) > i_cargo and c[0]:
            out[c[0]] = {"cargo": c[i_cargo], "vinculo": c[i_vinc] if i_vinc is not None and len(c) > i_vinc else ""}
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    codesc = codesc_do_link(orgao.get("link", ""))
    s = s or Sessao(pausa=0.5, tempo=60)
    anos: dict[int, tuple[dict, dict]] = {}

    def pagina(endereco: str) -> str:
        st, _, corpo = s.pedir(endereco)
        if st >= 400:
            raise ConnectionError(f"{endereco}: {st}")
        return corpo.decode("latin-1")

    def do_ano(ano: int) -> tuple[dict, dict]:
        if ano not in anos:
            try:
                v = valores(pagina(url(codesc, ano, "VALORES")))
            except SemConsulta:
                if not any(a[0] for a in anos.values()):
                    raise
                v = {}   # um ano antigo sem tabela: só não tem meses
            anos[ano] = (v, cadastro(pagina(url(codesc, ano, ""))) if v else {})
        return anos[ano]

    def buscar(ano: int, mes: int) -> list[dict]:
        v, cad = do_ano(ano)
        if not any(x[mes - 1] for x in v.values()):
            return []   # mês ainda não publicado (0,00 para todos)
        out = []
        for nome, x in v.items():
            if not x[mes - 1] or nome not in cad:
                continue
            out.append({"nome": nome, "cargo": cad[nome]["cargo"], "bruto": x[mes - 1], "liquido": None,
                        "situacao": cad[nome]["vinculo"]})
        return out

    fonte = url(codesc, (hoje or date.today()).year, "VALORES")
    linhas, resumo = percorrer(orgao, EMPRESA, fonte, meses, buscar, hoje=hoje)
    for x in linhas:   # a fonte de cada linha é a tabela do seu ano
        x.fonte = url(codesc, int(x.competencia[:4]), "VALORES")
    resumo["consulta"] = (f"SIGEP da CTS Sistemas, {BASE}?codesc={codesc}&opcrel=VALORES (valor mensal sem separar bruto "
                          "e líquido; gravado como bruto) com o cargo da relação dos servidores (opcrel vazio)"
                          + resumo["consulta"][len(fonte):])
    return linhas, resumo
