"""Robô do portal próprio da Prefeitura de Guarulhos (SP): portaldoservidor.guarulhos.sp.gov.br/transparencia_func.php.

A página "Funcionalismo" do site da Prefeitura (www.guarulhos.sp.gov.br/transparencia/funcionalismo) só embute, num
iframe, a consulta do Portal do Servidor. Sem captcha nem login (achado em 05/12/2026):
- `GET transparencia_func.php`: o formulário, com a lista de cargos (código e nome: "218" PREFEITO MUNICIPAL,
  "236" VICE - PREFEITO) e o último mês publicado (`compara_mes`, `compara_ano`);
- `POST transparencia_func.php?origem=transp` com nome, cargo (o código), compvalor, valor, mes, ano (e `pag` para as
  páginas seguintes, "Pág: 1 / N"): a tabela do mês com NOME (Cod. Funcional), LOCAL, ADMISSÃO, DEMISSÃO,
  C.HORÁRIA, CARGO, COMISSIONAMENTO, REMUNERAÇÃO, ANTECIP. SAL. FÉRIAS, HONORÁRIOS, ABONO PERM., FÉRIAS/13o.,
  C.A.T. Complement., REDUTOR, DESCONTOS, LÍQUIDO e REFERÊNCIA ("11/2026"). Os números vêm com vírgula de milhar e
  ponto decimal ("29,562.46"). Sem CPF.
O robô pede só os códigos dos cargos de mandato, mês a mês. O bruto é a REMUNERAÇÃO (a folha do mês, sem férias nem
13º). O LÍQUIDO do portal já soma férias e 13º: no mês em que a pessoa recebe um deles, o líquido fica vazio e a
situação diz por quê. A Câmara de Guarulhos tem portal próprio (Betha) e não está aqui.
"""

from __future__ import annotations

import re

from ..comum import SemConsulta, mandato
from ._mensal import Sessao, percorrer
from ._tabela import linhas, texto

EMPRESAS = ("guarulhos",)
BASE = "https://portaldoservidor.guarulhos.sp.gov.br/transparencia_func.php"
FONTE = "https://www.guarulhos.sp.gov.br/transparencia/funcionalismo"
MANDATOS = ("prefeito", "vice-prefeito")


def num(s) -> float | None:
    """'29,562.46' -> 29562.46 (vírgula de milhar, ponto decimal)."""
    s = re.sub(r"[^\d.\-]", "", str(s or ""))
    try:
        return float(s) if s else None
    except ValueError:
        return None


def cargos(pagina: str) -> list[tuple[str, str]]:
    """[(código, nome)] dos cargos de prefeito e vice na lista do formulário."""
    i = pagina.find('id="cargo"')
    bloco = pagina[i:pagina.find("</select>", i)] if i >= 0 else ""
    out = []
    for cod, nome in re.findall(r'<option value="(\d+)"\s*>([^<]*)', bloco):
        if mandato(nome) in MANDATOS:
            out.append((cod, texto(nome)))
    return out


def ler(pagina: str, ano: int, mes: int) -> list[dict]:
    """As linhas da tabela que são do mês pedido."""
    out = []
    for c in linhas(pagina, so_corpo=False):
        if len(c) < 17 or c[0].startswith("NOME"):
            continue
        if c[16].strip() != f"{mes}/{ano}" and c[16].strip() != f"{mes:02d}/{ano}":
            continue
        extras = sum(num(c[k]) or 0 for k in (8, 11))   # antecipação de férias e férias/13º
        nome = re.sub(r"\s*\(\d+\)\s*$", "", c[0]).strip()
        out.append({"nome": nome, "cargo": c[5], "bruto": num(c[7]),
                    "liquido": None if extras else num(c[15]),
                    "situacao": f"líquido com férias/13º de R$ {extras:.2f}".replace(".", ",") if extras else ""})
    return out


def paginas(pagina: str) -> int:
    m = re.search(r"P[áa]g:\s*\d+\s*/\s*(\d+)", pagina)
    return int(m.group(1)) if m else 1


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o Portal do Servidor de Guarulhos só tem a folha da Prefeitura")
    s = s or Sessao(pausa=1.0)
    cod = cargos(s.texto(BASE))
    if not cod:
        raise SemConsulta("a lista de cargos do Portal do Servidor não tem prefeito nem vice-prefeito")

    def buscar(ano: int, mes: int) -> list[dict]:
        regs = []
        for c, _ in cod:
            form = {"nome": "", "cargo": c, "compvalor": "", "valor": "", "mes": str(mes), "ano": str(ano)}
            pagina = s.texto(BASE + "?origem=transp", form)
            regs += ler(pagina, ano, mes)
            for p in range(2, paginas(pagina) + 1):
                regs += ler(s.texto(BASE + "?origem=transp", form | {"pag": str(p)}), ano, mes)
        return regs

    return percorrer(orgao, "guarulhos", FONTE, meses, buscar)
