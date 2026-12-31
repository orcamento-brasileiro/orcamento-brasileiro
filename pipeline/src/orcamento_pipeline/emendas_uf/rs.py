"""Emendas dos deputados estaduais do Rio Grande do Sul.

O portal da transparência mostra um painel Power BI embutido, sem link público. A própria página pede, sem login, um
passe temporário (EmbedToken) em /umbraco/Surface/PowerBI/Report e o painel consulta os dados com ele; aqui é igual.
Duas tabelas, ligadas pela "Chave":
- vwEmendasParlamentares: uma linha por emenda, com o deputado, a cidade e o valor indicado;
- vwEmendasParlamentaresTrans2: os lançamentos de cada emenda. O pago é a soma de "Valor Pago" com os estornos
  ("E/PAG", que já vêm negativos), até hoje, pelo ano da emenda.
O código de município do painel é do estado, não do IBGE: a cidade vai pelo nome. As colunas do credor (nome e
documento) existem no painel e não são pedidas.
"""

from __future__ import annotations

import base64
import gzip
import json
import re
import time
import urllib.parse
import urllib.request
from collections import defaultdict

from .. import emendas_estaduais as ee
from ..cidade_no_texto import _nomes, cidade_no_texto, limpo
from ..fontes import CONTEXTO_TLS
from ..powerbi import ler_dsr

META = {"nome": "Rio Grande do Sul", "fonte": "Portal da Transparência do Rio Grande do Sul, painel de emendas parlamentares estaduais",
        "url": "https://www.transparencia.rs.gov.br/emendas-parlamentares/emendas-parlamentares-estaduais/dados/", "pago": True, "pix": False}
NOTA = "O pago é o total até hoje das emendas de cada ano, já descontado o que foi estornado."
APELIDOS: dict[str, str] = {}
GRAFIAS = {"Issur Koch": "Professor Issur Koch"}      # o mesmo suplente, com dois nomes no painel

PORTAL = "https://www.transparencia.rs.gov.br/umbraco/Surface/PowerBI/Report"
ESPACO, RELATORIO = "48138f86-653d-4a67-98d5-4cf00cdbcf4a", "a3378ba6-ece3-4d53-80da-f255cf398cba"
EMENDAS = ["Chave", "Ano", "Emenda", "Deputado", "Municipio", "NomeProjeto", "Subtitulo", "Produto", "Valor"]
PAGOS = ["Chave", "TipoTransacaoDesc", "CodModalidade", "Funcao"]


class Painel:
    """O painel embutido: o passe da página e as consultas com ele."""

    def __init__(self) -> None:
        corpo = urllib.parse.urlencode({"workspaceId": ESPACO, "reportId": RELATORIO}).encode()
        d = json.loads(self._abrir(PORTAL, corpo, {}))
        self.passe = d["Token"]
        cfg = urllib.parse.parse_qs(urllib.parse.urlparse(d["EmbedUrl"]).query)["config"][0]
        self.host = json.loads(base64.b64decode(cfg + "=" * (-len(cfg) % 4)))["clusterUrl"].rstrip("/")
        self.modelo = self.pedir(f"/explore/reports/{RELATORIO}/modelsAndExploration?preferReadOnlySession=true")["models"][0]["id"]

    @staticmethod
    def _abrir(url: str, dados: bytes | None, cab: dict) -> bytes:
        pedido = urllib.request.Request(url, data=dados, headers={"User-Agent": ee.UA, **cab})
        for tentativa in range(3):
            try:
                with urllib.request.urlopen(pedido, timeout=120, context=CONTEXTO_TLS) as r:
                    b = r.read()
                return gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b
            except Exception:
                if tentativa == 2:
                    raise
                time.sleep(5 * (tentativa + 1))
        raise RuntimeError("inalcançável")

    def pedir(self, caminho: str, corpo: dict | None = None) -> dict:
        dados = json.dumps(corpo).encode() if corpo is not None else None
        return json.loads(self._abrir(self.host + caminho, dados, {
            "Authorization": f"EmbedToken {self.passe}", "Content-Type": "application/json", "Accept-Encoding": "gzip"}))

    def consultar(self, tabela: str, colunas: list[str], soma: str | None = None) -> list[dict]:
        """As linhas distintas das colunas e, com "soma", o total dessa coluna em cada uma (linhas iguais não se perdem)."""
        def col(c: str) -> dict:
            return {"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": c}}
        sel = [{**col(c), "Name": f"t.{c}"} for c in colunas]
        if soma:
            sel.append({"Aggregation": {"Expression": col(soma), "Function": 0}, "Name": "soma"})
        linhas: list[list] = []
        reinicio = None
        while True:
            janela: dict = {"Count": 30000, **({"RestartTokens": reinicio} if reinicio else {})}
            d = self.pedir("/explore/querydata?synchronous=true", {"version": "1.0.0", "modelId": self.modelo, "queries": [{"Query": {
                "Commands": [{"SemanticQueryDataShapeCommand": {
                    "Query": {"Version": 2, "From": [{"Name": "t", "Entity": tabela, "Type": 0}], "Select": sel},
                    "Binding": {"Primary": {"Groupings": [{"Projections": list(range(len(sel)))}]},
                                "DataReduction": {"DataVolume": 3, "Primary": {"Window": janela}}, "Version": 1}}}]}}]})
            ds = d["results"][0]["result"]["data"]["dsr"]["DS"][0]
            linhas += ler_dsr(ds)
            reinicio = ds.get("RT")
            if not reinicio:
                return [dict(zip([*colunas, *(["soma"] if soma else [])], l)) for l in linhas]


def cidade(r: dict, ibge_de) -> int | None:
    """Pela coluna; quando vem vazia (parte de 2023), pelo projeto ("Emenda Parlamentar 2023 de Nao-me-toque"), pelo fim do
    subtítulo ("Ep 1000 - Agricultura Familiar - Tunas") ou pelo texto. "Em Definicao" e "Litoral" ficam sem cidade."""
    if (r.get("Municipio") or "").strip():
        return None if r["Municipio"] in ("Em Definicao", "Litoral") else ibge_de(r["Municipio"], "RS")
    if m := re.fullmatch(r"Emenda Parlamentar 20\d\d de (.+)", (r.get("NomeProjeto") or "").strip()):
        return ibge_de(m.group(1), "RS")
    fim = limpo((r.get("Subtitulo") or "").rsplit(" - ", 1)[-1])
    return _nomes("RS")[0].get(fim) or cidade_no_texto(r.get("Subtitulo") or "", "RS") or cidade_no_texto(r.get("NomeProjeto") or "", "RS")


def grupo(modalidade: int | None, produto: str) -> int:
    """40 e 41, prefeitura; 50, entidades; o resto (compra do próprio estado, consórcios), estado. Sem nenhum lançamento
    ainda (nada pago), vale o que a emenda diz que entrega."""
    if modalidade is None:
        return 0 if produto.lower().startswith("munic") else 1 if produto.lower().startswith("entidade") else 2
    return 0 if modalidade in (40, 41) else 1 if modalidade == 50 else 2


def ler(forcar: bool, ibge_de) -> list[ee.Linha]:
    pasta = ee.PASTA / "RS"
    if forcar or not (pasta / "emendas.json").exists() or not (pasta / "pagos.json").exists():
        p = Painel()
        ee.guardar_json(p.consultar("vwEmendasParlamentares", EMENDAS), pasta / "emendas.json")
        ee.guardar_json([r for r in p.consultar("vwEmendasParlamentaresTrans2", PAGOS, "ValorTransacao")
                         if r["TipoTransacaoDesc"] in ("Empenhado", "Valor Pago", "E/PAG")], pasta / "pagos.json")
    pago: dict[str, float] = defaultdict(float)
    peso: dict[str, dict[tuple, float]] = defaultdict(lambda: defaultdict(float))
    for r in json.loads((pasta / "pagos.json").read_text(encoding="utf-8")):
        v = ee.num(r["soma"])
        if r["TipoTransacaoDesc"] != "Empenhado":
            pago[r["Chave"]] += v
            v *= 1000                    # a modalidade e a função de quem foi pago valem mais que as do empenho
        peso[r["Chave"]][(r["CodModalidade"], r["Funcao"])] += v
    saida = []
    for r in json.loads((pasta / "emendas.json").read_text(encoding="utf-8")):
        ano = int(r["Ano"] or 0)
        if ano < ee.PRIMEIRO_ANO:
            continue
        modos = peso.get(r["Chave"])
        modalidade, funcao = max(modos, key=modos.get) if modos else (None, None)
        autor = (r["Deputado"] or "").strip()
        autor = GRAFIAS.get(autor, autor)
        saida.append(ee.Linha("RS", ano, autor, autor.lower().startswith(("bancada", "comiss", "mesa")), cidade(r, ibge_de),
                              grupo(modalidade, r["Produto"] or ""), ee.area_sp(funcao, None), False,
                              ee.num(r["Valor"]), pago.get(r["Chave"], 0.0), str(r["Emenda"] or ""), "",
                              ee.finalidade(re.sub(r"(?i)\s*-\s*ep$|^emenda parlamentar 20\d\d de .*", "", (r["NomeProjeto"] or "").strip()))))
    return saida
