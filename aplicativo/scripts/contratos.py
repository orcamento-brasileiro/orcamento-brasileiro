"""A lista de contratos de cada prefeitura, para o aplicativo mostrar inteira:

    uv run --project ../pipeline python scripts/contratos.py <contratos-AAAA.parquet> <pasta>

O Parquet é o do explorador do site (pipeline/src/orcamento_pipeline/explorador_contratos.py). O portal publica textos com o nome de quem está doente,
acolhido ou recebe ajuda: esses viram um texto neutro (pipeline/src/orcamento_pipeline/textos_contratos.py). Dos outros saem CPF, identidade, cartão do SUS, nascimento, telefone, e-mail, conta
de banco e número de processo na Justiça. O nome de quem foi contratado como pessoa também não vai. O programa para se sobrar algum. Sai um arquivo por cidade,
<pasta>/contratos/<ibge>.json: {ano, tipos, l: [[o que foi comprado, de quem, valor, mês, tipo, endereço no portal, ressalva]]}, do maior para o menor.
Ressalva (somadas): 1, o valor é um teto estimado (credenciamento); 2, quem recebeu é uma pessoa; 4, o valor publicado não pode estar certo e fica
fora da soma, pela mesma regra da página da cidade (motivo_fora, em pipeline/src/orcamento_pipeline/contratos.py). Estes vêm no fim da lista.

A página da cidade também mostra os maiores contratos, com o texto como foi publicado. <pasta>/do-site.json tem os mesmos textos já limpos, na mesma ordem,
e dados.mjs os põe no lugar antes de montar a página.
"""

import json
import re
import sys
from collections import Counter
from itertools import groupby
from pathlib import Path

import duckdb

from orcamento_pipeline.contratos import CONFERIDOS, MUNICIPIOS, SAIDA as DO_SITE, motivo_fora
from orcamento_pipeline.contatos import sem_contato
from orcamento_pipeline.cpf import tem_cpf
from orcamento_pipeline.textos_contratos import DADOS, Limpador, nome_limpo, pessoas_da_tabela

SIGLAS = {"sus", "ubs", "upa", "psf", "esf", "cras", "creas", "caps", "samu", "emef", "emei", "cmei", "pnae", "fnde", "glp", "led", "ti", "epi", "epis", "me", "epp", "eireli", "s/a", "s.a", "s.a.", "sa", "cnpj", "gps", "tv", "uti", "apae", "mei"}
PEQUENAS = {"de", "da", "do", "das", "dos", "e", "em", "para", "a", "o", "as", "os", "com", "no", "na", "nos", "nas"}
ROMANO = re.compile(r"(ii|iii|iv|vi|vii|viii|ix)(-[a-z])?[,;:.)]?")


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


def do_site(limpos: dict[tuple[str, str], tuple[str, bool]], texto_do) -> dict[str, dict[str, list]]:
    """Os textos e nomes de site/public/data/indicadores/contratos.json, limpos. O site corta o texto: o inteiro, da lista, diz melhor se fala de alguém."""
    def texto(ente: str, oque: str | None, quem: str | None) -> str:
        return (limpos.get((ente, comeco(oque))) or texto_do(oque or "", quem or "", not quem))[0]
    return {ente: {"maiores": [[texto(ente, o, q), q and empresa(nome_limpo(q))] for o, _, q, *_ in k.get("maiores") or []],
                   "foraMaiores": [texto(ente, x[0], None) for x in k.get("foraMaiores") or []],
                   "empresas": [empresa(nome_limpo(x[0])) for x in k.get("empresas") or []]}
            for ente, k in json.loads(DO_SITE.read_text("utf-8"))["mun"].items()}


def comeco(s: str | None) -> str:
    return re.sub(r"\s+", " ", s or "").strip()[:180]


def main(parquet: str, pasta: str) -> None:
    ano = int(re.search(r"(\d{4})", Path(parquet).name).group(1))
    saida = Path(pasta) / "contratos"
    saida.mkdir(parents=True, exist_ok=True)
    linhas = duckdb.connect().execute(
        "SELECT ente, id, tipo, pessoa, fornecedor, objeto, valor, month(data), year(data), teto FROM read_parquet(?) "
        "WHERE esfera = 'Prefeitura' AND ente <> '' ORDER BY ente, valor DESC, id", [parquet]).fetchall()
    gasto = {str(x["ibge"]): x["total"][0] for x in json.loads(MUNICIPIOS.read_text("utf-8"))["cidades"] if x.get("total")}
    conferidos = json.loads(CONFERIDOS.read_text("utf-8"))
    con = duckdb.connect()
    con.execute(f"CREATE VIEW c AS SELECT * FROM read_parquet('{parquet}') WHERE esfera = 'Prefeitura' AND ente <> ''")
    limpador = Limpador(pessoas_da_tabela(con, "c", [x["nome"] for x in json.loads(MUNICIPIOS.read_text("utf-8"))["cidades"]]))
    neutros: Counter[str] = Counter()

    def texto_do(oque: str, quem: str, pessoa: bool) -> tuple[str, bool]:
        texto, neutro = limpador.texto(oque, quem, pessoa, tirar_nome=True)
        return (texto if neutro else sem_contato(objeto(texto))), neutro   # o corte pode deixar meio telefone no fim

    cidades, limpos = 0, {}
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
            texto, neutro = texto_do(oque or "", quem or "", pessoa == "PF")
            if neutro:
                neutros[texto] += 1
            if neutro or (ente, comeco(oque)) not in limpos:   # o mesmo texto em dois contratos: vale o cuidado maior
                limpos[ente, comeco(oque)] = texto, neutro
            l.append([texto, "" if pessoa == "PF" else empresa(nome_limpo(quem)), round(valor), f"{mes}/{quando}" if mes else "", tipos.index(tipo), f"{m[1]}/{m[3]}/{m[2]}" if m else "", (1 if teto else 0) + (2 if pessoa == "PF" else 0) + (4 if fora else 0)])
        l.sort(key=lambda x: (x[6] >= 4, -x[2]))
        dado = json.dumps({"ano": ano, "tipos": tipos, "l": l}, ensure_ascii=False, separators=(",", ":"))
        if any(tem_cpf(q) or DADOS["CPF"].search(q) or nome_limpo(q) != q for _, q, *_ in l):
            raise SystemExit(f"{ente}: sobrou o CPF ou o telefone de alguém no nome de uma empresa")
        (saida / f"{ente}.json").write_text(dado, "utf-8")
        cidades += 1
    (Path(pasta) / "do-site.json").write_text(json.dumps(do_site(limpos, texto_do), ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"{cidades} cidades, {len(linhas)} contratos de {ano}")
    print("textos trocados:", sum(neutros.values()), dict(neutros.most_common()))
    print("tirado de outros textos:", dict(limpador.tirados.most_common()))


if __name__ == "__main__":
    main(*sys.argv[1:3])
