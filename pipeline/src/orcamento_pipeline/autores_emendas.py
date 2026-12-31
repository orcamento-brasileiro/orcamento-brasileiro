"""Quem é quem no Congresso desde 2011: liga o autor que a CGU escreve numa emenda à pessoa certa.

Usado pela página de cada político (politicos.py) e pelo MCP (mcp_emendas.py), para os dois darem o mesmo número. A
lista de deputados e senadores fica em pipeline/referencia/congresso-desde-2011.json; `uv run mcp-emendas --cadastro` a
refaz, a cada legislatura nova.

A CGU identifica o autor pelo nome, e o nome sozinho engana dos dois lados:
- A mesma pessoa aparece com nomes diferentes ("Paulinho da Forca" e "Paulo Pereira da Silva"). A Câmara dá o mesmo
  número aos dois, e aqui eles são uma pessoa só.
- Pessoas diferentes têm o mesmo nome (Mariana Carvalho, de Rondônia, e Mariana Carvalho, do Maranhão). O número da
  emenda tem 12 dígitos (o ano, 4 do autor e a sequência), e os 4 do autor separam uma da outra: cada código vai para
  quem estava no Congresso quando a emenda foi feita.

Só as emendas Individual e Pix são de uma pessoa. As de bancada, comissão e relator são de um grupo.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import urllib.request
from collections import Counter, defaultdict
from dataclasses import dataclass, field

import duckdb

from . import cidades as c
from .emendas_mapa import chave
from .politicos import nome_proprio

CADASTRO = c.RAIZ / "pipeline" / "referencia" / "congresso-desde-2011.json"
UA = {"User-Agent": "orcamento-brasileiro (github.com/orcamento-brasileiro/orcamento-brasileiro)", "Accept": "application/json"}
LEGISLATURAS = (54, 55, 56, 57)     # 2011–2015 a 2023–2027; a 58 começa em fevereiro de 2027: acrescentar e rodar --cadastro
SEM_NOME = "Sem Informação"         # como nome_autor() deixa o "autor" que a CGU não informa

# Os partidos que a Câmara e o Senado escrevem em maiúsculas ou abreviam, como no site (NOME_PARTIDO, em site/src/lib/politicos.ts).
PARTIDO = {"REPUBLICANOS": "Republicanos", "SOLIDARIEDADE": "Solidariedade", "UNIÃO": "União", "CIDADANIA": "Cidadania", "AVANTE": "Avante", "NOVO": "Novo",
           "PATRIOTA": "Patriota", "PODE": "Podemos", "PODEMOS": "Podemos", "REDE": "Rede", "AGIR": "Agir", "MOBILIZA": "Mobiliza"}

# O nome da CGU que não está no cadastro, conferido pelo nome civil na Câmara e no Senado (31/12/2026).
OUTRO_NOME = {
    "Joao Cury Neto": "camara-230957", "Ribamar Antonio da Silva": "camara-175765", "Rafael Bento": "camara-233594",
    "Marcivania Flexa": "camara-160641", "Joao Bosco da Costa": "camara-74052", "Manuela Davila": "camara-141492",
    "Nelsinho Trad Filho": "senado-5985", "Luiz do Carmo": "senado-5585",
}
# Dois Pedro Chaves no Congresso ao mesmo tempo: o deputado de Goiás e o senador de Mato Grosso do Sul. Os códigos vêm dos
# outros nomes deles na CGU ("Pedro Pinheiro Chaves" e "Pedro Chaves dos Santos Filho").
CODIGO_DE = {("Pedro Chaves", "3672"): "camara-74812", ("Pedro Chaves", "3843"): "senado-5116"}


def legislatura(ano: int) -> int:
    """A legislatura de um ano (a posse é em fevereiro; janeiro conta como o ano novo)."""
    return 54 + (ano - 2011) // 4


@dataclass
class Pessoa:
    ids: list[str]
    nome: str
    uf: str | None
    nomes: set[str] = field(default_factory=set)
    camara: set[int] = field(default_factory=set)              # legislaturas
    senado: list[list[str]] = field(default_factory=list)      # exercícios: [de, até ou ""]
    partido: str | None = None
    pagina: str | None = None
    busca: set[str] = field(default_factory=set)               # nome de urna e nome completo

    def no_senado(self, ano: int) -> int:
        """Dias como senador entre fevereiro e dezembro do ano (o mandato antigo acaba em 31 de janeiro)."""
        de, ate = dt.date(ano, 2, 1), dt.date(ano, 12, 31)
        return sum(max(0, (min(ate, dt.date.fromisoformat(b) if b else ate) - max(de, dt.date.fromisoformat(a))).days) for a, b in self.senado)

    def casa_no_ano(self, ano: int) -> str | None:
        dias, camara = self.no_senado(ano), legislatura(ano) in self.camara
        if dias and (not camara or dias > 180):
            return "S"
        return "C" if camara else None

    def casa(self, anos: list[int]) -> str | list | None:
        """A Casa de cada ano. No ano em que a pessoa não estava no Congresso, vale a última em que esteve."""
        por_ano = {a: self.casa_no_ano(a) for a in range(2011, anos[-1] + 1)}
        conhecidas = [v for v in por_ano.values() if v]
        if not conhecidas:
            return None
        atual, saida = conhecidas[0], []
        for a, v in por_ano.items():
            atual = v or atual
            if a >= anos[0] and (not saida or saida[-1][1] != atual):
                saida.append([a, atual])
        return saida[0][1] if len(saida) == 1 else saida


def partido(sigla: str | None) -> str | None:
    if sigla and re.fullmatch(r"s/ ?partido", sigla, re.I):
        return "sem partido"
    return PARTIDO.get(sigla or "", sigla)


def lista(x) -> list:
    return x if isinstance(x, list) else [x] if x else []


def baixar_json(url: str) -> dict:
    for tentativa in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return json.load(r)
        except OSError:
            if tentativa == 3:
                raise
    raise AssertionError


def baixar_cadastro() -> dict:
    """Deputados e senadores desde 2011: o número de cada um, os nomes que já usou e quando esteve em cada Casa."""
    pessoas: dict[str, dict] = {}
    for leg in LEGISLATURAS:
        url = f"https://dadosabertos.camara.leg.br/api/v2/deputados?idLegislatura={leg}&itens=100"
        while url:
            doc = baixar_json(url)
            for d in doc["dados"]:
                p = pessoas.setdefault(f"camara-{d['id']}", {"nome": "", "uf": "", "nomes": [], "camara": [], "senado": []})
                p["nome"], p["uf"] = nome_proprio(d["nome"], pessoa=True), d["siglaUf"]     # fica o mais recente
                p["nomes"] = sorted({*p["nomes"], p["nome"]})
                p["camara"] = sorted({*p["camara"], leg})
            url = next((x["href"] for x in doc["links"] if x["rel"] == "next"), None)
        raiz = baixar_json(f"https://legis.senado.leg.br/dadosabertos/senador/lista/legislatura/{leg}.json")
        for s in lista(raiz["ListaParlamentarLegislatura"]["Parlamentares"]["Parlamentar"]):
            i, mandatos = s["IdentificacaoParlamentar"], lista((s.get("Mandatos") or {}).get("Mandato"))
            # A lista traz também os suplentes que nunca assumiram: só entra quem exerceu o mandato.
            exercicios = [[e["DataInicio"], e.get("DataFim") or ""] for m in mandatos for e in lista((m.get("Exercicios") or {}).get("Exercicio"))]
            if not exercicios:
                continue
            p = pessoas.setdefault(f"senado-{i['CodigoParlamentar']}", {"nome": "", "uf": "", "nomes": [], "camara": [], "senado": []})
            p["nome"] = i["NomeParlamentar"]
            p["uf"] = next((m["UfParlamentar"] for m in mandatos if m.get("UfParlamentar")), i.get("UfParlamentar") or "")
            p["nomes"] = sorted({*p["nomes"], i["NomeParlamentar"], i.get("NomeCompletoParlamentar") or i["NomeParlamentar"]})
            p["senado"] = sorted({tuple(x) for x in [*p["senado"], *exercicios]})
    return {"fonte": "Dados abertos da Câmara dos Deputados e do Senado Federal", "legislaturas": list(LEGISLATURAS),
            "gerado": dt.date.today().isoformat(), "pessoas": dict(sorted(pessoas.items()))}


def juntar(cadastro: dict, politicos: list[dict]) -> list[Pessoa]:
    """Uma Pessoa para cada deputado ou senador. Quem passou pelas duas Casas tem um número em cada uma: é a mesma pessoa
    quando o nome e o estado são os mesmos, ou quando o site já ligou as duas páginas. Dentro da mesma Casa, número
    diferente é pessoa diferente, mesmo com nome e estado iguais (Átila Lira, pai e filho)."""
    por_id = {i: Pessoa([i], d["nome"], d["uf"] or None, set(d["nomes"]), set(d["camara"]), [list(x) for x in d["senado"]])
              for i, d in cadastro["pessoas"].items()}
    de_politicos = {p["chave"]: p for p in politicos if p["casa"] in ("camara", "senado")}
    for k, p in de_politicos.items():     # quem assumiu depois da última carga do cadastro
        por_id.setdefault(k, Pessoa([k], p["nome"], p["uf"], {p["nome"]}, {legislatura(int(a)) for a in p["anos"]} if p["casa"] == "camara" else set(),
                                    [[f"{min(p['anos'])}-02-01", ""]] if p["casa"] == "senado" else []))
    pares = [(k, o["chave"]) for k, p in de_politicos.items() for o in p["outros"] if o["chave"] in por_id]
    nome_uf = defaultdict(set)
    for i, p in por_id.items():
        for n in p.nomes:
            nome_uf[(chave(n), p.uf)].add(i)
    for ids in nome_uf.values():
        casas = Counter(i.split("-")[0] for i in ids)
        if casas == {"camara": 1, "senado": 1}:
            pares.append(tuple(sorted(ids)))
    for a, b in pares:
        pa, pb = por_id[a], por_id[b]
        if pa is pb:
            continue
        recente = max(pa, pb, key=lambda p: max([dt.date(2011 + 4 * (max(p.camara) - 54), 2, 1).isoformat()] if p.camara else [x[0] for x in p.senado]))
        pa.ids += pb.ids
        pa.nome, pa.uf = recente.nome, recente.uf
        pa.nomes |= pb.nomes
        pa.camara |= pb.camara
        pa.senado += pb.senado
        for i in pb.ids:
            por_id[i] = pa
    pessoas = list({id(p): p for p in por_id.values()}.values())
    for p in pessoas:
        paginas = [de_politicos[i] for i in p.ids if i in de_politicos]
        for q in paginas:
            t = q["tse"] or {}
            p.busca |= {n for n in (q["nome"], t.get("urna"), t.get("completo")) if n}
        q = next((x for x in paginas if x["atual"]), paginas[0] if paginas else None)
        if q:
            # Quem hoje está num cargo estadual tem a página do cargo de agora; a do Congresso aponta para ela.
            agora = q if q["atual"] else next((o for o in q["outros"] if o["atual"]), q)
            p.nome, p.partido = q["nome"], partido(q["partido"])
            p.pagina = f"/politicos/{q['uf'].lower()}/{agora['slug']}"
    return pessoas


def atribuir(codigos: list[tuple[str, str | None, int | None, int | None]], pessoas: list[Pessoa]) -> tuple[dict, list[str]]:
    """{(autor, código): Pessoa ou None}, e os avisos. `codigos` são (autor, código do autor, primeiro e último ano das
    emendas dele); o código é None nos pagamentos que a CGU publica sem o número da emenda."""
    por_nome, por_id = defaultdict(list), {i: p for p in pessoas for i in p.ids}
    for p in pessoas:
        for n in {chave(n) for n in p.nomes}:
            por_nome[n].append(p)
    avisos, saida, novas = [], {}, {}
    for autor, cod, de, ate in codigos:
        if autor == SEM_NOME:
            saida[(autor, cod)] = None
            continue
        fixo = CODIGO_DE.get((autor, cod)) or OUTRO_NOME.get(autor)
        achados = [por_id[fixo]] if fixo in por_id else por_nome.get(chave(autor), [])
        if len(achados) > 1:
            # Homônimos: a emenda do orçamento de um ano é feita no ano anterior, por quem estava no Congresso.
            def anos_no_cargo(p: Pessoa) -> int:
                return sum(p.casa_no_ano(a - 1) is not None for a in range(de, ate + 1)) if cod else 0
            pontos = sorted(((anos_no_cargo(p), i) for i, p in enumerate(achados)), reverse=True)
            if pontos[0][0] == pontos[1][0]:
                if cod:
                    avisos.append(f"{autor} ({cod}): há mais de uma pessoa com este nome e o código não separa; fica sem dono")
                saida[(autor, cod)] = None
                continue
            achados = [achados[pontos[0][1]]]
        if not achados:
            if autor not in novas:
                novas[autor] = Pessoa([], autor, None, {autor})
                pessoas.append(novas[autor])
                avisos.append(f"{autor}: fora do cadastro (rode com --cadastro); entra sem Casa e sem estado")
            achados = [novas[autor]]
        saida[(autor, cod)] = achados[0]
    return saida, avisos


def separar_autores(con: duckdb.DuckDBPyConnection, origem: str, destino: str) -> list[tuple[str, str | None, int | None, int | None]]:
    """Cria a tabela `destino` com as emendas Individual e Pix de `origem` e duas colunas a mais, tiradas do número da
    emenda: cod (o código do autor) e feita (o ano do orçamento). Devolve os autores, como atribuir() os recebe."""
    con.execute(rf"""CREATE OR REPLACE TABLE {destino} AS SELECT *, CASE WHEN regexp_matches(emenda, '^\d{{12}}$') THEN emenda[5:8] END AS cod,
        CASE WHEN regexp_matches(emenda, '^\d{{12}}$') THEN CAST(emenda[1:4] AS INTEGER) END AS feita FROM {origem} WHERE tipo IN ('Individual', 'Pix')""")
    return con.execute(f"SELECT autor, cod, min(feita), max(feita) FROM {destino} GROUP BY ALL ORDER BY autor, cod").fetchall()
