"""Robô da folha da ControlCid (www.controlcid.com.br/folhaweb/despesa-pessoal/<CNPJ>), achado em 06/12/2026 pela
Prefeitura de Brasilândia do Tocantins (TO): o portal do município (transparencia1.brasilandiadotocantins.to.gov.br,
/atividades/28) embute esta página na "Folha de Pagamento - Servidores".

Sem captcha nem login. É um formulário GET (Django): `orgao` (a lista vem na página: prefeitura, fundos...), `ano`,
`mes` (1 a 12), `cargo` (código; a lista vem na página), `setor`, `vinculo`, `servidor`. A resposta traz a tabela
`tabela_gasto_pessoal`: Matrícula, Servidor(a), Admissão, Ano, Mês, Cargo, Lotação, Vínculo, Rendimentos, Descontos e
Líquido. O robô pede só os cargos de mandato do órgão, mês a mês. A página não mostra o CPF na tabela.
"""

from __future__ import annotations

import html as html_mod
import re
import urllib.parse

from datetime import date

from ..comum import SemConsulta, mandato, sem_acento
from ._mensal import DO_ORGAO, Sessao, percorrer

EMPRESAS = ("controlcid",)


def _limpa(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def opcoes(pagina: str, nome: str) -> list[tuple[str, str]]:
    m = re.search(r'<select[^>]*name="%s"[^>]*>(.*?)</select>' % nome, pagina, re.S | re.I)
    if not m:
        raise SemConsulta(f"a página da ControlCid não tem o campo {nome}")
    return [(v, _limpa(t)) for v, t in re.findall(r'<option value="([^"]*)"[^>]*>(.*?)</option>', m.group(1), re.S)
            if v]


def escolher_orgao(lista: list[tuple[str, str]], orgao: str) -> str:
    for cod, nome in lista:
        n = sem_acento(nome).upper()
        if orgao == "camara" and ("CAMARA" in n or "LEGISLATIV" in n):
            return cod
        if orgao == "prefeitura" and ("PREFEITURA" in n or n.startswith("MUNICIPIO")):
            return cod
    raise SemConsulta("a lista de órgãos da ControlCid não tem " + ("a Câmara" if orgao == "camara" else "a prefeitura"))


def ler_tabela(html: str) -> list[dict]:
    i = html.find('id="tabela_gasto_pessoal"')
    if i < 0:
        return []
    corpo = html[i:html.find("</table>", html.find("<tbody", i))]
    out = []
    for linha in re.findall(r"<tr[^>]*>(.*?)</tr>", corpo, re.S):
        c = [_limpa(x) for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", linha, re.S)]
        if len(c) >= 11 and c[0].isdigit():
            out.append({"nome": c[1], "cargo": c[5], "bruto": c[8], "liquido": c[10], "situacao": c[7],
                        "ano": c[3], "mes": c[4]})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    u = urllib.parse.urlsplit((orgao.get("link") or "").strip())
    if "controlcid.com.br" not in u.netloc or "/despesa-pessoal/" not in u.path:
        raise SemConsulta(f"o link não é a folha da ControlCid: {orgao.get('link')}")
    fonte = f"https://{u.netloc}{u.path}"
    s = s or Sessao(pausa=0.6, tempo=60)
    pagina = s.texto(fonte)
    org = escolher_orgao(opcoes(pagina, "orgao"), orgao["orgao"])
    quero = DO_ORGAO[orgao["orgao"]]
    cargos = [c for c, n in opcoes(pagina, "cargo") if mandato(n) in quero]
    if not cargos:
        raise SemConsulta("a lista de cargos da ControlCid não tem cargo de mandato do órgão")

    def buscar(ano: int, mes: int) -> list[dict]:
        out = []
        for c in cargos:
            q = {"orgao": org, "ano": ano, "mes": mes, "cargo": c, "setor": "", "vinculo": "", "servidor": ""}
            out += [r for r in ler_tabela(s.texto(fonte + "?" + urllib.parse.urlencode(q)))
                    if r["ano"] == str(ano) and r["mes"].lstrip("0") == str(mes)]
        return out

    return percorrer(orgao, "controlcid", fonte, meses, buscar, hoje=hoje)
