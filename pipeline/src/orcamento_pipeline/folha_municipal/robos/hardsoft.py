"""Robô do portal da transparência da Hardsoft (transparencia-<entidade>.hardsoftsistemas.com), visto em 07/12/2026
na Câmara (cacequicm) e na prefeitura (cacequipm) de Cacequi (RS).

Sem captcha nem login; tudo por GET em HTML:
1. `/pessoal/folha/funcao?exercicio=<ano>&mes=<mês>` ("Folha Por Função"): uma linha por função com código,
   descrição, quantidade, proventos, descontos, líquido e o link `/pessoal/folha/detalhes/funcao/<ano>/<mês>/<id>`.
   Esta lista está errada no portal: cada id aparece várias vezes com descrições de outras entidades (na prefeitura,
   o id 1 sai como "PREFEITO", "SERVENTE", "VEREADOR"...) e os totais não batem (PREFEITO com 1 pessoa e
   R$ 1,8 milhão em 11/2026). Dela só se tiram os ids cuja descrição (alguma delas) é de mandato do órgão; descrição e totais não são usados.
2. `/pessoal/folha/detalhes/funcao/<ano>/<mês>/<id>`: as pessoas da função no mês (inscrição, matrícula, nome,
   admissão, proventos, descontos, líquido) e o link do contracheque `/pessoal/folha/contracheque/<ano>/<mês>/<n>`.
   Um mês conta como publicado só se algum eleito do órgão tem contracheque com remuneração do mês: em 07/12/2026
   a Câmara já mostra dezembro/2026, mas só com o 13º dos servidores e sem os vereadores.
3. O contracheque traz o "Cargo / Função" de verdade (é dele que vem o cargo) e os eventos (código, descrição,
   referência, vencimentos, descontos), com os totais no rodapé. Os descontos pessoais vêm somados numa linha
   "Informações Privadas". Nenhuma página mostra CPF.

O portal não separa 13º nem férias numa folha à parte: entram como eventos no contracheque do mês (na
prefeitura, "13º PRIMEIRA PARC." em julho e "13º SALÁRIO" em novembro/2026 e dezembro/2025; na Câmara, em
dezembro). O bruto aqui é a soma dos vencimentos sem os eventos de 13º,
férias (e 1/3) e adiantamento; quando o mês teve 13º ou férias, o líquido fica vazio, porque os descontos do portal
(INSS, IR, "Informações Privadas") vêm somados e não dá para separar a parte do mês. O "ADIANTAMENTO SALARIAL" da
Câmara (11/2026) volta descontado no mesmo contracheque (o líquido não muda), por isso só sai do bruto.

O id de cada função é guardado com o cargo do primeiro contracheque visto: função que não é de mandato não é
aberta de novo nos outros meses.
"""

from __future__ import annotations

import html
import re
import urllib.parse
from datetime import date

from ..comum import Linha, SemConsulta, mandato
from ._mensal import DO_ORGAO, Sessao, num, percorrer

EMPRESAS = ("outra:hardsoftsistemas.com",)   # valores da coluna `empresa` do orgaos.csv que este robô atende
# eventos que não são a remuneração do mês
# ("13º SALÁRIO", "13º SALARIO", "13º PRIMEIRA PARC.", "DECIMO TERCEIRO", "GRATIFICAÇÃO NATALINA")
_DECIMO = re.compile(r"(^|\W)13\s*[º°ªoO]|(^|\W)13\s+(SAL|PARC|ADIANT)|D[EÉ]CIMO\s+TERCEIRO|NATALIN", re.I)
_FERIAS = re.compile(r"F[EÉ]RIAS|1\s*/\s*3\s+CONST|TER[CÇ]O\s+CONST|ABONO\s+PECUNI", re.I)
_ADIANTAMENTO = re.compile(r"ADIANTAMENTO", re.I)


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _celulas(tr: str) -> list[str]:
    return [_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]


def base_do_link(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not (u.hostname or "").endswith(".hardsoftsistemas.com"):
        raise SemConsulta(f"o link não é de um portal da Hardsoft (hardsoftsistemas.com): {link}")
    return f"https://{u.hostname}"


# --- leitura das páginas ---

def funcoes(pagina: str) -> dict[str, set[str]]:
    """{id da função: descrições que o portal mostra para ele} da "Folha Por Função"."""
    out: dict[str, set[str]] = {}
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S | re.I):
        m = re.search(r"/pessoal/folha/detalhes/funcao/\d{4}/\d{1,2}/(\d+)", tr)
        c = _celulas(tr)
        if m and len(c) >= 2:
            out.setdefault(m.group(1), set()).add(c[1])
    return out


def pessoas(pagina: str) -> list[dict]:
    """As pessoas da função no mês: nome, proventos, descontos, líquido e o caminho do contracheque."""
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S | re.I):
        m = re.search(r"/pessoal/folha/contracheque/\d{4}/\d{1,2}/\d+", tr)
        c = _celulas(tr)
        if not m or len(c) < 7:
            continue
        # Inscrição, Matrícula, Nome, Admissão, Proventos, Descontos, Líquido, Ação
        out.append({"nome": c[2], "proventos": num(c[4]), "descontos": num(c[5]), "liquido": num(c[6]),
                    "contracheque": m.group(0)})
    return out


def contracheque(pagina: str) -> dict:
    """{cargo, eventos: [(descrição, vencimento, desconto)], proventos, descontos} do contracheque."""
    m = re.search(r"Cargo\s*/\s*Fun[çc][ãa]o\s*</[^>]+>\s*<[^>]+>([^<]*)<", pagina, re.I)
    cargo = _texto(m.group(1)) if m else ""
    i = pagina.find("DESCRIÇÃO DO EVENTO")
    corpo = pagina[i:] if i >= 0 else ""
    eventos, proventos, descontos = [], None, None
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", corpo, re.S | re.I):
        c = _celulas(tr)
        if len(c) >= 5:
            eventos.append((c[1], num(c[3]) if c[3] != "-" else None, num(c[4]) if c[4] != "-" else None))
        elif len(c) == 3 and c[0].upper().startswith("TOTAIS"):
            proventos, descontos = num(c[1]), num(c[2])
    return {"cargo": cargo, "eventos": eventos, "proventos": proventos, "descontos": descontos}


def valores(p: dict, cc: dict) -> tuple[float | None, float | None]:
    """(bruto, líquido) do mês: os vencimentos sem 13º, férias e adiantamento; líquido vazio se teve 13º ou férias."""
    venc = [(d, v) for d, v, _ in cc["eventos"] if v]
    if not venc:  # contracheque sem eventos: fica o que a lista mostra
        return p["proventos"], p["liquido"]
    fora = [(d, v) for d, v in venc if _DECIMO.search(d) or _FERIAS.search(d)]
    bruto = round(sum(v for d, v in venc if not (_DECIMO.search(d) or _FERIAS.search(d) or
                                                   _ADIANTAMENTO.search(d))), 2)
    liquido = None if fora else p["liquido"]
    return bruto, liquido


# --- coleta ---

def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    base = base_do_link(orgao.get("link", ""))
    s = s or Sessao(pausa=0.5, tempo=60)
    quero = DO_ORGAO[orgao["orgao"]]
    cargo_do_id: dict[str, str] = {}   # id da função -> cargo do contracheque (o mesmo em todos os meses)

    def buscar(ano: int, mes: int) -> list[dict]:
        lista = funcoes(s.texto(f"{base}/pessoal/folha/funcao?exercicio={ano}&mes={mes}"))
        ids = [i for i, descs in lista.items() if any(mandato(d) in quero for d in descs)
               and (i not in cargo_do_id or mandato(cargo_do_id[i]) in quero)]
        out = []
        for i in sorted(ids, key=int):
            gente = pessoas(s.texto(f"{base}/pessoal/folha/detalhes/funcao/{ano}/{mes}/{i}"))
            if not gente:
                continue
            if i not in cargo_do_id:
                cargo_do_id[i] = contracheque(s.texto(base + gente[0]["contracheque"]))["cargo"]
            if mandato(cargo_do_id[i]) not in quero:
                continue
            for p in gente:
                cc = contracheque(s.texto(base + p["contracheque"]))
                bruto, liquido = valores(p, cc)
                if not bruto:   # contracheque só de 13º ou férias: não é a folha do mês
                    continue
                out.append({"nome": p["nome"], "cargo": cc["cargo"] or cargo_do_id[i], "bruto": bruto,
                            "liquido": liquido, "situacao": ""})
        return out

    return percorrer(orgao, "hardsoft", f"{base}/pessoal/folha/funcao", meses, buscar, hoje=hoje)
