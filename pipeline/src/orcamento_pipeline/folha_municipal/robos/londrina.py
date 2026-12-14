"""Robô do sistema de remuneração da Prefeitura de Londrina/PR (www3.londrina.pr.gov.br/sistemas/remuneracao/).

O portal da Equiplano da Prefeitura dá erro 500 na lista de meses da folha, e o IPM não tem a folha nominal de
Londrina. Mas o próprio menu PESSOAL do portal liga "Remuneração Nominal de Cada Servidor, Subsídios dos Cargos
Eletivos..." a um sistema da Prefeitura, aberto, sem captcha nem login:

1. GET da página: traz o cookie de sessão, a lista de meses (`<select id="mesAno">`, "11-2026") e o botão "Listar",
   cujo `id` é um token opaco (lido a cada vez).
2. `POST php/controller.php` com `option=<id do Listar>` e `fields` = JSON do formulário (`mesAno`,
   `tipoContrato=08`, que é AGENTE POLÍTICO, `orgao=T`, `cargo=T`, `nome=""`). A resposta é JSON com o HTML da lista
   em `conteudo`: nome e função de cada agente político (prefeito, vice e secretários) e, para cada um, um botão
   "Visualizar" (outro token) com `unidade`, `matricula`, `ano` e `mes` em campos escondidos.
3. Para o prefeito e o vice (`comum.mandato` na função), `POST` com o token do Visualizar e esses campos: a ficha
   com vencimentos, vantagens permanentes e temporárias, total da remuneração, redutor, descontos e líquido.

O bruto é o "Total da Remuneração" e o líquido, o "Total Líquido". As vantagens temporárias são férias, abono de
natal (13º) e outras; quando há alguma no mês, ela fica marcada em `situacao` com o valor. A ficha mostra também o
IP de quem consulta, que não é guardado. A matrícula só serve para pedir a ficha e não vai para a saída.

São 3 pedidos por mês (lista, prefeito, vice), com pausa de 1 s entre eles.
"""

from __future__ import annotations

import html as html_mod
import json
import re
from datetime import date

from ..comum import Linha, SemConsulta, mandato
from ._mensal import Sessao, num

EMPRESAS = ("londrina",)
EMPRESA = "londrina"
BASE = "https://www3.londrina.pr.gov.br/sistemas/remuneracao/"
CONTROLLER = BASE + "php/controller.php"
AGENTE_POLITICO = "08"
AGENTE_POLITICO_TXT = "AGENTE POLÍTICO"
DO_ORGAO = {"prefeitura": {"prefeito", "vice-prefeito"}}


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def ler_pagina(pagina: str) -> tuple[str, list[str]]:
    """(id do botão Listar, meses "MM-AAAA" oferecidos, do mais novo ao mais velho)."""
    m = re.search(r'<input type="button" id="([^"]+)"[^>]*value="\s*Listar\s*"', pagina)
    if not m:
        raise ConnectionError("a página do sistema de remuneração não tem o botão Listar")
    sel = re.search(r'<select id="mesAno".*?</select>', pagina, re.S)
    meses = re.findall(r'<option value="(\d{2}-\d{4})"', sel.group(0) if sel else "")
    return m.group(1), meses


def ler_lista(conteudo: str) -> list[dict]:
    """Os agentes políticos da lista: nome, função e os campos para pedir a ficha."""
    out = []
    for linha in re.split(r"<tr>", conteudo)[1:]:
        p = re.search(r"<p[^>]*>(.*?)</p>", linha, re.S)
        b = re.search(r'<input type="button" id="([^"]+)"[^>]*value="Visualizar"', linha)
        if not p or not b:
            continue
        partes = [_texto(x) for x in re.split(r"<br\s*/?>", p.group(1))]
        campos = dict(re.findall(r'<input type="hidden" id="(\w+)" value="([^"]*)"', linha))
        out.append({"nome": partes[0], "funcao": partes[1] if len(partes) > 1 else "", "botao": b.group(1),
                    "campos": {k: campos.get(k, "") for k in ("unidade", "matricula", "ano", "mes")}})
    return out


def ler_ficha(conteudo: str) -> dict[str, str]:
    """{rótulo sem a nota "(n)" e sem os dois pontos: valor} da tabela da ficha."""
    out = {}
    for rot, val in re.findall(r"<tr><td[^>]*>(.*?)</td><td[^>]*>(.*?)</td></tr>", conteudo, re.S):
        out[re.sub(r"\s*\(\d+\)\s*", "", _texto(rot)).rstrip(":").strip()] = _texto(val)
    return out


def _valor(v: str | None) -> float | None:
    v = (v or "").strip()
    if v.startswith(","):
        v = "0" + v
    return num(v)


class Londrina:
    def __init__(self, sessao: Sessao | None = None):
        self.s = sessao or Sessao(pausa=1.0)

    def _post(self, option: str, campos: dict) -> str:
        corpo = self.s.texto(CONTROLLER, form={"option": option, "fields": json.dumps(campos, ensure_ascii=False)})
        try:
            r = json.loads(corpo)
        except json.JSONDecodeError as e:
            raise ConnectionError(f"resposta inesperada do sistema de remuneração: {corpo[:200]!r}") from e
        if r.get("status") != "ok":
            raise ConnectionError(f"o sistema de remuneração respondeu {r.get('status')!r}: {r.get('mensagem')}")
        return r.get("conteudo") or ""

    def coletar(self, orgao: dict, meses: int, hoje: date | None = None) -> tuple[list[Linha], dict]:
        hoje = hoje or date.today()
        quero = DO_ORGAO.get(orgao["orgao"])
        if not quero:
            raise SemConsulta("o sistema de remuneração de Londrina é só da Prefeitura")
        listar, oferecidos = ler_pagina(self.s.texto(BASE))
        if not oferecidos:
            raise SemConsulta("o sistema de remuneração não oferece nenhum mês")
        out: list[Linha] = []
        cargos: set[str] = set()
        publicados: list[str] = []
        for mes_ano in oferecidos[:meses]:
            mm, aaaa = mes_ano.split("-")
            lista = ler_lista(self._post(listar, {
                "formFields": "#conteudo", "mesAno": mes_ano, "mesAno-selectedText": f"{mm} / {aaaa}",
                "tipoContrato": AGENTE_POLITICO, "tipoContrato-selectedText": AGENTE_POLITICO_TXT,
                "orgao": "T", "orgao-selectedText": "Todos", "cargo": "T", "cargo-selectedText": "Todos",
                "nome": ""}))
            comp = f"{aaaa}-{mm}"
            achou = False
            for p in lista:
                m = mandato(p["funcao"])
                if m not in quero:
                    continue
                partes = p["botao"].split("-")
                campos = {"formFields": "#" + partes[3] if len(partes) == 4 else "#conteudo"} | p["campos"]
                f = ler_ficha(self._post(p["botao"], campos))
                bruto = _valor(f.get("Total da Remuneração"))
                liquido = _valor(f.get("Total Líquido"))
                if bruto is None and liquido is None:
                    continue
                temporarias = _valor(f.get("Vantagens Temporárias")) or 0.0
                situacao = AGENTE_POLITICO_TXT
                if temporarias > 0:
                    situacao += (f"; inclui vantagens temporárias (férias, 13º e outras) de R$ "
                                 f"{temporarias:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
                cargo = f.get("Cargo / Função") or p["funcao"]
                cargos.add(cargo)
                achou = True
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=EMPRESA, mandato=m, nome=p["nome"],
                    cargo=cargo, competencia=comp, bruto=bruto, liquido=liquido, situacao=situacao, fonte=BASE,
                    coletado_em=hoje.isoformat()))
            if achou:
                publicados.append(comp)
        if not out:
            raise SemConsulta("o sistema de remuneração não lista prefeito nem vice entre os agentes políticos")
        return out, {"consulta": f"{BASE} (Tipo de Contrato: AGENTE POLÍTICO)", "ultimo_mes": max(publicados),
                     "meses_publicados": len(publicados), "cargos": "; ".join(sorted(cargos))}



def coletar(orgao: dict, meses: int) -> tuple[list[Linha], dict]:
    return Londrina().coletar(orgao, meses)
