"""Notas por componente do índice de transparência verificada (docs/indice-transparencia-verificada.md).

    uv run folha-municipal notas [--politicos data/folha-municipal/politicos.csv]

Uma linha por órgão que entregou folha (coletado ou sem-eleitos), com quatro notas de 0 a 100, sem média entre elas:
- disponibilidade: quantos dos 12 meses antes da coleta vieram com valor;
- atualidade: o atraso entre o mês da coleta e o último mês com valor;
- formato: como o portal entrega a folha (formatos.csv, um por robô);
- completude: que informações vêm com a folha. Bruto e líquido são medidos na folha; lotação, vínculo e 13º/férias à
  parte vêm do que o robô viu na última coleta (coluna `colunas` das tentativas) ou, sem isso, do que formatos.csv
  declara para o robô.
Os órgãos sem folha não têm nota: têm marca (marcas.csv). A consistência ainda não entra.

Só agregados por órgão: nenhum nome nem valor de pessoa sai daqui.
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict

from . import comum, marcas, robos

FORMATOS = comum.PASTA_REF / "formatos.csv"
NOTAS = comum.PASTA_REF / "notas.csv"

# Degraus decididos em 20/12/2026: dado aberto oferecido pelo portal (API documentada ou botão de baixar) acima da API
# que a página usa sem oferecer, que fica acima da tabela na tela.
NOTA_FORMATO = {"aberto": 100, "api": 85, "tabela": 75, "pdf-texto": 50, "pdf-imagem": 25}
FRASE_FORMATO = {
    "aberto": "dados abertos: API documentada ou arquivo para baixar (CSV, planilha)",
    "api": "a página lê os dados de uma API que o portal não oferece nem documenta",
    "tabela": "tabela na página",
    "pdf-texto": "PDF",
    "pdf-imagem": "PDF de imagem (digitalizado)",
}
ITENS = ["bruto", "liquido", "lotacao", "vinculo", "verbas_separadas"]
CAMPOS = ["uf", "municipio", "ibge", "orgao", "empresa", "robo", "situacao", "mes_coleta",
          "disponibilidade", "meses_com_valor", "atualidade", "atraso_meses",
          "formato", "nota_formato", "formato_revisado", "completude", "itens_conferidos", "faltam", "colunas_de",
          "fonte"]


def ler_formatos() -> dict[str, dict]:
    return {r["robo"]: r for r in comum.ler_csv(FORMATOS)}


def robo_por_empresa() -> dict[str, str]:
    return {e: nome for nome, m in robos.carregar().items() for e in getattr(m, "EMPRESAS", ())}


def _mes(aaaa_mm: str) -> int:
    a, m = aaaa_mm[:7].split("-")
    return int(a) * 12 + int(m) - 1


def nota_atualidade(atraso: int) -> int:
    """0–1 mês = 100; 2 = 75; 3 = 50; 4–6 = 25; mais = 0."""
    if atraso <= 1:
        return 100
    return {2: 75, 3: 50}.get(atraso, 25 if atraso <= 6 else 0)


def resumir_folha(linhas: list[dict]) -> dict[tuple[str, str, str], dict]:
    """Por órgão: meses com valor, se o bruto e o líquido vêm, e o mês da coleta. Nenhum nome é guardado."""
    meses, com, total, coleta = defaultdict(set), defaultdict(Counter), Counter(), {}
    for r in linhas:
        k = comum.chave_orgao(r["uf"], r["municipio"], r["orgao"])
        bruto, liquido = _valor(r.get("bruto")), _valor(r.get("liquido"))
        total[k] += 1
        com[k]["bruto"] += bruto > 0
        com[k]["liquido"] += liquido > 0
        if bruto > 0 or liquido > 0:
            meses[k].add(r["competencia"][:7])
        if r.get("coletado_em"):
            coleta[k] = max(coleta.get(k, ""), r["coletado_em"][:10])
    # bruto (ou líquido) "vem" quando aparece em pelo menos metade das linhas do órgão
    return {k: {"meses": meses[k], "coleta": coleta.get(k, ""),
                "bruto": com[k]["bruto"] * 2 >= total[k], "liquido": com[k]["liquido"] * 2 >= total[k]}
            for k in total}


def _valor(v) -> float:
    try:
        return float(v or 0)
    except ValueError:
        return 0.0


def colunas_da_coleta(tentativas: list[dict]) -> dict[str, str]:
    """{item: sim|nao} que o robô anotou na última coleta com folha ({} se ele não anota)."""
    for t in reversed(tentativas or []):
        if t.get("situacao") in ("coletado", "sem-eleitos"):
            pares = (x.split("=", 1) for x in (t.get("colunas") or "").split(";") if "=" in x)
            return {k.strip(): v.strip() for k, v in pares}
    return {}


def notas_do_orgao(e: dict, folha: dict | None, formato: dict | None, robo: str,
                   vistas: dict[str, str] | None = None) -> dict:
    """As quatro notas de um órgão (linha do estado). Sem folha, as notas ficam vazias.

    `vistas`: as colunas que o robô viu na última coleta; valem mais do que a declaração de formatos.csv."""
    r = {c: e.get(c, "") for c in ("uf", "municipio", "ibge", "orgao", "empresa", "situacao")}
    r["robo"] = robo
    formato = formato or {}
    r["fonte"] = formato.get("fonte") or "orgao"
    if e.get("situacao") not in ("coletado", "sem-eleitos"):
        return r
    fmt = formato.get("formato", "")
    if r["fonte"] == "orgao" and fmt in NOTA_FORMATO:   # folha que veio do TCE não diz nada do portal do órgão
        r.update(formato=fmt, nota_formato=NOTA_FORMATO[fmt], formato_revisado=formato.get("revisado", ""))
    else:
        r["formato"] = fmt
    if not folha or not folha["coleta"]:
        return r
    ref = _mes(folha["coleta"])
    meses = {_mes(m) for m in folha["meses"]}
    na_janela = {m for m in meses if ref - 12 <= m < ref}
    r["mes_coleta"] = folha["coleta"][:7]
    r["meses_com_valor"] = len(na_janela)
    r["disponibilidade"] = round(100 * len(na_janela) / 12)
    if meses:
        atraso = ref - max(m for m in meses if m <= ref) if any(m <= ref for m in meses) else 0
        r["atraso_meses"] = atraso
        r["atualidade"] = nota_atualidade(atraso)
    tem = {"bruto": "sim" if folha["bruto"] else "nao", "liquido": "sim" if folha["liquido"] else "nao"}
    vistas = vistas or {}
    de = set()
    for i in ("lotacao", "vinculo", "verbas_separadas"):
        if vistas.get(i) in ("sim", "nao"):
            tem[i] = vistas[i]
            de.add("coleta")
        elif formato.get(i) in ("sim", "nao"):
            tem[i] = formato[i]
            de.add("declarado")
    r["colunas_de"] = "; ".join(sorted(de))
    conferidos = [i for i in ITENS if i in tem]
    r["completude"] = round(100 * sum(tem[i] == "sim" for i in conferidos) / len(conferidos))
    r["itens_conferidos"] = len(conferidos)
    r["faltam"] = "; ".join(i for i in conferidos if tem[i] == "nao")
    return r


def montar(politicos) -> list[dict]:
    with open(politicos, newline="", encoding="utf-8") as f:
        folha = resumir_folha(csv.DictReader(f))
    formatos, robo_de, tentativas = ler_formatos(), robo_por_empresa(), marcas.ler_tentativas()
    saida = []
    for e in comum.ler_estado():
        k = comum.chave_orgao(e["uf"], e["municipio"], e["orgao"])
        robo = robo_de.get(e.get("empresa") or "", "")
        n = notas_do_orgao(e, folha.get(k), formatos.get(robo), robo, colunas_da_coleta(tentativas.get(k)))
        if n.get("situacao") in ("coletado", "sem-eleitos"):
            saida.append(n)
    return sorted(saida, key=lambda r: (r["uf"], r["municipio"], r["orgao"]))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="folha-municipal notas")
    ap.add_argument("--politicos", default=str(comum.POLITICOS),
                    help="a folha juntada (o politicos.csv que o publicar grava e o espelho serve)")
    a = ap.parse_args(argv)
    linhas = montar(a.politicos)
    comum.gravar_csv(NOTAS, linhas, CAMPOS)
    print(f"{NOTAS.name}: {len(linhas)} órgãos com folha")
    for c in ("disponibilidade", "atualidade", "nota_formato", "completude"):
        v = [int(r[c]) for r in linhas if r.get(c) not in (None, "")]
        if v:
            dist = Counter(v)
            print(f"  {c:16} {len(v)} órgãos; mediana {sorted(v)[len(v) // 2]}; "
                  + ", ".join(f"{k}: {dist[k]}" for k in sorted(dist, reverse=True)[:6]))
    print("  formato:", dict(Counter(r.get("formato") or "(sem)" for r in linhas).most_common()))


if __name__ == "__main__":
    main()
