"""Dados da dimensão educação, por município e ano.

    pipeline/.venv/bin/python docs/indice-desenvolvimento/prototipo/fonte_educacao.py

Grava saida/educacao.csv (ibge, ano, indicador, valor) com:
- nota_ai, nota_af: nota média padronizada do Saeb (0 a 10, a "N" do Ideb), anos iniciais e finais do
  fundamental, rede pública (municipal + estadual + federal); anos ímpares de 2015 a 2025 (planilhas de
  divulgação do Ideb 2025, que trazem a série inteira);
- tdi_fun, tdi_med: taxa de distorção idade-série (% dos alunos com 2 ou mais anos de atraso), fundamental e
  médio, todas as redes e localizações; 2016 a 2024 (o arquivo de 2015 não está no endereço do Inep);
- aband_fun, aband_med: taxa de abandono, fundamental e médio, todas as redes; 2018 a 2024 (os de 2015 a 2017
  não estão no endereço do Inep).
Todas as redes, inclusive a estadual e a particular, quando o indicador as tem: o índice mede o que a criança
da cidade recebe, não quem é o responsável.

Arquivos (cache em data/raw/inep/):
https://download.inep.gov.br/ideb/resultados/divulgacao_{anos_iniciais|anos_finais}_municipios_2025.zip
https://download.inep.gov.br/informacoes_estatisticas/indicadores_educacionais/{ano}/TDI_{ano}_MUNICIPIOS.zip
https://download.inep.gov.br/informacoes_estatisticas/indicadores_educacionais/{ano}/tx_rend_municipios_{ano}.zip
(2018: TX_REND_MUNICIPIOS_2018.zip). O servidor do Inep não manda a cadeia de certificados inteira; o
pipeline resolve isso em fontes.contexto_tls_com_intermediario (ver ideb.py).
"""
import csv
import io
import re
import ssl
import urllib.request
import zipfile
import os
from pathlib import Path

import openpyxl

AQUI = Path(__file__).parent
SAIDA = AQUI / "saida"
RAIZ = Path(__file__).resolve().parents[3]   # a raiz do repositório
# O cache dos dados brutos; numa worktree, que não tem o data/raw, aponte ORCAMENTO_DADOS para o do checkout principal.
RAIZ_DADOS = Path(os.environ.get("ORCAMENTO_DADOS") or RAIZ / "data" / "raw")
INEP = RAIZ_DADOS / "inep"
BASE = "https://download.inep.gov.br/informacoes_estatisticas/indicadores_educacionais"
UA = {"User-Agent": "orcamento-brasileiro/prototipo"}


def baixar(url: str, destino: Path) -> Path:
    if not destino.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        try:
            from orcamento_pipeline.fontes import contexto_tls_com_intermediario
            from orcamento_pipeline.ideb import INTERMEDIARIO
            ctx = contexto_tls_com_intermediario(INTERMEDIARIO)
        except Exception:   # noqa: BLE001 — fora do pipeline: sem conferir o certificado (só dado público)
            ctx = ssl._create_unverified_context()
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600, context=ctx) as r:
            dados = r.read()
        if not dados.startswith(b"PK"):
            raise RuntimeError(f"{url}: não é um zip")
        destino.write_bytes(dados)
    return destino


def planilha(arq: Path):
    with zipfile.ZipFile(arq) as z:
        nome = next(n for n in z.namelist() if n.lower().endswith(".xlsx"))
        wb = openpyxl.load_workbook(io.BytesIO(z.read(nome)), read_only=True)
    return wb.worksheets[0].iter_rows(values_only=True)


def numero(v) -> float | None:
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None


def ideb(etapa: str, sufixo: str, linhas_saida: list) -> None:
    arq = baixar(f"https://download.inep.gov.br/ideb/resultados/divulgacao_{etapa}_municipios_2025.zip",
                 INEP / f"divulgacao_{etapa}_municipios_2025.zip")
    linhas = planilha(arq)
    cab = next(l for l in linhas if l and l[0] == "SG_UF")
    col = {str(n): i for i, n in enumerate(cab) if n}
    notas = {int(m.group(1)): i for n, i in col.items() if (m := re.fullmatch(r"VL_NOTA_MEDIA_(\d{4})", n))}
    redes = set()
    for l in linhas:
        rede = str(l[col["REDE"]] or "").strip()
        redes.add(rede)
        if rede != "Pública" or not str(l[col["CO_MUNICIPIO"]] or "").isdigit():
            continue
        for ano, i in notas.items():
            if ano >= 2015 and (v := numero(l[i])) is not None:
                linhas_saida.append([str(l[col["CO_MUNICIPIO"]]), ano, f"nota_{sufixo}", round(v, 3)])
    print(f"Ideb {etapa}: anos {sorted(notas)}; redes {sorted(redes)}", flush=True)


def indicador(ano: int, nome_zip: str, colunas: dict[str, list[str]], linhas_saida: list,
              posicoes: dict[str, int] | None = None, n_colunas: int | None = None) -> None:
    """Uma planilha de indicadores do Inep: a linha Total/Total de cada município, as colunas pedidas (para cada
    indicador, os nomes que a coluna já teve; o Inep muda o nome de um ano para outro). Planilha sem a linha de
    nomes técnicos: usa as posições, se a linha tiver exatamente n_colunas (mesmo leiaute)."""
    arq = baixar(f"{BASE}/{ano}/{nome_zip}", INEP / "indicadores" / (nome_zip if "TDI" in nome_zip else f"tx_rend_municipios_{ano}.zip"))
    linhas = list(planilha(arq))
    cab = next((l for l in linhas if l and str(l[0]).strip() == "NU_ANO_CENSO"), None)
    if cab is None:
        if not posicoes:
            raise RuntimeError(f"{nome_zip}: sem a linha de nomes técnicos e sem posições")
        prim = list(next(l for l in linhas if l and isinstance(l[0], (int, float))))
        while prim and prim[-1] is None:   # células vazias no fim da linha
            prim.pop()
        if len(prim) != n_colunas:
            raise RuntimeError(f"{nome_zip}: {len(prim)} colunas, esperava {n_colunas}")
        cab = [None] * len(prim)
        for ind, i in posicoes.items():
            cab[i] = colunas[ind][0]
    col = {str(n).strip(): i for i, n in enumerate(cab) if n}
    achadas = {ind: next((c for c in nomes if c in col), None) for ind, nomes in colunas.items()}
    faltam = [ind for ind, c in achadas.items() if c is None]
    if faltam:
        raise RuntimeError(f"{nome_zip}: colunas não encontradas para {faltam}; há {list(col)[:12]}…")
    colunas = achadas
    n = 0
    for l in linhas:
        if not l or str(l[5]).strip() != "Total" or str(l[6]).strip() != "Total" or not str(l[3] or "").isdigit():
            continue
        for ind, c in colunas.items():
            if (v := numero(l[col[c]])) is not None:
                linhas_saida.append([str(l[3]), ano, ind, v])
        n += 1
    print(f"{nome_zip}: {n} municípios", flush=True)


def main() -> None:
    saida: list = []
    ideb("anos_iniciais", "ai", saida)
    ideb("anos_finais", "af", saida)
    for ano in range(2016, 2025):
        indicador(ano, f"TDI_{ano}_MUNICIPIOS.zip", {"tdi_fun": ["TDI_FUN", "FUN_CAT_0"], "tdi_med": ["TDI_MED", "MED_CAT_0"]}, saida)
    for ano in range(2018, 2025):
        nome = "TX_REND_MUNICIPIOS_2018.zip" if ano == 2018 else f"tx_rend_municipios_{ano}.zip"
        # 2018 e 2019 não têm a linha de nomes técnicos; o leiaute (61 colunas) é o mesmo de 2020 em diante,
        # em que 3_CAT_FUN e 3_CAT_MED são as colunas 43 e 55
        indicador(ano, nome, {"aband_fun": ["3_CAT_FUN"], "aband_med": ["3_CAT_MED"]}, saida,
                  posicoes={"aband_fun": 43, "aband_med": 55}, n_colunas=61)
    with (SAIDA / "educacao.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "ano", "indicador", "valor"])
        w.writerows(saida)


if __name__ == "__main__":
    main()
