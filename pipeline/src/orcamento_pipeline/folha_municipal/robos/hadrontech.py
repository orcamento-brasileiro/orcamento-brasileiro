"""Robô do "Portal da Transparência compliance TCE PI" da Hadron Tech (hadrontech.com.br), de Câmaras e prefeituras do
Piauí: `transparencia.<órgão>.pi.leg.br/public/human-resources` (ou `/public/payroll`, `/public/staff-roll`). Achado em
06/12/2026.

A página é um SPA Angular que lê uma API JSON aberta, sem login nem captcha, em `api.<mesmo endereço>/v1/`:
- `gestao-pessoal/folha-pagamento?ano=AAAA&mes=M&page=N&per_page=100`: uma linha por pessoa e tipo de folha, com
  `nome_servidor`, `tipo_folha.descricao` ("Normal", 13º...), `remuneracao_total` (o bruto), `remuneracao_liquida`
  e `prestacao_conta` (ano e mês). O CPF vem mascarado e o robô não o lê. `meta.last_page` diz quantas páginas há e
  `meta.ultima_competencia` o último mês publicado. Sem `ano` e `mes` a API responde 422.
- `gestao-pessoal/relacao-nominal-servidores`: nome e lotação ("CAMARA MUNICIPAL VEREADORES"), sem cargo.

A folha não tem cargo. O robô fica com as linhas cujo nome é idêntico (sem acento) ao de um eleito de 2024 do órgão
no TSE, como o `fiorilli` faz quando falta o cargo; o cargo gravado é o do TSE. Assim fica de fora quem tem o nome
escrito de outro jeito na folha e quem não está na lista do TSE (suplente que assumiu). Só a folha "Normal" entra, e
a linha com bruto e líquido zerados (uma segunda matrícula ao lado da que paga) fica de fora.
"""

from __future__ import annotations

import json
import urllib.parse
from datetime import date

from ..comum import SemConsulta, eleitos_2024, so_letras
from ._mensal import DO_ORGAO, Sessao, percorrer

EMPRESAS = ("hadrontech",)
CAMINHO = "/v1/gestao-pessoal/folha-pagamento"
POR_PAGINA = 100
CARGOS_TSE = {"prefeito": "PREFEITO", "vice-prefeito": "VICE-PREFEITO", "vereador": "VEREADOR"}


def api(link: str) -> str:
    """https://api.<endereço do portal>: transparencia.x.pi.leg.br -> api.transparencia.x.pi.leg.br."""
    host = urllib.parse.urlsplit(link.strip()).netloc
    if not host:
        raise SemConsulta(f"link sem endereço: {link}")
    if not host.startswith("api."):
        host = "api." + host
    return f"https://{host}"


def pelo_nome(orgao: dict) -> dict[str, str]:
    """{nome sem acento: cargo do TSE} dos eleitos de 2024 do órgão."""
    quero = {CARGOS_TSE[m] for m in DO_ORGAO[orgao["orgao"]]}
    return {so_letras(n): c for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if c in quero}


def registros(dados: list[dict], nomes: dict[str, str]) -> list[dict]:
    out = []
    for x in dados:
        tipo = ((x.get("tipo_folha") or {}).get("descricao") or "").strip().upper()
        if tipo not in ("NORMAL", "MENSAL"):
            continue
        if not x.get("remuneracao_total") and not x.get("remuneracao_liquida"):
            continue   # matrícula zerada ao lado da que paga (Morro Cabeça no Tempo, jan e fev/2025)
        nome = (x.get("nome_servidor") or "").strip()
        cargo = nomes.get(so_letras(nome))
        out.append({"nome": nome, "cargo": f"{cargo} (pelo nome, TSE 2024)" if cargo else "",
                    "bruto": x.get("remuneracao_total"), "liquido": x.get("remuneracao_liquida")})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    url = api(orgao.get("link") or "") + CAMINHO
    nomes = pelo_nome(orgao)
    if not nomes:
        raise SemConsulta("a folha não tem cargo e não há eleitos de 2024 (TSE) para achar pelo nome")
    s = s or Sessao(pausa=0.4, tempo=60, cabecalhos={"Accept": "application/json"})

    def pagina(ano: int, mes: int, n: int) -> dict:
        q = urllib.parse.urlencode({"ano": ano, "mes": mes, "page": n, "per_page": POR_PAGINA})
        st, _, corpo = s.pedir(f"{url}?{q}")
        if st >= 400:
            raise ConnectionError(f"{url}?{q}: {st}")
        return json.loads(corpo)

    ultima = {}

    def buscar(ano: int, mes: int) -> list[dict]:
        d = pagina(ano, mes, 1)
        ultima.update((d.get("meta") or {}).get("ultima_competencia") or {})
        dados = list(d.get("data") or [])
        for n in range(2, int((d.get("meta") or {}).get("last_page") or 1) + 1):
            dados += pagina(ano, mes, n).get("data") or []
        regs = registros(dados, nomes)
        if dados and not any(r["cargo"] for r in regs):
            return regs or [{"nome": "", "cargo": ""}]   # mês publicado, sem eleito achado pelo nome
        return regs

    try:
        return percorrer(orgao, "hadrontech", url, meses, buscar, hoje=hoje)
    except SemConsulta as e:
        if ultima.get("ano"):
            raise SemConsulta(f"{e} (a última folha publicada é de {int(ultima['mes']):02d}/{ultima['ano']})") from e
        raise
