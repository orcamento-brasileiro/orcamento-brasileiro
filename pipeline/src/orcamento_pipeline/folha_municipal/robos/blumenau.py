"""Robô do portal próprio de salários da Prefeitura de Blumenau (SC):
servicos.blumenau.sc.gov.br/transparenciasalarios/wpremuneracoesdadosfuncionais.aspx.

É uma página GeneXus sem captcha nem login. O POST comum do formulário (com o `GXState` da página e o
`_EventName` do botão) devolve a página inteira, com a tabela em `GridremuneraContainerDataV` (JSON, 20 linhas):
1. `GET` da página: o `<select vBUFFUNCALCULO>` lista as folhas ("01/10/2026 (Folhas de Outubro/2026)",
   "01/12/2025 (13° Salário - Dezembro/2025)", "(Folhas (Outros) de ...)"); só "Folhas de <mês>" entra.
2. `POST` com `_EventName = E'FILTRAREMPRESACALCULO'.`, `vBUFFUNEMPRESA = 9999` (todas as empresas) e
   `vBUFFUNCALCULO = <id da folha>`: escolhe o mês.
3. `POST` com `_EventName = E'APLICARFILTRARSERVIDORES'.` e `vFILTRO_NOME = <nome>`: filtra pelo nome.
O portal não filtra por cargo e o vínculo dos agentes políticos ("AGENTE POLÍTICO", "AG. POLÍTICO - IPREV") não está
no filtro de vínculo, então a busca é pelo nome do prefeito e do vice eleitos em 2024 (`comum.eleitos_2024`), e só
fica a linha cujo cargo é de mandato ("Prefeito", "Vice Prefeito"). Quem assumir sem ter sido eleito não aparece.
Colunas usadas: 4 nome, 9 cargo, 2 situação, 24 bruto ("Salário (bruto)"); o líquido não é publicado. A coluna 25
traz, quando há, a nota do RH (ex.: o prefeito optou pelos vencimentos do cargo efetivo no Estado desde 05/2026 e
a Prefeitura paga R$ 0,00); ela vai para `situacao`. A Câmara de Blumenau é da IPM.
"""

from __future__ import annotations

import html
import json
import re

from ..comum import SemConsulta, eleitos_2024, mandato, so_letras
from ._mensal import Sessao, percorrer

EMPRESAS = ("blumenau",)
URL = "https://servicos.blumenau.sc.gov.br/transparenciasalarios/wpremuneracoesdadosfuncionais.aspx"
MESES = {"JANEIRO": 1, "FEVEREIRO": 2, "MARCO": 3, "ABRIL": 4, "MAIO": 5, "JUNHO": 6, "JULHO": 7, "AGOSTO": 8,
         "SETEMBRO": 9, "OUTUBRO": 10, "NOVEMBRO": 11, "DEZEMBRO": 12}


def campos(pagina: str) -> dict[str, str]:
    """Os campos que o navegador mandaria no POST do formulário (sem os botões)."""
    f: dict[str, str] = {}
    for m in re.finditer(r"<input ([^>]*)>", pagina):
        a = m.group(1)
        n = re.search(r'name="([^"]*)"', a)
        tipo = re.search(r'type="([^"]*)"', a)
        if not n or (tipo and tipo.group(1) in ("image", "button", "submit")):
            continue
        v = re.search(r"value='([^']*)'", a) or re.search(r'value="([^"]*)"', a)
        # o GeneXus escreve "\\&gt;" dentro do JSON do GXState: sem a barra, o JSON volta a ser válido
        f[n.group(1)] = html.unescape(v.group(1).replace("\\&", "&")) if v else ""
    for m in re.finditer(r'<select id="[^"]*" name="([^"]*)".*?</select>', pagina, re.S):
        o = re.search(r'<option value="([^"]*)" selected', m.group(0))
        f[m.group(1)] = o.group(1) if o else ""
    return f


def folhas(pagina: str) -> dict[tuple[int, int], str]:
    """{(ano, mês): id} das folhas mensais do `<select vBUFFUNCALCULO>`."""
    sel = re.search(r'<select id="vBUFFUNCALCULO".*?</select>', pagina, re.S)
    out: dict[tuple[int, int], str] = {}
    for v, rotulo in re.findall(r'<option value="([^"]*)"[^>]*>([^<]*)', sel.group(0) if sel else ""):
        m = re.search(r"\(Folhas de (\w+)/(\d{4})\)", html.unescape(rotulo))
        if not m:
            continue
        mes = MESES.get(so_letras(m.group(1)))
        if mes:
            out.setdefault((int(m.group(2)), mes), v)
    return out


def grade(pagina: str) -> list[list[str]]:
    m = re.search(r"name=\"GridremuneraContainerDataV\" value='([^']*)'", pagina)
    if not m:
        return []
    return [[html.unescape(str(c)) for c in linha] for linha in json.loads(m.group(1).replace("\\&", "&"))]


def nota(celula: str) -> str:
    m = re.search(r"<title>(.*?)</title>", celula or "", re.S)
    return re.sub(r"\s+", " ", m.group(1).replace("\\r", " ").replace("\\n", " ")).strip()[:300] if m else ""


def registro(linha: list[str]) -> dict:
    situacao = (linha[2] if len(linha) > 2 else "").strip()
    obs = nota(linha[25]) if len(linha) > 25 else ""
    return {"nome": linha[4], "cargo": linha[9], "bruto": linha[24], "liquido": None,
            "situacao": f"{situacao}; {obs}" if obs else situacao}


class Formulario:
    def __init__(self, s: Sessao):
        self.s = s
        self.pagina = s.texto(URL)

    def postar(self, evento: str, valores: dict) -> str:
        f = campos(self.pagina)
        estado = json.loads(f["GXState"])
        estado["_EventName"] = evento
        f.update(valores)
        f["GXState"] = json.dumps(estado, ensure_ascii=False)
        self.pagina = self.s.texto(URL, f)
        return self.pagina


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal de salários da Prefeitura de Blumenau não tem a folha da Câmara (que é da IPM)")
    nomes = [n for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if c in ("PREFEITO", "VICE-PREFEITO")]
    if not nomes:
        raise SemConsulta("sem os nomes do prefeito e do vice eleitos em 2024 (arquivo do TSE)")
    s = s or Sessao(pausa=1.0, tempo=120)
    form = Formulario(s)
    ids = folhas(form.pagina)
    if not ids:
        raise SemConsulta("a página não lista nenhuma folha mensal")
    alvo = {so_letras(n) for n in nomes}

    def buscar(ano: int, mes: int):
        if (ano, mes) not in ids:
            return []
        form.postar("E'FILTRAREMPRESACALCULO'.", {"vBUFFUNEMPRESA": "9999", "vBUFFUNCALCULO": ids[(ano, mes)]})
        out = []
        for nome in nomes:
            for linha in grade(form.postar("E'APLICARFILTRARSERVIDORES'.", {"vFILTRO_NOME": nome})):
                if len(linha) > 24 and so_letras(linha[4]) in alvo and mandato(linha[9]):
                    out.append(registro(linha))
        return out

    return percorrer(orgao, "blumenau", URL, meses, buscar)
