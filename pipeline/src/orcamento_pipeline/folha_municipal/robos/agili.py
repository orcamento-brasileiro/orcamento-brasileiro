"""Robô da Agili (ÁGILIBlue Transparência, transparencia.agilicloud.com.br/<órgão>/pessoal/servidores), quase todo
em Mato Grosso, e do mesmo portal no Rio Grande do Norte (transparencia.agilirn.com.br).

Como a página faz, sem captcha nem login:
1. A API fica em `https://<host>/api/` (é o `urlAPI` do `app.config.json` de todos os hosts vistos: agilicloud,
   o de Sorriso, agilirn e transparencia.nobres.mt.gov.br).
2. Cada chamada leva o cabeçalho `uc: <órgão>`, o primeiro trecho do caminho do link (ex.: `prefjuara-mt`). O
   servidor só aceita o nome em minúsculas, e o urllib manda `Uc`: por isso este robô usa o http.client direto.
3. `GET filtro/get/?model=<ServidoresGridDto>&idItemMenu=-30` devolve os filtros da tela "Servidores"; o corpo da
   busca é essa mesma lista com os valores preenchidos (Ano, Mes e Cargo com o operador "Contém").
4. `POST gestaopessoas/funcionarios/servidores/obterdadosservidores/?model=...&page=0&size=100&withCount=true` traz
   uma linha por vínculo e tipo de folha ("Mensal", "13º Salário", "Férias"...), com salarioBruto e salarioLiquido.
   Guardamos só a folha "Mensal"; o que ficou de fora vai contado na coluna `consulta` do estado.

Links que mudaram: o servidor responde 410 com `novaUrl` quando o portal do órgão foi para outro endereço, e os
links antigos (`portal.<órgão>.agilicloud.com.br/Cidadao/ConsultaServidores.aspx`) não existem mais. Nesses casos o
robô procura o órgão pelo município na lista do seletor do portal (`seletor/get`).

A resposta traz o CPF mascarado; ele nunca é lido nem guardado.
"""

from __future__ import annotations

import http.client
import json
import re
import time
import urllib.parse
from collections import Counter
from datetime import date

from ..comum import BUSCA_CARGOS, UA, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("agili", "outra:agilirn.com.br",
            "outra:transparencia-ocmblue.com.br")   # o mesmo portal num domínio próprio (Câmara de Jateí, 05/12/2026)
HOST_PADRAO = "transparencia.agilicloud.com.br"
MODELO = "Agili.Blue.Portal.Shared.GestaoPessoas.Dto.Servidores.ServidoresGridDto"
FILTROS = f"filtro/get/?model={MODELO}&idItemMenu=-30"
BUSCA = "gestaopessoas/funcionarios/servidores/obterdadosservidores/?model=" + MODELO + \
        "&page={pagina}&size={tamanho}&withCount=true"
CONTEM = 8          # operador "Contém" do filtro de texto
ELETIVO = -4        # IdFormaIngressoFunc "Eletivo" (a lista é a mesma em todos os portais: geral/obterDadosEnum)
MENSAL = "MENSAL"   # tipoCalculo da folha do mês (as outras: 13º Salário, Férias, Complementar...)
BUSCA_MESES = 24    # quantos meses para trás procurar folhas publicadas


class HttpAgili(Http):
    """O comum.Http, mas pelo http.client, que deixa o cabeçalho `uc` em minúsculas (o urllib manda `Uc`)."""

    def chamar(self, url: str, corpo=None, cabecalhos: dict | None = None) -> tuple[int, bytes]:
        h = {"User-Agent": UA, "Accept": "application/json"} | (cabecalhos or {})
        dados = None
        if corpo is not None:
            dados = json.dumps(corpo).encode()
            h["Content-Type"] = "application/json"
        p = urllib.parse.urlsplit(url)
        conexao = http.client.HTTPSConnection if p.scheme == "https" else http.client.HTTPConnection
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            c = conexao(p.netloc, timeout=self.tempo)
            try:
                c.request("POST" if dados is not None else "GET", p.path + (f"?{p.query}" if p.query else ""),
                          body=dados, headers=h)
                r = c.getresponse()
                st, b = r.status, r.read()
                if st < 500 or i == self.tentativas - 1:
                    return st, b
                erro = f"{st}"
            except (OSError, http.client.HTTPException) as e:
                erro = e
            finally:
                c.close()
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


def ler_link(link: str) -> tuple[str, str]:
    """(host, órgão) do link do PNTP. No link antigo o órgão vem no nome do host."""
    p = urllib.parse.urlsplit(link if "//" in link else "https://" + link)
    host = p.netloc.lower()
    m = re.fullmatch(r"portal\.([a-z0-9-]+)\.agilicloud\.com\.br", host)
    if m:
        return HOST_PADRAO, m.group(1)
    trecho = [t for t in p.path.split("/") if t]
    if not trecho:
        raise SemConsulta(f"link sem o nome do órgão: {link}")
    return host, trecho[0]


def _tipo(nome_razao: str, uc: str) -> str | None:
    n = sem_acento(nome_razao)
    if "CAMARA" in n or uc.startswith("cam"):
        return "camara"
    if re.search(r"PREV|FUNDO|FUNDAC|SAUDE|CONSORC|INSTITUTO|AUTARQ|SANEAM|AGUA", n):
        return None
    if "PREFEITURA" in n or "MUNICIPIO" in n:
        return "prefeitura"
    return None


class Agili:
    def __init__(self, http: Http | None = None):
        self.http = http or HttpAgili(tempo=20, tentativas=2)  # tempo curto: um portal fora do ar não prende a fila

    # --- chamadas ---

    def chamar(self, host: str, uc: str, caminho: str, corpo=None):
        st, dados = self.http.chamar(f"https://{host}/api/{caminho}", corpo, {"uc": uc})
        if st == 410:  # "O Portal da Transparência de ... mudou de endereço"
            try:
                nova = json.loads(dados)["data"][0]["novaUrl"]
            except (ValueError, KeyError, IndexError, TypeError):
                nova = ""
            raise Mudou(nova)
        if st == 404:
            raise NaoExiste(f"{host}/{uc}")
        if st in (401, 403):
            raise SemConsulta(f"o portal recusou o robô ({st})")
        if st >= 400:
            raise ConnectionError(f"Agili {host}/{uc} {caminho[:40]}: {st} {dados[:150]!r}")
        return json.loads(dados or b"null")

    def seletor(self, host: str) -> list[dict]:
        try:
            r = self.chamar(host, "", "seletor/get")
        except (Mudou, NaoExiste, SemConsulta, ConnectionError, ValueError):
            return []
        return r if isinstance(r, list) else []

    # --- achar o órgão ---

    def achar(self, orgao: dict) -> tuple[str, str, list[dict]]:
        """(host, órgão no portal, filtros da tela de servidores), seguindo mudanças de endereço."""
        host, uc = ler_link(orgao["link"])
        tentados, reserva = [], None
        for _ in range(5):
            tentados.append(f"{host}/{uc}")
            try:
                filtros = self.chamar(host, uc, FILTROS)
                campos = (filtros or {}).get("fields") or []
                if not any(c.get("field") == "Mes" for c in campos):
                    raise SemConsulta(f"{host}/{uc}: a tela de servidores não tem filtro por mês")
                return host, uc, campos
            except Mudou as e:
                n = urllib.parse.urlsplit(str(e))
                if not n.netloc:
                    raise SemConsulta(f"{host}/{uc}: o portal mudou de endereço, sem dizer para onde") from None
                host, uc = n.netloc.lower(), ([t for t in n.path.split("/") if t] or [uc])[0]
                # o aviso às vezes erra o host (Assú/RN: "agilicloud.agilirn.com.br" no lugar de
                # "transparencia.agilirn.com.br"); se o do aviso falhar, tenta transparencia.<domínio>
                primeiro, _, dominio = host.partition(".")
                reserva = f"transparencia.{dominio}" if primeiro != "transparencia" and "." in dominio else None
            except ConnectionError:
                if not reserva:
                    raise
                host, reserva = reserva, None
            except NaoExiste:
                if reserva:
                    host, reserva = reserva, None
                    continue
                outro = self.pelo_seletor(host, orgao, uc)
                if not outro or f"{host}/{outro}" in tentados:
                    raise SemConsulta(f"{' → '.join(tentados)}: o órgão não existe no portal da Agili") from None
                uc = outro
        raise SemConsulta(f"{' → '.join(tentados)}: endereços demais")

    def pelo_seletor(self, host: str, orgao: dict, uc: str) -> str | None:
        """O nome do órgão no portal pelo município e pelo tipo (prefeitura ou Câmara), se só houver um."""
        mun = sem_acento(orgao["municipio"]).replace("'", " ").split()
        achados = [s["shortname"] for s in self.seletor(host)
                   if sem_acento(s.get("municipio") or "").replace("'", " ").split() == mun
                   and (s.get("uf") or "").strip() == orgao["uf"]
                   and _tipo(s.get("nomeRazaoSocial") or "", s.get("shortname") or "") == orgao["orgao"]]
        return achados[0] if len(achados) == 1 and achados[0] != uc else None

    # --- ler ---

    def corpo(self, campos: list[dict], ano: int, mes: int, filtro: tuple | None) -> list[dict]:
        """A lista de filtros da tela com Ano, Mes e um filtro a mais: (campo, valor, operador)."""
        out = []
        for c in campos:
            c = dict(c)
            c["label"] = c.pop("displayName", None)
            c["value"] = c["valueFinnaly"] = None
            c["operatorValue"] = c.get("operatorDefault")
            if c.get("field") == "Ano":
                c["value"] = ano
            elif c.get("field") == "Mes":
                c["value"] = mes
            elif filtro and c.get("field") == filtro[0]:
                c["value"], c["operatorValue"], c["checked"] = filtro[1], filtro[2], True
            out.append(c)
        return out

    def buscar(self, host, uc, campos, ano, mes, filtro=None, tamanho=100) -> tuple[int, list[dict]]:
        """(total, linhas) da folha do mês; com `tamanho=1` serve só para saber se o mês foi publicado."""
        linhas, pagina = [], 0
        while True:
            r = self.chamar(host, uc, BUSCA.format(pagina=pagina, tamanho=tamanho), self.corpo(campos, ano, mes, filtro))
            r = r or {}
            total = int(r.get("totalResult") or 0)
            linhas += r.get("data") or []
            pagina += 1
            if tamanho == 1 or not r.get("data") or len(linhas) >= total or pagina >= int(r.get("totalPages") or 0):
                return total, linhas


class Mudou(Exception):
    """O portal do órgão mudou de endereço (410); a mensagem é o endereço novo."""


class NaoExiste(Exception):
    """O portal não conhece esse órgão (404)."""


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def eleito(r: dict, cargo: str, orgao: dict) -> str | None:
    """O mandato pelo nome do cargo; na Câmara, também quem entrou por eleição ("PRESIDENTE", "1º SECRETÁRIO"...),
    porque lá o único cargo eletivo é o de vereador. Na prefeitura não: o conselheiro tutelar também é "Eletivo"."""
    m = mandato(cargo)
    if not m and orgao["orgao"] == "camara" and r.get("idFormaIngressoFunc") == ELETIVO:
        return "vereador"
    return m


def _linha(orgao: dict, r: dict, cargo: str, m: str, ano: int, mes: int, fonte: str, hoje: date) -> Linha:
    return Linha(
        ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
        orgao=orgao["orgao"], empresa="agili", mandato=m, nome=str(r.get("nomeRazaoSocial") or "").strip(),
        cargo=cargo, competencia=f"{ano}-{mes:02d}", bruto=_num(r.get("salarioBruto")),
        liquido=_num(r.get("salarioLiquido")), situacao=str(r.get("tipoSituacaoVincTrab") or "").strip(),
        fonte=fonte, coletado_em=hoje.isoformat())


def _sem_eleitos(a: Agili, host: str, uc: str, campos: list[dict], hoje: date) -> dict:
    """Nenhum eleito em BUSCA_MESES meses: há folha publicada (o órgão fica sem-eleitos) ou não (sem-consulta)?"""
    ano, mes = (hoje.year, hoje.month - 3) if hoje.month > 3 else (hoje.year - 1, hoje.month + 9)
    for _ in range(3):
        try:
            if a.buscar(host, uc, campos, ano, mes, tamanho=1)[0]:
                return {"consulta": f"{host}/{uc}", "meses_publicados": "", "cargos": "",
                        "ultimo_mes": f"{ano}-{mes:02d}"}
        except ConnectionError:
            pass
        ano, mes = (ano, mes - 1) if mes > 1 else (ano - 1, 12)
    raise SemConsulta(f"{host}/{uc}: nenhuma folha publicada nos últimos {BUSCA_MESES} meses")


def coletar(orgao: dict, meses: int, a: Agili | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado.

    Um mês conta como publicado se tem a folha mensal dos eleitos. Um mês que só tem o 13º ou um adiantamento (a
    folha mensal ainda não saiu) não conta, e o robô procura um mês mais para trás. A folha inteira sem filtro só é
    pedida uma vez, quando não há eleito nenhum (para separar "sem eleitos" de "sem folha"): num mês ainda vazio esse
    pedido trava o servidor da Agili, que devolve 500 depois de ~30 s.
    """
    a = a or Agili()
    hoje = hoje or date.today()
    host, uc, campos = a.achar(orgao)
    if hasattr(a.http, "tempo"):
        a.http.tempo = max(a.http.tempo, 60)  # o portal respondeu; as buscas numa folha grande demoram mais
    fonte = f"https://{host}/{uc}/pessoal/servidores"
    pedidos = [("Cargo", termo, CONTEM) for termo in BUSCA_CARGOS]
    if orgao["orgao"] == "camara" and any(c.get("field") == "IdFormaIngressoFunc" for c in campos):
        pedidos.append(("IdFormaIngressoFunc", ELETIVO, 1))
    out, cargos, fora, publicados = [], set(), Counter(), []
    ano, mes = hoje.year, hoje.month
    for _ in range(BUSCA_MESES):
        if len(publicados) >= meses:
            break
        vistos, do_mes, outras = set(), [], Counter()
        for filtro in pedidos:
            for r in a.buscar(host, uc, campos, ano, mes, filtro)[1]:
                cargo = str(r.get("cargoDescricao") or "").strip()
                m = eleito(r, cargo, orgao)
                tipo = str(r.get("tipoCalculo") or "").strip()
                # o `id` é do vínculo: a mesma pessoa tem uma linha por tipo de folha (Mensal, 13º...)
                chave = (r.get("id") or r.get("matricula") or r.get("nomeRazaoSocial"), tipo, cargo)
                if not m or chave in vistos:
                    continue
                vistos.add(chave)
                if sem_acento(tipo) != MENSAL:
                    outras[tipo or "?"] += 1
                    continue
                do_mes.append(_linha(orgao, r, cargo, m, ano, mes, fonte, hoje))
        if do_mes:
            publicados.append((ano, mes))
            out += do_mes
            cargos |= {x.cargo for x in do_mes}
            fora += outras
        ano, mes = (ano, mes - 1) if mes > 1 else (ano - 1, 12)
    if not publicados:
        return [], _sem_eleitos(a, host, uc, campos, hoje)
    resumo = {"consulta": f"{host}/{uc}", "meses_publicados": len(publicados),
              "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}", "cargos": "; ".join(sorted(cargos))}
    if fora:  # as folhas que não são a do mês (13º, férias...) ficam fora; o estado diz quantas
        resumo["consulta"] += "; fora: " + ", ".join(f"{t} {n}" for t, n in fora.most_common())
    return out, resumo
