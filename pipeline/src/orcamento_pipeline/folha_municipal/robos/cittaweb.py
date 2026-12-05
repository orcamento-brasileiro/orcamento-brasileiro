"""Robô da CittaWeb (Città, <cidade>.cittaweb.com.br/citta): portais de prefeituras e Câmaras do RS.

A página "Folha de Pagamento por Cargo" chama uma API pública em JSON, sem login nem captcha:
1. `/transparencia/api/public/pessoal/unidades`: as unidades gestoras do portal. Um mesmo endereço pode servir a
   prefeitura e a Câmara (e o fundo de previdência); o robô escolhe a do órgão pelo nome.
2. `/pessoal/folha/funcoes?unidadeGestora=&exercicio=&mes=`: os cargos com gente na folha daquele mês. Lista vazia
   quer dizer mês ainda não publicado.
3. `/pessoal/folha/funcao/servidores?...&codigo=<cargo>`: as pessoas do cargo (código, nome, regime). Só os cargos de
   mandato são pedidos. A lista traz um campo `cnpj` com o CPF mascarado: não é guardado.
4. `/pessoal/folha/detalhamento?codigo=<pessoa>&exercicio=&mes=`: a remuneração bruta e líquida dessa pessoa nos
   12 meses até o mês pedido, uma linha por tipo de folha ("PAGAMENTO MENSAL", "GRATIFICAÇÃO NATALINA", ...).

O valor guardado é o da folha mensal ("PAGAMENTO MENSAL"); o 13º e outras folhas ficam de fora. Se num mês a pessoa
só tiver outra folha, essa entra e o tipo vai para `situacao`.
"""

from __future__ import annotations

import json
import re
from datetime import date
from urllib.parse import urlencode, urlparse

from ..comum import Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:cittaweb.com.br",)   # valores da coluna `empresa` do orgaos.csv que este robô atende
FONTE = "https://{host}/citta/#/transparencia/pessoal/folhaFuncao"
MENSAL = "PAGAMENTO MENSAL"
CAMARA = re.compile(r"CAMARA|LEGISLATIV|VEREADORES")
FORA = re.compile(r"FUNDO|PREVID|FAPS|FUNPREV|INSTITUTO|CONSORCIO|AUTARQ")
MESES_PROCURA = 24   # quantos meses para trás olhar, a partir do mês corrente, até achar os `meses` publicados


class Citta:
    def __init__(self, host: str, http: Http | None = None):
        self.host = host
        self.http = http or Http(pausa=0.6)

    def api(self, caminho: str, **params):
        url = f"https://{self.host}/transparencia/api/public/{caminho}"
        if params:
            url += "?" + urlencode(params)
        st, dados = self.http.chamar(url)
        if st >= 400:
            raise ConnectionError(f"CittaWeb {caminho}: {st} {dados[:150]!r}")
        try:
            return json.loads(dados or b"null")
        except json.JSONDecodeError as e:
            raise ConnectionError(f"CittaWeb {caminho}: resposta não é JSON ({dados[:80]!r})") from e

    def unidades(self) -> list[dict]:
        return self.api("pessoal/unidades") or []

    def funcoes(self, unidade: int, ano: int, mes: int) -> list[dict]:
        return self.api("pessoal/folha/funcoes", unidadeGestora=unidade, exercicio=ano, mes=mes) or []

    def servidores(self, unidade: int, ano: int, mes: int, funcao: int) -> list[dict]:
        return self.api("pessoal/folha/funcao/servidores", unidadeGestora=unidade, exercicio=ano, mes=mes,
                        codigo=funcao) or []

    def detalhamento(self, servidor: int, ano: int, mes: int) -> list[dict]:
        return self.api("pessoal/folha/detalhamento", codigo=servidor, exercicio=ano, mes=mes) or []


def ler_link(link: str) -> str:
    host = urlparse(link or "").hostname or ""
    if not host.endswith("cittaweb.com.br"):
        raise SemConsulta(f"link fora da CittaWeb: {link}")
    return host


def escolher_unidade(unidades: list[dict], orgao: str) -> dict:
    """A unidade gestora do órgão: a Câmara pelo nome; a prefeitura é a que não é Câmara nem fundo."""
    camara = [u for u in unidades if CAMARA.search(sem_acento(u.get("descricao") or ""))]
    resto = [u for u in unidades if u not in camara and not FORA.search(sem_acento(u.get("descricao") or ""))]
    achadas = camara if orgao == "camara" else resto
    if len(achadas) == 1:
        return achadas[0]
    if len(unidades) == 1:   # um portal só do órgão, com nome que não diz
        return unidades[0]
    nomes = "; ".join(u.get("descricao") or "" for u in unidades)
    raise SemConsulta(f"não achei a unidade gestora da {orgao} entre: {nomes}")


def _meses_para_tras(hoje: date, n: int):
    ano, mes = hoje.year, hoje.month
    for _ in range(n):
        yield ano, mes
        ano, mes = (ano, mes - 1) if mes > 1 else (ano - 1, 12)


def _mensal(d: dict) -> bool:
    return MENSAL in (d.get("tipo") or "").upper()


def _valores(det: list[dict], periodo: str) -> tuple[float | None, float | None, str] | None:
    """(bruto, líquido, tipo) do mês no detalhamento: a folha mensal; sem ela, a soma das outras."""
    linhas = [d for d in det if d.get("periodo") == periodo]
    if not linhas:
        return None
    mensal = [d for d in linhas if _mensal(d)]
    usar = mensal or linhas
    tipo = "" if mensal else "; ".join(sorted({(d.get("tipo") or "").strip() for d in linhas}))

    def soma(campo):
        v = [d.get(campo) for d in usar if isinstance(d.get(campo), (int, float))]
        return round(sum(v), 2) if v else None

    return soma("remuneracao"), soma("liquido"), tipo


def coletar(orgao: dict, meses: int, c: Citta | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado.

    A lista de cargos de um mês aparece antes do pagamento (em 5/12 já havia a de dezembro), então um mês só conta
    quando o detalhamento de algum eleito tem a folha mensal dele.
    """
    host = ler_link(orgao["link"])
    c = c or Citta(host)
    hoje = hoje or date.today()
    unidade = escolher_unidade(c.unidades(), orgao["orgao"])
    uid = unidade["chave"]
    agora = hoje.isoformat()
    fonte = FONTE.format(host=host)
    detalhes: dict[int, list[dict]] = {}   # código da pessoa -> linhas do detalhamento já lidas
    publicados: list[str] = []   # meses pagos, com eleitos
    sem_eleitos: list[str] = []  # meses com folha, mas sem cargo de mandato
    cargos: set[str] = set()
    listados = 0
    out = []
    for ano, mes in _meses_para_tras(hoje, MESES_PROCURA):
        if len(publicados) >= meses:
            break
        fs = c.funcoes(uid, ano, mes)
        if not fs:
            continue
        listados += 1
        periodo = f"{ano}-{mes:02d}"
        do_mes, pago = [], False
        for f in fs:
            cargo = (f.get("descricao") or "").strip()
            if not mandato(cargo):
                continue
            for s in c.servidores(uid, ano, mes, f["codigo"]):
                cod = s["codigo"]
                det = detalhes.setdefault(cod, [])
                vistos = {d.get("periodo") for d in det}
                if periodo not in vistos:   # um pedido traz até 12 meses; só junta os meses que faltavam
                    det += [d for d in c.detalhamento(cod, ano, mes) if d.get("periodo") not in vistos]
                pago = pago or any(d.get("periodo") == periodo and _mensal(d) for d in det)
                v = _valores(det, periodo)
                bruto, liquido, tipo = v if v else (None, None, "sem detalhamento")
                situacao = "; ".join(x for x in ((s.get("regime") or "").strip(), tipo) if x)
                do_mes.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="cittaweb",
                    mandato=mandato(cargo), nome=(s.get("servidor") or "").strip(), cargo=cargo,
                    competencia=periodo, bruto=bruto, liquido=liquido, situacao=situacao, fonte=fonte,
                    coletado_em=agora))
        if not do_mes:
            sem_eleitos.append(periodo)
            continue
        if not pago:
            continue   # cargos listados, mas a folha mensal do mês ainda não saiu
        publicados.append(periodo)
        cargos |= {x.cargo for x in do_mes}
        out += do_mes
    # um mês sem eleitos só conta se o órgão não tiver eleito em mês nenhum (senão é mês ainda não pago)
    publicados = publicados or sem_eleitos[:meses]
    if not listados:
        raise SemConsulta(f"unidade {uid}: nenhuma folha publicada nos últimos {MESES_PROCURA} meses")
    resumo = {"consulta": f"unidade {uid}: {unidade.get('descricao') or ''}; folha mensal",
              "meses_publicados": len(publicados), "ultimo_mes": publicados[0] if publicados else "",
              "cargos": "; ".join(sorted(cargos))}
    return out, resumo
