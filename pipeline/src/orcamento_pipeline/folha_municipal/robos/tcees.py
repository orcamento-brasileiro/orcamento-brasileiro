"""Robô da folha dos políticos municipais do Espírito Santo nos dados abertos de Pessoal do TCE-ES.

O TCE-ES publica no portal de dados do governo do ES (`dados.es.gov.br`, conjunto "área temática Pessoal") a folha
que recebe de todos os órgãos dos 78 municípios. Dois tipos de arquivo interessam:

- **Vantagens e descontos** (um ZIP por semestre, CSV em latin-1 separado por `;`, sem aspas): uma linha por órgão
  (`NomeUnidadeGestora`), cargo, tipo de vínculo, mês e verba, com o valor **somado de todas as pessoas do cargo**.
  Não há nome, matrícula nem CPF. Chega a 11/2026 (em 14/12/2026).
- **Vínculo** (um CSV por trimestre): uma linha por pessoa e mês, com nome, município, órgão, cargo e tipo de vínculo
  (e o CPF mascarado, que o robô descarta na leitura e nunca grava). Chega a 09/2026.

Os dois arquivos não têm chave de pessoa em comum. A junção é por município + órgão + cargo + mês: o valor do cargo
vai para os nomes que o vínculo lista naquele cargo e mês. Para prefeito e vice o cargo tem uma pessoa só e o valor é o
dela. Para vereadores o total do cargo é dividido pelo número de nomes; quando a divisão fecha no centavo (Serra,
07/2026: 27 × R$ 17.681,99 = R$ 477.413,73) o subsídio é o mesmo para todos, e quando não fecha a linha diz que é a
média. Só entram os meses que têm as duas partes: os meses depois do último trimestre de vínculos (10 e 11/2026) ficam
de fora, porque não se sabe quem recebeu.

Valores: bruto = vantagens do mês comum, dividido pelos nomes; 13º, férias, rescisão e diárias ficam fora do bruto e
são citados em `situacao`. O líquido (vantagens + descontos) só sai quando há uma pessoa no cargo e o mês não tem essas
verbas à parte; no rateio entre vereadores os descontos são de cada um (consignado, pensão), então o líquido fica vazio.

Os arquivos são grandes (~210 MB cada vínculo, ~140 MB cada CSV de vantagens). O robô baixa cada um uma vez, guarda só
as linhas de cargos de mandato, sem CPF, em `data/folha-municipal/tcees/`, e baixa de novo quando o catálogo do
portal (CKAN `package_show`) mostra outra data de modificação.
"""

from __future__ import annotations

import csv
import io
import json
import re
import threading
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

from ..comum import PASTA_DADOS, Linha, SemConsulta, UA, mandato, sem_acento, so_letras
from ._mensal import num

EMPRESAS = ("tcees",)
EMPRESA = "tcees"
CONJUNTO = "https://dados.es.gov.br/dataset/area-tematica-pessoal"
CATALOGO = "https://dados.es.gov.br/api/3/action/package_show?id=area-tematica-pessoal"
PASTA = PASTA_DADOS / "tcees"
DO_ORGAO = {"prefeitura": {"prefeito", "vice-prefeito"}, "camara": {"vereador"}}

# Vínculos aceitos. Há vice-prefeitos lançados como comissionados (Muqui, Fundão); prefeito "Efetivo estatutário" no
# fundo de previdência é ex-prefeito aposentado (Cariacica) e fica de fora.
VINCULO_VANTAGENS = "Cargo político derivado de mandato eletivo"
VINCULO_NOMES = "Eletivo"
_PREVIDENCIA = re.compile(r"PREVIDENC")
# Verbas fora do mês comum: vão para a `situacao`, não para o bruto.
_FORA = re.compile(r"13|DECIMO|FERIAS|RESCIS|DIARIAS")

COLS_VANT = ["municipio", "ug", "ano", "mes", "cargo", "vinculo", "natureza", "operacao", "verba", "valor"]
COLS_VINC = ["nome", "municipio", "ug", "cargo", "inicio", "vinculo", "ano", "mes"]

_trava = threading.Lock()
_dados: dict | None = None   # {"vant": {...}, "nomes": {...}, "fontes": {...}} depois da 1ª carga


def _txt(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("\xa0", " ")).strip()


def politico(cargo: str, ug: str) -> str | None:
    """prefeito / vice-prefeito / vereador pelo nome do cargo; além de `comum.mandato`, "VICE-PREF." e, na Câmara,
    "PRESIDENTE" e "Presidente(a) da Câmara" (Guarapari, Muniz Freire, Pedro Canário, São Domingos do Norte)."""
    m = mandato(cargo)
    if m:
        return m
    c = so_letras(cargo)
    if re.match(r"VICE ?PREF\b", c):
        return "vice-prefeito"
    if "CAMARA" in so_letras(ug) and re.match(r"PRESIDENTE( A)?( DA CAMARA)?$", c):
        return "vereador"
    return None


def _vinculo_ok(v: str, eletivo: str) -> bool:
    return v == eletivo or v.startswith("Comissionado")


def _orgao_da_ug(ug: str) -> str:
    return "camara" if "CAMARA" in so_letras(ug) else "prefeitura"


# --- catálogo e arquivos ---------------------------------------------------------------------------------------------

def _abrir(url: str):
    """Resposta HTTP (segue o 302 para o S3 do governo do ES). Os testes trocam esta função."""
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=1800)


def recursos(pacote: dict) -> list[dict]:
    """Os arquivos de vantagens (semestre) e de vínculo (trimestre) do catálogo, com os meses que o nome promete."""
    out = []
    for r in pacote.get("resources", []):
        nome = _txt(r.get("name"))
        m = re.match(r"Vantagens e descontos (\d{4}) - ([12])º semestre$", nome)
        if m:
            ano, s = int(m[1]), int(m[2])
            meses = {(ano, x) for x in range(6 * s - 5, 6 * s + 1)}
            out.append({"tipo": "vantagens", "chave": f"vantagens-{ano}-{s}", "meses": meses, "url": r["url"],
                        "versao": r.get("last_modified") or r.get("metadata_modified") or ""})
        m = re.match(r"V[íi]nculo (\d{4}) - ([1-4])º trimestre$", nome)
        if m:
            ano, t = int(m[1]), int(m[2])
            meses = {(ano, x) for x in range(3 * t - 2, 3 * t + 1)}
            out.append({"tipo": "vinculo", "chave": f"vinculo-{ano}-{t}", "meses": meses, "url": r["url"],
                        "versao": r.get("last_modified") or r.get("metadata_modified") or ""})
    return out


def _linhas_vantagens(texto) -> "iter[list[str]]":
    """As linhas do CSV de vantagens, que não usa aspas: um cargo com quebra de linha parte a linha em duas, e um cargo
    com `;` ganha colunas a mais. Junta as partes até ter 10 campos e põe o excesso de volta no cargo."""
    cab = None
    buf = ""
    for bruta in texto:
        linha = bruta.rstrip("\r\n")
        if cab is None:
            cab = linha.split(";")
            yield cab
            continue
        if buf and len(linha.split(";")) == len(cab):
            buf = ""   # a parte anterior ficou sem par: descarta e segue com a linha inteira
        buf = f"{buf} {linha}" if buf else linha
        partes = buf.split(";")
        if len(partes) < len(cab):
            continue
        buf = ""
        if len(partes) > len(cab):
            partes = partes[:4] + [";".join(partes[4:len(partes) - 5])] + partes[-5:]
        if not (partes[2].strip().isdigit() and partes[3].strip().isdigit()):
            continue
        yield partes


def _filtrar_vantagens(bruto, meses: set) -> list[list[str]]:
    with zipfile.ZipFile(bruto) as z:
        nome = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        with z.open(nome) as f:
            linhas = _linhas_vantagens(io.TextIOWrapper(f, encoding="latin-1", newline=""))
            cab = next(linhas)
            i = {c: cab.index(c) for c in ("NomeEsferaAdministrativa", "NomeUnidadeGestora", "AnoReferencia",
                                           "MesReferencia", "NomeCargo", "Vinculo", "NaturezaVerba", "TipoOperacao",
                                           "NomeVantagemDesconto", "Valor")}
            out = []
            for p in linhas:
                ug, cargo = _txt(p[i["NomeUnidadeGestora"]]), _txt(p[i["NomeCargo"]])
                if not politico(cargo, ug):
                    continue
                ano, mes = int(p[i["AnoReferencia"]]), int(p[i["MesReferencia"]])
                if (ano, mes) not in meses:   # o catálogo tem arquivo com nome de um período e dados de outro
                    continue
                out.append([_txt(p[i["NomeEsferaAdministrativa"]]), ug, str(ano), str(mes), cargo,
                            _txt(p[i["Vinculo"]]), _txt(p[i["NaturezaVerba"]]), _txt(p[i["TipoOperacao"]]),
                            _txt(p[i["NomeVantagemDesconto"]]), p[i["Valor"]].strip()])
    return out


def _filtrar_vinculos(texto, meses: set) -> list[list[str]]:
    """Lê o CSV de vínculos em fluxo, por índice de coluna: o CPF nunca é lido nem gravado."""
    leitor = csv.reader(texto, delimiter=";")
    cab = next(leitor)
    i = {c: cab.index(c) for c in ("NomeServidor", "Município", "NomeUnidadeGestora", "NomeCargo", "DataInicio",
                                   "TipoVinculo", "AnoReferencia", "MesReferencia")}
    out = []
    for r in leitor:
        if len(r) != len(cab):
            continue
        ug, cargo = _txt(r[i["NomeUnidadeGestora"]]), _txt(r[i["NomeCargo"]])
        if not politico(cargo, ug):
            continue
        try:
            ano, mes = int(r[i["AnoReferencia"]]), int(r[i["MesReferencia"]])
        except ValueError:
            continue
        if (ano, mes) not in meses:
            continue
        out.append([_txt(r[i["NomeServidor"]]), _txt(r[i["Município"]]), ug, cargo, r[i["DataInicio"]][:10],
                    _txt(r[i["TipoVinculo"]]), str(ano), str(mes)])
    return out


def _cache(rec: dict) -> Path:
    """O recorte (só cargos de mandato, sem CPF) de um arquivo do catálogo; baixa se não houver ou se mudou."""
    PASTA.mkdir(parents=True, exist_ok=True)
    arq = PASTA / f"{rec['chave']}-politicos.csv"
    meta = PASTA / f"{rec['chave']}-politicos.json"
    if arq.exists() and meta.exists():
        m = json.loads(meta.read_text())
        if m.get("versao") == rec["versao"] and m.get("url") == rec["url"]:
            return arq
    if rec["tipo"] == "vantagens":
        tmp = PASTA / f"{rec['chave']}.zip.tmp"
        try:
            with _abrir(rec["url"]) as r, tmp.open("wb") as f:
                while bloco := r.read(1 << 20):
                    f.write(bloco)
            linhas, cols = _filtrar_vantagens(tmp, rec["meses"]), COLS_VANT
        finally:
            tmp.unlink(missing_ok=True)
    else:
        with _abrir(rec["url"]) as r:
            linhas = _filtrar_vinculos(io.TextIOWrapper(r, encoding="latin-1", newline=""), rec["meses"])
        cols = COLS_VINC
    tmp = arq.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(linhas)
    tmp.replace(arq)
    meta.write_text(json.dumps({"url": rec["url"], "versao": rec["versao"], "linhas": len(linhas)}))
    return arq


def _escolher(recs: list[dict], meses: int) -> list[dict]:
    """Os arquivos que cobrem os últimos `meses` meses em que há vantagens e vínculos."""
    vant = set().union(*(r["meses"] for r in recs if r["tipo"] == "vantagens"))
    vinc = set().union(*(r["meses"] for r in recs if r["tipo"] == "vinculo"))
    comuns = sorted(vant & vinc)
    if not comuns:
        raise SemConsulta("o catálogo do TCE-ES não tem vantagens e vínculos do mesmo período")
    # um trimestre a mais de folga: o último arquivo pode chegar só até o meio do período que o nome promete
    janela = set(comuns[-(meses + 3):])
    return [r for r in recs if r["meses"] & janela]


def carregar(meses: int) -> dict:
    """Lê (e baixa, na 1ª vez) os recortes. Uma carga por execução, compartilhada pelos órgãos."""
    global _dados
    with _trava:
        if _dados is not None and _dados["meses"] >= meses:
            return _dados
        with _abrir(CATALOGO) as r:
            pacote = json.load(r)["result"]
        vant: dict[tuple, list[dict]] = {}
        nomes: dict[tuple, set[str]] = {}
        fontes: dict[tuple[int, int], str] = {}
        for rec in _escolher(recursos(pacote), meses):
            arq = _cache(rec)
            with arq.open(newline="", encoding="utf-8") as f:
                for d in csv.DictReader(f):
                    k = (so_letras(d["municipio"]), d["ug"], d["cargo"], int(d["ano"]), int(d["mes"]))
                    if rec["tipo"] == "vantagens":
                        vant.setdefault(k, []).append(d)
                        fontes[(int(d["ano"]), int(d["mes"]))] = rec["url"]
                    else:
                        nomes.setdefault(k, set()).add((d["nome"], d["vinculo"]))
        _dados = {"meses": meses, "vant": vant, "nomes": nomes, "fontes": fontes}
        return _dados


# --- a conta ---------------------------------------------------------------------------------------------------------

def _brl(v: float) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def valores(verbas: list[dict], n: int) -> tuple[float | None, float | None, str]:
    """(bruto, líquido, observação) por pessoa a partir das verbas somadas do cargo e do número de nomes."""
    comum = fora = desc = 0.0
    fora_nomes: dict[str, float] = {}
    for v in verbas:
        valor = num(v["valor"]) or 0.0
        if v["operacao"] == "Desconto":
            desc += valor
        elif _FORA.search(sem_acento(v["verba"]).upper()):
            fora += valor
            fora_nomes[v["verba"]] = fora_nomes.get(v["verba"], 0.0) + valor
        else:
            comum += valor
    obs = []
    if n > 1:
        por = round(comum / n, 2)
        igual = abs(por * n - comum) < 0.005
        obs.append(f"total do cargo {_brl(comum)} ÷ {n} nomes" + ("" if igual else " (média)"))
    if fora_nomes:
        obs.append("fora do bruto" + (" (total do cargo)" if n > 1 else "") + ": "
                   + ", ".join(f"{k} {_brl(v)}" for k, v in sorted(fora_nomes.items())))
    bruto = round(comum / n, 2) if comum else None
    liquido = round(comum + desc, 2) if n == 1 and not fora_nomes and comum else None
    return bruto, liquido, "; ".join(obs)


def coletar(orgao: dict, meses: int, hoje: date | None = None) -> tuple[list[Linha], dict]:
    hoje = hoje or date.today()
    dados = carregar(max(meses, 1))
    quero = DO_ORGAO[orgao["orgao"]]
    muni = so_letras(orgao["municipio"])
    # (ano, mês) -> {(cargo, mandato, nomes): verbas}
    por_mes: dict[tuple[int, int], dict] = {}
    sem_nome: set[tuple[int, int]] = set()
    for k, verbas in dados["vant"].items():
        m_, ug, cargo, ano, mes = k
        if m_ != muni or _orgao_da_ug(ug) != orgao["orgao"] or _PREVIDENCIA.search(so_letras(ug)):
            continue
        m = politico(cargo, ug)
        if m not in quero:
            continue
        verbas = [v for v in verbas if _vinculo_ok(v["vinculo"], VINCULO_VANTAGENS)]
        if not verbas:
            continue
        nomes = tuple(sorted({n for n, vinc in dados["nomes"].get(k, ()) if _vinculo_ok(vinc, VINCULO_NOMES)}))
        if not nomes:
            sem_nome.add((ano, mes))
            continue
        # o mesmo cargo e as mesmas pessoas em mais de um órgão da prefeitura no mês: soma as verbas
        por_mes.setdefault((ano, mes), {}).setdefault((cargo, m, nomes), []).extend(verbas)

    if not por_mes:
        raise SemConsulta(f"os dados abertos do TCE-ES não trazem {'/'.join(sorted(quero))} com nome e valor "
                          f"para {orgao['municipio']}")
    competencias = sorted(por_mes, reverse=True)[:meses]
    out: list[Linha] = []
    cargos: set[str] = set()
    for ano, mes in competencias:
        for (cargo, m, nomes), verbas in sorted(por_mes[(ano, mes)].items(), key=lambda x: x[0]):
            bruto, liquido, obs = valores(verbas, len(nomes))
            if bruto is None:
                continue
            cargos.add(cargo)
            for nome in nomes:
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=EMPRESA, mandato=m, nome=nome,
                    cargo=cargo, competencia=f"{ano}-{mes:02d}", bruto=bruto, liquido=liquido,
                    situacao="; ".join(x for x in ("Eletivo", obs) if x),
                    fonte=dados["fontes"].get((ano, mes), CONJUNTO), coletado_em=hoje.isoformat()))
    ult = competencias[0]
    depois = sorted(x for x in sem_nome if x > ult)
    consulta = ("TCE-ES, dados abertos de Pessoal (dados.es.gov.br): vantagens por cargo ÷ nomes do arquivo de "
                "vínculos do mesmo mês")
    if depois:
        de, ate = (f"{m:02d}/{a}" for a, m in (depois[0], depois[-1]))
        consulta += f"; {de} tem valor e ainda não tem nomes" if de == ate else \
            f"; {de} a {ate} têm valor e ainda não têm nomes"
    return out, {"consulta": consulta, "ultimo_mes": f"{ult[0]}-{ult[1]:02d}",
                 "meses_publicados": len(competencias), "cargos": "; ".join(sorted(cargos))}
