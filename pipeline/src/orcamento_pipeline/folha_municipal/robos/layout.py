"""Robô da Layout Sistemas (transparencia.layoutsistemas.com.br): prefeituras e Câmaras do CE, PA, PB e RN.

A página é um app React que chama uma API JSON aberta (sem login, sem captcha):
  https://apitransparencia.layoutsistemas.com.br/api/
1. `entidades/?page_size=1000` lista os órgãos atendidos ({id, codigo, descricao, uf}). O link do PNTP às vezes traz
   `codigo_entidade=116401`; quando não traz (vários links são só `/servidores/resumo`), o órgão é achado pelo nome
   ("PREFEITURA MUNICIPAL DE ARARENDA", "CAMARA MUNICIPAL DA VARJOTA").
2. `exercicios/?entidade=<id>` dá os anos; `transparencias/?entidade=<id>&exercicio=<ano>` dá as folhas de cada mês
   ({id, competencia_display: "Outubro / 2026", tipo_descricao: "Normal" | "Complementar 1" | "Décimo..."}).
   Só a folha "Normal" entra (ou, no mês sem "Normal", a maior folha que não seja de 13º: ver folhas_do_mes).
3. `resumoservidores/?entidade=<id>&transparencia=<folha>&search=<trecho>` traz nome, cargo, vínculo, proventos e
   líquido. O filtro por cargo do portal usa a tabela de cargos, que nem sempre tem o do vice; por isso o robô usa a
   busca por texto (comum.BUSCA_CARGOS; a busca olha o cargo e o vínculo) e fica só com os eleitos (comum.mandato e,
   na Câmara, a Mesa com vínculo de vereador: ver eleito).

A resposta tem um campo `cpf` já mascarado pelo portal ("***.786.971-**"): o robô não lê nem guarda esse campo.
"""

from __future__ import annotations

import json
import re
import threading
import urllib.parse
from datetime import date

from ..comum import BUSCA_CARGOS, Http, Linha, SemConsulta, mandato, sem_acento

API = "https://apitransparencia.layoutsistemas.com.br/api/"
PORTAL = "https://transparencia.layoutsistemas.com.br/servidores/resumo?codigo_entidade={codigo}"
EMPRESAS = ("outra:layoutsistemas.com.br", "layout")   # "layout": órgãos cujo link é o site próprio da cidade
MESES = {"JANEIRO": 1, "FEVEREIRO": 2, "MARCO": 3, "ABRIL": 4, "MAIO": 5, "JUNHO": 6, "JULHO": 7, "AGOSTO": 8,
         "SETEMBRO": 9, "OUTUBRO": 10, "NOVEMBRO": 11, "DEZEMBRO": 12}


class Layout:
    def __init__(self, http: Http | None = None):
        self.http = http or Http()

    def api(self, caminho: str, params: dict | None = None):
        url = API + caminho + ("?" + urllib.parse.urlencode(params) if params else "")
        st, dados = self.http.chamar(url)
        if st == 400 and b'"gestao"' in dados:
            # o órgão fechou a folha no portal: {"gestao": "Por favor entrar em contato com o setor de recursos humanos!"}
            try:
                msg = json.loads(dados).get("gestao") or ""
            except ValueError:
                msg = dados[:150].decode(errors="replace")
            raise SemConsulta(f"o portal não mostra a folha: {msg}")
        if st >= 400:
            raise ConnectionError(f"Layout {caminho}: {st} {dados[:150]!r}")
        return json.loads(dados or b"null")

    def todas(self, caminho: str, params: dict) -> list[dict]:
        """Todas as páginas de uma lista (o portal pagina com page/page_size)."""
        out, pagina = [], 1
        while True:
            r = self.api(caminho, params | {"page_size": 500, "page": pagina})
            out += r.get("results") or []
            if not r.get("next"):
                return out
            pagina += 1


_ENTIDADES: list[dict] | None = None
_TRAVA = threading.Lock()


def entidades(lay: Layout) -> list[dict]:
    """A lista de órgãos da Layout (pedida uma vez por execução)."""
    global _ENTIDADES
    with _TRAVA:
        if _ENTIDADES is None:
            _ENTIDADES = lay.todas("entidades/", {})
        return _ENTIDADES


_NOME = re.compile(r"^(CAMARA|PREFEITURA)(\s+MUNICIPAL|\s+MUNIC\.?|\s+MUN\.?)?(\s+D[AEO]S?)?\s+(.+)$")
_INVERTIDO = re.compile(r"^MUNICIPIO\s+DE\s+(.+?)\s+(CAMARA|PREFEITURA)\b")


def _tipo_e_cidade(descricao: str) -> tuple[str, str] | None:
    """("camara" | "prefeitura", cidade) de "CAMARA MUNICIPAL DE X", "PREFEITURA MUNIC X", "MUNICIPIO DE X CAMARA..."."""
    d = re.sub(r"\s+", " ", sem_acento(descricao)).strip()
    m = _INVERTIDO.match(d)
    if m:
        return ("camara" if m.group(2) == "CAMARA" else "prefeitura"), m.group(1)
    m = _NOME.match(d)
    if m:
        return ("camara" if m.group(1) == "CAMARA" else "prefeitura"), m.group(4).strip()
    return None


def _mesma_cidade(do_portal: str, municipio: str) -> bool:
    a, b = sem_acento(do_portal).replace("-", " "), sem_acento(municipio).replace("-", " ")
    a, b = re.sub(r"\s+", " ", a).strip(), re.sub(r"\s+", " ", b).strip()
    # o portal corta nomes longos: "SAO GONCALO DO AMARA" é São Gonçalo do Amarante
    return a == b or (len(a) >= 12 and b.startswith(a))


def achar_entidade(orgao: dict, lista: list[dict]) -> dict:
    m = re.search(r"codigo_entidade=(\d+)", orgao.get("link") or "")
    if m:
        for e in lista:
            if e.get("codigo") == m.group(1) and e.get("uf") == orgao["uf"]:
                return e
    achados = []
    for e in lista:
        tc = _tipo_e_cidade(e.get("descricao") or "")
        if e.get("uf") == orgao["uf"] and tc and tc[0] == orgao["orgao"] and _mesma_cidade(tc[1], orgao["municipio"]):
            achados.append(e)
    if len(achados) == 1:
        return achados[0]
    if not achados:
        raise SemConsulta(f"órgão não está na lista da Layout ({orgao['orgao']} de {orgao['municipio']}/{orgao['uf']})")
    raise SemConsulta("mais de um órgão da Layout com esse nome: " + "; ".join(e["descricao"] for e in achados))


def _competencia(texto: str) -> tuple[int, int] | None:
    m = re.fullmatch(r"\s*([A-Za-zÀ-ú]+)\s*/\s*(\d{4})\s*", texto or "")
    if not m or sem_acento(m.group(1)) not in MESES:
        return None
    return int(m.group(2)), MESES[sem_acento(m.group(1))]


def _total(lay: Layout, entidade: int, folha: int) -> int:
    r = lay.api("resumoservidores/", {"entidade": entidade, "transparencia": folha, "page_size": 1})
    return int((r or {}).get("count") or 0)


def folhas_do_mes(lay: Layout, entidade: int, meses: int) -> list[tuple[int, int, int]]:
    """[(ano, mês, id da folha)], do mês mais novo para o mais velho, até `meses` meses.

    A folha do mês é a "Normal". Alguns órgãos publicam a folha principal com outro rótulo em certos meses
    (Baturité, 05 e 08/2026: "Abono 1", com todos os servidores e o prefeito): sem "Normal", vale a maior folha do mês
    que não seja de 13º salário.
    """
    anos = sorted({x["ano"] for x in lay.todas("exercicios/", {"entidade": entidade}) if x.get("ano")}, reverse=True)
    por_mes: dict[tuple[int, int], list[dict]] = {}
    for ano in anos:
        for t in lay.todas("transparencias/", {"entidade": entidade, "exercicio": ano}):
            comp = _competencia(t.get("competencia_display") or "")
            if comp and t.get("ativo") is not False:
                por_mes.setdefault(comp, []).append(t)
        if len(por_mes) >= meses:
            break
    out = []
    for comp in sorted(por_mes, reverse=True):
        folhas = por_mes[comp]
        normais = [t["id"] for t in folhas if _rotulo(t) == "NORMAL"]
        if normais:
            out.append((*comp, min(normais)))
        else:
            outras = [t["id"] for t in folhas if not re.search(r"DECIMO|13", _rotulo(t))]
            if outras:
                maior = max(outras, key=lambda f: (_total(lay, entidade, f), -f))
                out.append((*comp, maior))
        if len(out) >= meses:
            break
    return out


def _rotulo(t: dict) -> str:
    return re.sub(r"\s+", " ", sem_acento(t.get("tipo_descricao") or "")).strip()


# Na Câmara, a Mesa às vezes tem cargo próprio ("PRESIDENTE", "VICE-PRESIDENTE", "1º SECRETARIO"), com o vínculo
# dizendo que é vereador ("VEREADOR", "AGENTE POLITICO"). Um "TESOUREIRO" comissionado não é vereador.
_MESA = re.compile(r"^\s*(\d+\s*[ºO°.]?\s*)?((VICE[\s\-]*)?PRESIDENTE|SECRETARI[OA]|TESOUREIR[OA])\b")


def eleito(cargo: str, vinculo: str, orgao: str) -> str | None:
    m = mandato(cargo)
    if m or orgao != "camara":
        return m
    v = sem_acento(vinculo)
    if re.search(r"VEREAD|EDIL", v):
        return "vereador"
    if re.search(r"AGENTE\s+POLITIC|ELETIV", v) and _MESA.search(sem_acento(cargo)):
        return "vereador"
    return None


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("R$", "").strip()
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def eleitos_da_folha(lay: Layout, entidade: int, folha: int, orgao: str) -> list[dict]:
    """As linhas de eleitos de uma folha, pela busca por texto no cargo e no vínculo (sem repetir a mesma linha)."""
    vistos, out = set(), []
    for trecho in BUSCA_CARGOS:
        for r in lay.todas("resumoservidores/", {"entidade": entidade, "transparencia": folha, "search": trecho}):
            chave = r.get("id") or (r.get("nome"), r.get("cargo"), r.get("total_proventos"))
            if chave in vistos or not eleito(str(r.get("cargo") or ""), str(r.get("vinculo") or ""), orgao):
                continue
            vistos.add(chave)
            out.append(r)
    return out


def coletar(orgao: dict, meses: int, lay: Layout | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    lay = lay or Layout()
    ent = achar_entidade(orgao, entidades(lay))
    folhas = folhas_do_mes(lay, ent["id"], meses)
    if not folhas:
        raise SemConsulta(f"entidade {ent['codigo']}: nenhuma folha mensal publicada")
    hoje = date.today().isoformat()
    fonte = PORTAL.format(codigo=ent["codigo"])
    out, cargos, com_dado = [], set(), []
    for ano, mes, folha in folhas:
        achados = eleitos_da_folha(lay, ent["id"], folha, orgao["orgao"])
        # Um mês listado com a folha vazia (Prefeitura de São Fernando/RN: os meses de 2025 aparecem, com 0 pessoas)
        # não conta como publicado.
        if achados or _total(lay, ent["id"], folha):
            com_dado.append((ano, mes))
        for r in achados:
            cargo = str(r.get("cargo") or "").strip()
            cargos.add(cargo)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="layout",
                mandato=eleito(cargo, str(r.get("vinculo") or ""), orgao["orgao"]),
                nome=str(r.get("nome") or "").strip(), cargo=cargo,
                competencia=f"{ano}-{mes:02d}", bruto=_num(r.get("total_proventos")), liquido=_num(r.get("liquido")),
                situacao=str(r.get("situacao_funcional") or "").strip(), fonte=fonte, coletado_em=hoje))
    resumo = {"consulta": f"entidade {ent['codigo']} ({ent['descricao']})", "meses_publicados": len(com_dado),
              "ultimo_mes": f"{com_dado[0][0]}-{com_dado[0][1]:02d}" if com_dado else "", "cargos": ""}
    resumo["cargos"] = "; ".join(sorted(cargos))
    return out, resumo
