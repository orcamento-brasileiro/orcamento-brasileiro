"""Dados do protótipo do índice de desenvolvimento: população por idade, óbitos por idade e causa, regiões.

    pipeline/.venv/bin/python docs/indice-desenvolvimento/prototipo/dados.py

Monta estes arquivos em docs/indice-desenvolvimento/prototipo/saida/ (fora do git, refeitos a cada rodada):
- municipios.csv: ibge, nome, uf, região geográfica imediata (IBGE, API de localidades);
- populacao_idade.csv: ibge, ano, faixa, pessoas (2015 a 2024);
- obitos.csv: ibge, ano, faixa, grupo, óbitos (SIM, pela residência, 2010 a 2024);
- censos_idade.csv: ibge, censo (2010 ou 2022), faixa, pessoas, como o IBGE publicou;
- obitos_entre_censos.csv: ibge, faixa, óbitos de 1/8/2010 a 31/7/2022 (para cobertura.py).

Faixas de idade (18): 0 = menos de 1 ano, 1 = 1 a 4, 2 = 5 a 9, ..., 16 = 75 a 79, 17 = 80 ou mais.

População por idade em cada ano (o IBGE só dá por idade no Censo):
- a parte de cada faixa na população da cidade vem dos Censos 2010 (tabela 1378) e 2022 (tabela 9514),
  interpolada em linha reta entre os dois e mantida igual à de 2022 depois;
- o total da cidade: Censo 2010 e 2022 com crescimento geométrico entre eles (as estimativas do IBGE de
  2015 a 2021 foram feitas a partir do Censo 2010 e ficaram acima do que o Censo 2022 achou em muitos
  lugares); 2024 em diante pelas estimativas do IBGE (tabela 6579), e 2023 pela média geométrica de 2022 e 2024,
  como em pipeline/src/orcamento_pipeline/populacao.py;
- as cidades criadas depois de 2010 usam a estrutura de 2022 em todos os anos.
É uma versão mais simples do método do IFDM (anexo metodológico 2025, Box 2), que usa as projeções por estado.

Grupos de causa do óbito (CID-10 da causa básica):
- dcnt: doenças crônicas não transmissíveis, como no indicador 3.4.1 dos ODS: I00–I99, C00–C97, J30–J98, E10–E14;
- homicidio: agressões X85–Y09 e intervenções legais Y35–Y36 (como em seguranca.py);
- transito: acidentes de transporte terrestre V01–V89;
- suicidio: lesões autoprovocadas X60–X84 e suas sequelas Y87.0 (como nos boletins do Ministério da Saúde);
- indeterminada: eventos de intenção indeterminada Y10–Y34 (morte violenta sem saber se foi agressão, suicídio
  ou acidente; em São Paulo são quase metade das mortes violentas e escondem homicídios e suicídios);
- acidente: os outros acidentes, V90–V99 e W00–X59 (quedas, afogamentos etc.), para repartir as indeterminadas;
- maldefinida: causas mal definidas R00–R99 (não entra no índice; mede a qualidade do registro);
- fora: todos os óbitos de moradores que aconteceram em outro município (CODMUNOCOR diferente de CODMUNRES),
  usado para achar cidades sem hospital cujas mortes podem ter sido anotadas na cidade do hospital;
- obitos_hospital.csv: ibge, ano, óbitos em hospital pela cidade onde ocorreram e, deles, os de moradores de
  outras cidades (o outro lado da troca: a cidade do hospital que pode ter recebido mortes das vizinhas).
"""
import csv
import io
import json
import math
import urllib.request
import zipfile
from collections import defaultdict
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]   # a raiz do repositório
# O cache dos dados brutos; numa worktree, que não tem o data/raw, aponte ORCAMENTO_DADOS para o do checkout principal.
RAIZ_DADOS = Path(os.environ.get("ORCAMENTO_DADOS") or RAIZ / "data" / "raw")
AQUI = Path(__file__).parent
SAIDA = AQUI / "saida"
ANOS = range(2015, 2025)            # anos do índice
ANOS_OBITOS = range(2010, 2025)     # 2010–2014 só para a cobertura do registro (cobertura.py)
ENTRE_CENSOS = ("20100801", "20220731")   # datas de referência dos Censos 2010 e 2022
UA = {"User-Agent": "orcamento-brasileiro/prototipo"}

# Censo, classificação 287 (idade): categorias que somam cada faixa
MENOS_1, ZERO_A_4 = 6557, 93070
QUINQUENIOS = [93084, 93085, None, 93087, 93088, 93089, 93090, 93091, 93092, 93093, 93094, 93095, 93096, 93097, 93098]
QUINZE_A_19 = {2010: [107453, 111286], 2022: [93086]}
OITENTA_MAIS = {2010: [93099, 93100, 6653], 2022: [49108, 49109, 60040, 60041, 6653]}
TABELA = {2010: 1378, 2022: 9514}


def baixar_json(url: str, cache: Path):
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as r:
            cache.write_bytes(r.read())
    return json.loads(cache.read_text())


def municipios() -> dict[str, dict]:
    dados = baixar_json("https://servicodados.ibge.gov.br/api/v1/localidades/municipios",
                        RAIZ_DADOS / "ibge" / "localidades-municipios.json")
    return {str(m["id"]): {"nome": m["nome"], "uf": m["regiao-imediata"]["regiao-intermediaria"]["UF"]["sigla"],
                           "imediata": str(m["regiao-imediata"]["id"])} for m in dados}


def censo(ano: int, ufs: list[str]) -> dict[str, dict[int, float]]:
    """ibge -> {categoria: pessoas}, pedindo estado por estado (a API recusa respostas grandes demais)."""
    cats = [MENOS_1, ZERO_A_4] + [c for c in QUINQUENIOS if c] + QUINZE_A_19[ano] + OITENTA_MAIS[ano]
    saida: dict[str, dict[int, float]] = defaultdict(dict)
    for uf in ufs:
        url = (f"https://servicodados.ibge.gov.br/api/v3/agregados/{TABELA[ano]}/periodos/{ano}/variaveis/93"
               f"?localidades=N6[N3[{uf}]]&classificacao=287[{','.join(map(str, cats))}]")
        for var in baixar_json(url, RAIZ_DADOS / "ibge" / f"censo-{ano}-idade-{uf}.json"):
            for res in var["resultados"]:
                cat = int(next(iter(res["classificacoes"][0]["categoria"])))
                for s in res["series"]:
                    v = s["serie"][str(ano)]
                    saida[s["localidade"]["id"]][cat] = float(v) if v not in ("-", "...", "X", None) else 0.0
    return saida


def faixas(cats: dict[int, float], ano: int) -> list[float]:
    f = [cats.get(MENOS_1, 0), cats.get(ZERO_A_4, 0) - cats.get(MENOS_1, 0)]
    for c in QUINQUENIOS:
        f.append(sum(cats.get(x, 0) for x in QUINZE_A_19[ano]) if c is None else cats.get(c, 0))
    f.append(sum(cats.get(x, 0) for x in OITENTA_MAIS[ano]))
    return f


def estimativas() -> dict[str, dict[int, float]]:
    """Estimativas do IBGE (tabela 6579), já baixadas por populacao.py."""
    linhas = json.loads((RAIZ_DADOS / "ibge" / "estimativas-populacao-6579.json").read_text())[1:]
    est: dict[str, dict[int, float]] = defaultdict(dict)
    for l in linhas:
        if l.get("V") not in (None, "-", "...", "X"):
            est[l["D1C"]][int(l["D3C"])] = float(l["V"])
    return est


def populacao(mun: dict[str, dict]) -> tuple[dict[tuple[str, int], list[float]], dict[tuple[str, int], list[float]]]:
    """(população por ano e faixa, população dos Censos 2010 e 2022 por faixa, como o IBGE publicou)."""
    ufs = sorted({m["uf"] for m in mun.values()})
    ids_uf = {m["uf"]: i[:2] for i, m in mun.items()}
    c10, c22 = censo(2010, [ids_uf[u] for u in ufs]), censo(2022, [ids_uf[u] for u in ufs])
    est = estimativas()
    pop: dict[tuple[str, int], list[float]] = {}
    censos: dict[tuple[str, int], list[float]] = {}
    for ibge in mun:
        if ibge in c10:
            censos[(ibge, 2010)] = faixas(c10[ibge], 2010)
        if ibge in c22:
            censos[(ibge, 2022)] = faixas(c22[ibge], 2022)
        f22 = faixas(c22.get(ibge, {}), 2022)
        t22 = sum(f22)
        if not t22:
            continue
        f10 = faixas(c10[ibge], 2010) if ibge in c10 and sum(faixas(c10[ibge], 2010)) else f22
        t10 = sum(f10)
        p22 = [x / t22 for x in f22]
        p10 = [x / t10 for x in f10]
        t24 = est.get(ibge, {}).get(2024)
        for ano in ANOS:
            if ano <= 2022:
                k = (ano - 2010) / 12
                total = t10 * (t22 / t10) ** k
                partes = [a + (b - a) * k for a, b in zip(p10, p22)]
            else:
                total = (t24 if ano >= 2024 else math.sqrt(t22 * t24)) if t24 else t22
                if ano > 2024 and est.get(ibge, {}).get(ano):
                    total = est[ibge][ano]
                partes = p22
            pop[(ibge, ano)] = [total * p for p in partes]
    return pop, censos


def faixa_idade(idade: str) -> int | None:
    """IDADE do SIM: 1º dígito é a unidade (0 minutos, 1 horas, 2 dias, 3 meses, 4 anos, 5 = 100 anos ou mais)."""
    idade = idade.strip()
    if len(idade) != 3 or not idade.isdigit():
        return None
    u, n = idade[0], int(idade[1:])
    if u in "0123":
        return 0
    if u == "5":
        return 17
    if u != "4":
        return None
    if n == 0:
        return 0
    if n < 5:
        return 1
    return min(17, 2 + (n - 5) // 5)


def grupo(cid: str) -> str | None:
    cid = cid.strip().upper()
    if len(cid) < 3 or not cid[1:3].isdigit():
        return None
    l, n = cid[0], int(cid[1:3])
    if (l == "I") or (l == "C" and n <= 97) or (l == "J" and 30 <= n <= 98) or (l == "E" and 10 <= n <= 14):
        return "dcnt"
    if (l == "X" and n >= 85) or (l == "Y" and (n <= 9 or n in (35, 36))):
        return "homicidio"
    if l == "V" and 1 <= n <= 89:
        return "transito"
    if (l == "X" and 60 <= n <= 84) or cid[:4] == "Y870":
        return "suicidio"
    if l == "Y" and 10 <= n <= 34:
        return "indeterminada"
    if (l == "V" and n >= 90) or l == "W" or (l == "X" and n <= 59):
        return "acidente"
    if l == "R":
        return "maldefinida"
    return None


def obitos(mun: dict[str, dict]) -> tuple[dict[tuple[str, int, int, str], int], dict[tuple[str, int], int],
                                          dict[tuple[str, int], list[int]]]:
    """(óbitos por cidade, ano, faixa e grupo; óbitos por cidade e faixa entre as datas dos dois Censos;
    óbitos em hospital pela cidade onde ocorreram, por ano: [todos, de quem morava em outra cidade])."""
    seis = {i[:6]: i for i in mun}
    cont: dict[tuple[str, int, int, str], int] = defaultdict(int)
    entre: dict[tuple[str, int], int] = defaultdict(int)
    hospital: dict[tuple[str, int], list[int]] = defaultdict(lambda: [0, 0])
    for ano in ANOS_OBITOS:
        arq = RAIZ_DADOS / "datasus" / f"Mortalidade_Geral_{ano}_csv.zip"
        sem_idade = sem_mun = n = 0
        with zipfile.ZipFile(arq) as z, z.open(z.namelist()[0]) as bruto:
            leitor = csv.reader(io.TextIOWrapper(bruto, encoding="latin-1", newline=""), delimiter=";")
            cab = [x.strip().upper() for x in next(leitor)]
            iT, iI, iM, iC, iD, iO, iL = (cab.index(k) for k in ("TIPOBITO", "IDADE", "CODMUNRES", "CAUSABAS",
                                                                   "DTOBITO", "CODMUNOCOR", "LOCOCOR"))
            for l in leitor:
                if l[iT].strip() != "2":   # 2 = óbito não fetal
                    continue
                ocor = seis.get(l[iO].strip()[:6])
                if ocor and l[iL].strip() == "1":   # 1 = hospital
                    h = hospital[(ocor, ano)]
                    h[0] += 1
                    if l[iM].strip()[:6] != l[iO].strip()[:6]:
                        h[1] += 1
                ibge = seis.get(l[iM].strip()[:6])
                if not ibge:
                    sem_mun += 1
                    continue
                f = faixa_idade(l[iI])
                if f is None:
                    sem_idade += 1
                    f = -1   # idade ignorada: redistribuída depois, na proporção das conhecidas
                n += 1
                dt = l[iD].strip().zfill(8)
                if ENTRE_CENSOS[0] <= dt[4:] + dt[2:4] + dt[:2] <= ENTRE_CENSOS[1]:
                    entre[(ibge, f)] += 1
                cont[(ibge, ano, f, "todos")] += 1
                if l[iO].strip()[:6] != l[iM].strip()[:6]:
                    cont[(ibge, ano, f, "fora")] += 1   # morreu em outra cidade (hospital da cidade vizinha etc.)
                g = grupo(l[iC])
                if g:
                    cont[(ibge, ano, f, g)] += 1
        print(f"{ano}: {n:,} óbitos; {sem_idade:,} sem idade; {sem_mun:,} sem município de residência", flush=True)
    return cont, entre, hospital


def main() -> None:
    SAIDA.mkdir(exist_ok=True)
    mun = municipios()
    with (SAIDA / "municipios.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "nome", "uf", "imediata"])
        for i, m in sorted(mun.items()):
            w.writerow([i, m["nome"], m["uf"], m["imediata"]])
    pop, censos = populacao(mun)
    with (SAIDA / "censos_idade.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "censo", "faixa", "pessoas"])
        for (i, a), fx in sorted(censos.items()):
            for k, p in enumerate(fx):
                w.writerow([i, a, k, round(p)])
    with (SAIDA / "populacao_idade.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "ano", "faixa", "pessoas"])
        for (i, a), fx in sorted(pop.items()):
            for k, p in enumerate(fx):
                w.writerow([i, a, k, round(p, 2)])
    print(f"população: {len({i for i, _ in pop}):,} cidades; Brasil 2022 = {sum(sum(v) for (i, a), v in pop.items() if a == 2022):,.0f}")
    ob, entre, hospital = obitos(mun)
    with (SAIDA / "obitos_hospital.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "ano", "obitos_hospital", "de_outras_cidades"])
        for (i, a), (t, fora) in sorted(hospital.items()):
            w.writerow([i, a, t, fora])
    with (SAIDA / "obitos_entre_censos.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "faixa", "obitos"])
        for (i, k), n in sorted(entre.items()):
            w.writerow([i, k, n])
    with (SAIDA / "obitos.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "ano", "faixa", "grupo", "obitos"])
        for (i, a, k, g), n in sorted(ob.items()):
            w.writerow([i, a, k, g, n])


if __name__ == "__main__":
    main()
