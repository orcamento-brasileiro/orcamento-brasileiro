"""Robô da Lógica App: portais `transparencia.<cidade>.pe.leg.br` (Câmaras) e `transparenciapm.<cidade>...` (prefeituras)
de Pernambuco e Alagoas, com a folha em `/folha.php`. Sem captcha nem login. Há duas versões do portal:

- **Nova** (`/folha.php` redireciona para `/folha`): a página lê uma API JSON no mesmo endereço:
  `/folha/anos` (["2026", ...]), `/folha/meses/<ano>` ([13, 11, 10, ...]; 13 é o 13º) e
  `/folha/dados?ano=&mes=&busca=&page=&perPage=` → `{"total", "rows": [...]}`, cada linha com nome, cargo
  ("CARGO VEREADOR", "VEREADOR (A)"), descricao (o vínculo: "Eletivo"), vencimentos (o bruto, "9350.00") e
  valor_liquido_f ("7.309,15"). A busca procura em matrícula, nome, cargo e vínculo.
- **Antiga** (`/folha.php` em PHP com jQuery Bootgrid): `folha.php?ano=AAAA` lista os meses do ano no `<select>`
  campoMes, e `folhaClass.php?ano=&mes=&orgao=&current=N&rowCount=10&searchPhrase=` devolve a página N da folha
  (no máximo 10 linhas por vez; `rowCount=-1` quebra o SQL do servidor), com nome, cargo, descricao, vencimentos e
  valor_liquido (formato "6.954,93").

O robô procura pelos cargos de mandato (VEREAD na Câmara, PREFEIT na prefeitura) e pelo vínculo "Eletivo", e fica
com prefeito e vice na prefeitura e vereadores na Câmara. O mês 13 (13º salário) fica de fora. As respostas trazem
o CPF (mascarado na versão nova; inteiro em algumas da antiga), que o robô nunca lê nem guarda. O `/contracheque.php` é a área do servidor (com login) e não entra.
"""

from __future__ import annotations

import json
import re
import urllib.parse

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("logicaapp",)
EMPRESA = "logicaapp"
POR_PAGINA = 100
POR_PAGINA_ANTIGA = 10
TERMOS = {"camara": ("VEREAD", "Eletivo"), "prefeitura": ("PREFEIT", "Eletivo")}


def base(link: str) -> str:
    p = urllib.parse.urlsplit(link or "")
    if not p.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{p.scheme or 'https'}://{p.netloc}"


def cargo_limpo(cargo: str) -> str:
    """"CARGO VEREADOR" → "VEREADOR" (o portal novo põe "CARGO" na frente do nome do cargo) e "PVICE-PREFEITO" →
    "VICE-PREFEITO" (na Prefeitura de Salgadinho todo campo de texto vem com um "P" na frente)."""
    c = re.sub(r"^\s*CARGO\s+", "", re.sub(r"\s+", " ", cargo or "")).strip()
    return re.sub(r"^P(?=VICE|PREFEIT|VEREAD)", "", c)


def _json(s: Sessao, url: str):
    st, tipo, corpo = s.pedir(url, cabecalhos={"Accept": "application/json", "X-Requested-With": "XMLHttpRequest"})
    if st >= 400:
        return None
    try:
        return json.loads(corpo.decode("utf-8", "replace"))
    except ValueError:
        return None


# --- versão nova ---

def meses_novo(s: Sessao, b: str) -> set[tuple[int, int]] | None:
    anos = _json(s, f"{b}/folha/anos")
    if not isinstance(anos, list):
        return None
    out = set()
    for a in anos[:3]:
        for m in _json(s, f"{b}/folha/meses/{a}") or []:
            if str(m).isdigit() and 1 <= int(m) <= 12:
                out.add((int(a), int(m)))
    return out


def linhas_novo(s: Sessao, b: str, ano: int, mes: int, termo: str) -> list[dict]:
    out, pagina = [], 1
    while True:
        q = urllib.parse.urlencode({"ano": ano, "mes": mes, "busca": termo, "page": pagina, "perPage": POR_PAGINA})
        d = _json(s, f"{b}/folha/dados?{q}") or {}
        rows = d.get("rows") or []
        for r in rows:
            out.append({"nome": r.get("nome"), "cargo": cargo_limpo(r.get("cargo")), "situacao": r.get("descricao"),
                        "bruto": r.get("vencimentos"), "liquido": r.get("valor_liquido_f")})
        if not rows or pagina * POR_PAGINA >= int(d.get("total") or 0):
            return out
        pagina += 1


# --- versão antiga ---

def meses_antigo_da_pagina(pagina: str) -> tuple[list[int], list[int]]:
    """(anos, meses) dos `<select>` campoAno e campoMes da página."""
    def opcoes(nome):
        m = re.search(rf"<select[^>]*id=\"{nome}\"[^>]*>(.*?)</select>", pagina or "", re.S | re.I)
        return [int(v) for v in re.findall(r"<option[^>]*value=\"(\d+)\"", m.group(1) if m else "")]
    return opcoes("campoAno"), [m for m in opcoes("campoMes") if 1 <= m <= 12]


def meses_antigo(s: Sessao, b: str) -> set[tuple[int, int]]:
    pagina = s.texto(f"{b}/folha.php")
    anos, _ = meses_antigo_da_pagina(pagina)
    # o ano aberto pode não estar como <option> (vem selecionado no ?ano=): o atual é o do botão "Gerar CSV"
    m = re.search(r"folhaClass\.php\?ano=(\d{4})", pagina)
    if m and int(m.group(1)) not in anos:
        anos.insert(0, int(m.group(1)))
    out = set()
    for a in sorted(set(anos), reverse=True)[:3]:
        _, meses = meses_antigo_da_pagina(s.texto(f"{b}/folha.php?ano={a}"))
        out |= {(a, x) for x in meses}
    return out


def linhas_antigo(s: Sessao, b: str, ano: int, mes: int, termo: str) -> list[dict]:
    out, pagina = [], 1
    while True:
        q = urllib.parse.urlencode({"ano": ano, "mes": mes, "orgao": "", "current": pagina,
                                    "rowCount": POR_PAGINA_ANTIGA, "searchPhrase": termo})
        d = _json(s, f"{b}/folhaClass.php?{q}") or {}
        rows = d.get("rows") or []
        for r in rows:
            if str(r.get("tipo_folha") or "0") not in ("0", ""):
                continue
            out.append({"nome": r.get("nome"), "cargo": cargo_limpo(r.get("cargo")), "situacao": r.get("descricao"),
                        "bruto": r.get("vencimentos"), "liquido": r.get("valor_liquido")})
        if not rows or pagina * POR_PAGINA_ANTIGA >= int(d.get("total") or 0):
            return out
        pagina += 1


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao()
    b = base(orgao.get("link"))
    publicados = meses_novo(s, b)
    if publicados is not None:
        ler, fonte = linhas_novo, f"{b}/folha"
    else:
        publicados = meses_antigo(s, b)
        ler, fonte = linhas_antigo, f"{b}/folha.php"
    if not publicados:
        raise SemConsulta(f"a folha da Lógica App não lista nenhum mês em {fonte}")

    def buscar(ano: int, mes: int):
        if (ano, mes) not in publicados:
            return []
        regs = []
        for termo in TERMOS[orgao["orgao"]]:
            regs += ler(s, b, ano, mes, termo)
        # mês publicado, mas a busca não achou ninguém: marca o mês como publicado com uma linha que não é de mandato
        return regs or [{"nome": "", "cargo": ""}]

    linhas, resumo = percorrer(orgao, EMPRESA, fonte, meses, buscar)
    return linhas, resumo

