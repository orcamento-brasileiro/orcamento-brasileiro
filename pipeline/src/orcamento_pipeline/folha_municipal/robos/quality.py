"""Robô da Quality Sistemas (web.qualitysistemas.com.br): portais de prefeituras e Câmaras de MS e MT.

Como a página faz, sem captcha nem login:
1. O portal é um app React. Ao abrir `/index.html` o servidor manda o cookie `qs_portal` (dura 30 min); sem ele a API
   responde 403 `ACESSO_DO_PORTAL_NEGADO` e a própria página recarrega o /index.html para ganhar outro.
2. O órgão é o último trecho do link do PNTP (`.../folha_de_pagamento/camara_municipal_de_rio_negro`; o mesmo nome
   serve nos links de "cargos_e_salarios" e "portal/transparencia_publica").
3. `GET /api/v1/folha-de-pagamento/<órgão>` dá os anos com folha; `.../orgaos?ano=&mes=` é vazio quando o mês ainda
   não foi publicado; `.../cargos/busca?ano=&mes=&termo=` (o campo "Buscar" da página) procura o termo no nome, no
   cargo, na secretaria e no departamento e devolve as pessoas com salário base, 13º, férias, outros proventos,
   descontos e líquido.

Só os termos dos cargos de mandato (PREFEIT, VEREAD...) são buscados, e o cargo de cada pessoa passa por
comum.mandato. O portal mostra o CPF mascarado (***.123.456-**); ele não é guardado.
"""

from __future__ import annotations

import http.cookiejar
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Http, Linha, SemConsulta, mandato

EMPRESAS = ("outra:qualitysistemas.com.br",)
RAIZ = "https://web.qualitysistemas.com.br"
API = RAIZ + "/api/v1/folha-de-pagamento/"
ENTIDADE = RAIZ + "/api/v1/entidade/"
PAGINA = RAIZ + "/folha_de_pagamento/{entidade}?ano={ano}&mes={mes}"
JANELA = 24   # quantos meses para trás procurar folha publicada, a contar do mês corrente
# A busca é lenta nas prefeituras grandes (até 13 s por termo): cada órgão busca só os termos dos seus mandatos.
# "PREFEIT" acha prefeito e vice; na Câmara a Mesa pode vir como "Presidente da Câmara" ou "Agente Político".
TERMOS = {"prefeitura": ("PREFEIT",), "camara": ("VEREAD", "EDIL", "PRESIDENTE", "POLITIC")}
# Os proventos da tabela da página (o "Total" que ela mostra é a soma deles; o líquido é total menos descontos).
PROVENTOS = ("salarioBase", "decimoTerceiro", "ferias", "outrosProventos")


class Sessao(Http):
    """O comum.Http (pausa entre chamadas e novas tentativas) guardando o cookie do portal."""

    def __init__(self, pausa: float = 0.4, tentativas: int = 3, tempo: int = 60):
        super().__init__(pausa, tentativas, tempo)
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def pedir(self, url: str) -> tuple[int, bytes]:
        h = {"User-Agent": UA, "Accept": "application/json"}
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(url, headers=h), timeout=self.tempo) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read()
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


class Quality:
    def __init__(self, http=None):
        self.http = http or Sessao()

    def api(self, entidade: str, caminho: str = "", base: str = API, **params):
        url = base + urllib.parse.quote(entidade) + caminho
        if params:
            url += "?" + urllib.parse.urlencode(params)
        for tentativa in range(2):
            st, corpo = self.http.pedir(url)
            try:
                dados = json.loads(corpo or b"null")
            except ValueError:
                dados = None
            codigo = dados.get("code", "") if isinstance(dados, dict) else ""
            if codigo == "ACESSO_DO_PORTAL_NEGADO" and tentativa == 0:
                self.http.pedir(RAIZ + "/index.html")   # o que a página faz: ganha um cookie novo
                continue
            if st == 200:
                return dados
            msg = dados.get("message", "") if isinstance(dados, dict) else corpo[:150]
            if 400 <= st < 500 and codigo:
                raise SemConsulta(f"{entidade}: {codigo} ({msg})")
            raise ConnectionError(f"Quality {caminho or entidade}: {st} {msg}")
        raise ConnectionError(f"Quality {entidade}: o portal negou o acesso mesmo com cookie novo")

    def modulos(self, entidade: str) -> list[str] | None:
        """Os nomes dos módulos que o órgão tem no portal; None se o órgão não estiver no portal."""
        try:
            return [m.get("nome", "") for m in (self.api(entidade, base=ENTIDADE) or {}).get("modulos") or []]
        except SemConsulta:
            return None

    def publicado(self, entidade: str, ano: int, mes: int) -> bool:
        return bool(self.api(entidade, "/orgaos", ano=ano, mes=mes))

    def buscar(self, entidade: str, ano: int, mes: int, termo: str) -> list[dict]:
        """As pessoas que a busca acha, com a secretaria e o departamento de cada uma."""
        out = []
        for sec in self.api(entidade, "/cargos/busca", ano=ano, mes=mes, termo=termo) or []:
            for grupo in sec.get("grupos") or []:
                for s in grupo.get("servidores") or []:
                    out.append(s | {"_secretaria": sec.get("secretaria", ""), "_departamento": sec.get("departamento", "")})
        return out


def entidade_do_link(link: str) -> str:
    caminho = urllib.parse.urlparse(link or "").path.strip("/")
    if "qualitysistemas.com.br" not in (link or "") or not caminho:
        raise SemConsulta(f"link fora do portal da Quality: {link}")
    return caminho.split("/")[-1]


def _num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _meses_para_tras(hoje: date, n: int):
    ano, mes = hoje.year, hoje.month
    for _ in range(n):
        yield ano, mes
        ano, mes = (ano, mes - 1) if mes > 1 else (ano - 1, 12)


def coletar(orgao: dict, meses: int, q: Quality | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    q = q or Quality()   # uma sessão por órgão: cada uma com seu cookie e sua pausa
    hoje = hoje or date.today()
    entidade = entidade_do_link(orgao["link"])
    try:
        pagina = q.api(entidade) or {}
    except SemConsulta as e:
        mods = q.modulos(entidade) if "ENTIDADE_NAO_ENCONTRADA" in str(e) else None
        if mods is not None:
            raise SemConsulta(f"{entidade}: o órgão está no portal da Quality, mas sem o módulo Folha de Pagamento "
                              f"(tem: {', '.join(m for m in mods if re.search('sal[aá]r|holerite|pessoal', m, re.I))}"
                              "; Cargos e Salários só traz o salário de cada cargo e o total do mês, sem nome)") from e
        raise
    anos = set(pagina.get("anos") or [])
    if not anos:
        raise SemConsulta(f"{entidade}: a folha de pagamento não tem nenhum ano publicado")
    publicados = []
    for a, m in _meses_para_tras(hoje, JANELA):
        if len(publicados) >= meses:
            break
        if a in anos and q.publicado(entidade, a, m):
            publicados.append((a, m))
    consulta = API + entidade
    if (pagina.get("regras") or {}).get("nomePorCpf"):   # o órgão escolheu mostrar o CPF mascarado em vez do nome
        consulta += " (sem nome: o portal mostra só o CPF mascarado)"
    resumo = {"consulta": consulta, "meses_publicados": len(publicados),
              "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}" if publicados else "", "cargos": ""}
    out, cargos = [], set()
    for ano, mes in publicados:
        vistos = set()
        for termo in TERMOS.get(orgao["orgao"], TERMOS["prefeitura"] + TERMOS["camara"]):
            for s in q.buscar(entidade, ano, mes, termo):
                cargo = re.sub(r"\s+", " ", str(s.get("cargo") or "")).strip()
                m = mandato(cargo)
                chave = (s.get("contrato"), s.get("nome"), cargo)
                if not m or chave in vistos:
                    continue
                vistos.add(chave)
                cargos.add(cargo.upper())
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="quality",
                    mandato=m, nome=re.sub(r"\s+", " ", str(s.get("nome") or "")).strip(), cargo=cargo,
                    competencia=f"{ano}-{mes:02d}", bruto=round(sum(_num(s.get(k)) for k in PROVENTOS), 2),
                    liquido=_num(s.get("salarioLiquido")) if s.get("salarioLiquido") is not None else None,
                    situacao=str(s.get("situacao") or ""), fonte=PAGINA.format(entidade=entidade, ano=ano, mes=mes),
                    coletado_em=hoje.isoformat()))
    resumo["cargos"] = "; ".join(sorted(cargos))
    return out, resumo
