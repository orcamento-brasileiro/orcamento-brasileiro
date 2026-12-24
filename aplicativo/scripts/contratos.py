"""A lista de contratos de cada prefeitura, para o aplicativo mostrar inteira:

    uv run --project ../pipeline python scripts/contratos.py <contratos-AAAA.parquet> <pasta>

O Parquet é o do explorador do site (pipeline/src/orcamento_pipeline/explorador_contratos.py). O CPF que ainda vier num texto sai aqui, e o
programa para se sobrar algum. Sai um arquivo por cidade,
<pasta>/contratos/<ibge>.json: {ano, tipos, l: [[o que foi comprado, de quem, valor, mês, tipo, endereço no portal, ressalva]]}, do maior para o menor.
Ressalva (somadas): 1, o valor é um teto estimado (credenciamento); 2, quem recebeu é uma pessoa; 4, o valor publicado não pode estar certo e fica
fora da soma, pela mesma regra da página da cidade (motivo_fora, em pipeline/src/orcamento_pipeline/contratos.py). Estes vêm no fim da lista.
"""

import html
import json
import re
import sys
import unicodedata
from itertools import groupby
from pathlib import Path

import duckdb

from orcamento_pipeline.contratos import CONFERIDOS, MUNICIPIOS, motivo_fora
from orcamento_pipeline.cpf import tem_cpf, texto_sem_cpf

SIGLAS = {"sus", "ubs", "upa", "psf", "esf", "cras", "creas", "caps", "samu", "emef", "emei", "cmei", "pnae", "fnde", "glp", "led", "ti", "epi", "epis", "me", "epp", "eireli", "s/a", "s.a", "s.a.", "sa", "cnpj", "gps", "tv", "uti", "apae", "mei"}
PEQUENAS = {"de", "da", "do", "das", "dos", "e", "em", "para", "a", "o", "as", "os", "com", "no", "na", "nos", "nas"}
ROMANO = re.compile(r"(ii|iii|iv|vi|vii|viii|ix)(-[a-z])?[,;:.)]?")


# No formato de CPF, ou perto da palavra, sai mesmo quando os dígitos finais não conferem: é o CPF de alguém digitado errado.
FORMATO = re.compile(r"(?<![\d.])\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)")
PERTO = re.compile(r"(?i)(\bcpf\b\D{0,30})\d{3}[.\s]?\d{3}[.\s]?\d{3}[-\s.]?\d{2}(?!\d)")


def limpo(s: str | None) -> str:
    """Letra que veio como código ("&#807;") volta a ser letra, o marcador sem desenho sai, e o CPF também."""
    s = re.sub(r"[\ue000-\uf8ff\x00-\x1f]+", " ", unicodedata.normalize("NFC", html.unescape(s or "")))
    return re.sub(r"\s+([),.;])", r"\1", PERTO.sub(r"\1", FORMATO.sub("", texto_sem_cpf(s))))


def gritado(s: str) -> bool:
    return s == s.upper() and re.search(r"[A-ZÀ-Ú]{4}", s) is not None


def objeto(bruto: str) -> str:
    """"CONTRATAÇÃO DE EMPRESA PARA COLETA DE LIXO" vira "Contratação de empresa para coleta de lixo"."""
    s = re.sub(r"\s+", " ", re.sub(r"\s*¿\s*", " – ", bruto or "")).strip()
    if gritado(s):
        s = " ".join(p.upper() if re.sub(r"[,;:.()]", "", p) in SIGLAS or ROMANO.fullmatch(p) else p for p in s.lower().split(" "))
    return s[:1].upper() + s[1:]


def empresa(s: str) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    if not gritado(s):
        return s
    return " ".join(p.upper() if p in SIGLAS else p if i and p in PEQUENAS else p[:1].upper() + p[1:] for i, p in enumerate(s.lower().split(" ")))


def main(parquet: str, pasta: str) -> None:
    ano = int(re.search(r"(\d{4})", Path(parquet).name).group(1))
    saida = Path(pasta) / "contratos"
    saida.mkdir(parents=True, exist_ok=True)
    linhas = duckdb.connect().execute(
        "SELECT ente, id, tipo, pessoa, fornecedor, objeto, valor, month(data), year(data), teto FROM read_parquet(?) "
        "WHERE esfera = 'Prefeitura' AND ente <> '' ORDER BY ente, valor DESC, id", [parquet]).fetchall()
    gasto = {str(x["ibge"]): x["total"][0] for x in json.loads(MUNICIPIOS.read_text("utf-8"))["cidades"] if x.get("total")}
    conferidos = json.loads(CONFERIDOS.read_text("utf-8"))
    cidades = 0
    for ente, grupo in groupby(linhas, key=lambda r: r[0]):
        tipos: list[str] = []
        l = []
        for _, codigo, tipo, pessoa, quem, oque, valor, mes, quando, teto in grupo:
            if tipo not in tipos:
                tipos.append(tipo)
            conferido = conferidos.get(codigo)
            valor = (conferido or [None])[0] or valor   # o de hoje: o órgão pode ter corrigido
            fora = motivo_fora(codigo, valor, gasto.get(ente), conferido) is not None
            m = re.fullmatch(r"(\d{14})-\d-0*(\d+)/(\d{4})", codigo or "")
            l.append([objeto(limpo(oque)), empresa(limpo(quem)), round(valor), f"{mes}/{quando}" if mes else "", tipos.index(tipo), f"{m[1]}/{m[3]}/{m[2]}" if m else "", (1 if teto else 0) + (2 if pessoa == "PF" else 0) + (4 if fora else 0)])
        l.sort(key=lambda x: (x[6] >= 4, -x[2]))
        texto = json.dumps({"ano": ano, "tipos": tipos, "l": l}, ensure_ascii=False, separators=(",", ":"))
        for o, q, *_ in l:
            if tem_cpf(o) or tem_cpf(q) or any(r.search(x) for r in (FORMATO, PERTO) for x in (o, q)):
                raise SystemExit(f"{ente}: sobrou um CPF em um contrato")
        (saida / f"{ente}.json").write_text(texto, "utf-8")
        cidades += 1
    print(f"{cidades} cidades, {len(linhas)} contratos de {ano}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
