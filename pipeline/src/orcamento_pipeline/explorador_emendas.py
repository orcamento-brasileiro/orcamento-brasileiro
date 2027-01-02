"""Arquivos do explorador de emendas (/emendas): dois Parquet e um resumo.

    uv run explorador-emendas            # a partir do zip da CGU já baixado por emendas.py
    uv run explorador-emendas --sem-baixar   # só copia o resumo versionado (publicação automática)
    uv run explorador-emendas --so-copias    # refaz as cópias ordenadas e as fichas prontas (depois, uv run espelho)

Lê o arquivo "Emendas Parlamentares" da CGU (data/raw/cgu/emendas/EmendasParlamentares.zip):
- PorFavorecido: cada pagamento de uma emenda, com o autor, o tipo, o mês, quem recebeu e onde. Vira
  data/publico/emendas-pagamentos.parquet, com a área (função) de cada emenda, do arquivo principal, e
  quem recebeu agrupado em prefeitura, governo estadual, entidade sem fins lucrativos, empresa e outros.
- Os textos: os planos de trabalho das emendas Pix (transferências especiais), os convênios e as
  parcerias com entidades, cada um com o objeto declarado. Vira data/publico/emendas-textos.parquet. O plano de
  emenda Pix que o governo não liberou continua no arquivo, marcado na coluna situacao (ver situacao_do_plano). Uns 9 mil convênios
  vêm sem o código da emenda: neles, o lugar, a área, o tipo e a data são os do próprio convênio (ver convenio_sem_codigo).
- O resumo da página inicial: site/public/data/emendas-explorador/resumo.json, com cópia versionada em
  pipeline/referencia/emendas-explorador-resumo.json.

O nome de quem recebeu entra como a CGU publica; o CPF, não: nem o código de pessoa física, nem o número que o
microempreendedor antigo tem no nome da empresa, nem o escrito num objeto (cpf.py). O nome da cidade, quando o código dela é
conhecido, é o do IBGE: a CGU escreve a mesma cidade com e sem acento, e ela sairia repetida nas listas.

Uma correção entra aqui: até 2024, a saúde paga pelo repasse fundo a fundo aparece no Portal como
paga ao "BANCO DO BRASIL SA", em Brasília, que é só o banco pagador. Com as planilhas do Fundo
Nacional de Saúde (fns.py), cada um desses pagamentos é rateado entre os fundos de saúde que de
fato receberam, mantendo o valor, o autor e o mês do Portal e trocando só o destino. É uma estimativa.
Nas emendas de comissão de 2022 a 2024, a lista de apoio da CGU diz quem recebeu quase tudo, e só o
que ela não explica continua estimado (comissao_destino.py).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import shutil
import tempfile
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import duckdb

from . import cidades as c
from . import comissao_destino
from . import contatos
from . import fichas_emendas
from . import fns
from .cpf import conferir_json, conferir_parquet, texto_sem_cpf
from .emendas import emendas_por_codigo
from .nomes_ibge import nomes_ibge
from .politicos import UFS, sem_acento
from .rfb import casador

ZIP = c.RAIZ / "data" / "raw" / "cgu" / "emendas" / "EmendasParlamentares.zip"
PASTA = c.RAIZ / "data" / "publico"
SAIDA_RESUMO = c.RAIZ / "site" / "public" / "data" / "emendas-explorador" / "resumo.json"
REFERENCIA_RESUMO = c.RAIZ / "pipeline" / "referencia" / "emendas-explorador-resumo.json"
URL = "https://dados.orcamentobrasileiro.com.br/file/orcamento-brasileiro-dados/explorador"
FONTE = "Controladoria-Geral da União, Portal da Transparência: emendas parlamentares"

# Bancadas e comissões por extenso (a mesma lista de site/src/lib/autores-emendas.ts).
COLETIVOS = {
    "BANCADA DA BAHIA": "Bancada da Bahia", "BANCADA DA PARAIBA": "Bancada da Paraíba", "BANCADA DE ALAGOAS": "Bancada de Alagoas",
    "BANCADA DE GOIAS": "Bancada de Goiás", "BANCADA DE MINAS GERAIS": "Bancada de Minas Gerais", "BANCADA DE PERNAMBUCO": "Bancada de Pernambuco",
    "BANCADA DE RONDONIA": "Bancada de Rondônia", "BANCADA DE RORAIMA": "Bancada de Roraima", "BANCADA DE SANTA CATARINA": "Bancada de Santa Catarina",
    "BANCADA DE SAO PAULO": "Bancada de São Paulo", "BANCADA DE SERGIPE": "Bancada de Sergipe", "BANCADA DE TOCANTINS": "Bancada do Tocantins",
    "BANCADA DO ACRE": "Bancada do Acre", "BANCADA DO AMAPA": "Bancada do Amapá", "BANCADA DO AMAZONAS": "Bancada do Amazonas",
    "BANCADA DO CEARA": "Bancada do Ceará", "BANCADA DO DISTRITO FEDERAL": "Bancada do Distrito Federal", "BANCADA DO ESPIRITO SANTO": "Bancada do Espírito Santo",
    "BANCADA DO MARANHAO": "Bancada do Maranhão", "BANCADA DO MATO GROSSO": "Bancada de Mato Grosso", "BANCADA DO MATO GROSSO DO SUL": "Bancada de Mato Grosso do Sul",
    "BANCADA DO PARA": "Bancada do Pará", "BANCADA DO PARANA": "Bancada do Paraná", "BANCADA DO PIAUI": "Bancada do Piauí",
    "BANCADA DO RIO DE JANEIRO": "Bancada do Rio de Janeiro", "BANCADA DO RIO GRANDE DO NORTE": "Bancada do Rio Grande do Norte",
    "BANCADA DO RIO GRANDE DO SUL": "Bancada do Rio Grande do Sul",
    "COM. AGRICULTURA E REFORMA AGRARIA": "Comissão de Agricultura e Reforma Agrária",
    "COM. AGRICULTURA PEC ABAST D. RURAL": "Comissão de Agricultura, Pecuária, Abastecimento e Desenvolvimento Rural",
    "COM. ASSUNTOS SOCIAIS": "Comissão de Assuntos Sociais", "COM. CONST. JUSTICA E CIDADANIA": "Comissão de Constituição, Justiça e Cidadania",
    "COM. CULTURA": "Comissão de Cultura", "COM. DA SAUDE": "Comissão de Saúde",
    "COM. DE INTEGRACAO NACIONAL E DES. REGIONAL": "Comissão de Integração Nacional e Desenvolvimento Regional",
    "COM. DE PREVI., ASSIS. SOCI, INFAN., ADOL. E FAMIL": "Comissão de Previdência, Assistência Social, Infância, Adolescência e Família",
    "COM. DEFESA DOS DIREITOS DA MULHER": "Comissão de Defesa dos Direitos da Mulher", "COM. DESENV REGIONAL E TURISMO": "Comissão de Desenvolvimento Regional e Turismo",
    "COM. DESENV. URBANO": "Comissão de Desenvolvimento Urbano", "COM. DIREITOS HUMANOS E MINORIAS": "Comissão de Direitos Humanos e Minorias",
    "COM. EDUCACAO": "Comissão de Educação", "COM. EDUCACAO, CULTURA E ESPORTE": "Comissão de Educação, Cultura e Esporte", "COM. ESPORTE": "Comissão do Esporte",
    "COM. MISTA, PLAN.ORC.E FISCALIZACAO": "Comissão Mista de Orçamento", "COM. RELACOES EXT E DEFESA NACIONAL": "Comissão de Relações Exteriores e Defesa Nacional",
    "COM. SEG. PUBLICA E COMB. CRIME ORG": "Comissão de Segurança Pública e Combate ao Crime Organizado",
    "COM. SERV.DE INFRA-ESTRUTURA": "Comissão de Serviços de Infraestrutura", "COM. TURISMO": "Comissão de Turismo", "RELATOR GERAL": "Relator-geral do Orçamento",
}
PEQUENAS = {"de", "da", "do", "das", "dos", "e"}


def nome_autor(s: str) -> str:
    t = " ".join((s or "").split())
    t = re.sub(r"\s*\(EX-PARLAMENTAR.*$", "", t, flags=re.I)   # "JOAO CURY NETO (EX-PARLAMENTAR ALBERTO MOURAO, …)"
    if t.upper() in COLETIVOS:
        return COLETIVOS[t.upper()]
    if t.upper().startswith("COM. "):
        return "Comissão de " + t[5:].lower()
    return " ".join(p.lower() if i and p.lower() in PEQUENAS else p.capitalize() for i, p in enumerate(t.split()))


def cidade(s: str) -> str:
    """"RIO DE JANEIRO" → "Rio de Janeiro"."""
    return " ".join(p.lower() if i and p.lower() in PEQUENAS else p.capitalize() for i, p in enumerate((s or "").split()))


def nome_da_cidade(ibge: str, escrito: str, oficiais: dict[str, str]) -> str:
    """O nome oficial, pelo código do IBGE; sem código, o que a base escreve."""
    return oficiais.get(ibge) or cidade(escrito)


def tipo_curto(t: str) -> str:
    t = t or ""
    if "Especiais" in t:
        return "Pix"
    if "Individual" in t:
        return "Individual"
    if "Bancada" in t:
        return "Bancada"
    if "Comiss" in t:
        return "Comissão"
    if "Relator" in t:
        return "Relator"
    return "Outra"


def grupo(natureza: str) -> str:
    n = (natureza or "").lower()
    if "municipal" in n or n.startswith("município") or n.startswith("municipio"):
        return "Prefeitura"
    if "estadual" in n or n.startswith("estado") or "distrito federal" in n:
        return "Governo estadual"
    if re.search(r"associa|funda[cç][aã]o privada|organiza[cç][aã]o social|servi[cç]o social|entidade|organiza[cç][aã]o religiosa|cooperativa", n):
        return "Entidade sem fins lucrativos"
    if re.search(r"sociedade|empres[aá]ria|limitada|ltda|individual|eireli|an[oô]nima", n) and "pública" not in n and "publica" not in n:
        return "Empresa"
    return "Outros órgãos públicos"


NAO_LIBERADO = "Não liberado"


def situacao_do_plano(acao: str, trabalho: str) -> str:
    """NAO_LIBERADO quando o dinheiro de um plano de emenda Pix não saiu; vazio nos outros.

    A situação oficial vem na própria linha do arquivo da CGU ("Situação do Plano de Ação"), a mesma do Transferegov:
    CIENTE é o plano que seguiu; IMPEDIDO e IMPEDIDO_REJEICAO_PLANO_TRABALHO, o que parou, quase sempre por prazo perdido
    ou falta de análise, às vezes por recusa. A cidade costuma mandar outro plano para a mesma emenda, e é esse que recebe.
    Conferido em 23/12/2026 com as ordens bancárias do Transferegov: todos os 53.812 CIENTE foram pagos e, dos 5.178
    impedidos, só 5. Esses 5 são os impedidos com o plano de trabalho "Legado ADPF 854": o dinheiro saiu antes de a
    regra exigir o plano, e o impedimento veio depois. Por isso não levam a marca."""
    if not acao.strip().upper().startswith("IMPEDIDO") or trabalho.strip().upper().startswith("LEGADO"):
        return ""
    return NAO_LIBERADO


SIGLA_DO_ESTADO = {sem_acento(nome).upper(): uf for uf, nome in UFS.items()}


def lugar_do_gasto(s: str, ibge_de, oficiais: dict[str, str]) -> tuple[str, str]:
    """A "Localidade do gasto" em (UF, cidade): "BOA VISTA - RR" → ("RR", "Boa Vista"); "ACRE (UF)" → ("AC", "").
    O que não é de um estado só ("Nacional", "Nordeste") fica no lugar da UF, como a CGU escreve, e nenhum filtro por lugar o acha."""
    s = " ".join(s.split())
    if m := re.fullmatch(r"(.+) - ([A-Z]{2})", s):
        return m[2], nome_da_cidade(ibge_de(m[1], m[2]) or "", m[1], oficiais)
    return SIGLA_DO_ESTADO.get(sem_acento(s.removesuffix("(UF)").strip()).upper(), s), ""


def data_iso(s: str) -> str:
    """"27/12/2016" → "2016-12-27"; o que não é data, vazio."""
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", s.strip())
    return f"{m[3]}-{m[2]}-{m[1]}" if m else ""


def convenio_sem_codigo(r: dict[str, str], ibge_de, oficiais: dict[str, str]) -> dict:
    """O que a linha do convênio diz por conta própria, quando a CGU não diz de que emenda ele é. Nem o autor nem o ano da emenda estão
    lá: ficam vazios. A data é outra coisa, a da publicação do convênio, e por isso tem a sua coluna, em vez de virar o ano."""
    uf, municipio = lugar_do_gasto(r["Localidade do gasto"], ibge_de, oficiais)
    return {"ano": 0, "autor": "", "uf": uf, "municipio": municipio, "area": r["Nome Função"].strip(),
            "tipo": tipo_curto(r["Tipo de Emenda"]), "publicado": data_iso(r["Data Publicação Convênio"])}


def numero(s: str) -> float:
    return float((s or "0").replace(".", "").replace(",", ".") or 0)


def linhas(z: zipfile.ZipFile, nome: str):
    with z.open(nome) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="latin-1", newline=""), delimiter=";")


def limpo(s: str) -> str:
    """O texto da CGU com um espaço só entre as palavras, sem CPF e sem telefone nem e-mail de pessoa."""
    return texto_sem_cpf(contatos.sem_contato(" ".join(s.split())))


def objeto(s: str) -> str:
    """Os 600 primeiros caracteres; limpos de novo, porque o corte pode deixar 11 dígitos de um número maior."""
    return limpo(limpo(s)[:600])


def gravar(regs, destino: Path, colunas: dict[str, str], ordem: str) -> None:
    """Grava o Parquet; com CPF ou contato de alguém em algum texto, para antes de pôr o arquivo no lugar."""
    with tempfile.TemporaryDirectory() as d:
        nd = Path(d) / "x.ndjson"
        with nd.open("w", encoding="utf-8") as f:
            for r in regs:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        cols = ", ".join(f"{k}:'{v}'" for k, v in colunas.items())
        pronto = Path(d) / destino.name
        duckdb.sql(f"COPY (SELECT * FROM read_json('{nd}', format='newline_delimited', columns={{{cols}}}) ORDER BY {ordem}) "
                   f"TO '{pronto}' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 50000)")
        conferir_parquet(pronto)
        contatos.conferir_parquet(pronto)
        shutil.move(pronto, destino)


PRIMEIRO_ANO_SERIE = 2017   # em 2016 há R$ 9 bi pagos à Caixa (Bolsa Família) como "relator", sem autor: fica fora da série
TIPOS = ("Individual", "Pix", "Bancada", "Comissão", "Relator")
AREAS_NO_CRUZADO = 7


# Cópias ordenadas para as fichas da busca (/emendas/buscar): cada uma em ordem de uma chave e em blocos
# pequenos, para o navegador baixar só os blocos daquela emenda, parlamentar, entidade ou lugar (menos de
# 1 MB por ficha, em vez de 3 a 16 MB). Os arquivos principais continuam para a busca por texto e o explorador.
COPIAS = {   # chave no resumo: (arquivo de origem, filtro, ordem, arquivo da cópia)
    "emenda": ("emendas-pagamentos", "", "emenda, ano", "emendas-pagamentos-por-emenda"),
    "autor": ("emendas-pagamentos", "", "autor, ano, valor DESC", "emendas-pagamentos-por-autor"),
    "codigo": ("emendas-pagamentos", "WHERE codigo <> ''", "codigo, ano", "emendas-pagamentos-por-cnpj"),
    "lugar": ("emendas-pagamentos", "", "uf, ibge, ano, valor DESC", "emendas-pagamentos-por-lugar"),
    "textosEmenda": ("emendas-textos", "", "emenda", "emendas-textos-por-emenda"),
    "textosAutor": ("emendas-textos", "", "autor, fonte, ano", "emendas-textos-por-autor"),
    "textosCodigo": ("emendas-textos", "WHERE codigo <> ''", "codigo", "emendas-textos-por-cnpj"),
}


def gravar_copias() -> dict[str, str]:
    """Grava as cópias ordenadas em data/publico e devolve o endereço de cada uma no espelho."""
    urls = {}
    for chave, (base, onde, ordem, nome) in COPIAS.items():
        duckdb.sql(f"COPY (SELECT * FROM read_parquet('{PASTA / base}.parquet') {onde} ORDER BY {ordem}) "
                   f"TO '{PASTA / nome}.parquet' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 10000)")
        urls[chave] = f"{URL}/{nome}.parquet"
    return urls


def gravar_fichas() -> str:
    """As fichas prontas da busca (fichas_emendas.py); devolve o endereço da pasta da versão no espelho."""
    v = fichas_emendas.gerar(PASTA / "emendas-pagamentos.parquet", PASTA / "emendas-textos.parquet", PASTA / "fichas")
    return f"{URL}/fichas/{v}"


def ultimo_ano_fechado(anos) -> int:
    """O último ano que já acabou no arquivo da CGU. Não dá para ir pelo calendário, porque os pagamentos chegam com atraso: no
    fim de dezembro de 2026, um arquivo tinha R$ 3,3 bi no mês, e o seguinte, R$ 4,9 bi. O ano só fecha quando já há
    pagamento do ano seguinte."""
    return max(anos) - 1


def panorama(parquet: Path, ano: int) -> dict:
    """A visão geral da página /emendas, a partir dos pagamentos: a série por tipo, para onde (áreas, quem recebe)
    e o cruzamento tipo → quem recebe → área do ano fechado, e os maiores autores coletivos. O ano depois do fechado é
    parcial, mesmo que já tenha pagamento de dezembro."""
    con = duckdb.connect()
    con.execute(f"CREATE VIEW p AS SELECT * FROM read_parquet('{parquet}')")
    q = lambda s, *v: con.execute(s, list(v)).fetchall()
    serie = defaultdict(dict)
    for a, t, v in q("SELECT ano, tipo, sum(valor) FROM p WHERE ano >= ? GROUP BY ALL ORDER BY ano", PRIMEIRO_ANO_SERIE):
        serie[a][t] = round(v, 2)   # com os centavos: a primeira tela de /emendas/explorar sai daqui, e tem de dar igual ao Parquet
    meses = dict(q("SELECT ano, max(mes) FROM p GROUP BY ano"))
    areas = [[a or "Sem área", round(v)] for a, v in q("SELECT area, sum(valor) v FROM p WHERE ano = ? GROUP BY area ORDER BY v DESC", ano)]
    principais = {a for a, _ in areas[:AREAS_NO_CRUZADO] if a not in ("Múltiplo", "Sem área")}
    cruzado = defaultdict(float)
    for t, g, a, v in q("SELECT tipo, grupo, area, sum(valor) FROM p WHERE ano = ? GROUP BY ALL", ano):
        cruzado[(t, g, a if a in principais else "Outras áreas")] += v
    [(n_emendas, n_lugares, n_autores)] = q("SELECT count(DISTINCT emenda), count(DISTINCT nullif(ibge, '')), count(DISTINCT autor) FILTER (tipo IN ('Individual', 'Pix')) FROM p WHERE ano = ?", ano)
    coletivos = [[a, t, round(v)] for a, t, v in q("SELECT autor, tipo, sum(valor) v FROM p WHERE ano = ? AND tipo IN ('Bancada', 'Comissão') GROUP BY ALL ORDER BY v DESC LIMIT 12", ano)]
    [cota] = q("SELECT quantile_cont(v, 0.5) FROM (SELECT sum(valor) v FROM p WHERE ano = ? AND tipo IN ('Individual', 'Pix') GROUP BY autor HAVING v > 1e6)", ano)
    return {
        "serie": [{"ano": a, "parcial": a > ano, "meses": meses.get(a, 12), **{t: serie[a].get(t, 0) for t in TIPOS}} for a in sorted(serie)],
        "areas": areas,
        "grupos": [[g, round(v)] for g, v in q("SELECT grupo, sum(valor) v FROM p WHERE ano = ? GROUP BY grupo ORDER BY v DESC", ano)],
        "cruzado": [[t, g, a, round(v)] for (t, g, a), v in sorted(cruzado.items(), key=lambda x: -x[1]) if v >= 1e6],
        "coletivos": coletivos,
        "contagem": {"emendas": n_emendas, "lugares": n_lugares, "parlamentares": n_autores, "mediana_individual": round(cota[0])},
    }


def main() -> None:
    p = argparse.ArgumentParser(prog="explorador-emendas", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sem-baixar", action="store_true")
    p.add_argument("--so-panorama", action="store_true", help="refaz só a visão geral do resumo, a partir do Parquet já gravado")
    p.add_argument("--so-copias", action="store_true", help="refaz só as cópias ordenadas e as fichas prontas, a partir dos Parquets já gravados")
    args = p.parse_args()
    if args.so_copias:
        for conferir in (conferir_parquet, contatos.conferir_parquet):   # podem ser de antes da limpeza
            conferir(PASTA / "emendas-pagamentos.parquet", PASTA / "emendas-textos.parquet")
        resumo = json.loads(REFERENCIA_RESUMO.read_text(encoding="utf-8"))
        resumo["copias"] = gravar_copias()
        resumo["fichas"] = gravar_fichas()
        for alvo in (SAIDA_RESUMO, REFERENCIA_RESUMO):
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo.write_text(json.dumps(resumo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        for u in resumo["copias"].values():
            f = PASTA / u.rsplit("/", 1)[1]
            print(f"saída: data/publico/{f.name} ({f.stat().st_size / 1e6:.0f} MB)")
        return
    if args.so_panorama:
        resumo = json.loads(REFERENCIA_RESUMO.read_text(encoding="utf-8"))
        resumo["panorama"] = panorama(PASTA / "emendas-pagamentos.parquet", resumo["ano"])
        for alvo in (SAIDA_RESUMO, REFERENCIA_RESUMO):
            alvo.write_text(json.dumps(resumo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"saída: {REFERENCIA_RESUMO.relative_to(c.RAIZ)} (panorama de {resumo['ano']})")
        return
    if args.sem_baixar:
        if REFERENCIA_RESUMO.exists():
            SAIDA_RESUMO.parent.mkdir(parents=True, exist_ok=True)
            SAIDA_RESUMO.write_text(REFERENCIA_RESUMO.read_text(encoding="utf-8"), encoding="utf-8")
            print(f"saída: {SAIDA_RESUMO.relative_to(c.RAIZ)} (cópia da referência)")
        return

    z = zipfile.ZipFile(ZIP)
    principal = emendas_por_codigo(z)   # o pagamento sem código fica sem a área; o convênio sem código, com o que ele mesmo diz
    ibge_de = casador()
    oficiais = nomes_ibge()
    ano_fechado = ultimo_ano_fechado({int(a) for r in linhas(z, "EmendasParlamentares_PorFavorecido.csv")
                                      if (a := r["Ano/Mês"].strip()[:4]).isdigit()})
    divisor, comissao = fns.ler(), comissao_destino.ler()
    ao_banco: dict[tuple[str, int], float] = defaultdict(float)
    if not divisor:
        print("aviso: sem as planilhas do FNS (uv run fns), a saúde paga pelo Banco do Brasil fica em Brasília")
    trocado = parado = 0.0

    pagamentos = []
    por_autor = defaultdict(float)
    tipo_autor = {}
    entidades = defaultdict(lambda: {"nome": "", "lugar": "", "valor": 0.0, "autores": Counter()})
    por_tipo = defaultdict(float)
    for r in linhas(z, "EmendasParlamentares_PorFavorecido.csv"):
        am = r["Ano/Mês"].strip()
        if not am[:4].isdigit():
            continue
        v = numero(r["Valor Recebido"])
        uf, mun = r["UF Favorecido"].strip(), r["Município Favorecido"].strip()
        g = grupo(r["Natureza Jurídica"])
        pf = r["Tipo Favorecido"].strip().lower().startswith("pessoa f")
        emenda = principal.get(r["Código da Emenda"], {})
        autor = nome_autor(r["Nome do Autor da Emenda"])
        tipo = tipo_curto(r["Tipo de Emenda"])
        area = emenda.get("Nome Função", "") or ""
        ibge = (ibge_de(mun, uf) or "") if mun and uf else ""
        municipio = nome_da_cidade(ibge, mun, oficiais)
        favorecido = limpo(r["Favorecido"])
        base = {"emenda": r["Código da Emenda"], "ano": int(am[:4]), "mes": int(am[4:6] or 0), "autor": autor, "tipo": tipo,
                "favorecido": favorecido, "codigo": "" if pf else r["Código do Favorecido"].strip(),
                "grupo": g, "uf": uf, "municipio": municipio, "ibge": ibge,
                "area": area, "valor": round(v, 2)}
        # Saúde paga ao Banco do Brasil: o banco é só o pagador do fundo a fundo. O destino de verdade
        # vem das planilhas do FNS, e o valor do Portal é rateado entre os fundos de saúde que receberam.
        partes = divisor.partes(base["ano"], tipo, r["Nome do Autor da Emenda"], r["Código da Emenda"]) \
            if base["codigo"] == fns.BANCO_DO_BRASIL and area == "Saúde" else None
        # Nas emendas de comissão de 2022 a 2024, a lista de apoio da CGU diz quem recebeu (comissao_destino.py).
        if base["codigo"] == fns.BANCO_DO_BRASIL:
            partes = comissao.partes(base["emenda"], base["ano"]) or partes
            ao_banco[(base["emenda"], base["ano"])] += v
        if partes:
            trocado += v
            for parte in partes:
                pagamentos.append(base | {"favorecido": parte.entidade, "codigo": parte.cnpj, "grupo": grupo(parte.natureza),
                                          "uf": parte.uf, "municipio": nome_da_cidade(parte.ibge, parte.municipio, oficiais), "ibge": parte.ibge,
                                          "valor": round(v * parte.fracao, 2)})
        else:
            if base["codigo"] == fns.BANCO_DO_BRASIL:
                parado += v
            pagamentos.append(base)
        if int(am[:4]) == ano_fechado:
            por_tipo[tipo] += v
            if tipo in ("Individual", "Pix"):
                por_autor[autor] += v
            if g == "Entidade sem fins lucrativos" and not pf:
                e = entidades[r["Código do Favorecido"].strip()]
                e["nome"], e["lugar"] = favorecido, f"{municipio} ({uf})" if mun else uf
                e["valor"] += v
                e["autores"][autor] += v

    comissao.conferir(ao_banco)
    textos = []
    situacoes = Counter()
    for r in linhas(z, "EmendasParlamentares_PlanodeTrabalhoTransferenciasEspeciais.csv"):
        cod = r["Emenda Parlamentar"].strip()
        situacoes[r["Situação do Plano de Ação"].strip()] += 1
        textos.append({"fonte": "Plano de emenda Pix", "emenda": cod, "ano": int(cod[:4]) if cod[:4].isdigit() else 0,
                       "autor": nome_autor(r["Autor da Emenda"]), "beneficiario": limpo(r["Beneficiário"]),
                       "codigo": r["CNPJ do Beneficiário"].strip(), "uf": r["UF do Beneficiário"].strip(), "municipio": "",
                       "objeto": objeto(r["Detalhamento do Objeto"]), "valor": round(numero(r["Valor"]), 2),
                       "situacao": situacao_do_plano(r["Situação do Plano de Ação"], r["Situação do Plano de Trabalho"])})
    if novas := {s: n for s, n in situacoes.items() if s != "CIENTE" and not s.startswith("IMPEDIDO")}:
        print(f"aviso: situação de plano de emenda Pix desconhecida, tratada como liberada: {novas}")
    for r in linhas(z, "EmendasParlamentares_Convenios.csv"):
        e = principal.get(r["Código da Emenda"], {})
        texto = {"fonte": "Convênio", "emenda": r["Código da Emenda"], "ano": int(e.get("Ano da Emenda") or 0),
                 "autor": nome_autor(e.get("Nome do Autor da Emenda", "")), "beneficiario": limpo(r["Convenente"]),
                 "codigo": "", "uf": e.get("UF", "") or "", "municipio": cidade(e.get("Município", "") or ""),
                 "objeto": objeto(r["Objeto Convênio"]), "valor": round(numero(r["Valor Convênio"]), 2), "situacao": ""}
        textos.append(texto if r["Código da Emenda"].strip().isdigit() else texto | convenio_sem_codigo(r, ibge_de, oficiais))
    for r in linhas(z, "EmendasParlamentares_Parcerias.csv"):
        cod = r["Emenda Parlamentar"].strip()
        textos.append({"fonte": "Parceria com entidade", "emenda": cod, "ano": int(cod[:4]) if cod[:4].isdigit() else 0,
                       "autor": nome_autor(r["Autor da Emenda"]), "beneficiario": limpo(r["Beneficiário (Ente Recebedor)"]),
                       "codigo": r["CNPJ Beneficiário (Ente Recebedor)"].strip(), "uf": r["UF"].strip(), "municipio": cidade(r["Município"]),
                       "objeto": objeto(r["Objeto"]), "valor": round(numero(r["Valor (R$)"]), 2), "situacao": ""})

    PASTA.mkdir(parents=True, exist_ok=True)
    gravar(pagamentos, PASTA / "emendas-pagamentos.parquet",
           {"emenda": "VARCHAR", "ano": "INTEGER", "mes": "INTEGER", "autor": "VARCHAR", "tipo": "VARCHAR", "favorecido": "VARCHAR",
            "codigo": "VARCHAR", "grupo": "VARCHAR", "uf": "VARCHAR", "municipio": "VARCHAR", "ibge": "VARCHAR", "area": "VARCHAR", "valor": "DOUBLE"},
           "ano, autor, valor DESC")
    # area, tipo e publicado só existem no convênio sem código; nos outros textos, é a emenda que diz a área e o tipo.
    gravar(({"area": "", "tipo": "", "publicado": ""} | t for t in textos), PASTA / "emendas-textos.parquet",
           {"fonte": "VARCHAR", "emenda": "VARCHAR", "ano": "INTEGER", "autor": "VARCHAR", "beneficiario": "VARCHAR", "codigo": "VARCHAR",
            "uf": "VARCHAR", "municipio": "VARCHAR", "objeto": "VARCHAR", "valor": "DOUBLE", "situacao": "VARCHAR",
            "area": "VARCHAR", "tipo": "VARCHAR", "publicado": "VARCHAR"}, "fonte, ano, valor DESC")

    copias = gravar_copias()
    fichas = gravar_fichas()

    anos = sorted({r["ano"] for r in pagamentos})
    resumo = {
        "fonte": FONTE, "ano": ano_fechado, "anos": anos,
        "pagamentos": f"{URL}/emendas-pagamentos.parquet", "textos": f"{URL}/emendas-textos.parquet",
        "copias": copias,
        "fichas": fichas,
        "total": round(sum(por_tipo.values())),
        "tipos": {k: round(v) for k, v in sorted(por_tipo.items(), key=lambda x: -x[1])},
        "autores": [[a, round(v)] for a, v in sorted(por_autor.items(), key=lambda x: -x[1])[:10]],
        "entidades": [{"codigo": k, "nome": e["nome"], "lugar": e["lugar"], "valor": round(e["valor"]), "autor": e["autores"].most_common(1)[0][0]}
                      for k, e in sorted(entidades.items(), key=lambda x: -x[1]["valor"])[:10]],
        "nomes": sorted({r["autor"] for r in pagamentos}),   # para a busca reconhecer um parlamentar
        "panorama": panorama(PASTA / "emendas-pagamentos.parquet", ano_fechado),
    }
    conferir_json(resumo, REFERENCIA_RESUMO.name)
    contatos.conferir_json(resumo, REFERENCIA_RESUMO.name)
    for alvo in (SAIDA_RESUMO, REFERENCIA_RESUMO):
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_text(json.dumps(resumo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    parados = [r for r in textos if r["situacao"]]
    print(f"planos de emenda Pix não liberados: {len(parados)} de {sum(situacoes.values())}, R$ {sum(r['valor'] for r in parados) / 1e9:.1f} bi")
    sem_cidade = sum(1 for r in pagamentos if r["municipio"] and not r["ibge"])
    print(f"{len(pagamentos)} pagamentos ({anos[0]}–{anos[-1]}), {len(textos)} textos; {ano_fechado}: R$ {resumo['total'] / 1e9:.1f} bi; "
          f"{len(resumo['nomes'])} autores; {sem_cidade} pagamentos sem cidade reconhecida")
    print(f"saúde do Banco do Brasil: R$ {trocado / 1e9:.1f} bi com a cidade da CGU ou do FNS, "
          f"R$ {parado / 1e9:.1f} bi ainda sem cidade (bancada e o que o FNS não cobre)")
    for f in ("emendas-pagamentos.parquet", "emendas-textos.parquet"):
        print(f"saída: data/publico/{f} ({(PASTA / f).stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
