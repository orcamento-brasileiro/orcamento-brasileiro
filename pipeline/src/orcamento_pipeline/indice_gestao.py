"""Índice de gestão municipal: a prefeitura cuida bem do dinheiro e cumpre o que a lei manda? Uma letra de A a D por
prefeitura, com o sinal de menos para quem descumpre uma regra da lei ou põe barreira no portal
(docs/indice-gestao/metodologia.md; mock aprovado em 21/12/2026 no Claude Design, artifact SLDHw5nBaoT6wDfK546WZ4).

    uv run indice-gestao contas [--ano 2025] [--siconfi PASTA] [--ranking ARQUIVO]   # no Mac, uma vez por ano
    uv run indice-gestao site                                                         # na publicação diária

Duas partes, porque as contas fecham uma vez por ano e o portal muda todo mês:

- `contas` lê a Declaração de Contas Anuais (DCA) de três anos nos caches do Siconfi (dca-ic, dca-id, dca-iab e dca-ie
  em data/raw/siconfi/; `uv run semente aplicar` traz os quatro do release), as cópias de pipeline/referencia/ dos
  mínimos de saúde e educação, do limite de pessoal da LRF e da nota da previdência, e o Ranking da qualidade da
  informação contábil e fiscal do Tesouro (prazo de entrega e acertos; baixado para data/raw/tesouro-ranking/). Grava
  pipeline/referencia/indice-gestao/contas-AAAA.csv, uma prefeitura por linha, só números do ente.
- `site` junta o arquivo de contas mais recente com a transparência da Prefeitura (a mesma conta da página
  /transparencia-verificada, folha_municipal/indice_site.py) e o quadro de pessoal contado pelos robôs
  (pipeline/referencia/folha-municipal/quadro/), e grava site/public/data/indicadores/indice-gestao.json (o resumo e
  a lista, que a página do índice busca) e indice-gestao-cidades.json (o detalhe de cada prefeitura).

A letra só sai com as três partes medidas: contas, regras e portal. Cada parte é uma nota de 0 a 1 com piso e meta
fixos; o índice é a média geométrica das três, com piso de 0,01, para que uma parte muito ruim puxe a letra para baixo.
A de 0,90 a 1, B de 0,75, C de 0,50, D abaixo. Planejamento e serviços ainda não entram. O quadro de pessoal fica
fora da letra. Só agregados por prefeitura: nenhum nome de pessoa.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import math
import statistics
import urllib.request
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path

from .cidades import PASTA_BRUTO, RAIZ, _so_letras

PASTA_REF = RAIZ / "pipeline" / "referencia"
PASTA_CONTAS = PASTA_REF / "indice-gestao"
QUADRO = PASTA_REF / "folha-municipal" / "quadro"
SAIDA = RAIZ / "site" / "public" / "data" / "indicadores" / "indice-gestao.json"
# o detalhe de cada prefeitura, para a página da cidade (lido só na montagem do site; a página do índice busca o leve)
SAIDA_CIDADES = SAIDA.with_name("indice-gestao-cidades.json")
RANKING_URL = "https://ranking-municipios.tesouro.gov.br/static/data/down_loads/municipios_bspn.zip"
PASTA_RANKING = RAIZ / "data" / "raw" / "tesouro-ranking"
ANEXOS = ("dca-ic", "dca-id", "dca-iab", "dca-ie")

# Contas em dia: nome → (piso, meta). Piso maior que a meta quer dizer "menor é melhor". Passar da meta não dá ponto a
# mais: guardar dinheiro demais ou investir além da conta não é gestão melhor (metodologia, princípio 4).
METAS_CONTAS = {
    "poupanca": (1.05, 0.85),      # pessoal, juros e custeio ÷ receita corrente, três anos somados
    "pessoal": (0.65, 0.45),       # pessoal (sem as intraorçamentárias) ÷ receita corrente, no ano
    "investimento": (0.02, 0.12),  # investimentos e inversões ÷ receita total, três anos somados
    "caixa_livre": (0.0, 0.10),    # (caixa − restos a pagar inscritos no ano) ÷ receita corrente, em 31/12
    "divida": (1.20, 0.30),        # empréstimos e financiamentos ÷ receita corrente, em 31/12
}
NOTA_ISP = {"A": 1.0, "B": 2 / 3, "C": 1 / 3, "D": 0.0}
LETRAS = ((0.90, "A"), (0.75, "B"), (0.50, "C"), (0.0, "D"))
MENOS = "−"
# A conta da LRF para o Executivo municipal: 54% da receita corrente líquida (art. 20, III, b); 48,6% é o alerta.
LIMITE_PESSOAL, ALERTA_PESSOAL = 0.54, 0.486
# Os mínimos da lei: 25% dos impostos em educação (Constituição, art. 212) e 15% em saúde (LC 141, art. 7º). O mínimo
# que a prefeitura declara no RREO vem às vezes errado (70%, 0,25), e a lei orgânica que pede mais não muda a regra
# federal: vale o da lei para todas.
MINIMO_EDUCACAO, MINIMO_SAUDE = 25.0, 15.0

CAMPOS_CONTAS = ["ibge", "ano", "pop", "marca", "rc", "pessoal_rs", *METAS_CONTAS, "educacao", "saude", "pessoal_lrf", "isp", "rgps", "dca", "prazo_rreo", "prazo_dca", "prazo_rgf",
                 "qualidade"]

# vínculos do quadro de pessoal (folha_municipal/quadro.py): os ativos, sem aposentados, estagiários, eleitos e conselho
ATIVOS = ["efetivo", "efetivo_comissao", "comissionado", "temporario", "clt", "cedido", "prestador", "indistinto",
          "outros"]


def nota(valor: float | None, piso: float, meta: float) -> float | None:
    """(valor − piso) ÷ (meta − piso), presa entre 0 e 1; None sem valor."""
    if valor is None:
        return None
    return min(1.0, max(0.0, (valor - piso) / (meta - piso)))


def letra(indice: float | None, menos: bool) -> str:
    if indice is None:
        return ""
    return next(l for de, l in LETRAS if indice >= de) + (MENOS if menos else "")


def media_geometrica(partes: list[float]) -> float:
    return math.exp(sum(math.log(max(p, 0.01)) for p in partes) / len(partes))


# ---------------------------------------------------------------------------------------------------------- contas --

def _ler_anexo(anexo: str, ano: int, pastas: list[Path]) -> dict[str, list[dict]]:
    for pasta in pastas:
        arq = pasta / anexo / f"{ano}.json.gz"
        if arq.exists():
            with gzip.open(arq, "rt", encoding="utf-8") as f:
                return json.load(f)
    return {}


def receita_corrente(itens: list[dict]) -> float | None:
    """Receita corrente realizada menos as deduções (FUNDEB e outras), sem as intraorçamentárias. Não é a receita
    corrente líquida da LRF, que ainda tira a contribuição dos servidores ao regime próprio: fica 3% a 5% acima dela."""
    liq: dict[str, float] = {}
    for i in itens:
        conta = " ".join((i.get("conta") or "").split())
        if not conta[:1].isdigit():
            continue
        chave = conta.split(" ")[0]
        if not chave.startswith("1.0.0.0"):
            continue
        v = float(i.get("valor") or 0)
        liq[chave] = liq.get(chave, 0.0) + (v if "Realizadas" in (i.get("coluna") or "") else -abs(v))
    return max(liq.values()) if liq else None


def _total_empenhado(itens: list[dict], nome: str) -> float | None:
    valores = [float(i.get("valor") or 0) for i in itens
               if i.get("coluna") == "Despesas Empenhadas" and _so_letras(i.get("conta") or "") == nome]
    return max(valores) if valores else None


def contas_do_ano(ic: list[dict], id_: list[dict], iab: list[dict], ie: list[dict]) -> dict | None:
    """Os números de um ano de uma prefeitura, da DCA consolidada (prefeitura, Câmara, autarquias e fundo de
    previdência juntos). O pessoal sai sem as despesas intraorçamentárias (contribuição patronal e aporte ao fundo
    próprio, que a DCA soma às aposentadorias pagas pelo fundo): sem isso, a cidade com regime próprio conta pessoal
    duas vezes."""
    from . import contas, receitas
    r = receitas.receita(ic) if ic else None
    nat = contas.natureza(id_) if id_ else None
    bal = contas.balanco(iab) if iab else None
    if not (r or nat or bal):
        return None
    d: dict = {"pop": next((int(i["populacao"]) for i in ic + id_ if i.get("populacao")), None),
               "rc": receita_corrente(ic) if ic else None,
               "receita": dict(zip(receitas.CAMPOS, r)).get("receita") if r else None}
    d |= dict(zip(contas.NATUREZA, nat)) if nat else {}
    d |= dict(zip(contas.BALANCO, bal)) if bal else {}
    despesa = _total_empenhado(ie, "despesasexcetointraorcamentarias")
    total = _total_empenhado(id_, "totalgeraldadespesa")
    intra = max(0.0, total - despesa) if despesa and total else None
    d["pessoal_liq"] = d["pessoal"] - intra if d.get("pessoal") is not None and intra is not None else None
    return d


def consistente(d: dict | None) -> bool:
    """Contas que fecham: receita corrente positiva e de pelo menos metade da total, pessoal entre 15% e 120% dela,
    e o balanço com o caixa."""
    if not d:
        return False
    rc, rec, pes = d.get("rc"), d.get("receita"), d.get("pessoal_liq")
    if not rc or rc <= 0 or not rec or rc < 0.5 * rec:
        return False
    if pes is None or not 0.15 <= pes / rc <= 1.2:
        return False
    return d.get("caixa") is not None


def indicadores(anos: list[dict | None]) -> dict | None:
    """Os cinco indicadores do último ano da lista (três anos, do mais antigo ao mais novo). None se o último ano não
    fecha. Poupança e investimento somam os três anos, porque a obra sobe no ano da eleição; sem os três, ficam vazios."""
    d = anos[-1]
    if not consistente(d):
        return None

    def soma(campos):
        if not all(consistente(a) and all(a.get(c) is not None for c in campos) for a in anos):
            return None
        return sum(a[c] for a in anos for c in campos)

    rc3, corr3 = soma(["rc"]), soma(["pessoal_liq", "juros", "custeio"])
    inv3, rec3 = soma(["investimentos", "inversoes"]), soma(["receita"])
    rp = (d.get("rp_processados") or 0) + (d.get("rp_nao_processados") or 0)
    return {
        "poupanca": corr3 / rc3 if corr3 is not None and rc3 else None,
        "pessoal": d["pessoal_liq"] / d["rc"],
        "investimento": inv3 / rec3 if inv3 is not None and rec3 else None,
        "caixa_livre": (d["caixa"] - rp) / d["rc"],
        "divida": ((d.get("emprestimos_curto") or 0) + (d.get("emprestimos_longo") or 0)) / d["rc"],
    }


def _num(x) -> float | None:
    """Número do arquivo do Tesouro, que mistura ponto e vírgula decimal."""
    if x in ("", None):
        return None
    return float(str(x).replace(",", "."))


def ler_ranking(arquivo: Path | None, ano: int) -> dict[str, tuple]:
    """ibge → (prazo do RREO, prazo da DCA, prazo do RGF, acertos), cada um de 0 a 1, do ano pedido. O arquivo é o CSV
    do Ranking da qualidade da informação (municipios_bspn_base.csv) ou o zip dele; sem arquivo, baixa o zip."""
    if arquivo is None:
        PASTA_RANKING.mkdir(parents=True, exist_ok=True)
        arquivo = PASTA_RANKING / "municipios_bspn.zip"
        if not arquivo.exists():
            print(f"baixando {RANKING_URL}", flush=True)
            req = urllib.request.Request(RANKING_URL, headers={"User-Agent": "orcamento-brasileiro (pipeline)"})
            with urllib.request.urlopen(req, timeout=600) as resp:
                arquivo.write_bytes(resp.read())
    if arquivo.suffix == ".zip":
        with zipfile.ZipFile(arquivo) as z:
            nome = next(n for n in z.namelist() if n.endswith(".csv"))
            texto = z.read(nome).decode("utf-8-sig")
    else:
        texto = arquivo.read_text(encoding="utf-8-sig")
    out = {}
    for r in csv.DictReader(io.StringIO(texto), delimiter=";"):
        if r.get("exercicio") != str(ano):
            continue
        acertos = _num(r.get("per_acertos"))
        if acertos is not None and acertos > 1.5:   # o arquivo pode vir em % ou em fração
            acertos /= 100
        out[r["Ente"]] = (_num(r.get("D1_00006")), _num(r.get("D1_00007")), _num(r.get("D1_00008")), acertos)
    return out


def ultimo_ano_com_dca(pastas: list[Path]) -> int:
    anos = [int(p.name[:4]) for pasta in pastas for p in (pasta / "dca-iab").glob("*.json.gz")]
    for ano in sorted(set(anos), reverse=True):
        if all(any((pasta / a / f"{ano}.json.gz").exists() for pasta in pastas) for a in ANEXOS):
            return ano
    raise SystemExit("faltam os caches da DCA (dca-ic, dca-id, dca-iab, dca-ie): rode `uv run semente aplicar`")


def montar_contas(ano: int, pastas: list[Path], ranking: dict[str, tuple]) -> list[dict]:
    dca = {a: {k: _ler_anexo(k, a, pastas) for k in ANEXOS} for a in range(ano - 2, ano + 1)}
    minimos = json.loads((PASTA_REF / "minimos-prefeituras.json").read_text())["anos"].get(str(ano), {})
    pessoal = json.loads((PASTA_REF / "pessoal-prefeituras.json").read_text())["anos"].get(str(ano), {})
    prev = json.loads((PASTA_REF / "previdencia.json").read_text())
    isp = {k: v[0] for k, v in prev["entes"].items() if len(k) == 7}
    rgps = {str(k) for k in prev.get("rgps", [])}
    entes = {k for a in dca.values() for x in a.values() for k in x} | set(minimos) | set(pessoal)
    linhas = []
    for ibge in sorted(e for e in entes if len(e) == 7 and not e.startswith("53")):   # Brasília é o DF
        anos = [contas_do_ano(*(dca[a][k].get(ibge) or [] for k in ANEXOS)) for a in range(ano - 2, ano + 1)]
        d = anos[-1]
        ind = indicadores(anos)
        marca = "contas-nao-entregues" if d is None else "" if ind else "contas-inconsistentes"
        mi = minimos.get(ibge)
        pl = pessoal.get(ibge)
        lrf = pl[0] / pl[1] if pl and pl[1] and 0.1 < pl[0] / pl[1] < 1.5 else None
        rk = ranking.get(ibge, (None,) * 4)
        linhas.append({
            "ibge": ibge, "ano": ano, "pop": (d or {}).get("pop") or "", "marca": marca,
            "rc": _r((d or {}).get("rc")), "pessoal_rs": _r((d or {}).get("pessoal_liq")),
            **{k: _f((ind or {}).get(k)) for k in METAS_CONTAS},
            "educacao": mi[2] if mi and mi[2] is not None else "", "saude": mi[0] if mi and mi[0] is not None else "",
            "pessoal_lrf": _f(lrf), "isp": isp.get(ibge, ""), "rgps": "sim" if ibge in rgps else "",
            "dca": "nao-entregue" if d is None else "ok" if consistente(d) else "inconsistente",
            "prazo_rreo": _f(rk[0]), "prazo_dca": _f(rk[1]), "prazo_rgf": _f(rk[2]), "qualidade": _f(rk[3]),
        })
    return linhas


def _r(v: float | None) -> int | str:
    return "" if v is None else round(v)


def _f(v: float | None) -> str:
    return "" if v is None else f"{v:.4f}"


def gravar_contas(linhas: list[dict], ano: int) -> Path:
    PASTA_CONTAS.mkdir(parents=True, exist_ok=True)
    arq = PASTA_CONTAS / f"contas-{ano}.csv"
    with arq.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS_CONTAS)
        w.writeheader()
        w.writerows(linhas)
    return arq


# ------------------------------------------------------------------------------------------------------------ site --

def _fl(x: str | None) -> float | None:
    return float(x) if x not in ("", None) else None


def ler_contas() -> tuple[int, dict[str, dict]]:
    """O arquivo de contas mais recente: (ano, ibge → linha com os números já convertidos)."""
    arqs = sorted(PASTA_CONTAS.glob("contas-*.csv"))
    if not arqs:
        raise SystemExit(f"falta {PASTA_CONTAS}/contas-AAAA.csv: rode `uv run indice-gestao contas` no Mac")
    ano = int(arqs[-1].stem.split("-")[1])
    out = {}
    with arqs[-1].open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[r["ibge"]] = {k: (v if k in ("ibge", "marca", "isp", "rgps", "dca") else _fl(v)) for k, v in r.items()}
    return ano, out


def parte_contas(r: dict) -> tuple[float | None, dict]:
    """A nota de contas (média simples das notas que existem, com pelo menos três) e a nota de cada indicador."""
    if r.get("marca"):
        return None, {}
    notas = {k: nota(r.get(k), *METAS_CONTAS[k]) for k in METAS_CONTAS}
    validas = [v for v in notas.values() if v is not None]
    return (sum(validas) / len(validas) if len(validas) >= 3 else None), notas


def _prazo(r: dict) -> float | None:
    v = [r.get(k) for k in ("prazo_rreo", "prazo_dca", "prazo_rgf") if r.get(k) is not None]
    return sum(v) / len(v) if v else None


def parte_regras(r: dict) -> tuple[float | None, dict, list[str]]:
    """A nota de regras (média simples das notas que existem), a nota de cada uma e as regras descumpridas.
    A régua é curta, com o piso um pouco abaixo da regra, para separar quem faltou por pouco de quem faltou muito."""
    edu = v if (v := r.get("educacao")) is not None and 1 <= v <= 100 else None
    sau = v if (v := r.get("saude")) is not None and 1 <= v <= 100 else None
    lrf = r.get("pessoal_lrf")
    edu_min, sau_min = MINIMO_EDUCACAO, MINIMO_SAUDE
    q = r.get("qualidade")
    notas = {
        "educacao": nota(edu, edu_min - 5, edu_min),
        "saude": nota(sau, sau_min - 3, sau_min),
        "pessoal_lrf": nota(lrf, LIMITE_PESSOAL, ALERTA_PESSOAL),
        "previdencia": NOTA_ISP.get(r.get("isp") or ""),
        "dca": 1.0 if r.get("dca") == "ok" else 0.0,
        "prazo": _prazo(r),
        "qualidade": nota(q, 0.65, 0.95),
    }
    descumpriu = [k for k, cond in (("educacao", edu is not None and edu < edu_min),
                                    ("saude", sau is not None and sau < sau_min),
                                    ("pessoal", lrf is not None and lrf > LIMITE_PESSOAL),
                                    ("dca", r.get("dca") == "nao-entregue")) if cond]
    validas = [v for v in notas.values() if v is not None]
    return (sum(validas) / len(validas) if validas else None), notas, descumpriu


def prefeituras_transparencia() -> tuple[str, dict[str, list]]:
    """O mês da coleta e, por ibge, a linha da Prefeitura na página /transparencia-verificada (a mesma conta, para as
    duas páginas darem o mesmo número). Estão ali todas as Prefeituras do mapa, com ou sem nota."""
    from .folha_municipal import indice_site
    doc = indice_site.montar()
    return doc["mesColeta"], {str(l[2]): l for l in doc["orgaos"] if l[3] == "p" and l[2] is not None}


def ler_quadro(contas: dict[str, dict]) -> dict[str, dict]:
    """ibge → o quadro de pessoal da Prefeitura contado pelo robô: quantos em cada vínculo entre os ativos, o mês e
    o que dá para dizer da folha. `parcial` marca a folha que soma menos da metade do gasto com pessoal declarado
    (vezes 13) ou que veio com o valor zerado: aí os fatos de valor não aparecem."""
    out = {}
    for arq in sorted(QUADRO.glob("*.csv")):
        with arq.open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["orgao"] != "prefeitura" or r["situacao"] != "contado":
                    continue
                n = {g: int(r.get(g) or 0) for g in ATIVOS}
                ativos = sum(n.values())
                if not ativos:
                    continue
                pessoal = (contas.get(r["ibge"]) or {}).get("pessoal_rs")
                bruto = _fl(r.get("bruto_soma"))
                folha = bruto * 13 / pessoal if bruto and pessoal and pessoal > 0 else None
                parcial = "valor zerado no portal" in (r.get("detalhe") or "") or (folha is not None and folha < 0.5)
                if folha is not None and folha > 1.3:   # a folha soma mais que o gasto declarado: não dá para dizer
                    folha = None
                adm = json.loads(r["admitidos_12m"]) if r.get("admitidos_12m") and r.get("campo_admissao") else None
                out[r["ibge"]] = {
                    "mes": r["mes"], "ativos": ativos,
                    # [concursados, em cargo de comissão (dos quais concursados), temporários, CLT, outros]
                    "vinculos": [n["efetivo"], n["comissionado"] + n["efetivo_comissao"], n["efetivo_comissao"],
                                 n["temporario"], n["clt"], n["cedido"] + n["prestador"] + n["indistinto"] + n["outros"]],
                    "folha": None if parcial or folha is None else round(folha, 2),
                    "parcial": parcial,
                    "acima_prefeito": None if parcial or r.get("acima_prefeito") in ("", None) else int(r["acima_prefeito"]),
                    "admitidos": round(100 * sum(v for k, v in adm.items() if k in ATIVOS) / ativos) if adm is not None else None,
                }
    return out


def _cem(v: float | None) -> int | None:
    return None if v is None else round(100 * v)


def _mediana(xs: list[float]) -> float | None:
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def montar_site() -> dict:
    ano, contas = ler_contas()
    mes_portal, transp = prefeituras_transparencia()
    quadro = ler_quadro(contas)
    linhas = []
    for ibge in sorted(set(contas) | set(transp)):
        if str(ibge).startswith("53"):
            continue  # Brasília não tem prefeitura: quem cuida da cidade é o governo do Distrito Federal
        r = contas.get(ibge) or {}
        t = transp.get(ibge)
        nc, notas_c = parte_contas(r) if r else (None, {})
        nr, notas_r, descumpriu = parte_regras(r) if r else (None, {}, [])
        nt = t[5] / 100 if t and t[5] is not None else None
        barreiras = t[10].split(";") if t and t[10] else []
        partes = [nc, nr, nt]
        ind = media_geometrica(partes) if all(p is not None for p in partes) else None
        linhas.append({"ibge": ibge, "r": r, "t": t, "quadro": quadro.get(ibge), "nc": nc, "nr": nr, "nt": nt,
                       "notas_c": notas_c, "notas_r": notas_r, "descumpriu": descumpriu, "barreiras": barreiras,
                       "indice": ind, "letra": letra(ind, bool(descumpriu or barreiras))})
    com = sorted((l for l in linhas if l["indice"] is not None), key=lambda l: -l["indice"])
    # posição de 1 a N, empate pela nota arredondada (dois 87 ficam na mesma posição)
    pos, anterior = 0, None
    for k, l in enumerate(com, 1):
        v = round(100 * l["indice"])
        if v != anterior:
            pos, anterior = k, v
        l["pos"] = pos

    # nome e UF vêm da transparência, que traz todas as Prefeituras do mapa; sem ela, a prefeitura fica fora da lista
    lista, cidades = [], {}
    for l in linhas:
        if not l["t"]:
            continue
        nome, uf = l["t"][1], l["t"][0]
        r, q = l["r"], l["quadro"]
        lista.append([int(l["ibge"]), nome, uf, _cem(l["indice"]), l["letra"], l.get("pos"), _cem(l["nc"]),
                      _cem(l["nr"]), _cem(l["nt"])])
        t = l["t"]
        tema = t[8][0] if t and t[8] and t[8][0] else None
        cidades[l["ibge"]] = {
            "marca": r.get("marca") or ("sem-contas" if not r else ""),
            "descumpriu": l["descumpriu"], "barreiras": l["barreiras"],
            # contas: [poupança, pessoal, investimento, caixa livre, dívida] em R$ de cada R$ 100, e a nota de cada
            "contas": [_r2(r.get(k)) for k in METAS_CONTAS] if r and not r.get("marca") else None,
            "notasContas": [_cem(l["notas_c"].get(k)) for k in METAS_CONTAS] if l["notas_c"] else None,
            # regras: [educação %, saúde %, pessoal LRF %, ISP (letra, "inss" sem fundo próprio),
            #          DCA (ok|inconsistente|nao-entregue), prazo do RREO, da DCA e do RGF (0–1), acertos (0–1)]
            "regras": [_r1(r.get("educacao")), _r1(r.get("saude")),
                       _r1(100 * r["pessoal_lrf"]) if r.get("pessoal_lrf") is not None else None,
                       r.get("isp") or ("inss" if r else ""), r.get("dca") or "nao-entregue",
                       r.get("prazo_rreo"), r.get("prazo_dca"), r.get("prazo_rgf"),
                       None if r.get("qualidade") is None else round(r["qualidade"], 3)] if r else None,
            # portal: as quatro notas e os fatos da folha dos políticos (indice_site.fatos), e o aviso
            "portal": [tema[:4], tema[6] if len(tema) > 6 else None, t[6], t[7]] if tema else ([None, None, t[6], t[7]] if t else None),
            "quadro": q,
        }

    letras = Counter(l["letra"].rstrip(MENOS) for l in com)
    desc = Counter(d for l in com for d in l["descumpriu"])
    fora_go = [100 * q["vinculos"][1] / q["ativos"] for i, q in quadro.items() if i[:2] != "52"]
    resumo = {
        "prefeituras": len(contas), "com_letra": len(com),
        "indice": _cem(_mediana([l["indice"] for l in com])),
        "letras": {l: letras.get(l, 0) for _, l in LETRAS},
        "menos": sum(l["letra"].endswith(MENOS) for l in com),
        "menos_regra": sum(bool(l["descumpriu"]) for l in com),
        "menos_barreira": sum(bool(l["barreiras"]) for l in com),
        "descumpriu": dict(desc),
        "gastou_mais": sum(1 for l in com if (l["r"].get("poupanca") or 0) > 1),
        "sem_portal": sum(1 for l in linhas if l["nc"] is not None and l["nr"] is not None and l["nt"] is None),
        "quadro": {
            "prefeituras": len(quadro), "pessoas": sum(q["ativos"] for q in quadro.values()),
            "comissao_mediana_fora_go": round(_mediana(fora_go)) if fora_go else None,
            "comissao_acima_30": sum(1 for q in quadro.values() if q["vinculos"][1] > 0.3 * q["ativos"]),
            "comissao_acima_30_go": sum(1 for i, q in quadro.items() if i[:2] == "52" and q["vinculos"][1] > 0.3 * q["ativos"]),
            "temporarios_acima_50": sum(1 for q in quadro.values() if q["vinculos"][3] > 0.5 * q["ativos"]),
            "parcial": sum(1 for q in quadro.values() if q["parcial"]),
        },
    }
    ufs: dict[str, list] = {}
    for l in com:   # quem tem letra tem a linha da transparência, que traz a UF
        ufs.setdefault(l["t"][0], []).append(l)
    return {
        "gerado": date.today().isoformat(),
        "anoContas": ano,
        "mesPortal": mes_portal,
        "resumo": resumo,
        # uf: [prefeituras com letra, índice, contas, regras, portal (medianas, de 0 a 100)]
        "ufs": {uf: [len(ls), _cem(_mediana([l["indice"] for l in ls])), _cem(_mediana([l["nc"] for l in ls])),
                     _cem(_mediana([l["nr"] for l in ls])), _cem(_mediana([l["nt"] for l in ls]))]
                for uf, ls in sorted(ufs.items())},
        "colunas": ["ibge", "municipio", "uf", "indice", "letra", "posicao", "contas", "regras", "portal"],
        "lista": lista,
        "cidades": cidades,
    }


def _r1(v: float | None) -> float | None:
    return None if v is None else round(v, 1)


def _r2(v: float | None) -> float | None:
    """razão → R$ de cada R$ 100, com duas casas (0,0064 → 0,64)"""
    return None if v is None else round(100 * v, 2)


def main() -> None:
    ap = argparse.ArgumentParser(prog="indice-gestao", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("contas", help="lê a DCA, as regras e o ranking do Tesouro de um ano (no Mac, uma vez por ano)")
    c.add_argument("--ano", type=int, help="o ano das contas (padrão: o último com os quatro anexos da DCA)")
    c.add_argument("--siconfi", type=Path, action="append", default=[], help="outra pasta com {anexo}/{ano}.json.gz")
    c.add_argument("--ranking", type=Path, help="municipios_bspn_base.csv ou o zip (padrão: baixa do Tesouro)")
    sub.add_parser("site", help="junta as contas com o portal e o quadro de pessoal (publicação diária)")
    args = ap.parse_args()
    if args.cmd == "contas":
        pastas = [*args.siconfi, PASTA_BRUTO]
        ano = args.ano or ultimo_ano_com_dca(pastas)
        linhas = montar_contas(ano, pastas, ler_ranking(args.ranking, ano))
        arq = gravar_contas(linhas, ano)
        marcas = Counter(l["marca"] or "com contas" for l in linhas)
        print(f"{ano}: {len(linhas)} prefeituras ({dict(marcas)}); {arq.relative_to(RAIZ)}")
        return
    doc = montar_site()
    cidades = doc.pop("cidades")
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    tamanhos = []
    for arq, conteudo in ((SAIDA, doc), (SAIDA_CIDADES, {"anoContas": doc["anoContas"], "cidades": cidades})):
        texto = json.dumps(conteudo, ensure_ascii=False, separators=(",", ":"))
        arq.write_text(texto, encoding="utf-8")
        tamanhos.append(f"{arq.relative_to(RAIZ)} ({len(texto) / 1e6:.1f} MB)")
    r = doc["resumo"]
    print(f"{r['com_letra']} de {r['prefeituras']} prefeituras com letra; letras {r['letras']}; {r['menos']} com −; "
          + "; ".join(tamanhos))


if __name__ == "__main__":
    main()
