"""Robô dos portais da Siganet (transparencia.<cidade>.ma.gov.br e transparencia.cm<cidade>.ma.gov.br), no Maranhão.

O portal é um CodeIgniter sem captcha nem login (achado em 05/12/2026). A página da folha,
`<portal>/acessoInformacao/folha/folha`, tem o formulário `formFolhaFiltros` com Tipo de Folha (`cboTipoFolha`;
"Folha Mensal (Normal)" é o 1 em todos os 18 órgãos, mas o robô lê o número na página), Ano (`cboAno`), Mês
(`cboMes`, vazio = o ano inteiro), Nome e Cargo/Função (`txtCargoFuncao`, busca por trecho, sem diferenciar
maiúsculas). O POST do formulário guarda os filtros na sessão (cookie `ci_session`) e a tabela vem depois, inteira,
de `<página>/listarFolhaTcePta` (JSON do DataTables, sem paginação no servidor): COMPETENCIA (AAAAMM), TIPO_FOLHA,
NOME, CARGO, LOTACAO, SALARIO_BRUTO, SALARIO_LIQUIDO... Os filtros só valem na mesma sessão: mandá-los direto ao
listar não filtra. Sem sessão, o listar devolve o último mês publicado, sem filtro.

A tabela também tem a coluna MATRICULA_CPF, com o CPF: o robô só copia nome, cargo, competência, tipo de folha e os
dois valores, e descarta o resto da linha na hora.

Por órgão e ano, um pedido por trecho de cargo de mandato (PREFEIT na prefeitura; VEREAD, PRESIDENTE, EDIL e POLITIC
na Câmara), com a Folha Mensal escolhida. Fica uma linha por pessoa e mês, só da folha mensal; o 13º, as férias e as
complementares ficam de fora. Algumas Câmaras publicam o mesmo mês duas ou três vezes (Araguanã 06/2026, São João do
Soter 07/2026): as linhas idênticas viram uma. Se ainda sobrarem duas linhas diferentes da mesma pessoa e cargo no mês,
os valores são somados.

Quando nenhum mês tem eleito, o robô olha o último mês publicado (o listar sem sessão): se há folha recente, o órgão
fica `sem-eleitos` (Lago Verde só publica servidores efetivos, sem gabinete); se a folha parou há mais de dois anos
(Boa Vista do Gurupi e a Câmara de Brejo, em 2024) ou não há folha, fica `sem-consulta`.
"""

from __future__ import annotations

import json
import re
from datetime import date
from urllib.parse import urlsplit

from ..comum import Linha, SemConsulta, sem_acento
from ._mensal import VOLTA, Sessao, num, percorrer

EMPRESAS = ("outra:siganet.net.br",)
CAMINHO = "/acessoInformacao/folha/folha"
TERMOS = {"prefeitura": ("PREFEIT",), "camara": ("VEREAD", "PRESIDENTE", "EDIL", "POLITIC")}
_MENSAL = re.compile(r"MENSAL|NORMAL")


def pagina_da_folha(link: str) -> str:
    p = urlsplit((link or "").strip())
    if not p.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{p.scheme or 'http'}://{p.netloc}{CAMINHO}"


def ler_filtros(pagina: str) -> tuple[str, list[int]]:
    """(código da Folha Mensal, anos oferecidos) do formulário da página. Sem o formulário, SemConsulta."""
    if "formFolhaFiltros" not in pagina or "listarFolhaTcePta" not in pagina:
        raise SemConsulta("a página não tem a consulta da folha da Siganet (formFolhaFiltros/listarFolhaTcePta)")
    tipo = ""
    sel = re.search(r'<select[^>]*name="cboTipoFolha".*?</select>', pagina, re.S)
    for valor, nome in re.findall(r'<option value="(\d+)"[^>]*>([^<]*)<', sel.group(0) if sel else ""):
        if "MENSAL" in sem_acento(nome):
            tipo = valor
            break
    sel = re.search(r'<select[^>]*name="cboAno".*?</select>', pagina, re.S)
    anos = sorted({int(a) for a in re.findall(r'<option value="(\d{4})"', sel.group(0) if sel else "")}, reverse=True)
    return tipo, anos


def ler_lista(corpo: bytes) -> list[dict]:
    """As linhas do JSON do listar, só com o que o robô usa (o CPF e o resto da linha ficam de fora)."""
    try:
        dados = json.loads(corpo or b"null")
    except ValueError:
        raise ConnectionError("o listar da folha não devolveu JSON") from None
    linhas = (dados.get("data") if isinstance(dados, dict) else None) or []
    out = []
    for r in linhas:
        comp = re.sub(r"\D", "", str(r.get("COMPETENCIA") or ""))
        if len(comp) != 6:
            continue
        out.append({"ano": int(comp[:4]), "mes": int(comp[4:]), "folha": str(r.get("TIPO_FOLHA") or ""),
                    "nome": re.sub(r"\s+", " ", str(r.get("NOME") or "")).strip(),
                    "cargo": re.sub(r"\s+", " ", str(r.get("CARGO") or "")).strip(),
                    "bruto": r.get("SALARIO_BRUTO"), "liquido": r.get("SALARIO_LIQUIDO")})
    return out


def por_mes(regs: list[dict]) -> dict[int, list[dict]]:
    """Mês → linhas da folha mensal: as idênticas viram uma; duas diferentes da mesma pessoa e cargo são somadas."""
    vistos, juntos = set(), {}
    for r in regs:
        if not _MENSAL.search(sem_acento(r["folha"])):
            continue
        chave = (r["mes"], r["nome"], r["cargo"], str(r["bruto"]), str(r["liquido"]))
        if chave in vistos:
            continue
        vistos.add(chave)
        k = (r["mes"], r["nome"], r["cargo"])
        if k in juntos:
            j = juntos[k]
            for campo in ("bruto", "liquido"):
                a, b = num(j[campo]), num(r[campo])
                j[campo] = None if a is None and b is None else (a or 0) + (b or 0)
        else:
            juntos[k] = {"nome": r["nome"], "cargo": r["cargo"], "bruto": r["bruto"], "liquido": r["liquido"]}
    out: dict[int, list[dict]] = {}
    for (mes, *_), r in juntos.items():
        out.setdefault(mes, []).append(r)
    return out


class Siganet:
    def __init__(self, link: str, s: Sessao | None = None):
        self.url = pagina_da_folha(link)
        self.s = s or Sessao(pausa=0.6, tempo=180)
        self.tipo, self.anos = None, []

    def abrir(self) -> None:
        st, _, corpo = self.s.pedir(self.url)
        if st == 404:
            raise SemConsulta(f"{self.url} não existe (404)")
        if st >= 400:
            raise ConnectionError(f"{self.url}: {st}")
        self.tipo, self.anos = ler_filtros(corpo.decode("utf-8", "replace"))

    def folha(self, ano: int, cargo: str) -> list[dict]:
        """A folha do ano inteiro com o trecho de cargo (o filtro vai para a sessão; a tabela vem do listar)."""
        form = {"cboTipoFolha": self.tipo or "", "cboAno": str(ano), "cboMes": "", "txtNomeServidor": "",
                "txtCargoFuncao": cargo}
        st, _, _ = self.s.pedir(self.url, form)
        if st >= 400:
            raise ConnectionError(f"{self.url} (filtro {ano} {cargo}): {st}")
        st, _, corpo = self.s.pedir(self.url + "/listarFolhaTcePta", cabecalhos={"X-Requested-With": "XMLHttpRequest"})
        if st >= 400:
            raise ConnectionError(f"{self.url}/listarFolhaTcePta: {st}")
        return ler_lista(corpo)

    def ultimo_publicado(self) -> tuple[int, int] | None:
        """O último mês publicado (o listar sem filtro: sem o cookie, a sessão volta ao começo)."""
        self.s.cookies.clear()
        st, _, corpo = self.s.pedir(self.url + "/listarFolhaTcePta")
        if st >= 400:
            return None
        regs = ler_lista(corpo)
        return max((r["ano"], r["mes"]) for r in regs) if regs else None


def _meses_entre(de: tuple[int, int], ate: date) -> int:
    return (ate.year - de[0]) * 12 + ate.month - de[1]


def coletar(orgao: dict, meses: int, sg: Siganet | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    sg = sg or Siganet(orgao["link"])
    hoje = hoje or date.today()
    sg.abrir()
    termos = TERMOS[orgao["orgao"]]
    anos: dict[int, dict[int, list[dict]]] = {}

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in anos:
            regs = [r for t in termos for r in sg.folha(ano, t)] if ano in sg.anos else []
            anos[ano] = por_mes(regs)
        return anos[ano].get(mes) or []

    try:
        return percorrer(orgao, EMPRESAS[0], sg.url, meses, buscar, hoje=hoje, vazios_max=12)
    except SemConsulta:
        ultimo = sg.ultimo_publicado()
        if not ultimo:
            raise SemConsulta(f"nenhuma folha publicada em {sg.url}") from None
        if _meses_entre(ultimo, hoje) >= VOLTA:
            raise SemConsulta("a folha parou: o último mês publicado é %d-%02d" % ultimo) from None
        # há folha recente, mas sem cargo de mandato: o estado fica "sem-eleitos"
        return [], {"consulta": f"{sg.url}; a folha mensal não tem cargo de prefeito, vice nem vereador",
                    "ultimo_mes": "%d-%02d" % ultimo, "meses_publicados": 0, "cargos": ""}
