"""Robô do SIGAFI (<órgão>.sigafi.com.br, da Simple System): prefeituras e Câmaras do nordeste de Minas Gerais.

A tela "Folha Mensal" (`/portal/main/Folha/listarFolha/?tipo=todos`) monta a tabela com um GET aberto, sem captcha
nem login, que devolve JSON:

    /portal/main/Folha/ajaxFolha/?&json=true&tipo=todos&lotacao=&cargo=<trecho>&fonte=&nome=&mes=MM&ano=AAAA

Cada item traz nome, cargo, vínculo ("Agente político" para prefeito, vice, secretários e vereadores), valor bruto,
desconto e líquido. O filtro `cargo` é por trecho, sem diferença de maiúsculas: o robô pede um mês por termo de
comum.BUSCA_CARGOS e guarda só os cargos de mandato. Mês ainda não publicado volta como lista vazia.

Em dezembro a mesma pessoa aparece duas vezes no mês (a folha do subsídio e a do 13º, com códigos de folha
diferentes); a lista não diz qual é qual. O robô soma as linhas da pessoa no mês: bruto e líquido são o total pago
naquela competência (como no resumo "Histórico de Remunerações" da tela de detalhe, que soma o adiantamento do 13º
em junho, por exemplo).

O cargo do vice-presidente da Câmara é "VICE PRESIDENTE DA CAMARA MUNICIPAL" (ou só "VICE PRESIDENTE"), com vínculo
"Agente político": é vereador, e o robô o conta como tal (comum.mandato não o reconhece).

A lista não traz CPF; matrícula, lotação e datas de admissão são descartadas. O robô não chama
`/Index/infoGestora/`, que devolve a configuração do órgão (inclusive chaves de integração).
"""

from __future__ import annotations

import json
import re
import urllib.parse
from datetime import date

from ..comum import BUSCA_CARGOS, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:sigafi.com.br",)   # valores da coluna `empresa` do orgaos.csv
AJAX = ("https://{host}/portal/main/Folha/ajaxFolha/?&json=true&tipo=todos&lotacao=&cargo={cargo}&fonte=&nome="
        "&mes={mes:02d}&ano={ano}")
# A tela da fonte. Em 05/12/2026 ela abria sempre em janeiro do ano corrente: mês e ano no link só dizem qual
# competência escolher nos filtros (e "Aplicar").
TELA = "https://{host}/portal/main/Folha/listarFolha/?tipo=todos&mes={mes:02d}&ano={ano}"

_VICE_PRESIDENTE = re.compile(r"^\s*VICE[\s\-_.]*PRESIDENTE\b")


class Sigafi:
    def __init__(self, http: Http | None = None):
        self.http = http or Http(pausa=0.4, tempo=60)

    def json(self, url: str):
        st, corpo = self.http.chamar(url)
        if st >= 400:
            raise ConnectionError(f"SIGAFI {url}: {st} {corpo[:150]!r}")
        try:
            return json.loads(corpo or b"[]")
        except ValueError:
            raise ConnectionError(f"SIGAFI {url}: a resposta não é JSON ({corpo[:80]!r})") from None

    def folha(self, host: str, ano: int, mes: int, cargo: str) -> list[dict]:
        d = self.json(AJAX.format(host=host, cargo=urllib.parse.quote(cargo), mes=mes, ano=ano))
        itens = list(d.values()) if isinstance(d, dict) else list(d or [])
        return [i for i in itens if isinstance(i, dict)]


def host(orgao: dict) -> str:
    """O endereço do portal (cachoeiradepajeu.sigafi.com.br) no link do PNTP ou no site do órgão."""
    for campo in ("link", "site"):
        s = (orgao.get(campo) or "").strip()
        if s and "://" not in s:
            s = "https://" + s
        h = (urllib.parse.urlparse(s).hostname or "").lower()
        if h.endswith(".sigafi.com.br"):
            return h
    raise SemConsulta(f"o link não é de um portal sigafi.com.br: {orgao.get('link')}")


def _antes(ano: int, mes: int, n: int) -> tuple[int, int]:
    i = ano * 12 + (mes - 1) - n
    return i // 12, i % 12 + 1


def _num(v) -> float | None:
    if v is None or str(v).strip() == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        s = str(v).replace("R$", "").strip().replace(".", "").replace(",", ".")
        try:
            return float(s)
        except ValueError:
            return None


def mandato_sigafi(cargo: str, vinculo: str, orgao: str) -> str | None:
    m = mandato(cargo)
    if m:
        return m
    if (orgao == "camara" and _VICE_PRESIDENTE.search(sem_acento(cargo))
            and "POLITIC" in sem_acento(vinculo)):
        return "vereador"
    return None


def eleitos_do_mes(s: Sigafi, h: str, ano: int, mes: int, orgao: str) -> list[dict]:
    """Os itens de mandato do mês (um pedido por termo de busca, sem repetir o mesmo item)."""
    vistos, out = set(), []
    for termo in BUSCA_CARGOS:
        for it in s.folha(h, ano, mes, termo):
            chave = it.get("id") or (it.get("codigo"), it.get("nome"), it.get("cargo"))
            if chave in vistos:
                continue
            vistos.add(chave)
            if mandato_sigafi(str(it.get("cargo") or ""), str(it.get("vinculo") or ""), orgao):
                out.append(it)
    return out


def _somar(a: float | None, b: float | None) -> float | None:
    if a is None and b is None:
        return None
    return round((a or 0.0) + (b or 0.0), 2)


def coletar(orgao: dict, meses: int, s: Sigafi | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    s = s or Sigafi()
    h = host(orgao)
    tipo = orgao["orgao"]
    resumo = {"consulta": h, "ultimo_mes": "", "meses_publicados": 0, "cargos": ""}

    # O último mês com eleitos: procura para trás a partir do mês corrente (o portal lista até o ano que vem).
    hoje = date.today()
    ultimo, por_mes = None, {}
    for n in range(15):
        a, m = _antes(hoje.year, hoje.month, n)
        itens = eleitos_do_mes(s, h, a, m, tipo)
        if itens:
            ultimo, por_mes[(a, m)] = (a, m), itens
            break
    if not ultimo:
        return [], resumo
    for n in range(1, meses):
        a, m = _antes(*ultimo, n)
        por_mes[(a, m)] = eleitos_do_mes(s, h, a, m, tipo)

    publicados = sorted((k for k, v in por_mes.items() if v), reverse=True)
    resumo["ultimo_mes"] = f"{ultimo[0]}-{ultimo[1]:02d}"
    resumo["meses_publicados"] = len(publicados)
    coletado = hoje.isoformat()
    out, cargos = [], set()
    for ano, mes in publicados:
        # uma linha por pessoa e cargo no mês; em dezembro o 13º vem como outra folha e é somado
        juntos: dict[tuple[str, str], Linha] = {}
        for it in por_mes[(ano, mes)]:
            cargo = str(it.get("cargo") or "").strip()
            vinculo = str(it.get("vinculo") or "").strip()
            nome = str(it.get("nome") or "").strip()
            bruto, liquido = _num(it.get("valor_bruto")), _num(it.get("valor_liquido"))
            cargos.add(cargo)
            if (nome, cargo) in juntos:
                x = juntos[(nome, cargo)]
                x.bruto, x.liquido = _somar(x.bruto, bruto), _somar(x.liquido, liquido)
                continue
            juntos[(nome, cargo)] = Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=tipo, empresa="sigafi",
                mandato=mandato_sigafi(cargo, vinculo, tipo), nome=nome, cargo=cargo,
                competencia=f"{ano}-{mes:02d}", bruto=bruto, liquido=liquido, situacao=vinculo,
                fonte=TELA.format(host=h, mes=mes, ano=ano), coletado_em=coletado)
        out += juntos.values()
    resumo["cargos"] = "; ".join(sorted(cargos))
    return out, resumo
