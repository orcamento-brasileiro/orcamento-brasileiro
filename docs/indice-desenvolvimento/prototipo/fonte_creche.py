"""Matrículas em creche por município, 2015 a 2025 (Censo Escolar, INEP), para a nota de creche da educação.

    pipeline/.venv/bin/python docs/indice-desenvolvimento/prototipo/fonte_creche.py

Fonte: Sinopse Estatística da Educação Básica de cada ano, a aba de matrículas da creche por município
("Creche 1.10" em 2025; o número da aba muda de ano para ano, por isso ela é achada pelo título). Conta o total:
rede pública e privada, conveniada ou não. As sinopses são as mesmas que pipeline/src/orcamento_pipeline/
matriculas.py baixa para data/raw/inep/ (o INEP pede a cadeia de certificados completa, que vem de lá).

A taxa (matrículas ÷ crianças de 0 a 3 anos) é feita em dimensoes.py, com a população de dados.py. A matrícula
conta na cidade da escola, não na de quem mora: a criança da cidade vizinha que vai à creche do polo conta no
polo. Na creche isso é menos comum que no emprego (a criança fica perto de casa ou do trabalho dos pais).

Saída: saida/creche.csv (ibge, ano, matriculas).
"""
import csv
import io
import shutil
import sys
import urllib.request
import zipfile
import os
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "pipeline" / "src"))
from orcamento_pipeline.fontes import contexto_tls_com_intermediario  # noqa: E402
from orcamento_pipeline.ideb import INTERMEDIARIO  # noqa: E402
from orcamento_pipeline.fontes import USER_AGENT  # noqa: E402

AQUI = Path(__file__).parent
SAIDA = AQUI / "saida"
ANOS = range(2015, 2026)
RAIZ = Path(__file__).resolve().parents[3]   # a raiz do repositório
# O cache dos dados brutos; numa worktree, que não tem o data/raw, aponte ORCAMENTO_DADOS para o do checkout principal.
RAIZ_DADOS = Path(os.environ.get("ORCAMENTO_DADOS") or RAIZ / "data" / "raw")
INEP = RAIZ_DADOS / "inep"
ANTIGA = "https://download.inep.gov.br/informacoes_estatisticas/sinopses_estatisticas/sinopses_educacao_basica/"
NOVA = "https://download.inep.gov.br/dados_abertos/sinopses_estatisticas/"
URLS = {**{a: f"{ANTIGA}sinopse_estatistica_da_educacao_basica_{a}.zip" for a in range(2015, 2019)},
        2019: f"{ANTIGA}sinopse_estatistica_educacao_basica_2019.zip",
        **{a: f"{NOVA}sinopses_estatisticas_censo_escolar_{a}.zip" for a in range(2020, 2023)},
        **{a: f"{NOVA}sinopse_estatistica_censo_escolar_{a}.zip" for a in range(2023, 2026)}}


def baixar(ano: int, contexto) -> Path:
    """O .zip da sinopse do ano, com o mesmo nome de arquivo que matriculas.py usa (os dois aproveitam o cache)."""
    arq = INEP / f"sinopse_estatistica_censo_escolar_{ano}.zip"
    if not arq.exists():
        INEP.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(URLS[ano], headers={"User-Agent": USER_AGENT})
        tmp = arq.with_suffix(".tmp")
        with urllib.request.urlopen(req, timeout=900, context=contexto) as r, tmp.open("wb") as f:
            shutil.copyfileobj(r, f)
        tmp.replace(arq)
    return arq


def _texto(x) -> str:
    return " ".join(str(x).split()).lower() if x is not None else ""


def ler(arq: Path) -> dict[str, int]:
    """{ibge: matrículas em creche} da sinopse de um ano."""
    with zipfile.ZipFile(arq) as z:
        nome = next(n for n in z.namelist() if n.lower().endswith(".xlsx"))
        wb = openpyxl.load_workbook(io.BytesIO(z.read(nome)), read_only=True)
    # a aba que abre a seção da creche ("Creche 1.6" em 2015, "Creche 1.10" em 2025): matrículas por localização
    # e dependência administrativa; as seguintes, sem "Creche" no nome, são a conveniada, por idade, por turno etc.
    for aba in [a for a in wb.sheetnames if a.lower().startswith("creche")]:
        ws = wb[aba]
        topo = list(ws.iter_rows(max_row=10, values_only=True))
        titulo = " ".join(_texto(c) for r in topo for c in r if c is not None)
        if "creche" not in titulo or "município" not in titulo or "matrícula" not in titulo:
            continue
        col = next((j for r in topo for j, c in enumerate(r) if "código do município" in _texto(c)), None)
        if col is None:
            continue
        out = {}
        for r in ws.iter_rows(min_row=11, values_only=True):
            cod = str(r[col]).strip() if r[col] is not None else ""
            if len(cod) == 7 and cod.isdigit():
                v = r[col + 1]
                out[cod] = int(v) if isinstance(v, (int, float)) else 0   # "-" = nenhuma matrícula
        if out:
            print(f"  aba {aba!r}", flush=True)
            return out
    raise ValueError(f"aba de creche por município não encontrada em {arq.name}")


def main() -> None:
    SAIDA.mkdir(exist_ok=True)
    contexto = contexto_tls_com_intermediario(INTERMEDIARIO)
    linhas = []
    for ano in ANOS:
        dados = ler(baixar(ano, contexto))
        linhas += [(i, ano, v) for i, v in sorted(dados.items())]
        print(f"{ano}: {len(dados)} municípios, {sum(dados.values()):,} matrículas em creche".replace(",", "."),
              flush=True)
    with (SAIDA / "creche.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "ano", "matriculas"])
        w.writerows(linhas)


if __name__ == "__main__":
    main()
