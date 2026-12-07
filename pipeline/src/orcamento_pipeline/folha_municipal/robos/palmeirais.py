"""Robô do site próprio da Câmara de Palmeirais (PI), visto em 07/12/2026:
`palmeirais.pi.leg.br/transparencia/recursos-humanos/folha-pagamento?ano=AAAA` ("Folha de Pagamento").

O site é um app React com TanStack Start (feito no Lovable). A página diz que os dados vêm do "Sagres Folha" do
TCE-PI: são os arquivos XML que a Câmara manda ao Tribunal e depois importa no site. O TCE-PI não publica esses valores:
o "Portal da Cidadania" do Tribunal (sistemas.tce.pi.gov.br/api/portaldacidadania/servidores/<município>/<ano>/lista)
lista só nome, cargo, lotação e vínculo dos servidores do município, sem remuneração, e por isso não serve.

Sem captcha nem login. A tabela da página é enchida por uma "server function" do TanStack:
`POST /_serverFn/<hash>`, com os cabeçalhos `x-tsr-serverFn: true` e `Content-Type: application/json`, e o corpo no
formato do seroval (a biblioteca de serialização do TanStack) com `data` = {ano, mes, q, tipoFolha, sortBy, sortDir,
page, pageSize}. A resposta, também em seroval, tem `result.rows` (id, competência AAAA-MM-01, tipo_folha, bruto,
descontos, inss, irrf, líquido, cargo, lotação, servidor {matrícula, nome}) e `result.total`. Os botões CSV e PDF da
página montam o arquivo no navegador com a mesma chamada (pageSize 5000); não há endereço de exportação.

O hash muda a cada versão do site, e o robô o descobre a cada coleta, como o navegador: na página, o módulo
`transparencia.recursos-humanos.folha-pagamento-*.js`; nele, as funções que ele importa de
`transparencia.functions-*.js`; nesse, o hash de cada uma. O robô experimenta só essas (a lista e o detalhe de uma
linha, as duas de leitura) e fica com a que devolve `rows` com competência e bruto.

O robô pede o ano inteiro de uma vez e lê nome, cargo, competência, tipo, bruto e líquido. Entra só a folha "Normal"
(tipo 0); 13º, férias, rescisão e adiantamento ficam de fora. Em jan/2026 a mesma folha foi importada duas vezes,
uma sem tipo: as linhas sem tipo só valem num mês que não tenha a folha Normal.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:palmeirais.pi.leg.br",)
EMPRESA = "palmeirais"
CAMINHO = "/transparencia/recursos-humanos/folha-pagamento"
POR_PAGINA = 5000
NORMAL = "0"


# --- seroval (o formato do TanStack Start), só o que esta chamada usa ---

def seroval(v, _i: list | None = None) -> dict:
    """Um valor Python (dict, str, número, bool, None) no formato JSON do seroval."""
    i = _i if _i is not None else [0]
    if v is None:
        return {"t": 2, "s": 1}            # undefined
    if isinstance(v, bool):
        return {"t": 2, "s": 2 if v else 3}
    if isinstance(v, (int, float)):
        return {"t": 0, "s": v}
    if isinstance(v, str):
        return {"t": 1, "s": v}
    if isinstance(v, dict):
        n = i[0]
        i[0] += 1
        return {"t": 10, "i": n, "p": {"k": list(v), "v": [seroval(x, i) for x in v.values()]}, "o": 0}
    if isinstance(v, (list, tuple)):
        n = i[0]
        i[0] += 1
        return {"t": 9, "i": n, "a": [seroval(x, i) for x in v], "o": 0}
    raise TypeError(f"tipo sem seroval: {type(v)}")


def corpo(data: dict) -> dict:
    return {"t": seroval({"data": data}), "f": 127, "m": []}


def _texto(s):
    # o seroval escapa a string como em JavaScript ("\\u003C", "\\\""); o JSON desfaz
    if isinstance(s, str) and "\\" in s:
        try:
            return json.loads(f'"{s}"')
        except ValueError:
            return s
    return s


def de_seroval(no, refs: dict | None = None):
    """O valor Python de um nó seroval (números, strings, constantes, datas, listas, objetos e referências)."""
    refs = {} if refs is None else refs
    if no is None:
        return None
    t = no.get("t")
    if t == 0:
        return no.get("s")
    if t == 1:
        return _texto(no.get("s"))
    if t == 2:
        return {2: True, 3: False}.get(no.get("s"))   # null, undefined e os números especiais viram None
    if t == 4:
        return refs.get(no.get("i"))
    if t == 5:
        return no.get("s")
    if t == 9:
        a: list = []
        refs[no.get("i")] = a
        a.extend(de_seroval(x, refs) for x in no.get("a") or [])
        return a
    if t in (10, 11):
        o: dict = {}
        refs[no.get("i")] = o
        p = no.get("p") or {}
        for k, x in zip(p.get("k") or [], p.get("v") or []):
            o[_texto(k)] = de_seroval(x, refs)
        return o
    return None


# --- descoberta da server function ---

def base_do_link(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{u.scheme or 'https'}://{u.netloc}"


def modulo_da_folha(pagina: str) -> str:
    m = re.search(r'["\'](/assets/transparencia\.recursos-humanos\.folha-pagamento-[\w-]+\.js)["\']', pagina)
    if not m:
        raise SemConsulta("a página da folha não carrega o módulo transparencia.recursos-humanos.folha-pagamento")
    return m.group(1)


def importadas(modulo: str) -> tuple[str, list[str]]:
    """O arquivo de funções e os nomes exportados que o módulo da folha importa dele."""
    m = re.search(r'import\s*\{([^}]*)\}\s*from\s*"\./(transparencia\.functions-[\w-]+\.js)"', modulo)
    if not m:
        raise SemConsulta("o módulo da folha não importa as funções do servidor (transparencia.functions)")
    nomes = [p.split(" as ")[0].strip() for p in m.group(1).split(",") if p.strip()]
    return m.group(2), nomes


def hashes(funcoes: str) -> dict[str, str]:
    """{nome exportado: hash} do arquivo de funções (`const d=e({method:"POST"}).handler(a("<hash>"))` + export)."""
    por_var = {v: h for v, h in re.findall(
        r'([\w$]+)\s*=\s*[\w$]+\(\{method:"(?:POST|GET)"\}\)\.handler\([\w$]+\("([0-9a-f]{16,})"\)\)', funcoes)}
    m = re.search(r"export\s*\{([^}]*)\}", funcoes)
    out = {}
    for par in (m.group(1).split(",") if m else []):
        local, _, nome = par.strip().partition(" as ")
        nome = nome.strip() or local.strip()
        if local.strip() in por_var:
            out[nome] = por_var[local.strip()]
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    base = base_do_link(orgao.get("link", ""))
    hoje = hoje or date.today()
    s = s or Sessao(pausa=0.5, tempo=90)

    def get(url: str) -> str:
        st, _, c = s.pedir(url)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return c.decode("utf-8", "replace")

    def chamar(hash_: str, data: dict):
        st, _, c = s.pedir(f"{base}/_serverFn/{hash_}", json_corpo=corpo(data), cabecalhos={
            "x-tsr-serverFn": "true", "Accept": "application/json", "Referer": base + CAMINHO})
        if st >= 400:
            return None
        try:
            r = de_seroval(json.loads(c))
        except ValueError:
            return None
        return r.get("result") if isinstance(r, dict) else None

    pagina = get(f"{base}{CAMINHO}?ano={hoje.year}")
    arquivo, nomes = importadas(get(base + modulo_da_folha(pagina)))
    por_nome = hashes(get(f"{base}/assets/{arquivo}"))
    candidatas = [por_nome[n] for n in nomes if n in por_nome]
    if not candidatas:
        raise SemConsulta("não achei o hash da função que lista a folha (o site mudou?)")

    lista: list[str] = []   # o hash que respondeu

    def ano_inteiro(ano: int) -> list[dict]:
        out, pag = [], 1
        while True:
            data = {"ano": ano, "sortBy": "competencia", "sortDir": "desc", "page": pag, "pageSize": POR_PAGINA}
            r = None
            for h in (lista or candidatas):
                r = chamar(h, data)
                if isinstance(r, dict) and isinstance(r.get("rows"), list):
                    if not lista:
                        lista.append(h)
                    break
                r = None
            if r is None:
                raise SemConsulta(f"nenhuma função do servidor devolveu a folha em {base}{CAMINHO}")
            out += [x for x in r["rows"] if isinstance(x, dict)]
            if not r["rows"] or len(out) >= int(r.get("total") or 0):
                return out
            pag += 1

    anos: dict[int, dict[str, list[dict]]] = {}

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in anos:
            por_mes: dict[str, list[dict]] = {}
            for x in ano_inteiro(ano):
                por_mes.setdefault(str(x.get("competencia") or "")[:7], []).append(x)
            anos[ano] = por_mes
        regs = anos[ano].get(f"{ano}-{mes:02d}", [])
        normal = [x for x in regs if str(x.get("tipo_folha")) == NORMAL]
        if not normal:   # a importação sem tipo (jan/2026) só vale sem a folha Normal
            normal = [x for x in regs if x.get("tipo_folha") in (None, "")]
        return [{"nome": (x.get("servidor") or {}).get("nome"), "cargo": x.get("cargo"), "bruto": x.get("bruto"),
                 "liquido": x.get("liquido")} for x in normal]

    fonte = f"{base}{CAMINHO}?ano={hoje.year}"
    linhas, resumo = percorrer(orgao, EMPRESA, fonte, meses, buscar, hoje=hoje)
    for x in linhas:
        x.fonte = f"{base}{CAMINHO}?ano={x.competencia[:4]}"
    resumo["consulta"] = (f"{base}{CAMINHO} (POST /_serverFn/<hash> do TanStack, folha Normal; dados do Sagres Folha "
                          "importados pela Câmara)" + resumo["consulta"][len(fonte):])
    return linhas, resumo
