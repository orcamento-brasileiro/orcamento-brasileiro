"""Robô do portal de remuneração da ADTR Informática (Maranhão): portalremuneracao.com.br e portaldatransparenciama.com.br.

Os dois domínios são o mesmo sistema (Laravel + DataTables, "Desenvolvido por adtrinformatica.com.br"), um
subdomínio por órgão: cmcoelhoneto.portalremuneracao.com.br, barradocorda.portaldatransparenciama.com.br,
pmportofranco.servidores.portaldatransparenciama.com.br.

- A página inicial tem o `<select name="referencia">` com os meses publicados. O valor de cada mês é o texto que o
  órgão digitou ao carregar a folha e varia de um mês para outro no mesmo portal: "10/2026", "02 2026", "12/25".
  O robô pede cada mês com o valor exato da lista (pedir "12/2025" no lugar de "12/25" volta vazio). Há também
  meses por extenso ("dez/24", "jun/24", em Barra do Corda e Cururupu).
- `<portal>/data?referencia=<valor>&nome=&draw=1&start=0&length=N` (o JSON que a tabela da página lê, aberto e sem
  captcha) devolve a folha inteira do mês: nome, cargo_funcao, vinculo, lotacao, tipo_folha, valor (bruto),
  desconto, liquido, em texto "15.031,76". Não há filtro de cargo (o campo de busca da tabela é ignorado): a folha
  vem toda e só os cargos de mandato (comum.mandato) são guardados.
- Só a "Folha Mensal" entra; outras folhas (13º, férias), se aparecerem, ficam de fora e o resumo diz quantas.

A resposta traz um campo `cpf` (vazio nos portais vistos em 12/2026), matrícula, admissão e lotação: nada disso é
lido. Só nome, cargo, vínculo e valores.

Outros portais com nome parecido que NÃO são este sistema: ctrinfo.com.br (CifoRH, com login e reCAPTCHA) e
adtrcloud.com.br (ASP.NET, da mesma ADTR, Castelo do Piauí).
"""

from __future__ import annotations

import html
import json
import re
import urllib.parse
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:portalremuneracao.com.br", "outra:portaldatransparenciama.com.br")
POR_PAGINA = 5000

_SELECT = re.compile(r'<select[^>]*name="referencia"[^>]*>(.*?)</select>', re.S | re.I)
_OPCAO = re.compile(r'<option\s+value="([^"]*)"', re.I)
_AJAX = re.compile(r"""['"]url['"]\s*:\s*['"](https?://[^'"]+/data)['"]""")
_ACAO = re.compile(r'<form[^>]*action="(https?://[^"]+)"[^>]*method="get"', re.I)
_REF = re.compile(r"^\s*(\d{1,2}|[A-Za-z]{3})[^\dA-Za-z]+(\d{2}|\d{4})\s*$")
_MESES = {m: i for i, m in enumerate(("JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT",
                                      "NOV", "DEZ"), 1)}


def base(link: str) -> str:
    """'https://x.portalremuneracao.com.br/22/04/2022?nome=...' -> 'https://x.portalremuneracao.com.br'."""
    s = (link or "").strip()
    if s and "://" not in s:
        s = "https://" + s
    u = urllib.parse.urlsplit(s)
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link!r}")
    return f"https://{u.netloc}"


def mes_da_referencia(valor: str) -> tuple[int, int] | None:
    """'10/2026', '02 2026', '12/25', 'dez/24' -> (ano, mês)."""
    m = _REF.match(html.unescape(valor or ""))
    if not m:
        return None
    g = m.group(1)
    mes, ano = (int(g) if g.isdigit() else _MESES.get(sem_acento(g), 0)), int(m.group(2))
    if len(m.group(2)) == 2:
        ano += 2000
    return (ano, mes) if 1 <= mes <= 12 and 2000 <= ano <= 2100 else None


def referencias(pagina: str) -> list[str]:
    """Os valores do `<select name="referencia">`, na ordem da página."""
    m = _SELECT.search(pagina or "")
    return [html.unescape(v) for v in _OPCAO.findall(m.group(1))] if m else []


def _num(v) -> float | None:
    s = str(v if v is not None else "").replace("R$", "").strip()
    if not s:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _antes(ano: int, mes: int, n: int) -> tuple[int, int]:
    i = ano * 12 + (mes - 1) - n
    return i // 12, i % 12 + 1


def _mensal(tipo: str) -> bool:
    t = sem_acento(tipo or "").strip()
    return not t or "MENSAL" in t or t == "NORMAL"


class Portal:
    def __init__(self, http: Http | None = None):
        self.http = http or Http(pausa=0.5, tempo=120)

    def pagina(self, url: str) -> str:
        st, corpo = self.http.chamar(url, cabecalhos={"Accept": "text/html,*/*"})
        if st >= 400:
            raise ConnectionError(f"{url}: HTTP {st}")
        return corpo.decode("utf-8", "replace")

    def dados(self, url: str, referencia: str, inicio: int, quantos: int) -> dict:
        q = urllib.parse.urlencode({"referencia": referencia, "nome": "", "draw": 1, "start": inicio,
                                    "length": quantos})
        st, corpo = self.http.chamar(f"{url}?{q}", cabecalhos={"X-Requested-With": "XMLHttpRequest"})
        if st >= 400:
            raise ConnectionError(f"{url} ({referencia}): HTTP {st}")
        return json.loads(corpo or b"{}")

    def folha(self, url: str, referencia: str) -> list[dict]:
        """A folha inteira de um mês, página a página, só com os campos que interessam."""
        out, inicio = [], 0
        while True:
            d = self.dados(url, referencia, inicio, POR_PAGINA)
            lote = d.get("data") or []
            # descarta tudo o que não é nome, cargo, vínculo, tipo de folha e valores (CPF, matrícula, datas...)
            out += [{k: r.get(k) for k in ("nome", "cargo_funcao", "vinculo", "tipo_folha", "valor", "liquido")}
                    for r in lote]
            total = int(d.get("recordsFiltered") or d.get("recordsTotal") or 0)
            inicio += len(lote)
            if not lote or inicio >= total:
                return out


def coletar(orgao: dict, meses: int, p: Portal | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    p = p or Portal()
    raiz = base(orgao.get("link"))
    pagina = p.pagina(raiz + "/")
    refs = referencias(pagina)
    if not refs:
        raise SemConsulta(f"{raiz}: a página não tem a lista de meses (referência)")
    url = (m.group(1) if (m := _AJAX.search(pagina)) else raiz + "/data")
    acao = (m.group(1) if (m := _ACAO.search(pagina)) else raiz + "/")

    por_mes: dict[tuple[int, int], list[str]] = {}
    for v in refs:
        if (am := mes_da_referencia(v)):
            por_mes.setdefault(am, []).append(v)
    if not por_mes:
        raise SemConsulta(f"{raiz}: nenhum mês reconhecível na lista ({', '.join(refs[:5])})")
    ultimo = max(por_mes)
    janela = {_antes(*ultimo, n) for n in range(meses)}
    resumo = {"consulta": url, "ultimo_mes": "", "meses_publicados": 0, "cargos": ""}

    hoje = date.today().isoformat()
    out, cargos, publicados, fora = [], set(), set(), 0
    for (ano, mes) in sorted((k for k in por_mes if k in janela), reverse=True):
        vistos = set()
        for valor in por_mes[(ano, mes)]:
            linhas = p.folha(url, valor)
            if linhas:
                publicados.add((ano, mes))
            fonte = f"{acao}?" + urllib.parse.urlencode({"nome": "", "referencia": valor})
            for r in linhas:
                cargo = str(r.get("cargo_funcao") or "").strip()
                mand = mandato(cargo)
                if not mand:
                    continue
                if not _mensal(r.get("tipo_folha")):
                    fora += 1
                    continue
                nome = re.sub(r"\s+", " ", str(r.get("nome") or "")).strip()
                bruto, liquido = _num(r.get("valor")), _num(r.get("liquido"))
                chave = (nome, cargo, bruto, liquido)
                if chave in vistos:   # o mesmo mês com dois valores na lista ("12/25" e "12/2025")
                    continue
                vistos.add(chave)
                cargos.add(cargo)
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"],
                    empresa=orgao.get("empresa") or EMPRESAS[0], mandato=mand, nome=nome, cargo=cargo,
                    competencia=f"{ano}-{mes:02d}", bruto=bruto, liquido=liquido,
                    situacao=str(r.get("vinculo") or "").strip(), fonte=fonte, coletado_em=hoje))
    if publicados:
        u = max(publicados)
        resumo["ultimo_mes"] = f"{u[0]}-{u[1]:02d}"
    resumo["meses_publicados"] = len(publicados)
    resumo["cargos"] = "; ".join(sorted(cargos))
    if fora:
        resumo["consulta"] += f" ({fora} linhas de outras folhas, como 13º e férias, ficaram de fora)"
    return out, resumo
