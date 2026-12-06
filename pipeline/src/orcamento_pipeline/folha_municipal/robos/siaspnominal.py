"""Robô da versão de 2026 dos sites da SIASP (RN) com `servidores_nominal.php` (São Miguel, Luís Gomes, Severiano Melo,
Almino Afonso, Caicó, Rafael Godeiro). O robô `epublica` lê as duas versões anteriores (`/servidores_nominal/export`
e `recursoshumanos.php?funcao=`); nesta, as duas devolvem página de erro ou tabela vazia.

Sem login. O site tem um Turnstile (Cloudflare) só no formulário de satisfação do rodapé ("Qual o seu nível de
satisfação com essa página?"); a consulta da folha não passa por ele, e o robô não toca nesse formulário.

1. `servidores_nominal.php?ANO=AAAA` traz os botões de exportação do ano, com assinatura: o JSON
   (`relatorio.php?...&exp=json`) lista quem recebeu no ano, com "Vínculo" ("05 - ELETIVO") e "Cargo", sem valores.
   O robô só tira dele o código do vínculo eletivo (muda de um site para outro: 05, 07...).
2. `servidores_nominal.php?ANO=AAAA&MES=MMFN&vinculo=<código>` é a lista do mês, já filtrada (30 por página): cada
   `<td data-title=...>` traz Servidor, Cargo, Matrícula e "Remuneração" (um comentário da página diz que é o total de
   proventos, o bruto). O link "Mais" de cada linha (`recursoshumanos.php?id=<matrícula>&MES=MMFN&ANO=AAAA`) confirma o
   mês. Não há líquido na lista: fica vazio. Só a folha normal (FN) entra.

Quando o site não tem nenhum ano com folha (a lista de exercícios vem vazia e o JSON do ano vem `[]`), o órgão fica
sem consulta.
"""

from __future__ import annotations

import html as html_mod
import json
import re
import urllib.parse

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("siaspnominal",)
EMPRESA = "siaspnominal"
POR_PAGINA = 30


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def raiz(link: str) -> str:
    p = urllib.parse.urlsplit(link or "")
    if not p.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{p.scheme or 'https'}://{p.netloc}"


def link_json(pagina: str) -> str | None:
    m = re.search(r"""(relatorio\.php\?[^"'\s<>]+exp=json)""", pagina or "")
    return html_mod.unescape(m.group(1)) if m else None


def codigo_eletivo(dados: list) -> str | None:
    for x in dados or []:
        m = re.match(r"\s*(\d+)\s*-\s*ELETIV", str(x.get("Vínculo") or ""), re.I)
        if m:
            return m.group(1)
    return None


def linhas_da_lista(pagina: str, ano: int, mes: int) -> list[dict]:
    out = []
    for tr in re.findall(r"<tr\b.*?</tr>", pagina or "", re.S | re.I):
        sem_comentario = re.sub(r"<!--.*?-->", "", tr, flags=re.S)
        cel = {t.lower(): _texto(v) for t, v in
               re.findall(r"<td\b[^>]*data-title=['\"]([^'\"]+)['\"][^>]*>(.*?)</td>", sem_comentario, re.S | re.I)}
        if not cel.get("servidor"):
            continue
        m = re.search(r"recursoshumanos\.php\?id=[^&'\"]*&(?:amp;)?MES=(\d{2})(\w*)&(?:amp;)?ANO=(\d{4})", tr)
        if m and ((int(m.group(3)), int(m.group(1))) != (ano, mes) or m.group(2).upper() != "FN"):
            continue
        out.append({"nome": cel["servidor"], "cargo": cel.get("cargo"), "situacao": cel.get("vínculo"),
                    "bruto": cel.get("remuneração"), "liquido": None})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao()
    base = raiz(orgao.get("link"))
    lista = base + "/servidores_nominal.php"
    codigos: dict[int, str | None] = {}

    def eletivo(ano: int) -> str | None:
        if ano not in codigos:
            j = link_json(s.texto(f"{lista}?ANO={ano}"))
            codigos[ano] = codigo_eletivo(json.loads(s.texto(f"{base}/{j}") or "[]")) if j else None
        return codigos[ano]

    def buscar(ano: int, mes: int):
        cod = eletivo(ano)
        if not cod:
            return []
        out = []
        for pag in range(1, 5):
            q = {"ANO": ano, "MES": f"{mes:02d}FN", "vinculo": cod}
            if pag > 1:
                q["pag"] = pag
            pagina = s.texto(f"{lista}?{urllib.parse.urlencode(q)}")
            out += linhas_da_lista(pagina, ano, mes)
            total = re.search(r"Foram encontrados (\d+) registros", pagina)
            if not total or int(total.group(1)) <= pag * POR_PAGINA:
                break
        return out

    linhas, resumo = percorrer(orgao, EMPRESA, lista, meses, buscar)
    return linhas, resumo
