"""Protótipo: quem foi pago com dinheiro de emenda, pelo Painel de Transferências e Emendas do TCU (Controle Social).

    uv run painel-tcu-emendas                      # Pix (transferências especiais), o caso mais limpo
    uv run painel-tcu-emendas --formas pix,voluntaria
    uv run painel-tcu-emendas --amostra 2000       # só as primeiras linhas de cada tabela, para testar
    uv run painel-tcu-emendas --formas fundo --pausa 2   # o fundo a fundo: ~2,8 milhões de linhas, uns 35 min
    uv run painel-tcu-emendas --versao             # só a data da carga do TCU (AAAA-MM-DD), sem baixar nada
    uv run painel-tcu-emendas --acumular PASTA     # traz da carga anterior o que o TCU já tirou do painel
    uv run painel-tcu-emendas --juntar             # junta as pastas baixadas em data/publico/emendas-fornecedores/<UF>.parquet

O painel (https://ir.tcu.gov.br/dji) é um Power BI público. O navegador de qualquer visitante pede os dados a
wabi-brazil-south-d-primary-api.analysis.windows.net (o host sai de powerbi.host_do_link), sem login e sem captcha;
aqui é feito o mesmo pedido. Ver docs/levantamento-painel-tcu-emendas.md.

O painel liga três coisas:
- fTransferências: cada repasse da União (2021 em diante) com o código da emenda (12 dígitos, o mesmo do
  Portal da Transparência), o município (código SIAFI), o CNPJ de quem recebeu e a conta bancária (BAC =
  banco + agência + conta) onde o dinheiro caiu;
- fContas Correntes Participantes: o extrato dessa conta (Banco do Brasil e Caixa), somado por ano e por
  participante: quem pôs dinheiro na conta (receita) e quem recebeu dela (despesa);
- dParticipantes: o cadastro de cada CNPJ (nome, cidade, atividade, natureza jurídica).

O painel não diz qual pagamento saiu de qual emenda: diz que a conta recebeu a emenda e pagou tais
fornecedores. Quando a conta só recebe aquela emenda (o caso de quase todas as contas de Pix e de convênio)
isso é a mesma coisa. Quando a conta mistura (fundo a fundo da saúde, por exemplo), o valor de cada fornecedor
é rateado pela parte da emenda no que entrou na conta. As duas colunas saem separadas: "pago_conta" (o que a conta
pagou ao fornecedor, valor exato do extrato, que se repete em cada emenda da mesma conta: não somar) e
"pago_emenda" (a estimativa do rateio). "parte_emenda" é a fração da emenda no que entrou na conta, e
"parte_emendas_conta" a de todas as emendas juntas: filtrar por ela separa as contas em que a emenda é pequena.

O painel só mostra os repasses dos últimos cinco anos, e a janela anda a cada carga: a de 10/12/2026 começava em
dezembro de 2021; a de 31/12/2026, em 3/1/2022. O extrato das contas continua inteiro. Sem fazer nada, a emenda some
com tudo o que ela pagou, ou a conta passa a parecer de outro dinheiro. --acumular junta à carga nova o que saiu da
janela, a partir dos arquivos da carga anterior (que já traz o acumulado até ali), e refaz o rateio.

Só entra fornecedor com CNPJ: os pedidos já filtram "Tipo Participante = CNPJ" e o CPF de pessoa física nem
chega até aqui. Firma individual e MEI têm CNPJ e entram, como entram no Portal da Transparência.

Saída (fora do git), numa pasta por conjunto de formas (data/painel-tcu-emendas/pix-voluntaria/, …/fundo/):
transferencias.parquet, contas.parquet, fornecedores.parquet e cnpjs.parquet (o cadastro, uma linha por CNPJ).
--juntar monta, a partir delas, os Parquets do explorador, um por UF (data/publico/emendas-fornecedores/).

O fundo a fundo (--formas fundo) são uns 2,8 milhões de linhas de extrato, uns 35 minutos: use --pausa 2.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from collections.abc import Iterator
from pathlib import Path

import duckdb

from . import cidades as c
from . import powerbi
from .federal import siafi_para_ibge

LINK = "eyJrIjoiZTdjYmQxZmYtNzEwYi00MmRlLWJjYTgtYzM3ZTZkZDY2Njg0IiwidCI6ImJmMTU4MTg4LTlhMTEtNDRjMi1iN2ZjLTIxZTg1NjEzYmEyNyJ9"
PASTA = c.RAIZ / "data" / "painel-tcu-emendas"
PUBLICO = c.RAIZ / "data" / "publico" / "emendas-fornecedores"

T, E, C, P = "fTransferências", "dEmendas Parlamentares", "fContas Correntes Participantes", "dParticipantes"
FORMAS = {"pix": "Transf. Especial", "voluntaria": "Transf. Voluntária", "fundo": "Fundo a Fundo",
          "legal": "Transf. Legal", "outras": "Transf. outras"}


class Consulta:
    """Monta um SemanticQuery: cada tabela usada ganha um apelido; colunas agrupam, somas agregam."""

    def __init__(self):
        self.apelidos: dict[str, str] = {}
        self.select: list[dict] = []
        self.where: list[dict] = []

    def _ref(self, tabela: str, coluna: str) -> dict:
        a = self.apelidos.setdefault(tabela, f"t{len(self.apelidos)}")
        return {"Expression": {"SourceRef": {"Source": a}}, "Property": coluna}

    def coluna(self, tabela: str, coluna: str, nome: str) -> Consulta:
        self.select.append({"Column": self._ref(tabela, coluna), "Name": nome})
        return self

    def soma(self, tabela: str, coluna: str, nome: str) -> Consulta:
        self.select.append({"Aggregation": {"Expression": {"Column": self._ref(tabela, coluna)}, "Function": 0}, "Name": nome})
        return self

    def em(self, tabela: str, coluna: str, valores: list, negar: bool = False) -> Consulta:
        lit = [[{"Literal": {"Value": f"'{v}'" if isinstance(v, str) else f"{v}L"}}] for v in valores]
        cond = {"In": {"Expressions": [{"Column": self._ref(tabela, coluna)}], "Values": lit}}
        self.where.append({"Condition": {"Not": {"Expression": cond}} if negar else cond})
        return self

    def corpo(self, modelo_id: int, janela: int, reinicio) -> dict:
        frm = [{"Name": a, "Entity": t, "Type": 0} for t, a in self.apelidos.items()]
        q = {"Version": 2, "From": frm, "Select": self.select}
        if self.where:
            q["Where"] = self.where
        win: dict = {"Count": janela}
        if reinicio:
            win["RestartTokens"] = reinicio
        cmd = {"SemanticQueryDataShapeCommand": {"Query": q, "Binding": {
            "Primary": {"Groupings": [{"Projections": list(range(len(self.select)))}]},
            "DataReduction": {"DataVolume": 3, "Primary": {"Window": win}}, "Version": 1}}}
        return {"version": "1.0.0", "queries": [{"Query": {"Commands": [cmd]}}], "modelId": modelo_id}


def ler(k: str, host: str, modelo_id: int, consulta: Consulta, amostra: int | None = None, janela: int = 30000,
        pausa: float = 1.0) -> Iterator[list[dict]]:
    """As linhas, uma página por vez (RestartTokens), com uma pausa entre os pedidos para não pesar no Power BI.

    Cada página começa pela última linha da anterior: a repetida sai, senão o pagamento conta em dobro. As consultas
    agrupam por todas as colunas, então duas linhas seguidas nunca são iguais por outro motivo."""
    nomes = [s["Name"] for s in consulta.select]
    n = 0
    reinicio = ultima = None
    while True:
        d = powerbi._pedir(k, "/public/reports/querydata?synchronous=true",
                           consulta.corpo(modelo_id, min(janela, amostra or janela), reinicio), host=host)
        res = d["results"][0]["result"]
        dsr = res.get("data", {}).get("dsr", {})
        if "error" in res or "DS" not in dsr or "error" in dsr["DS"][0]:
            raise RuntimeError(f"o Power BI recusou a consulta: {json.dumps(res)[:500]}")
        ds = dsr["DS"][0]
        linhas = powerbi.ler_dsr(ds)
        if linhas and linhas[0] == ultima:
            del linhas[0]
        ultima = linhas[-1] if linhas else ultima
        pagina = [dict(zip(nomes, l, strict=True)) for l in linhas]
        n += len(pagina)
        yield pagina
        reinicio = ds.get("RT")
        print(f"  … {n:,} linhas ({time.strftime('%H:%M:%S')})".replace(",", "."), flush=True)
        if not reinicio or (amostra and n >= amostra):
            break
        time.sleep(pausa)


def ler_versao(k: str, host: str) -> dict:
    """O modelo, a data da carga do TCU e a data da última transferência que o painel mostra."""
    m = powerbi._pedir(k, f"/public/reports/{k}/modelsAndExploration?preferReadOnlySession=true", host=host)["models"][0]
    q = Consulta()
    q.select.append({"Measure": q._ref("Medidas (Apresentação)", "Última data de transferência"), "Name": "ultima"})
    [pagina] = list(ler(k, host, m["id"], q))
    ms = pagina[0]["ultima"]
    ultima = time.strftime("%Y-%m-%d", time.gmtime(ms / 1000)) if isinstance(ms, (int, float)) else ""
    return {"modelo": m["id"], "carga": str(m["LastRefreshTime"])[:10], "atualizada_em": m["LastRefreshTime"],
            "ultima_transferencia": ultima}


UFS = {"11": "RO", "12": "AC", "13": "AM", "14": "RR", "15": "PA", "16": "AP", "17": "TO", "21": "MA", "22": "PI", "23": "CE",
       "24": "RN", "25": "PB", "26": "PE", "27": "AL", "28": "SE", "29": "BA", "31": "MG", "32": "ES", "33": "RJ", "35": "SP",
       "41": "PR", "42": "SC", "43": "RS", "50": "MS", "51": "MT", "52": "GO", "53": "DF"}


def juntar(parte_minima: float = 0.0) -> None:
    """Os Parquets do explorador, um por UF da cidade que recebeu a emenda (nome fixo: data/publico/
    emendas-fornecedores/SP.parquet, …; "sem-uf.parquet" para as poucas linhas sem cidade): emenda × conta ×
    fornecedor (CNPJ), somados os anos, com o cadastro do fornecedor, o valor exato que a conta pagou
    (`pago_conta`), a fração da emenda no que entrou na conta (`parte_emenda`), a de todas as emendas juntas
    (`parte_emendas_conta`) e o valor estimado da emenda (`pago_emenda` = pago_conta × parte_emenda).

    Tudo junto dá 17 milhões de linhas e 170 MB, quase todas do fundo a fundo; por UF, o navegador baixa só o
    estado da cidade. `parte_minima` > 0 deixa de fora as contas de fundo a fundo em que as emendas são menos
    que essa fração do que entrou (o rateio ali vira fatias de centavos).

    O microempreendedor individual (MEI) vem no cadastro com o CPF do dono no nome: o nome fica sem ele, o CPF vai
    mascarado em `cpf_mascarado` ("***.456.789-**", como no Portal da Transparência) e a linha leva `pessoa` = true."""
    pastas = sorted(d for d in PASTA.iterdir() if (d / "fornecedores.parquet").exists())
    if not pastas:
        raise SystemExit("nada baixado em data/painel-tcu-emendas/")
    for d in pastas:
        limpar_cadastro(d)
    lista = lambda nome: "[" + ", ".join(f"'{d / nome}'" for d in pastas) + "]"  # noqa: E731
    PUBLICO.mkdir(parents=True, exist_ok=True)
    for velho in PUBLICO.glob("*.parquet"):
        velho.unlink()
    con = duckdb.connect()
    con.execute(f"SET temp_directory = '{PASTA / '.duckdb'}'")
    casos = " ".join(f"WHEN '{k}' THEN '{v}'" for k, v in UFS.items())
    # A forma sai da própria pasta: a mesma emenda pode chegar à mesma conta por convênio e por fundo a fundo, e cada
    # pasta já tem a sua parte do pagamento.
    pagos = " UNION ALL ".join(
        f"SELECT f.*, t.forma FROM '{d}/fornecedores.parquet' f JOIN (SELECT emenda, conta, min(forma) AS forma "
        f"FROM '{d}/transferencias.parquet' GROUP BY ALL) t USING (emenda, conta)" for d in pastas)
    con.execute(f"""
        CREATE TEMP TABLE j AS
        WITH k AS (SELECT DISTINCT ON (cnpj) cnpj, nome, cpf_mascarado, esfera, natureza, atividade, municipio_fornecedor,
                          uf_fornecedor, pessoa
                   FROM read_parquet({lista('cnpjs.parquet')}) ORDER BY cnpj, nome)
        SELECT coalesce(CASE substr(f.ibge, 1, 2) {casos} END, 'sem-uf') AS uf, f.ibge, f.emenda, f.forma, f.conta, f.cnpj,
               any_value(k.nome) AS nome, coalesce(any_value(k.cpf_mascarado), '') AS cpf_mascarado,
               coalesce(any_value(k.pessoa), false) AS pessoa, any_value(k.esfera) AS esfera, any_value(k.natureza) AS natureza,
               any_value(k.atividade) AS atividade, any_value(k.municipio_fornecedor) AS municipio_fornecedor,
               any_value(k.uf_fornecedor) AS uf_fornecedor,
               min(f.ano_pagamento) AS primeiro_ano, max(f.ano_pagamento) AS ultimo_ano,
               round(sum(f.pago_conta), 2) AS pago_conta, any_value(f.parte_emenda) AS parte_emenda,
               any_value(f.parte_emendas_conta) AS parte_emendas_conta, round(sum(f.pago_emenda), 2) AS pago_emenda
        FROM ({pagos}) f LEFT JOIN k USING (cnpj)
        WHERE f.forma <> 'Fundo a Fundo' OR f.parte_emendas_conta >= {parte_minima}
        GROUP BY f.ibge, f.emenda, f.forma, f.conta, f.cnpj
    """)
    total = 0
    for (uf,) in con.execute("SELECT DISTINCT uf FROM j ORDER BY 1").fetchall():
        destino = PUBLICO / f"{uf}.parquet"
        con.execute(f"COPY (SELECT * FROM j WHERE uf = '{uf}' ORDER BY ibge, emenda, pago_emenda DESC) "
                    f"TO '{destino}' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 20000)")
        total += destino.stat().st_size
    [(n, v, maior, n_maior)] = con.execute(
        "SELECT count(*), round(sum(pago_emenda) / 1e9, 2), arg_max(uf, c), max(c) FROM (SELECT *, count(*) OVER (PARTITION BY uf) c FROM j)"
    ).fetchall()
    mb_maior = (PUBLICO / f"{maior}.parquet").stat().st_size / 1e6
    print(f"saída: {PUBLICO.relative_to(c.RAIZ)}/ ({len(list(PUBLICO.glob('*.parquet')))} arquivos; {n:,} linhas; ".replace(",", ".")
          + f"R$ {str(v).replace('.', ',')} bi estimados; {total / 1e6:.0f} MB; o maior, {maior}, "
          + f"{n_maior:,} linhas e {mb_maior:.0f} MB)".replace(",", "."))
    con.close()


def ratear(con, pasta: Path) -> None:
    """contas.parquet e fornecedores.parquet, a partir de transferencias.parquet, .totais.parquet (o que entrou e saiu
    de cada conta) e .pagamentos.parquet (conta × ano × CNPJ), que são apagados no fim.

    A parte de cada emenda é a dela no que entrou na conta. "pago_conta" é o valor exato do extrato (o que a conta
    pagou ao CNPJ naquele ano); "pago_emenda" é a estimativa (pago_conta × parte_emenda)."""
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE e AS SELECT conta, emenda, any_value(ibge) AS ibge, sum(valor) AS valor
        FROM '{pasta}/transferencias.parquet' GROUP BY ALL;
        CREATE OR REPLACE TEMP TABLE k AS
        SELECT t.conta, t.receita, t.despesa, coalesce(s.emendas, 0) AS emendas, coalesce(s.n, 0) AS n_emendas,
               coalesce(s.emendas, 0) / greatest(t.receita, coalesce(s.emendas, 0), 0.01) AS parte_emendas
        FROM '{pasta}/.totais.parquet' t
        LEFT JOIN (SELECT conta, sum(valor) AS emendas, count(*) AS n FROM e GROUP BY 1) s USING (conta);
        COPY k TO '{pasta}/contas.parquet' (FORMAT parquet, COMPRESSION zstd);
        COPY (
            SELECT e.emenda, p.conta, e.ibge, p.ano AS ano_pagamento, p.cnpj, round(p.pago, 2) AS pago_conta,
                   round(e.valor / greatest(k.receita, k.emendas, 0.01), 6) AS parte_emenda,
                   round(k.parte_emendas, 6) AS parte_emendas_conta,
                   round(p.pago * e.valor / greatest(k.receita, k.emendas, 0.01), 2) AS pago_emenda
            FROM '{pasta}/.pagamentos.parquet' p JOIN e USING (conta) JOIN k USING (conta)
            ORDER BY e.emenda, p.conta, p.ano, p.cnpj
        ) TO '{pasta}/fornecedores.parquet' (FORMAT parquet, COMPRESSION zstd);
    """)
    for nome in ("contas", "fornecedores"):
        [(n,)] = con.execute(f"SELECT count(*) FROM '{pasta}/{nome}.parquet'").fetchall()
        print(f"saída: {pasta.name}/{nome}.parquet ({n:,} linhas)".replace(",", "."))
    for temp in (".totais", ".pagamentos"):
        (pasta / f"{temp}.parquet").unlink()


def acumular(anterior: Path) -> None:
    """Traz para a carga em data/painel-tcu-emendas/ os repasses da carga `anterior` feitos antes do primeiro dia que o
    painel ainda mostra, com o extrato das contas que só apareciam por causa deles, e refaz o rateio. Dentro da janela,
    vale só a carga nova, com as correções que o TCU fez."""
    pastas = sorted(d for d in PASTA.iterdir() if (d / "fornecedores.parquet").exists())
    faltam = [d.name for d in pastas if not (anterior / d.name / "fornecedores.parquet").exists()]
    if not pastas or faltam:
        raise SystemExit(f"--acumular: falta {', '.join(faltam) or 'a carga nova'} (carga anterior em {anterior})")
    con = duckdb.connect()
    con.execute(f"SET temp_directory = '{PASTA / '.duckdb'}'")
    [(inicio,)] = con.execute(f"SELECT min(data) FROM read_parquet({[str(d / 'transferencias.parquet') for d in pastas]})").fetchall()
    for d in pastas:
        velha, versao = anterior / d.name, json.loads((d / "versao.json").read_text(encoding="utf-8"))
        de = json.loads((velha / "versao.json").read_text(encoding="utf-8"))["carga"]
        if versao.get("acumulada_com") or de >= versao["carga"]:
            raise SystemExit(f"--acumular: {d.name} já está acumulada, ou a carga {de} não é anterior a {versao['carga']}")
        # As cargas até 24/12/2026 só têm o ano do repasse: contam pelo último dia dele.
        colunas = {x for x, *_ in con.execute(f"DESCRIBE SELECT * FROM '{velha}/transferencias.parquet'").fetchall()}
        data = "data" if "data" in colunas else "make_date(ano, 12, 31)"
        # Um pagamento se repete em cada emenda da conta: vale uma vez, por uma delas. Nas cargas até 24/12/2026, algumas
        # linhas vieram em dobro (ver ler()): repasse, conta ou pagamento igual a outro sai. Os sem CNPJ ficam todos,
        # porque dois de valor igual podem ser de pessoas diferentes.
        pagos = lambda p: (f"SELECT DISTINCT ON (conta, ano, cnpj, pago, CASE cnpj WHEN '' THEN n END) conta, ano, cnpj, pago FROM ("  # noqa: E731
                           f"SELECT conta, ano_pagamento AS ano, cnpj, pago_conta AS pago, row_number() OVER () AS n FROM '{p}/fornecedores.parquet' "
                           f"SEMI JOIN (SELECT conta, min(emenda) AS emenda FROM '{p}/fornecedores.parquet' GROUP BY 1) USING (conta, emenda))")
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE sairam AS SELECT DISTINCT * REPLACE (CAST({data} AS DATE) AS data)
                FROM (SELECT *{'' if 'data' in colunas else ', NULL AS data'} FROM '{velha}/transferencias.parquet') WHERE {data} < DATE '{inicio}';
            CREATE OR REPLACE TEMP TABLE so_velhas AS SELECT DISTINCT conta, receita, despesa FROM '{velha}/contas.parquet'
                WHERE conta IN (SELECT conta FROM sairam) AND conta NOT IN (SELECT conta FROM '{d}/contas.parquet');
        """)
        [(antes, agora)] = con.execute(f"""SELECT coalesce(sum(a.receita), 0), coalesce(sum(b.receita), 0)
                                           FROM '{velha}/contas.parquet' a JOIN '{d}/contas.parquet' b USING (conta)""").fetchall()
        if agora < antes * 0.99:
            raise SystemExit(f"--acumular: o extrato das mesmas contas encolheu de R$ {antes / 1e9:.1f} bi para R$ {agora / 1e9:.1f} bi "
                             "em " + d.name + ". O TCU pode ter tirado um ano dele também: conferir antes de publicar.")
        con.execute(f"""
            COPY (SELECT DISTINCT conta, receita, despesa FROM '{d}/contas.parquet' UNION ALL SELECT * FROM so_velhas)
                TO '{d}/.totais.parquet' (FORMAT parquet, COMPRESSION zstd);
            COPY ({pagos(d)} UNION ALL SELECT * FROM ({pagos(velha)}) WHERE conta IN (SELECT conta FROM so_velhas))
                TO '{d}/.pagamentos.parquet' (FORMAT parquet, COMPRESSION zstd);
            COPY (SELECT * FROM '{d}/transferencias.parquet' UNION ALL BY NAME SELECT * FROM sairam)
                TO '{d}/.novas.parquet' (FORMAT parquet, COMPRESSION zstd);
            COPY (SELECT * FROM '{d}/cnpjs.parquet' UNION ALL BY NAME
                  SELECT * FROM '{velha}/cnpjs.parquet' WHERE cnpj NOT IN (SELECT cnpj FROM '{d}/cnpjs.parquet')
                      AND cnpj IN (SELECT cnpj FROM '{d}/.pagamentos.parquet'))
                TO '{d}/.cadastro.parquet' (FORMAT parquet, COMPRESSION zstd);
        """)
        (d / ".novas.parquet").replace(d / "transferencias.parquet")
        (d / ".cadastro.parquet").replace(d / "cnpjs.parquet")
        [(n, v, contas)] = con.execute("SELECT count(*), coalesce(sum(valor), 0), (SELECT count(*) FROM so_velhas) FROM sairam").fetchall()
        print(f"{d.name}: o painel começa em {inicio}; da carga de {de} vieram {n} repasses mais antigos "
              f"(R$ {v / 1e9:.2f} bi) e o extrato de {contas} contas que só eles tinham")
        ratear(con, d)
        versao |= {"acumulada_com": de, "inicio_da_janela": str(inicio)}
        (d / "versao.json").write_text(json.dumps(versao, ensure_ascii=False), encoding="utf-8")
    con.close()


def so_digitos(s) -> str:
    return "".join(ch for ch in str(s or "") if ch.isdigit())


# O nome de um microempreendedor individual (MEI) vem no cadastro com o CPF do dono no fim ("Fulano De Tal
# 12345678900", "… Cpf 123.456.789-00"). Uma sequência de 11 dígitos (com ou sem pontos, traço e espaços), com o
# "Cpf"/"Nº" antes, sai do nome; antes dos dois últimos cabem até três sinais (" - "). A trava da rotina procura o
# mesmo (.github/scripts/sem-cpf.py). O CPF inteiro nunca é gravado: só mascarado, como no Portal da Transparência.
_CPF = re.compile(r"(?i)[\s,;:-]*(?:\bcpf(?![a-z])[\s.:ºo-]*(?:\bn\b[\s.ºo]*)?)?(?<!\d)"
                  r"(\d{3})[.\s]?(\d{3})[.\s]?(\d{3})[\s.\-\u2010-\u2015]{0,3}(\d{2})(?!\d)")


def tirar_cpf(nome: str | None) -> tuple[str, str]:
    """O nome sem o CPF, e o CPF que estava nele (só os 11 dígitos; vazio se não havia). Não grave o CPF: use
    mascarar_cpf."""
    nome = nome or ""
    achados = _CPF.findall(nome)
    limpo = _CPF.sub("", nome).strip(" -,;:")
    return limpo, "".join(achados[0]) if achados else ""


def mascarar_cpf(cpf: str) -> str:
    """"12345678900" → "***.456.789-**": os dígitos 4 a 9, como o Portal da Transparência mostra."""
    return f"***.{cpf[3:6]}.{cpf[6:9]}-**" if len(cpf) == 11 else ""


def cnpj_valido(c: str) -> bool:
    """Os dois dígitos verificadores do CNPJ conferem."""
    if len(c) != 14 or not c.isdigit() or len(set(c)) == 1:
        return False
    for n in (12, 13):
        pesos = list(range(n - 7, 1, -1)) + list(range(9, 1, -1))
        r = sum(int(d) * p for d, p in zip(c[:n], pesos, strict=True)) % 11
        if int(c[n]) != (0 if r < 2 else 11 - r):
            return False
    return True


NAO_CONSTA = "Não consta dos extratos"


def sem_identificacao(cnpj: str | None, nome: str | None) -> bool:
    """O participante não é uma empresa identificável: o TCU o chama de "Não consta dos extratos" e, no campo do
    CNPJ, manda 000 + um CPF (o de quem recebeu, pessoa física). O número não é guardado: o pagamento fica, com o
    CNPJ vazio."""
    return (nome or "").strip().lower().startswith("não consta") or not cnpj_valido(so_digitos(cnpj))


def limpar_cadastro(pasta: Path) -> None:
    """Tira o CPF do nome em cnpjs.parquet, grava-o mascarado em `cpf_mascarado` e marca `pessoa` (MEI ou "Pessoa
    Física" no cadastro). Pode rodar de novo sobre um cadastro já limpo (as cargas antigas, de antes das colunas)."""
    arq = pasta / "cnpjs.parquet"
    con = duckdb.connect()
    linhas = con.execute(f"SELECT * FROM '{arq}'").fetchall()
    cols = [d[0] for d in con.description]
    tipos = ({x: "VARCHAR" for x in cols if x not in ("pessoa", "cpf_mascarado")}
             | {"cpf_mascarado": "VARCHAR", "pessoa": "BOOLEAN"})
    g = Gravador(pasta, "cnpjs", tipos)
    novas: dict[str, dict] = {}
    ruins: set[str] = set()
    for l in linhas:
        r = dict(zip(cols, l, strict=True))
        if r["cnpj"] and sem_identificacao(r["cnpj"], r["nome"]):
            ruins.add(r["cnpj"])
            # Todos os "Não consta" viram uma linha só, sem número (ver sem_identificacao).
            r |= {"cnpj": "", "nome": NAO_CONSTA, "atividade": None, "municipio_fornecedor": None, "uf_fornecedor": None}
        r["nome"], cpf = tirar_cpf(r["nome"])
        r["cpf_mascarado"] = mascarar_cpf(cpf) or r.get("cpf_mascarado") or ""
        r["pessoa"] = bool(r.get("pessoa")) or bool(cpf) or r.get("esfera") == "Pessoa Física"
        novas.setdefault(r["cnpj"], r)
    # Nas cargas baixadas antes da regra, o número também está nos pagamentos: sai de lá primeiro (se parar no
    # meio, a próxima rodada ainda acha os nomes "Não consta" no cadastro).
    forn = pasta / "fornecedores.parquet"
    if forn.exists():
        ruins |= {c for (c,) in con.execute(f"SELECT DISTINCT cnpj FROM '{forn}' WHERE cnpj <> ''").fetchall()
                  if not cnpj_valido(c)}
        if ruins:
            con.execute("CREATE TEMP TABLE ruins (cnpj VARCHAR)")
            con.executemany("INSERT INTO ruins VALUES (?)", [(c,) for c in sorted(ruins)])
            temp = pasta / ".fornecedores.parquet"
            con.execute(f"""COPY (SELECT f.* REPLACE (CASE WHEN r.cnpj IS NULL THEN f.cnpj ELSE '' END AS cnpj)
                            FROM '{forn}' f LEFT JOIN ruins r USING (cnpj) ORDER BY emenda, conta, ano_pagamento, cnpj)
                            TO '{temp}' (FORMAT parquet, COMPRESSION zstd)""")
            temp.replace(forn)
            print(f"{forn.relative_to(c.RAIZ)}: {len(ruins)} números sem identificação tirados")
    g(novas.values())
    g.fechar(con)
    con.close()


class Gravador:
    """Grava linhas em JSON (uma por linha) enquanto chegam e vira Parquet no fim, com os tipos dados."""

    def __init__(self, pasta: Path, nome: str, tipos: dict[str, str]):
        self.destino, self.tipos, self.n = pasta / f"{nome}.parquet", tipos, 0
        self.temp = pasta / f".{nome}.json"
        self.arq = self.temp.open("w", encoding="utf-8")

    def __call__(self, linhas) -> None:
        for linha in linhas:
            self.arq.write(json.dumps({c: linha[c] for c in self.tipos}, ensure_ascii=False) + "\n")
            self.n += 1

    def fechar(self, con) -> None:
        self.arq.close()
        cols = "{" + ", ".join(f"'{c}': '{t}'" for c, t in self.tipos.items()) + "}"
        con.execute(f"COPY (SELECT * FROM read_json('{self.temp}', format = 'newline_delimited', columns = {cols})) "
                    f"TO '{self.destino}' (FORMAT parquet, COMPRESSION zstd)")
        self.temp.unlink()
        print(f"saída: {self.destino.relative_to(c.RAIZ)} ({self.n:,} linhas)".replace(",", "."))


def main() -> None:
    p = argparse.ArgumentParser(prog="painel-tcu-emendas", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--formas", default="pix", help=f"separadas por vírgula: {', '.join(FORMAS)}")
    p.add_argument("--amostra", type=int, help="para de ler cada tabela depois de N linhas")
    p.add_argument("--pausa", type=float, default=1.0, help="segundos entre um pedido e outro (padrão 1)")
    p.add_argument("--versao", action="store_true", help="só mostra a data da carga do TCU (AAAA-MM-DD)")
    p.add_argument("--juntar", action="store_true", help="junta as pastas já baixadas no Parquet do explorador")
    p.add_argument("--acumular", type=Path, metavar="PASTA",
                   help="traz da carga anterior (as mesmas pastas, com os mesmos Parquets) o que o TCU já tirou do painel")
    p.add_argument("--parte-minima", type=float, default=0.0,
                   help="com --juntar: fundo a fundo só das contas em que as emendas são ao menos esta fração do que "
                        "entrou (padrão 0: todas)")
    args = p.parse_args()
    if args.acumular:
        acumular(args.acumular)
        return
    if args.juntar:
        juntar(args.parte_minima)
        return
    k, host = powerbi.chave_do_link(LINK), powerbi.host_do_link(LINK)
    versao = ler_versao(k, host)
    if args.versao:
        print(versao["carga"])
        return
    chaves = [f.strip() for f in args.formas.split(",")]
    formas = [FORMAS[f] for f in chaves]
    pasta = PASTA / "-".join(chaves)
    pasta.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute(f"SET temp_directory = '{pasta / '.duckdb'}'")

    modelo_id = versao["modelo"]
    print(f"{host}: modelo {modelo_id}, carga de {versao['carga']}, última transferência em {versao['ultima_transferencia']}")
    (pasta / "versao.json").write_text(json.dumps(versao, ensure_ascii=False), encoding="utf-8")
    siafi = siafi_para_ibge()
    ler_ = lambda q: ler(k, host, modelo_id, q, args.amostra, pausa=args.pausa)  # noqa: E731

    print("transferências de emenda")
    q = (Consulta().coluna(T, "codigoAutorEmenda", "emenda").coluna(T, "Forma de Execução", "forma")
         .coluna(T, "BAC", "conta").coluna(T, "codigoMunicipioFavorecidoFinal", "siafi")
         .coluna(T, "cpfCnpjFavorecidoFinal", "cnpj_favorecido").coluna("Calendário (Transferência)", "Ano", "ano")
         .coluna("Calendário (Transferência)", "Data", "data")
         .soma(T, "valorFavorecidoFinal", "valor")
         .em(T, "Forma de Execução", formas).em(E, "Tipo de Emenda Expandido", ["Não é Emenda"], negar=True))
    g = Gravador(pasta, "transferencias", {"emenda": "VARCHAR", "forma": "VARCHAR", "conta": "VARCHAR", "siafi": "VARCHAR",
                                            "ibge": "VARCHAR", "cnpj_favorecido": "VARCHAR", "ano": "INTEGER",
                                            "data": "DATE", "valor": "DOUBLE"})
    for pagina in ler_(q):
        for r in pagina:
            r["siafi"] = so_digitos(r["siafi"]).zfill(4)
            r["ibge"] = siafi.get(r["siafi"], "")
            if len(so_digitos(r["cnpj_favorecido"])) != 14:  # CPF de pessoa física não é guardado
                r["cnpj_favorecido"] = ""
            r["data"] = time.strftime("%Y-%m-%d", time.gmtime(r["data"] / 1000)) if r["data"] else None
            r["valor"] = float(r["valor"] or 0)
        g(pagina)
    g.fechar(con)

    # O extrato das contas que receberam essas emendas. Primeiro o total que entrou e saiu de cada conta
    # (todos os participantes, para o rateio), depois só os pagamentos a CNPJ. O cadastro de cada CNPJ vai
    # para um arquivo à parte, uma linha por CNPJ.
    filtro = lambda q: q.em(T, "Forma de Execução", formas).em(E, "Tipo de Emenda Expandido", ["Não é Emenda"], negar=True)  # noqa: E731
    print("contas: totais")
    q = filtro(Consulta().coluna(C, "BAC Titular", "conta").soma(C, "Valor da Receita", "receita").soma(C, "Valor da Despesa", "despesa"))
    g = Gravador(pasta, ".totais", {"conta": "VARCHAR", "receita": "DOUBLE", "despesa": "DOUBLE"})
    for pagina in ler_(q):
        g([{"conta": r["conta"], "receita": float(r["receita"] or 0), "despesa": float(r["despesa"] or 0)} for r in pagina])
    g.fechar(con)

    print("contas: pagamentos a CNPJ")
    q = filtro(Consulta().coluna(C, "BAC Titular", "conta").coluna(C, "Ano do Pagamento", "ano")
               .coluna(C, "cpfCnpjParticipanteAnonimizado", "cnpj").coluna(P, "Nome do Participante", "nome")
               .coluna(P, "esferaParticipante", "esfera").coluna(P, "Natureza jurídica", "natureza")
               .coluna(P, "Atividade Econômica Principal do Participante", "atividade")
               .coluna(P, "Município Participante", "municipio_fornecedor").coluna(P, "UF Participante", "uf_fornecedor")
               .soma(C, "Valor da Despesa", "pago")
               .em(C, "Tipo Participante", ["CNPJ"]))
    cadastro = ["nome", "esfera", "natureza", "atividade", "municipio_fornecedor", "uf_fornecedor"]
    cnpjs: dict[str, dict] = {}
    g = Gravador(pasta, ".pagamentos", {"conta": "VARCHAR", "ano": "INTEGER", "cnpj": "VARCHAR", "pago": "DOUBLE"})
    for pagina in ler_(q):
        boas = []
        for r in pagina:
            r["pago"] = float(r["pago"] or 0)
            if r["pago"] > 0 and len(so_digitos(r["cnpj"])) == 14:
                if sem_identificacao(r["cnpj"], r["nome"]):  # 000 + CPF: o número não chega a nenhum arquivo
                    r["cnpj"], r["nome"] = "", NAO_CONSTA
                boas.append(r)
                if r["cnpj"] not in cnpjs:
                    # O CPF do MEI sai do nome já aqui: o CPF inteiro não chega a nenhum arquivo.
                    nome, cpf = tirar_cpf(r["nome"])
                    cnpjs[r["cnpj"]] = ({"cnpj": r["cnpj"]} | {x: r[x] for x in cadastro}
                                        | {"nome": nome, "cpf_mascarado": mascarar_cpf(cpf), "pessoa": bool(cpf)})
        g(boas)
    g.fechar(con)
    g = Gravador(pasta, "cnpjs", {"cnpj": "VARCHAR"} | {x: "VARCHAR" for x in cadastro}
                 | {"cpf_mascarado": "VARCHAR", "pessoa": "BOOLEAN"})
    g(cnpjs.values())
    g.fechar(con)
    limpar_cadastro(pasta)  # marca também quem o cadastro diz ser "Pessoa Física"

    ratear(con, pasta)
    con.close()


if __name__ == "__main__":
    main()
