"""Robô da Abase (transparencia.abase.com.br): 60 prefeituras e Câmaras do Rio Grande do Sul no PNTP 2026.

Como a página faz, sem captcha nem login:
- O link traz o código do órgão no fim do caminho (`/folha-de-pagamento/<código>?entidade=0`). A página guarda esse
  código e o manda como `token` em toda chamada à API (`apitransparencia.abase.com.br`). O código pode ter "Ç" e "!"
  (no lugar de "+" e "/"); a API aceita o código como está no link.
- Um mesmo código vale para a prefeitura, a Câmara e o RPPS da cidade; o campo `entidade` escolhe qual.
- Há dois sistemas de folha por trás, com a mesma API:
  * "folha-de-pagamento" (`Usuario/Cargos_salarios/...`): `listaCargos` dá os cargos, `listaAnosFolha` os anos e
    `ListaFolhaPagamento` (formulário, paginado como DataTables) as linhas, com o bruto do mês em `salario`.
    O líquido vem do detalhe de cada linha (`BuscaPorId`). Folha mensal = `tipo_folha` 3.
  * "folha-de-pagamento-contratos", o Gespam (`Usuario/ContratosFolhaPagamento/...`): `ListaCargosScroll` busca os
    cargos por trecho do nome, `ListaValoresContratoFuncionario` traz as linhas (bruto em `cal_valor`) e
    `BuscaInformacoesPorContratoPeriodo` o líquido. Folha mensal = `rec_execucao` 5.
  O robô tenta primeiro o sistema do link; se ele não tem eleitos ou o último mês é velho, tenta o outro e fica
  com o mês mais recente (há cidades que trocaram de sistema e deixaram a folha antiga no ar).
- Se a API responde 429 ou 403, a página mostra um captcha. O robô não passa por ele: para e avisa.

Só a folha mensal entra (13º, adiantamentos, folha avulsa e rescisão ficam de fora). Só os cargos de mandato
(prefeito, vice, vereador) são pedidos. O CPF que vem mascarado na lista não é lido nem guardado.
"""

from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import BUSCA_CARGOS, UA, Http, Linha, SemConsulta, mandato, sem_acento

API = "https://apitransparencia.abase.com.br/"
PORTAL = "https://transparencia.abase.com.br/"
EMPRESAS = ("abase",)   # valores da coluna `empresa` do orgaos.csv que este robô atende
MENSAL_USUARIO, MENSAL_GESPAM = "3", "5"
TELA_GESPAM = "folha_de_pagamento_contratos"
# Entidades que não são nem a prefeitura nem a Câmara.
OUTRA_ENTIDADE = re.compile(r"RPPS|PREVID|REGIME PROPRIO|FUNDO|INSTITUTO|CONSORCIO|AUTARQ|HOSPITAL|SAAE|AGUA|FUNDAC")
SITUACAO_GESPAM = {1: "Ativo", 2: "Afastado", 3: "Exonerado"}


class Recusa(ConnectionError):
    """A API pediu captcha (429/403): parar esta coleta e tentar de novo com navegador/CapSolver."""


class ForaDoAr(ConnectionError):
    """A API não respondeu (rede, DNS, 5xx): vira 'erro', nunca 'sem-consulta'."""


_RECUSADO = threading.Event()   # depois de um 429/403, nenhum órgão chama mais a API nesta coleta


class Abase:
    """Cliente da API. Todos os órgãos usam o mesmo servidor, então as chamadas de todas as linhas de execução
    passam por uma trava só, uma por vez, com pausa entre elas."""

    _trava = threading.Lock()
    _ultima = 0.0

    def __init__(self, http: Http | None = None, pausa: float = 1.0):
        self.http = http or Http(tempo=20, tentativas=2)
        self.pausa = pausa

    def _chamar(self, caminho: str, params: dict, form: dict | None, post: bool) -> dict:
        if _RECUSADO.is_set():
            raise Recusa("Abase: a API já pediu captcha nesta coleta; parado para nova tentativa com navegador/CapSolver")
        url = API + caminho + "?" + urllib.parse.urlencode(params)
        h = {"User-Agent": UA, "Accept": "application/json", "Origin": PORTAL.rstrip("/"), "Referer": PORTAL}
        dados = None
        if post:
            if form is not None:
                dados = urllib.parse.urlencode(form).encode()
                h["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
            else:
                dados = b""
                h["Content-Type"] = "application/json"
        erro, rede = None, False
        for i in range(self.http.tentativas):
            with Abase._trava:
                espera = self.pausa - (time.monotonic() - Abase._ultima)
                if espera > 0:
                    time.sleep(espera)
                try:
                    req = urllib.request.Request(url, data=dados, headers=h, method="POST" if post else "GET")
                    with urllib.request.urlopen(req, timeout=self.http.tempo) as r:
                        corpo = r.read()
                    erro = None
                except urllib.error.HTTPError as e:
                    if e.code in (403, 429):
                        _RECUSADO.set()
                        raise Recusa(f"Abase {caminho}: {e.code} (a página pediria captcha)") from e
                    erro, rede = e, e.code >= 500
                    if e.code < 500:
                        break
                except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                    erro, rede = e, True
                finally:
                    Abase._ultima = time.monotonic()
            if erro is None:
                return json.loads(corpo or b"null") or {}
            time.sleep(2 * (i + 1))
        raise (ForaDoAr if rede else ConnectionError)(f"Abase {caminho}: {erro}")

    def get(self, caminho: str, params: dict) -> dict:
        return self._chamar(caminho, params, None, post=False)

    def post(self, caminho: str, params: dict, form: dict | None = None) -> dict:
        return self._chamar(caminho, params, form, post=True)


# --- o link ---

def ler_link(link: str) -> tuple[str, str, str | None]:
    """(sistema, código, entidade) do link do PNTP. Sistema: 'usuario', 'gespam' ou '' (página inicial)."""
    p = urllib.parse.urlsplit(link or "")
    if "abase.com.br" not in p.netloc:
        raise SemConsulta(f"link fora da Abase: {link}")
    partes = [x for x in p.path.split("/") if x]
    if len(partes) < 2:
        raise SemConsulta(f"link sem código do órgão: {link}")
    rota, codigo = partes[0], urllib.parse.unquote(partes[-1])
    sistema = {"folha-de-pagamento": "usuario", "folha-de-pagamento-contratos": "gespam"}.get(rota, "")
    ent = urllib.parse.parse_qs(p.query).get("entidade", [None])[0]
    return sistema, codigo, ent if ent and ent.isdigit() else None


def escolher_entidade(entidades: list[dict], orgao: str, do_link: str | None) -> tuple[str, str]:
    """A entidade (código, nome) da prefeitura ou da Câmara, pelo nome; o link desempata."""
    nomes = {str(e.get("cod_Entidade")): str(e.get("prefeitura") or "").strip() for e in entidades}
    camara = [c for c, n in nomes.items() if re.search(r"CAMARA|LEGISLATIV", sem_acento(n))]
    outras = [c for c, n in nomes.items() if OUTRA_ENTIDADE.search(sem_acento(n))]
    pref = [c for c in nomes if c not in camara and c not in outras]
    alvo = camara if orgao == "camara" else pref
    if do_link in alvo:
        return do_link, nomes[do_link]
    if alvo:
        return alvo[0], nomes[alvo[0]]
    raise SemConsulta(f"nenhuma entidade de {orgao} entre: {'; '.join(nomes.values())}")


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return round(float(v), 2)
    except (TypeError, ValueError):
        return None


# --- os dois sistemas ---

class Usuario:
    """O sistema 'folha-de-pagamento' (Cargos_salarios)."""

    nome = "folha-de-pagamento"

    def __init__(self, a: Abase, codigo: str):
        self.a, self.codigo = a, codigo

    def entidades(self, anos: list[int]) -> list[dict]:
        return self.a.get("Usuario/Cargos_salarios/ListaEntidades", {"token": self.codigo}).get("data") or []

    def cargos(self, anos: list[int]) -> list[str]:
        r = self.a.get("Usuario/Cargos_salarios/listaCargos", {"token": self.codigo})
        return sorted({str(c).strip() for c in r.get("data") or [] if mandato(str(c))})

    def anos(self) -> list[int]:
        r = self.a.get("Usuario/Cargos_salarios/listaAnosFolha", {"token": self.codigo})
        return sorted({int(x) for x in r.get("data") or [] if str(x).isdigit()}, reverse=True)

    def linhas(self, entidade: str, anos: list[int], cargo: str) -> list[dict]:
        out, start = [], 0
        while True:
            form = {"draw": 1, "start": start, "length": 200, "tipo_folha": MENSAL_USUARIO, "entidade": entidade,
                    "token": self.codigo, "mes": "", "ano": ",".join(map(str, anos)), "situacao": "", "nome": "",
                    "cargo": cargo, "secretaria": "", "tipoFuncionario": "", "dataAdmissao": ""}
            r = self.a.post("Usuario/Cargos_salarios/ListaFolhaPagamento", {}, form)
            if r.get("status") not in (None, "success"):
                raise ConnectionError(f"Abase ListaFolhaPagamento: {r.get('message')}")
            dados = r.get("data") or []
            for d in dados:
                out.append({"id": d.get("codigo"), "nome": d.get("nome"), "cargo": d.get("cargo"),
                            "ano": d.get("ano"), "mes": d.get("mes"), "bruto": _num(d.get("salario")),
                            "situacao": {"Demitido": "Exonerado"}.get(str(d.get("situacao") or "").strip(),
                                                                     d.get("situacao"))})
            start += len(dados)
            if not dados or start >= int(r.get("recordsFiltered") or 0):
                return out

    def liquido(self, linha: dict) -> float | None:
        r = self.a.get("Usuario/Cargos_salarios/BuscaPorId", {"token": self.codigo, "id": linha["id"]})
        return _num((r.get("data") or {}).get("liquido"))


class Gespam:
    """O sistema 'folha-de-pagamento-contratos' (ContratosFolhaPagamento)."""

    nome = "folha-de-pagamento-contratos"

    def __init__(self, a: Abase, codigo: str):
        self.a, self.codigo = a, codigo
        self._agrupa = None

    def agrupa(self) -> bool:
        if self._agrupa is None:  # o mesmo parâmetro que a página lê e manda junto
            try:
                r = self.a.get("Administrador/Parametros/TotalizarFolhaPorAgrupadores", {"token": self.codigo})
                self._agrupa = bool(r.get("data"))
            except ConnectionError:
                self._agrupa = False
        return self._agrupa

    def entidades(self, anos: list[int]) -> list[dict]:
        """As entidades do ano mais novo que tem alguma: em janeiro o ano corrente pode ainda não ter nenhuma."""
        for ano in anos:
            r = self.a.get("Usuario/Transparencia/BuscaEntidades",
                           {"token": self.codigo, "ano": ano, "tela": TELA_GESPAM})
            if r.get("data"):
                return r["data"]
        return []

    def anos(self) -> list[int]:
        r = self.a.get("Usuario/Transparencia/BuscaAnos", {"token": self.codigo, "tela": TELA_GESPAM})
        return sorted({int(x["exercicio"]) for x in r.get("data") or [] if x.get("exercicio")}, reverse=True)

    def cargos(self, anos: list[int]) -> list[str]:
        """Os cargos de mandato, como 'id|descrição' (o filtro da lista é pelo id)."""
        achados = {}
        for ano in anos:
            for busca in BUSCA_CARGOS:
                start = 0
                while True:
                    r = self.a.post("Usuario/ContratosFolhaPagamento/ListaCargosScroll", {},
                                    {"token": self.codigo, "start": start, "busca": busca, "ano": ano,
                                     "tela": TELA_GESPAM})
                    dados = r.get("data") or []
                    for c in dados:
                        if mandato(str(c.get("car_descricao") or "")):
                            achados[str(c["car_id"])] = str(c["car_descricao"]).strip()
                    start += len(dados)
                    if len(dados) < 10:
                        break
        return [f"{i}|{d}" for i, d in sorted(achados.items(), key=lambda x: x[1])]

    def linhas(self, entidade: str, anos: list[int], cargo: str) -> list[dict]:
        car_id = cargo.split("|", 1)[0]
        out = []
        for ano in anos:
            filtro = {"entidade": entidade, "ano": str(ano), "mes": None, "rec_execucao": MENSAL_GESPAM,
                      "tfunc_id": None, "hco_tipocontrato": None, "situacao": None, "pes_id": None,
                      "car_id": car_id, "fca_id": None, "hco_regimetrab": None,
                      "prm_totaliza_por_agrupadores": self.agrupa()}
            start = 0
            while True:
                r = self.a.post("Usuario/ContratosFolhaPagamento/ListaValoresContratoFuncionario", {},
                                {"draw": 1, "start": start, "length": 200, "token": self.codigo,
                                 "jsonData": json.dumps(filtro)})
                if r.get("status") not in (None, "success", True):
                    raise ConnectionError(f"Abase ListaValoresContratoFuncionario: {r.get('message')}")
                dados = r.get("data") or []
                for d in dados:
                    per = str(d.get("rec_periodo") or "")
                    out.append({"id": d.get("cont_id"), "periodo": d.get("rec_periodo"), "nome": d.get("nome"),
                                "cargo": d.get("car_descricao"), "ano": int(per[:4]) if len(per) == 6 else None,
                                "mes": int(per[4:]) if len(per) == 6 else None, "bruto": _num(d.get("cal_valor")),
                                "situacao": SITUACAO_GESPAM.get(d.get("situacao"), str(d.get("situacao") or ""))})
                start += len(dados)
                if not dados or start >= int(r.get("recordsFiltered") or 0):
                    break
        return out

    def liquido(self, linha: dict) -> float | None:
        filtro = {"cont_id": linha["id"], "periodo": linha["periodo"], "rec_execucao": MENSAL_GESPAM,
                  "prm_totaliza_por_agrupadores": self.agrupa()}
        r = self.a.post("Usuario/ContratosFolhaPagamento/BuscaInformacoesPorContratoPeriodo",
                        {"token": self.codigo, "jsonData": json.dumps(filtro)})
        return _num((r.get("data") or {}).get("liquido"))


# --- coletar ---

def _mes_corte(hoje: date, atras: int) -> tuple[int, int]:
    n = hoje.year * 12 + hoje.month - 1 - atras
    return n // 12, n % 12 + 1


def coletar(orgao: dict, meses: int, a: Abase | None = None, com_liquido: bool = True) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados da folha mensal.

    Tenta primeiro o sistema do link. Se ele não tem eleitos, ou se o último mês dele é velho (mais de 3 meses
    atrás), tenta o outro e fica com o que tem o mês mais recente: há cidades que trocaram de sistema e deixaram
    a folha antiga no ar.
    """
    a = a or Abase()
    sistema, codigo, ent_link = ler_link(orgao["link"])
    ordem = [Usuario, Gespam] if sistema != "gespam" else [Gespam, Usuario]
    corte = _mes_corte(date.today(), 3)
    motivos, achados = [], []
    for Sistema in ordem:
        s = Sistema(a, codigo)
        try:
            anos = [x for x in s.anos() if x <= date.today().year]
        except (Recusa, ForaDoAr):
            raise
        except ConnectionError as e:
            motivos.append(f"{s.nome}: {e}")
            continue
        if not anos:
            motivos.append(f"{s.nome}: sem anos publicados")
            continue
        # Em janeiro e fevereiro o ano novo já está na lista, quase sem folha, e ocuparia o lugar de um ano com meses da
        # janela: entra também o ano em que ela começa quando a última folha é a do mês de corte.
        inicio = _mes_corte(date.today(), 3 + meses - 1)[0]
        anos = [x for i, x in enumerate(anos) if i < (meses + 11) // 12 + 1 or x >= inicio]
        try:
            entidade, nome_ent = escolher_entidade(s.entidades(anos), orgao["orgao"], ent_link)
        except SemConsulta as e:
            motivos.append(f"{s.nome}: {e}")
            continue
        cargos = s.cargos(anos)
        if not cargos:
            motivos.append(f"{s.nome}: sem cargo de prefeito, vice ou vereador")
            continue
        brutas, vistos = [], set()
        for cargo in cargos:
            for r in s.linhas(entidade, anos, cargo):
                chave = (r["id"], r["ano"], r["mes"])
                if r["ano"] and r["mes"] and chave not in vistos and mandato(str(r["cargo"] or "")):
                    vistos.add(chave)
                    brutas.append(r)
        # Um mês em que todo mundo está com zero é folha ainda aberta (ex.: o mês corrente).
        com_valor = {(r["ano"], r["mes"]) for r in brutas if r["bruto"]}
        todos_meses = sorted(com_valor, reverse=True)[:meses]
        vistos_cargo = {str(r["cargo"] or "").strip() for r in brutas}
        nomes_cargo = vistos_cargo or {c.split("|", 1)[-1] for c in cargos}
        resumo = {"consulta": f"{s.nome} entidade {entidade} ({nome_ent})", "meses_publicados": len(todos_meses),
                  "ultimo_mes": f"{todos_meses[0][0]}-{todos_meses[0][1]:02d}" if todos_meses else "",
                  "cargos": "; ".join(sorted(nomes_cargo))}
        if not todos_meses:
            if brutas:
                achados.append(((0, 0), s, Sistema, entidade, brutas, todos_meses, resumo))
            else:
                motivos.append(f"{s.nome}: cargos sem linhas na entidade {entidade}")
            continue
        achados.append((todos_meses[0], s, Sistema, entidade, brutas, todos_meses, resumo))
        if todos_meses[0] >= corte:
            break
    if not achados:
        raise SemConsulta("; ".join(motivos) or "nenhum sistema de folha respondeu")
    # o mês mais recente ganha; no empate, o primeiro sistema tentado
    _, s, Sistema, entidade, brutas, todos_meses, resumo = max(achados, key=lambda x: x[0])
    if not todos_meses:
        return [], resumo
    hoje = date.today().isoformat()
    fonte = f"{PORTAL}{'folha-de-pagamento-contratos' if Sistema is Gespam else 'folha-de-pagamento'}/" \
            f"{urllib.parse.quote(codigo, safe='=!')}?entidade={entidade}"
    escolhidos = set(todos_meses)
    out = []
    for r in sorted(brutas, key=lambda r: (r["ano"], r["mes"], str(r["nome"]))):
        if (r["ano"], r["mes"]) not in escolhidos:
            continue
        cargo = str(r["cargo"] or "").strip()
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
            municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="abase", mandato=mandato(cargo),
            nome=re.sub(r"\s+", " ", str(r["nome"] or "")).strip(), cargo=cargo,
            competencia=f"{r['ano']}-{r['mes']:02d}", bruto=r["bruto"],
            liquido=s.liquido(r) if com_liquido else None,
            situacao=str(r["situacao"] or "").strip(), fonte=fonte, coletado_em=hoje))
    return out, resumo
