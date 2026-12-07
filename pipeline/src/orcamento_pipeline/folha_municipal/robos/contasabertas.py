"""Robô do portal Contas Abertas (contasabertas.inf.br, Web Mídias), achado em 05/12/2026 na Câmara de Crucilândia (MG).

Sem captcha nem login, uma API JSON que precisa do cookie da entidade:
1. `GET /entidade/<entidade>/servidores/folha-de-pagamento/` escolhe a entidade na sessão (sem isso a API dá erro).
2. `GET /api/servidores/lista-de-servidores/index.php?anoReferencia=AAAA` → {"results": [{matricula, nome,
   cargo: {descricao}, vínculo, departamento, admissão}]}.
3. `GET /api/servidores/folha-de-pagamento/index.php?anoReferencia=AAAA&matriculaServidor=<mat>` → os meses do ano
   da pessoa: proventos (salario), descontos (previdência, IRPF, outros) e líquido. Sem CPF.
O robô só abre a folha de quem tem cargo de mandato; lê o ano atual e o anterior.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import date

from ..comum import SemConsulta, mandato
from ._mensal import DO_ORGAO, Sessao, num, percorrer

EMPRESAS = ("outra:contasabertas.inf.br",)
RAIZ = "https://contasabertas.inf.br"


def entidade(link: str) -> str:
    m = re.search(r"contasabertas\.inf\.br/entidade/([^/?#]+)", link or "")
    if not m:
        raise SemConsulta(f"o link não diz a entidade do Contas Abertas: {link}")
    return m.group(1)


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    ent = entidade(orgao["link"])
    s = s or Sessao(cabecalhos={"Accept": "application/json"})
    hoje = hoje or date.today()
    s.pedir(f"{RAIZ}/entidade/{ent}/servidores/folha-de-pagamento/")

    def api(caminho):
        st, _, corpo = s.pedir(RAIZ + "/api/servidores/" + caminho)
        if st >= 400:
            raise ConnectionError(f"{RAIZ}/api/servidores/{caminho}: {st}")
        try:
            return json.loads(corpo or b"{}")
        except ValueError:
            raise SemConsulta(f"a API do Contas Abertas não respondeu JSON para {ent}") from None

    por_mes = defaultdict(list)
    for ano in (hoje.year, hoje.year - 1):
        for p in api(f"lista-de-servidores/index.php?anoReferencia={ano}").get("results") or []:
            cargo = str((p.get("cargo") or {}).get("descricao") or "")
            if mandato(cargo) not in DO_ORGAO[orgao["orgao"]]:
                continue
            for m in api(f"folha-de-pagamento/index.php?anoReferencia={ano}&matriculaServidor={p['matricula']}"
                         ).get("results") or []:
                mes = (m.get("mes") or {}).get("codigo")
                if mes:
                    por_mes[(ano, int(mes))].append({
                        "nome": p.get("nome"), "cargo": cargo, "bruto": num((m.get("proventos") or {}).get("salario")),
                        "liquido": m.get("liquido"), "situacao": (p.get("vinculo") or {}).get("descricao", "")
                        if isinstance(p.get("vinculo"), dict) else str(p.get("vinculo") or "")})
    return percorrer(orgao, "outra:contasabertas.inf.br", f"{RAIZ}/entidade/{ent}/servidores/folha-de-pagamento/",
                     meses, lambda a, m: por_mes.get((a, m)), hoje=hoje)
