"""Robô do Portal da Transparência da DBSeller (e-cidade) em Angular: `<portal>/#/folha-pagamento`.

O mesmo portal da Prefeitura de Niterói (`robos/niteroi.py`, que usa as funções daqui), achado em 06/12/2026 também em
Valença (RJ), Brochier, Itaqui e Sapiranga (RS). O site é um Angular sobre a API do portal (CakePHP) em `<portal>/api/`,
sem login:
- `api/folha_pagamentos` (HTML): o seletor `#FiltroInstituicao` com as instituições do portal (prefeitura, Câmara,
  fundos de previdência); a Câmara às vezes está no portal da Prefeitura e vice-versa;
- `api/folha_pagamentos/getAnos/<inst>` e `getMeses/<ano>/<inst>`: os anos e meses publicados (chave = número);
- `api/folha_pagamentos/getCargos/<ano>/<mês>/<inst>`: os cargos do mês;
- `POST api/folha_pagamentos/pesquisar` (instituicao, ano, mes, demitidos, cargo, ...): `{"rows": [{id, nome, cargo,
  lotacao, cpf (mascarado), vinculo, totalBruto}]}`;
- `api/folha_pagamentos/view/<id>`: o detalhe, com "Total Bruto" e "Total Descontos" da folha de salário.
Na versão mais antiga (Brochier, Câmara de Sapiranga) a pesquisa devolve as linhas no formato do jqGrid:
`{"rows": [{"id": ..., "cell": [matrícula, nome, cargo, lotação]}]}`.
O robô pede só os cargos de mandato de cada mês e, de cada pessoa, o detalhe: bruto = Total Bruto e líquido = Total
Bruto − Total Descontos. O CPF mascarado da lista não é lido.

Algumas instalações põem o reCAPTCHA do Google no formulário da folha (`data-sitekey` na página `api/folha_pagamentos`;
Câmara de Tramandaí): aí o órgão fica `sem-consulta`, sem chamar a pesquisa.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta, mandato, sem_acento
from ._mensal import DO_ORGAO, Sessao, num, percorrer
from ._tabela import texto

EMPRESAS = ("dbseller",)
XHR = {"X-Requested-With": "XMLHttpRequest"}
_CAMARA = re.compile(r"CAMARA|LEGISLATIV")
_PREFEITURA = re.compile(r"PREFEITURA|MUNICIPIO|EXECUTIVO")
_FORA = re.compile(r"FUNDO|FUNDACAO|INSTITUTO|PREVID|APOSENT|AUTARQ|CONSORCIO|HOSPITAL|SAAE|AGUA")


def instituicoes(pagina: str) -> list[tuple[str, str]]:
    """[(valor, nome)] do seletor `#FiltroInstituicao`."""
    i = pagina.find("FiltroInstituicao")
    if i < 0:
        return []
    return [(v, texto(rotulo)) for v, rotulo in
            re.findall(r"<option[^>]*value=\"([^\"]+)\"[^>]*>([^<]*)", pagina[i:pagina.find("</select>", i)])]


def instituicao(pagina: str, nome: str) -> str | None:
    """O valor da instituição de nome exato."""
    return next((v for v, rotulo in instituicoes(pagina) if rotulo.upper() == nome), None)


def do_orgao(pagina: str, orgao: str) -> tuple[str, str] | None:
    """(valor, nome) da instituição do órgão: a Câmara pelo nome; a prefeitura pelo nome do município, sem fundos."""
    for v, rotulo in instituicoes(pagina):
        t = sem_acento(rotulo)
        if _FORA.search(t):
            continue
        if orgao == "camara" and _CAMARA.search(t):
            return v, rotulo
        if orgao == "prefeitura" and _PREFEITURA.search(t) and not _CAMARA.search(t):
            return v, rotulo
    return None


def ler_detalhe(pagina: str) -> tuple[float | None, float | None]:
    """(bruto, líquido) da folha de salário do detalhe; líquido = Total Bruto − descontos.

    As versões do e-cidade escrevem o rótulo dos descontos de jeitos diferentes ("Total Descontos",
    "Descontos Obrigatórios", "Total de Descontos")."""
    i = pagina.find("tipo-folha salario")
    parte = pagina[i:] if i >= 0 else pagina
    total = {}
    for rotulo, valor in re.findall(
            r"<td>\s*(?:<strong>)?\s*(Total Bruto|Total Descontos|Total de Descontos|Descontos Obrigat[oó]rios)"
            r"\s*(?:</strong>)?\s*</td>\s*<td[^>]*>.*?</td>\s*<td[^>]*>(.*?)</td>", parte, re.S):
        total.setdefault(rotulo, num(texto(valor)))
    bruto = total.get("Total Bruto")
    desc = next((total[r] for r in ("Total Descontos", "Total de Descontos", "Descontos Obrigatórios")
                 if r in total), None)
    return bruto, (round(bruto - desc, 2) if bruto is not None and desc is not None else None)


def portal(link: str) -> str:
    """A raiz do portal (`https://<host>/`), a partir do link `.../#/folha-pagamento` ou de qualquer página dele."""
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link!r}")
    return f"{u.scheme or 'https'}://{u.netloc}/"


def coletar_portal(orgao: dict, meses: int, site: str, inst: str, empresa: str, s: Sessao,
                   hoje: date | None = None) -> tuple[list, dict]:
    """A coleta, com a instituição já escolhida."""
    api = site + "api/"
    anos = {int(a) for a in (json.loads(s.texto(f"{api}folha_pagamentos/getAnos/{inst}", cabecalhos=XHR)) or {})}
    quero = DO_ORGAO[orgao["orgao"]]
    meses_ano: dict[int, set[int]] = {}

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in anos:
            return []
        if ano not in meses_ano:
            d = json.loads(s.texto(f"{api}folha_pagamentos/getMeses/{ano}/{inst}", cabecalhos=XHR)) or {}
            meses_ano[ano] = {int(k) for k in (d if isinstance(d, dict) else {})}
        if mes not in meses_ano[ano]:
            return []
        d = json.loads(s.texto(f"{api}folha_pagamentos/getCargos/{ano}/{mes}/{inst}", cabecalhos=XHR)) or {}
        cargos = [c for c in (d.values() if isinstance(d, dict) else d) if mandato(c) in quero]
        out = [{"nome": "", "cargo": ""}]   # o mês está publicado, mesmo sem cargo de mandato
        for cargo in cargos:
            form = {"instituicao": inst, "ano": ano, "mes": mes, "demitidos": "0", "cargo": cargo, "lotacao": "",
                    "vinculo": "", "matricula": "", "nome": "", "sidx": "Servidor.nome", "sord": "asc", "page": "1",
                    "rows": "9999"}
            r = json.loads(s.texto(api + "folha_pagamentos/pesquisar", form, cabecalhos=XHR))
            for x in r.get("rows") or []:
                if isinstance(x.get("cell"), list) and len(x["cell"]) >= 3:   # versão antiga: [matrícula, nome, cargo, ...]
                    x = {"id": x.get("id"), "nome": x["cell"][1], "cargo": x["cell"][2]}
                bruto, liquido = ler_detalhe(s.texto(f"{api}folha_pagamentos/view/{urllib.parse.quote(str(x['id']))}",
                                                     cabecalhos=XHR))
                out.append({"nome": x.get("nome"), "cargo": x.get("cargo"),
                            "bruto": bruto if bruto is not None else x.get("totalBruto"), "liquido": liquido,
                            "situacao": x.get("vinculo", "")})
        return out

    return percorrer(orgao, empresa, site + "#/folha-pagamento", meses, buscar, hoje=hoje)


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    site = portal(orgao.get("link"))
    s = s or Sessao(pausa=0.8, tempo=60)
    pagina = s.texto(site + "api/folha_pagamentos")
    # Alguns portais põem o reCAPTCHA só na tela (Angular); a API segue aberta (Câmara de Tramandaí, 12/12/2026).
    # Se o servidor de fato exigir o captcha, as chamadas abaixo respondem 403 e viram SemConsulta.
    achou = do_orgao(pagina, orgao["orgao"])
    if not achou:
        raise SemConsulta(f"a {orgao['orgao']} não está entre as instituições do portal: "
                          + "; ".join(r for _, r in instituicoes(pagina)) or "nenhuma")
    try:
        linhas, resumo = coletar_portal(orgao, meses, site, achou[0], EMPRESAS[0], s, hoje)
    except Exception as erro:  # noqa: BLE001 — só interessa quando a tela tem reCAPTCHA
        if "data-sitekey" in pagina:
            raise SemConsulta(f"a consulta da folha ({site}#/folha-pagamento) pede o reCAPTCHA do Google "
                              f"e a API o exige: {erro}") from None
        raise
    return linhas, {**resumo, "consulta": f"{resumo['consulta']} ({achou[1]})"}
