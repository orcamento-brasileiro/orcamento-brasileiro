"""Confere a coleta mensal da folha municipal feita na máquina de casa e aplica só o que passou (folha-municipal.yml).

    python3 .github/scripts/folha_municipal_conferir.py <pasta da coleta> <saída .md>

<pasta da coleta> é o coleta.tar.gz aberto (data/folha-municipal/{coleta.json,politicos/} e
pipeline/referencia/folha-municipal/estado/). Antes, o workflow baixa do bucket a pasta por-robo/ inteira para
data/folha-municipal/politicos/ (a versão no ar). Para cada robô da coleta:

- se a cópia do bucket mudou depois que a caixa a baixou (outra pessoa publicou o robô nesse meio-tempo), fica a do
  bucket: a da caixa foi feita em cima de uma versão velha;
- se há algo com cara de CPF nas linhas novas, fica a do bucket;
- se algum mês de algum órgão que está no bucket sumiria (chave ibge, órgão, competência), fica a do bucket: dado não
  se apaga sem alguém olhar;
- senão, entram o arquivo do robô e a situação dos órgãos dele (estado/<robô>.csv). Órgão que estava "coletado" e
  desta vez não foi (o portal não respondeu à máquina de casa, por exemplo) fica com a situação anterior: as linhas
  dele continuam no arquivo (--manter-historico), e a página não deve passar a dizer que não há dado.

Grava o resumo em Markdown para o pull request. Sai com erro se a coleta tiver mais de 5 dias (a caixa não rodou).
"""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
POLITICOS = RAIZ / "data" / "folha-municipal" / "politicos"
ESTADO = RAIZ / "pipeline" / "referencia" / "folha-municipal" / "estado"
VALIDADE = timedelta(days=5)


def sha256(arq: Path) -> str | None:
    return hashlib.sha256(arq.read_bytes()).hexdigest() if arq.exists() else None


def chaves(arq: Path) -> set[tuple[str, str, str]]:
    if not arq.exists():
        return set()
    return {(r["ibge"], r["orgao"], r["competencia"]) for r in csv.DictReader(arq.open(encoding="utf-8"))}


def situacoes(pasta: Path) -> Counter:
    c: Counter = Counter()
    for arq in pasta.glob("*.csv"):
        c.update(r["situacao"] for r in csv.DictReader(arq.open(encoding="utf-8")))
    return c


def decidir(robo: str, info: dict, novo: Path, no_ar: Path) -> str | None:
    """None: entra a coleta nova. Senão, o motivo de ficar a cópia do bucket."""
    if sha256(no_ar) != info.get("sha256_antes"):
        return "outra publicação deste robô entrou no bucket durante a coleta"
    if info.get("linhas_com_cpf"):
        return f"{info['linhas_com_cpf']} linhas novas com algo parecido com CPF"
    perdidas = chaves(no_ar) - chaves(novo)
    if perdidas:
        exemplo = ", ".join("/".join(k) for k in sorted(perdidas)[:3])
        return f"sumiriam {len(perdidas)} meses de órgão que estão no bucket (ex.: {exemplo})"
    return None


def juntar_estado(novo: Path, velho: Path) -> list[str]:
    """Grava em `velho` a situação nova de cada órgão, menos onde ela recua de "coletado". Devolve esses órgãos."""
    chave = lambda r: (r["uf"], r["municipio"], r["orgao"])  # noqa: E731
    antes = {chave(r): r for r in csv.DictReader(velho.open(encoding="utf-8"))} if velho.exists() else {}
    with novo.open(encoding="utf-8") as f:
        leitor = csv.DictReader(f)
        campos, linhas = leitor.fieldnames, list(leitor)
    recuos = []
    for i, r in enumerate(linhas):
        v = antes.get(chave(r))
        if v and v["situacao"] == "coletado" and r["situacao"] != "coletado":
            linhas[i] = {c: v.get(c, "") for c in campos}
            recuos.append(f"{r['uf']} {r['municipio']} ({r['orgao']}): {r['situacao']}")
    with velho.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, campos)   # \r\n, como o gravar_csv do pipeline
        w.writeheader()
        w.writerows(linhas)
    return recuos


def aplicar(coleta: Path, agora: datetime | None = None) -> tuple[list[str], dict[str, str], dict]:
    resumo = json.loads((coleta / "data" / "folha-municipal" / "coleta.json").read_text(encoding="utf-8"))
    fim = datetime.fromisoformat(resumo["fim"])
    if (agora or datetime.now()) - fim > VALIDADE:
        raise SystemExit(f"a coleta é de {fim:%d/%m/%Y}: a máquina de casa não rodou este mês")
    entraram, ficaram = [], {}
    resumo["recuos"] = []
    for robo, info in sorted(resumo["robos"].items()):
        novo = coleta / "data" / "folha-municipal" / "politicos" / f"{robo}.csv"
        no_ar = POLITICOS / f"{robo}.csv"
        if info.get("sha256_depois") == info.get("sha256_antes"):
            continue   # nada mudou neste robô
        motivo = decidir(robo, info, novo, no_ar)
        if motivo:
            ficaram[robo] = motivo
            continue
        shutil.copy2(novo, no_ar)
        est = coleta / "pipeline" / "referencia" / "folha-municipal" / "estado" / f"{robo}.csv"
        if est.exists():
            resumo["recuos"] += [f"`{robo}` {o}" for o in juntar_estado(est, ESTADO / f"{robo}.csv")]
        entraram.append(robo)
    return entraram, ficaram, resumo


def main() -> None:
    coleta, saida = Path(sys.argv[1]), Path(sys.argv[2])
    antes = situacoes(ESTADO)
    entraram, ficaram, resumo = aplicar(coleta)
    depois = situacoes(ESTADO)
    linhas = [f"Coleta da máquina de casa: {resumo['inicio'][:16].replace('T', ' ')} a "
              f"{resumo['fim'][:16].replace('T', ' ')}, {len(resumo['robos'])} robôs.", "",
              f"- Robôs com dado novo que entraram: {len(entraram)}.",
              f"- Robôs com dado novo que ficaram com a cópia do bucket: {len(ficaram)}.", "",
              "| Situação dos órgãos | antes | depois |", "| --- | ---: | ---: |"]
    for s in sorted(set(antes) | set(depois), key=lambda s: -depois.get(s, 0)):
        linhas.append(f"| {s} | {antes.get(s, 0)} | {depois.get(s, 0)} |")
    if resumo["recuos"]:
        linhas += ["", f"Órgãos que estavam coletados e desta vez não foram ({len(resumo['recuos'])}): ficam com a "
                   "situação e os meses anteriores.", ""]
        linhas += [f"- {o}" for o in resumo["recuos"][:50]]
        if len(resumo["recuos"]) > 50:
            linhas.append(f"- e mais {len(resumo['recuos']) - 50}")
    if ficaram:
        linhas += ["", "Ficaram com a cópia do bucket (olhar à mão):", ""]
        linhas += [f"- `{r}`: {m}" for r, m in ficaram.items()]
    saida.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print("\n".join(linhas))


if __name__ == "__main__":
    main()
