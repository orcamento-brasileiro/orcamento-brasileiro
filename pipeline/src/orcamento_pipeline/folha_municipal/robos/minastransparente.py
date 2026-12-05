"""Robô do portal Minas Transparente (minastransparente.com.br, 5 câmaras de Minas Gerais em 12/2026).

Um só site (Next.js) para todos os órgãos. O endereço `/portal/servidores` é o mesmo para todos: o órgão vem do
parâmetro `municipioId` (ou do cookie `transparencia_mid`, que o site grava a partir dele). O link do PNTP às vezes
não o traz; nesse caso ele vem da coluna `site` do orgaos.csv ou, para quem não tem nem isso, do dicionário `IDS`.

A tela "Recursos Humanos" lê `GET /api/servidores?meta=1&municipioId=<id>&competencia=<AAAA-MM|all>`, que devolve
{"items": [...], "competencias": [{"competencia", "total"}], "competenciaAtual"}: sem `competencia`, os itens do mês
mais novo e a lista dos meses. O robô pede um mês por vez, como a tela. (`competencia=all` existe, mas devolve outra
coleção, com meses faltando: em 12/2026, em Medina, só 2026-01 a 04 e 2024-12, quando a tela tem 2025-01 a 2026-09.)
Cada item traz nome, cargo, função, tipo de vínculo, competência, bruto, líquido e um CPF já mascarado pelo portal (o
robô não o lê).

Armadilhas:
- Um `municipioId` que o portal não conhece não dá erro: o site mostra o "Município de Demonstração", com servidores
  inventados. O robô confere em `/api/municipio-atual` que o órgão devolvido é o pedido.
- Parte dos órgãos foi importada de outros portais (campo `source`): "portal-digitaliza" põe o tipo da folha em
  `funcao` ("Mensal.", "Décimo Terceiro."); o robô fica só com a folha mensal.
- Na importação "portal-ltp" (Câmara de Ponto dos Volantes) o bruto vem 0 quase todo mês e o "líquido" é ~11,2% do
  subsídio (R$ 761,58 sobre R$ 6.800), o tamanho do desconto do INSS, não o líquido: o robô não guarda esse líquido.
- Bruto 0 é "não informado" (vira vazio).
- Na Câmara, o vice-presidente às vezes aparece só como "VICE PRESID. DA CAMARA"; e o tipo "agente_politico" é o
  vereador. Os dois contam como vereador (na prefeitura não: lá o tipo também cobre secretários).
"""

from __future__ import annotations

import json
import re
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:minastransparente.com.br",)
SITE = "https://minastransparente.com.br"
API_ORGAO = SITE + "/api/municipio-atual?municipioId={id}"
API_SERVIDORES = SITE + "/api/servidores?meta=1&municipioId={id}"
TELA = SITE + "/portal/servidores?municipioId={id}"

# Órgãos cujo link e site não trazem o municipioId: (ibge, órgão) -> id no portal (conferido em 05/12/2026 pelo
# /api/municipio-atual, que lista camaraitaobim.mg.gov.br nos domínios do id "camara-itaobim").
IDS = {("3133303", "camara"): "camara-itaobim"}

_ID = re.compile(r"minastransparente\.com\.br/[^\s\"']*[?&]municipioId=([A-Za-z0-9_-]+)")
_ID_SUB = re.compile(r"https?://([a-z0-9-]+)\.minastransparente\.com\.br", re.I)
_NAO_MENSAL = re.compile(r"DECIMO|\b13|FERIAS|RESCIS|ADIANT|COMPLEMENT|ABONO")
_VICE_PRESID_CAMARA = re.compile(r"^\s*VICE[\s\-_.]*PRESID\w*\.?\s+(DA\s+)?CAMARA\b")
# Importações em que o campo "líquido" não é o líquido (ver a docstring).
_SEM_LIQUIDO = {"portal-ltp"}


def id_do_orgao(orgao: dict) -> str:
    """O municipioId do órgão no portal: do link, do site ou do dicionário IDS."""
    for campo in ("link", "site"):
        txt = orgao.get(campo) or ""
        if m := _ID.search(txt):
            return m.group(1)
        if (m := _ID_SUB.search(txt)) and m.group(1).lower() not in ("www", "demonstracao"):
            return m.group(1).lower()
    if i := IDS.get((str(orgao.get("ibge", "")), orgao.get("orgao", ""))):
        return i
    raise SemConsulta("link comum do Minas Transparente (/portal/servidores) sem o órgão (municipioId), "
                      "e o site do órgão também não o traz")


def _valor(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        f = float(str(v).replace(",", ".")) if not isinstance(v, (int, float)) else float(v)
    except ValueError:
        return None
    return f if f > 0 else None


def mandato_do_item(item: dict, orgao: str) -> str | None:
    cargo = item.get("cargo") or ""
    m = mandato(cargo)
    if m or orgao != "camara":
        return m
    if _VICE_PRESID_CAMARA.search(sem_acento(cargo)) or item.get("tipo") == "agente_politico":
        return "vereador"
    return None


def mensal(item: dict) -> bool:
    """Fica fora a folha do 13º, de férias, rescisão etc. (as importações do Digitaliza dizem em `funcao`)."""
    if (item.get("source") or item.get("importSource")) != "portal-digitaliza":
        return True
    return not _NAO_MENSAL.search(sem_acento(item.get("funcao") or ""))


class Portal:
    def __init__(self, http: Http | None = None):
        self.http = http or Http(pausa=0.5, tempo=60)

    def _json(self, url: str):
        st, corpo = self.http.chamar(url)
        if st != 200:
            raise ConnectionError(f"Minas Transparente: {url} respondeu {st}")
        return json.loads(corpo or b"null")

    def orgao(self, mid: str) -> dict:
        return self._json(API_ORGAO.format(id=mid)) or {}

    def servidores(self, mid: str, comp: str | None) -> dict:
        """Os servidores de um mês (AAAA-MM); sem mês, os do mês mais novo e a lista dos meses."""
        url = API_SERVIDORES.format(id=mid) + (f"&competencia={comp}" if comp else "")
        return self._json(url) or {}


def coletar(orgao: dict, meses: int, p: Portal | None = None) -> tuple[list[Linha], dict]:
    p = p or Portal()
    mid = id_do_orgao(orgao)
    info = p.orgao(mid)
    if info.get("id") != mid:
        raise SemConsulta(f"o Minas Transparente não conhece o órgão '{mid}' (mostra o município de demonstração)")
    hoje = date.today()
    teto = f"{hoje.year}-{hoje.month:02d}"
    dados = p.servidores(mid, None)
    comps = sorted({str(c.get("competencia")) for c in (dados.get("competencias") or [])
                    if (c.get("total") or 0) > 0 and re.fullmatch(r"\d{4}-\d{2}", str(c.get("competencia")))
                    and str(c.get("competencia")) <= teto}, reverse=True)
    if not comps:
        raise SemConsulta(f"Minas Transparente {mid}: a tela de servidores não tem nenhum mês publicado")
    atual = dados.get("competenciaAtual")
    por_mes: dict[str, list[dict]] = {}
    outras: set[str] = set()   # tipos de folha que não são a mensal (para o motivo, se não sobrar nada)
    for comp in comps:
        if len(por_mes) >= meses:
            break
        itens = dados.get("items") if comp == atual else p.servidores(mid, comp).get("items")
        itens = [i for i in (itens or []) if i.get("municipioId") in (None, mid) and i.get("competencia") == comp]
        outras |= {(i.get("funcao") or "").strip(" .") for i in itens if not mensal(i)}
        if ok := [i for i in itens if mensal(i)]:
            por_mes[comp] = ok
    if not por_mes:
        raise SemConsulta(f"Minas Transparente {mid}: só há folha que não é a mensal "
                          f"({', '.join(sorted(outras - {''})) or 'sem tipo'}; meses {', '.join(comps)})")
    hoje_s = hoje.isoformat()
    fonte = TELA.format(id=mid)
    out = []
    for i in (i for v in por_mes.values() for i in v):
        m = mandato_do_item(i, orgao["orgao"])
        if not m:
            continue
        bruto = _valor(i.get("remuneracaoBruta"))
        liquido = None if (i.get("source") in _SEM_LIQUIDO or bruto is None) else _valor(i.get("remuneracaoLiquida"))
        out.append(Linha(ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                         municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="minastransparente",
                         mandato=m, nome=" ".join(str(i.get("nome") or "").split()),
                         cargo=" ".join(str(i.get("cargo") or "").split()), competencia=i["competencia"],
                         bruto=bruto, liquido=liquido, situacao=str(i.get("tipo") or ""), fonte=fonte,
                         coletado_em=hoje_s))
    resumo = {"consulta": fonte, "ultimo_mes": max(por_mes), "meses_publicados": len(comps),
              "cargos": "; ".join(sorted({x.cargo for x in out}))}
    return out, resumo
