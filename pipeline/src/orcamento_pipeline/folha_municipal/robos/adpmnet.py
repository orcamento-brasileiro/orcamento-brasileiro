"""Robô da ADPM (adpmnet.com.br): prefeituras e Câmaras de Minas Gerais.

O portal é um Joomla antigo, um só para todos os órgãos, sem captcha e sem login. O órgão vai na própria URL
(`idorg`, `cnpj`, `dsorg`, `brasao`...), e a remuneração de um mês é uma página só, com a folha inteira:
`/index.php?option=com_contpubl&submenu=1&tpformpdf=51&idorg=N&cnpj=...&ano=AAAA&mes=M&...`

A tabela tem Vínculo, "Matrícula - Nome", Cargo/Função, Tipo (folha), Total de Proventos e um link "Detalhe"
(`/index2.php?...&idfun=N&idpcl=N&idgca=N`) com as verbas, os descontos e o "Valor Líquido". A última linha é o total
("Total de Pessoas:"). Mês sem folha vem com o cabeçalho e sem linhas. A tela não mostra CPF; a matrícula e a data de
admissão do detalhe não são guardadas.

Alguns links do PNTP (Câmara de Consolação) apontam para a lista de meses (`tpformtab=jos_coputvcb1`), sem `ano` e
`mes`: o robô monta a URL do mês com o mesmo órgão. A lista mostra todos os meses do ano, publicados ou não; por isso o
último mês publicado é achado voltando a partir do mês corrente.

Só entra a folha mensal (Tipo "Pagamentos"): 13º ("Decimo Terceiro"), diferenças e adiantamentos ficam de fora, para
não somar ao mês. Na Câmara, o vice-presidente e o secretário da Mesa vêm só com o posto ("Vice Presidente Da Câmara");
quem tem vínculo "Agente Político" na Câmara é vereador.
"""

from __future__ import annotations

import html
import re
import urllib.parse
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:adpmnet.com.br",)   # valores da coluna `empresa` do orgaos.csv que este robô atende

BASE = "https://www.adpmnet.com.br"
FOLHA_MENSAL = "PAGAMENTOS"
VOLTAR = 15   # meses para trás, a partir de hoje, à procura do último mês publicado

# O que vem do link do PNTP e identifica o órgão (o resto da URL é montado pelo robô).
_DO_ORGAO = ("brasao", "dsorg", "cnpj", "idorg", "titulo", "dsufe")

_MESES = ("JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
          "NOVEMBRO", "DEZEMBRO")


class Adpm:
    def __init__(self, http: Http | None = None):
        self.http = http or Http(pausa=0.5, tempo=90)

    def pagina(self, url: str) -> str:
        st, corpo = self.http.chamar(url, cabecalhos={"Accept": "text/html,*/*"})
        if st >= 400:
            raise ConnectionError(f"adpmnet {url}: {st}")
        return corpo.decode("utf-8", "replace")


def orgao_da_url(link: str) -> dict:
    """Os parâmetros que identificam o órgão no link do PNTP.

    Alguns links do PNTP vêm copiados do HTML, com `&amp;` no lugar de `&`; o robô desfaz isso antes de ler."""
    link = html.unescape((link or "").strip())
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(link).query, keep_blank_values=True))
    if "adpmnet.com.br" not in (link or "").lower() or not q.get("idorg") or not q.get("cnpj"):
        raise SemConsulta(f"o link não é de uma consulta do adpmnet.com.br com idorg e cnpj: {link}")
    return {k: q[k] for k in _DO_ORGAO if k in q}


def url_mes(org: dict, ano: int, mes: int) -> str:
    q = {"option": "com_contpubl", "submenu": "1", **{k: org[k] for k in ("brasao", "dsorg", "cnpj") if k in org},
         "tpformpdf": "51", "ano": str(ano), "mes": str(mes), "idorg": org["idorg"],
         **{k: org[k] for k in ("titulo", "dsufe") if k in org},
         "nome_mat": "1", "nao_proventos": "0", "nao_descontos": "0", "xts": "0"}
    return f"{BASE}/index.php?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _num(s: str) -> float | None:
    s = (s or "").replace("R$", "").strip()
    if not re.fullmatch(r"-?[\d.]+(,\d+)?", s):
        return None
    return float(s.replace(".", "").replace(",", "."))


def competencia(pagina: str) -> tuple[int, int] | None:
    """'Março de 2026' no cabeçalho da tabela -> (2026, 3)."""
    m = re.search(r"<th[^>]*colspan[^>]*>\s*<strong>\s*([^<]+?)\s*</strong>", pagina)
    if not m:
        return None
    p = re.fullmatch(r"([A-Z]+) DE (\d{4})", sem_acento(_texto(m.group(1))))
    if not p or p.group(1) not in _MESES:
        return None
    return int(p.group(2)), _MESES.index(p.group(1)) + 1


def linhas_da_tabela(pagina: str) -> list[dict]:
    """As linhas da folha: vínculo, nome (sem a matrícula), cargo, tipo, bruto e o link do detalhe."""
    out = []
    for tr in re.findall(r"<tr>\s*(<td.*?)</tr>", pagina, re.S):
        tr = re.sub(r"<!--.*?-->", "", tr, flags=re.S)   # a coluna comentada repete o valor
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(tds) < 5:
            continue
        vinculo, nome, cargo, tipo, bruto = (_texto(t) for t in tds[:5])
        if not nome or sem_acento(vinculo).startswith("TOTAL"):
            continue
        det = re.search(r'href="([^"]*index2\.php[^"]*)"', tr)
        out.append({
            "vinculo": vinculo, "nome": re.sub(r"^\d[\d.]*\s*-\s*", "", nome).strip(), "cargo": cargo,
            "tipo": tipo, "bruto": _num(bruto),
            "detalhe": urllib.parse.urljoin(BASE + "/", html.unescape(det.group(1)).replace(" ", "%20")) if det else "",
        })
    return out


def liquido(pagina: str) -> float | None:
    """O 'Valor Líquido:' da página de detalhe."""
    t = _texto(pagina)
    m = re.search(r"Valor L[ií]quido\s*:?\s*(-?[\d.]+,\d{2})", t)
    return _num(m.group(1)) if m else None


def mandato_adpm(cargo: str, vinculo: str, orgao: str) -> str | None:
    m = mandato(cargo)
    if not m and orgao == "camara" and sem_acento(vinculo).startswith("AGENTE POLITICO"):
        return "vereador"   # Mesa da Câmara: "Vice Presidente Da Câmara", "Secretário"
    return m


def _antes(ano: int, mes: int, n: int) -> tuple[int, int]:
    i = ano * 12 + (mes - 1) - n
    return i // 12, i % 12 + 1


def coletar(orgao: dict, meses: int, a: Adpm | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos `meses` meses até o último publicado. Devolve as linhas e um resumo para o estado."""
    a = a or Adpm()
    hoje = hoje or date.today()
    org = orgao_da_url(orgao.get("link"))
    resumo = {"consulta": f"idorg={org['idorg']}", "ultimo_mes": "", "meses_publicados": 0, "cargos": ""}

    def folha(ano: int, mes: int) -> list[dict]:
        pag = a.pagina(url_mes(org, ano, mes))
        if "com_contpubl" not in pag and "form-filtro-pessoal" not in pag:
            raise ConnectionError(f"adpmnet: a página do mês {mes:02d}/{ano} não é da consulta de remuneração")
        comp = competencia(pag)
        if comp and comp != (ano, mes):
            raise ConnectionError(f"adpmnet: pedi {mes:02d}/{ano} e veio {comp[1]:02d}/{comp[0]}")
        return linhas_da_tabela(pag)

    ultimo, por_mes = None, {}
    for n in range(VOLTAR):
        am = _antes(hoje.year, hoje.month, n)
        linhas = folha(*am)
        if linhas:
            ultimo, por_mes[am] = am, linhas
            break
    if not ultimo:
        raise SemConsulta(f"nenhuma folha publicada nos últimos {VOLTAR} meses (idorg={org['idorg']})")
    for n in range(1, meses):
        am = _antes(*ultimo, n)
        por_mes[am] = folha(*am)

    publicados = sorted((k for k, v in por_mes.items() if v), reverse=True)
    resumo["ultimo_mes"] = f"{ultimo[0]}-{ultimo[1]:02d}"
    resumo["meses_publicados"] = len(publicados)
    coletado_em = hoje.isoformat()
    out, cargos = [], set()
    for ano, mes in publicados:
        fonte = url_mes(org, ano, mes)
        for r in por_mes[(ano, mes)]:
            if sem_acento(r["tipo"]) != FOLHA_MENSAL:
                continue
            mand = mandato_adpm(r["cargo"], r["vinculo"], orgao["orgao"])
            if not mand:
                continue
            cargos.add(r["cargo"])
            liq = liquido(a.pagina(r["detalhe"])) if r["detalhe"] else None
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="adpmnet", mandato=mand,
                nome=r["nome"], cargo=r["cargo"], competencia=f"{ano}-{mes:02d}", bruto=r["bruto"], liquido=liq,
                situacao=r["vinculo"], fonte=fonte, coletado_em=coletado_em))
    resumo["cargos"] = "; ".join(sorted(cargos))
    return out, resumo
