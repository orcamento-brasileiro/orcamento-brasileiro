"""Robô da Elotech (Portal da Transparência Elotech: <cidade>.oxy.elotech.com.br e <cidade>.eloweb.net).

Como a página faz, sem captcha nem login (as duas versões do portal usam a mesma API):
1. Cada cidade tem o seu endereço; a API fica em `<endereço>/portaltransparencia-api/api` e todo pedido leva os
   cabeçalhos `entidade` (o número do órgão) e `exercicio` (o ano). O número vem do link do PNTP
   (`/portaltransparencia/<entidade>/servidores`).
2. `/entidades/lista` diz que órgãos o portal tem (tipo E = prefeitura, L = Câmara): um portal costuma servir a
   prefeitura e a Câmara, e o robô confere que o número do link é mesmo do órgão pedido e que as entidades são do
   estado do órgão (há cidades com o mesmo nome em estados diferentes).
3. `/exercicios/entidade/<entidade>` lista os anos publicados.
4. `/servidores?entidade=&exercicio=&cargo=<trecho>&page=&size=` busca por trecho do cargo, paginado: só os cargos de
   mandato são pedidos (PREFEIT, VEREAD...), então os outros servidores nem chegam aqui.
5. O detalhe da pessoa (`/servidores/<vinculo>/<matricula>/<entidade de origem>` no Oxy, `/servidores/<matricula>` no
   eloweb) traz `dadosFinanceiros`: uma linha por mês e por folha (normal, 13º, auxílio-alimentação, diárias...) com
   os vencimentos e os descontos. O robô soma as folhas de cada mês, menos as diárias (dinheiro de viagem):
   bruto = soma dos vencimentos; líquido = bruto menos a soma dos descontos (o Oxy manda os descontos negativos, o
   eloweb positivos).

Na Câmara entram só vereadores; na prefeitura, só prefeito e vice (o mesmo portal serve os dois órgãos).
"""

from __future__ import annotations

import json
import re
import urllib.parse
from collections import defaultdict
from datetime import date

from ..comum import BUSCA_CARGOS, Http, Linha, SemConsulta, mandato, ver_colunas

EMPRESAS = ("elotech",)   # valores da coluna `empresa` do orgaos.csv que este robô atende
TIPO = {"prefeitura": "E", "camara": "L"}
DO_ORGAO = {"prefeitura": {"prefeito", "vice-prefeito"}, "camara": {"vereador"}}
POR_PAGINA = 100
# Algumas Câmaras escrevem o cargo como "Subsidio de Vereador" / "Subsidio Presidente da Câmara".
_SUBSIDIO = re.compile(r"^\s*SUBS[IÍ]DIO\s+(D[EOA]S?\s+)?", re.I)


# Na Câmara, o vereador que preside a Casa pode vir com o cargo só "PRESIDENTE" (Câmara de Alto Piquiri, PR).
_PRESIDENTE = re.compile(r"^\s*PRESIDENTE(\s+DA\s+MESA)?\s*$", re.I)


def mandato_do_cargo(cargo: str, orgao: str | None = None) -> str | None:
    c = _SUBSIDIO.sub("", cargo or "")
    if orgao == "camara" and _PRESIDENTE.match(c):
        return "vereador"
    return mandato(c)


def cortado(dados: bytes) -> bool:
    """JSON que começou e não terminou: o servidor fechou a conexão no meio (Tapejara/RS, 21/12/2026)."""
    d = (dados or b"").strip()
    if not d or d[:1] not in b"[{":
        return False
    try:
        json.loads(d)
        return False
    except ValueError:
        return True


class Elotech:
    def __init__(self, base: str, http: Http | None = None):
        self.base = base.rstrip("/")
        self.http = http or Http()

    def api(self, caminho: str, entidade: int | None = None, exercicio: int | None = None, faltar_ok=False):
        h = {}
        if entidade is not None:
            h["entidade"] = str(entidade)
        if exercicio is not None:
            h["exercicio"] = str(exercicio)
        url = f"{self.base}/portaltransparencia-api/api{caminho}"
        st, dados = self.http.chamar(url, cabecalhos=h)
        for _ in range(2):  # resposta grande (a de exercícios traz o brasão) às vezes chega cortada: pede de novo
            if st != 200 or not cortado(dados):
                break
            st, dados = self.http.chamar(url, cabecalhos=h)
        if st == 200 and cortado(dados):
            raise ConnectionError(f"Elotech {caminho}: a resposta chegou cortada ({len(dados)} bytes)")
        if st == 404 and faltar_ok:
            return None
        if st == 403:
            raise ConnectionError(f"Elotech {caminho}: 403 (o portal recusou o pedido)")
        if st >= 400:
            raise ConnectionError(f"Elotech {caminho}: {st} {dados[:150]!r}")
        try:
            return json.loads(dados or b"null")
        except ValueError:  # a página do portal (HTML) no lugar da API: não é o portal novo
            raise SemConsulta(f"{self.base}: a API do portal não respondeu JSON") from None

    def entidades(self) -> list[dict]:
        r = self.api("/entidades/lista?fields=id,nome,tipo,entidadePrincipal,cidade,uf")
        return r if isinstance(r, list) else []

    def exercicios(self, entidade: int) -> list[int]:
        anos = set()
        for x in self.api(f"/exercicios/entidade/{entidade}", entidade) or []:
            i = x.get("id")
            ano = i.get("exercicio") if isinstance(i, dict) else x.get("exercicio")
            if isinstance(ano, int) and ano <= date.today().year:
                anos.add(ano)
        return sorted(anos, reverse=True)

    def servidores(self, entidade: int, ano: int, cargo: str) -> list[dict]:
        out, pagina = [], 0
        while True:
            q = urllib.parse.urlencode({"entidade": entidade, "exercicio": ano, "cargo": cargo,
                                        "page": pagina, "size": POR_PAGINA})
            r = self.api(f"/servidores?{q}", entidade, ano) or {}
            out += r.get("content") or []
            pagina += 1
            if r.get("last", True) or pagina >= (r.get("totalPages") or 0):
                return out

    def detalhe(self, entidade: int, ano: int, s: dict) -> dict | None:
        if s.get("vinculo"):   # Oxy
            caminho = f"/servidores/{urllib.parse.quote(str(s['vinculo']))}/{s['matricula']}/{s.get('entidade') or 0}"
        else:                  # eloweb
            caminho = f"/servidores/{s['matricula']}"
        return self.api(caminho, entidade, ano, faltar_ok=True)


def ler_link(link: str) -> tuple[str, int | None]:
    """O endereço do portal e o número do órgão (entidade) que o link do PNTP aponta."""
    u = urllib.parse.urlsplit(link or "")
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    m = re.search(r"/portaltransparencia/(\d+)(/|$)", u.path)
    if not m:
        m = re.search(r"entidadeOrigem=(\d+)", u.query)
    # Nos endereços da Elotech vale sempre https; no servidor do próprio órgão (IP e porta, às vezes só http), o do link.
    elotech = re.search(r"(elotech\.com\.br|eloweb\.net)(:\d+)?$", u.netloc)
    return f"{'https' if elotech else u.scheme or 'https'}://{u.netloc}", int(m.group(1)) if m else None


def conferir_estado(lista: list[dict], orgao: dict) -> None:
    """O endereço `<cidade>.eloweb.net` não diz o estado: o de Tapejara é de Tapejara/PR, e o PNTP ligava a ele também
    a Prefeitura de Tapejara/RS (pela entidade do SAMAE). Se as entidades do portal são de outro estado, não é o órgão."""
    ufs = {(x.get("uf") or "").strip().upper() for x in lista} - {""}
    uf = (orgao.get("uf") or "").strip().upper()
    if uf and ufs and uf not in ufs:
        cidade = next((x.get("cidade") for x in lista if x.get("cidade")), "?")
        raise SemConsulta(f"o portal é de {cidade}/{'/'.join(sorted(ufs))}, não de {orgao.get('municipio')}/{uf}")


def escolher_entidade(lista: list[dict], orgao: str, do_link: int | None) -> int:
    """O número do órgão pedido: o do link, se for do tipo certo; senão o órgão do tipo certo no portal."""
    tipo = TIPO[orgao]
    validos = [e for e in lista if e.get("tipo") == tipo and not re.search(r"N[AÃ]O USAR", e.get("nome") or "", re.I)]
    if any(e["id"] == do_link for e in validos):
        return do_link
    if tipo == "E":
        principais = [e for e in validos if e["id"] == e.get("entidadePrincipal")]
        validos = principais or validos
    if validos:
        return validos[0]["id"]
    raise SemConsulta(f"o portal não tem órgão do tipo {'Câmara' if tipo == 'L' else 'prefeitura'}")


def _num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


NORMAL = re.compile(r"normal|mensal", re.I)
# Diárias são dinheiro de viagem (indenização), não remuneração: algumas Câmaras lançam como uma folha à parte.
FORA = re.compile(r"di[aá]ria", re.I)


def por_mes(financeiros: list[dict]) -> dict[tuple[int, int], tuple[float, float, bool]]:
    """{(ano, mês): (bruto, descontos, tem folha normal)} somando as folhas do mês (normal, 13º, auxílio...).

    Ficam fora as folhas de diárias."""
    soma: dict[tuple[int, int], list] = defaultdict(lambda: [0.0, 0.0, False])
    for f in financeiros or []:
        try:
            k = (int(f["anoCompetencia"]), int(f["mesCompetencia"]))
        except (KeyError, TypeError, ValueError):
            continue
        ver_colunas(f)   # uma linha por folha do mês (normal, 13º, férias...)
        if not 1 <= k[1] <= 12 or FORA.search(f.get("descricaoTipoFolha") or ""):
            continue
        soma[k][0] += _num(f.get("vencimentos"))
        soma[k][1] += abs(_num(f.get("descontos")))
        soma[k][2] |= str(f.get("tipoFolha")) == "1" or bool(NORMAL.search(f.get("descricaoTipoFolha") or ""))
    return {k: (round(b, 2), round(d, 2), n) for k, (b, d, n) in soma.items()}


def coletar(orgao: dict, meses: int, e: Elotech | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    base, do_link = ler_link(orgao["link"])
    e = e or Elotech(base)  # um cliente por órgão: cada um com a sua pausa
    lista = e.entidades()
    conferir_estado(lista, orgao)
    entidade = escolher_entidade(lista, orgao["orgao"], do_link)
    fonte = f"{base}/portaltransparencia/{entidade}/servidores"
    aceitos = DO_ORGAO[orgao["orgao"]]
    anos = e.exercicios(entidade)
    if not anos:
        raise SemConsulta(f"{fonte}: nenhum ano publicado")

    # (ano, mês) -> [(pessoa, bruto, descontos)]; vai do ano mais novo para trás até juntar `meses` meses.
    # Um mês só conta quando já saiu a folha normal: dezembro com só o 13º adiantado ainda não é um mês publicado.
    valores: dict[tuple[int, int], list[tuple[dict, float, float]]] = defaultdict(list)
    normais: set[tuple[int, int]] = set()
    cargos, achou_eleito = set(), False

    def publicados():
        com_valor = {k for k, v in valores.items() if any(b for _, b, _ in v)}
        return sorted(com_valor & normais if normais else com_valor, reverse=True)

    for ano in anos[: meses // 12 + 2]:
        pessoas = {}
        for trecho in BUSCA_CARGOS:
            for s in e.servidores(entidade, ano, trecho):
                if mandato_do_cargo(s.get("descricaoCargo"), orgao["orgao"]) in aceitos:
                    pessoas[(s.get("matricula"), s.get("vinculo"), s.get("entidade"))] = s
        for s in pessoas.values():
            ver_colunas(s, completo=True)
            achou_eleito = True
            cargos.add((s.get("descricaoCargo") or "").strip())
            d = e.detalhe(entidade, ano, s) or {}
            if d.get("situacao"):  # o detalhe é mais exato ("Afastado - Licença Sem Vencimento")
                s = s | {"situacao": d["situacao"]}
            for k, (bruto, desc, normal) in por_mes(d.get("dadosFinanceiros")).items():
                if k[0] == ano:
                    valores[k].append((s, bruto, desc))
                    if normal and bruto:
                        normais.add(k)
        if len(publicados()) >= meses:
            break

    escolhidos = publicados()[:meses]
    resumo = {"consulta": fonte, "meses_publicados": len(escolhidos),
              "ultimo_mes": f"{escolhidos[0][0]}-{escolhidos[0][1]:02d}" if escolhidos else "",
              "cargos": "; ".join(sorted(cargos))}
    if achou_eleito and not valores:
        raise SemConsulta(f"{fonte}: o portal mostra os eleitos, mas não a remuneração por mês")
    hoje = date.today().isoformat()
    out = []
    for ano, mes in escolhidos:
        for s, bruto, desc in valores[(ano, mes)]:
            if not bruto:
                continue
            cargo = (s.get("descricaoCargo") or "").strip()
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="elotech", mandato=mandato_do_cargo(cargo, orgao["orgao"]),
                nome=(s.get("nome") or "").strip(), cargo=cargo, competencia=f"{ano}-{mes:02d}",
                bruto=bruto, liquido=round(bruto - desc, 2), situacao=str(s.get("situacao") or ""),
                fonte=fonte, coletado_em=hoje))
    return out, resumo
