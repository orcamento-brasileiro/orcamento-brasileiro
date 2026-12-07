"""Robô da folha de Juiz de Fora (MG): os portais próprios da Prefeitura (pjf.mg.gov.br) e da Câmara (camarajf.mg.gov.br).

Sem captcha nem login (achado em 05/12/2026).

Prefeitura — `transparencia/servidores/pesquisar.php?orgao_pesq=PJF` (administração direta) tem a lista de
competências (`competencia_pesq`: "102026"; "132025" é o 13º) e um formulário que vai por POST a `resultado.php`
(competencia_pesq, nome_pesq, secretaria_pesq, cargo_pesq, orgao_pesq). A tabela da resposta vem vazia no HTML, mas a
página traz o botão de exportar `exportar/exportarn1.php?op=csv&dv=<código da pesquisa>`, que devolve um CSV (UTF-8,
";") com Matrícula, Nome, Cargo, Função, ..., "Total Bruto(R$)", ... e "Remuneração Líquida(R$)" (já sem os descontos
pessoais, como explica a página). O robô pesquisa o cargo "PREFEIT" (o filtro é "contém": vem PREFEITO e
VICE-PREFEITO) mês a mês, na mesma sessão (o código do CSV vale para a sessão). A competência 13 fica de fora.

Câmara — `transparencia/remuneracaoServidores.php` lê por GET
`lista_servidor.php?codcetil=&mesref=MM/AAAA&mes=MM&ano=AAAA&nome=&codsetor=&codfuncao=`: um JSON com todos os
servidores do mês (cerca de 400), cada um com mesref, nome, cargo ("VEREADOR", e "Vereador" para os da Mesa),
rembruta e valorl (o líquido, às vezes com asteriscos de nota: "*15.788,89"). O 13º tem mesref "13/AAAA" e não é
pedido. Vêm só os cargos de mandato.
"""

from __future__ import annotations

import csv
import html
import io
import json
import re
from datetime import date

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("juizdefora",)
PJF = "https://www.pjf.mg.gov.br/transparencia/servidores/"
CAMARA = "https://www.camarajf.mg.gov.br/transparencia/"


def competencias(pagina: str) -> set[tuple[int, int]]:
    """(ano, mês) das opções de competência ("102026" → (2026, 10)); o 13º ("132025") fica de fora."""
    out = set()
    for v in re.findall(r"<option\s+value=['\"]?(\d{6})", pagina):
        mes, ano = int(v[:2]), int(v[2:])
        if 1 <= mes <= 12:
            out.add((ano, mes))
    return out


def ler_csv_pjf(corpo: bytes) -> list[dict]:
    """O CSV exportado: {nome, cargo, bruto, liquido, situacao}. A matrícula não é lida."""
    texto = corpo.decode("utf-8-sig", "replace")
    out = []
    for r in csv.DictReader(io.StringIO(texto), delimiter=";"):
        r = {(k or "").strip(): (v or "").strip() for k, v in r.items()}
        bruto = next((v for k, v in r.items() if k.startswith("Total Bruto")), None)
        liquido = next((v for k, v in r.items() if k.startswith("Remuneração Líquida")), None)
        out.append({"nome": r.get("Nome"), "cargo": r.get("Cargo"), "bruto": bruto, "liquido": liquido,
                    "situacao": r.get("Vínculo", "")})
    return out


def coletar_pjf(orgao: dict, meses: int, s: Sessao, hoje: date | None) -> tuple[list, dict]:
    pesquisa = PJF + "pesquisar.php?orgao_pesq=PJF"
    comps = competencias(s.texto(pesquisa))
    if not comps:
        raise SemConsulta("a pesquisa de servidores da Prefeitura de Juiz de Fora não lista competências")

    def buscar(ano: int, mes: int) -> list[dict]:
        if (ano, mes) not in comps:
            return []
        pagina = s.texto(PJF + "resultado.php", {"competencia_pesq": f"{mes:02d}{ano}", "nome_pesq": "",
                                                 "secretaria_pesq": "", "cargo_pesq": "PREFEIT", "orgao_pesq": "PJF"},
                         cabecalhos={"Referer": pesquisa})
        m = re.search(r"exportar/exportarn1\.php\?op=csv&(?:amp;)?dv=(\w+)", pagina)
        if not m:
            raise ConnectionError(f"resultado.php {ano}-{mes:02d}: sem o link do CSV")
        st, _, corpo = s.pedir(f"{PJF}exportar/exportarn1.php?op=csv&dv={m.group(1)}")
        if st >= 400:
            raise ConnectionError(f"exportarn1.php {ano}-{mes:02d}: {st}")
        regs = ler_csv_pjf(corpo)
        # um mês publicado sem prefeito nem vice ainda conta como publicado
        return regs or [{"nome": "", "cargo": ""}]

    return percorrer(orgao, EMPRESAS[0], pesquisa, meses, buscar, hoje=hoje)


def ler_json_camara(corpo: bytes) -> list[dict]:
    out = []
    for r in json.loads(corpo or b"[]") or []:
        out.append({"nome": html.unescape(str(r.get("nome") or "")), "cargo": r.get("cargo"),
                    "bruto": r.get("rembruta"), "liquido": r.get("valorl"), "situacao": r.get("vinculo", "")})
    return out


def coletar_camara(orgao: dict, meses: int, s: Sessao, hoje: date | None) -> tuple[list, dict]:
    def buscar(ano: int, mes: int) -> list[dict]:
        st, _, corpo = s.pedir(f"{CAMARA}lista_servidor.php?codcetil=&mesref={mes:02d}/{ano}&mes={mes:02d}"
                               f"&ano={ano}&nome=&codsetor=&codfuncao=",
                               cabecalhos={"X-Requested-With": "XMLHttpRequest",
                                           "Referer": CAMARA + "remuneracaoServidores.php"})
        if st >= 400:
            raise ConnectionError(f"lista_servidor.php {ano}-{mes:02d}: {st}")
        return ler_json_camara(corpo)

    return percorrer(orgao, EMPRESAS[0], CAMARA + "remuneracaoServidores.php", meses, buscar, hoje=hoje)


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=1.0, tempo=120)
    if orgao.get("orgao") == "camara":
        return coletar_camara(orgao, meses, s, hoje)
    return coletar_pjf(orgao, meses, s, hoje)
