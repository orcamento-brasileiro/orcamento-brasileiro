"""Robô dos portais próprios de Campinas (SP): a Câmara (transparencia.campinas.sp.leg.br) e a Prefeitura.

Câmara: a página "Remuneração de Servidores" é um app Vue que lê uma API JSON aberta, sem captcha nem login (achado em
05/12/2026):
- `GET /api/v1/recursos-humanos/remuneracao-de-servidores/anos-disponiveis/` -> [2026, 2025, ...];
- `GET .../meses-disponiveis/?ano=AAAA` -> [{"ano", "mes"}]; o mês 13 é o 13º, o 14 e o 15 são rescisões;
- `GET .../remuneracao-de-servidores/?ano=AAAA&mes=M&matricula=` -> a folha do mês inteira (uns 500 nomes), com
  matricula, nome_servidor, nome_cargo ("VEREADOR / 40 horas / GABINETE VEREADOR"), des_grupo ("VEREADORES"), bruto,
  eventuais, redutor, descontos_legais, auxilios, sucumbencia, abono_permanencia, indenizacoes, ferias,
  antecipacao_13, remuneracao_recebida e remuneracao_liquida. Sem CPF.
Ficam os vereadores (cargo que começa por VEREADOR); assessores e chefes de gabinete de vereador, não, nem os grupos
de pensionistas e inativos da atividade legislativa, nem as linhas de rescisão ("VEREADORES (RESCISAO)", quando o
vereador sai e volta no mesmo mês). O bruto é a
"Remuneração Bruta" (o subsídio do mês). No mês em que a pessoa recebe férias ou antecipação do 13º, o líquido do
portal soma esses valores e fica vazio aqui (a situação diz o valor).

Prefeitura: remuneracoes-pmc.campinas.sp.gov.br/publico abre a folha depois de uma **identificação de quem consulta**
(nome completo, CPF e data de nascimento) e de um refresh da página; o usuário autorizou usar a identidade dele (é o
CPF dele), lida de `~/.config/orcamento-br/identidade.env` (REQUERENTE_*), usada só no POST e nunca gravada/logada.

A tela carrega o reCAPTCHA (`api.js`), mas **não** tem widget nem sitekey e o POST de validação não manda token: o
portal aceitou a consulta sem captcha em 11/12/2026 (não é preciso CapSolver). O fluxo real é:
1. `POST /publico/validaDadosFormularioTransparencia` com nome/cpf/data (a página preenche e envia; a resposta
   `{"success": true}` abre a sessão PHP);
2. `GET /publico/getAnosTransparenciaPMC`, `GET /publico/getMesTransparenciaPMC?ano_transparencia=AAAA` e
   `GET /publico/getAllCargos` (a lista de cargos; os de mandato são filtrados por `comum.mandato`);
3. `GET /publico/gridTransparenciaPMC/AAAA/MM?offset=&limit=&searchByCargo=<idCargo>` devolve `{total, rows}` com
   `nmServidorExtenso`, `nmExtensoCrg` (cargo), `total` (Total Bruto, em centavos), `deducoes`, `ajusteTetoSalarial`
   e `encargosSociais`. O líquido é o bruto menos as deduções do servidor (`deducoes + ajusteTetoSalarial`), **sem**
   os encargos do empregador (que o portal desconta na coluna "Bruto c/ Deduções"). Sem CPF do servidor.

A folha da Prefeitura não tem VEREADOR (os vereadores estão na Câmara, que este mesmo robô já lê): só prefeito e
vice-prefeito entram.
"""

from __future__ import annotations

import json
import os
import re
import urllib.parse
from datetime import date, datetime

from ..comum import SemConsulta, mandato
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("campinas",)
# A barreira do portal, para o índice de transparência verificada (comum.BARREIRAS): a Prefeitura pede nome, CPF e data de nascimento de quem consulta; a Câmara é aberta.
BARREIRA = {"prefeitura": "cpf"}
API = "https://transparencia.campinas.sp.leg.br/api/v1/recursos-humanos/remuneracao-de-servidores/"
FONTE_CAMARA = "https://transparencia.campinas.sp.leg.br/recursos-humanos/remuneracao-de-servidores/"
PREFEITURA = "https://remuneracoes-pmc.campinas.sp.gov.br/publico"
BASE_PREFEITURA = "https://remuneracoes-pmc.campinas.sp.gov.br"


def ler(dados: list[dict], ano: int, mes: int) -> list[dict]:
    out = []
    for x in dados:
        if int(x.get("ano") or 0) != ano or int(x.get("mes") or 0) != mes:
            continue
        # pensões e inativos de ex-vereadores; a rescisão ("VEREADORES (RESCISAO)") não é a folha mensal
        if re.search(r"PENSION|INATIV|RESCIS", str(x.get("des_grupo") or ""), re.I):
            continue
        cargo = str(x.get("nome_cargo") or "").split("/")[0].strip()
        extras = (num(x.get("ferias")) or 0) + (num(x.get("antecipacao_13")) or 0)
        out.append({"nome": x.get("nome_servidor"), "cargo": cargo, "bruto": num(x.get("bruto")),
                    "liquido": None if extras else num(x.get("remuneracao_liquida")),
                    "situacao": f"líquido com férias/13º de R$ {extras:.2f}".replace(".", ",") if extras else ""})
    return out


def _env(nome: str) -> str:
    return (os.environ.get(nome) or "").strip()


def _iso_nascimento(data: str) -> str:
    """A data de nascimento no formato do formulário (`input type=date`): AAAA-MM-DD."""
    for formato in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(data, formato).strftime("%Y-%m-%d")
        except ValueError:
            pass
    raise SemConsulta("Campinas/prefeitura: a data de nascimento do requerente não está em DD/MM/AAAA")


def _cpf_formatado(cpf: str) -> str:
    c = re.sub(r"\D", "", cpf or "")
    return f"{c[:3]}.{c[3:6]}.{c[6:9]}-{c[9:]}" if len(c) == 11 else c


def _identidade() -> dict:
    nome, cpf, nasc = _env("REQUERENTE_NOME"), _env("REQUERENTE_CPF"), _env("REQUERENTE_NASCIMENTO")
    if not (nome and re.sub(r"\D", "", cpf) and nasc):
        raise SemConsulta("Campinas/prefeitura exige nome, CPF e data de nascimento de quem consulta "
                          "(a identidade do requerente fica em identidade.env)")
    return {"nome": nome, "cpf": _cpf_formatado(cpf), "nascimento": _iso_nascimento(nasc)}


def ler_prefeitura(dados: list[dict]) -> list[dict]:
    """As linhas do grid da Prefeitura com cargo de mandato ({nome, cargo, bruto, liquido, situacao})."""
    out = []
    for x in dados:
        cargo = re.sub(r"\s+", " ", str(x.get("nmExtensoCrg") or x.get("nomeCargoComissao") or "")).strip()
        if not mandato(cargo):
            continue
        nome = re.sub(r"\s+", " ", str(x.get("nmServidorExtenso") or x.get("nmAbreviadoFun") or "")).strip()
        if not nome:
            continue
        total = num(x.get("total"))
        descontos = (num(x.get("deducoes")) or 0) + (num(x.get("ajusteTetoSalarial")) or 0)
        out.append({"nome": nome, "cargo": cargo,
                    "bruto": round(total / 100, 2) if total is not None else None,
                    "liquido": round((total - descontos) / 100, 2) if total is not None else None,
                    "situacao": ""})
    return out


def _json(pg, caminho: str, params: dict | None = None):
    url = BASE_PREFEITURA + caminho + ("?" + urllib.parse.urlencode(params) if params else "")
    resposta = pg.request.get(url, headers={"Accept": "application/json"})
    if not resposta.ok:
        raise ConnectionError(f"{url}: {resposta.status}")
    return resposta.json()


def _identificar_prefeitura(pg) -> None:
    ident = _identidade()
    pg.goto(PREFEITURA, wait_until="domcontentloaded", timeout=90000)
    pg.wait_for_timeout(1200)
    pg.fill("#nomeCompleto", ident["nome"])
    pg.fill("#cpfUsuario", ident["cpf"])
    pg.fill("#dataNascimento", ident["nascimento"])
    with pg.expect_response(lambda r: "validaDadosFormularioTransparencia" in r.url and r.request.method == "POST",
                            timeout=60000) as espera:
        pg.click("#formularioDados button[type=submit]")
    try:
        valido = espera.value.json()
    except Exception:  # noqa: BLE001 — resposta que não é JSON também é recusa
        valido = {}
    if not valido.get("success"):
        motivo = str(valido.get("message") or "sem resposta de validação")
        for segredo in (ident["cpf"], re.sub(r"\D", "", ident["cpf"])):
            motivo = motivo.replace(segredo, "***")
        raise SemConsulta(f"Campinas/prefeitura recusou a identificação do requerente: {motivo}")
    pg.wait_for_timeout(1500)


def _coletar_prefeitura(orgao: dict, meses: int) -> tuple[list, dict]:
    from playwright.sync_api import sync_playwright

    _identidade()   # falha antes de abrir o navegador se faltar a identidade
    hoje = date.today()

    with sync_playwright() as pw:
        navegador = pw.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled",
                                                            "--no-sandbox"])
        pg = navegador.new_page(locale="pt-BR")
        try:
            _identificar_prefeitura(pg)
            cargos = [int(c["idCargo"]) for c in _json(pg, "/publico/getAllCargos")
                      if mandato(str(c.get("nomeCargo") or ""))]
            if not cargos:
                raise SemConsulta("Campinas/prefeitura: a lista de cargos não tem prefeito nem vice-prefeito")
            anos = {int(a["ano"]) for a in _json(pg, "/publico/getAnosTransparenciaPMC")}
            meses_ano: dict[int, set[int]] = {}

            def buscar(ano: int, mes: int) -> list[dict]:
                if ano not in anos:
                    return []
                if ano not in meses_ano:
                    meses_ano[ano] = {int(x["mes"]) for x in _json(
                        pg, "/publico/getMesTransparenciaPMC", {"ano_transparencia": ano})}
                if mes not in meses_ano[ano]:
                    return []
                dados = []
                for cargo in cargos:
                    offset = 0
                    while True:
                        consulta = {"offset": offset, "limit": 500, "searchByNome": "", "searchByCargo": cargo,
                                    "searchByCategoria": "", "searchByMatricula": "", "searchBySecretaria": "",
                                    "searchByLotacao": ""}
                        resposta = _json(pg, f"/publico/gridTransparenciaPMC/{ano}/{mes}", consulta)
                        linhas = resposta.get("rows") or []
                        dados += linhas
                        offset += len(linhas)
                        if not linhas or offset >= int(resposta.get("total") or 0):
                            break
                return ler_prefeitura(dados)

            return percorrer(orgao, "campinas", PREFEITURA, meses, buscar, hoje=hoje)
        finally:
            navegador.close()


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") == "prefeitura":
        return _coletar_prefeitura(orgao, meses)
    s = s or Sessao(pausa=1.0, tempo=120)
    anos = {int(a) for a in json.loads(s.texto(API + "anos-disponiveis/"))}
    meses_ano: dict[int, set[int]] = {}

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in anos:
            return []
        if ano not in meses_ano:
            meses_ano[ano] = {int(x["mes"]) for x in json.loads(s.texto(f"{API}meses-disponiveis/?ano={ano}"))}
        if mes not in meses_ano[ano]:
            return []
        return ler(json.loads(s.texto(f"{API}?ano={ano}&mes={mes}&matricula=")), ano, mes)

    return percorrer(orgao, "campinas", FONTE_CAMARA, meses, buscar)
