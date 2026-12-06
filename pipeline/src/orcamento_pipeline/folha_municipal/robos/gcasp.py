"""Robô do "GCASP Portal" (JLSOFT), os portais GeneXus .NET com as páginas `filtros-recursoshumanos` e
`resultado-recursoshumanos`, em domínio próprio de prefeituras e Câmaras de SP.

Achado em 06/12/2026 nas Prefeituras de Itapetininga (govaberto.itapetininga.sp.gov.br) e Tatuí
(transparencia.tatui.sp.gov.br) e nas Câmaras de Itapetininga (transparencia2.camaraitapetininga.sp.gov.br) e
Itanhaém (transparencia.itanhaem.sp.leg.br). Sem captcha nem login.

Como o navegador faz:
1. A página `filtros-recursoshumanos` traz, no campo escondido `GXState` (JSON), a lista de órgãos do portal
   (`vORGAO_MPAGE_Values`: [["1", "CÂMARA MUNICIPAL DE ..."], ["2", "PREFEITURA MUNICIPAL DE ..."], ...]). Um portal
   costuma ter a prefeitura, a Câmara e o instituto de previdência: o robô escolhe o órgão pelo nome.
2. O filtro (mês, "Tipo de Cálculo", organograma, função, vínculo, nome) vai ao servidor por um evento AJAX do GeneXus
   e a página de resultado mostra a grade, de 5 em 5. O robô não usa esse caminho.
3. O botão "CSV" da grade manda o navegador para `prgeracsvrh.aspx?POOrgao=&POExercicio=&FuncionarioMatricula=0&
   OrganogramaCodigo=0&CentroCustoCodigo=0&FuncaoCodigo=0&VinculoCodigo=0&MesFiltro=&TipoFichaCodigoFiltro=`: o mês
   inteiro do órgão, um GET com o cookie de sessão que qualquer página do portal dá (sem ele, o CSV vem vazio).
   É o que o robô pede, mês a mês. `TipoFichaCodigoFiltro=1` é o "Cálculo Mensal" (o 13º e as outras fichas têm
   outros códigos; 0 junta todas). Mês sem folha publicada = CSV vazio.

Cuidado: o servidor monta o CSV num arquivo que os pedidos simultâneos dividem. Com dois pedidos ao mesmo tempo no
mesmo servidor (os portais de Itapetininga e Tatuí ficam no mesmo IP), um portal devolve o CSV de outro cliente, ou um
arquivo cheio de bytes nulos (visto em 06/12/2026). Por isso o robô coleta um órgão GCASP de cada vez (cadeado do
módulo, mesmo com `--paralelo`) e pede cada CSV até que duas respostas seguidas venham iguais e sem bytes nulos.

O CSV (UTF-8 com BOM, separado por ";") tem Matrícula, Nome, Organograma, Função, Vínculo e colunas de valor que cada
cliente escolhe: "Salário Bruto"/"Sal. Bruto", "Desconto total"/"Descontos (...)", "Valor líquido"/"Líquido (...)",
férias, auxílio-alimentação... Não traz CPF. O bruto é a coluna com "Bruto" no nome; sem ela (Itanhaém), é o líquido
mais os descontos (na Câmara de Itanhaém os ganhos se dividem em salário base, vantagens, férias, aposentadoria...).
Portal sem nenhuma coluna de valor (Juquitiba) fica `sem-consulta`; a Câmara de Tatuí também (o órgão "PODER
LEGISLATIVO" do portal vem vazio em todos os meses). Esses dois estão como `outra:gcaspp.com`, do robô gcaspp.

O cargo é a Função. Vereador aposentado ("VEREADOR APOSENTADO", vínculo "Aposentado") não entra. Em Itapetininga a
vice-prefeita é secretária municipal e recebe por esse cargo; só aparece como "VICE PREFEITO" de 07 a 09/2026.
"""

from __future__ import annotations

import csv
import html
import io
import json
import re
import threading
import urllib.parse

from ..comum import SemConsulta, eleitos_2024, mandato, sem_acento, so_letras
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("gcasp",)   # "outra:gcaspp.com" (Juquitiba, Câmara de Tatuí) é do robô gcaspp
FILTROS = "/filtros-recursoshumanos"
CSV = "/prgeracsvrh.aspx"
MENSAL = 1          # TipoFichaCodigoFiltro: "Cálculo Mensal"
TENTATIVAS = 4      # pedidos do mesmo CSV até duas respostas seguidas iguais
_UM_DE_CADA_VEZ = threading.Lock()
_FORA = re.compile(r"APOSENTAD|PENSION|INATIV")
_DO_ORGAO = {"camara": re.compile(r"CAMARA|LEGISLATIV"),
             "prefeitura": re.compile(r"PREFEITURA|EXECUTIVO|MUNICIPIO DE")}
_NAO = re.compile(r"PREVID|INSTITUTO|FUNDACAO|FUNDO|AUTARQUIA|SERVICO|SAAE|CONSORCIO")


def base(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{u.scheme or 'https'}://{u.netloc}"


def orgaos_do_portal(pagina: str) -> list[tuple[str, str]]:
    """[(código, nome)] da lista de órgãos que o portal guarda no GXState."""
    m = re.search(r"""name="GXState"\s+value='(.*?)'""", pagina, re.S)
    if not m:
        return []
    try:
        estado = json.loads(html.unescape(m.group(1)))
        valores = json.loads(estado.get("vORGAO_MPAGE_Values") or "{}")
    except ValueError:
        return []
    return [(str(c), str(n)) for c, n in valores.get("v") or []]


def escolher_orgao(lista: list[tuple[str, str]], orgao: str) -> tuple[str, str]:
    ok = [(c, n) for c, n in lista if _DO_ORGAO[orgao].search(sem_acento(n)) and not _NAO.search(sem_acento(n))]
    if not ok:
        raise SemConsulta(f"o portal não lista o órgão ({'Câmara' if orgao == 'camara' else 'prefeitura'}): "
                          + "; ".join(n for _, n in lista))
    return ok[0]


def ler_csv(texto: str) -> list[dict]:
    """As linhas do CSV, com o nome das colunas sem acento, em maiúsculas e sem espaços sobrando."""
    linhas = list(csv.reader(io.StringIO(texto.lstrip("﻿")), delimiter=";"))
    if not linhas or not any(c.strip() for c in linhas[0]):
        return []
    cab = [re.sub(r"[\s.]+$", "", re.sub(r"\s+", " ", sem_acento(c))).strip() for c in linhas[0]]
    return [{k: v.strip() for k, v in zip(cab, ln)} for ln in linhas[1:] if any(c.strip() for c in ln)]


def colunas_de_valor(cab: list[str]) -> dict[str, str | None]:
    """{bruto, liquido, desconto}: o nome da coluna de cada um (ou None). Sem coluna "bruto", a de proventos (a grade
    das Câmaras de Pereiras e Tupi Paulista: só Proventos e Descontos)."""
    liq = next((c for c in cab if "LIQUID" in c), None)
    bruto = next((c for c in cab if "BRUT" in c and c != liq), None) \
        or next((c for c in cab if c.startswith("PROVENTO")), None)   # BRUTO e BRUTA
    return {"liquido": liq, "bruto": bruto, "desconto": next((c for c in cab if c.startswith("DESCONTO")), None)}


def valores(ln: dict, col: dict) -> tuple[float | None, float | None]:
    liquido = num(ln.get(col["liquido"])) if col["liquido"] else None
    bruto = num(ln.get(col["bruto"])) if col["bruto"] else None
    desconto = num(ln.get(col["desconto"])) if col["desconto"] else None
    if desconto is not None and bruto is None and liquido is not None:
        bruto = round(liquido + abs(desconto), 2)
    elif desconto is not None and liquido is None and bruto is not None:
        liquido = round(bruto - abs(desconto), 2)
    return bruto, liquido


def para_percorrer(linhas: list[dict], orgao: dict | None = None) -> list[dict]:
    """As linhas no formato do `_mensal.percorrer`, sem aposentados e pensionistas.

    Com o `orgao`, cobre três CSVs fora do padrão (vistos em 06/12/2026):
    - sem a coluna Função (Joanópolis: só nome e valores): o cargo vem do nome idêntico ao de um eleito de 2024 (TSE);
    - sem a coluna Nome (Monte Mor: função e valores): o prefeito e o vice, um de cada no mês, recebem o nome do
      eleito de 2024 (TSE), com a nota na situação; vereador sem nome não entra;
    - a função "PRESIDENTE" sozinha, com vínculo de cargo eletivo, na Câmara (Cajati): é o vereador presidente."""
    if not linhas:
        return []
    cab = list(linhas[0])
    col = colunas_de_valor(cab)
    if not col["bruto"] and not col["liquido"]:
        raise SemConsulta("o CSV da folha do portal não tem nenhuma coluna de valor (só nome, cargo e vínculo)")
    eleitos = eleitos_2024(orgao["uf"], orgao["municipio"]) if orgao and ("FUNCAO" not in cab or "NOME" not in cab) \
        else []
    pelo_nome = {}
    if "FUNCAO" not in cab:
        quero = {"VEREADOR"} if (orgao or {}).get("orgao") == "camara" else {"PREFEITO", "VICE-PREFEITO"}
        pelo_nome = {so_letras(n): f"{c} (pelo nome, TSE 2024)" for c, n in eleitos if c in quero}
        if not pelo_nome:
            raise SemConsulta("o CSV da folha do portal não tem a função (cargo), e não há a lista de eleitos do TSE")
    out = []
    for ln in linhas:
        cargo, vinculo = ln.get("FUNCAO") or pelo_nome.get(so_letras(ln.get("NOME", "")), ""), ln.get("VINCULO", "")
        if _FORA.search(sem_acento(cargo + " " + vinculo)):
            continue
        if (orgao or {}).get("orgao") == "camara" and sem_acento(cargo).strip() == "PRESIDENTE" \
                and "ELETIV" in sem_acento(vinculo):
            cargo = "PRESIDENTE DA CAMARA (no portal: PRESIDENTE, cargo eletivo)"
        bruto, liquido = valores(ln, col)
        out.append({"nome": ln.get("NOME", ""), "cargo": cargo, "bruto": bruto, "liquido": liquido,
                    "situacao": vinculo})
    if "NOME" not in cab and eleitos:
        for m, c_tse in (("prefeito", "PREFEITO"), ("vice-prefeito", "VICE-PREFEITO")):
            deste = [r for r in out if mandato(r["cargo"]) == m]
            nomes = [n for c, n in eleitos if c == c_tse]
            if len(deste) == 1 and len(nomes) == 1:
                deste[0]["nome"] = nomes[0]
                deste[0]["situacao"] = (deste[0]["situacao"] + "; nome do eleito de 2024 (TSE): o CSV não traz o "
                                        "nome").strip("; ")
    return out


class Portal:
    def __init__(self, link: str, s: Sessao | None = None):
        self.base = base(link)
        self.s = s or Sessao(tempo=60)
        self.orgaos: list[tuple[str, str]] = []

    def abrir(self) -> None:
        """A página de filtros: dá o cookie de sessão (sem ele o CSV vem vazio) e a lista de órgãos."""
        st, _, corpo = self.s.pedir(self.base + FILTROS)
        if st >= 500:
            raise ConnectionError(f"{self.base}{FILTROS}: {st}")
        pagina = corpo.decode("utf-8", "replace")
        if st != 200 or "GXState" not in pagina:
            raise SemConsulta(f"{self.base}{FILTROS} não é a consulta de servidores do portal GCASP ({st})")
        self.orgaos = orgaos_do_portal(pagina)

    def folha(self, codigo: str, ano: int, mes: int) -> list[dict]:
        q = urllib.parse.urlencode({"POOrgao": codigo, "POExercicio": ano, "FuncionarioMatricula": 0,
                                    "OrganogramaCodigo": 0, "CentroCustoCodigo": 0, "FuncaoCodigo": 0,
                                    "VinculoCodigo": 0, "MesFiltro": mes, "TipoFichaCodigoFiltro": MENSAL})
        anterior = None
        for _ in range(TENTATIVAS):
            st, _, corpo = self.s.pedir(f"{self.base}{CSV}?{q}", cabecalhos={"Accept": "text/csv,*/*"})
            if st != 200:
                raise ConnectionError(f"{self.base}{CSV} {mes:02d}/{ano}: {st}")
            if b"\x00" in corpo:
                anterior = None
                continue
            if corpo == anterior:
                return ler_csv(corpo.decode("utf-8-sig", "replace"))
            anterior = corpo
        raise ConnectionError(f"{self.base}{CSV} {mes:02d}/{ano}: o CSV veio diferente a cada pedido (o servidor "
                              "mistura pedidos simultâneos)")


def coletar(orgao: dict, meses: int, p: Portal | None = None) -> tuple[list, dict]:
    with _UM_DE_CADA_VEZ:
        return _coletar(orgao, meses, p)


def _coletar(orgao: dict, meses: int, p: Portal | None, tela=None) -> tuple[list, dict]:
    p = p or Portal(orgao["link"])
    p.abrir()
    if not p.orgaos:
        raise SemConsulta(f"o portal ({p.base}) não traz a lista de órgãos da consulta de servidores")
    codigo, nome = escolher_orgao(p.orgaos, orgao["orgao"])
    empresa = orgao.get("empresa") or EMPRESAS[0]
    fonte = f"{p.base}{FILTROS}"
    try:
        linhas, resumo = percorrer(orgao, empresa, fonte, meses,
                                   lambda a, m: para_percorrer(p.folha(codigo, a, m), orgao))
    except SemConsulta as e:
        if "coluna de valor" not in str(e):
            raise
        return pela_tela(orgao, meses, p, empresa, fonte, tela)
    return linhas, {**resumo, "consulta": f"{resumo['consulta']} (CSV do órgão {codigo}: {nome})"}


def pela_tela(orgao: dict, meses: int, p: Portal, empresa: str, fonte: str, tela=None) -> tuple[list, dict]:
    """O CSV não traz valor: lê a grade da tela (`_gcasp_tela`), que em vários portais mostra bruto e líquido.

    A tela mostra só o órgão dono do portal (o cliente do GCASP): ele tem de ser o órgão pedido."""
    from . import _gcasp_tela
    cliente = sem_acento(_cliente(p))
    if cliente and (not _DO_ORGAO[orgao["orgao"]].search(cliente) or _NAO.search(cliente)):
        raise SemConsulta(f"o CSV não traz valor, e a tela do portal é de outro órgão ({cliente})")
    quero = {"vereador"} if orgao["orgao"] == "camara" else {"prefeito", "vice-prefeito"}
    t = tela or _gcasp_tela.Tela(p.base)
    eleitos = None   # {so_letras(nome): cargo}: a tela só pede se não tiver o filtro de função

    def pelo_nome() -> dict[str, str]:
        nonlocal eleitos
        if eleitos is None:
            eleitos = {so_letras(n): f"{c} (pelo nome, TSE 2024)"
                       for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if mandato(c) in quero}
        return eleitos

    def mes(a, m):
        ls = t.folha(a, m, quero, pelo_nome)
        if ls and ls[0].get("NOME") == "-":
            return [{"nome": "-", "cargo": ls[0]["FUNCAO"], "bruto": None, "liquido": None}]
        try:
            return para_percorrer(ls, orgao)
        except SemConsulta as e:
            raise SemConsulta("nem o CSV nem a tela da consulta de servidores mostram valor (só nome, cargo e "
                              "vínculo)") from e
    try:
        linhas, resumo = percorrer(orgao, empresa, fonte, meses, mes)
    finally:
        if tela is None:
            t.fechar()
    return linhas, {**resumo, "consulta": f"{resumo['consulta']} (o CSV não traz valor: lido na tela do resultado)"}


def _cliente(p: Portal) -> str:
    """O nome do cliente (o órgão dono do portal), do GXState da página inicial; vazio se não achar."""
    from .gcaspp import ler_cliente
    try:
        st, _, corpo = p.s.pedir(p.base + "/home")
        return str(ler_cliente(corpo.decode("utf-8", "replace")).get("ClienteNome") or "")
    except (ConnectionError, SemConsulta):
        return ""
