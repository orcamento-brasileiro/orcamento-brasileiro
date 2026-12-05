"""Ler tabelas HTML simples (para os robôs pequenos). Não é um robô (o nome começa com "_")."""

from __future__ import annotations

import html
import re


def texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def linhas(pagina: str, so_corpo: bool = True) -> list[list[str]]:
    """As células de cada `<tr>` (td), já sem tags. Com `so_corpo`, só depois do `<tbody>` (se houver)."""
    if so_corpo and "<tbody" in pagina:
        pagina = pagina.split("<tbody", 1)[1]
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S | re.I):
        c = [texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
        if c:
            out.append(c)
    return out
