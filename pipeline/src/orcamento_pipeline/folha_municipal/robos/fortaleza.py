"""Robô dos portais próprios de Fortaleza (CE): Prefeitura (dados abertos) e Câmara Municipal.

Prefeitura — dados.fortaleza.ce.gov.br (CKAN), conjunto "servidores": um CSV por mês ("relacao_AAAAMM.csv", latin-1,
";", ~22 MB) com ano, mês, órgão, nome, vínculo, datas, situação, cargo, CBO, proventos, descontos e líquido. Não traz
CPF. A lista dos arquivos vem de `api/3/action/package_show?id=servidores`. O robô lê cada mês em fluxo e guarda só as
linhas com cargo de mandato (PREFEITO, VICE PREFEITO; "EX-PREFEITO" e "EX-VEREADOR" são pensões e ficam fora).

Câmara — portaltransparencia.cmfor.ce.gov.br é um app React que lê a API api.cmfor.ce.gov.br/transparencia:
- `GET .../servidores/ultimo-periodo` → {"ano", "mes"};
- `GET .../servidores?ano=&mes=&page=&pageSize=` → a lista do mês (nome, cargo, categoria, CPF mascarado), sem valores;
- `GET .../servidores/<ano>/<mes>/<hash>` → proventos e descontos de uma pessoa. O hash é o que o próprio site monta:
  md5(CPF mascarado com zeros à esquerda + nome). O CPF mascarado só entra nessa conta: nunca é guardado nem mostrado.
A API tem os meses desde 2023 (antes disso, "anos anteriores", noutro formato). Bruto = soma dos proventos; líquido =
bruto menos os descontos. Sem captcha nem login nas duas.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import urllib.parse
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato

EMPRESAS = ("fortaleza",)
CKAN = "https://dados.fortaleza.ce.gov.br/api/3/action/package_show?id=servidores"
API_CAMARA = "https://api.cmfor.ce.gov.br/transparencia/transparencia/servidores"
POR_PAGINA = 500
DE_PREFEITURA = ("prefeito", "vice-prefeito")


def _num(s) -> float | None:
    if isinstance(s, (int, float)):
        return float(s)
    s = str(s or "").replace("R$", "").strip().replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


class Cliente(Http):
    def json(self, url: str):
        st, corpo = self.chamar(url)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return json.loads(corpo)

    def texto(self, url: str) -> str:
        st, corpo = self.chamar(url, cabecalhos={"Accept": "text/csv,*/*"})
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        try:
            return corpo.decode("utf-8")
        except UnicodeDecodeError:
            return corpo.decode("latin-1")


def _linha(orgao: dict, m: str, nome: str, cargo: str, comp: str, bruto, liquido, situacao: str,
           fonte: str) -> Linha:
    return Linha(ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                 municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="fortaleza", mandato=m, nome=nome,
                 cargo=cargo, competencia=comp, bruto=bruto, liquido=liquido, situacao=situacao, fonte=fonte,
                 coletado_em=date.today().isoformat())


# --- Prefeitura: CSV mensal do CKAN ---

def arquivos_mensais(pacote: dict) -> dict[str, str]:
    """{"AAAA-MM": url} dos CSVs do conjunto (pelo nome do arquivo, relacao_AAAAMM.csv)."""
    out = {}
    for r in (pacote.get("result") or {}).get("resources") or []:
        m = re.search(r"(20\d{2})(\d{2})\.csv$", str(r.get("url") or ""), re.I)
        if m and 1 <= int(m.group(2)) <= 12:
            out[f"{m.group(1)}-{m.group(2)}"] = r["url"]
    return out


def ler_csv_mensal(texto: str, comp: str) -> list[tuple[str, str, str, float | None, float | None]]:
    """[(nome, cargo, situação, proventos, líquido)] dos cargos de prefeito e vice no CSV de um mês."""
    leitor = csv.reader(io.StringIO(texto), delimiter=";")
    cab = [re.sub(r"^\d+\s*-\s*", "", c.strip()).upper() for c in next(leitor, [])]
    try:
        i = {k: cab.index(k) for k in ("SERVIDOR", "CARGO", "PROVENTOS", "LIQUIDO")}
    except ValueError as e:
        raise SemConsulta(f"o CSV de {comp} mudou de colunas: {cab[:20]}") from e
    i_sit = cab.index("SITUACAO FUNCIONAL") if "SITUACAO FUNCIONAL" in cab else None
    out = []
    for r in leitor:
        if len(r) <= max(i.values()):
            continue
        cargo = r[i["CARGO"]].strip()
        if mandato(cargo) not in DE_PREFEITURA:
            continue
        out.append((r[i["SERVIDOR"]].strip(), cargo, r[i_sit].strip() if i_sit is not None else "",
                    _num(r[i["PROVENTOS"]]), _num(r[i["LIQUIDO"]])))
    return out


def coletar_prefeitura(orgao: dict, meses: int, c: Cliente) -> tuple[list[Linha], dict]:
    arquivos = arquivos_mensais(c.json(CKAN))
    if not arquivos:
        raise SemConsulta("o conjunto 'servidores' do dados.fortaleza.ce.gov.br não tem CSV mensal")
    out, publicados = [], []
    for comp in sorted(arquivos, reverse=True):
        if len(publicados) >= meses:
            break
        achou = False
        for nome, cargo, sit, bruto, liq in ler_csv_mensal(c.texto(arquivos[comp]), comp):
            out.append(_linha(orgao, mandato(cargo), nome, cargo, comp, bruto, liq, sit, arquivos[comp]))
            achou = True
        if achou:
            publicados.append(comp)
    if not publicados:
        raise SemConsulta("nenhum mês do CSV de servidores com prefeito ou vice-prefeito")
    return out, {"consulta": CKAN, "ultimo_mes": publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted({x.cargo for x in out}))}


# --- Câmara: API do portal ---

def hash_servidor(cpf_mascarado: str, nome: str) -> str:
    """O identificador que o site usa no link de detalhe: md5(CPF mascarado com zeros à esquerda + nome)."""
    return hashlib.md5((str(cpf_mascarado or "").rjust(11, "0") + str(nome or "")).encode()).hexdigest()


def valores(detalhe: dict) -> tuple[float | None, float | None]:
    prov = [_num(p.get("valor")) or 0.0 for p in detalhe.get("proventos") or []]
    desc = [_num(p.get("valor")) or 0.0 for p in detalhe.get("descontos") or []]
    if not prov:
        return None, None
    bruto = round(sum(prov), 2)
    return bruto, round(bruto - sum(desc), 2)


def _mes_anterior(ano: int, mes: int) -> tuple[int, int]:
    return (ano - 1, 12) if mes == 1 else (ano, mes - 1)


def coletar_camara(orgao: dict, meses: int, c: Cliente) -> tuple[list[Linha], dict]:
    ult = c.json(API_CAMARA + "/ultimo-periodo") or {}
    if not ult.get("ano") or not ult.get("mes"):
        raise SemConsulta("a API da Câmara não informou o último período")
    ano, mes = int(ult["ano"]), int(ult["mes"])
    out, publicados, vazios = [], [], 0
    while len(publicados) < meses and ano >= 2023 and vazios < 3:
        comp = f"{ano}-{mes:02d}"
        vereadores, pagina = [], 1
        while True:
            q = urllib.parse.urlencode({"ano": ano, "mes": mes, "page": pagina, "pageSize": POR_PAGINA})
            r = c.json(f"{API_CAMARA}?{q}")
            dados = r.get("data") or []
            vereadores += [x for x in dados if mandato(str(x.get("cargo") or "")) == "vereador"]
            pag = r.get("pagination") or {}
            if not dados or pagina >= int(pag.get("pageCount") or 0):
                break
            pagina += 1
        vistos = set()
        for x in vereadores:
            nome = str(x.get("nome") or "").strip()
            h = hash_servidor(x.get("cpf"), x.get("nome"))
            if h in vistos:
                continue
            vistos.add(h)
            d = c.json(f"{API_CAMARA}/{ano}/{mes}/{h}") or {}
            bruto, liq = valores(d)
            cargo = str(x.get("cargo") or "").strip()
            out.append(_linha(orgao, "vereador", nome, cargo, comp, bruto, liq, str(x.get("categoria") or ""),
                              f"{API_CAMARA}?ano={ano}&mes={mes}"))
        if vereadores:
            publicados.append(comp)
            vazios = 0
        else:
            vazios += 1
        ano, mes = _mes_anterior(ano, mes)
    if not publicados:
        raise SemConsulta("a lista de servidores da Câmara não tem vereadores nos últimos meses")
    return out, {"consulta": API_CAMARA, "ultimo_mes": publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted({x.cargo for x in out}))}


def coletar(orgao: dict, meses: int, c: Cliente | None = None) -> tuple[list[Linha], dict]:
    c = c or Cliente(pausa=0.4, tempo=180)
    if orgao.get("orgao") == "prefeitura":
        return coletar_prefeitura(orgao, meses, c)
    return coletar_camara(orgao, meses, c)
