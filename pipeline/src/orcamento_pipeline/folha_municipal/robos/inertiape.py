"""Robô do portal Laravel/Inertia de Pernambuco com `/transparencia/recursos-humanos/remuneracao` (Câmaras de Granito,
Salgueiro, Santa Maria da Boa Vista, Sertânia e Trindade; Prefeitura de Granito). A empresa não se identifica no site.

Sem captcha nem login. A página traz a lista no atributo `data-page` (JSON do Inertia, 15 por página), mas tem um
botão de exportação aberto, um endereço por mês:
`/transparencia/recursos-humanos/remuneracao/export/json?ano=AAAA&mes=M&tipo_folha=0` → `{"tipo", "periodo",
"total_registros", "registros": [...]}`, o mês inteiro de uma vez, cada linha com "Nome do Servidor",
"Cargo / Função", "Vínculo", "Competência" ("Agosto/2026"), "Tipo de Folha", "Vantagens" (o bruto, "R$ 6.954,92"),
"Descontos" e "Líquido". A linha traz o CPF mascarado: o robô não lê.

Quando o mês pedido ainda não existe, o portal devolve o último mês publicado (a Prefeitura de Granito respondeu
"Julho" a um pedido de setembro): o robô confere a "Competência" de cada linha e descarta as de outro mês. Só a folha
"Normal" entra (tipo_folha=0; 13º e folha extra ficam de fora).

Algumas Câmaras do mesmo sistema (Araripina, Cabrobó, Cedro, Ipubi, Lagoa Grande, Ouricuri, Serra Talhada e Surubim, em
PE; Borba, Manacapuru e Parintins, no AM; 21/12/2026) respondem 403 a qualquer programa, com uma página que só manda o
navegador recarregar o mesmo endereço por JavaScript: uma verificação anti-robô. O robô não tenta passar por ela; anota
a barreira (`anti-robo`) para o índice de transparência e o órgão fica como erro, com o motivo.
"""

from __future__ import annotations

import json
import urllib.parse

from ..comum import SemConsulta, anotar_barreira
from ._mensal import Sessao, percorrer

EMPRESAS = ("inertiape",)
EMPRESA = "inertiape"
CAMINHO = "/transparencia/recursos-humanos/remuneracao"
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]


def raiz(link: str) -> str:
    p = urllib.parse.urlsplit(link or "")
    if not p.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{p.scheme or 'https'}://{p.netloc}"


def competencia(texto: str) -> tuple[int, int] | None:
    """"Agosto/2026" → (2026, 8)."""
    mes, _, ano = (texto or "").strip().lower().partition("/")
    if mes not in MESES or not ano.strip().isdigit():
        return None
    return int(ano), MESES.index(mes) + 1


def linhas_do_mes(dados: dict, ano: int, mes: int) -> list[dict]:
    out = []
    for x in dados.get("registros") or []:
        if competencia(x.get("Competência")) != (ano, mes):
            continue
        if (x.get("Tipo de Folha") or "Normal").strip().lower() != "normal":
            continue
        out.append({"nome": x.get("Nome do Servidor"), "cargo": x.get("Cargo / Função"),
                    "situacao": x.get("Vínculo"), "bruto": x.get("Vantagens"), "liquido": x.get("Líquido")})
    return out


def anti_robo(status: int, corpo: bytes) -> bool:
    """403 com a página que só recarrega o mesmo endereço por JavaScript (a verificação anti-robô)."""
    return status == 403 and b"window.location.href" in corpo[:2000]


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao()
    base = raiz(orgao.get("link")) + CAMINHO
    exportar = base + "/export/json"

    def buscar(ano: int, mes: int):
        st, tipo, corpo = s.pedir(f"{exportar}?ano={ano}&mes={mes}&tipo_folha=0")
        if st == 404:
            raise SemConsulta(f"o portal não tem a exportação da folha: {exportar}")
        if anti_robo(st, corpo):
            anotar_barreira("anti-robo")
            raise ConnectionError(f"o portal responde 403 a robôs (a página só manda recarregar por JavaScript, "
                                  f"uma verificação anti-robô): {exportar}")
        if st >= 400:
            raise ConnectionError(f"{exportar}: {st}")
        if "json" not in (tipo or ""):
            raise ConnectionError(f"{exportar}: resposta {tipo or 'sem tipo'}, não JSON")
        return linhas_do_mes(json.loads(corpo.decode("utf-8")), ano, mes)

    return percorrer(orgao, EMPRESA, base, meses, buscar)
