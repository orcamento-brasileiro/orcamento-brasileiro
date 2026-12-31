"""As notas fiscais na página de cada emenda (/emendas/buscar?emenda=…).

    uv run emendas-notas --carga 2026-12-22   # monta os arquivos, um por ano e autor de emenda
    uv run emendas-notas --sem-baixar         # só copia a referência para o site (é o que a publicação faz)

Na emenda Pix, quem recebe tem de mostrar no Transferegov o que pagou. Os dois Parquets do bucket
(explorador/emendas-pix-notas/repasses.parquet e pagamentos.parquet, já sem CPF) trazem isso repasse por
repasse; aqui eles viram um JSON pequeno por grupo de emendas, para a página abrir sem o DuckDB.

Saída:
- data/publico/emendas-pix-notas-emendas/<carga>/<8 primeiros dígitos>.json   {emenda: {v, m, r}} (o espelho manda
  para explorador/ no bucket). v = R$ dos repasses; m = R$ com pagamento informado, no máximo o valor do repasse;
  r = os repasses, do maior para o menor, nesta ordem (ver COLUNAS).
- pipeline/referencia/emendas-notas.json   {carga, base}: a pasta que o site lê.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import urllib.request
from collections import defaultdict

import duckdb

from . import cidades as c

BUCKET = "https://dados.orcamentobrasileiro.com.br/file/orcamento-brasileiro-dados/explorador"
ENTRADA = c.RAIZ / "data" / "publico" / "emendas-pix-notas"
PASTA = c.RAIZ / "data" / "publico" / "emendas-pix-notas-emendas"
REFERENCIA = c.RAIZ / "pipeline" / "referencia" / "emendas-notas.json"
SAIDA = c.RAIZ / "site" / "public" / "data" / "indicadores" / "emendas-notas.json"

COLUNAS = ("ibge ('' = governo de estado)", "cidade ou estado", "uf", "repasse", "relatório (0 = nenhum, ou mais de um)", "objeto", "valor",
           "situação (mostra, vazio, sem, prazo)", "pago em", "informado", "quem recebeu [[nome, valor, mês, cita nota]]", "quantos receberam")
MAX_OBJETO = 1200   # alguns planos têm 5 mil letras
TOP_QUEM = 3


# Onze dígitos seguidos, como o .github/scripts/sem-cpf.py procura. Os Parquets já vêm sem CPF; o que sobra são registros de
# CRAS e códigos do orçamento, que não ajudam ninguém a entender o plano e fariam a conferência parar.
ONZE_DIGITOS = re.compile(r"(?<!\d)\d{3}[.\s]?\d{3}[.\s]?\d{3}[\s.\-\u2010-\u2015]{0,3}\d{2}(?!\d)")


def cortar(texto: str | None, limite: int = MAX_OBJETO) -> str:
    t = ONZE_DIGITOS.sub("…", re.sub(r"\s+", " ", texto or "").strip())
    return t if len(t) <= limite else t[:limite].rsplit(" ", 1)[0] + "…"


def quem_recebeu(pagamentos: list[tuple]) -> list[list]:
    """[(nome, cnpj, valor, data, nota)] → [nome, R$, último mês, cita nota (1/0)], do maior para o menor. As filiais de uma
    empresa contam juntas. Sem nome no relatório, o nome fica vazio (a página diz que a lista não traz de quem comprou)."""
    grupos: dict[str, list[tuple]] = defaultdict(list)
    for p in pagamentos:
        nome, cnpj = (p[0] or "").strip(), p[1] or ""
        grupos[cnpj[:8] if nome and cnpj else nome].append(p)
    itens = [[(ps[0][0] or "").strip(), round(sum(p[2] or 0 for p in ps)), max((p[3] or "")[:7] for p in ps),
              int(any(p[4] is not None for p in ps))] for ps in grupos.values()]
    return sorted(itens, key=lambda x: -x[1])


def montar(repasses: list[tuple], pagamentos: list[tuple]) -> dict[str, dict]:
    """{emenda: {v, m, r}} a partir das linhas dos dois Parquets (ver as consultas em main)."""
    por_repasse: dict[int, list[tuple]] = defaultdict(list)
    for repasse, *resto in pagamentos:
        por_repasse[repasse].append(tuple(resto))
    emendas: dict[str, dict] = {}
    for emenda, ibge, cidade, uf, repasse, relatorio, objeto, valor, situacao, pago_em, informado in repasses:
        e = emendas.setdefault(emenda, {"v": 0.0, "m": 0.0, "r": []})
        e["v"] += valor or 0
        e["m"] += min(informado or 0, valor or 0)
        quem = quem_recebeu(por_repasse[repasse])
        estado = uf == "BR"
        e["r"].append(["" if estado else str(ibge), cidade, "" if estado else uf, repasse, relatorio or 0, cortar(objeto), round(valor or 0),
                       situacao, pago_em or "", round(informado or 0), quem[:TOP_QUEM], len(quem)])
    for e in emendas.values():
        e["v"], e["m"] = round(e["v"]), round(e["m"])
        e["r"].sort(key=lambda r: -r[6])
    return emendas


def gerar(carga: str) -> None:
    ENTRADA.mkdir(parents=True, exist_ok=True)
    for nome in ("repasses", "pagamentos"):
        arq = ENTRADA / f"{nome}.parquet"
        if not arq.exists():
            pedido = urllib.request.Request(f"{BUCKET}/emendas-pix-notas/{nome}.parquet", headers={"User-Agent": "orcamento-brasileiro"})
            with urllib.request.urlopen(pedido, timeout=120) as r:
                arq.write_bytes(r.read())
    con = duckdb.connect()
    emendas = montar(
        con.execute(f"""SELECT emenda, ibge, cidade, uf, repasse, relatorio, objeto, valor, situacao, pago_em::VARCHAR, informado
            FROM '{ENTRADA}/repasses.parquet' WHERE length(emenda) = 12 ORDER BY emenda, valor DESC, repasse""").fetchall(),
        con.execute(f"SELECT repasse, nome, cnpj, valor, data::VARCHAR, nota FROM '{ENTRADA}/pagamentos.parquet' ORDER BY repasse, valor DESC").fetchall())
    pasta = PASTA / carga
    shutil.rmtree(pasta, ignore_errors=True)
    pasta.mkdir(parents=True)
    grupos: dict[str, dict] = defaultdict(dict)
    for emenda, d in emendas.items():
        grupos[emenda[:8]][emenda] = d
    for g, d in grupos.items():
        (pasta / f"{g}.json").write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    REFERENCIA.write_text(json.dumps({"carga": carga, "base": f"{BUCKET}/{PASTA.name}/{carga}"}, ensure_ascii=False) + "\n", encoding="utf-8")
    tam = sum(f.stat().st_size for f in pasta.iterdir())
    print(f"{len(emendas)} emendas em {len(grupos)} arquivos, {tam / 1e6:.0f} MB em {pasta.relative_to(c.RAIZ)}")


def copiar() -> None:
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REFERENCIA, SAIDA)
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} (cópia da referência)")


def main() -> None:
    p = argparse.ArgumentParser(prog="emendas-notas", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--carga", help="o dia da carga dos Parquets (AAAA-MM-DD), que dá nome à pasta e aparece na página")
    p.add_argument("--sem-baixar", action="store_true", help="só copia a referência para o site")
    args = p.parse_args()
    if not args.sem_baixar:
        if not re.fullmatch(r"20\d\d-\d\d-\d\d", args.carga or ""):
            p.error("diga o dia da carga: --carga AAAA-MM-DD")
        gerar(args.carga)
    copiar()


if __name__ == "__main__":
    main()
