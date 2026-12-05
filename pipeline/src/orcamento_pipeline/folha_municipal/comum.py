"""Partes comuns: pastas, quem é eleito pelo nome do cargo, HTTP com calma e os arquivos de saída."""

from __future__ import annotations

import csv
import json
import os
import re
import time
import unicodedata
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from ..cidades import RAIZ

# Cada robô grava os seus arquivos (estado/<robô>.csv e politicos/<robô>.csv): várias sessões podem fazer robôs ao
# mesmo tempo sem mexer nos arquivos umas das outras. `pendentes` e `publicar` juntam tudo.
PASTA_REF = RAIZ / "pipeline" / "referencia" / "folha-municipal"   # pequeno, vai para o git
# Grande, vai para o bucket público. FOLHA_MUNICIPAL_DADOS aponta outra pasta (as sessões de cada robô gravam
# todas na mesma, cada uma no seu arquivo).
PASTA_DADOS = Path(os.environ.get("FOLHA_MUNICIPAL_DADOS") or RAIZ / "data" / "folha-municipal")
ORGAOS = PASTA_REF / "orgaos.csv"
PASTA_ESTADO = PASTA_REF / "estado"
PENDENTES = PASTA_REF / "pendentes.csv"
ESPELHO = PASTA_REF / "espelho.json"
PASTA_POLITICOS = PASTA_DADOS / "politicos"
POLITICOS = PASTA_DADOS / "politicos.csv"   # a junção de todos os robôs, montada pelo publicar
ESTADO_JUNTO = PASTA_DADOS / "estado.csv"   # idem
MUNICIPIOS = PASTA_REF / "municipios-ibge.json"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")

class SemConsulta(Exception):
    """O portal existe, mas não tem a remuneração por mês com cargo e valor (vira 'sem-consulta' no estado)."""


# A situação de cada órgão:
#   sem-fonte        o PNTP não tem link de remuneração
#   fonte-conhecida  tem link, mas ainda não há robô para a empresa (ou não rodou)
#   sem-consulta     o robô não achou a consulta de remuneração no portal
#   sem-eleitos      achou a folha, mas nenhum cargo de prefeito, vice ou vereador
#   erro             o portal falhou na coleta
#   coletado         há eleitos com valor
CAMPOS_ESTADO = ["uf", "municipio", "orgao", "ibge", "empresa", "situacao", "consulta", "ultimo_mes",
                 "meses_publicados", "linhas", "cargos", "erro", "atualizado_em", "link"]


def estado_do_robo(robo: str) -> Path:
    return PASTA_ESTADO / f"{robo}.csv"


def politicos_do_robo(robo: str) -> Path:
    return PASTA_POLITICOS / f"{robo}.csv"


def ler_estado() -> list[dict]:
    """O estado de todos os robôs juntos (um órgão aparece no arquivo do robô que o coletou)."""
    linhas = []
    for f in sorted(PASTA_ESTADO.glob("*.csv")):
        linhas += ler_csv(f)
    return linhas


def sem_acento(s: str) -> str:
    return unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().upper()


# O cargo começa pelo nome do mandato: "PREFEITO", "PREFEITO MUNICIPAL", "PREFEITO - 140", "VICE - PREFEITO",
# "VEREADOR", "VEREADORA PRESIDENTE", "PRESIDENTE DA CAMARA". Não entram "SECRETARIO DO PREFEITO",
# "CHEFE DE GABINETE DO PREFEITO" nem "ASSESSOR DE VEREADOR", em que o mandato vem depois de outra palavra.
_VICE = re.compile(r"^\s*VICE[\s\-_.]*PREFEIT[OA]\b")
_PREFEITO = re.compile(r"^\s*PREFEIT[OA]\b")
_VEREADOR = re.compile(r"^\s*(VEREADOR(A|ES|AS)?|EDIL)\b|^\s*PRESIDENTE\s+(DA\s+)?CAMARA\b|^\s*AGENTE\s+POLITICO\b.*VEREAD")


def mandato(cargo: str) -> str | None:
    c = sem_acento(cargo)
    if _VICE.search(c):
        return "vice-prefeito"
    if _PREFEITO.search(c):
        return "prefeito"
    if _VEREADOR.search(c):
        return "vereador"
    return None


# Palavras para a busca de cargos no portal (a busca é por trecho do nome).
BUSCA_CARGOS = ["PREFEIT", "VEREAD", "EDIL", "PRESIDENTE", "POLITIC"]


class Http:
    """GET/POST com pausa entre chamadas e novas tentativas em erro de rede ou 5xx."""

    def __init__(self, pausa: float = 0.4, tentativas: int = 3, tempo: int = 60):
        self.pausa, self.tentativas, self.tempo = pausa, tentativas, tempo
        self._ultima = 0.0

    def chamar(self, url: str, corpo=None, cabecalhos: dict | None = None) -> tuple[int, bytes]:
        h = {"User-Agent": UA, "Accept": "application/json"} | (cabecalhos or {})
        dados = None
        if corpo is not None:
            dados = json.dumps(corpo).encode()
            h["Content-Type"] = "application/json"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read()
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


@dataclass
class Linha:
    """Um eleito num mês."""

    ibge: int | None
    uf: str
    municipio: str
    orgao: str          # prefeitura | camara
    empresa: str
    mandato: str        # prefeito | vice-prefeito | vereador
    nome: str
    cargo: str          # como está no portal
    competencia: str    # AAAA-MM
    bruto: float | None
    liquido: float | None
    situacao: str
    fonte: str          # link da consulta
    coletado_em: str


CAMPOS = [f.name for f in fields(Linha)]


def ler_csv(caminho: Path) -> list[dict]:
    if not caminho.exists():
        return []
    with caminho.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def gravar_csv(caminho: Path, linhas: list[dict], campos: list[str]) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(linhas)
    tmp.replace(caminho)


def chave_orgao(uf: str, municipio: str, orgao: str) -> tuple[str, str, str]:
    return (uf, municipio, orgao)


def juntar_politicos(robo: str, novas: list[Linha], refeitos: set[tuple[str, str, str]]) -> int:
    """Troca no politicos/<robô>.csv as linhas dos órgãos coletados agora e mantém as dos outros."""
    arq = politicos_do_robo(robo)
    velhas = [r for r in ler_csv(arq) if chave_orgao(r["uf"], r["municipio"], r["orgao"]) not in refeitos]
    linhas = velhas + [asdict(n) for n in novas]
    linhas.sort(key=lambda r: (r["uf"], r["municipio"], r["orgao"], r["mandato"], r["nome"], r["competencia"]))
    gravar_csv(arq, linhas, CAMPOS)
    return len(linhas)
