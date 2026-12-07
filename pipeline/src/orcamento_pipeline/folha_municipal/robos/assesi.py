"""Robô da Assesi: portais de prefeituras e Câmaras (quase todas do Ceará e do Maranhão) com domínio próprio.

A Assesi tem dois modelos de portal. Os dois respondem em `/recursoshumanos.php` e em `/recursoshumanos`, sem captcha
nem login; a página diz qual é o modelo.

Modelo antigo (PHP, `recursoshumanos.php`):
1. `?ANO=2026` lista os meses do ano no campo MES (código "11FN" = novembro, folha normal; há também folhas extras,
   como "05FN5" e "06AD1", que ficam de fora: só a folha normal de cada mês).
2. `?ANO=2026&MES=11FN` lista os cargos daquele mês no campo `funcao` ("327 - PREFEITO"); o código do cargo muda de
   um ano para outro, então a lista é lida mês a mês.
3. `?ANO=2026&MES=11FN&funcao=327` traz a tabela só daquele cargo, com nome, cargo, proventos (bruto) e líquido;
   30 linhas por página, `&pagina=1` é a segunda página. Se a tabela só tem o líquido, o bruto vem do link "Mais"
   (`?id=<matrícula>&MES=&ANO=`, "Total de Proventos"). Se não tem valor nenhum, o órgão fica sem-consulta.

Modelo novo (`/recursoshumanos`, filtros "progressivos"):
1. `?ano=2026` lista os meses no campo `mes` (mesmos códigos).
2. `/recursoshumanos/export?exp=json&ano=2026&mes=11FN` traz a lista do mês inteiro (nome, cargo, matrícula), sem
   filtro de cargo. Se o portal mostra os valores, a lista já traz "Remuneração" e "Liquido" e o passo 3 não é feito.
3. Senão, a página de cada pessoa, `/recursoshumanos/<matrícula>_<MM>_<AAAA>_FN_?id_ano=<AAAA>`, traz o "histórico
   funcional" do ano pedido em `id_ano` (sem ele, mostra o ano corrente): a remuneração de cada mês (bruto). Não há
   líquido. Essa página mostra parte do CPF, que o robô não lê nem guarda.
"""

from __future__ import annotations

import html
import json
import math
import re
import urllib.parse
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato

EMPRESAS = ("assesi",)   # valores da coluna `empresa` do orgaos.csv que este robô atende

MESES = {"JANEIRO": 1, "FEVEREIRO": 2, "MARCO": 3, "MARÇO": 3, "ABRIL": 4, "MAIO": 5, "JUNHO": 6, "JULHO": 7,
         "AGOSTO": 8, "SETEMBRO": 9, "OUTUBRO": 10, "NOVEMBRO": 11, "DEZEMBRO": 12}
FOLHA_NORMAL = re.compile(r"^(\d{2})FN$")
VALOR = r"provento|bruto|remunera|l[ií]q"   # alguma coluna de valor na tabela de pessoal
BRUTO = r"provento|bruto|remunera"


class Assesi:
    def __init__(self, http: Http | None = None):
        self.http = http or Http()

    def pagina(self, url: str) -> str:
        st, corpo = self.http.chamar(url, cabecalhos={"Accept": "text/html,application/json;q=0.9,*/*;q=0.8"})
        if st >= 400:
            raise ConnectionError(f"Assesi {url}: {st}")
        return corpo.decode("utf-8", "replace")


# --- ler o HTML ---

def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def opcoes(t: str, nome: str) -> list[tuple[str, str]]:
    """As opções (valor, rótulo) do <select name="nome">; os dois modelos usam aspas diferentes."""
    m = re.search(r"<select[^>]*\bname=[\"']%s[\"'][^>]*>(.*?)(?:</select>|<select)" % re.escape(nome), t, re.S | re.I)
    if not m:
        return []
    return [(html.unescape(v), _texto(r)) for v, r in
            re.findall(r"<option[^>]*\bvalue=[\"']([^\"']*)[\"'][^>]*>([^<]*)", m.group(1), re.I) if v]


def tabela(t: str, marca: str) -> tuple[list[str], list[list[str]]]:
    """Cabeçalhos e linhas da primeira <table> depois de `marca`."""
    i = t.find(marca)
    if i < 0:
        return [], []
    k = t.rfind("<table", 0, i)
    i = k if k >= 0 and t.find(">", k) > i else t.find("<table", i)  # a marca está na própria <table ...> ou antes
    if i < 0:
        return [], []
    j = t.find("</table>", i)
    bloco = t[i:j]
    cab = [_texto(x) for x in re.findall(r"<th[^>]*>(.*?)</th>", bloco, re.S | re.I)]
    corpo = bloco[bloco.find("<tbody"):] if "<tbody" in bloco else bloco
    linhas = [[_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
              for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", corpo, re.S | re.I)]
    return cab, [x for x in linhas if x]


def _coluna(cab: list[str], rx: str) -> int | None:
    for i, c in enumerate(cab):
        if re.search(rx, c, re.I):
            return i
    return None


def _num(v) -> float | None:
    if v is None:
        return None
    s = str(v).replace("R$", "").strip()
    if not re.fullmatch(r"-?[\d.]+(,\d+)?|-?\d+(\.\d+)?", s):
        return None
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    return float(s)


def _cargo_sem_codigo(rotulo: str) -> str:
    return re.sub(r"^\s*[\w.]+\s+-\s+", "", rotulo).strip()


def modelo(t: str) -> str | None:
    if "form-filtros-progressivos" in t:
        return "novo"
    if opcoes(t, "MES") or opcoes(t, "ANO"):
        return "antigo"
    return None


def raiz(orgao: dict) -> list[str]:
    """Os endereços (https://host) onde procurar o portal: o do link do PNTP e o do site, se for outro."""
    out = []
    for u in (orgao.get("link"), orgao.get("site")):
        m = re.match(r"(?:https?://)?([^/?#\s]+)", (u or "").strip())
        if m and f"https://{m.group(1).lower()}" not in out:
            out.append(f"https://{m.group(1).lower()}")
    return out


# --- os meses ---

def meses_do_ano(t: str, campo: str, ano: int) -> list[tuple[int, int, str]]:
    """[(ano, mês, código)] das folhas normais listadas no campo de mês da página."""
    out = []
    for v, _ in opcoes(t, campo):
        m = FOLHA_NORMAL.match(v)
        if m and 1 <= int(m.group(1)) <= 12:
            out.append((ano, int(m.group(1)), v))
    return out


def ultimos_meses(a: Assesi, url_ano, campo_ano: str, campo_mes: str, meses: int, primeira: str
                  ) -> tuple[list[tuple[int, int, str]], int]:
    """Os `meses` últimos meses publicados, do mais novo para o mais velho, e quantos meses há nos anos lidos."""
    anos = sorted({int(v) for v, _ in opcoes(primeira, campo_ano) if re.fullmatch(r"\d{4}", v)}, reverse=True)
    achados: list[tuple[int, int, str]] = []
    for ano in anos:
        achados += meses_do_ano(a.pagina(url_ano(ano)), campo_mes, ano)
        if len(achados) >= meses:
            break
    achados = sorted(set(achados), reverse=True)
    return achados[:meses], len(achados)


# --- modelo antigo ---

def _antigo(a: Assesi, base: str, primeira: str, orgao: dict, meses: int):
    url = base + "/recursoshumanos.php"
    lista, _ = ultimos_meses(a, lambda ano: f"{url}?ANO={ano}", "ANO", "MES", meses, primeira)
    if not lista:
        raise SemConsulta("portal Assesi (modelo antigo) sem folha normal publicada")
    hoje, out, cargos, com_dados = date.today().isoformat(), [], set(), 0
    for ano, mes, cod in lista:
        q = f"{url}?ANO={ano}&MES={cod}"
        t = a.pagina(q)
        if re.search(r"Foram encontrados\s+0\s+registro", t):
            continue   # mês listado, mas sem ninguém (Jardim, Ubajara, Pentecoste, CE)
        com_dados += 1
        do_mes = [(v, _cargo_sem_codigo(r)) for v, r in opcoes(t, "funcao") if mandato(_cargo_sem_codigo(r))]
        cab, _ = tabela(t, 'id="recursoshumanos"')
        if cab and _coluna(cab, VALOR) is None:
            # há portais em que a tabela e a página de cada pessoa só mostram nome, cargo e setor
            raise SemConsulta("portal Assesi (modelo antigo): a folha não mostra valores, só nome, cargo e setor")
        if not opcoes(t, "funcao"):
            raise SemConsulta("portal Assesi (modelo antigo) sem filtro de cargo")
        for valor, rotulo in do_mes:
            cargos.add(rotulo)
            for cab, linha, detalhe in _linhas_antigo(a, f"{q}&funcao={urllib.parse.quote_plus(valor)}"):
                l = _linha_antigo(cab, linha, orgao, f"{ano}-{mes:02d}", q, hoje)
                if l and l.bruto is None and detalhe:
                    # a tabela só tem o líquido (Alto Santo, CE): o bruto está na página da pessoa no mês
                    bruto, liquido = proventos(a.pagina(f"{base}/{detalhe.lstrip('/')}"))
                    l.bruto, l.liquido = bruto, l.liquido if l.liquido is not None else liquido
                if l:
                    out.append(l)
    if not com_dados:
        raise SemConsulta("portal Assesi (modelo antigo): os meses listados não têm nenhum registro")
    return out, lista, cargos, url


def _linhas_antigo(a: Assesi, url: str):
    pag, por_pagina = 0, 0
    while True:
        t = a.pagina(url + (f"&pagina={pag}" if pag else ""))
        cab, linhas = tabela(t, 'id="recursoshumanos"')
        links = detalhes(t)
        for i, x in enumerate(linhas):
            if len(x) >= len(cab) - 1:
                yield cab, x, links[i] if len(links) == len(linhas) else None
        m = re.search(r"Foram encontrados\s+([\d.]+)\s+registro", t)
        total = int(m.group(1).replace(".", "")) if m else 0
        por_pagina = por_pagina or len(linhas)   # 30 no portal; a última página vem menor
        pag += 1
        if not linhas or pag >= math.ceil(total / max(por_pagina, 1)) or pag > 20:
            return


def detalhes(t: str) -> list[str | None]:
    """O link "Mais" (página da pessoa no mês) de cada linha da tabela, na ordem da tabela."""
    i = t.find('id="recursoshumanos"')
    if i < 0:
        return []
    bloco = t[i:t.find("</table>", i)]
    bloco = bloco[bloco.find("<tbody"):] if "<tbody" in bloco else bloco
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", bloco, re.S | re.I):
        if re.search(r"<td", tr, re.I):
            m = re.search(r"href=[\"']([^\"']*recursoshumanos\.php\?id=[^\"']*)", tr)
            out.append(html.unescape(m.group(1)) if m else None)
    return out


def proventos(t: str) -> tuple[float | None, float | None]:
    """(bruto, líquido) da página da pessoa no mês: "Total de Proventos" e "Total Líquido"."""
    txt = _texto(re.sub(r"<script.*?</script>|<style.*?</style>", "", t, flags=re.S | re.I))
    b = re.search(r"total\s+de\s+proventos\s*:?\s*(?:R\$)?\s*([\d.]+,\d{2})", txt, re.I)
    l = re.search(r"total\s+l[ií]quido\s*:?\s*(?:R\$)?\s*([\d.]+,\d{2})", txt, re.I)
    return (_num(b.group(1)) if b else None), (_num(l.group(1)) if l else None)


def _linha_antigo(cab, x, orgao, competencia, fonte, hoje) -> Linha | None:
    ic = _coluna(cab, r"^cargo|^fun[cç][aã]o")
    if ic is None or ic >= len(x):
        return None
    m = mandato(x[ic])
    if not m:
        return None
    pega = lambda rx: x[i] if (i := _coluna(cab, rx)) is not None and i < len(x) else None  # noqa: E731
    return Linha(
        ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
        orgao=orgao["orgao"], empresa="assesi", mandato=m, nome=(pega(r"funcion|^nome|servidor") or "").strip(),
        cargo=x[ic].strip(), competencia=competencia, bruto=_num(pega(r"provento|bruto|remunera")),
        liquido=_num(pega(r"^l[ií]q")), situacao=(pega(r"situa") or "").strip(), fonte=fonte, coletado_em=hoje)


# --- modelo novo ---

# Em alguns portais do modelo novo o cargo chega sem as primeiras letras, na lista e na página da pessoa
# ("EADOR(A) 111" = "VEREADOR(A)"; Câmara de Apuiarés, CE). Só o vereador é reconhecido assim: um "VICE-PREFEITO"
# cortado vira "PREFEITO", e isso o robô não pode desfazer.
_VEREADOR_CORTADO = re.compile(r"^\s*(?:ER|R)?EADOR(A|ES|AS)?\b")


def mandato_novo(cargo: str) -> str | None:
    return mandato(cargo) or ("vereador" if _VEREADOR_CORTADO.search(cargo.upper()) else None)


def _campo(r: dict, rx: str):
    """O valor da primeira chave da linha exportada cujo nome casa com `rx` (os nomes variam de portal a portal)."""
    for k, v in r.items():
        if re.search(rx, k, re.I):
            return v
    return None


def historico(t: str) -> dict[tuple[int, int], float | None]:
    """{(ano, mês): remuneração} da folha normal, lido do histórico funcional da página da pessoa."""
    cab, linhas = tabela(t, "HISTÓRICO FUNCIONAL") if "HISTÓRICO FUNCIONAL" in t else tabela(t, 'id="table-1"')
    ic, it = _coluna(cab, r"compet"), _coluna(cab, r"tipo")
    iv = _coluna(cab, r"remunera") if _coluna(cab, r"remunera") is not None else _coluna(cab, r"sal[aá]rio|bruto")
    out = {}
    if ic is None or iv is None:
        return out
    for x in linhas:
        if max(ic, iv) >= len(x) or (it is not None and it < len(x) and "NORMAL" not in x[it].upper()):
            continue
        m = re.fullmatch(r"([A-Za-zÇç]+)\s*/\s*(\d{4})", x[ic].strip())
        mes = MESES.get(m.group(1).upper()) if m else None
        if mes and (int(m.group(2)), mes) not in out:
            out[(int(m.group(2)), mes)] = _num(x[iv])
    return out


def ler_exportacao(t: str) -> list:
    """A lista exportada. O portal escreve uma pessoa por linha e às vezes esquece a vírgula entre duas (Câmara de
    Sobral, jul/2026): aí cada linha é lida sozinha."""
    try:
        return json.loads(t or "[]")
    except ValueError:
        pass
    out = []
    for linha in t.splitlines():
        linha = linha.strip().rstrip(",")
        if linha.startswith("{"):
            try:
                out.append(json.loads(linha))
            except ValueError:
                continue
    if not out:
        raise SemConsulta("portal Assesi (modelo novo): a exportação não é JSON")
    return out


def exportacao_quebrada(dados: list) -> bool:
    """O mês publicado com o mesmo nome em todas as linhas (Câmara de Mesquita, RJ, set/2026: 100 linhas, todas com o
    mesmo funcionário e o líquido igual à remuneração; a página do mês mostra o mesmo). Esse mês não conta."""
    nomes = [str(_campo(r, r"^funcion|^nome") or "").strip() for r in dados if isinstance(r, dict)]
    return len(nomes) >= 5 and len(set(nomes)) == 1


def _novo(a: Assesi, base: str, primeira: str, orgao: dict, meses: int):
    url = base + "/recursoshumanos"
    hoje, cargos = date.today().isoformat(), set()
    vistos: dict[tuple[int, int], list[dict]] = {}   # (ano, mês) -> eleitos da lista do mês
    lista, quebrados, lidos, pedir = [], [], set(), meses
    while True:   # um mês quebrado é trocado pelo mês anterior a todos os já lidos
        candidatos, _ = ultimos_meses(a, lambda ano: f"{url}?ano={ano}", "ano", "mes", pedir, primeira)
        novos = [c for c in candidatos if c not in lidos]
        for ano, mes, cod in novos:
            lidos.add((ano, mes, cod))
            dados = ler_exportacao(a.pagina(f"{url}/export?exp=json&ano={ano}&mes={cod}"))
            if exportacao_quebrada(dados):
                quebrados.append((ano, mes, cod))
                continue
            lista.append((ano, mes, cod))
            eleitos = [r for r in dados if isinstance(r, dict) and mandato_novo(str(r.get("Cargo") or ""))]
            vistos[(ano, mes)] = eleitos
            cargos |= {str(r["Cargo"]).strip() for r in eleitos}
        if not novos or not quebrados or len(lista) >= meses:
            break
        pedir = meses + len(quebrados)
    if not lista:
        raise SemConsulta("portal Assesi (modelo novo) sem folha normal publicada" +
                          (" que preste: os meses vêm com o mesmo nome em todas as linhas" if quebrados else ""))
    # Quando o portal mostra os valores, a exportação já traz remuneração e líquido. Senão, a página de cada pessoa
    # traz a remuneração do ano inteiro: uma visita por pessoa e ano.
    valores: dict[tuple[str, int], dict] = {}
    for (ano, mes), eleitos in sorted(vistos.items(), reverse=True):
        for r in eleitos:
            mat = str(_campo(r, r"^matr") or "").strip()
            if mat and _campo(r, BRUTO) is None and (mat, ano) not in valores:
                pessoa = f"{url}/{urllib.parse.quote(mat)}_{mes:02d}_{ano}_FN_?id_ano={ano}"
                valores[(mat, ano)] = historico(a.pagina(pessoa))
    out = []
    for (ano, mes), eleitos in vistos.items():
        for r in eleitos:
            mat = str(_campo(r, r"^matr") or "").strip()
            cargo = str(r["Cargo"]).strip()
            if _campo(r, BRUTO) is not None:
                bruto, liquido = _num(_campo(r, BRUTO)), _num(_campo(r, r"^l[ií]q"))
            else:
                bruto, liquido = valores.get((mat, ano), {}).get((ano, mes)), None
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="assesi", mandato=mandato_novo(cargo),
                nome=str(_campo(r, r"^funcion|^nome") or "").strip(), cargo=cargo, competencia=f"{ano}-{mes:02d}",
                bruto=bruto, liquido=liquido, situacao="", fonte=f"{url}?ano={ano}&mes={mes:02d}FN",
                coletado_em=hoje))
    return out, lista, cargos, url


# --- entrada ---

def abrir(a: Assesi, orgao: dict) -> tuple[str, str, str]:
    """(endereço base, modelo, HTML da primeira página) do portal do órgão."""
    falhas = []
    for base in raiz(orgao):
        for caminho in ("/recursoshumanos.php", "/recursoshumanos"):
            try:
                t = a.pagina(base + caminho)
            except ConnectionError as e:
                falhas.append(str(e))
                continue
            m = modelo(t)
            if m:
                return base, m, t
            falhas.append(f"{base}{caminho}: sem filtro de mês")
    if falhas and all("sem filtro" in f or ": 404" in f for f in falhas):
        raise SemConsulta("portal Assesi sem a consulta de recursos humanos (" + "; ".join(falhas)[:200] + ")")
    raise ConnectionError("; ".join(falhas)[:300] or "sem link")


def coletar(orgao: dict, meses: int, a: Assesi | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    a = a or Assesi()  # um cliente por órgão: cada um com sua pausa
    base, mod, primeira = abrir(a, orgao)
    linhas, lista, cargos, url = (_novo if mod == "novo" else _antigo)(a, base, primeira, orgao, meses)
    resumo = {"consulta": f"{url} ({mod})", "meses_publicados": len(lista),
              "ultimo_mes": f"{lista[0][0]}-{lista[0][1]:02d}" if lista else "",
              "cargos": "; ".join(sorted(cargos))}
    return linhas, resumo
