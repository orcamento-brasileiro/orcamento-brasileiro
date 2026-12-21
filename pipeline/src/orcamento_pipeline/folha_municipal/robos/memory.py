"""Robô da Memory (Portal LAI, ilai.memory.com.br): 220 prefeituras e Câmaras, todas de Minas Gerais, no PNTP 2026.

Como a página faz, sem captcha nem login:
1. Cada órgão tem um código ("tenant", ex.: 97R635) e um número de entidade (1 = prefeitura, 2 = Câmara). O link de
   entrada é `ilai.memory.com.br/#/entidades/login/<código>/<entidade>` ou `/#/<código>/<entidade>/share?...`.
   O link do PNTP às vezes já o traz; quando não traz (`#/public/inicio`), ele está no site do órgão, que aponta
   para o portal. Se nem o site traz, `api.memory.com.br/lai-prod/lai/portal/all/entidades` (aberta, a lista que o
   portal usa para escolher o órgão) dá todos os órgãos atendidos, com o código IBGE do município (achado em
   07/12/2026: 342 órgãos). O portal grava o código em cookies (codigo_auxiliar, codigo_entidade, exercicio).
2. `api.memory.com.br/lai-prod/lai/portal/entidades` (cabeçalhos tenant-id e entidade) devolve o órgão, com o código
   IBGE do município: é como o robô confere que o código é do órgão certo (e às vezes traz o outro órgão da cidade).
3. A tela "Servidor" chama `ilai.memory.com.br/api/cronapi/odata/v2/app/query617490?funcao=<trecho>` (OData,
   paginada com $skip/$top), com os cookies do órgão e do ano: a lista de quem trabalhou no ano, com nome e cargo.
4. Os detalhes de cada pessoa chamam `query530284` com o cookie codigo_matricula: a folha de cada mês do ano
   (competência, tipo de folha, proventos, descontos, líquido).

Só são pedidas à busca palavras de cargo de mandato (comum.BUSCA_CARGOS), e só a folha de quem é eleito é aberta.
A folha do 13º salário fica de fora: a linha do mês é a remuneração mensal.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from collections import defaultdict
from datetime import date

from ..comum import BUSCA_CARGOS, ORGAOS, UA, Http, Linha, SemConsulta, ler_csv, mandato, sem_acento, ver_colunas

PORTAL = "https://ilai.memory.com.br"
ODATA = PORTAL + "/api/cronapi/odata/v2/app/"
API = "https://api.memory.com.br/lai-prod"
SERVIDORES, FOLHA = "query617490", "query530284"
FONTE = PORTAL + "/#/{codigo}/{entidade}/share?resource=public/pessoal/servidor"
EMPRESAS = ("memory",)   # valores da coluna `empresa` do orgaos.csv que este robô atende

# "memory.com.br/#/entidades/login/97NPVQ/2" ou "memory.com.br/#/99A5DE/2/share" (às vezes com "\/" no HTML)
RX_CODIGO = re.compile(r"memory\.com\.br/+#/+(?:entidades/login/+)?([0-9A-Z]{5,8})/+(\d{1,2})\b")
RX_LINK = re.compile(r"""href\s*=\s*["']([^"'#]+)["']""", re.I)
ANOS_PARA_TRAS = 3   # o ano corrente e os anteriores, até juntar os meses pedidos
# O mesmo user-agent do comum.Http, mas com os bytes em UTF-8 (como o curl e os navegadores mandam). O urllib manda
# o "ú" de "públicos" em latin-1, e a API da Memory responde 500 a isso.
UA_UTF8 = {"User-Agent": UA.encode("utf-8").decode("latin-1")}


class SemLista(Exception):
    """O portal não tem a lista de servidores do ano: a API responde 500 "No results for path: $['total']"."""


def codigos(texto: str) -> list[tuple[str, int]]:
    """Os pares (código, entidade) do portal Memory que aparecem num link ou numa página, na ordem."""
    vistos = []
    for cod, ent in RX_CODIGO.findall((texto or "").replace("\\/", "/")):
        if (cod, int(ent)) not in vistos:
            vistos.append((cod, int(ent)))
    return vistos


def tipo_entidade(e: dict) -> str | None:
    """prefeitura | camara pela descrição ("PM Alvarenga", "CM Mutum"); senão pelo número (1 e 2)."""
    d = sem_acento(e.get("descricao") or e.get("nome") or "").strip()
    if re.match(r"^(PM|PREFEITURA)\b", d):
        return "prefeitura"
    if re.match(r"^(CM|CAMARA)\b", d):
        return "camara"
    return {1: "prefeitura", 2: "camara"}.get(int(e.get("codigo_entidade") or 0))


_AGENTE = re.compile(r"^\s*AG(ENTES?)?\.?\s*POLIT(ICOS?)?\.?\s*")


def mandato_de(s: dict) -> str | None:
    """O mandato pelo cargo ("PREFEITO MUNICIPAL") ou, se o cargo for genérico ("AGENTE POLITICO"), pela classe
    ("AGENTES POLÍTICOS VICE PREFEITO")."""
    return mandato(s.get("funcao") or "") or mandato(_AGENTE.sub("", sem_acento(s.get("situacao_admissional") or "")))


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def _mes(competencia: str) -> tuple[int, int] | None:
    m = re.fullmatch(r"(\d{1,2})/(\d{4})", (competencia or "").strip())
    return (int(m.group(2)), int(m.group(1))) if m else None


def _decimo_terceiro(tipo: str) -> bool:
    return bool(re.search(r"13|DECIMO", sem_acento(tipo or "")))


class Memory:
    def __init__(self, http: Http | None = None):
        self.http = http or Http()

    # --- chamadas (os testes trocam só estas quatro) ---

    def pagina(self, url: str) -> str:
        st, corpo = self.http.chamar(url, cabecalhos=UA_UTF8 | {"Accept": "text/html,*/*"})
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return corpo.decode("utf-8", "ignore")

    def entidades(self, codigo: str, entidade: int) -> list[dict]:
        st, corpo = self.http.chamar(API + "/lai/portal/entidades",
                                     cabecalhos=UA_UTF8 | {"tenant-id": codigo, "entidade": str(entidade)})
        if st >= 400:
            return []
        dados = json.loads(corpo or b"[]")
        return dados if isinstance(dados, list) else []

    def odata(self, consulta: str, cookies: dict, filtros: dict | None = None) -> list[dict]:
        out, skip = [], 0
        cookie = "; ".join(f"{k}={v}" for k, v in cookies.items())
        while True:
            q = {"$format": "json", "$inlinecount": "allpages", "$skip": skip, "$top": 100} | (filtros or {})
            st, corpo = self.http.chamar(ODATA + consulta + "?" + urllib.parse.urlencode(q, safe="$"),
                                         cabecalhos=UA_UTF8 | {"Cookie": cookie})
            if st == 500 and b"No results for path" in corpo:
                raise SemLista(consulta)
            if st >= 400:
                raise ConnectionError(f"Memory {consulta}: {st} {corpo[:150]!r}")
            d = json.loads(corpo).get("d") or {}
            res = d.get("results") or []
            out += res
            skip += len(res)
            if not res or skip >= int(d.get("__count") or 0):
                return out

    def todas(self) -> list[dict]:
        """Todos os órgãos do portal ({codigo_auxiliar, codigo_entidade, descricao, codigo_municipio}), uma vez por
        execução."""
        global _TODAS
        if _TODAS is None:
            st, corpo = self.http.chamar(API + "/lai/portal/all/entidades", cabecalhos=UA_UTF8)
            dados = json.loads(corpo or b"[]") if st < 400 else []
            _TODAS = dados if isinstance(dados, list) else []
        return _TODAS

    # --- achar o código do órgão ---

    def candidatos(self, orgao: dict):
        """Códigos para testar, um a um: o do link; os do site do órgão (ou da página de transparência dele); os dos
        links do outro órgão da mesma cidade (a API de entidades às vezes devolve os dois órgãos)."""
        yield from codigos(orgao.get("link", ""))
        site = (orgao.get("site") or "").lstrip("@").strip()
        if site and "memory.com.br" not in site:
            if not site.startswith("http"):
                site = "https://" + site
            try:
                html = self.pagina(site)
            except (ConnectionError, ValueError):
                html = ""
            achados = codigos(html)
            if html and not achados:  # um nível adiante: a página de transparência do site
                host = urllib.parse.urlsplit(site).netloc.removeprefix("www.")
                links = [urllib.parse.urljoin(site, h) for h in RX_LINK.findall(html) if re.search(r"transpar", h, re.I)]
                for u in list(dict.fromkeys(links))[:3]:
                    if urllib.parse.urlsplit(u).netloc.endswith(host):
                        try:
                            achados = codigos(self.pagina(u))
                        except (ConnectionError, ValueError):
                            continue
                        if achados:
                            break
            yield from achados
        for o in irmaos(orgao):
            yield from codigos(o.get("link", ""))
        # Por último, a lista de todos os órgãos do portal, pelo IBGE e pelo tipo (prefeitura/Câmara).
        ibge = str(orgao.get("ibge") or "")
        for e in self.todas() if ibge else []:
            if str(e.get("codigo_municipio")) == ibge and tipo_entidade(e) == orgao.get("orgao") \
                    and e.get("codigo_auxiliar") and e.get("codigo_entidade") is not None:
                yield str(e["codigo_auxiliar"]), int(e["codigo_entidade"])

    def achar(self, orgao: dict) -> dict:
        """A entidade do órgão na API (com codigo_auxiliar e codigo_entidade), conferida pelo IBGE e pelo tipo."""
        ibge = str(orgao.get("ibge") or "")
        testados, vistos = [], set()
        for cod, ent in self.candidatos(orgao):
            if (cod, ent) in testados:
                continue
            testados.append((cod, ent))
            for e in self.entidades(cod, ent):
                k = (str(e.get("codigo_auxiliar")), e.get("codigo_entidade"))
                if k in vistos:
                    continue
                vistos.add(k)
                if (not ibge or str(e.get("codigo_municipio")) == ibge) and tipo_entidade(e) == orgao["orgao"]:
                    return e
        if not testados:
            raise SemConsulta("código do portal Memory não achado no link, no site do órgão nem na lista do portal")
        raise SemConsulta(f"códigos achados ({', '.join(f'{c}/{e}' for c, e in testados[:4])}) não são deste órgão")

    # --- ler ---

    def eleitos(self, cookies: dict) -> dict[int, dict] | None:
        """{matrícula: servidor} de quem tem cargo de mandato no ano dos cookies; None se o ano não tiver lista."""
        achados = {}
        for termo in BUSCA_CARGOS:
            try:
                lista = self.odata(SERVIDORES, cookies, {"funcao": termo})
            except SemLista:
                return None
            for s in lista:
                ver_colunas(s)   # a lista de quem trabalhou no ano (nome, função, lotação...)
                if mandato_de(s) and s.get("numero_matricula") is not None:
                    achados[s["numero_matricula"]] = s
        return achados

    def folha(self, cookies: dict, matricula) -> list[dict]:
        return self.odata(FOLHA, cookies | {"codigo_matricula": matricula, "grupo_verba": "SICOM"})


_IRMAOS: dict[str, list[dict]] | None = None
_TODAS: list[dict] | None = None


def irmaos(orgao: dict) -> list[dict]:
    """Os outros órgãos Memory da mesma cidade no orgaos.csv."""
    global _IRMAOS
    if _IRMAOS is None:
        por_ibge = defaultdict(list)
        for o in ler_csv(ORGAOS):
            if o.get("empresa") in EMPRESAS:
                por_ibge[o["ibge"]].append(o)
        _IRMAOS = dict(por_ibge)
    return [o for o in _IRMAOS.get(str(orgao.get("ibge") or ""), []) if o["orgao"] != orgao["orgao"]]


def coletar(orgao: dict, meses: int, m: Memory | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    m = m or Memory()  # um cliente por órgão: cada um com sua pausa
    hoje = hoje or date.today()
    e = m.achar(orgao)
    cod, ent = str(e["codigo_auxiliar"]), int(e["codigo_entidade"])
    fonte = FONTE.format(codigo=cod, entidade=ent)
    # (matrícula, (ano, mês)) -> soma das folhas do mês (sem o 13º)
    valores: dict[tuple, dict] = {}
    pessoas: dict = {}
    cargos: set[str] = set()
    anos_com_lista = 0
    for ano in range(hoje.year, hoje.year - ANOS_PARA_TRAS, -1):
        cookies = {"codigo_auxiliar": cod, "codigo_entidade": ent, "exercicio": ano}
        eleitos = m.eleitos(cookies)
        if eleitos is None:
            continue
        anos_com_lista += 1
        for mat, s in eleitos.items():
            pessoas.setdefault(mat, s)
            cargos.add((s.get("funcao") or "").strip())
            try:
                folha = m.folha(cookies, mat)
            except SemLista:
                folha = []
            for f in folha:
                ver_colunas(f)   # a folha de cada mês, com o tipo de folha
                comp = _mes(f.get("competencia"))
                if not comp or _decimo_terceiro(f.get("tipo_folha")):
                    continue
                v = valores.setdefault((mat, comp), {"bruto": 0.0, "liquido": 0.0, "tem_liquido": False})
                v["bruto"] += _num(f.get("valor_total_proventos")) or 0.0
                liq = _num(f.get("valor_total_liquido"))
                if liq is not None:
                    v["liquido"] += liq
                    v["tem_liquido"] = True
        if len({c for _, c in valores}) >= meses:
            break
    if not anos_com_lista:
        raise SemConsulta(f"portal {cod}/{ent} sem lista de servidores ({hoje.year - ANOS_PARA_TRAS + 1}–{hoje.year})")
    todos = sorted({c for _, c in valores}, reverse=True)[:meses]
    resumo = {"consulta": f"{cod}/{ent}", "meses_publicados": len(todos),
              "ultimo_mes": f"{todos[0][0]}-{todos[0][1]:02d}" if todos else "", "cargos": "; ".join(sorted(cargos))}
    escolhidos = set(todos)
    data = hoje.isoformat()
    out = []
    for (mat, (ano, mes)), v in sorted(valores.items(), key=lambda x: (str(x[0][0]), x[0][1])):
        if (ano, mes) not in escolhidos:
            continue
        s = pessoas[mat]
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
            orgao=orgao["orgao"], empresa="memory", mandato=mandato_de(s), nome=(s.get("nome_servidor") or "").strip(),
            cargo=(s.get("funcao") or "").strip(), competencia=f"{ano}-{mes:02d}", bruto=round(v["bruto"], 2),
            liquido=round(v["liquido"], 2) if v["tem_liquido"] else None,
            situacao=(s.get("situacao_atual") or "").strip(), fonte=fonte, coletado_em=data))
    return out, resumo
