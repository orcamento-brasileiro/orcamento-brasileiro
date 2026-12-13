"""Robô da folha da Prefeitura do Rio de Janeiro (RJ): o CSV mensal do contracheque da Prefeitura.

`contrachequedoc.rio.gov.br/repositorio/ArquivoTC{AAAA}{MM}.csv` publica a folha do mês inteira (latin-1, ";",
~20-50 MB), sem cargo e sem CPF. A lista dos 60 meses está em
`contrachequeapi.rio.gov.br/contrachequeapi/transparencia` (a página monta os links do repositório).

Colunas: NOME; MATRICULA; SIGLA_UA; TIPO_FOLHA; REMUNERAÇÃO BRUTA; DESCONTOS DE PREVIDÊNCIA; DESCONTOS DE IR;
OUTROS DESCONTOS; DESCONTOS EXCEDENTE DE TETO; REMUNERAÇÃO LÍQUIDA. bruto = REMUNERAÇÃO BRUTA e líquido =
REMUNERAÇÃO LÍQUIDA.

A SIGLA_UA "PCRJ" é o órgão do município, com muito mais gente do que os agentes políticos (497 linhas em 11/2026).
Por isso o robô cruza o NOME de cada linha PCRJ com os eleitos de 2024 do TSE (`comum.eleitos_2024`) e fica só com o
prefeito e o vice; os vereadores são a Câmara e não estão neste CSV. Compara-se por `comum.so_letras`
("EDUARDO CAVALIERE GONÇALVES PINTO" = "EDUARDO CAVALIERE GONCALVES PINTO"). Só a folha "NORMAL" (mensal): o 13º, a
rescisão e os suplementos ficam de fora, para não repetir a pessoa no mês.

O cargo do mandato vem do TSE. Em 03/2026 o prefeito eleito (Eduardo Paes) deixou a folha e o vice (Eduardo
Cavaliere), que já aparecia como VICE-PREFEITO, passou a receber o subsídio de prefeito. O projeto não tem uma
convenção para "prefeito em exercício"; nesta situação a linha dele fica com cargo "PREFEITO" e mandato
"prefeito" (nota na fonte), e nos meses em que o prefeito aparece o vice continua "VICE-PREFEITO"/"vice-prefeito".

Os arquivos baixados ficam em cache por mês em `tempfile.gettempdir()/orcamento-rio`, para não baixar de novo a cada
execução. Um mês sem arquivo é pulado; sem nenhum eleito nos meses lidos, `SemConsulta`.
"""

from __future__ import annotations

import csv
import io
import re
import tempfile
from datetime import date
from pathlib import Path

from ..comum import Http, Linha, SemConsulta, eleitos_2024, mandato, so_letras, sem_acento

EMPRESAS = ("rio",)
REPOSITORIO = "https://contrachequedoc.rio.gov.br/repositorio/ArquivoTC{ano}{mes:02d}.csv"
LISTA = "https://contrachequeapi.rio.gov.br/contrachequeapi/transparencia"
CACHE = Path(tempfile.gettempdir()) / "orcamento-rio"
UA_ELETOS = ("PREFEITO", "VICE-PREFEITO")
MAX_MESES_ATRAS = 60   # a lista pública guarda 60 meses; o arquivo direto é procurado até este limite

# Nomes das colunas como o CSV escreve (com acento), normalizados por sem_acento para achar o índice.
_COLUNAS = {"nome": "NOME", "sigla": "SIGLA_UA", "tipo": "TIPO_FOLHA", "bruto": "REMUNERACAO BRUTA",
            "liquido": "REMUNERACAO LIQUIDA"}


def _chave(s: str) -> str:
    return re.sub(r"[^A-Z0-9]+", " ", sem_acento(s or "")).strip()


def _num(s) -> float | None:
    s = str(s if s is not None else "").replace("R$", "").replace("\xa0", "").strip().replace(".", "").replace(",", ".")
    if not s:
        return None
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def _indices(cab: list[str]) -> dict[str, int]:
    chaves = {_chave(c): i for i, c in enumerate(cab)}
    try:
        return {k: chaves[_chave(v)] for k, v in _COLUNAS.items()}
    except KeyError as e:
        raise SemConsulta(f"o CSV mudou de colunas: {cab[:10]}") from e


def eleitos_do_mes(texto: str, cargos: dict[str, str]) -> list[dict]:
    """As linhas PCRJ da folha cujo nome é de um eleito (chave: so_letras do nome do TSE).

    `cargos` liga o nome normalizado do eleito ao cargo do TSE ("PREFEITO", "VICE-PREFEITO"). Lê só as colunas
    nome, órgão, tipo e valores; a matrícula (e qualquer CPF, que o arquivo não tem) não é lida."""
    leitor = csv.reader(io.StringIO(texto), delimiter=";")
    ix = _indices(next(leitor, []))
    n = max(ix.values())
    out, vistos = [], set()
    for r in leitor:
        if len(r) <= n or _chave(r[ix["sigla"]]) != "PCRJ":
            continue
        if _chave(r[ix["tipo"]]) != "NORMAL":
            continue
        nome = r[ix["nome"]].strip()
        cargo = cargos.get(so_letras(nome))
        chave = so_letras(nome)
        if cargo is None or chave in vistos:
            continue
        vistos.add(chave)
        out.append({"nome": nome, "cargo_tse": cargo, "bruto": _num(r[ix["bruto"]]),
                    "liquido": _num(r[ix["liquido"]])})
    return out


def _baixar(http: Http, ano: int, mes: int, url: str | None = None) -> bytes | None:
    """O CSV do mês: do cache, ou do repositório. None quando o mês ainda não foi publicado."""
    arq = CACHE / f"ArquivoTC{ano}{mes:02d}.csv"
    if arq.exists() and arq.stat().st_size > 0:
        return arq.read_bytes()
    alvo = url or REPOSITORIO.format(ano=ano, mes=mes)
    st, corpo = http.chamar(alvo, cabecalhos={"Accept": "text/csv,*/*"})
    if st == 404:
        return None
    if st != 200:
        raise ConnectionError(f"{alvo}: {st}")
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_suffix(".part")
    tmp.write_bytes(corpo)
    tmp.replace(arq)
    return corpo


def _lista(http: Http) -> dict[str, str]:
    """{"AAAA-MM": url} dos meses que a página de transparência lista (vazio se a página falhar)."""
    st, corpo = http.chamar(LISTA, cabecalhos={"Accept": "text/html"})
    if st != 200:
        return {}
    texto = corpo.decode("latin-1", "replace")
    return {f"{a}-{m}": u for u, a, m in re.findall(
        r"(https://contrachequedoc\.rio\.gov\.br/repositorio/ArquivoTC(\d{4})(\d{2})\.csv)", texto)}


def _linha(orgao: dict, comp: str, nome: str, cargo: str, m: str, bruto, liquido, fonte: str, hoje: str) -> Linha:
    return Linha(ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                 municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="rio", mandato=m, nome=nome,
                 cargo=cargo, competencia=comp, bruto=bruto, liquido=liquido, situacao="ATIVO", fonte=fonte,
                 coletado_em=hoje)


def coletar(orgao: dict, meses: int, http: Http | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o CSV do contracheque da Prefeitura do Rio não tem a folha da Câmara")
    http = http or Http(pausa=0.5, tempo=120)
    hoje = hoje or date.today()
    cargos = {so_letras(nome): cargo for cargo, nome in eleitos_2024(orgao["uf"], orgao["municipio"])
              if cargo in UA_ELETOS}
    if not cargos:
        raise SemConsulta("sem a lista de eleitos de 2024 do TSE para o Rio de Janeiro")

    out: list[Linha] = []
    lidos, ultimo, lista = 0, "", None
    ano, mes = hoje.year, hoje.month
    for _ in range(MAX_MESES_ATRAS + 3):
        if lidos >= meses:
            break
        comp = f"{ano}-{mes:02d}"
        corpo = _baixar(http, ano, mes)
        if corpo is None:
            if lista is None:
                lista = _lista(http)
            if comp in lista:
                corpo = _baixar(http, ano, mes, lista[comp])
        if corpo is not None:
            lidos += 1
            ultimo = max(ultimo, comp)
            achados = eleitos_do_mes(corpo.decode("latin-1", "replace"), cargos)
            tem_prefeito = any(x["cargo_tse"] == "PREFEITO" for x in achados)
            for x in achados:
                cargo = x["cargo_tse"]
                m = mandato(cargo)
                # Sem convenção de "prefeito em exercício": sem o prefeito no mês, o vice assume como prefeito.
                if cargo == "VICE-PREFEITO" and not tem_prefeito:
                    cargo, m = "PREFEITO", "prefeito"
                out.append(_linha(orgao, comp, x["nome"], cargo, m, x["bruto"], x["liquido"],
                                  REPOSITORIO.format(ano=ano, mes=mes), hoje.isoformat()))
        ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)

    if not lidos:
        raise SemConsulta("o repositório do contracheque do Rio não tem nenhum mês publicado")
    if not out:
        raise SemConsulta("o prefeito e o vice eleitos não aparecem na folha PCRJ dos últimos meses")
    return out, {"consulta": LISTA, "ultimo_mes": ultimo, "meses_publicados": lidos,
                 "cargos": "; ".join(sorted({x.cargo for x in out}))}
