"""Robô do Governo Transparente (folha.governotransparente.com.br, da Itarget): prefeituras e Câmaras do CE, MA, PA,
RN e PB.

Como a página funciona, sem captcha nem login (tudo HTML, nada de API JSON):
1. Cada órgão tem um código de 9 dígitos: o código do IBGE (7) + "01" na prefeitura ou "02" na Câmara
   (ex.: 230020002 = Câmara de Acaraú/CE). O código vem do link do PNTP; quando o link é de outro site (o órgão foi
   achado pela marca), o robô procura o código nessa página, e por último tenta o código montado pelo IBGE.
2. `/<código>/foff/listar-por/funcionariosresumo/AAAAMM` é a folha do mês: uma tabela com nome, CPF (mascarado, e o
   robô descarta), vínculo, cargo, situação, remuneração bruta, descontos e líquido. `?tipo_cargo=<n>` filtra pelo
   cargo (os números vêm do <select name="tipo_cargo"> da própria página). Sem filtro a página traz todos os
   servidores (21 MB em Macapá), então o robô sempre filtra: a primeira visita leva um nome que não existe, para vir
   só o formulário, com a lista de cargos e os links dos meses.
3. Os meses: a página aberta lista os meses do ano dela e um link para cada ano (AAAA01). Além dos meses 01 a 12 há
   o "13º" (AAAA13) e o "Adiantamento 13º" (AAAA99): o robô guarda só a folha mensal (01 a 12).

Só os cargos de mandato (prefeito, vice, vereador) são pedidos, um cargo por vez.
"""

from __future__ import annotations

import html as htmllib
import re
import urllib.parse
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("governo-transparente",)
FOLHA = "https://folha.governotransparente.com.br"
WWW = "https://www.governotransparente.com.br"
NINGUEM = "ZZQXWNINGUEM"   # um nome que não existe: a página vem só com o formulário, sem a tabela de todos
_CODIGO = re.compile(r"folha\.governotransparente\.com\.br/+(\d{8,10})(?:/(fo(?:n|ff)))?", re.I)
# O portal antigo: www.governotransparente.com.br/<id>, /transparencia/folha/<id>, /acessoinfo/<id>/...
_WWW_ID = re.compile(r"governotransparente\.com\.br/+(?:[a-z]+/+)*?(\d{6,9})\b", re.I)


class Portal:
    """Uma página por vez, com o `comum.Http` (pausa entre chamadas, novas tentativas)."""

    def __init__(self, http: Http | None = None, http_rapido: Http | None = None):
        # Na descoberta (primeira visita, links de outros sites) o tempo é curto: um portal fora do ar não prende a
        # coleta. Um código que não existe dá 500, que o Http tentaria de novo; por isso só duas tentativas.
        self.http = http or Http(pausa=0.5, tempo=60, tentativas=3)
        self.rapido = http_rapido or (http if http else Http(pausa=0.5, tempo=20, tentativas=2))

    def pagina(self, url: str, rapido: bool = False) -> str | None:
        st, corpo = (self.rapido if rapido else self.http).chamar(url, cabecalhos={"Accept": "text/html"})
        if st != 200:
            return None
        return re.sub(r"<!--.*?-->", "", corpo.decode("utf-8", "replace"), flags=re.S)


# --- ler o HTML ---

def _texto(h: str) -> str:
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def opcoes(h: str, nome: str) -> dict[str, str]:
    """{valor: texto} das opções de um <select name=...>."""
    sel = re.search(rf'<select[^>]*name="{nome}".*?</select>', h, re.S)
    if not sel:
        return {}
    return {v: _texto(t) for v, t in re.findall(r'<option[^>]*value="(\d+)"[^>]*>(.*?)</option>', sel.group(0), re.S)}


def titulo(h: str) -> str:
    m = re.search(r'<h2 class="acessibilidade">(.*?)</h2>', h, re.S)
    return _texto(m.group(1)) if m else ""


_LINK_MES = re.compile(r'<a[^>]*href="[^"]*funcionariosresumo/(\d{4})(\d{2})\b[^"]*"[^>]*>(.*?)</a>', re.S)


def meses_da(h: str) -> set[tuple[int, int]]:
    """Os meses (ano, mês) com link na página; só a folha mensal (01 a 12), sem o 13º (13) nem o adiantamento (99).
    O link de cada ano também aponta para AAAA01, mas o texto dele é o ano, não o nome do mês: não conta."""
    return {(int(a), int(m)) for a, m, t in _LINK_MES.findall(h)
            if 1 <= int(m) <= 12 and not re.fullmatch(r"\d{4}", _texto(t))}


def anos_da(h: str) -> set[int]:
    return {int(a) for a, _, t in _LINK_MES.findall(h) if re.fullmatch(r"\d{4}", _texto(t))}


def linhas_da(h: str) -> list[dict]:
    """As linhas da tabela, {coluna: texto}. As colunas vêm do cabeçalho; a de CPF é descartada."""
    cab = re.search(r"<thead.*?</thead>", h, re.S)
    nomes = [_texto(x) for x in re.findall(r"<th[^>]*>(.*?)</th>", cab.group(0), re.S)] if cab else []
    if nomes and not nomes[0]:
        nomes = nomes[1:]   # a coluna do "+" que abre os detalhes
    out = []
    for pedaco in h.split('<td class="details-control">')[1:]:
        detalhe, resto = pedaco.split("</td>", 1) if "</td>" in pedaco else (pedaco, "")
        cel = [_texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", resto.split("</tr>", 1)[0], re.S)]
        linha = {n: v for n, v in zip(nomes, cel) if "CPF" not in sem_acento(n)}
        # Alguns portais não mostram os valores na tabela, só no bloco escondido de detalhes de cada pessoa:
        # "Total Proventos : R$ 19.000,00 Total Descontos : R$ 5.032,62 Líquidio : R$ 13.967,38".
        d = sem_acento(_texto(detalhe))
        for rotulo, rx in (("_proventos", r"TOTAL PROVENTOS"), ("_descontos", r"TOTAL DESCONTOS"),
                           ("_liquido", r"LIQUIDI?O")):
            m = re.search(rx + r"\s*:\s*(R\$\s*[\d.,]+|-)", d)
            if m:
                linha[rotulo] = m.group(1)
        out.append(linha)
    return out


def paginas_da(h: str) -> list[int]:
    m = re.search(r'id="gridPagination".*?</ul>', h, re.S)
    return sorted({int(p) for p in re.findall(r'data-page="(\d+)"', m.group(0))}) if m else []


def _col(linha: dict, *rx: str) -> str:
    for r in rx:
        for k, v in linha.items():
            if re.search(r, sem_acento(k)):
                return v
    return ""


def _num(v: str) -> float | None:
    s = (v or "").replace("R$", "").strip()
    if not s or s == "-":
        return None
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def mandato_gt(cargo: str) -> str | None:
    """`comum.mandato`, aceitando o código que o portal põe antes do cargo ("1-VEREADOR") e o mandato entre
    parênteses depois de "AGENTE POLITICO" ("AGENTE POLITICO (PREFEITO)")."""
    c = re.sub(r"^\s*\d+\s*[-–.]\s*", "", cargo or "")
    m = mandato(c)
    if m:
        return m
    p = re.search(r"AGENTE\s+POLITICO\s*[(\-–:/]\s*([^)]*)", sem_acento(c))
    return mandato(p.group(1)) if p else None


# Na Câmara o presidente às vezes tem o cargo só "PRESIDENTE" (ou "VICE-PRESIDENTE"). Esse cargo é pedido, mas a
# pessoa só conta como vereador se o vínculo for de eleito (servidor "PRESIDENTE" de comissão, não).
_MESA = re.compile(r"^\s*(\d+\s*[-–.]\s*)?(VICE[\s\-]*)?PRESIDENTE(\s+DA\s+(MESA|CAMARA)(\s+MUNICIPAL)?)?\s*$")
_VINCULO_ELEITO = re.compile(r"ELETIV|POLITIC|VEREAD|MANDAT")


def cargo_pedido(cargo: str, camara: bool) -> bool:
    return bool(mandato_gt(cargo)) or (camara and bool(_MESA.match(sem_acento(cargo))))


def mandato_linha(cargo: str, vinculo: str, camara: bool) -> str | None:
    m = mandato_gt(cargo)
    if m:
        return m
    if camara and _MESA.match(sem_acento(cargo)) and _VINCULO_ELEITO.search(sem_acento(vinculo)):
        return "vereador"
    return None


# --- achar o código do órgão ---

def _esperado(orgao: dict) -> str:
    return "02" if orgao.get("orgao") == "camara" else "01"


def codigos(texto: str) -> list[tuple[str, str]]:
    """(código, "foff"/"fon") de cada link da folha num texto (link ou página)."""
    vistos, out = set(), []
    for cod, modo in _CODIGO.findall(urllib.parse.unquote(texto or "")):
        if cod not in vistos:
            vistos.add(cod)
            out.append((cod, (modo or "foff").lower()))
    return out


def candidatos(p: Portal, orgao: dict) -> list[tuple[str, str]]:
    """Os códigos a tentar, do mais provável ao menos: o do link, o achado na página do link, o montado pelo IBGE."""
    link = orgao.get("link") or ""
    out = codigos(link)
    if not out:
        # Link do portal antigo (www.governotransparente.com.br/<id>) ou de um site próprio: a página da folha do
        # portal antigo tem um iframe com o código; o site próprio tem o link da folha ou o do portal antigo.
        ids = [] if "governotransparente" not in link else _WWW_ID.findall(urllib.parse.unquote(link))
        if not ids:
            try:
                h = p.pagina(link, rapido=True) or ""
            except ConnectionError:
                h = ""
            out += codigos(h)
            ids = _WWW_ID.findall(urllib.parse.unquote(h))
        for i in dict.fromkeys(ids):
            if out:
                break
            try:
                out += codigos(p.pagina(f"{WWW}/transparencia/folha/{i}", rapido=True) or "")
            except ConnectionError:
                continue
    ibge = str(orgao.get("ibge") or "")
    # Primeiro os códigos deste município e deste tipo de órgão (o site da prefeitura pode ter o link do fundo de
    # previdência, ...90, ou o da Câmara); depois o montado pelo IBGE.
    out.sort(key=lambda c: (not c[0].startswith(ibge), not c[0].endswith(_esperado(orgao))))
    if ibge and len(ibge) == 7 and ibge + _esperado(orgao) not in {c for c, _ in out}:
        out.append((ibge + _esperado(orgao), "foff"))
    return out


def cargos_do_orgao(cargos, orgao: str | None) -> bool:
    """Os cargos da folha são claramente do órgão: na prefeitura há prefeito ou vice e nenhum vereador; na Câmara,
    vereador e nenhum prefeito. Serve quando o título do portal está errado (a folha da Prefeitura de Chaval/CE,
    230390701, tem o título "CÂMARA MUNICIPAL DE CHAVAL", mas os cargos são de prefeitura)."""
    ms = {mandato_gt(c) for c in cargos} - {None}
    if orgao == "camara":
        return "vereador" in ms and not ms & {"prefeito", "vice-prefeito"}
    return bool(ms & {"prefeito", "vice-prefeito"}) and "vereador" not in ms


def abrir(p: Portal, orgao: dict) -> tuple[str, str]:
    """A base da folha (…/listar-por/funcionariosresumo) e a página do formulário (mês mais novo, sem a tabela)."""
    vazio = "?" + urllib.parse.urlencode({"nome": NINGUEM})
    ibge = str(orgao.get("ibge") or "")
    vistos = []
    for cod, modo in candidatos(p, orgao):
        base = f"{FOLHA}/{cod}/{modo}/listar-por/funcionariosresumo"
        try:
            h = p.pagina(base + vazio, rapido=True)
        except ConnectionError as e:
            vistos.append(f"{cod}: {e.__class__.__name__}")
            continue
        if not h or 'name="tipo_cargo"' not in h:
            vistos.append(f"{cod}: sem folha")
            continue
        nome = sem_acento(titulo(h))
        # Só recusa quando o título diz claramente o outro órgão; alguns portais mostram só "ENTIDADE".
        camara = "CAMARA" in nome or "LEGISLATIV" in nome
        prefeitura = re.search(r"PREFEITURA|MUNICIPIO|FUNDO|INSTITUTO|PREVID", nome) and not camara
        if ((camara and orgao.get("orgao") != "camara") or (prefeitura and orgao.get("orgao") == "camara")) \
                and not cargos_do_orgao(opcoes(h, "tipo_cargo").values(), orgao.get("orgao")):
            vistos.append(f"{cod}: é de outro órgão ({titulo(h)})")
            continue
        if not cod.startswith(ibge) and sem_acento(orgao.get("municipio", "")) not in nome:
            vistos.append(f"{cod}: é de outro município ({titulo(h)})")
            continue
        return base, h
    raise SemConsulta("Governo Transparente: folha não encontrada" + (f" ({'; '.join(vistos)})" if vistos else ""))


# --- coletar ---

def coletar(orgao: dict, meses: int, p: Portal | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    p = p or Portal()
    base, h = abrir(p, orgao)
    vazio = "?" + urllib.parse.urlencode({"nome": NINGUEM})
    cargos = opcoes(h, "tipo_cargo")
    camara = orgao.get("orgao") == "camara"
    eleitos = {v: t for v, t in cargos.items() if cargo_pedido(t, camara)}

    # Os meses do ano aberto vêm na página; os de cada ano anterior, abrindo o ano (AAAA01).
    achados = meses_da(h)
    anos = sorted(anos_da(h) | {a for a, _ in achados}, reverse=True)
    todos = set(achados)
    for ano in anos:
        if len(todos) >= meses:
            break
        if any(a == ano for a, _ in todos):
            continue
        pag = p.pagina(f"{base}/{ano}01{vazio}") or ""
        todos |= {x for x in meses_da(pag) if x[0] == ano}
    escolhidos = sorted(todos, reverse=True)[:meses]
    resumo = {"consulta": base, "meses_publicados": len(escolhidos),
              "ultimo_mes": f"{escolhidos[0][0]}-{escolhidos[0][1]:02d}" if escolhidos else "",
              "cargos": "; ".join(sorted(set(t.strip() for t in eleitos.values())))}
    if not eleitos or not escolhidos:
        return [], resumo

    hoje = date.today().isoformat()
    out, vistos = [], set()
    for ano, mes in escolhidos:
        for v in eleitos:
            url = f"{base}/{ano}{mes:02d}?" + urllib.parse.urlencode({"tipo_cargo": v})
            pag = p.pagina(url)
            if pag is None:
                raise ConnectionError(f"{url}: a página não abriu")
            regs = linhas_da(pag)
            for n in paginas_da(pag):  # com filtro por cargo a tabela cabe numa página; se não couber, avisa
                if n > 1:
                    mais = linhas_da(p.pagina(f"{url}&page={n}") or "")
                    if not mais or mais == regs:
                        raise ConnectionError(f"{url}: tabela em várias páginas")
                    regs += mais
            for r in regs:
                cargo = _col(r, r"^CARGO$", r"^CARGO")
                m = mandato_linha(cargo, _col(r, r"^VINCULO"), camara)
                if not m:
                    continue
                nome = _col(r, r"^NOME")
                chave = (nome, cargo, ano, mes, _col(r, r"^MATRICULA"))
                if chave in vistos:
                    continue
                vistos.add(chave)
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="governo-transparente", mandato=m,
                    nome=nome, cargo=re.sub(r"^\s*\d+\s*-\s*", "", cargo).strip(), competencia=f"{ano}-{mes:02d}",
                    bruto=_num(_col(r, r"BRUTA", r"^PROVENTO", r"^_PROVENTOS")),
                    liquido=_num(_col(r, r"^LIQUIDO", r"^_LIQUIDO")),
                    situacao=_col(r, r"^SITUACAO"), fonte=url, coletado_em=hoje))
    return out, resumo
