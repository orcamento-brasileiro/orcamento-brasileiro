"""Robô do portal próprio da Câmara de Piracicaba (SP): sistemas.camarapiracicaba.sp.gov.br/transparencia/v1/.

O link do PNTP (transparencia.camarapiracicaba.sp.gov.br/rh) redireciona para `transparencia/v1/funcionario`, que só
lista o salário-base de cada servidor (sem mês nem líquido). A remuneração mensal dos vereadores está em
"Despesas de Gabinetes e Departamentos" (`transparencia/v1/custo`), sem captcha nem login (achado em 06/12/2026):
- `GET custo` dá o formulário (ASP.NET Core, com `__RequestVerificationToken` e cookie);
- `POST custo` com ano, sem (1 = janeiro a junho, 2 = julho a dezembro), tipo=gab e gab="Ver. <nome>" devolve uma
  tabela por evento e mês do semestre. A linha "Subsídio Vereador" é o subsídio pago ao vereador do gabinete no mês
  ("(Qtde: 1) 18,500.000", ou "0.000" quando ainda não foi lançado). A lista de gabinetes muda com o ano.

O nome vem do gabinete ("Ver. Gesiel Alves Maria"), escrito como o portal escreve naquele ano (às vezes abreviado).
O valor é o bruto; o portal não mostra o líquido. Quando há mais de um lançamento no mês ("Qtde: 2"), o valor é a
soma e a quantidade vai para `situacao`.
"""

from __future__ import annotations

import html
import re
from datetime import date

from ..comum import Linha, SemConsulta, so_letras
from ._mensal import Sessao

EMPRESAS = ("camarapiracicaba",)
URL = "https://sistemas.camarapiracicaba.sp.gov.br/transparencia/v1/custo"
MESES = {"janeiro": 1, "fevereiro": 2, "marco": 3, "março": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7,
         "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}
SEMESTRES_VAZIOS = 2   # semestres seguidos sem subsídio, depois do primeiro com dados, antes de desistir


def token(pagina: str) -> str:
    m = re.search(r'name="__RequestVerificationToken" type="hidden" value="([^"]+)"', pagina)
    if not m:
        raise SemConsulta("a página de despesas de gabinetes mudou: sem o formulário")
    return m.group(1)


def gabinetes(pagina: str) -> list[str]:
    """Os valores do seletor de gabinetes ("Ver. Fulano")."""
    m = re.search(r'<select id="gab"[^>]*>(.*?)</select>', pagina, re.S)
    return [html.unescape(v) for v in re.findall(r'<option value="([^"]*)"', m.group(1) if m else "")
            if v.strip()]


def _valor(celula: str) -> tuple[float, int]:
    """'(Qtde: 1) 18,500.000' -> (18500.0, 1); '0.000' -> (0.0, 0)."""
    q = re.search(r"Qtde:\s*(\d+)", celula)
    v = re.sub(r"\(.*?\)", "", celula)
    v = re.sub(r"[^\d.\-]", "", v.replace(",", ""))
    valor = float(v) if v not in ("", "-", ".") else 0.0
    return valor, int(q.group(1)) if q else (1 if valor else 0)


def subsidios(pagina: str) -> dict[int, tuple[float, int]]:
    """{mês: (valor, quantidade)} da linha "Subsídio ..." da tabela do gabinete (só meses com valor)."""
    tabela = re.search(r"<table[^>]*>(.*?)</table>", pagina, re.S)
    if not tabela:
        return {}
    t = tabela.group(1)
    nomes = [html.unescape(x).strip().lower() for x in re.findall(r"<th[^>]*>(.*?)</th>", t, re.S)][1:]
    meses = [MESES.get(n) for n in nomes]
    out = {}
    for linha in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S):
        cel = [html.unescape(re.sub(r"<[^>]+>", " ", c)).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", linha, re.S)]
        if not cel or not re.match(r"subs[ií]dio", cel[0], re.I):
            continue
        for mes, c in zip(meses, cel[1:]):
            valor, qtde = _valor(c)
            if mes and valor > 0:
                antes = out.get(mes, (0.0, 0))
                out[mes] = (round(antes[0] + valor, 2), antes[1] + qtde)
    return out


def nome_do_gabinete(gab: str) -> tuple[str, str]:
    """'Ver. Silvia Maria Morales (Mandato Coletivo)' -> ('Silvia Maria Morales', 'mandato coletivo').
    'Ver. Valdir Vieira Marques (Paraná)' -> ('Valdir Vieira Marques', ''): o apelido entre parênteses sai."""
    g = re.sub(r"^\s*Ver(eador(a)?)?\.?\s+", "", gab).strip()
    nota = "mandato coletivo" if re.search(r"coletivo", g, re.I) else ""
    g = re.sub(r"\s*(\([^)]*\)|\"[^\"]*\")\s*", " ", g)
    return re.sub(r"\s+", " ", g).strip(), nota


def _partes(nome: str) -> list[str]:
    p = [x for x in so_letras(nome).split() if x not in ("DE", "DA", "DO", "DAS", "DOS", "E")]
    return ["JUNIOR" if x == "JR" else x for x in p]


def _prefixo(a: str, b: str) -> bool:
    return a.startswith(b) or b.startswith(a)


def mesmo_vereador(curto: str, completo: str) -> bool:
    """O nome de outro ano ("Paulo H P Ribeiro", "Rai de Almeida", "Rerlison Texeira de Rezende") é o mesmo do nome
    do ano mais novo ("Paulo Henrique Paranhos Ribeiro")? Primeiro e último nome iguais (ou um começo do outro), ou
    cada parte do curto é começo de uma parte do completo, na ordem."""
    a, b = _partes(curto), _partes(completo)
    if not a or not b:
        return False
    if _prefixo(a[0], b[0]) and a[-1] == b[-1]:
        return True
    i = 0
    for x in b:
        if i < len(a) and x.startswith(a[i]):
            i += 1
    return i == len(a) and a[0] == b[0]


def canonico(nome: str, conhecidos: list[str]) -> str:
    """O nome como o portal o escreve no ano mais novo, se só um nome de lá combina; senão, o próprio nome."""
    if nome in conhecidos:
        return nome
    achados = [c for c in conhecidos if mesmo_vereador(nome, c)]
    return achados[0] if len(achados) == 1 else nome


def semestres(hoje: date):
    ano, sem = hoje.year, 1 if hoje.month <= 6 else 2
    while True:
        yield ano, sem
        ano, sem = (ano, 1) if sem == 2 else (ano - 1, 2)


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    if orgao.get("orgao") != "camara":
        raise SemConsulta("o portal da Câmara de Piracicaba não tem a folha da prefeitura")
    s = s or Sessao(pausa=0.8, tempo=60)
    hoje = hoje or date.today()
    pagina = s.texto(URL)
    por_mes: dict[tuple[int, int], list[tuple[str, str, float, int]]] = {}
    vazios, ano_lista, lista, conhecidos = 0, None, [], []
    for ano, sem in semestres(hoje):
        if len(por_mes) >= meses or (por_mes and vazios >= SEMESTRES_VAZIOS) or ano < hoje.year - 3:
            break
        if ano != ano_lista:   # a lista de gabinetes é a do ano escolhido
            pagina = s.texto(URL, {"ano": ano, "sem": sem, "tipo": "gab", "gab": "",
                                   "__RequestVerificationToken": token(pagina)})
            lista, ano_lista = gabinetes(pagina), ano
            # os nomes do ano mais novo valem para os anos anteriores, onde o portal às vezes abrevia
            conhecidos = conhecidos or [nome_do_gabinete(g)[0] for g in lista]
        achou = False
        for gab in lista:
            pagina = s.texto(URL, {"ano": ano, "sem": sem, "tipo": "gab", "gab": gab,
                                   "__RequestVerificationToken": token(pagina)})
            nome, nota = nome_do_gabinete(gab)
            nome = canonico(nome, conhecidos)
            for mes, (valor, qtde) in subsidios(pagina).items():
                if (ano, mes) > (hoje.year, hoje.month):
                    continue
                por_mes.setdefault((ano, mes), []).append((nome, nota, valor, qtde))
                achou = True
        vazios = 0 if achou else vazios + 1
    if not por_mes:
        raise SemConsulta("nenhum subsídio de vereador lançado nas despesas de gabinetes")
    escolhidos = sorted(por_mes, reverse=True)[:meses]
    data = hoje.isoformat()
    out = []
    for ano, mes in escolhidos:
        for nome, nota, valor, qtde in sorted(por_mes[(ano, mes)]):
            situacao = "; ".join(x for x in (nota, f"Qtde: {qtde}" if qtde > 1 else "") if x)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                orgao="camara", empresa="camarapiracicaba", mandato="vereador", nome=nome, cargo="VEREADOR",
                competencia=f"{ano}-{mes:02d}", bruto=valor, liquido=None, situacao=situacao, fonte=URL,
                coletado_em=data))
    return out, {"consulta": URL, "ultimo_mes": f"{escolhidos[0][0]}-{escolhidos[0][1]:02d}",
                 "meses_publicados": len(escolhidos), "cargos": "VEREADOR"}
