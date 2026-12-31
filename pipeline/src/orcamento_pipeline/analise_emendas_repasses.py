"""Análise: as emendas chegam às cidades pobres? E o dinheiro que o governo escolhe mandar?

    uv run analise-emendas-repasses             # refaz as contas com os dados guardados no repositório (segundos, sem rede)
    uv run analise-emendas-repasses --baixar    # antes, baixa tudo das fontes e refaz os dados guardados (uns 2 minutos)

Dados guardados, em analises/emendas-repasses/:

- repasses.parquet: quanto cada cidade recebeu, por tipo de dinheiro e ano. Só somas: nenhum nome, CPF ou CNPJ;
- cidades.parquet: moradores, renda e outras medidas de pobreza de cada cidade, e o FPM que ela recebeu em 2025;
- carga.json: a data dos dados e o que ficou de fora (governos estaduais, entidades).

As fontes do --baixar: painel de transferências do TCU (o mesmo leitor de painel_tcu_emendas.py, um pedido por vez, com
pausa), Transferegov, IBGE, MDS, Ipeadata, e os arquivos do projeto com o índice das cidades, o imposto de renda e os
repasses do Portal da Transparência. Só o painel muda com o tempo; o método está em analises/emendas-repasses/README.md.

Os três dinheiros. O painel diz se o repasse é de emenda e de que ação do orçamento ele veio. A separação do resto entre
"o governo escolhe" e "segue regra" é nossa, ação por ação, pela norma que diz como o dinheiro é dividido (ACOES).

Saída: data/analises/emendas-repasses/resultados.json, com cópia em analises/emendas-repasses/resultados.json.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import time
import urllib.parse
import zipfile
from collections import defaultdict
from pathlib import Path

import duckdb
import numpy as np

from . import cidades as c

NOME = "emendas-repasses"
PASTA = c.RAIZ / "analises" / NOME
REPASSES, CIDADES, CARGA = PASTA / "repasses.parquet", PASTA / "cidades.parquet", PASTA / "carga.json"
SAIDA = c.RAIZ / "data" / "analises" / NOME / "resultados.json"
COPIA = PASTA / "resultados.json"
RAW = c.RAIZ / "data" / "raw" / "analise-emendas-repasses"
REFERENCIA = c.RAIZ / "pipeline" / "referencia"
ANOS = (2022, 2023, 2024, 2025, 2026)
PERIODO = {"de": "2022-01", "ate": "2026-11"}
ANOS_NA_CONTA = 4 + 11 / 12                      # janeiro de 2022 a novembro de 2026
SEM_PREFEITURA = {"5300108", "2605459"}          # Brasília e Fernando de Noronha não têm prefeitura comum

# --- os três dinheiros -----------------------------------------------------------------------------------------------

CONVENIO, OBRA, REFORCO, REGRA, MAC, DESASTRE, MISTO = "convenio obra reforco regra mac desastre misto".split()
COM_PARLAMENTAR = "convenio_com_parlamentar"
ESCOLHA = (CONVENIO, OBRA)
# código da ação do orçamento → (grupo, por quê). As leis citadas foram lidas no texto da Câmara e as portarias, no do
# Ministério da Saúde, em 31/12/2026. Onde não há norma citada, vale a descrição do programa: são 3% do que segue regra.
_PC6 = "Portaria de Consolidação GM/MS 6/2017"
ACOES = {
    "8585": (MAC, f"Teto de média e alta complexidade: {_PC6}, arts. 174, 175 e 245. Histórico de atendimentos e aumentos por portaria"),
    "219A": (REGRA, "Piso de Atenção Primária: Portarias GM/MS 2.979/2019 e 3.493/2024, por equipe e por morador"),
    "21CE": (REGRA, "Atenção primária: valores por equipe"),
    "00UC": (REGRA, "Agentes comunitários de saúde: EC 120/2022, dois salários mínimos por agente"),
    "00UB": (REGRA, "Agentes de combate às endemias: EC 120/2022, dois salários mínimos por agente"),
    "00UW": (REGRA, "Piso da enfermagem: EC 127/2022, para completar o piso de cada profissional"),
    "20AL": (REGRA, f"Vigilância em saúde: {_PC6}, piso fixo"),
    "20AB": (REGRA, f"Vigilância sanitária: {_PC6}, piso fixo"),
    "20AE": (REGRA, f"Remédios da atenção básica: {_PC6}, valor por habitante conforme o IDHM"),
    "20AH": (REGRA, f"Qualifar-SUS, gestão das farmácias: {_PC6}"),
    "20QH": (REGRA, "Alimentação e nutrição: valor por faixa de população"),
    "217U": (REGRA, f"Academia da Saúde: {_PC6}, arts. 134-A a 134-H"),
    "21GM": (REGRA, "SUS Digital: valor por índice e população"),
    "219E": (REGRA, "Assistência social, proteção básica: valor por centro de atendimento"),
    "219F": (REGRA, "Assistência social, proteção especial: valor por serviço"),
    "217M": (REGRA, "Primeira infância na assistência social: valor por pessoa atendida"),
    "00US": (REGRA, "Gestão do Bolsa Família: pelo Índice de Gestão Descentralizada"),
    "21DR": (REGRA, "Gestão do Bolsa Família: pelo Índice de Gestão Descentralizada"),
    "00U7": (REGRA, "Gestão do Bolsa Família: pelo Índice de Gestão Descentralizada"),
    "6414": (REGRA, "Cadastro Único: valor por família"),
    "219G": (REGRA, "Gestão da assistência social, no fundo a fundo: Lei 8.742/1993, art. 12-A, pelo índice de gestão"),
    "00SB": (REGRA, "Complementação da União ao Fundeb: Lei 14.113/2020, arts. 5º, 12 e 13, pelo valor por aluno"),
    "00PI": (REGRA, "Merenda: Lei 11.947/2009, art. 5º, por aluno"),
    "0515": (REGRA, "Dinheiro Direto na Escola: Lei 11.947/2009, por aluno"),
    "0969": (REGRA, "Transporte escolar: Lei 10.880/2004, art. 2º, por aluno da área rural"),
    "00OW": (REGRA, "Educação infantil: Lei 12.722/2012, por criança matriculada"),
    "00VI": (REGRA, "Escola em Tempo Integral: Lei 14.640/2023, por matrícula nova"),
    "00UV": (REGRA, "Lei Aldir Blanc: Lei 14.399/2022, art. 8º, 20% pelo FPM e 80% pela população"),
    "00UR": (REGRA, "Lei Paulo Gustavo: LC 195/2022, 20% pelo FPM e 80% pela população"),
    "00UQ": (REGRA, "Transporte de idosos: EC 123/2022, pela população com mais de 65 anos"),
    "20JT": (REGRA, "Sine, no fundo a fundo do trabalho"),
    "2E89": (REFORCO, "Reforço temporário da atenção primária, por portaria do ministério"),
    "2E90": (REFORCO, "Reforço temporário da atenção especializada, por portaria do ministério"),
    "22BO": (DESASTRE, "Defesa civil: Lei 12.340/2010, art. 1º-A"),
    "8348": (DESASTRE, "Prevenção emergencial de desastres: Lei 12.340/2010, art. 1º-A"),
    "00XW": (DESASTRE, "Saúde nos municípios atingidos por calamidade"),
}
OBRAS_FUNDO = {"8581", "8535", "8933", "21CB"}   # fundo a fundo de obra, veículo e equipamento de saúde
OBRAS_LEGAL = {"20RP", "00SU", "0E53", "8865"}   # MEC (creche, escola, ônibus) e encostas
NAO_SAO_OBRA = {"-1", "2113", "214J"}            # em "Transf. outras"


def codigo(acao: str | None) -> str:
    return (acao or "").split(" - ")[0].strip()


def grupo(acao: str | None, forma: str) -> str:
    """Em que dinheiro entra um repasse que não é emenda, pela ação do orçamento e pela forma da transferência."""
    cod = codigo(acao)
    g = ACOES.get(cod, (None,))[0]
    if g in (DESASTRE, REFORCO):
        return g
    if forma == "Transf. Voluntária":            # LRF (LC 101/2000), art. 25
        return CONVENIO
    if forma == "PAC":                           # Lei 11.578/2007, art. 3º: a União aprova o termo de compromisso
        return OBRA
    if (forma == "Fundo a Fundo" and cod in OBRAS_FUNDO) or (forma == "Transf. Legal" and cod in OBRAS_LEGAL):
        return OBRA
    if forma == "Fundeb":
        return REGRA
    if g:
        return g
    if forma == "Transf. outras" and cod not in NAO_SAO_OBRA:
        return OBRA
    return MISTO


# --- baixar e reduzir ------------------------------------------------------------------------------------------------

QUEM = {"Municipal": "prefeitura", "OSC": "entidade", "Consórcio": "entidade"}
_SIDRA = "https://servicodados.ibge.gov.br/api/v3/agregados"
URLS = {
    "populacao.json": f"{_SIDRA}/4709/periodos/2022/variaveis/93?localidades=N6[all]",
    "renda.json": f"{_SIDRA}/10295/periodos/2022/variaveis/13431|13534?localidades=N6[all]&classificacao=2[6794]|86[95251]|58[95253]",
    "faixas.json": f"{_SIDRA}/10296/periodos/2022/variaveis/13604?localidades=N6[all]&classificacao=2[6794]|86[95251]|386[9680,9681,9682]",
    "cadunico.csv": "https://aplicacoes.mds.gov.br/sagi/servicos/misocial?q=*:*&fq=anomes_s:202412&fq=tipo_s:mes_mu&wt=csv"
                    "&rows=100000&sort=codigo_ibge asc&fl=codigo_ibge,cadun_qtd_pessoas_cadastradas_rfpc_ate_meio_sm_i",
    "idhm.json": "http://www.ipeadata.gov.br/api/odata4/Metadados('ADH_IDHM')/Valores",
    "siconv_emenda.zip": "https://api-publica.transferegov.gestao.gov.br/downloads/dadosgov/siconv_emenda.zip",
    "siconv_convenio.zip": "https://api-publica.transferegov.gestao.gov.br/downloads/dadosgov/siconv_convenio.zip",
    "federal-2025.json": "https://orcamento.com.br/data/mapa/federal-2025.json",
}


def _bruto(nome: str) -> Path:
    from .analise_emendas_votos import baixar
    return baixar(urllib.parse.quote(URLS[nome], safe=":/?&=*,'()%"), RAW / nome)


def _painel() -> tuple[dict, dict[str, list[dict]]]:
    """As consultas ao painel do TCU, já somadas por cidade (código SIAFI). Uma por vez, com um segundo de pausa."""
    from . import painel_tcu_emendas as p
    from . import powerbi

    t, tipo, func, cal = "fTransferências", "dEmendas Parlamentares", "dFuncional Programática", "Calendário (Transferência)"
    k, host = powerbi.chave_do_link(p.LINK), powerbi.host_do_link(p.LINK)
    versao = p.ler_versao(k, host)

    def base(acao: bool = True) -> p.Consulta:
        q = p.Consulta().coluna(t, "codigoMunicipioFavorecidoFinal", "siafi").coluna(t, "Forma de Execução", "forma")
        q.coluna(t, "Esfera Responsável pela Execução", "esfera").coluna(cal, "Ano", "ano")
        return q.coluna(func, "Ação", "acao") if acao else q

    def sem_emenda(q: p.Consulta, *formas: str) -> p.Consulta:
        return q.em(tipo, "Tipo de Emenda Expandido", ["Não é Emenda"]).em(t, "Forma de Execução", list(formas))

    partes = {
        "emendas": base(False).coluna(tipo, "Tipo de Emenda Expandido", "tipo").em(tipo, "Tipo de Emenda Expandido", ["Não é Emenda"], negar=True),
        "convenios": sem_emenda(base().coluna(t, "Número da Transferência Voluntária", "numero"), "Transf. Voluntária"),
        "obras": sem_emenda(base(), "PAC", "Transf. outras"),
        "legal": sem_emenda(base(), "Transf. Legal"),
        "fundeb": sem_emenda(base(), "Fundeb"),
        **{f"fundo-{a}": sem_emenda(base(), "Fundo a Fundo").em(cal, "Ano", [a]) for a in ANOS},
    }
    saida = {}
    for nome, q in partes.items():
        print(f"painel do TCU: {nome}", flush=True)
        q.soma(t, "valorFavorecidoFinal", "valor")
        saida[nome] = [r for pagina in p.ler(k, host, versao["modelo"], q) for r in pagina]
        time.sleep(1)
    return versao, saida


def _csv_do_zip(nome: str):
    csv.field_size_limit(10**9)
    with zipfile.ZipFile(_bruto(nome)) as z, z.open(next(n for n in z.namelist() if n.endswith(".csv"))) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", newline=""), delimiter=";")


def _convenios_com_parlamentar() -> set[str]:
    """Os convênios em que o Transferegov registra uma emenda, embora o painel do TCU os mostre sem."""
    propostas = {r["ID_PROPOSTA"] for r in _csv_do_zip("siconv_emenda.zip") if r["ID_PROPOSTA"] and (r["NR_EMENDA"] or "").strip()}
    return {r["NR_CONVENIO"] for r in _csv_do_zip("siconv_convenio.zip") if r["ID_PROPOSTA"] in propostas}


def _ler(arq: Path):
    return json.loads(arq.read_text(encoding="utf-8"))


def _sidra(nome: str, variavel: int = 0, resultado: int = 0) -> dict[str, tuple[str, float]]:
    series = _ler(_bruto(nome))[variavel]["resultados"][resultado]["series"]
    num = lambda s: float(s) if s.replace(".", "", 1).isdigit() else 0.0
    return {s["localidade"]["id"]: (s["localidade"]["nome"], num(s["serie"]["2022"])) for s in series}


def _cidades() -> list[tuple]:
    pop, media, mediana = _sidra("populacao.json"), _sidra("renda.json", 0), _sidra("renda.json", 1)
    total, quarto, meio = (_sidra("faixas.json", 0, j) for j in range(3))
    cad = {r["codigo_ibge"]: float(r["cadun_qtd_pessoas_cadastradas_rfpc_ate_meio_sm_i"] or 0)
           for r in csv.DictReader(io.StringIO(_bruto("cadunico.csv").read_text(encoding="utf-8")))}
    idhm = {v["TERCODIGO"]: v["VALVALOR"] for v in _ler(_bruto("idhm.json"))["value"]
            if v["VALDATA"].startswith("2010") and v["NIVNOME"] == "Municípios"}
    indice = {str(x["ibge"]): x["indice"] for x in _ler(REFERENCIA / "indice-cidades.json")["cidades"]}
    ir = _ler(REFERENCIA / "irpf-res.json")["anos"]
    ir = ir[max(ir)]
    fed = _ler(_bruto("federal-2025.json"))
    fpm = fed["colunas"].index("fpm")
    linhas = []
    for ib, (nome, p) in sorted(pop.items()):
        f = fed["mun"].get(ib)
        linhas.append((ib, nome[:-5], nome[-2:], p, media[ib][1], mediana[ib][1], (quarto[ib][1] + meio[ib][1]) / total[ib][1],
                       cad.get(ib[:6], 0) / p, (ir.get(ib) or [0, 0])[1] / p, idhm.get(ib), indice.get(ib),
                       f[fpm] if f else None))
    return linhas


def _gravar_parquet(destino: Path, colunas: str, linhas: list[tuple]) -> None:
    nomes = [x.split()[0] for x in colunas.split(", ")]
    con = duckdb.connect()
    tmp = RAW / f".{destino.stem}.json"
    tmp.write_text("\n".join(json.dumps(dict(zip(nomes, l, strict=True)), ensure_ascii=False) for l in linhas), encoding="utf-8")
    tipos = "{" + ", ".join(f"{n}: '{x.split()[1]}'" for n, x in zip(nomes, colunas.split(", "), strict=True)) + "}"
    con.execute(f"copy (select * from read_json('{tmp}', format='newline_delimited', columns={tipos}) order by all) "
                f"to '{destino}' (format parquet, compression zstd, compression_level 19)")
    tmp.unlink()


def baixar() -> None:
    """Baixa das fontes e grava os dados reduzidos (repasses.parquet, cidades.parquet e carga.json)."""
    from .federal import siafi_para_ibge

    RAW.mkdir(parents=True, exist_ok=True)
    versao, painel = _painel()
    com_parlamentar = _convenios_com_parlamentar()
    linhas = _cidades()
    censo, siafi = {l[0] for l in linhas}, siafi_para_ibge()
    somas: dict[tuple, float] = defaultdict(float)
    esferas: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    sem_cidade = 0.0
    for parte, registros in painel.items():
        for r in registros:
            v = float(r["valor"] or 0)
            if parte == "emendas":
                dinheiro, tipo = "emenda", "Pix" if r["forma"] == "Transf. Especial" else (r["tipo"] or "Indefinido")
            else:
                dinheiro = grupo(r["acao"], r["forma"])
                if dinheiro == CONVENIO and str(r["numero"] or "").strip() in com_parlamentar:
                    dinheiro = COM_PARLAMENTAR
                tipo = "fundeb" if codigo(r["acao"]) == "00SB" else ""
            ib = siafi.get(str(int(float(r["siafi"]))).zfill(4)) if r["siafi"] is not None else None
            if ib not in censo:
                sem_cidade += v
                continue
            esferas[dinheiro][r["esfera"]] += v
            quem = QUEM.get(r["esfera"])
            if quem == "prefeitura" or (quem and dinheiro in ("emenda", *ESCOLHA)):
                somas[ib, dinheiro, tipo, int(r["ano"]), quem] += v
    PASTA.mkdir(parents=True, exist_ok=True)
    _gravar_parquet(REPASSES, "ibge varchar, dinheiro varchar, tipo varchar, ano smallint, quem varchar, valor double",
                    [(*k, round(v, 2)) for k, v in somas.items()])
    _gravar_parquet(CIDADES, "ibge varchar, nome varchar, uf varchar, moradores integer, renda double, renda_mediana double, "
                    "ate_meio_sm double, cadunico double, irpf double, idhm double, indice double, fpm_2025 double", linhas)
    _gravar_json(CARGA, {"painel_do_tcu": {x: versao[x] for x in ("carga", "ultima_transferencia")}, "periodo": PERIODO,
                         "sem_cidade_mi": round(sem_cidade / 1e6, 1),
                         "quem_recebeu_bi": {d: {e: round(v / 1e9, 2) for e, v in sorted(x.items()) if abs(v) >= 5e6} for d, x in sorted(esferas.items())}})


# --- as contas ---------------------------------------------------------------------------------------------------------

def quintos(renda: np.ndarray, moradores: np.ndarray, k: int = 5) -> np.ndarray:
    """As cidades em ordem de renda, cortadas em k grupos com a mesma população. 0 = o mais pobre."""
    ordem = np.argsort(renda, kind="stable")
    meio = (np.cumsum(moradores[ordem]) - moradores[ordem] / 2) / moradores.sum()
    g = np.empty(len(ordem), int)
    g[ordem] = np.minimum((meio * k).astype(int), k - 1)
    return g


def de_cada_100(x: np.ndarray, g: np.ndarray, k: int = 5) -> np.ndarray:
    s = np.bincount(g, x, k)
    return 100 * s / s.sum()


FAIXAS = [0, 5e3, 10e3, 20e3, 50e3, 100e3, 500e3, 1e9]


class Base:
    """As cidades e o que cada uma recebeu, em vetores na mesma ordem (código do IBGE)."""

    def __init__(self, cidades: Path = CIDADES, repasses: Path = REPASSES):
        con = duckdb.connect()
        fora = ", ".join(f"'{x}'" for x in SEM_PREFEITURA)
        self.c = con.execute(f"select * from '{cidades}' where ibge not in ({fora}) order by ibge").fetchnumpy()
        self.n = len(self.c["ibge"])
        self.pop, self.renda = self.coluna("moradores"), self.coluna("renda")
        self.uf = np.asarray(self.c["uf"], str)
        onde = {x: i for i, x in enumerate(self.c["ibge"])}
        self.linhas = [(onde[b], d, t, a, q, v) for b, d, t, a, q, v in
                       con.execute(f"select ibge, dinheiro, tipo, ano, quem, valor from '{repasses}'").fetchall() if b in onde]
        faixa = np.digitize(self.pop, FAIXAS) - 1
        self.estado = np.unique(self.uf, return_inverse=True)[1]
        self.parecidas = np.unique([f"{u}-{f}" for u, f in zip(self.uf, faixa, strict=True)], return_inverse=True)[1]

    def coluna(self, nome: str) -> np.ndarray:
        x = self.c[nome]
        return np.asarray(x.filled(np.nan) if hasattr(x, "filled") else x, float)

    def soma(self, *dinheiros: str, tipo: str | None = None, ano: int | None = None, quem=("prefeitura",)) -> np.ndarray:
        x = np.zeros(self.n)
        for i, d, t, a, q, v in self.linhas:
            if d in dinheiros and q in quem and (tipo is None or t == tipo) and (ano is None or a == ano):
                x[i] += v
        return x

    def metades(self, celula: np.ndarray, medida: np.ndarray, vale: np.ndarray) -> np.ndarray:
        """Em cada célula (estado e tamanho), as cidades cortadas em metade mais pobre (0) e mais rica (1); −1 = fora."""
        lado = np.full(self.n, -1)
        for h in np.unique(celula[vale]):
            i = np.where(vale & (celula == h))[0]
            if len(i) >= 4:
                l = quintos(medida[i], self.pop[i], 2)
                if len(set(l)) == 2:
                    lado[i] = l
        return lado

    def pobre_por_100_da_rica(self, x: np.ndarray, celula: np.ndarray, lado: np.ndarray, i: np.ndarray | None = None) -> float:
        """Quanto a metade mais pobre recebe por morador para cada R$ 100 da mais rica; cada célula pesa a sua população."""
        i = np.where(lado >= 0)[0] if i is None else i
        n, g, l = celula.max() + 1, celula[i], lado[i]
        s = [np.bincount(g[l == m], x[i][l == m], n) for m in (0, 1)]
        p = [np.bincount(g[l == m], self.pop[i][l == m], n) for m in (0, 1)]
        v = (p[0] > 0) & (p[1] > 0)
        w = (p[0] + p[1])[v]
        return 100 * np.sum(w * s[0][v] / p[0][v]) / np.sum(w * s[1][v] / p[1][v])

    def igualado(self, x: np.ndarray, celula: np.ndarray, g: np.ndarray) -> np.ndarray:
        """A divisão se cada célula (estado, ou estado e tamanho) recebesse o mesmo por morador."""
        p, s = np.bincount(celula, self.pop), np.bincount(celula, x)
        fator = np.where(s > 0, (p / p.sum()) / np.where(s > 0, s, 1), 0)[celula]
        return de_cada_100(x * fator, g)


def calcular(b: Base) -> dict:
    g = quintos(b.renda, b.pop)
    pop5 = np.bincount(g, b.pop, 5)
    em, es, mac = b.soma("emenda"), b.soma(*ESCOLHA), b.soma(MAC)
    fpm = np.nan_to_num(b.coluna("fpm_2025"))

    def linha(x: np.ndarray, anos: float = ANOS_NA_CONTA) -> dict:
        return {"total_bi": round(x.sum() / 1e9, 2), "fatia": de_cada_100(x, g).round(2).tolist(),
                "por_morador": (np.bincount(g, x, 5) / pop5 / anos).round(2).tolist()}

    # a margem: sorteia as cidades com reposição e refaz os grupos, mil vezes
    rng, sorteios = np.random.default_rng(1), []
    for _ in range(1000):
        i = rng.integers(0, b.n, b.n)
        q = quintos(b.renda[i], b.pop[i])
        sorteios.append([100 * np.bincount(q, x[i], 5)[0] / x[i].sum() for x in (em, es)])
    s = np.array(sorteios)
    faixa = lambda v: np.percentile(v, [2.5, 97.5]).round(1).tolist()

    todas = np.ones(b.n, bool)
    lado = b.metades(b.parecidas, b.renda, todas)

    def sorteia_parecidas() -> np.ndarray:
        ok = np.where(lado >= 0)[0]
        chave = b.parecidas[ok] * 2 + lado[ok]
        ordem, k = ok[np.argsort(chave, kind="stable")], np.sort(chave)
        ini, fim = np.searchsorted(k, k, "left"), np.searchsorted(k, k, "right")
        r = np.random.default_rng(2)
        voltas = (ordem[ini + (r.random(len(k)) * (fim - ini)).astype(int)] for _ in range(400))
        return np.array([[b.pobre_por_100_da_rica(x, b.parecidas, lado, i) for x in (em, es)] for i in voltas])

    sp = sorteia_parecidas()

    def teste(a: np.ndarray, e: np.ndarray, medida: np.ndarray | None = None, vale: np.ndarray = todas) -> dict:
        """O mesmo par de contas com outra definição, outra medida de pobreza (menor = mais pobre) ou menos cidades."""
        m = b.renda if medida is None else medida
        q, l = quintos(m[vale], b.pop[vale]), b.metades(b.parecidas, m, vale)
        return {"emendas": round(de_cada_100(a[vale], q)[0], 1), "escolha": round(de_cada_100(e[vale], q)[0], 1),
                "emendas_parecidas": round(b.pobre_por_100_da_rica(a, b.parecidas, l)),
                "escolha_parecidas": round(b.pobre_por_100_da_rica(e, b.parecidas, l))}

    de = lambda nome: np.nan_to_num(b.coluna(nome), nan=-1)
    capitais = np.isin(b.c["ibge"], sorted(CAPITAIS))
    com_entidades = ("prefeitura", "entidade")
    em_2025 = {k: x.sum() for k, x in {
        "fpm": fpm, "regra": b.soma(REGRA, ano=2025), "mac": b.soma(MAC, ano=2025), "emendas": b.soma("emenda", ano=2025),
        "escolha": b.soma(*ESCOLHA, ano=2025), "outros": b.soma(REFORCO, DESASTRE, MISTO, COM_PARLAMENTAR, ano=2025)}.items()}
    todo_2025 = sum(em_2025.values())
    return {
        "atualizado_em": _ler(CARGA)["painel_do_tcu"]["carga"], "periodo": PERIODO,
        "grupos": [{"cidades": int((g == q).sum()), "moradores": int(pop5[q]),
                    "renda": round(np.average(b.renda[g == q], weights=b.pop[g == q]))} for q in range(5)],
        "emendas": linha(em), "escolha": linha(es), "regra_sem_fpm": linha(b.soma(REGRA)),
        "mac": {**linha(mac), "escolha_se_contar": round(de_cada_100(es + mac, g)[0], 2)},
        "fundeb": linha(b.soma(REGRA, tipo="fundeb")), "fpm_2025": linha(fpm, 1),
        "tipos": {"individual (sem Pix)": linha(b.soma("emenda", tipo="Individual")), "Pix": linha(b.soma("emenda", tipo="Pix")),
                  "bancada": linha(b.soma("emenda", tipo="Bancada")), "comissão": linha(b.soma("emenda", tipo="Comissão")),
                  "relator": linha(b.soma("emenda", tipo="Relator Geral")), "convênios": linha(b.soma(CONVENIO)),
                  "obras e equipamentos": linha(b.soma(OBRA))},
        "faixa95": {"emendas": faixa(s[:, 0]), "escolha": faixa(s[:, 1]), "diferenca": faixa(s[:, 0] - s[:, 1])},
        "parecidas": {n: {"valor": round(b.pobre_por_100_da_rica(x, b.parecidas, lado)),
                          "faixa95": np.percentile(sp[:, j], [2.5, 97.5]).round().astype(int).tolist()}
                      for j, (n, x) in enumerate((("emendas", em), ("escolha", es)))},
        "degraus": {n: [round(v, 1) for v in (de_cada_100(x, g)[0], b.igualado(x, b.estado, g)[0], b.igualado(x, b.parecidas, g)[0])]
                    for n, x in (("emendas", em), ("escolha", es))},
        "anos": [{"ano": a, **{f"{n}{k}": v for n, x in (("emendas", b.soma("emenda", ano=a)), ("escolha", b.soma(*ESCOLHA, ano=a)))
                               for k, v in (("", round(de_cada_100(x, g)[0], 2)), ("_bi", round(x.sum() / 1e9, 2)))}} for a in ANOS],
        "peso_2025": {"total_bi": round(todo_2025 / 1e9, 1),
                      "de_cada_100": {k: round(100 * x / todo_2025, 1) for k, x in em_2025.items()}},
        "testes": {
            "renda média (a conta da página)": teste(em, es),
            "renda mediana": teste(em, es, de("renda_mediana")),
            "moradores com até meio salário mínimo": teste(em, es, -de("ate_meio_sm")),
            "moradores no Cadastro Único com até meio salário mínimo": teste(em, es, -de("cadunico")),
            "renda declarada no imposto de renda, por morador": teste(em, es, de("irpf")),
            "IDHM de 2010": teste(em, es, de("idhm"), de("idhm") > 0),
            "nosso índice das cidades": teste(em, es, de("indice"), de("indice") > 0),
            "sem as capitais": teste(em, es, vale=~capitais),
            "sem as cidades com mais de 500 mil moradores": teste(em, es, vale=b.pop < 5e5),
            "sem o Rio Grande do Sul": teste(em, es, vale=b.uf != "RS"),
            "com o reforço da saúde na escolha do governo": teste(em, es + b.soma(REFORCO)),
            "convênio com parlamentar no Transferegov como emenda": teste(em + b.soma(COM_PARLAMENTAR), es),
            "só convênios": teste(em, b.soma(CONVENIO)),
            "com o dinheiro que vai para entidades": teste(b.soma("emenda", quem=com_entidades), b.soma(*ESCOLHA, quem=com_entidades)),
            "com o teto de hospitais do SUS na escolha do governo": teste(em, es + mac),
        },
    }


CAPITAIS = set(("1100205 1302603 1200401 5002704 1600303 1400100 5103403 1721000 3550308 2211001 3304557 1501402 5208707 2927408 "
                "4205407 2111300 2704302 4314902 4106902 3106200 2304400 2611606 2507507 2800308 2408102 3205309").split())


def _gravar_json(arq: Path, doc: dict) -> None:
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--baixar", action="store_true", help="baixa das fontes e refaz os dados guardados, antes das contas")
    if ap.parse_args().baixar:
        baixar()
    r = calcular(Base())
    _gravar_json(SAIDA, r)
    _gravar_json(COPIA, r)
    print(f"De cada R$ 100, as cidades mais pobres ficaram com R$ {r['emendas']['fatia'][0]:.1f} das emendas "
          f"(R$ {r['emendas']['total_bi']} bi) e R$ {r['escolha']['fatia'][0]:.1f} do que o governo escolhe (R$ {r['escolha']['total_bi']} bi).")


if __name__ == "__main__":
    main()
