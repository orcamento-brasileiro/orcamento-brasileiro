"""O salário-base do cadastro de pessoal da IPM para os órgãos sem folha mensal coletada.

    uv run folha-municipal ipm-salario-base --uf SC --municipio Blumenau   # lê o cadastro (API pública, sem captcha)
    uv run folha-municipal ipm-cadastro                                     # leva o salário-base aos órgãos sem folha

A folha mensal dos portais da IPM ("Relação Funcionário x Salário") pede Turnstile e às vezes não abre; a API de
pessoal (/api/transparencia-pessoal-funcionarios) é aberta e traz, de cada vínculo, o salário-base na data da
consulta. Para prefeito, vice e vereador o salário-base é o subsídio. Ele vira uma linha por eleito, com
`empresa = ipm-cadastro`, a competência do mês anterior à consulta e a situação "salário-base no cadastro de pessoal
em AAAA-MM-DD": é uma única observação, não a folha do mês (sem 13º, férias, descontos nem líquido).

Só entram os órgãos que o mapa atribui à IPM e que nenhum robô de folha coletou: quando a folha mensal chega, o órgão
sai daqui na próxima rodada (e o site, que prefere a folha, já ignora o cadastro do órgão que tiver as duas).
De cada órgão vale o cadastro mais recente.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date

from . import comum

ROBO = "ipm-cadastro"
SITUACAO = "salário-base no cadastro de pessoal em {data}"
INTERINO = re.compile(r"EXERCICIO|INTERIN|SUBSTITUT")


def _mes_anterior(dia: str) -> str:
    a, m = int(dia[:4]), int(dia[5:7])
    k = a * 12 + m - 2
    return f"{k // 12}-{k % 12 + 1:02d}"


def cadastros() -> dict[tuple[str, str], list[dict]]:
    """(ibge, órgão) → eleitos do cadastro mais recente do órgão."""
    por_dia: dict[tuple[str, str], dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for arq in sorted((comum.PASTA_DADOS / "ipm-salario-base").glob("*/salarios.csv")):
        for r in comum.ler_csv(arq):
            if r["mandato"] and r["orgao"] in ("prefeitura", "camara"):
                por_dia[(r["ibge"], r["orgao"])][r["consultado_em"]].append(r)
    return {k: dias[max(dias)] for k, dias in por_dia.items()}


def linhas_do_orgao(o: dict, eleitos: list[dict]) -> list[comum.Linha]:
    # Uma pessoa pode ter mais de um vínculo: fica o de maior salário-base em cada mandato.
    melhor: dict[tuple[str, str], dict] = {}
    for r in eleitos:
        # Um retrato só não diz quanto tempo durou a substituição: "PREFEITO EM EXERCICIO" (Cristal do Sul, três
        # vereadores com R$ 2.631) fica de fora; salário-base zero (Câmara de Igrejinha) não é o subsídio.
        if INTERINO.search(comum.sem_acento(r["cargo"])) or float(r["salario_base"]) <= 0:
            continue
        k = (r["mandato"], comum.so_letras(r["nome"]))
        if k not in melhor or float(r["salario_base"]) > float(melhor[k]["salario_base"]):
            melhor[k] = r
    out = []
    for r in sorted(melhor.values(), key=lambda r: (r["mandato"], r["nome"])):
        out.append(comum.Linha(
            ibge=int(o["ibge"]), uf=o["uf"], municipio=o["municipio"], orgao=o["orgao"], empresa=ROBO,
            mandato=r["mandato"], nome=r["nome"].strip(), cargo=r["cargo"].strip(),
            competencia=_mes_anterior(r["consultado_em"]), bruto=float(r["salario_base"]), liquido=None,
            situacao=SITUACAO.format(data=r["consultado_em"]), fonte=r["fonte"], coletado_em=r["consultado_em"]))
    return out


def main() -> str:
    proprio = comum.estado_do_robo(ROBO)
    outros = comum.PASTA_ESTADO / ".sem-cadastro"
    # O estado dos outros robôs, sem o deste: um órgão já coletado pela folha não recebe o cadastro.
    outros.mkdir(exist_ok=True)
    try:
        for f in comum.PASTA_ESTADO.glob("*.csv"):
            if f != proprio:
                (outros / f.name).symlink_to(f.resolve())
        coletados = {(r["ibge"], r["orgao"]) for r in comum.ler_estado(outros) if r["situacao"] == "coletado"}
    finally:
        for f in outros.glob("*.csv"):
            f.unlink()
        outros.rmdir()
    mapa = {(o["ibge"], o["orgao"]): o for o in comum.ler_csv(comum.ORGAOS) if o["empresa"] == "ipm"}
    linhas, estado = [], []
    hoje = date.today().isoformat()
    for k, eleitos in sorted(cadastros().items()):
        o = mapa.get(k)
        if not o or k in coletados:
            continue
        novas = linhas_do_orgao(o, eleitos)
        if not novas:
            continue
        linhas += novas
        estado.append({"uf": o["uf"], "municipio": o["municipio"], "orgao": o["orgao"], "ibge": o["ibge"],
                       "empresa": o["empresa"], "situacao": "coletado", "consulta": novas[0].fonte,
                       "ultimo_mes": novas[0].competencia, "meses_publicados": 1, "linhas": len(novas),
                       "cargos": "; ".join(sorted({x.cargo for x in novas})),
                       "erro": "", "atualizado_em": hoje, "link": o["link"]})
    comum.gravar_csv(comum.PASTA_POLITICOS / f"{ROBO}.csv", [x.__dict__ for x in linhas], comum.CAMPOS)
    comum.gravar_csv(proprio, sorted(estado, key=lambda r: (r["uf"], r["municipio"], r["orgao"])),
                     comum.CAMPOS_ESTADO)
    pref = sum(e["orgao"] == "prefeitura" for e in estado)
    return (f"{ROBO}: {len(estado)} órgãos sem folha recebem o salário-base do cadastro ({pref} prefeituras, "
            f"{len(estado) - pref} Câmaras), {len(linhas)} linhas")
