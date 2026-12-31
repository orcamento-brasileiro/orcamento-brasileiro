"""Quantas pessoas moram em cada cidade e estado, para os valores por morador (IBGE).

O SICONFI manda a população junto com as contas, mas a de 2024 em diante está parada: é a prévia do Censo, com
os dados coletados até 25/12/2022, 207,8 milhões de pessoas no Brasil. O Censo, quando terminou, contou bem mais
gente em muitas cidades (Boa Vista tinha 408 mil na prévia e tem 485 mil na estimativa de 2025). Por isso, de 2024
em diante, o site divide as contas de cada ano pela estimativa que o IBGE publicou para o mesmo ano (tabela 6579).

- Antes de 2024 fica a população que veio com as contas: `do_ano` devolve o valor recebido.
- A estimativa de um ano sai no fim de agosto. Até lá, o ano em andamento usa a do ano anterior.
- Sem estimativa do IBGE para o lugar (um município criado depois daquele ano), fica a do SICONFI.

A lista vem da API do IBGE uma vez por execução. Se ela recusar a conexão, vale a cópia que vai até o ano mais
recente: a da última vez que deu certo (data/raw/ibge/, que a publicação guarda de uma vez para a outra) ou a do
repositório, pipeline/referencia/moradores.json: {"fonte": …, "anos": {"2025": {"14": 738772, "1400100": …}}}.

As taxas ano a ano (homicídios) usam outro arquivo, menor e desde 2015: ver populacao.py.
"""

from __future__ import annotations

import json
import urllib.request
from datetime import date
from functools import lru_cache
from pathlib import Path

from .fontes import CONTEXTO_TLS, USER_AGENT

RAIZ = Path(__file__).resolve().parents[3]
BRUTO = RAIZ / "data" / "raw" / "ibge" / "moradores.json"
REFERENCIA = RAIZ / "pipeline" / "referencia" / "moradores.json"
API = "https://servicodados.ibge.gov.br/api/v3/agregados/{tabela}/periodos/{anos}/variaveis/{var}?localidades=N3[all]|N6[all]"
FONTE = "IBGE: estimativas da população (tabela 6579)"
PRIMEIRO_ANO = 2024
MINIMO_DE_LUGARES = 5_500   # 27 estados e 5.570 municípios: uma resposta com menos veio pela metade

Anos = dict[str, dict[str, int]]


def consultar(tabela: int, anos: list[int], var: int) -> Anos:
    """{ano: {código do IBGE: pessoas}} de todos os estados e municípios. Ano que o IBGE não tem não vem."""
    url = API.format(tabela=tabela, anos="|".join(map(str, anos)), var=var)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=300, context=CONTEXTO_TLS) as resp:
        d = json.loads(resp.read())
    por_ano: Anos = {}
    for s in d[0]["resultados"][0]["series"]:
        for ano, v in s["serie"].items():
            if v and v.isdigit():
                por_ano.setdefault(ano, {})[s["localidade"]["id"]] = int(v)
    return por_ano


def _copia(caminho: Path) -> Anos:
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))["anos"]
    except (OSError, ValueError, KeyError):
        return {}


def carregar(bruto: Path = BRUTO, referencia: Path = REFERENCIA) -> Anos:
    """As estimativas de 2024 até a mais recente. Sempre tenta baixar; se falhar, usa a cópia mais recente."""
    try:
        anos = consultar(6579, list(range(PRIMEIRO_ANO, date.today().year + 1)), 9324)
        if not anos or min(len(v) for v in anos.values()) < MINIMO_DE_LUGARES:
            raise ValueError("a resposta veio incompleta")
    except Exception as erro:
        copias = [a for a in (_copia(bruto), _copia(referencia)) if a]
        if not copias:
            raise
        anos = max(copias, key=max)
        print(f"  aviso: população indisponível no IBGE ({erro}); usando a última cópia, que vai até {max(anos)}", flush=True)
        return anos
    texto = json.dumps({"fonte": FONTE, "anos": {a: dict(sorted(v.items())) for a, v in sorted(anos.items())}},
                       ensure_ascii=False, separators=(",", ":")) + "\n"
    for destino in (bruto, referencia):
        if not destino.exists() or destino.read_text(encoding="utf-8") != texto:
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(texto, encoding="utf-8")
    return anos


@lru_cache(maxsize=1)
def _anos() -> Anos:
    return carregar()


def do_ano(ibge: int | str, ano: int, das_contas: int | None = None, anos: Anos | None = None) -> int | None:
    """Os moradores de um lugar no ano das contas. `das_contas` é a população que veio do SICONFI."""
    if ano < PRIMEIRO_ANO:
        return das_contas
    anos = _anos() if anos is None else anos
    for a in sorted((a for a in anos if int(a) <= ano), reverse=True):
        if pop := anos[a].get(str(ibge)):
            return pop
    return das_contas
