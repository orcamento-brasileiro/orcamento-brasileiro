"""Robô da Ágape Sistemas: sites próprios das prefeituras e Câmaras (61 em SE, 10 no ES, 1 em AL no PNTP 2026).

A Ágape tem dois modelos de portal, sem captcha nem login:

**Modelo SE** (Sergipe e Alagoas; página `/portal/RecursosHumanos/FolhaPagamento` ou o mesmo portal dentro de um
iframe, `agportal.prd.sitesagapesistemas.com.br/embed/v1/<alias>/folha`):
1. A página traz a lista de órgãos do município (`<select name="base">`: prefeitura, fundos, Câmara), cada um com um
   número de "base", e os meses publicados (`AG_PORTAL_COMPETENCIAS = {mesesPorAno: {...}}`).
2. O botão "Exportar CSV" chama o serviço central da Ágape:
   `agtransparenciarhserviceprd.agapesistemas.com.br/<base>/rh/relatorios/relacao_vinculos_oc?mes=&ano=&funcao=...`
   e devolve a folha do mês inteira (sem paginação), com o cargo numa linha e a pessoa na linha seguinte. O CPF vem
   mascarado; o robô não guarda. As colunas mudam de lugar de um órgão para outro, então a leitura acha o par mês/ano
   e os valores "R$" depois dele (salário base, bruto, descontos legais, líquido).
3. Na prefeitura o robô pede só os cargos com "PREFEIT" (o filtro `funcao` busca um trecho do cargo); na Câmara a folha
   é pequena e vem inteira, para não perder nomes como "PARLAMENTAR".

**Modelo ES** (Espírito Santo; página `/transparencia/rh/servidores`, CodeIgniter):
1. A lista filtra por cargo (`?cargo=VEREADOR&situacao=`), 20 por página (`/servidores/20?...`); os nomes dos cargos
   estão no `<select id="cargo">`. Cada pessoa tem um link "Rendimentos" (`/rh/rendimento/<matrícula>/<x>?comp_ano=`).
2. A página de rendimentos traz o ano inteiro: uma linha por verba e as linhas "Total de Vencimentos" (bruto) e
   "Total Líquido", de janeiro a dezembro. O 13º vem somado no mês em que foi pago; o robô avisa na `situacao`.

O identificador do robô (`UA`, com o nome do projeto) vai em UTF-8: em latin-1 (o padrão do urllib) alguns servidores do ES respondem 403.
"""

from __future__ import annotations

import csv
import html
import io
import json
import re
import urllib.parse
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("agape", "outra:sitesagapesistemas.com.br")  # o 2º: link direto para o portal da Ágape (o apelido vem no link)

# A Ágape aceita o robô identificado pelo nome do projeto, então ele não usa o comum.UA (de navegador desde a Núcleo Gov).
UA = "Mozilla/5.0 (compatible; orcamentobrasileiro.com.br; dados públicos de transparência)"
UA_UTF8 = UA.encode("utf-8").decode("latin-1")  # o http.client manda latin-1: assim os bytes saem em UTF-8
CABECALHOS = {"User-Agent": UA_UTF8, "Accept": "*/*"}
EMBED = "https://agportal.prd.sitesagapesistemas.com.br/embed/v1/{alias}/folha"
SERVICO = ("https://agtransparenciarhserviceprd.agapesistemas.com.br/{base}/rh/relatorios/relacao_vinculos_oc"
           "?regime=&matricula=&lotacao=&nome=&funcao={funcao}&mes={mes}&ano={ano}&total=99&docType=csv")
FOLHA_SE = "/portal/RecursosHumanos/FolhaPagamento"


class Agape:
    """As chamadas ao portal. Os testes trocam `pagina` por respostas falsas."""

    def __init__(self, http: Http | None = None, http_csv: Http | None = None):
        # Primeira visita curta: um site fora do ar não pode prender a coleta. O CSV do serviço demora mais.
        self.http = http or Http(pausa=0.5, tentativas=2, tempo=20)
        self.http_csv = http_csv or Http(pausa=0.5, tentativas=2, tempo=180)
        self._visto: dict[str, tuple[int, str]] = {}  # a página achada é lida de novo na coleta

    def pagina(self, url: str, csv_: bool = False) -> tuple[int, str]:
        if csv_:
            st, corpo = self.http_csv.chamar(url, cabecalhos=CABECALHOS)
            return st, corpo.decode("latin-1")
        if url not in self._visto:
            st, corpo = self.http.chamar(url, cabecalhos=CABECALHOS)
            self._visto[url] = (st, corpo.decode("utf-8", "replace"))
        return self._visto[url]


# --- números e textos ---

def _num(s) -> float | None:
    """'R$ 10.432,39', '10,000.00', '0,00', '7494.52' -> float. O ES mistura o formato brasileiro e o americano."""
    if s is None:
        return None
    s = re.sub(r"[^\d,.\-]", "", str(s))
    if not re.search(r"\d", s):
        return None
    ult = max(s.rfind(","), s.rfind("."))
    if ult >= 0 and len(s) - ult - 1 in (1, 2):  # o último separador é o decimal
        inteiro, dec = s[:ult], s[ult + 1:]
        s = re.sub(r"[,.]", "", inteiro) + "." + dec
    else:
        s = re.sub(r"[,.]", "", s)
    try:
        return float(s)
    except ValueError:
        return None


def _texto(h: str) -> str:
    h = re.sub(r"<script.*?</script>|<style.*?</style>", " ", h, flags=re.S | re.I)
    h = re.sub(r"\sdata-content=\"[^\"]*\"|\sdata-content='[^']*'", " ", h)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def _origem(url: str) -> str:
    u = urllib.parse.urlsplit(url or "")
    return f"{u.scheme}://{u.netloc}" if u.netloc else ""


_VEREADOR_CAMARA = re.compile(r"^\s*(PARLAMENTAR\b|PRESIDENTE\s+(DA\s+)?(CAMARA|CM[A-Z]{0,3}\b|DO\s+LEGISLATIVO))")


def eleito(cargo: str, funcao: str = "", orgao: str = "") -> str | None:
    """comum.mandato no cargo ou na função. Na Câmara também são vereadores "PARLAMENTAR" (São Cristóvão/SE) e
    "PRESIDENTE CMG" (Guarapari/ES)."""
    m = mandato(cargo) or mandato(funcao)
    if not m and orgao == "camara" and _VEREADOR_CAMARA.match(sem_acento(cargo)):
        return "vereador"
    return m


# --- modelo SE ---

def bases(pagina: str) -> list[dict]:
    """As opções do <select name="base">: número, tipo (PM, FM, CM ou vazio), nome e se vem marcada."""
    m = re.search(r"<select[^>]*name=\"base\"[^>]*>(.*?)</select>", pagina, re.S)
    if not m:
        return []
    out = []
    for op in re.finditer(r"<option([^>]*)>(.*?)</option>", m.group(1), re.S):
        attrs = op.group(1)
        v = re.search(r"value=\"(\d+)\"", attrs)
        if not v:
            continue
        t = re.search(r"data-base=\"(\w*)\"", attrs)
        out.append({"base": v.group(1), "tipo": t.group(1) if t else "", "nome": _texto(op.group(2)),
                    "marcada": "selected" in attrs})
    return out


def meses_publicados(pagina: str) -> list[tuple[int, int]]:
    """(ano, mês) do mais novo para o mais velho, de AG_PORTAL_COMPETENCIAS.mesesPorAno."""
    m = re.search(r"mesesPorAno\s*:\s*(\{(?:[^{}]|\{[^{}]*\})*\})", pagina)
    if not m:
        return []
    try:
        d = json.loads(m.group(1))
    except ValueError:
        return []
    return sorted(((int(a), int(ms)) for a, mm in d.items() for ms in (mm or {})), reverse=True)


def escolher_base(opcoes: list[dict], orgao: str) -> dict | None:
    if orgao == "camara":
        boas = [o for o in opcoes if o["tipo"] == "CM" or re.search(r"CAMARA|LEGISLATIV", sem_acento(o["nome"]))]
    else:
        boas = [o for o in opcoes if o["tipo"] == "PM"] or \
               [o for o in opcoes if re.search(r"PREFEITURA|\bPREF\b|\bPM\b", sem_acento(o["nome"]))]
    boas.sort(key=lambda o: not o["marcada"])
    return boas[0] if boas else None


def aliases(pagina: str) -> list[str]:
    """Os apelidos do órgão no portal da Ágape que aparecem numa página (formulário, link ou iframe)."""
    achados = re.findall(r"name=\"alias\"\s+value=\"([a-z0-9_]+)\"", pagina, re.I)
    achados += re.findall(r"[?&](?:amp;)?alias=([a-z0-9_]+)", pagina, re.I)
    achados += re.findall(r"/embed/v1/([a-z0-9_]+)/folha", pagina, re.I)
    return list(dict.fromkeys(a.lower() for a in achados))


def alias_do_diario(pagina: str) -> list[str]:
    """O diário oficial da Ágape usa o mesmo apelido (agdiariowebprd.agapesistemas.com.br/publico/<alias>)."""
    return list(dict.fromkeys(a.lower() for a in re.findall(r"agdiariowebprd\.agapesistemas\.com\.br/publico/([a-z0-9_]+)",
                                                            pagina, re.I)))


_CPF = re.compile(r"[\d*]{3}\.[\d*]{3}\.[\d*]{3}-[\d*]{2}")
_DATA = re.compile(r"\d{2}/\d{2}/\d{4}")


def ler_csv(texto: str):
    """As pessoas do CSV do serviço. Há dois desenhos, e as colunas não batem com o cabeçalho:

    A: o cargo vem numa linha só dele e a pessoa na seguinte: CPF; matrícula; nome; admissão; vínculo; secretaria;
       horas; mês; ano; R$ salário base; R$ bruto; R$ descontos; R$ líquido.
    B: tudo numa linha: CPF; matrícula; nome; admissão; vínculo; secretaria; cargo; função; mês; ano; R$...
       (às vezes sem o salário base). As horas vêm numa linha só com o número.
    Os valores "R$" seguem a ordem dos rótulos do cabeçalho depois de "Ano".

    O CSV é o relatório paginado. Quando a pessoa cai na virada de página, o relatório repete a linha na página
    seguinte com o resto do nome e a mesma matrícula e valores ("MARIA IMPERATRIZ DE" / "MACEDO", Câmara de Tobias
    Barreto/SE, abr/2026): as duas viram uma pessoa só, com o nome inteiro.
    """
    pessoas: list[dict] = []
    quebra = False
    for p in _ler_csv_linhas(texto):
        if p is None:
            quebra = True
            continue
        ant = pessoas[-1] if pessoas else None
        # sinal da virada: a linha "Página x de" (desenho A) ou o nome cortado com um espaço no fim (no desenho B a
        # página nova só muda o número de colunas: "RUSTON LUIZ ZUZARTE DOS " / "SANTOS", Laranjeiras/SE, out/2026)
        if (quebra or (ant and ant["cortado"])) and ant and p["matricula"] and p["matricula"] == ant["matricula"] \
                and all(p[k] == ant[k] for k in ("mes", "ano", "bruto", "liquido")):
            ant["nome"] = f"{ant['nome'].strip()} {p['nome'].strip()}".strip()
            ant["cortado"] = p["cortado"]
        else:
            pessoas.append(p)
        quebra = False
    for p in pessoas:
        yield {k: v for k, v in p.items() if k not in ("matricula", "cortado")}


def _ler_csv_linhas(texto: str):
    """As linhas de pessoa do CSV, na ordem, com a matrícula; None marca uma virada de página ("Página x de")."""
    cargo, funcao, rotulos = "", "", []
    for row in csv.reader(io.StringIO(texto), delimiter=";"):
        cel = [c.strip() for c in row]
        juntos = " ".join(c for c in cel if c)
        if re.search(r"P.gina\b", juntos):
            yield None
            continue
        if re.search(r"\bMatr[ií]cula\b", juntos) and re.search(r"\bAno\b", juntos):
            depois = cel[max(i for i, c in enumerate(cel) if c == "Ano") + 1:]
            rotulos = [sem_acento(c) for c in depois if c]
            continue
        pares = [i for i in range(len(cel) - 1)
                 if re.fullmatch(r"\d{1,2}", cel[i]) and re.fullmatch(r"(19|20)\d\d", cel[i + 1])]
        rs = [c for c in cel if c.startswith("R$")]
        if pares and rs:
            i = pares[-1]
            rs = [c for c in cel[i + 2:] if c.startswith("R$")]
            c = next((k for k, x in enumerate(cel) if _CPF.fullmatch(x)), None)
            if c is None:  # sem CPF: a matrícula é o primeiro campo
                c = next(k for k, x in enumerate(cel) if x) - 1
            nome = cel[c + 2] if c + 2 < len(cel) else ""
            adm = c + 3 if c + 3 < len(cel) and _DATA.fullmatch(cel[c + 3]) else c + 2
            meio = [x for x in cel[adm + 1:i] if x and not re.fullmatch(r"[\d.,]+", x)]  # sem as horas
            vinculo = meio[0] if meio else ""
            if len(meio) >= 3:  # desenho B
                cargo_l, funcao_l = meio[2], (meio[3] if len(meio) > 3 else "")
            else:
                cargo_l, funcao_l = cargo, funcao
            val = dict(zip([r for r in rotulos if r], rs)) if len(rotulos) == len(rs) else {}
            bruto = next((v for r, v in val.items() if "BRUT" in r), None)
            liquido = next((v for r, v in val.items() if "LIQ" in r), None)
            so_base = False
            if val and bruto is None:  # o órgão só publica salário base e descontos (Câmara de Cumbe/SE)
                bruto = next((v for r, v in val.items() if "BASE" in r), None)
                so_base = bruto is not None
            if not val:  # sem cabeçalho que bata: [base,] bruto, descontos, líquido
                bruto, liquido = (rs[-3], rs[-1]) if len(rs) >= 3 else (rs[0], None)
            cru = row[c + 2] if c + 2 < len(row) else ""
            yield {"nome": nome, "matricula": cel[c + 1] if c + 1 < len(cel) else "",
                   "cortado": bool(cru.strip()) and cru != cru.rstrip(),
                   "cargo": cargo_l, "funcao": funcao_l, "vinculo": vinculo, "so_base": so_base,
                   "mes": int(cel[i]), "ano": int(cel[i + 1]), "bruto": _num(bruto), "liquido": _num(liquido)}
        elif not rs and re.search(r"[A-Za-z]", juntos) and \
                not re.search(r"Total de Registros|P.gina\b|Recursos Humanos|Apresentados", juntos):
            v = [x for x in cel if x]
            cargo, funcao = v[0], (v[1] if len(v) > 1 else "")


def achar_portal(orgao: dict, a: Agape) -> tuple[str, str]:
    """('se', url da página com bases e meses) ou ('es', raiz .../transparencia/rh). SemConsulta se não achar."""
    link, site = orgao.get("link") or "", orgao.get("site") or ""
    m = re.match(r"(https?://[^?#]*?/transparencia/rh)/servidores", link)
    if m:
        return "es", m.group(1)
    paginas = [link, _origem(link) + FOLHA_SE, site, _origem(site) + FOLHA_SE]
    paginas = [p for p in dict.fromkeys(paginas) if p.startswith("http")]
    vistos, fora, adivinhados = set(), [], []
    for url in paginas:
        try:
            st, pag = a.pagina(url)
        except ConnectionError as e:
            fora.append(f"{url}: {e}")
            continue
        if st != 200:
            continue
        if bases(pag) and meses_publicados(pag):
            return "se", url
        m = re.search(r"(https?://[^\"'?#\s]*?/transparencia/rh)/servidores", pag)
        if m and _origem(m.group(1)) == _origem(url):
            return "es", m.group(1)
        for outra in re.findall(r"(?:src|href)=[\"'](https?://[^\"'?#]+" + FOLHA_SE + r")", pag):
            if outra not in paginas:  # iframe para o portal noutro domínio (Câmara de Estância/SE)
                paginas.append(outra)
        for al in aliases(pag):
            if al not in vistos:
                vistos.add(al)
                if _embed_ok(a, al):
                    return "se", EMBED.format(alias=al)
        adivinhados += alias_do_diario(pag)
    for al in adivinhados:  # o apelido do diário só vale se o nome do órgão bater com a cidade
        if al not in vistos:
            vistos.add(al)
            if _embed_ok(a, al, orgao):
                return "se", EMBED.format(alias=al)
    if fora and len(fora) == len(paginas):
        raise ConnectionError("site fora do ar: " + fora[0][:150])
    raise SemConsulta("não achei a folha da Ágape (só PDF ou outro sistema)")


def _embed_ok(a: Agape, alias: str, orgao: dict | None = None) -> bool:
    try:
        st, pag = a.pagina(EMBED.format(alias=alias))
    except ConnectionError:
        return False
    if st != 200 or not bases(pag) or not meses_publicados(pag):
        return False
    if orgao is None:
        return True
    b = escolher_base(bases(pag), orgao["orgao"])
    palavras = [p for p in sem_acento(orgao["municipio"]).split() if len(p) > 3]
    return bool(b) and any(p in sem_acento(b["nome"]) for p in palavras)


def coletar_se(orgao: dict, meses: int, a: Agape, url: str) -> tuple[list[Linha], dict]:
    st, pag = a.pagina(url)
    if st != 200:
        raise ConnectionError(f"{url}: {st}")
    b = escolher_base(bases(pag), orgao["orgao"])
    if not b:
        raise SemConsulta(f"a lista de órgãos do portal não tem {orgao['orgao']}: "
                          + "; ".join(o["nome"] for o in bases(pag))[:150])
    # O portal publica o 13º como uma folha "mês 13" (dez/2026). Ela não ocupa vaga na janela de meses: vem junto
    # com os meses do ano dela e é gravada em dezembro, com a situação "13º salário".
    publicados = meses_publicados(pag)
    todos = [x for x in publicados if x[1] <= 12][:meses]
    anos = {a for a, _ in todos}
    todos += [x for x in publicados if x[1] == 13 and x[0] in anos]
    resumo = {"consulta": f"{url} base {b['base']}", "meses_publicados": sum(1 for x in todos if x[1] <= 12),
              "ultimo_mes": f"{todos[0][0]}-{todos[0][1]:02d}" if todos else "", "cargos": ""}
    filtro = "" if orgao["orgao"] == "camara" else "PREFEIT"
    hoje, out, cargos, vistos = date.today().isoformat(), [], set(), set()
    for ano, mes in todos:
        st, texto = a.pagina(SERVICO.format(base=b["base"], funcao=filtro, mes=mes, ano=ano), csv_=True)
        if st != 200:
            raise ConnectionError(f"serviço da Ágape {b['base']} {mes}/{ano}: {st}")
        for r in ler_csv(texto):
            m = eleito(r["cargo"], r["funcao"], orgao["orgao"])
            if not m or (r["ano"], r["mes"]) != (ano, mes):
                continue
            cargo = r["cargo"] if (mandato(r["cargo"]) or not mandato(r["funcao"])) else r["funcao"]
            cargos.add(cargo)
            chave = (r["nome"], ano, mes)
            situacao = r["vinculo"] + ("; 13º salário" if mes == 13 else "") + \
                ("; outra linha no mesmo mês" if chave in vistos else "") + \
                ("; bruto = salário base (o portal não mostra o bruto nem o líquido)" if r["so_base"] else "")
            vistos.add(chave)
            out.append(_linha(orgao, m, r["nome"], cargo, ano, min(mes, 12), r["bruto"], r["liquido"],
                              situacao.strip("; "), url, hoje))
    resumo["cargos"] = "; ".join(sorted(cargos))
    return out, resumo


# --- modelo ES ---

def opcoes_cargo(pagina: str) -> list[tuple[str, str]]:
    """(valor do filtro, nome do cargo). Quase sempre o valor é o próprio nome; em Piúma é um código."""
    m = re.search(r"<select[^>]*id=\"cargo\"[^>]*>(.*?)</select>", pagina, re.S)
    if not m:
        return []
    ops = re.findall(r"<option value=['\"]([^'\"]*)['\"][^>]*>(.*?)</option>", m.group(1), re.S)
    return [(html.unescape(v).strip(), _texto(t) or html.unescape(v).strip()) for v, t in ops if v.strip()]


def pessoas(pagina: str) -> list[dict]:
    """As linhas da lista: nome, cargo (se a lista mostra) e o link dos rendimentos."""
    cab = re.search(r"<thead.*?</thead>", pagina, re.S)
    colunas = [sem_acento(_texto(c)) for c in re.findall(r"<th[^>]*>(.*?)</th>", cab.group(0), re.S)] if cab else []
    i_nome = next((i for i, c in enumerate(colunas) if c.startswith("NOME")), None)
    i_cargo = next((i for i, c in enumerate(colunas) if c.startswith("CARGO")), None)
    out = []
    for tr in re.findall(r"<tr class=['\"]treegrid-[^>]*>(.*?)</tr>", pagina, re.S):
        link = re.search(r"href=['\"]([^'\"]*/rh/rendimento/[^'\"]*)['\"]", tr)
        if not link:
            continue
        tr_limpo = re.sub(r"\sdata-content=\"[^\"]*\"|\sdata-content='[^']*'", "", tr)
        cel = [_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr_limpo, re.S)]
        nome = cel[i_nome] if i_nome is not None and i_nome < len(cel) else ""
        if not nome:
            a = re.search(r"<a[^>]*rendimento[^>]*>(.*?)</a>", tr_limpo, re.S)
            nome = _texto(a.group(1)) if a else ""
        out.append({"nome": nome, "cargo": cel[i_cargo] if i_cargo is not None and i_cargo < len(cel) else "",
                    "link": html.unescape(link.group(1))})
    return out


def tem_proxima(pagina: str) -> bool:
    return bool(re.search(r"rel=\"next\"", pagina))


def rendimentos(pagina: str) -> dict[str, list[float | None]]:
    """{'bruto': [jan..dez], 'liquido': [...], '13': [...]} da página de rendimentos do ano."""
    t = _texto(pagina)
    num = r"(?:R\$\s*)?(-?[\d.,]+)"

    def linha(rotulo):
        m = re.search(rotulo + r"\s*:?\s*" + r"\s+".join([num] * 13), t)
        return [_num(x) for x in m.groups()[:12]] if m else None

    return {"bruto": linha(r"Total de Vencimentos"), "liquido": linha(r"Total L[ií]quido"),
            "13": linha(r"13\s*(?:°|º|o)?\s*Sal[aá]rio")}


def _ano_do_link(link: str) -> int | None:
    m = re.search(r"comp_ano=(\d{4})", link)
    return int(m.group(1)) if m else None


def _com_ano(link: str, ano: int) -> str:
    if "comp_ano=" in link:
        return re.sub(r"comp_ano=\d*", f"comp_ano={ano}", link)
    return link + ("&" if "?" in link else "?") + f"comp_ano={ano}"


def listar_es(a: Agape, raiz: str, cargo: str) -> list[dict]:
    out, offset = [], 0
    q = urllib.parse.urlencode({"cargo": cargo, "situacao": ""})
    for _ in range(50):
        url = f"{raiz}/servidores/{offset or ''}?{q}"
        st, pag = a.pagina(url)
        if st != 200:
            raise ConnectionError(f"{url}: {st}")
        lote = pessoas(pag)
        out += lote
        if not lote or not tem_proxima(pag):
            break
        offset += len(re.findall(r"<tr class=['\"]treegrid-", pag))
    return out


def coletar_es(orgao: dict, meses: int, a: Agape, raiz: str) -> tuple[list[Linha], dict]:
    st, pag = a.pagina(raiz + "/servidores/")
    if st != 200:
        raise ConnectionError(f"{raiz}/servidores/: {st}")
    opcoes = opcoes_cargo(pag)
    cargos = [(v, t) for v, t in opcoes if eleito(t, "", orgao["orgao"])]
    if not cargos:  # sem a lista de cargos: tenta os nomes de sempre
        cargos = [(c, c) for c in (["VEREADOR"] if orgao["orgao"] == "camara"
                                   else ["PREFEITO", "VICE-PREFEITO", "VICE PREFEITO"])]
    teto = 60 if orgao["orgao"] == "camara" else 6  # mais gente que isso num cargo: o filtro foi ignorado
    gente: dict[str, dict] = {}
    for valor, nome_cargo in cargos:
        lista = listar_es(a, raiz, valor)
        for p in lista:
            if not p["cargo"] and (not opcoes or len(lista) > teto):  # sem a coluna de cargo, só confia num
                continue                                               # filtro que veio da lista do portal
            p["cargo"] = p["cargo"] or nome_cargo
            if eleito(p["cargo"], "", orgao["orgao"]):
                gente.setdefault(re.sub(r"comp_ano=\d*&?", "", p["link"]), p)
    resumo = {"consulta": raiz + "/servidores", "meses_publicados": 0, "ultimo_mes": "",
              "cargos": "; ".join(sorted({p["cargo"] for p in gente.values()}))}
    if not gente:
        if not opcoes_cargo(pag):
            raise SemConsulta("a lista de servidores do portal não tem o filtro de cargo (lista de cargos vazia)")
        return [], resumo
    anos = sorted({x for x in (_ano_do_link(p["link"]) for p in gente.values()) if x}, reverse=True)
    ano1 = anos[0] if anos else date.today().year
    valores: dict[tuple[str, int], dict] = {}

    def ler(chave, p, ano):
        if (chave, ano) not in valores:
            st, r = a.pagina(_com_ano(p["link"], ano))
            valores[(chave, ano)] = rendimentos(r) if st == 200 else {}
        return valores[(chave, ano)]

    def ativos(ano):
        return {k: p for k, p in gente.items() if (_ano_do_link(p["link"]) or ano) >= ano}

    # o último mês publicado: o mais novo com valor em alguém do ano mais novo
    for k, p in ativos(ano1).items():
        ler(k, p, ano1)
    com_valor = [(ano1, i + 1) for (k, an), v in valores.items() for i, x in enumerate(v.get("bruto") or []) if x]
    if not com_valor:
        return [], resumo
    ultimo = max(com_valor)
    janela, (an, ms) = [], ultimo
    for _ in range(meses):
        janela.append((an, ms))
        an, ms = (an, ms - 1) if ms > 1 else (an - 1, 12)
    for ano in sorted({x for x, _ in janela}, reverse=True):
        for k, p in ativos(ano).items():
            ler(k, p, ano)
    hoje, out, publicados = date.today().isoformat(), [], set()
    for (k, ano), v in sorted(valores.items(), key=lambda kv: kv[0][1]):
        p = gente[k]
        for i in range(12):
            if (ano, i + 1) not in janela:
                continue
            bruto = (v.get("bruto") or [None] * 12)[i]
            liquido = (v.get("liquido") or [None] * 12)[i]
            if not bruto and not liquido:
                continue
            publicados.add((ano, i + 1))
            d13 = (v.get("13") or [None] * 12)[i]
            situacao = f"inclui 13º de R$ {d13:.2f}".replace(".", ",") if d13 else ""
            out.append(_linha(orgao, eleito(p["cargo"], "", orgao["orgao"]), p["nome"], p["cargo"], ano, i + 1,
                              bruto, liquido, situacao, raiz + "/servidores", hoje))
    resumo |= {"meses_publicados": len(publicados), "ultimo_mes": f"{ultimo[0]}-{ultimo[1]:02d}"}
    return out, resumo


# --- comum aos dois ---

def _linha(orgao, m, nome, cargo, ano, mes, bruto, liquido, situacao, fonte, hoje) -> Linha:
    return Linha(ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                 orgao=orgao["orgao"], empresa="agape", mandato=m, nome=re.sub(r"\s+", " ", nome).strip(),
                 cargo=re.sub(r"\s+", " ", cargo).strip(), competencia=f"{ano}-{mes:02d}", bruto=bruto,
                 liquido=liquido, situacao=situacao, fonte=fonte, coletado_em=hoje)


def coletar(orgao: dict, meses: int, a: Agape | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    a = a or Agape()
    modelo, url = achar_portal(orgao, a)
    if modelo == "es":
        return coletar_es(orgao, meses, a, url)
    return coletar_se(orgao, meses, a, url)
