"""Análise: a emenda de saúde compra o posto ou paga a conta do mês?

    uv run analise-emendas-saude     # lê as planilhas do FNS já baixadas (uv run fns) e calcula

Insumos:
- as planilhas de propostas do Fundo Nacional de Saúde (fns.py): cada emenda de saúde paga de 2016 a
  2024 (individuais) e as de comissão de 2024, com o fundo que recebeu, a cidade e o objeto
  ("INCREMENTO PAP", "EQUIPAMENTO", "UBS"…);
- o que cada prefeitura gastou em saúde no último ano (despesa liquidada na função 10, do SICONFI,
  o mesmo número da página de cada cidade: site/src/gerado/gasto/municipios/<ano>.json).

O que sai:
- para quê, ano a ano: custeio (os "incrementos" do teto da atenção básica e da média e alta
  complexidade, que pagam o funcionamento do que já existe), equipamento e obra;
- quem recebe: o fundo da prefeitura ou o do governo do estado (pelo nome e, quando o nome engana, pelo CNPJ: fns.py);
- quanto pesa: a emenda paga ao fundo municipal frente ao que a prefeitura gastou em saúde no ano,
  cidade por cidade, por porte e por estado. O fundo estadual fica fora dessa conta: ele tem sede na
  capital, mas não é dinheiro da prefeitura da capital.

- a emenda soma ou substitui: entre 2015–17 e 2022–24, em reais de hoje e por morador, quanto o gasto em saúde da
  prefeitura subiu para cada R$ 1 a mais de emenda, comparando cidades do mesmo estado e do mesmo porte;
- as internações que a atenção básica evitaria (SIH, lista da Portaria SAS/MS 221/2008), por mil moradores, pela
  cidade onde o paciente mora; o pré-natal das grávidas (SINASC: 7 consultas ou mais, começo nos 3 primeiros meses);
- a mortalidade infantil (DATASUS, o mesmo dado da página de cada cidade) nos mesmos dois períodos, em cinco grupos
  de cidades pela emenda acumulada por morador. Os grupos são feitos dentro de cada porte, e os nascimentos e
  óbitos de cada grupo são somados: cidade pequena sozinha é ruído.

Limites: o ano da planilha é o da proposta, não o do pagamento; as emendas de bancada não estão nas
planilhas; a despesa da prefeitura é a liquidada no ano, de todas as fontes. A fatia é uma medida de
tamanho, não a prova de que a emenda pagou aquela despesa.

Saída: data/analises/emendas-saude/resultados.json, com cópia em analises/emendas-saude/resultados.json.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import statistics
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict

from . import cidades as c
from . import fns
from . import saude

ANO = 2024   # o último ano em que o Portal registra o Banco do Brasil; a partir de 2025 a cidade já vem no Portal
SAIDA = c.RAIZ / "data" / "analises" / "emendas-saude" / "resultados.json"
COPIA = c.RAIZ / "analises" / "emendas-saude" / "resultados.json"
MUNICIPIOS = c.RAIZ / "site" / "public" / "data" / "cidades" / "municipios.json"
PASTA_GASTO = c.RAIZ / "site" / "src" / "gerado" / "gasto" / "municipios"
GASTO = PASTA_GASTO / f"{ANO}.json"
IPCA = c.RAIZ / "data" / "raw" / "ipca" / "ipca_1737.json"
MORTALIDADE = c.RAIZ / "site" / "public" / "data" / "indicadores" / "saude.json"
ANTES, DEPOIS = (2015, 2016, 2017), (2022, 2023, 2024)
REPASSE_ANTES = (2016, 2017)   # o repasse: as planilhas do FNS começam em 2016, então 2015 não tem como tirar a emenda
ANTES_PANDEMIA_INICIO, ANTES_PANDEMIA_FIM = (2015, 2016), (2018, 2019)
ANOS_SINASC = (2015, 2016, 2017, 2018, 2019, 2022, 2023, 2024)
SINASC_RESUMO = c.RAIZ / "data" / "analises" / "emendas-saude" / "sinasc.json.gz"
REGIOES = {"1": "Norte", "2": "Nordeste", "3": "Sudeste", "4": "Sul", "5": "Centro-Oeste"}
CORTES = (0.05, 0.10, 0.20, 0.25, 0.50)
GRANDE = 50_000
DF = "5300108"   # o Distrito Federal não é prefeitura


def objeto(o: str) -> str:
    """O objeto da proposta em quatro grupos."""
    if o.startswith("INCREMENTO"):
        return "custeio"
    if o == "EQUIPAMENTO":
        return "equipamento"
    if any(p in o for p in ("UBS", "CAPS", "ACADEMIA", "CONSTRU", "REFORMA", "AMPLIA", "UPA", "OBRA")):
        return "obra"
    return "outros"


def inclinacao(xs: list[float], ys: list[float]) -> tuple[float, float]:
    """Mínimos quadrados de y em x: a inclinação e o erro-padrão robusto."""
    mx, my = statistics.mean(xs), statistics.mean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    ep = sum((y - my - b * (x - mx)) ** 2 * (x - mx) ** 2 for x, y in zip(xs, ys)) ** 0.5 / sxx
    return b, ep


def dentro_do_grupo(linhas: list[dict], grupo, x: str, y: str, minimo: int = 5) -> tuple[float, float]:
    """A inclinação de y em x comparando só cidades do mesmo grupo (tira a média de cada grupo)."""
    grupos: dict = defaultdict(list)
    for l in linhas:
        grupos[grupo(l)].append(l)
    xs, ys = [], []
    for v in grupos.values():
        if len(v) < minimo:
            continue
        mx, my = statistics.mean(l[x] for l in v), statistics.mean(l[y] for l in v)
        xs += [l[x] - mx for l in v]
        ys += [l[y] - my for l in v]
    return inclinacao(xs, ys)


def com_controle(linhas: list[dict], grupo, x: str, z: str, y: str, peso: str, minimo: int = 5) -> tuple[float, float]:
    """A inclinação de y em x controlando z, só dentro de cada grupo, com peso (mínimos quadrados ponderados,
    erro-padrão robusto). Aqui: a melhora do indicador pela emenda, entre cidades que partiam do mesmo nível."""
    grupos: dict = defaultdict(list)
    for l in linhas:
        grupos[grupo(l)].append(l)
    pontos = []
    for v in grupos.values():
        sw = sum(l[peso] for l in v)
        if len(v) < minimo or not sw:
            continue
        m = {k: sum(l[k] * l[peso] for l in v) / sw for k in (x, z, y)}
        pontos += [(l[x] - m[x], l[z] - m[z], l[y] - m[y], l[peso]) for l in v]
    sxx = sum(w * a * a for a, _, _, w in pontos)
    sxz = sum(w * a * b for a, b, _, w in pontos)
    szz = sum(w * b * b for _, b, _, w in pontos)
    sxy = sum(w * a * e for a, _, e, w in pontos)
    szy = sum(w * b * e for _, b, e, w in pontos)
    det = sxx * szz - sxz * sxz
    bx, bz = (szz * sxy - sxz * szy) / det, (sxx * szy - sxz * sxy) / det
    # erro-padrão robusto do coeficiente de x (sanduíche, 2 × 2)
    i00, i01, i11 = szz / det, -sxz / det, sxx / det
    m00 = m01 = m11 = 0.0
    for a, b, e, w in pontos:
        r = w * (e - bx * a - bz * b)
        m00 += r * r * a * a
        m01 += r * r * a * b
        m11 += r * r * b * b
    var = i00 * (i00 * m00 + i01 * m01) + i01 * (i00 * m01 + i01 * m11)
    return bx, var ** 0.5


def em_quintos(linhas: list[dict], chave, grupo, partes: int = 5) -> list[list[dict]]:
    """Cinco grupos pela ordem de `chave`, cortados dentro de cada `grupo` (o porte): cada quinto tem cidades de todos os portes."""
    grupos: dict = defaultdict(list)
    for l in linhas:
        grupos[grupo(l)].append(l)
    quintos: list[list[dict]] = [[] for _ in range(partes)]
    for v in grupos.values():
        v = sorted(v, key=chave)
        for i, l in enumerate(v):
            quintos[min(partes - 1, i * partes // len(v))].append(l)
    return quintos


def sus_federal(itens: list[dict]) -> float | None:
    """O repasse fundo a fundo do SUS da União à prefeitura no ano (corrente e capital), pela DCA (Anexo I-C).
    O plano de contas mudou duas vezes: 1.7.2.1.33 até 2017, 1.7.1.8.03/04 de 2018 a 2021, 1.7.1.3 depois.
    Inclui as emendas pagas fundo a fundo, que entram pelo mesmo caminho; convênios ficam fora."""
    v: dict[str, float] = defaultdict(float)
    for it in itens:
        if it["coluna"] == "Receitas Brutas Realizadas":
            v[it["conta"].split(" ")[0]] += it["valor"]
    soma = lambda *cs: sum(v.get(c_, 0.0) for c_ in cs)
    if "1.7.2.1.33.00.00" in v:
        return v["1.7.2.1.33.00.00"]
    if any(c_.startswith("1.7.1.8.03") for c_ in v):
        return soma("1.7.1.8.03.0.0", "1.7.1.8.04.0.0", "2.4.1.8.03.0.0", "2.4.1.8.04.0.0")
    corrente = v.get("1.7.1.3.00.0.0") or soma("1.7.1.3.50.0.0", "1.7.1.3.51.0.0", "1.7.1.3.99.0.0")
    capital = v.get("2.4.1.1.00.0.0") or soma("2.4.1.1.50.0.0", "2.4.1.1.51.0.0", "2.4.1.1.99.0.0")
    return (corrente + capital) or None


def repasses_sus(anos) -> dict[int, dict[str, float]]:
    """ano → ibge → repasse do SUS da União, do cache da DCA (uv run semente aplicar dca-ic)."""
    saida = {}
    for a in anos:
        arq = c.PASTA_BRUTO / "dca-ic" / f"{a}.json.gz"
        if not arq.exists():
            raise SystemExit(f"falta {arq.relative_to(c.RAIZ)}: rode `uv run semente aplicar dca-ic`")
        dados = json.loads(gzip.decompress(arq.read_bytes()))
        saida[a] = {k: x for k, itens in dados.items() if len(k) == 7 and (x := sus_federal(itens))}
    return saida


def sinasc() -> dict[int, dict[str, list[int]]]:
    """ano → ibge → [nascidos, com o nº de consultas informado, 7 ou mais consultas, com o mês de início
    informado, começou no 1º trimestre], pela cidade da mãe. Conta uma vez e guarda em SINASC_RESUMO."""
    feito = json.loads(gzip.decompress(SINASC_RESUMO.read_bytes())) if SINASC_RESUMO.exists() else {}
    seis = {ibge[:6]: ibge for ibge in json.loads(saude.NOMES.read_text(encoding="utf-8"))["mun"]}
    mudou = False
    for a in ANOS_SINASC:
        if str(a) in feito:
            continue
        mun: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0, 0])
        for l in saude.linhas(saude.baixar(f"SINASC/csv/SINASC_{a}_csv.zip")):
            ibge = seis.get((l.get("CODMUNRES") or "").strip()[:6])
            if not ibge:
                continue
            x = mun[ibge]
            x[0] += 1
            consultas = (l.get("CONSULTAS") or "").strip()
            if consultas in ("1", "2", "3", "4"):
                x[1] += 1
                x[2] += consultas == "4"
            mes = (l.get("MESPRENAT") or "").strip()
            if mes.isdigit() and 1 <= int(mes) <= 9:
                x[3] += 1
                x[4] += int(mes) <= 3
        feito[str(a)] = dict(mun)
        mudou = True
        print(f"SINASC {a}: {sum(v[0] for v in mun.values()):,} nascidos".replace(",", "."), flush=True)
    if mudou:
        SINASC_RESUMO.parent.mkdir(parents=True, exist_ok=True)
        SINASC_RESUMO.write_bytes(gzip.compress(json.dumps(feito, separators=(",", ":")).encode(), mtime=0))
    return {int(a): v for a, v in feito.items()}


# Internações por condições sensíveis à atenção primária (ICSAP): a lista oficial do Ministério da Saúde
# (Portaria SAS/MS nº 221, de 17/4/2008), em códigos da CID-10 sem o ponto. Um intervalo "A15-A16" vale para
# todos os códigos que começam entre os dois; "A150-A153" desce ao quarto caractere.
ICSAP = """
A37 A36 A33-A35 B26 B06 B05 A95 B16 G000 A170 A19 A150-A153 A160-A162 A154-A159 A163-A169 A171-A179 A18 I00-I02 A51-A53
B50-B54 B77 E86 A00-A09 D50 E40-E46 E50-E64 H66 J00-J03 J06 J31 J13-J14 J153-J154 J158-J159 J181 J45-J46 J20-J21
J40-J44 J47 I10-I11 I20 I50 J81 I63-I67 I69 G45-G46 E10-E14 G40-G41 N10-N12 N30 N34 N390 A46 L01-L04 L08 N70-N73
N75-N76 K25-K28 K920-K922 O23 A50 P350
""".split()


def sensivel_a_atencao_primaria(cid: str) -> bool:
    """O diagnóstico principal da internação está na lista da Portaria 221/2008?"""
    cid = (cid or "").strip().upper().replace(".", "")
    for item in ICSAP:
        ini, _, fim = item.partition("-")
        fim = fim or ini
        if ini <= cid[: len(ini)] <= fim[: len(ini)] if len(ini) == len(fim) else cid.startswith(ini):
            return True
    return False


URL_SIH = "ftp://ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Dados/RD{uf}{aa}{mm}.dbc"
PASTA_SIH = c.RAIZ / "data" / "raw" / "datasus" / "sih-residencia"
ANOS_SIH = (2015, 2016, 2017, 2018, 2019, 2022, 2023, 2024)


def _sih_mes(uf: str, ano: int, mes: int) -> dict[str, list[int]]:
    """Um arquivo do SIH → {ibge de 6 dígitos da cidade do paciente: [internações, sensíveis à atenção primária]}.
    Só a primeira AIH de cada internação (IDENT = 1). O .dbc (até 50 MB) é aberto e apagado; fica o total por cidade."""
    import datasus_dbc
    import dbfread
    cache = PASTA_SIH / f"RD{uf}{ano % 100:02d}{mes:02d}.json"
    if cache.exists():
        return json.loads(cache.read_text())
    with tempfile.TemporaryDirectory() as d:
        dbc = os.path.join(d, "rd.dbc")
        for tentativa in range(4):
            try:
                req = urllib.request.Request(URL_SIH.format(uf=uf, aa=f"{ano % 100:02d}", mm=f"{mes:02d}"))
                with urllib.request.urlopen(req, timeout=900) as resp, open(dbc, "wb") as f:
                    shutil.copyfileobj(resp, f)
                break
            except Exception as erro:   # o FTP do DATASUS cai e volta
                if "550" in str(erro):
                    return {}
                if tentativa == 3:
                    raise
                time.sleep(30 * (tentativa + 1))
        dbf = os.path.join(d, "rd.dbf")
        datasus_dbc.decompress(dbc, dbf)
        # Registros de tamanho fixo: recorta só as três colunas, sem o dbfread linha a linha (dez vezes mais rápido).
        tabela = dbfread.DBF(dbf, encoding="latin-1", load=False)
        pos, inicio = {}, 1   # o primeiro byte de cada registro é a marca de apagado
        for campo in tabela.fields:
            pos[campo.name] = (inicio, inicio + campo.length)
            inicio += campo.length
        (i0, i1), (m0, m1), (d0, d1) = pos["IDENT"], pos["MUNIC_RES"], pos["DIAG_PRINC"]
        tam, cab = tabela.header.recordlen, tabela.header.headerlen
        por: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        sensivel: dict[str, bool] = {}
        with open(dbf, "rb") as f:
            f.seek(cab)
            while (reg := f.read(tam)) and len(reg) == tam:
                if reg[0:1] == b"*" or reg[i0:i1].strip() != b"1":
                    continue
                x = por[reg[m0:m1].decode("latin-1").strip()[:6]]
                x[0] += 1
                cid = reg[d0:d1].decode("latin-1").strip()
                if cid not in sensivel:
                    sensivel[cid] = sensivel_a_atencao_primaria(cid)
                x[1] += sensivel[cid]
    PASTA_SIH.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(por, separators=(",", ":")))
    return dict(por)


def internacoes(paralelo: int = 6) -> dict[int, dict[str, list[int]]]:
    """ano → ibge → [internações, sensíveis à atenção primária], pela cidade onde o paciente mora."""
    seis = {ibge[:6]: ibge for ibge in json.loads(saude.NOMES.read_text(encoding="utf-8"))["mun"]}
    pedidos = [(uf, a, m) for a in ANOS_SIH for uf in sorted(c.SIGLAS.values()) for m in range(1, 13)]
    saida: dict[int, dict[str, list[int]]] = {a: defaultdict(lambda: [0, 0]) for a in ANOS_SIH}
    with ThreadPoolExecutor(paralelo) as ex:
        for i, ((uf, a, m), parte) in enumerate(zip(pedidos, ex.map(lambda p: _sih_mes(*p), pedidos)), 1):
            for mun, (n, s_) in parte.items():
                if ibge := seis.get(mun):
                    saida[a][ibge][0] += n
                    saida[a][ibge][1] += s_
            if i % 108 == 0:
                print(f"  SIH: {i} de {len(pedidos)} arquivos", flush=True)
    return {a: dict(v) for a, v in saida.items()}


def efeitos(municipal_por_ano: dict[str, dict[int, float]]) -> dict:
    """O que aconteceu onde chegou mais emenda: o gasto da prefeitura, o repasse normal do SUS e quatro indicadores."""
    indice: dict[int, list[float]] = defaultdict(list)
    for r in json.loads(IPCA.read_text(encoding="utf-8"))[1:]:
        if r["D3C"][:4].isdigit() and r["V"].replace(".", "").isdigit():
            indice[int(r["D3C"][:4])].append(float(r["V"]))
    ipca = {a: statistics.mean(v) for a, v in indice.items()}
    hoje = lambda v, a: v * ipca[ANO] / ipca[a]
    gasto = {a: json.loads((PASTA_GASTO / f"{a}.json").read_text(encoding="utf-8")) for a in range(2015, ANO + 1)}
    sus = repasses_sus(range(2016, ANO + 1))
    pop = lambda ibge, a: gasto[a][ibge]["pop"]

    def por_morador(ibge: str, anos, valor) -> float:
        return statistics.mean(hoje(valor(ibge, a), a) / pop(ibge, a) for a in anos)
    saude_ = lambda ibge, a: (gasto[a][ibge]["f"].get("10") or [0, 0])[1]
    emenda = lambda ibge, a: municipal_por_ano.get(ibge, {}).get(a, 0.0)
    acumulada = lambda ibge, anos: sum(hoje(emenda(ibge, a), a) for a in anos) / pop(ibge, ANO)
    sem_pontas = lambda linhas, k: (lambda o: [l for l in linhas if o[len(o) // 100] <= l[k] <= o[-len(o) // 100 - 1]])(sorted(l[k] for l in linhas))
    uf_porte = lambda l: (l["uf"], l["faixa"])
    porte = lambda l: l["faixa"]

    # 1. O gasto em saúde da prefeitura (2015–17 contra 2022–24).
    linhas = []
    for ibge, g in gasto[ANO].items():
        if len(ibge) != 7 or any(ibge not in gasto[a] or not gasto[a][ibge].get("pop") for a in range(2015, ANO + 1)):
            continue
        s0, s1 = por_morador(ibge, ANTES, saude_), por_morador(ibge, DEPOIS, saude_)
        if s0 <= 0 or s1 <= 0:
            continue
        linhas.append({"ibge": ibge, "uf": ibge[:2], "faixa": g["faixa"], "s0": s0, "s1": s1, "ds": s1 - s0,
                       "de": por_morador(ibge, DEPOIS, emenda) - por_morador(ibge, [a for a in ANTES if a >= 2016], emenda),
                       "acumulada": acumulada(ibge, range(2016, ANO + 1)),
                       "acumulada_antes_pandemia": acumulada(ibge, range(2016, 2020))})
    gasto_linhas = sem_pontas(linhas, "ds")   # os 1% de cada ponta são erro de lançamento na prestação de contas
    b_porte, ep_porte = dentro_do_grupo(gasto_linhas, porte, "de", "ds")
    b_uf, ep_uf = dentro_do_grupo(gasto_linhas, uf_porte, "de", "ds")
    soma = {
        "antes": list(ANTES), "depois": list(DEPOIS), "cidades": len(gasto_linhas),
        "saude_por_morador_antes": round(statistics.median(l["s0"] for l in gasto_linhas)),
        "saude_por_morador_depois": round(statistics.median(l["s1"] for l in gasto_linhas)),
        "mesmo_porte": {"coef": round(b_porte, 3), "ep": round(ep_porte, 3)},
        "mesmo_estado_e_porte": {"coef": round(b_uf, 3), "ep": round(ep_uf, 3)},
        # Médias, comparáveis entre os grupos (a mediana de uma coluna não conversa com a da outra).
        "quintos": [{"emenda_a_mais": round(statistics.mean(l["de"] for l in q)),
                     "saude_a_mais": round(statistics.mean(l["ds"] for l in q)), "cidades": len(q)}
                    for q in em_quintos(gasto_linhas, lambda l: l["de"], uf_porte)],
    }

    # 2. O repasse normal do SUS: o dinheiro federal da saúde que a prefeitura recebeu, menos a emenda.
    serie = []
    for a in range(2016, ANO + 1):
        total = sum(sus[a].values())
        via_emenda = sum(emenda(i, a) for i in sus[a])
        serie.append({"ano": a, "sus_bi": round(total / 1e9, 1), "emenda_bi": round(via_emenda / 1e9, 1),
                      "parte_emenda": round(via_emenda / total, 4), "cidades": len(sus[a])})
    rep = []
    for l in linhas:
        i = l["ibge"]
        if any(i not in sus[a] for a in (*REPASSE_ANTES, *DEPOIS)):
            continue
        t0, t1 = por_morador(i, REPASSE_ANTES, lambda x, a: sus[a][x]), por_morador(i, DEPOIS, lambda x, a: sus[a][x])
        e0, e1 = por_morador(i, REPASSE_ANTES, emenda), por_morador(i, DEPOIS, emenda)
        rep.append({**l, "de": e1 - e0, "dt": t1 - t0, "dr": (t1 - e1) - (t0 - e0)})
    rep = sem_pontas(rep, "dr")
    regular = {k: dentro_do_grupo(rep, g, "de", "dr") for k, g in (("mesmo_porte", porte), ("mesmo_estado_e_porte", uf_porte))}
    total_sus = {k: dentro_do_grupo(rep, g, "de", "dt") for k, g in (("mesmo_porte", porte), ("mesmo_estado_e_porte", uf_porte))}
    repasse = {
        "antes": list(REPASSE_ANTES), "depois": list(DEPOIS), "cidades": len(rep), "serie": serie,
        "regular": {k: {"coef": round(b, 3), "ep": round(ep, 3)} for k, (b, ep) in regular.items()},
        "total_sus": {k: {"coef": round(b, 3), "ep": round(ep, 3)} for k, (b, ep) in total_sus.items()},
        # Médias, não medianas: na página, normal + emenda = total tem de fechar.
        "quintos": [{"emenda_a_mais": round(statistics.mean(l["de"] for l in q)),
                     "regular_a_mais": round(statistics.mean(l["dr"] for l in q)),
                     "sus_a_mais": round(statistics.mean(l["dt"] for l in q)), "cidades": len(q)}
                    for q in em_quintos(rep, lambda l: l["de"], uf_porte)],
    }

    # 3. Indicadores: os grupos de cidades pela emenda acumulada, cada grupo somado (cidade pequena sozinha é ruído).
    mort = json.loads(MORTALIDADE.read_text(encoding="utf-8"))["anos"]
    nasc = sinasc()
    sih = internacoes()
    # Internações evitáveis por mil moradores: [moradores, sensíveis à atenção primária, todas as internações].
    evitaveis = {a: {i: [gasto[a][i]["pop"], v[1], v[0]] for i, v in sih[a].items() if i in gasto.get(a, {}) and gasto[a][i].get("pop")}
                 for a in sih if a in gasto}

    def soma_grupo(grupo, anos, de, num, den):
        n = d = 0
        for a in anos:
            m = de(a)
            for l in grupo:
                if x := m.get(l["ibge"]):
                    n += x[num]
                    d += x[den]
        return n / d if d else 0.0
    INDICADORES = {   # nome: (fonte por ano, numerador, denominador, multiplicador, melhor é…)
        "mortalidade_infantil": (lambda a: mort.get(str(a), {}).get("mun", {}), 1, 0, 1000, "menor"),
        "pre_natal_7_consultas": (lambda a: nasc.get(a, {}), 2, 1, 100, "maior"),
        "pre_natal_1o_trimestre": (lambda a: nasc.get(a, {}), 4, 3, 100, "maior"),
        "internacoes_evitaveis": (lambda a: evitaveis.get(a, {}), 1, 0, 1000, "menor"),
    }

    def mesmo_ponto_de_partida(nome, antes=ANTES, depois=DEPOIS, emenda_de="acumulada"):
        """Cidades do mesmo porte e com o indicador no mesmo nível em ANTES, divididas ao meio pela emenda:
        quanto melhorou a metade que recebeu menos e a que recebeu mais. E a mesma comparação em regressão."""
        fonte, num, den, mult, _ = INDICADORES[nome]
        cid = []
        for l in linhas:
            n0 = d0 = n1 = d1 = 0
            for a in antes:
                if x := fonte(a).get(l["ibge"]):
                    n0 += x[num]; d0 += x[den]
            for a in depois:
                if x := fonte(a).get(l["ibge"]):
                    n1 += x[num]; d1 += x[den]
            if d0 >= 30 and d1:
                cid.append({**l, "acumulada": l[emenda_de], "n0": n0, "d0": d0, "n1": n1, "d1": d1, "v0": mult * n0 / d0,
                            "dv": mult * (n1 / d1 - n0 / d0), "emenda_c": l[emenda_de] / 100})
        metades: list[list[dict]] = [[], []]
        for faixa in {l["faixa"] for l in cid}:
            for q in em_quintos([l for l in cid if l["faixa"] == faixa], lambda l: l["v0"], lambda l: 0, partes=10):
                q = sorted(q, key=lambda l: l["acumulada"])
                metades[0] += q[: len(q) // 2]
                metades[1] += q[len(q) // 2:]
        taxa = lambda g, n, d: mult * sum(l[n] for l in g) / sum(l[d] for l in g)
        b, ep = com_controle(cid, uf_porte, "emenda_c", "v0", "dv", "d0")
        b0, ep0 = dentro_do_grupo(cid, uf_porte, "emenda_c", "dv")
        return {
            "menos": {"emenda_por_morador": round(statistics.median(l["acumulada"] for l in metades[0])),
                      "antes": round(taxa(metades[0], "n0", "d0"), 2), "depois": round(taxa(metades[0], "n1", "d1"), 2)},
            "mais": {"emenda_por_morador": round(statistics.median(l["acumulada"] for l in metades[1])),
                     "antes": round(taxa(metades[1], "n0", "d0"), 2), "depois": round(taxa(metades[1], "n1", "d1"), 2)},
            "por_100_reais": {"sem_controle": {"coef": round(b0, 3), "ep": round(ep0, 3)},
                              "mesmo_ponto_de_partida": {"coef": round(b, 3), "ep": round(ep, 3)}},
            "cidades": len(cid),
        }

    def tabela(nome, grupos, antes, depois):
        fonte, num, den, mult, _ = INDICADORES[nome]
        saida = []
        for q in grupos:
            v0 = mult * soma_grupo(q, antes, fonte, num, den)
            v1 = mult * soma_grupo(q, depois, fonte, num, den)
            saida.append({"emenda_por_morador": round(statistics.median(l["acumulada"] for l in q)), "cidades": len(q),
                          "antes": round(v0, 2), "depois": round(v1, 2), "variacao": round(v1 / v0 - 1, 4) if v0 else None,
                          "diferenca": round(v1 - v0, 2)})
        return saida
    quintos = em_quintos(linhas, lambda l: l["acumulada"], porte)
    quintos_pre = em_quintos(linhas, lambda l: l["acumulada_antes_pandemia"], porte)
    indicadores = {}
    for nome, (_, _, _, _, melhor) in INDICADORES.items():
        por_regiao = []
        for digito, regiao in REGIOES.items():
            q = em_quintos([l for l in linhas if l["ibge"][0] == digito], lambda l: l["acumulada"], porte)
            t = tabela(nome, [q[0], q[4]], ANTES, DEPOIS)
            por_regiao.append({"regiao": regiao, "menos": t[0], "mais": t[1]})
        indicadores[nome] = {
            "melhor": melhor, "antes": list(ANTES), "depois": list(DEPOIS),
            "quintos": tabela(nome, quintos, ANTES, DEPOIS),
            "antes_da_pandemia": {"antes": list(ANTES_PANDEMIA_INICIO), "depois": list(ANTES_PANDEMIA_FIM),
                                  "emenda_de": [2016, 2019], "quintos": tabela(nome, quintos_pre, ANTES_PANDEMIA_INICIO, ANTES_PANDEMIA_FIM)},
            "por_regiao": por_regiao,
            "mesmo_ponto_de_partida": mesmo_ponto_de_partida(nome),
            "mesmo_ponto_de_partida_antes_da_pandemia": mesmo_ponto_de_partida(
                nome, ANTES_PANDEMIA_INICIO, ANTES_PANDEMIA_FIM, "acumulada_antes_pandemia"),
        }
    return {"soma_ou_substitui": soma, "repasse_regular": repasse, "indicadores": indicadores}


def main() -> None:
    argparse.ArgumentParser(prog="analise-emendas-saude", description=__doc__,
                            formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    mun = json.loads(MUNICIPIOS.read_text(encoding="utf-8"))
    faixas = mun["faixas"]
    cid = {str(x["ibge"]): x for x in mun["cidades"]}
    gasto = json.loads(GASTO.read_text(encoding="utf-8"))

    por_ano: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    por_tipo: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    quem: dict[str, float] = defaultdict(float)
    objetos: dict[str, float] = defaultdict(float)
    cidades_com_emenda: set[str] = set()
    municipal: dict[str, float] = defaultdict(float)           # ibge → emenda ao fundo municipal, no ANO
    municipal_custeio: dict[str, float] = defaultdict(float)
    municipal_por_ano: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    sem_cidade = 0.0
    for p in fns.propostas():
        g = objeto(p.objeto)
        por_ano[p.ano][g] += p.valor
        por_tipo[p.ano][p.tipo] += p.valor
        objetos[p.objeto] += p.valor
        # A entidade privada que a planilha de 2017 traz fica com o fundo municipal: foi ele que recebeu do FNS e repassou, e o
        # dinheiro está na receita e no gasto da prefeitura, com que a emenda é comparada (ver os limites em fns.py).
        estadual = p.natureza == fns.ESTADUAL
        quem["estadual" if estadual else "municipal"] += p.valor
        if not p.ibge:
            sem_cidade += p.valor
            continue
        cidades_com_emenda.add(p.ibge)
        if not estadual and p.ibge != DF:
            municipal_por_ano[p.ibge][p.ano] += p.valor
        if p.ano == ANO and not estadual and p.ibge != DF:
            municipal[p.ibge] += p.valor
            if g == "custeio":
                municipal_custeio[p.ibge] += p.valor
    if not por_ano:
        raise SystemExit("faltam as planilhas do FNS: rode `uv run fns` antes")

    anos = sorted(por_ano)
    total = sum(sum(v.values()) for v in por_ano.values())
    parte = lambda d, k: round(d[k] / sum(d.values()), 4)
    para_que = [{"ano": a, "total_bi": round(sum(por_ano[a].values()) / 1e9, 2),
                 **{g: parte(por_ano[a], g) for g in ("custeio", "equipamento", "obra", "outros")},
                 "comissao_bi": round(por_tipo[a].get("Comissão", 0) / 1e9, 2)} for a in anos]

    # Quanto pesa: a emenda ao fundo municipal frente ao que a prefeitura gastou em saúde no ano.
    linhas = []
    for ibge, v in municipal.items():
        g, x = gasto.get(ibge), cid.get(ibge)
        saude = ((g or {}).get("f", {}).get("10") or [0, 0])[1]
        if not x or not g or not g.get("pop") or saude <= 0:
            continue
        linhas.append({"ibge": int(ibge), "nome": x["nome"], "uf": x["uf"], "pop": g["pop"], "faixa": x.get("faixa"),
                       "capital": bool(x.get("capital")), "emenda": round(v), "saude": round(saude),
                       "fatia": round(v / saude, 4), "por_morador": round(v / g["pop"], 1),
                       "custeio": round(municipal_custeio[ibge] / v, 3)})
    fatias = [l["fatia"] for l in linhas]
    soma_e, soma_s = sum(l["emenda"] for l in linhas), sum(l["saude"] for l in linhas)

    por_porte = []
    for f, nome in enumerate(faixas):
        g = [l for l in linhas if l["faixa"] == f]
        if g:
            por_porte.append({"faixa": nome, "cidades": len(g), "mediana": round(statistics.median(l["fatia"] for l in g), 4),
                              "por_morador": round(statistics.median(l["por_morador"] for l in g)),
                              "dez_ou_mais": sum(l["fatia"] >= 0.10 for l in g)})
    por_uf_t: dict[str, list] = defaultdict(list)
    for l in linhas:
        por_uf_t[l["uf"]].append(l)
    por_uf = sorted(({"uf": uf, "cidades": len(g), "mediana": round(statistics.median(l["fatia"] for l in g), 4),
                      "por_morador": round(sum(l["emenda"] for l in g) / sum(l["pop"] for l in g)),
                      "no_conjunto": round(sum(l["emenda"] for l in g) / sum(l["saude"] for l in g), 4)}
                     for uf, g in por_uf_t.items()), key=lambda x: -x["mediana"])
    curta = lambda l: {k: l[k] for k in ("ibge", "nome", "uf", "pop", "emenda", "saude", "fatia", "por_morador", "custeio")}
    grandes = sorted((l for l in linhas if l["pop"] >= GRANDE), key=lambda l: -l["fatia"])

    primeiro, ultimo = para_que[0], para_que[-1]
    ef = efeitos(municipal_por_ano)
    soma = ef["soma_ou_substitui"]
    res = {
        "painel": {
            "primeiro_ano": anos[0], "ultimo_ano": anos[-1], "total_bi": round(total / 1e9, 1),
            "cidades": len(cidades_com_emenda), "sem_cidade_mi": round(sem_cidade / 1e6),
            "custeio_primeiro": primeiro["custeio"], "custeio_ultimo": ultimo["custeio"],
            "equipamento_primeiro": primeiro["equipamento"], "equipamento_ultimo": ultimo["equipamento"],
            "obra_primeiro": primeiro["obra"], "obra_ultimo": ultimo["obra"],
            "total_primeiro_bi": primeiro["total_bi"], "total_ultimo_bi": ultimo["total_bi"],
            "municipal": parte(quem, "municipal"), "estadual": parte(quem, "estadual"),
        },
        "para_que": para_que,
        "objetos": [{"objeto": o, "bi": round(v / 1e9, 2), "grupo": objeto(o)} for o, v in sorted(objetos.items(), key=lambda x: -x[1])[:12]],
        "peso": {
            "ano": ANO, "cidades": len(linhas), "mediana": round(statistics.median(fatias), 4),
            "no_conjunto": round(soma_e / soma_s, 4), "emenda_bi": round(soma_e / 1e9, 1), "saude_bi": round(soma_s / 1e9),
            "por_morador_mediana": round(statistics.median(l["por_morador"] for l in linhas)),
            "cortes": [{"corte": k, "cidades": sum(f >= k for f in fatias)} for k in CORTES],
            "por_porte": por_porte, "por_uf": por_uf,
            "corte_habitantes": GRANDE, "onde_mais_pesa": [curta(l) for l in grandes[:15]],
            "capitais": [curta(l) for l in sorted((l for l in linhas if l["capital"]), key=lambda l: -l["fatia"])],
        },
        **ef,
    }
    texto = json.dumps(res, ensure_ascii=False, indent=1)
    for destino in (SAIDA, COPIA):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    p_ = res["painel"]
    print(f"R$ {p_['total_bi']} bi de {anos[0]} a {anos[-1]}, {p_['cidades']} cidades; custeio {100 * p_['custeio_primeiro']:.0f}% → "
          f"{100 * p_['custeio_ultimo']:.0f}%; fundo municipal {100 * p_['municipal']:.0f}%", flush=True)
    print(f"{ANO}: {len(linhas)} cidades, mediana {100 * res['peso']['mediana']:.1f}% da saúde; "
          + ", ".join(f"{k['cidades']} com {int(k['corte'] * 100)}%+" for k in res["peso"]["cortes"]), flush=True)
    rr = ef["repasse_regular"]
    print(f"cada R$ 1 a mais de emenda: R$ {soma['mesmo_estado_e_porte']['coef']:.2f} a mais de gasto em saúde; repasse normal "
          f"do SUS {rr['regular']['mesmo_estado_e_porte']['coef']:+.2f}; parte do SUS federal via emenda: "
          + ", ".join(f"{x['ano']} {100 * x['parte_emenda']:.0f}%" for x in rr["serie"]), flush=True)
    for nome, ind in ef["indicadores"].items():
        mp = ind["mesmo_ponto_de_partida"]
        print(f"{nome}: mesmo ponto de partida, menos {mp['menos']['antes']}→{mp['menos']['depois']}, mais "
              f"{mp['mais']['antes']}→{mp['mais']['depois']}; por R$ 100/morador {mp['por_100_reais']}", flush=True)
        print(f"{nome}: " + ", ".join(f"{q['antes']}→{q['depois']}" for q in ind["quintos"])
              + "; antes da pandemia: " + ", ".join(f"{q['antes']}→{q['depois']}" for q in ind["antes_da_pandemia"]["quintos"]), flush=True)
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} e {COPIA.relative_to(c.RAIZ)}", flush=True)


if __name__ == "__main__":
    main()
