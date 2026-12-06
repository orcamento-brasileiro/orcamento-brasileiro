"""Robô dos órgãos que exportam a folha do mês em CSV num endereço que só muda pelo ano e pelo mês, cada um num
sistema próprio (sem empresa de portal com outros clientes conhecidos). Achados em 06/12/2026, no lote G2:

- Câmara de Itapeva (SP): `/site/transparencia/rh/remuneracao/lista/csv?nome=&mes=M&ano=AAAA` (o botão "CSV" da
  página "Remuneração"), com Referência, Nome (abreviado), Cargo, Vencimentos, Descontos e Líquido;
- Câmara de Ourilândia do Norte (PA): `/folha-de-pagamento/export?type=csv&ano=AAAA&mes=M`, com Nome, Cargo,
  Vínculo, Bruto, Descontos e Líquido (e o CPF mascarado, que o robô não lê);
- Prefeitura de São Sebastião da Vargem Alegre (MG): `/pessoal/folha-salarial?ano=AAAA&mes=MM&q=&formato=csv` (o
  "Exportar CSV" da página "Folha salarial"), com Servidor, Cargo, Tipo de pagamento, Situação e as remunerações bruta
  e líquida. Quando o tipo de pagamento aparece, só fica o "Mensal" (o 13º e as férias saem em linhas à parte);
- Câmara de Goianésia (GO), portal da FluxGov: `/folha-de-pagamento-pd/?matricula=&nome_servidor=&ano=AAAA&mes=MM&
  export_format=csv`, com Nome, Cargo/Funcao, Tipo de Folha ("Normal"), Proventos e Descontos, sem coluna de líquido:
  o líquido é proventos menos descontos;
- Câmara de Pradópolis (SP): `/transparencia/recursos-humanos/relacao-nominal?mes=M&exercicio=AAAA&nome=`, uma
  tabela HTML (não CSV) com Nome, Cargo, Lotação, Admissão, Vínculo, Remuneração, Descontos, Líquido e Situação: a
  primeira tabela da página é lida como a planilha (o cabeçalho pelos `<th>`);
- Câmara de Inimutaba (MG): `/?pm_conjunto=folha&formato=csv&ano=AAAA&periodo=mMM`, com Mês, Nome, Cargo / função,
  Vínculo, Remuneração bruta, Descontos e Valor líquido (em 06/12/2026 só maio de 2026 estava publicado).

Sem captcha nem login. A Câmara de Itapeva às vezes recusa (403) depois de alguns meses seguidos: o robô espera e
pede de novo uma vez. O endereço de cada órgão está em `MODELOS`, pelo host do link (a página que uma pessoa abre).
Mês sem folha volta só o cabeçalho. As colunas são achadas pelo nome do cabeçalho.
"""

from __future__ import annotations

import csv
import html
import io
import re
import time
import urllib.parse

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("planilha-mensal",)
ESPERA = 20   # segundos antes de pedir de novo um mês recusado (403/429)
espera = time.sleep
MODELOS = {
    "www.camaraitapeva.sp.gov.br":
        "https://www.camaraitapeva.sp.gov.br/site/transparencia/rh/remuneracao/lista/csv?nome=&mes={mes}&ano={ano}",
    "portal.ourilandiadonorte.pa.leg.br":
        "https://portal.ourilandiadonorte.pa.leg.br/folha-de-pagamento/export?type=csv&ano={ano}&mes={mes}",
    "saosebastiaodavargemalegre.mg.gov.br":
        "https://saosebastiaodavargemalegre.mg.gov.br/pessoal/folha-salarial?ano={ano}&mes={mes:02d}&q=&formato=csv",
    "acessoainformacao.camaragoianesia.go.gov.br":
        "https://acessoainformacao.camaragoianesia.go.gov.br/folha-de-pagamento-pd/?matricula=&nome_servidor=&ano={ano}"
        "&mes={mes:02d}&export_format=csv",
    "www.pradopolis.sp.leg.br":
        "https://www.pradopolis.sp.leg.br/transparencia/recursos-humanos/relacao-nominal?mes={mes}&exercicio={ano}&nome=",
    "inimutaba.mg.leg.br": "https://inimutaba.mg.leg.br/?pm_conjunto=folha&formato=csv&ano={ano}&periodo=m{mes:02d}",
}


def modelo(link: str) -> str:
    host = urllib.parse.urlsplit(link or "").netloc.lower()
    m = MODELOS.get(host) or MODELOS.get("www." + host) or MODELOS.get(host.removeprefix("www."))
    if not m:
        raise SemConsulta(f"o robô não conhece o endereço da planilha mensal deste site ({host or link!r})")
    return m


def _coluna(cab: list[str], *partes: str, sem: tuple[str, ...] = ()) -> int | None:
    for i, c in enumerate(cab):
        if any(p in c for p in partes) and not any(s in c for s in sem):
            return i
    return None


def _celula(x: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip()


def tabela_html(t: str) -> list[list[str]]:
    """A primeira tabela HTML como linhas de células, com o cabeçalho (os `<th>`) na primeira."""
    m = re.search(r"<table.*?</table>", t, re.S | re.I)
    if not m:
        return []
    cab = [_celula(x) for x in re.findall(r"<th[^>]*>(.*?)</th>", m.group(0), re.S | re.I)]
    corpo = [[_celula(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
             for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(0), re.S | re.I)]
    return [cab] + [r for r in corpo if r] if cab else []


def ler(corpo: bytes) -> list[dict]:
    """As linhas do CSV (ou da tabela HTML) como {nome, cargo, bruto, liquido, situacao}; [] se só há o cabeçalho."""
    t = corpo.decode("utf-8-sig", "replace")
    if not t.strip():
        return []
    if t.lstrip().startswith("<"):
        rows = tabela_html(t)
    else:
        sep = ";" if t.split("\n", 1)[0].count(";") >= t.split("\n", 1)[0].count(",") else ","
        rows = list(csv.reader(io.StringIO(t), delimiter=sep))
    if len(rows) < 2:
        return []
    cab = [sem_acento(c).upper() for c in rows[0]]
    i_nome = _coluna(cab, "NOME", "SERVIDOR")
    i_cargo = _coluna(cab, "CARGO")
    i_bruto = _coluna(cab, "BRUT", "VENCIMENTOS", "PROVENTOS", "REMUNERACAO", sem=("LIQUID",))
    i_liq = _coluna(cab, "LIQUID")
    i_desc = _coluna(cab, "DESCONTO")
    i_tipo = _coluna(cab, "TIPO DE PAGAMENTO", "TIPO DE FOLHA")
    i_sit = _coluna(cab, "VINCULO", "SITUACAO")
    if i_nome is None or i_cargo is None or (i_bruto is None and i_liq is None):
        raise SemConsulta(f"a planilha não tem nome, cargo e valor (colunas: {'; '.join(rows[0])[:200]})")
    tipos = {sem_acento(r[i_tipo]).upper() for r in rows[1:] if i_tipo is not None and len(r) > i_tipo}
    out = []
    for r in rows[1:]:
        if len(r) < len(cab) - 1 or not "".join(r).strip():
            continue
        if i_tipo is not None and tipos & {"MENSAL", "NORMAL"} and sem_acento(r[i_tipo]).upper() not in ("MENSAL", "NORMAL"):
            continue
        g = lambda i: r[i].strip() if i is not None and i < len(r) else ""   # noqa: E731
        liq = g(i_liq) or None
        if liq is None and i_liq is None and i_desc is not None and num(g(i_bruto)) is not None:
            liq = round(num(g(i_bruto)) - (num(g(i_desc)) or 0.0), 2)   # sem coluna de líquido: bruto - descontos
        out.append({"nome": g(i_nome), "cargo": g(i_cargo), "bruto": g(i_bruto) or None,
                    "liquido": liq, "situacao": g(i_sit)})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=1.5, tempo=60)
    m = modelo(orgao.get("link") or "")

    def buscar(ano, mes):
        url = m.format(ano=ano, mes=mes)
        st, _, corpo = s.pedir(url)
        if st in (403, 429):   # a Câmara de Itapeva recusa por um tempo quem pede muitos meses seguidos
            espera(ESPERA)
            st, _, corpo = s.pedir(url)
        if st == 404:
            return []
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return ler(corpo)

    return percorrer(orgao, "planilha-mensal", m.split("?")[0], meses, buscar)
