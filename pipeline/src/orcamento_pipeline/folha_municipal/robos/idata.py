"""Robô da IData: portais em `<cidade>.pe.gov.br/transparencia` e `<cidade>.pe.leg.br/transparencia` (Pernambuco).

Como a página faz, sem captcha nem login (tudo por GET):
1. `/transparencia/servidores/folha-pagamentos` tem o link de "Servidores ativos" com o código da unidade
   (`servidoresAtivos?ug-codigo=N&ano=AAAA`). Se a página não tiver, vale o `ug-codigo` do link do PNTP.
2. `/transparencia/servidores/folha-pagamentos/cargo/<ano>?term=PREFEIT` (o autocompletar do campo Cargo) devolve os
   nomes de cargo daquele ano que contêm o trecho, em JSON: [{"label": "VICE PREFEITO", "value": "VICE PREFEITO"}].
3. `servidoresAtivos?ug-codigo=N&ano=AAAA&cargo=<nome exato>&limit=1000` devolve a página com a tabela já pronta num
   `var mydata = [...]` (JSON): todos os meses daquele ano para aquele cargo. O filtro de cargo é pelo nome inteiro.
   Cada linha tem servidor, cargo, competência ("2026/Out"), tipo de folha e os valores ("R$ 8250,00"); os nomes
   das colunas de valor mudam de um portal para outro (provento/liquido ou SALARIO_BRUTO/LIQUIDO). Não há CPF.

Só os cargos de mandato (prefeito, vice, vereador) são pedidos à busca. Fica só a folha normal ("Folha Mensal",
"Normal"); 13º, férias, folha extra e rescisão ficam de fora. Linhas repetidas (o mesmo pagamento carregado duas
vezes) contam uma vez.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from datetime import date

from ..comum import BUSCA_CARGOS, Http, Linha, SemConsulta, mandato

EMPRESAS = ("idata",)   # valores da coluna `empresa` do orgaos.csv que este robô atende
FOLHA = "/transparencia/servidores/folha-pagamentos"
MESES = {"JAN": 1, "FEV": 2, "MAR": 3, "ABR": 4, "MAI": 5, "JUN": 6, "JUL": 7, "AGO": 8, "SET": 9, "OUT": 10,
         "NOV": 11, "DEZ": 12}
HTML = {"Accept": "text/html,application/xhtml+xml"}
XHR = {"Accept": "application/json", "X-Requested-With": "XMLHttpRequest"}
# Folhas que não são o pagamento do mês: 13º, férias, folha extra, rescisão, adiantamento.
FORA = re.compile(r"13|d[eé]cimo|f[eé]rias|extra|rescis|adiant", re.I)
ANOS_ATRAS = 4   # até quantos anos para trás procurar o último ano com folha publicada


class IData:
    def __init__(self, base: str, http: Http | None = None):
        self.base = base.rstrip("/")
        self.http = http or Http(pausa=0.6)

    def pedir(self, caminho: str, cabecalhos: dict) -> str:
        st, corpo = self.http.chamar(self.base + caminho, cabecalhos=cabecalhos)
        if st >= 400:
            raise ConnectionError(f"IData {caminho}: {st}")
        return corpo.decode("utf-8", "replace")

    def ug(self, do_link: str | None) -> str:
        """O código da unidade (prefeitura ou Câmara) no link de Servidores ativos."""
        try:
            s = self.pedir(FOLHA, HTML)
        except ConnectionError:
            s = ""
        m = re.search(r"servidoresAtivos\?ug-codigo=(\d+)", s)
        return m.group(1) if m else (do_link or "")

    def cargos(self, ano: int) -> list[str]:
        """Os nomes de cargo do ano que são de mandato, exatamente como o portal os guarda."""
        achados: list[str] = []
        for termo in BUSCA_CARGOS:
            try:
                r = json.loads(self.pedir(f"{FOLHA}/cargo/{ano}?term={urllib.parse.quote(termo)}", XHR))
            except (ConnectionError, ValueError):
                continue
            for x in r if isinstance(r, list) else []:
                v = x.get("value") if isinstance(x, dict) else None
                if v and v not in achados and mandato(limpar_cargo(v)):
                    achados.append(v)
        return achados

    def tabela(self, ug: str, ano: int, cargo: str | None = None, limite: int = 1000,
               todas: bool = True) -> tuple[list[dict], int]:
        """As linhas (todas as páginas, ou só a primeira) e o total de registros que o portal diz ter."""
        out, pagina = [], 1
        while True:
            q = {"ug-codigo": ug, "ano": ano, "limit": limite}
            if cargo is not None:
                q["cargo"] = cargo
            if pagina > 1:
                q["page"] = pagina
            s = self.pedir(f"{FOLHA}/servidoresAtivos?" + urllib.parse.urlencode(q), HTML)
            linhas = ler_mydata(s)
            total = ler_total(s)
            out += linhas
            # O contador às vezes passa do que a página traz ("1–120 de 120" com 99 linhas): uma página
            # incompleta é a última.
            if (not todas or len(linhas) < limite or total is None or len(out) >= total or pagina >= 50):
                return out, total if total is not None else len(out)
            pagina += 1


def ler_mydata(html: str) -> list[dict]:
    i = html.find("var mydata")
    if i < 0:
        return []
    j = html.find("[", i)
    try:
        d = json.JSONDecoder().raw_decode(html, j)[0]
    except ValueError:
        return []
    return [r for r in d if isinstance(r, dict)]


def ler_total(html: str) -> int | None:
    m = re.search(r"Exibindo\s+[\d.]+\D+[\d.]+\s+de\s+([\d.]+)\s+registro", html)
    if m:
        return int(m.group(1).replace(".", ""))
    return 0 if "var mydata = []" in html else None


def limpar_cargo(cargo: str) -> str:
    """Tira o código grudado na frente ("001PREFEITO", "003 VICE PREFEITO") para reconhecer o mandato."""
    return re.sub(r"^\s*\d+\s*[-.]?\s*", "", cargo or "")


def _mes(competencia: str) -> tuple[int, int] | None:
    c = (competencia or "").strip()
    m = re.fullmatch(r"(\d{4})\s*/\s*([A-Za-zçÇ]{3})\w*", c)
    if m and m.group(2).upper()[:3] in MESES:
        return int(m.group(1)), MESES[m.group(2).upper()[:3]]
    m = re.fullmatch(r"(\d{1,2})\s*/\s*(\d{4})", c)
    if m:
        return int(m.group(2)), int(m.group(1))
    m = re.fullmatch(r"(\d{4})\s*[-/]\s*(\d{1,2})", c)
    return (int(m.group(1)), int(m.group(2))) if m else None


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("R$", "").replace("\xa0", "").strip()
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def _campo(r: dict, rx: str) -> str | None:
    for k in r:
        if re.search(rx, k, re.I):
            return k
    return None


def valores(r: dict) -> tuple[float | None, float | None, float | None]:
    """(bruto, descontos, líquido) com os nomes de coluna de cada portal."""
    kb, kd, kl = _campo(r, r"provento|bruto"), _campo(r, r"desconto"), _campo(r, r"l[ií]quido")
    return (_num(r.get(kb)) if kb else None, _num(r.get(kd)) if kd else None, _num(r.get(kl)) if kl else None)


def base_do_link(link: str, site: str = "") -> tuple[str, str | None]:
    """('https://host', ug-codigo do link ou None)."""
    p = urllib.parse.urlsplit(link or site or "")
    if not p.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    q = urllib.parse.parse_qs(p.query, keep_blank_values=True)
    ug = (q.get("ug-codigo") or [None])[0]
    return f"https://{p.netloc}", ug or None


def coletar(orgao: dict, meses: int, cliente: IData | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    base, ug_link = base_do_link(orgao.get("link", ""), orgao.get("site", ""))
    c = cliente or IData(base)
    ug = c.ug(ug_link)
    fonte = f"{c.base}{FOLHA}/servidoresAtivos?ug-codigo={ug}"
    hoje = date.today()

    # O último ano com folha publicada (o portal guarda um ano por consulta).
    ultimo_ano, mes_da_folha = None, None
    for ano in range(hoje.year, hoje.year - ANOS_ATRAS - 1, -1):
        amostra, total = c.tabela(ug, ano, limite=25, todas=False)
        if total:
            ultimo_ano = ano
            mes_da_folha = max((q for q in (_mes(str(r.get("competencia") or "")) for r in amostra) if q),
                               default=None)
            break
    if ultimo_ano is None:
        raise SemConsulta(f"{fonte}: nenhuma folha publicada de {hoje.year - ANOS_ATRAS} a {hoje.year}")

    # Os cargos de mandato e as linhas, ano a ano, até juntar `meses` meses.
    brutas: list[dict] = []
    cargos: set[str] = set()
    for ano in (ultimo_ano, ultimo_ano - 1, ultimo_ano - 2):
        for cargo in c.cargos(ano):
            cargos.add(cargo.strip())
            linhas, _ = c.tabela(ug, ano, cargo)
            brutas += linhas
        if len({_mes(r.get("competencia", "")) for r in brutas} - {None}) >= meses:
            break

    # Um por pessoa e mês: só a folha normal, sem repetir a mesma linha carregada duas vezes.
    juntos: dict[tuple, dict] = {}
    vistos: set[tuple] = set()
    for r in brutas:
        cargo = str(r.get("cargo") or "").strip()
        m = mandato(limpar_cargo(cargo))
        quando = _mes(str(r.get("competencia") or ""))
        if not m or not quando or FORA.search(str(r.get("tipo") or "")):
            continue
        nome = str(r.get("servidor") or "").strip()
        bruto, desconto, liquido = valores(r)
        uma = (nome, quando, str(r.get("matricula") or ""), bruto, desconto, liquido)
        if uma in vistos:
            continue
        vistos.add(uma)
        k = (nome, quando)
        if k in juntos:  # dois pagamentos normais no mesmo mês: soma
            j = juntos[k]
            j["bruto"] = (j["bruto"] or 0) + (bruto or 0) if (j["bruto"] is not None or bruto is not None) else None
            j["liquido"] = ((j["liquido"] or 0) + (liquido or 0)
                            if (j["liquido"] is not None or liquido is not None) else None)
        else:
            juntos[k] = {"nome": nome, "quando": quando, "cargo": cargo, "mandato": m, "bruto": bruto,
                         "liquido": liquido, "situacao": str(r.get("vinculo") or "").strip()}

    todos_meses = sorted({j["quando"] for j in juntos.values()}, reverse=True)[:meses]
    # O último mês da folha, mesmo quando os eleitos somem dela antes (ex.: o prefeito deixa de aparecer).
    ultimo = max([q for q in (todos_meses[:1] + [mes_da_folha]) if q], default=None)
    escolhidos = set(todos_meses)
    resumo = {"consulta": f"ug-codigo={ug}", "meses_publicados": len(todos_meses),
              "ultimo_mes": f"{ultimo[0]}-{ultimo[1]:02d}" if ultimo else "",
              "cargos": "; ".join(sorted(cargos))}
    out = []
    for j in sorted(juntos.values(), key=lambda j: (j["quando"], j["nome"]), reverse=True):
        if j["quando"] not in escolhidos:
            continue
        ano, mes = j["quando"]
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
            orgao=orgao["orgao"], empresa="idata", mandato=j["mandato"], nome=j["nome"], cargo=j["cargo"],
            competencia=f"{ano}-{mes:02d}", bruto=j["bruto"], liquido=j["liquido"], situacao=j["situacao"],
            fonte=fonte, coletado_em=hoje.isoformat()))
    return out, resumo
