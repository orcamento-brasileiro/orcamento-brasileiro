"""Robô do portal CCA Net / Fintel antigo (`transparencia.<cidade>.ccanet.com.br/transparencia`).

O portal é um ASP.NET com jQuery DataTables, sem captcha nem login. A folha nominal dos servidores sai de três POSTs
de formulário (é a mesma chamada que a tela faz):
- `recursoshumanos/remuneracaonominalservidor/exercicio` (`stacao=listaExercicioServidor&entidade=`): os anos;
- `recursoshumanos/remuneracaonominalservidor/mes` (`stacao=listaMesServidor&entidade=&exercicio=`): os meses, com o
  `cod_periodo` (`AAAAMMDD`);
- `recursoshumanos/remuneracaonominalservidor/view` (`entidade=&stacao=listaRemuneracaoNominalServidor&cod_periodo=`):
  a folha do mês inteira em JSON. Cada linha traz `nom_cgm` (nome), `descricao_cargo` (com código na frente, como
  "PR01 PREFEITO"), `provento` (bruto), `total_desconto`/`liquido` e `competencia`.

O órgão (`entidade`) é o `?entidade=N` do link do PNTP quando existe; senão, escolhe-se pelo nome na lista de opções
da própria página. Entram só prefeito e vice na prefeitura e só vereador na Câmara (`comum.mandato`). O cargo vem com
um código alfanumérico antes ("PR01", "C61", "GOM01"); o robô tira esse código só para reconhecer o mandato, mas
guarda o cargo como está no portal.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from datetime import date

from ..comum import Linha, SemConsulta, mandato
from ._mensal import Sessao, num

EMPRESAS = ("ccanet",)
EMPRESA = "ccanet"
DO_ORGAO = {"prefeitura": {"prefeito", "vice-prefeito"}, "camara": {"vereador"}}
VOLTA = 24   # meses para trás em que se procura folha publicada

_OPCAO = re.compile(r'<option value="(\d+)"[^>]*>(.*?)</option>', re.S)
_CODIGO = re.compile(r"^\s*[A-Z]{1,4}\d+[\d./]*\s*[-–]?\s*", re.I)


def base_do_link(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    caminho = u.path.rstrip("/")
    if not caminho:
        caminho = "/transparencia"
    return f"{u.scheme or 'https'}://{u.netloc}{caminho}"


def _mandato(cargo: str) -> str | None:
    return mandato(_CODIGO.sub("", cargo or "", count=1))


def entidades_da_pagina(html: str) -> list[tuple[str, str]]:
    """[(id, nome)] do select `inEntidade` da página do portal."""
    i = html.find('name="inEntidade"')
    if i < 0:
        return []
    trecho = html[i:i + 4000]
    return [(m.group(1), re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(2))).strip())
            for m in _OPCAO.finditer(trecho) if m.group(1)]


def escolher_entidade(entidades: list[tuple[str, str]], orgao: str, do_link: str | None) -> tuple[str, str]:
    if do_link and any(i == do_link for i, _ in entidades):
        return next(e for e in entidades if e[0] == do_link)
    quer = re.compile(r"CAMARA|LEGISLATIV" if orgao == "camara" else r"^PREFEITURA|^MUNICIPIO")
    for i, nome in entidades:
        if quer.search(nome.upper()):
            return i, nome
    if len(entidades) == 1:
        return entidades[0]
    raise SemConsulta(f"a lista de entidades do portal não tem a {orgao}")


class Ccanet:
    def __init__(self, link: str, s: Sessao | None = None):
        self.base = base_do_link(link)
        self.s = s or Sessao(pausa=0.5, tempo=90)

    def entidades(self) -> list[tuple[str, str]]:
        return entidades_da_pagina(self.s.texto(self.base))

    def anos(self, entidade: str) -> list[int]:
        st, _, corpo = self.s.pedir(
            f"{self.base}/recursoshumanos/remuneracaonominalservidor/exercicio",
            {"stacao": "listaExercicioServidor", "entidade": entidade})
        if st >= 400:
            raise ConnectionError(f"{self.base}: exercício respondeu {st}")
        try:
            r = json.loads(corpo or b"null") or {}
        except ValueError:
            raise SemConsulta(f"{self.base}: exercício não é JSON") from None
        return sorted({int(x["exercicio"]) for x in r.get("data") or [] if str(x.get("exercicio")).isdigit()},
                      reverse=True)

    def meses(self, entidade: str, ano: int) -> list[tuple[int, int, str]]:
        st, _, corpo = self.s.pedir(
            f"{self.base}/recursoshumanos/remuneracaonominalservidor/mes",
            {"stacao": "listaMesServidor", "entidade": entidade, "exercicio": str(ano)})
        if st >= 400:
            raise ConnectionError(f"{self.base}: meses respondeu {st}")
        try:
            r = json.loads(corpo or b"null") or {}
        except ValueError:
            raise SemConsulta(f"{self.base}: meses não é JSON") from None
        out = []
        for x in r.get("data") or []:
            cod = str(x.get("cod_periodo") or "")
            if len(cod) >= 6 and cod[:4].isdigit() and cod[4:6].isdigit():
                out.append((int(cod[:4]), int(cod[4:6]), cod))
        return out

    def folha(self, entidade: str, cod_periodo: str) -> list[dict]:
        st, _, corpo = self.s.pedir(
            f"{self.base}/recursoshumanos/remuneracaonominalservidor/view",
            {"entidade": entidade, "stacao": "listaRemuneracaoNominalServidor", "cod_periodo": cod_periodo})
        if st >= 400:
            raise ConnectionError(f"{self.base}: folha de {cod_periodo} respondeu {st}")
        try:
            r = json.loads(corpo or b"null") or {}
        except ValueError:
            raise SemConsulta(f"{self.base}: folha de {cod_periodo} não é JSON") from None
        return r.get("data") or []


def coletar(orgao: dict, meses: int, c: Ccanet | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    hoje = hoje or date.today()
    c = c or Ccanet(orgao["link"])
    u = urllib.parse.urlsplit(orgao.get("link") or "")
    do_link = urllib.parse.parse_qs(u.query).get("entidade", [None])[0]
    entidade, nome_entidade = escolher_entidade(c.entidades(), orgao["orgao"], do_link)
    quero = DO_ORGAO[orgao["orgao"]]

    periodos: list[tuple[int, int, str]] = []
    for ano in c.anos(entidade):
        periodos += c.meses(entidade, ano)
    periodos.sort(reverse=True)

    out: list[Linha] = []
    publicados: list[str] = []
    cargos: set[str] = set()
    vazios = 0
    for ano, mes, cod in periodos:
        if len(publicados) >= meses or (publicados and vazios >= 6):
            break
        regs = c.folha(entidade, cod)
        if not regs:
            vazios += 1
            continue
        comp = f"{ano}-{mes:02d}"
        achou = False
        vistos = set()
        for r in regs:
            cargo = re.sub(r"\s+", " ", str(r.get("descricao_cargo") or "")).strip()
            m = _mandato(cargo)
            if not m or m not in quero:
                continue
            nome = re.sub(r"\s+", " ", str(r.get("nom_cgm") or "")).strip()
            if not nome:
                continue
            bruto, liquido = num(r.get("provento")), num(r.get("liquido"))
            chave = (nome, cargo, bruto, liquido)
            if chave in vistos:
                continue
            vistos.add(chave)
            achou = True
            cargos.add(cargo)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=EMPRESA, mandato=m, nome=nome,
                cargo=cargo, competencia=comp, bruto=bruto, liquido=liquido, situacao="",
                fonte=f"{c.base}/recursoshumanos/remuneracaonominalservidor/view", coletado_em=hoje.isoformat()))
        if achou:
            vazios = 0
            publicados.append(comp)
    if not publicados:
        raise SemConsulta(f"nenhuma folha publicada nos últimos {VOLTA} meses em {c.base}")
    return out, {"consulta": f"API {c.base}/recursoshumanos/remuneracaonominalservidor/view ({nome_entidade})",
                 "ultimo_mes": publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted(cargos))}
