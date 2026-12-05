"""Robô dos portais próprios de Salvador (BA): Prefeitura e Câmara Municipal.

Prefeitura — transparencia.salvador.ba.gov.br é um app React que lê a API apitmptransparencia.salvador.ba.gov.br/api
(sem captcha nem login):
- `POST remuneracao/gridDetalhada?pagina=N` com {"dataInicio", "dataFim", "filtros": [{"atributo", "valor"}]}: a lista
  do período, 10 por página, com folha ("10/2026"), órgão, matrícula, nome, cargo, situação, vínculo, lotação e tipo.
  O filtro CARGO é "contém": "PREFEIT" traz prefeito, vice e os assessores do prefeito; o robô fica só com os cargos
  de mandato (comum.mandato).
- `POST remuneracao/detalhamento` com o mesmo período e o filtro MATRICULA: os valores ("totalRemuneracao" = bruto,
  "valorLiquido" = líquido; o total inclui o 13º e o terço de férias no mês em que são pagos). A resposta tem um
  campo de data de nascimento, que o robô nunca lê.
O período de um mês vai do dia 1 ao último dia, às 03:00Z (meia-noite em Salvador), como o site manda.

Câmara — cms.ba.gov.br/transparencia/recursos-humanos publica uma relação em PDF por mês ("Efetivos e cargos em
comissão"), com matrícula, nome, regime, função, admissão, lotação e total de proventos. Os vereadores não estão nela
(só os servidores e os assessores dos gabinetes), e em dezembro de 2026 a última era de dezembro de 2025. O outro
sistema do site (cmsalvador.sys.inf.br) é só financeiro. Fica sem consulta.
"""

from __future__ import annotations

import calendar
import json
import re
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato

EMPRESAS = ("salvador",)
API = "https://apitmptransparencia.salvador.ba.gov.br/api"
SITE = "https://transparencia.salvador.ba.gov.br/"
RH_CAMARA = "https://www.cms.ba.gov.br/transparencia/recursos-humanos"
DE_PREFEITURA = ("prefeito", "vice-prefeito")
MESES = {"JANEIRO": 1, "FEVEREIRO": 2, "MARCO": 3, "MARÇO": 3, "ABRIL": 4, "MAIO": 5, "JUNHO": 6, "JULHO": 7,
         "AGOSTO": 8, "SETEMBRO": 9, "OUTUBRO": 10, "NOVEMBRO": 11, "DEZEMBRO": 12}


def _num(s) -> float | None:
    s = str(s if s is not None else "").replace("R$", "").strip().replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


class Cliente(Http):
    def post(self, caminho: str, corpo: dict):
        st, r = self.chamar(API + caminho, corpo, {"Origin": SITE.rstrip("/"), "Referer": SITE})
        if st >= 400:
            raise ConnectionError(f"{caminho}: {st}")
        return json.loads(r)

    def pagina(self, url: str) -> str:
        st, r = self.chamar(url, cabecalhos={"Accept": "text/html"})
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return r.decode("utf-8", "replace")


def periodo(ano: int, mes: int) -> dict:
    fim = calendar.monthrange(ano, mes)[1]
    return {"dataInicio": f"{ano}-{mes:02d}-01T03:00:00.000Z", "dataFim": f"{ano}-{mes:02d}-{fim:02d}T03:00:00.000Z"}


def _meses_para_tras(hoje: date, n: int):
    ano, mes = hoje.year, hoje.month
    for _ in range(n):
        yield ano, mes
        ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)


def coletar_prefeitura(orgao: dict, meses: int, c: Cliente, hoje: date | None = None) -> tuple[list[Linha], dict]:
    out, publicados = [], []
    for ano, mes in _meses_para_tras(hoje or date.today(), meses + 4):  # o mês corrente ainda pode estar vazio
        if len(publicados) >= meses:
            break
        per, folha, comp = periodo(ano, mes), f"{mes:02d}/{ano}", f"{ano}-{mes:02d}"
        achados, pagina = [], 1
        while True:
            r = c.post(f"/remuneracao/gridDetalhada?pagina={pagina}",
                       per | {"filtros": [{"atributo": "CARGO", "valor": "PREFEIT"}]})
            dados = r.get("dados") or []
            achados += [x for x in dados if mandato(str(x.get("cargo") or "")) in DE_PREFEITURA
                        and str(x.get("folha") or folha) == folha]
            pag = r.get("paginacao") or {}
            if not dados or pagina >= int(pag.get("paginas") or 0):
                break
            pagina += 1
        vistos = set()
        for x in achados:
            mat = str(x.get("matricula") or "").strip()
            if not mat or mat in vistos:
                continue
            vistos.add(mat)
            d = c.post("/remuneracao/detalhamento", per | {"filtros": [{"atributo": "MATRICULA", "valor": mat}]})
            rem = d.get("infoRemuneracao") or {}
            cargo = str(x.get("cargo") or "").strip()
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                orgao=orgao["orgao"], empresa="salvador", mandato=mandato(cargo), nome=str(x.get("nome") or "").strip(),
                cargo=cargo, competencia=comp, bruto=_num(rem.get("totalRemuneracao")),
                liquido=_num(rem.get("valorLiquido")), situacao=str(x.get("situacao") or "").strip(),
                fonte=SITE + "#/RemuneracaoDadosFuncionais", coletado_em=date.today().isoformat()))
        if vistos:
            publicados.append(comp)
    if not publicados:
        raise SemConsulta("a consulta de remunerações não tem prefeito nem vice-prefeito nos últimos meses")
    return out, {"consulta": API + "/remuneracao/gridDetalhada", "ultimo_mes": publicados[0],
                 "meses_publicados": len(publicados), "cargos": "; ".join(sorted({x.cargo for x in out}))}


def ultima_relacao_camara(html: str) -> str:
    """O mês ("AAAA-MM") da relação de servidores mais nova da página de RH da Câmara, ou ""."""
    meses = []
    for nome, mes, ano in re.findall(r"UPLOADS/RH/([^\"']*?(JANEIRO|FEVEREIRO|MAR[CÇ]O|ABRIL|MAIO|JUNHO|JULHO|"
                                     r"AGOSTO|SETEMBRO|OUTUBRO|NOVEMBRO|DEZEMBRO)[^\"']*?(20\d\d)[^\"']*)",
                                     html.upper()):
        if "ESTAGI" not in nome:
            meses.append(f"{ano}-{MESES[mes]:02d}")
    return max(meses, default="")


def coletar(orgao: dict, meses: int, c: Cliente | None = None) -> tuple[list[Linha], dict]:
    c = c or Cliente(pausa=0.3, tempo=90)
    if orgao.get("orgao") == "prefeitura":
        return coletar_prefeitura(orgao, meses, c)
    try:
        ultima = ultima_relacao_camara(c.pagina(RH_CAMARA))
    except ConnectionError:
        ultima = ""
    raise SemConsulta("a Câmara publica só uma relação mensal em PDF de efetivos e comissionados, sem os vereadores"
                      + (f" (a última é de {ultima})" if ultima else ""))
