"""Robô do portal da Reis & Lopes Assessoria e Sistemas (Adianti, PHP): Câmaras da Bahia (Caetité, Novo Horizonte).

O portal (`<host>/index.php?class=ListaRemuneracao`, "Pessoal > Remuneração") não pede captcha nem login:
- `GET engine.php?class=ListaRemuneracao` abre a sessão e traz o formulário (selects `cad_orgaos_id`, `ano`, `mes`) e a
  tabela do ano corrente inteiro, todos os meses numa página só (o DataTables pagina no navegador);
- `POST engine.php?class=ListaRemuneracao&method=onSearch` com {cad_orgaos_id, nome, ano, mes, cargatrabalhada} traz a
  tabela de outro ano (`mes` vazio = o ano todo).
Colunas: Nome, Cargo, Mês ("11/2026"), Horas/Semana, Salário, Vantagens, Gratificações, INSS(-), IR(-), Líquido. O bruto
é Salário + Vantagens + Gratificações; o líquido é o da tabela. Não há CPF na tabela.

Os vereadores da Mesa aparecem só com a função ("PRESIDENTE", "VICE-PRESIDENTE", "PRIMEIRO SECRETARIO"): essas linhas
entram quando o nome é idêntico ao de um vereador eleito em 2024 (`comum.eleitos_2024`), como em `robos/fiorilli.py`,
ou quando o salário é o mesmo dos que estão como VEREADOR no mês (o nome no portal às vezes vem sem o último sobrenome:
"LUAN DE ARAUJO LOPES" no portal, "LUAN DE ARAUJO LOPES SANTOS" no TSE).
"""

from __future__ import annotations

import html
import re
from datetime import date
from urllib.parse import urlsplit

from ..comum import Linha, SemConsulta, eleitos_2024, mandato, so_letras
from ._mensal import Sessao, num

EMPRESAS = ("reislopes",)
CLASSE = "ListaRemuneracao"
_TR = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S)
_TD = re.compile(r"<td\b[^>]*>(.*?)</td>", re.S)
_MESA = re.compile(r"^\s*(VICE[\s-]*PRESIDENTE|PRESIDENTE|(\d\s*[ºO°]?|PRIMEIR[OA]|SEGUND[OA]|TERCEIR[OA])?\s*"
                   r"SECRET[AÁ]RI[OA]|MEMBRO DA MESA)\b")


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def linhas(pagina: str) -> list[dict]:
    """As linhas da tabela: {nome, cargo, competencia (AAAA-MM), bruto, liquido}."""
    out = []
    for tr in _TR.findall(pagina or ""):
        c = [_texto(x) for x in _TD.findall(tr)]
        if len(c) < 10:
            continue
        m = re.fullmatch(r"(\d{1,2})/(\d{4})", c[2])
        if not m:
            continue
        partes = [num(c[i]) for i in (4, 5, 6)]
        bruto = sum(p for p in partes if p is not None) if any(p is not None for p in partes) else None
        out.append({"nome": c[0], "cargo": c[1], "competencia": f"{m.group(2)}-{int(m.group(1)):02d}",
                    "salario": partes[0], "bruto": bruto, "liquido": num(c[9])})
    return out


def anos(pagina: str) -> list[int]:
    sel = re.search(r'<select[^>]*name="ano"[^>]*>(.*?)</select>', pagina or "", re.S)
    return sorted({int(a) for a in re.findall(r'value="(\d{4})"', sel.group(1))}, reverse=True) if sel else []


def base(link: str) -> str:
    u = urlsplit(link)
    if not u.netloc:
        raise SemConsulta(f"órgão sem endereço: {link!r}")
    return f"https://{u.netloc}"


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None,
            eleitos: list[tuple[str, str]] | None = None) -> tuple[list[Linha], dict]:
    if orgao["orgao"] != "camara":
        raise SemConsulta("o robô da Reis & Lopes só foi feito para Câmaras")
    s = s or Sessao(tempo=60)
    hoje = hoje or date.today()
    b = base(orgao.get("link") or orgao.get("site") or "")
    fonte = f"{b}/index.php?class={CLASSE}"
    primeira = s.texto(f"{b}/engine.php?class={CLASSE}")
    if 'name="ano"' not in primeira:
        raise SemConsulta(f"{fonte} não tem o formulário de remuneração")
    if eleitos is None:
        eleitos = eleitos_2024(orgao["uf"], orgao["municipio"])
    vereadores = {so_letras(n) for c, n in eleitos if c == "VEREADOR"}
    por_mes: dict[str, list[dict]] = {}
    for ano in [a for a in anos(primeira) if a <= hoje.year]:
        if len(por_mes) >= meses:
            break
        pag = primeira if ano == hoje.year else s.texto(
            f"{b}/engine.php?class={CLASSE}&method=onSearch",
            {"cad_orgaos_id": "", "nome": "", "ano": str(ano), "mes": "", "cargatrabalhada": ""})
        regs = [r for r in linhas(pag) if r["competencia"].startswith(f"{ano}-")]
        if not regs and por_mes:
            break
        for r in regs:
            por_mes.setdefault(r["competencia"], []).append(r)
    if not por_mes:
        raise SemConsulta(f"nenhuma remuneração publicada em {fonte}")
    publicados = sorted(por_mes, reverse=True)[:meses]
    out, vistos = [], set()
    for comp in publicados:
        subsidio = {r["salario"] for r in por_mes[comp] if mandato(r["cargo"]) == "vereador" and r["salario"]}
        for r in por_mes[comp]:
            m = mandato(r["cargo"])
            mesa = bool(_MESA.match(r["cargo"])) and (so_letras(r["nome"]) in vereadores or r["salario"] in subsidio)
            if m != "vereador" and not mesa:
                continue
            chave = (comp, r["nome"], r["cargo"], r["bruto"], r["liquido"])
            if chave in vistos:
                continue
            vistos.add(chave)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                orgao="camara", empresa="reislopes", mandato="vereador", nome=r["nome"], cargo=r["cargo"],
                competencia=comp, bruto=r["bruto"], liquido=r["liquido"], situacao="", fonte=fonte,
                coletado_em=hoje.isoformat()))
    return out, {"consulta": fonte, "ultimo_mes": publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted({x.cargo for x in out}))}
