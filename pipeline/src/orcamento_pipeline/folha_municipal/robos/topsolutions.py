"""Robô da Top Solutions (`<órgão>.transparencia.topsolutionsrn.com.br`): prefeituras e Câmaras do Rio Grande do Norte.

Como a página faz, sem captcha nem login:
1. A página (Vue) chama a API no mesmo endereço com "api" na frente do segundo pedaço:
   `cmangicosrn.transparencia.topsolutionsrn.com.br` → `cmangicosrn.apitransparencia.topsolutionsrn.com.br`.
2. `GET existedados/existedadosasync?consulta=servidor` diz se o órgão tem folha publicada (a linha de exemplo que
   vem junto não é a mais antiga: não serve de limite). Órgão desconhecido responde 400 com `TENANT_NOT_FOUND`.
3. `GET Servidor/ServidorPorMesAnoAsync?numMes=M&numAno=AAAA` traz a folha inteira do mês, numa resposta só, sem
   paginação e sem filtro de cargo. Mês sem folha responde 400 com a mensagem `SVD001`.
   Cada linha tem nome, cargo, funcao (o mandato costuma vir aqui: "VEREADOR", "PREFEITO", "VICE PREFEITO"), vinculo
   ("Eletivo"), vlrRemuneracaoBruta, vlrDescontosObrigatorios, vlrDescontoOutros e idTipoFolha (0 = mensal,
   1 = 13º). Traz também o CPF mascarado, que este robô descarta e nunca guarda.
4. Não há lista de meses: o robô volta mês a mês a partir do mês atual, até juntar `meses` folhas mensais ou achar
   três meses seguidos sem folha.

O líquido é calculado como a página faz: bruto − descontos obrigatórios − outros descontos. Só a folha mensal
(idTipoFolha 0) entra; o 13º fica de fora. Um mês que só tem o 13º publicado (Arês, dez/2025) não conta como mês
coletado nem como buraco.
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import date
from urllib.parse import urlparse

from ..comum import UA, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("top-solutions-rn",)   # valores da coluna `empresa` do orgaos.csv que este robô atende
PAGINA = "https://{host}/servidores?data={mes:02d}/{ano}"
MAX_ATRAS = 18      # meses que o robô volta procurando a última folha publicada
MAX_BURACO = 3      # meses seguidos sem folha que encerram a busca para trás
FOLHA_MENSAL = 0
# A mesma identificação do comum.UA, sem acento: o urllib manda o cabeçalho em latin-1 e esta API (.NET) responde
# 400 vazio a qualquer byte fora do ASCII no User-Agent.
UA_ASCII = unicodedata.normalize("NFKD", UA).encode("ascii", "ignore").decode()


class TopSolutions:
    def __init__(self, host: str, http: Http | None = None, http_rapido: Http | None = None):
        self.host = host
        self.api_url = "https://" + api_host(host) + "/"
        # A primeira visita usa tempo curto: um portal fora do ar não prende a coleta por minutos.
        self.rapido = http_rapido or Http(tempo=20, tentativas=2)
        self.http = http or Http(tempo=90)   # a folha de uma prefeitura grande tem ~1 MB

    def _get(self, http: Http, caminho: str) -> tuple[int, dict]:
        st, corpo = http.chamar(self.api_url + caminho, cabecalhos={"User-Agent": UA_ASCII})
        try:
            dados = json.loads(corpo or b"null") or {}
        except ValueError:
            dados = {}
        if st == 400 and dados.get("type") == "TENANT_NOT_FOUND":
            raise SemConsulta(f"{self.host}: órgão não existe na API da Top Solutions")
        if st in (401, 403):
            raise ConnectionError(f"{self.host}: o portal recusou o acesso ({st})")
        return st, dados

    def existe(self) -> None:
        """Confere, com tempo curto, que o portal responde e tem a consulta de servidores."""
        st, d = self._get(self.rapido, "existedados/existedadosasync?consulta=servidor")
        if st == 400 and (d.get("metadata") or {}).get("message"):   # SVD001: nenhuma folha na consulta
            raise SemConsulta(f"{self.host}: a consulta de servidores está vazia (a folha pode estar só em arquivos)")
        if st != 200:
            raise ConnectionError(f"{self.host}: existedados respondeu {st} {json.dumps(d)[:150]}")
        if not d.get("ok") or not d.get("data"):
            raise SemConsulta(f"{self.host}: o portal não tem folha de servidores publicada")

    def mes(self, ano: int, mes: int) -> list[dict] | None:
        """A folha do mês; None se o mês não tiver folha publicada."""
        st, d = self._get(self.http, f"Servidor/ServidorPorMesAnoAsync?numMes={mes}&numAno={ano}")
        if st == 400 and (d.get("metadata") or {}).get("message"):   # SVD001: mês sem folha
            return None
        if st != 200:
            raise ConnectionError(f"{self.host} {mes:02d}/{ano}: {st} {json.dumps(d)[:150]}")
        linhas = d.get("data")
        return linhas if isinstance(linhas, list) and linhas else None


def api_host(host: str) -> str:
    partes = host.split(".")
    if len(partes) < 3:
        raise SemConsulta(f"endereço inesperado: {host}")
    partes[1] = "api" + partes[1]
    return ".".join(partes)


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _antes(ano: int, mes: int) -> tuple[int, int]:
    return (ano - 1, 12) if mes == 1 else (ano, mes - 1)


# Vínculo de quem tem mandato: "Eletivo", "ELEITO", "Mandato Eletivo", "Agente Político" (não "Seletivo").
_VINCULO_ELETIVO = re.compile(r"\bELET|\bELEITO|AGENTE\s+POLITIC")


def eleito(r: dict, camara: bool = False) -> tuple[str, str] | None:
    """(mandato, cargo como no portal) se a linha for de prefeito, vice ou vereador.

    Na Câmara, os vereadores da Mesa às vezes vêm só com o posto ("PRESIDENTE", "VICE PRESIDENTE", "PRIMEIRO
    SECRETARIO(A)"), vínculo "Eletivo" e lotação "VEREADORES": esses também são vereadores. Assessores de gabinete
    de vereador são comissionados e não entram.
    """
    for campo in ("funcao", "cargo", "cargoFuncao"):
        cargo = str(r.get(campo) or "").strip()
        m = mandato(cargo) if cargo else None
        if m:
            return m, cargo
    if camara and _VINCULO_ELETIVO.search(sem_acento(r.get("vinculo") or "")) \
            and "VEREAD" in sem_acento(r.get("orgao") or ""):
        cargo = str(r.get("funcao") or r.get("cargo") or r.get("cargoFuncao") or "").strip()
        return "vereador", cargo or "VEREADOR"
    return None


def coletar(orgao: dict, meses: int, ts: TopSolutions | None = None,
            hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    host = urlparse(orgao["link"]).hostname or ""
    if not host.endswith(".transparencia.topsolutionsrn.com.br"):
        raise SemConsulta(f"link fora do padrão da Top Solutions: {orgao['link']}")
    ts = ts or TopSolutions(host)   # um cliente por órgão: cada um com a sua pausa
    camara = orgao.get("orgao") == "camara"
    hoje = hoje or date.today()
    ts.existe()

    ano, mes = hoje.year, hoje.month
    achados: list[tuple[int, int, list[dict]]] = []
    buraco, so_13 = 0, 0
    for i in range(MAX_ATRAS + meses * 2):
        folha = ts.mes(ano, mes)
        mensal = [r for r in folha or [] if r.get("idTipoFolha") == FOLHA_MENSAL]
        if folha and not mensal:   # só o 13º publicado neste mês
            so_13 += sum(1 for r in folha if eleito(r, camara))
        elif mensal:
            so_13 += sum(1 for r in folha if eleito(r, camara) and r.get("idTipoFolha") != FOLHA_MENSAL)
            achados.append((ano, mes, mensal))
            buraco = 0
            if len(achados) >= meses:
                break
        elif achados:
            buraco += 1
            if buraco >= MAX_BURACO:
                break
        elif i >= MAX_ATRAS:
            break
        ano, mes = _antes(ano, mes)
    if not achados:
        raise SemConsulta(f"{host}: nenhuma folha publicada nos últimos {MAX_ATRAS} meses")

    hoje_iso = date.today().isoformat()
    out, cargos = [], set()
    for ano, mes, folha in achados:
        for r in folha:
            e = eleito(r, camara)
            if not e:
                continue
            m, cargo = e
            cargos.add(cargo)
            bruto = _num(r.get("vlrRemuneracaoBruta"))
            desc = (_num(r.get("vlrDescontosObrigatorios")) or 0) + (_num(r.get("vlrDescontoOutros")) or 0)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=orgao.get("empresa") or EMPRESAS[0],
                mandato=m, nome=str(r.get("nome") or "").strip(), cargo=cargo, competencia=f"{ano}-{mes:02d}",
                bruto=bruto, liquido=round(bruto - desc, 2) if bruto is not None else None,
                situacao=str(r.get("vinculo") or "").strip(), fonte=PAGINA.format(host=host, mes=mes, ano=ano),
                coletado_em=hoje_iso))
    ano, mes, _ = achados[0]
    resumo = {"consulta": "Servidor/ServidorPorMesAnoAsync", "ultimo_mes": f"{ano}-{mes:02d}",
              "meses_publicados": len(achados), "cargos": "; ".join(sorted(cargos)), "linhas_13": so_13}
    return out, resumo
