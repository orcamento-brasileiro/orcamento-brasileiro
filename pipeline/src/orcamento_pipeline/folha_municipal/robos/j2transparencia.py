"""Robô da J2 Transparência (j2transparencia.com.br): portais `transparencia.<cidade>.al.leg.br` de Câmaras de AL.

O portal tem Recursos Humanos > Servidores (`/servidores/pesquisar.php?nome=&cargo=&mes=&ano=&regime=&orgao=`,
tabela com nome, cargo, órgão, total de proventos e líquido) e uma API pública documentada em `/lgpd/api.php`:
`GET /api/servidores.php?ano=AAAA&mes=M` devolve `{"Servidores": [{nome, cpf (mascarado), cargo, regime, orgao,
bruto, liquido, mes, ano}]}`, ou `null` quando o mês não tem folha. Sem captcha nem login. O robô lê a API, mês a mês,
e guarda só nome, cargo e valores (o CPF mascarado não é lido).

Em 06/12/2026, nas Câmaras de Belém e de Coité do Nóia, a lista de anos da tela está vazia e a API devolve `null` em
todos os meses de 2023 a 2026: a folha não foi carregada no portal. O robô então termina em `SemConsulta`
("nenhuma folha publicada"), e passa a coletar sozinho quando a Câmara carregar a folha.
"""

from __future__ import annotations

import json
from datetime import date
from urllib.parse import urlsplit

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:j2transparencia.com.br",)
EMPRESA = "j2transparencia"


def base(link: str) -> str:
    p = urlsplit((link or "").strip() if "://" in (link or "") else "https://" + (link or ""))
    if not p.netloc:
        raise SemConsulta(f"órgão sem endereço: {link!r}")
    return f"https://{p.netloc}"


def ler_api(corpo: str) -> list[dict]:
    try:
        d = json.loads(corpo or "null")
    except ValueError:
        return []
    regs = (d or {}).get("Servidores") if isinstance(d, dict) else d
    return [{"nome": r.get("nome"), "cargo": r.get("cargo"), "bruto": r.get("bruto"), "liquido": r.get("liquido"),
             "situacao": r.get("regime") or ""} for r in regs or [] if isinstance(r, dict)]


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple:
    s = s or Sessao(tempo=60)
    raiz = base(orgao["link"])

    def buscar(ano: int, mes: int):
        st, _, corpo = s.pedir(f"{raiz}/api/servidores.php?ano={ano}&mes={mes}")
        if st == 404:
            raise SemConsulta(f"{raiz} não tem a API de servidores da J2")
        if st >= 400:
            raise ConnectionError(f"{raiz}/api/servidores.php: {st}")
        return ler_api(corpo.decode("utf-8", "replace"))

    try:
        return percorrer(orgao, EMPRESA, f"{raiz}/servidores/", meses, buscar, hoje=hoje)
    except SemConsulta as e:
        if "nenhuma folha publicada" in str(e):
            raise SemConsulta(f"o portal da J2 ({raiz}) tem a consulta de servidores, mas nenhuma folha carregada "
                              "(a API devolve null em todos os meses)") from None
        raise
