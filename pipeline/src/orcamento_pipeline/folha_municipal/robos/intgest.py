"""Robô da Intgest (intgest.com.br, "SIGL"): sites de Câmaras do Ceará (Caririaçu, Jaguaribe, Uruburetama).

O site da Câmara tem a página `/transparencia/portal-transparencia-recursos-humanos/?ano=AAAA&mes=M` (o botão "Folha
de Pagamento" da página de transparência leva a ela). A tabela da página mostra nome, cargo, vínculo e lotação, sem
valores; os valores estão na exportação da mesma consulta, aberta e sem captcha nem login:
`/transparencia/portal-transparencia-recursos-humanos/export/?ano=AAAA&mes=M&export_parts=1&format=json`, uma lista
com "Nome do Servidor/Vereador", "Cargo / Função", "Vínculo", "Proventos / Bruto (R$)", "Descontos (R$)", "Ano",
"Mês" e "Folha" ("MENSAL" ou o nome do mês; outras folhas, como o 13º, ficam de fora). Não há CPF na resposta.
Mês sem folha volta como lista vazia.

O líquido é o bruto menos os descontos. O presidente da Câmara aparece às vezes só como "PRESIDENTE" com vínculo
"AGENTE POLÍTICO": conta como vereador. O servidor responde 429 quando os pedidos vêm depressa: o robô espera e tenta
de novo.

Versão nova do site (Prefeitura de São Luís do Curu, 06/12/2026): quando a página antiga não existe (404), a
"Remuneração Nominal" fica em `/transparencia/recursos-humanos/remuneracao/`, e a exportação é a mesma página com
`?format=json&periodo=AAAAMM`: {"metadata": {...}, "dados": [{Nome, Matrícula, Folha ("Normal"...), Cargo, Setor,
Lotação, Vínculo, ..., "Remuneração Bruta", "Total Descontos", "Remuneração Líquida"}]}, o mês inteiro. A matrícula
não é lida.
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse

from ..comum import SemConsulta, mandato, sem_acento
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("outra:intgest.com.br",)
CAMINHO = "/transparencia/portal-transparencia-recursos-humanos/"
CAMINHO_NOVO = "/transparencia/recursos-humanos/remuneracao/"
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]


def base(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"órgão sem endereço: {link!r}")
    return f"https://{u.netloc}"


def folha_mensal(r: dict) -> bool:
    f = sem_acento(r.get("Folha") or "").strip()
    return not f or f in ("MENSAL", "NORMAL") or f in MESES


def cargo_de(r: dict, orgao: str) -> str:
    """O cargo como está, ou "VEREADOR PRESIDENTE" para o presidente que vem só como "PRESIDENTE"."""
    cargo = re.sub(r"\s+", " ", str(r.get("Cargo / Função") or "")).strip()
    if (orgao == "camara" and not mandato(cargo) and re.match(r"^(\d+\s*-\s*)?PRESIDENTE\b", sem_acento(cargo))
            and "POLITIC" in sem_acento(r.get("Vínculo") or "")):
        return "VEREADOR PRESIDENTE"
    return cargo


def linhas(dados: list, orgao: str) -> list[dict]:
    out = []
    for r in dados or []:
        if not isinstance(r, dict) or not folha_mensal(r):
            continue
        bruto, desc = num(r.get("Proventos / Bruto (R$)")), num(r.get("Descontos (R$)"))
        out.append({"nome": r.get("Nome do Servidor/Vereador") or "", "cargo": cargo_de(r, orgao), "bruto": bruto,
                    "liquido": round(bruto - desc, 2) if bruto is not None and desc is not None else None,
                    "situacao": str(r.get("Vínculo") or "").strip()})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, espera: float = 20) -> tuple[list, dict]:
    b = base(orgao.get("link") or orgao.get("site"))
    s = s or Sessao(pausa=3)
    url = b + CAMINHO + "export/"

    def buscar(ano, mes):
        q = urllib.parse.urlencode({"ano": ano, "mes": mes, "export_parts": 1, "format": "json"})
        for i in range(4):
            st, _, corpo = s.pedir(f"{url}?{q}")
            if st != 429:
                break
            time.sleep(espera * (i + 1))
        if st == 404:
            raise SemConsulta(f"o site não tem a consulta da folha ({b + CAMINHO})")
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        try:
            dados = json.loads(corpo or b"[]")
        except ValueError:
            raise SemConsulta(f"a exportação da folha não é JSON ({b + CAMINHO})") from None
        return linhas(dados, orgao["orgao"])

    try:
        return percorrer(orgao, "intgest", b + CAMINHO, meses, buscar)
    except SemConsulta as e:
        if "não tem a consulta da folha" not in str(e):
            raise
        return coletar_nova(orgao, meses, s, b, e, espera)


def linhas_nova(dados: list, orgao: str) -> list[dict]:
    out = []
    for r in dados or []:
        if not isinstance(r, dict) or not folha_mensal(r):
            continue
        out.append({"nome": r.get("Nome") or "", "cargo": cargo_de({**r, "Cargo / Função": r.get("Cargo")}, orgao),
                    "bruto": num(r.get("Remuneração Bruta")), "liquido": num(r.get("Remuneração Líquida")),
                    "situacao": str(r.get("Vínculo") or "").strip()})
    return out


def periodos(pagina: str) -> set[tuple[int, int]] | None:
    """{(ano, mês)} do seletor `periodo` da página da remuneração; None se a página não o tiver."""
    i = pagina.find('name="periodo"')
    if i < 0:
        return None
    return {(int(v[:4]), int(v[4:])) for v in re.findall(r'<option[^>]*value="(\d{6})"', pagina[i:pagina.find("</select>", i)])}


def coletar_nova(orgao: dict, meses: int, s: Sessao, b: str, antiga: SemConsulta, espera: float
                 ) -> tuple[list, dict]:
    """A versão nova do site (ver o começo do arquivo)."""
    url = b + CAMINHO_NOVO
    # Período fora da lista da página (o mês corrente, ainda sem folha) devolve o último publicado, sem dizer qual:
    # só se pedem os períodos do <select name="periodo">.
    st, _, corpo = s.pedir(url)
    publicados = periodos(corpo.decode("utf-8", "replace")) if st < 400 else None

    def buscar(ano, mes):
        if publicados is not None and (ano, mes) not in publicados:
            return []
        for i in range(4):
            st, _, corpo = s.pedir(f"{url}?format=json&periodo={ano}{mes:02d}")
            if st != 429:
                break
            time.sleep(espera * (i + 1))
        if st == 404:
            raise antiga
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        try:
            dados = json.loads(corpo or b"{}")
        except ValueError:
            raise SemConsulta(f"a exportação da remuneração não é JSON ({url})") from None
        return linhas_nova(dados.get("dados") if isinstance(dados, dict) else [], orgao["orgao"])

    return percorrer(orgao, "intgest", url, meses, buscar)
