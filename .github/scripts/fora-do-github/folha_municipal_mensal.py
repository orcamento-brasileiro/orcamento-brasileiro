"""Coleta mensal da folha municipal (salário de prefeito, vice e vereadores), na máquina de casa.

Roda todos os robôs de pipeline/src/orcamento_pipeline/folha_municipal/robos/ com os 3 últimos meses, guardando o
histórico (`coletar --meses 3 --manter-historico`), e depois repete os órgãos que deram erro (`--so-falhas`). Sem as
chaves de resolvedor de captcha e de proxy (CapSolver, Bright Data, IPM_*): o portal que pede captcha fica como está.

Antes de coletar, baixa do espelho público a cópia de cada robô (por-robo/<robô>.csv), que é o histórico sobre o qual o
`--manter-historico` trabalha, e anota o sha256 dela. O workflow folha-municipal.yml usa esse sha256 para saber se
outra pessoa publicou o mesmo robô enquanto a caixa coletava (aí fica a cópia do bucket).

Não publica e não envia nada: grava data/folha-municipal/coleta.json com o resumo. Quem envia o resultado ao release é o
folha-municipal-mensal.sh.

    uv run --project pipeline --with playwright --with requests python .github/scripts/fora-do-github/folha_municipal_mensal.py
    ... folha_municipal_mensal.py --robo betha --robo elotech   # só estes (teste)
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path

from orcamento_pipeline.fontes import CONTEXTO_TLS, USER_AGENT
from orcamento_pipeline.folha_municipal import robos as modulo_robos
from orcamento_pipeline.folha_municipal.comum import PASTA_DADOS, PASTA_ESTADO, PASTA_POLITICOS

POR_ROBO = "https://dados.orcamentobrasileiro.com.br/file/orcamento-brasileiro-dados/folha-municipal/por-robo"
RESUMO = PASTA_DADOS / "coleta.json"
LIMITE_ROBO = 90 * 60      # uma coleta de 3 meses
LIMITE_FALHAS = 20 * 60    # a repetição dos que deram erro
AO_MESMO_TEMPO = 4         # robôs ao mesmo tempo (cada um fala com os servidores de uma empresa só)
PARALELO = "3"             # órgãos ao mesmo tempo dentro de cada robô
# Chaves que ligam resolvedor de captcha ou proxy pago: ficam fora da coleta automática.
SEM_CHAVES = ("CAPSOLVER_API_KEY", "BRIGHTDATA_BROWSER_WSS", "CENTI_HCAPTCHA_TOKEN")
CPF = re.compile(r"(?<![\d/=.-])\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)|(?<![\d/=&?.-])\d{11}(?!\d)")
CLI = "import sys; from orcamento_pipeline.folha_municipal.cli import main; sys.argv[0] = 'folha-municipal'; main()"


def ambiente() -> dict:
    env = {k: v for k, v in os.environ.items() if k not in SEM_CHAVES and not k.startswith("IPM_")}
    env["FOLHA_MUNICIPAL_DADOS"] = str(PASTA_DADOS)
    return env


def p(*a) -> None:
    print(f"{datetime.now():%H:%M}", *a, flush=True)


def sha256(arq: Path) -> str | None:
    return hashlib.sha256(arq.read_bytes()).hexdigest() if arq.exists() else None


def baixar(robo: str) -> str | None:
    """A cópia publicada do robô (o histórico). O "?coleta=" passa direto pelo cache da Cloudflare."""
    destino = PASTA_POLITICOS / f"{robo}.csv"
    pedido = urllib.request.Request(f"{POR_ROBO}/{robo}.csv?coleta={int(time.time())}",
                                    headers={"User-Agent": USER_AGENT})
    for tentativa in range(3):
        try:
            with urllib.request.urlopen(pedido, context=CONTEXTO_TLS, timeout=120) as r:
                destino.write_bytes(r.read())
            return sha256(destino)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                destino.unlink(missing_ok=True)
                return None
            erro = e
        except OSError as e:
            erro = e
        time.sleep(10 * (tentativa + 1))
    raise SystemExit(f"não consegui baixar por-robo/{robo}.csv: {erro}")


def coletar(robo: str, extra: list[str], limite: int) -> str:
    cmd = [sys.executable, "-c", CLI, "coletar", "--robo", robo, "--paralelo", PARALELO, *extra]
    try:
        r = subprocess.run(cmd, env=ambiente(), capture_output=True, text=True, timeout=limite)
    except subprocess.TimeoutExpired:
        return f"passou de {limite // 60} min (fica o que foi gravado até ali)"
    fim = " | ".join(l.strip() for l in r.stdout.splitlines() if not l.startswith("["))
    return (fim or r.stderr.strip())[-300:]


def situacoes(robo: str) -> dict:
    arq = PASTA_ESTADO / f"{robo}.csv"
    if not arq.exists():
        return {}
    contagem: dict[str, int] = {}
    for r in csv.DictReader(arq.open(encoding="utf-8")):
        contagem[r["situacao"]] = contagem.get(r["situacao"], 0) + 1
    return contagem


def linhas_com_cpf(robo: str, desde: str) -> int:
    arq = PASTA_POLITICOS / f"{robo}.csv"
    if not arq.exists():
        return 0
    return sum(1 for r in csv.DictReader(arq.open(encoding="utf-8"))
               if (r.get("coletado_em") or "") >= desde
               and CPF.search(" ".join(r.get(k) or "" for k in ("nome", "cargo", "situacao"))))


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--robo", action="append", help="só estes robôs (teste)")
    args = a.parse_args()
    nomes = sorted(modulo_robos.carregar())
    robos = [r for r in nomes if not args.robo or r in args.robo]
    inicio = date.today().isoformat()
    PASTA_POLITICOS.mkdir(parents=True, exist_ok=True)
    resumo: dict = {"inicio": datetime.now().isoformat(timespec="seconds"), "robos": {}}

    p(f"{len(robos)} robôs; baixando a cópia publicada de cada um")
    with ThreadPoolExecutor(8) as ex:
        for robo, sha in zip(robos, ex.map(baixar, robos)):
            resumo["robos"][robo] = {"sha256_antes": sha, "antes": situacoes(robo)}

    p("coletando os 3 últimos meses")
    with ThreadPoolExecutor(AO_MESMO_TEMPO) as ex:
        for robo, res in zip(robos, ex.map(lambda r: coletar(r, ["--meses", "3", "--manter-historico"], LIMITE_ROBO),
                                           robos)):
            resumo["robos"][robo]["coleta"] = res
            p(f"=== {robo}: {res}")

    com_erro = [r for r in robos if situacoes(r).get("erro")]
    p(f"repetindo os erros de {len(com_erro)} robôs")
    with ThreadPoolExecutor(AO_MESMO_TEMPO) as ex:
        for robo, res in zip(com_erro, ex.map(lambda r: coletar(r, ["--meses", "3", "--manter-historico",
                                                                    "--so-falhas"], LIMITE_FALHAS), com_erro)):
            resumo["robos"][robo]["falhas"] = res
            p(f"=== {robo} (erros): {res}")

    subprocess.run([sys.executable, "-c", CLI, "pendentes"], env=ambiente(), capture_output=True, text=True)

    for robo in robos:
        info = resumo["robos"][robo]
        info["depois"] = situacoes(robo)
        info["sha256_depois"] = sha256(PASTA_POLITICOS / f"{robo}.csv")
        info["linhas_com_cpf"] = linhas_com_cpf(robo, inicio)
    resumo["fim"] = datetime.now().isoformat(timespec="seconds")
    RESUMO.write_text(json.dumps(resumo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    cpf = {r: i["linhas_com_cpf"] for r, i in resumo["robos"].items() if i["linhas_com_cpf"]}
    p(f"fim; robôs com CPF nas linhas novas: {cpf or 'nenhum'}")


if __name__ == "__main__":
    main()
