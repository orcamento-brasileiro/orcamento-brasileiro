"""Robô da Fênix (fenix.com.br/transparencia): portal de prefeituras e Câmaras do AP, MA, GO e PA.

Como a página "Folha de Pagamento" (`/transparencia/FP?cliente=<código>`) faz, sem login nem captcha:
1. `GET https://www.fenix.com.br/api/orgaos-folha?idCliente=<código>` dá o id do município na Fênix e os nomes
   dos órgãos (prefeitura, Câmara, fundos). O id é da cidade: prefeitura e Câmara da mesma cidade têm o mesmo.
2. `GET /api/folha-last-publicacao?municipio=<id>&orgao=<nome ou -1>&consolida=<0|1>` dá o último mês ("AAAA/MM").
   consolida=1 junta a Câmara à prefeitura; consolida=0 deixa a Câmara de fora (a página usa 1 quando o cliente é
   Câmara). orgao=<nome> traz só aquele órgão.
3. `GET /api/folha-pagamento?municipio=<id>&orgao=&ano=&mes=&matricula=-1&nome=-1&vinculo=-1&consolida=`
   traz a folha do mês, uma linha por servidor e processo ("Folha Mensal", "13º", "Férias"...).

Não há filtro por cargo, então a folha do mês vem inteira e só os cargos de mandato ficam. Algumas Câmaras publicam
aos saltos (meses sem folha no meio), por isso o robô olha alguns meses a mais para achar os `meses` publicados. A resposta traz também
CPF completo, nascimento, PIS e conta bancária: o robô lê só nome, cargo, vínculo, processo e valores, e descarta o
resto logo depois de ler. A página também chama `/api/cliente`, que devolve login e senha do órgão; o robô não chama.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from datetime import date

from ..comum import ORGAOS, Http, Linha, SemConsulta, ler_csv, mandato, sem_acento

API = "https://www.fenix.com.br/api"
PORTAL = "https://www.fenix.com.br/transparencia/FP?cliente={cliente}"
EMPRESAS = ("outra:fenix.com.br",)   # valores da coluna `empresa` do orgaos.csv que este robô atende

CAMPOS = ("no_cliente", "no_servidor", "no_cargo", "no_vinculo", "tp_proc", "tot_vencimento", "vl_liquido")
# A folha do mês é "Folha Mensal - Desconto INSS". A "Folha Mensal Complementar" fica de fora quando há a mensal:
# na Câmara de Imperatriz ela vem em julho com metade do subsídio (jeito de adiantamento do 13º).
MENSAL = re.compile(r"MENSAL|NORMAL")
COMPLEMENTAR = re.compile(r"COMPLEMENT")
FOLGA = 6   # meses a mais para olhar quando há meses sem folha no meio (Câmaras que publicam aos saltos)
FORA = re.compile(r"13|FERIAS|RESCIS|AUXILIO|VALE|ADIANT|ABONO|PLR|RETROATIV|DIFEREN")


class Fenix:
    def __init__(self, http: Http | None = None):
        self.http = http or Http(pausa=1.0, tempo=180)

    def api(self, caminho: str, **params):
        url = f"{API}/{caminho}?{urllib.parse.urlencode(params)}"
        st, dados = self.http.chamar(url)
        if st >= 400:
            raise ConnectionError(f"Fênix {caminho}: {st} {dados[:150]!r}")
        return json.loads(dados.decode("utf-8") or "null")

    def orgaos(self, cliente: int) -> list[dict]:
        return self.api("orgaos-folha", idCliente=cliente) or []

    def ultimo_mes(self, municipio: str, consolida: int, orgao: str = "-1") -> tuple[int, int] | None:
        r = self.api("folha-last-publicacao", municipio=municipio, orgao=orgao, consolida=consolida) or []
        m = re.fullmatch(r"(\d{4})/(\d{1,2})", str((r[0] if r else {}).get("ano_mes") or "").strip())
        return (int(m.group(1)), int(m.group(2))) if m else None

    def folha(self, municipio: str, consolida: int, ano: int, mes: int, orgao: str = "-1") -> list[dict]:
        """A folha do mês, só com os campos que o robô usa (CPF, conta e nascimento ficam de fora)."""
        r = self.api("folha-pagamento", municipio=municipio, orgao=orgao, ano=ano, mes=f"{mes:02d}", matricula=-1,
                     nome=-1, vinculo=-1, consolida=consolida) or []
        return [{k: x.get(k) for k in CAMPOS} for x in r]


def _num(v) -> float | None:
    s = str(v if v is not None else "").replace("R$", "").strip()
    if not s:
        return None
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def _antes(ano: int, mes: int, n: int) -> list[tuple[int, int]]:
    out = []
    for _ in range(n):
        out.append((ano, mes))
        ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
    return out


def ler_link(link: str) -> int:
    m = re.search(r"[?&]cliente=0*(\d+)", link or "")
    if not m:
        raise SemConsulta(f"link sem código de cliente da Fênix: {link}")
    return int(m.group(1))


def e_camara(nome: str) -> bool:
    return bool(re.search(r"\bCAMARA\b|LEGISLATIV", sem_acento(nome)))


def juntar(linhas: list[dict]) -> list[dict]:
    """Uma linha por pessoa no mês: a folha mensal; sem ela, a soma dos processos que não são 13º, férias etc.

    O valor é o "Rendimentos" da tela (tot_vencimento): bruto do processo, sem os descontos."""
    por_pessoa: dict[tuple[str, str], list[dict]] = {}
    for r in linhas:
        chave = (str(r.get("no_servidor") or "").strip(), str(r.get("no_cargo") or "").strip())
        por_pessoa.setdefault(chave, []).append(r)
    out = []
    for (nome, cargo), rs in por_pessoa.items():
        proc = [sem_acento(r.get("tp_proc") or "") for r in rs]
        escolhidas = [r for r, p in zip(rs, proc) if MENSAL.search(p) and not COMPLEMENTAR.search(p)] or \
                     [r for r, p in zip(rs, proc) if not FORA.search(p)]
        if not escolhidas:
            continue
        brutos = [_num(r.get("tot_vencimento")) for r in escolhidas]
        liquidos = [_num(r.get("vl_liquido")) for r in escolhidas]
        out.append({"nome": nome, "cargo": cargo, "vinculo": str(escolhidas[0].get("no_vinculo") or "").strip(),
                    "bruto": sum(b for b in brutos if b is not None) if any(b is not None for b in brutos) else None,
                    "liquido": sum(x for x in liquidos if x is not None) if any(x is not None for x in liquidos)
                    else None})
    return out


def cliente_do_municipio(orgao: dict) -> int:
    """O código de cliente do link; sem ele, o de outro órgão Fênix da mesma cidade (a base da Fênix é por cidade)."""
    try:
        return ler_link(orgao["link"])
    except SemConsulta:
        for o in ler_csv(ORGAOS):
            if o.get("ibge") == str(orgao.get("ibge")) and o.get("empresa") in EMPRESAS \
                    and o.get("orgao") != orgao.get("orgao"):
                try:
                    return ler_link(o.get("link") or "")
                except SemConsulta:
                    continue
        raise


def coletar(orgao: dict, meses: int, f: Fenix | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado.

    A Fênix guarda a folha por cidade: o mesmo id de município serve à prefeitura (e fundos) e à Câmara.
    Câmara: pede-se pelo nome do órgão (orgao=<nome>, consolida=1). Prefeitura: orgao=-1 e consolida=0, que deixa
    a Câmara de fora; as linhas de Câmara que vierem mesmo assim são descartadas.
    """
    f = f or Fenix()
    cliente = cliente_do_municipio(orgao)
    orgs = f.orgaos(cliente)
    if not orgs:
        raise SemConsulta(f"cliente {cliente}: sem órgãos com folha na Fênix")
    municipio = str(orgs[0]["Orgao_municip_id"])
    camara = orgao["orgao"] == "camara"
    if camara:
        pedidos = [(o["Orgao_municip_nome"], 1) for o in orgs if e_camara(o.get("Orgao_municip_nome") or "")]
        if not pedidos:
            raise SemConsulta(f"cliente {cliente}: a folha da Fênix não tem a Câmara")
    else:
        pedidos = [("-1", 0)]
    ultimos = [u for u in (f.ultimo_mes(municipio, c, nome) for nome, c in pedidos) if u]
    if not ultimos:
        raise SemConsulta(f"cliente {cliente}: nenhum mês de folha publicado")
    hoje = date.today().isoformat()
    fonte = PORTAL.format(cliente=cliente)
    out, publicados, cargos = [], [], set()
    for ano, mes in _antes(*max(ultimos), meses + FOLGA):
        if len(publicados) >= meses:
            break
        do_mes = []
        for nome, c in pedidos:
            do_mes += [r for r in f.folha(municipio, c, ano, mes, nome)
                       if e_camara(str(r.get("no_cliente") or "")) == camara]
        if not do_mes:
            continue
        publicados.append((ano, mes))
        eleitos = [r for r in do_mes if mandato(str(r.get("no_cargo") or ""))]
        for p in juntar(eleitos):
            cargos.add(p["cargo"])
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=orgao.get("empresa") or EMPRESAS[0],
                mandato=mandato(p["cargo"]), nome=p["nome"], cargo=p["cargo"], competencia=f"{ano}-{mes:02d}",
                bruto=p["bruto"], liquido=p["liquido"], situacao=p["vinculo"], fonte=fonte, coletado_em=hoje))
    resumo = {"consulta": f"cliente {cliente}", "meses_publicados": len(publicados),
              "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}" if publicados else "",
              "cargos": "; ".join(sorted(cargos))}
    return out, resumo
