"""Robô do portal da IMAP (portal.io.org.br): prefeituras e Câmaras da Bahia.

O portal é um só aplicativo Angular para todos os órgãos. O órgão vem do caminho (`/ba/camaracaravelas/...`) ou,
nos sites próprios, do domínio; o aplicativo manda isso à API no cabeçalho `gov-path` e a API responde pelo órgão.
Sem captcha nem login na consulta (o "Entrar" do portal é a área do órgão, que não usamos):

1. `GET https://sai2.io.org.br/v3/orgao/info` com `gov-path: ba/<órgão>` devolve o órgão (código `cod_orgao_org`,
   município, tipo 1 prefeitura / 2 Câmara). Quando o link do PNTP é só `portal.io.org.br/folha-pagamento`, sem o
   órgão, tentamos `ba/<cidade>` (prefeitura) e `ba/camara<cidade>` (Câmara) e o domínio do site, e só aceitamos
   o órgão com o mesmo município e o mesmo tipo.
2. `POST .../FolhaPagamento/Listar` com `cod_orgao_org`, o ano (`num_competencia_sa2`), o mês
   (`num_competencia_mes_sa2`) e a página (`pagina`, 10 linhas cada, sem como pedir mais nem filtrar por cargo)
   devolve a folha do mês ordenada por nome, com o total (`count`). Cada linha: nome, competência ("AAAA/MM"),
   o tipo do cargo do TCM-BA (`des_tipo_cargo_tca`: "Cargo Efetivo", "Cargo Comissionado", "Temporário",
   "Agente Político"...) e as parcelas pagas (base, gratificação, vantagens, família, férias, horas extras, 13º)
   e o desconto do INSS. Não há nome do cargo, nem líquido. A tela mostra o CPF mascarado; a API manda também o
   CPF inteiro em `des_cpf_servidor_sa2toSend`. Nenhum dos dois é lido.

O mandato sai do tipo "Agente Político": na Câmara, todos os agentes políticos são vereadores. Na prefeitura, os
secretários também são agentes políticos e o portal não diz quem é o prefeito (em Candeias, set/2026: 25 agentes
políticos, 24 com o mesmo subsídio): nada se adivinha pelo valor. Em vez disso, o robô procura o prefeito e o vice
eleitos em 2024 (lista do TSE) pelo nome: o filtro `des_nome_servidor_sa2` da API é "começa com", sem diferença de
maiúsculas, e com o ano vazio traz todos os meses. Só valem as linhas de "Agente Político" com o nome igual ao do TSE
(sem acento) e de 2025 em diante (antes disso a mesma pessoa pode ter sido secretário); o cargo gravado diz de onde
veio: "PREFEITO (pelo nome, TSE 2024)". Quem a folha escreve diferente do TSE fica de fora, e a prefeitura sem
nenhum dos dois fica "sem-consulta".
O bruto é a soma das parcelas, como o total da tela; o 13º vira uma linha à parte (situação "13º salário").
"""

from __future__ import annotations

import json
import re
import urllib.parse
from datetime import date

from ..comum import Http, Linha, SemConsulta, eleitos_2024, sem_acento, so_letras

EMPRESAS = ("outra:io.org.br",)
API = "https://sai2.io.org.br/v3/"
PORTAL = "https://portal.io.org.br"
TIPO_ORGAO = {"prefeitura": 1, "camara": 2}
ANOS_ATRAS = 3          # exercícios antes do atual que ainda tentamos, se faltarem meses
PARCELAS = ("num_valor_salario_base_sa2", "num_valor_salario_gratificacao_sa2", "num_valor_salario_vantagens_sa2",
            "num_valor_salario_familia_sa2", "num_valor_salario_ferias_sa2", "num_valor_salario_horas_extras_sa2")
DECIMO = "num_valor_salario_13_sa2"


class Api:
    """A API do portal, com o cabeçalho do órgão (`gov-path`) e a pausa e as novas tentativas do `comum.Http`."""

    def __init__(self, http: Http | None = None):
        self.http = http or Http(pausa=0.3, tempo=60)

    def _cab(self, gov: str) -> dict:
        return {"gov-path": gov, "Origin": PORTAL, "Referer": PORTAL + "/"}

    def info(self, gov: str) -> dict | None:
        st, corpo = self.http.chamar(API + "orgao/info", None, self._cab(gov))
        if st != 200:
            return None
        try:
            j = json.loads(corpo or b"null")
        except ValueError:
            return None
        return j if isinstance(j, dict) and j.get("cod_orgao_org") else None

    def folha(self, gov: str, cod: int, ano: int | str, mes: int | str, pagina: int, nome: str = "") -> list[dict]:
        corpo = {"des_nome_servidor_sa2": nome, "des_cpf_servidor_sa2": "", "num_competencia_sa2": str(ano),
                 "num_competencia_mes_sa2": f"{int(mes):02d}" if mes != "" else "", "data_periodo_inicial": "",
                 "data_periodo_final": "", "cod_orgao_org": cod, "pagina": pagina, "id": None}
        st, r = self.http.chamar(API + "FolhaPagamento/Listar", corpo, self._cab(gov))
        if st != 200:
            raise ConnectionError(f"{API}FolhaPagamento/Listar: {st} {r[:120]!r}")
        j = json.loads(r or b"[]")
        if not isinstance(j, list):
            raise ConnectionError(f"{API}FolhaPagamento/Listar: resposta inesperada {str(j)[:120]!r}")
        return j


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", sem_acento(s).lower())


def _grafia(s: str) -> str:
    """O nome da cidade para comparar grafias antigas e novas: o portal escreve "Lagedo do Tabocal" e "Santa
    Teresinha", o IBGE "Lajedo do Tabocal" e "Santa Terezinha" (z = s, j = g, y = i, letras dobradas uma vez só)."""
    t = _slug(s).replace("ph", "f").replace("th", "t").translate(str.maketrans("zjy", "sgi"))
    return re.sub(r"(.)\1+", r"\1", t)


def candidatos(orgao: dict) -> list[str]:
    """Os `gov-path` a tentar: o do link (/ba/<órgão>/...), senão o nome da cidade e os domínios do link e do site."""
    link = urllib.parse.urlsplit((orgao.get("link") or "").strip())
    partes = [p for p in link.path.split("/") if p]
    if len(partes) >= 2 and len(partes[0]) == 2 and partes[0].isalpha():
        return [f"{partes[0]}/{partes[1]}".lower()]
    uf, cid = orgao["uf"].lower(), _slug(orgao["municipio"])
    if orgao["orgao"] == "camara":
        out = [f"{uf}/camara{cid}", f"{uf}/cm{cid}", f"{uf}/camaramunicipal{cid}"]
    else:
        out = [f"{uf}/{cid}", f"{uf}/prefeitura{cid}", f"{uf}/pm{cid}"]
    # sites próprios: o domínio do link (transparencia.cmps.ba.gov.br) e o do site do órgão
    for h in (link.netloc.lower(), urllib.parse.urlsplit((orgao.get("site") or "").strip()).netloc.lower()):
        if h and "io.org.br" not in h and h not in out:
            out.append(h)
    return out


def achar_orgao(api: Api, orgao: dict) -> tuple[str, dict]:
    """(gov-path, info) do órgão no portal, conferido pelo município e pelo tipo (prefeitura ou Câmara)."""
    vistos = []
    for gov in candidatos(orgao):
        info = api.info(gov)
        if not info:
            continue
        vistos.append(f"{gov} → {info.get('des_nome_org')}")
        mesmo_mun = _grafia(info.get("des_nome_mun") or "") == _grafia(orgao["municipio"])
        mesma_uf = (info.get("des_uf_est") or "").upper() == orgao["uf"].upper()
        if mesmo_mun and mesma_uf and info.get("cod_tipo_orgao_tor") == TIPO_ORGAO.get(orgao["orgao"]):
            return gov, info
    raise SemConsulta("órgão não achado no portal io.org.br" + (f" (achei: {'; '.join(vistos)})" if vistos else ""))


def _num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def agente_politico(r: dict) -> bool:
    t = sem_acento(f"{r.get('des_tipo_cargo_tca') or ''} {r.get('des_cargo_emprego_pec') or ''} "
                   f"{r.get('num_tipo_funcao_atual_servidor_sa2') or ''}")
    return "AGENTE POLITICO" in t


def _linha_util(r: dict) -> dict:
    """Só o que guardamos: nome, tipo do cargo, competência e valores. Nada de CPF (nem o mascarado)."""
    comp = str(r.get("num_competencia_sa2") or "")
    m = re.match(r"(\d{4})\D?(\d{2})", comp)
    return {"nome": re.sub(r"\s+", " ", (r.get("des_nome_servidor_sa2") or "")).strip(),
            "cargo": (r.get("des_tipo_cargo_tca") or r.get("des_cargo_emprego_pec") or "").strip(),
            "competencia": f"{m.group(1)}-{m.group(2)}" if m else "",
            "mensal": round(sum(_num(r.get(k)) for k in PARCELAS), 2),
            "decimo": round(_num(r.get(DECIMO)), 2)}


SEM_CARGO_PREFEITURA = ("a folha não tem o nome do cargo, só o tipo do TCM-BA: na prefeitura, prefeito, vice e "
                        "secretários vêm todos como 'Agente Político' e não há como saber quem é o prefeito")


class Portal:
    """A folha de um órgão no portal: os agentes políticos de cada mês."""

    def __init__(self, orgao: dict, api: Api | None = None):
        self.api = api or Api()
        self.gov, self.info = achar_orgao(self.api, orgao)
        self.cod = int(self.info["cod_orgao_org"])

    def ultimo_mes(self, ano: int) -> str | None:
        """O mês mais recente com folha no ano ("AAAA-MM"): a lista vem do mês mais novo para o mais velho."""
        r = self.api.folha(self.gov, self.cod, ano, "", 1)
        meses = sorted({_linha_util(x)["competencia"] for x in r} - {""}, reverse=True)
        return meses[0] if meses else None

    def mes(self, ano: int, mes: int) -> tuple[list[dict], int]:
        """Os agentes políticos de um mês (todas as páginas) e quantas linhas a folha do mês tem."""
        out, pagina, lidas = [], 1, 0
        while True:
            r = self.api.folha(self.gov, self.cod, ano, mes, pagina)
            if not r:
                return out, lidas
            lidas += len(r)
            out += [_linha_util(x) for x in r if agente_politico(x)]
            total = int(r[0].get("count") or 0)
            if lidas >= total or len(r) < 10:
                return out, lidas
            pagina += 1


    def por_nome(self, nome: str) -> list[dict]:
        """Todas as linhas (todos os anos, todas as páginas) cujo nome começa com `nome`."""
        out, pagina = [], 1
        while True:
            r = self.api.folha(self.gov, self.cod, "", "", pagina, nome=nome)
            out += r
            if not r or len(out) >= int(r[0].get("count") or 0) or len(r) < 10:
                return out
            pagina += 1


INICIO_MANDATO = "2025-01"
TSE_MANDATOS = {"PREFEITO": "prefeito", "VICE-PREFEITO": "vice-prefeito"}


def eleitos_pelo_nome(p: Portal, orgao: dict) -> list[dict]:
    """O prefeito e o vice eleitos em 2024 achados pelo nome na folha: linhas úteis com mandato e cargo."""
    out = []
    for cargo_tse, nome in eleitos_2024(orgao["uf"], orgao["municipio"]):
        mand = TSE_MANDATOS.get(cargo_tse)
        if not mand:
            continue
        alvo = so_letras(nome)
        achadas = []
        for busca in dict.fromkeys([nome.strip(), alvo]):   # com acento (como o TSE) e, se nada vier, sem
            achadas = [r for r in p.por_nome(busca) if so_letras(r.get("des_nome_servidor_sa2") or "") == alvo
                       and agente_politico(r)]
            if achadas:
                break
        for r in achadas:
            ln = _linha_util(r)
            if ln["competencia"] >= INICIO_MANDATO:
                out.append(ln | {"mandato": mand, "cargo": f"{cargo_tse} (pelo nome, TSE 2024)"})
    return out


def _meses_para_tras(ultimo: str, n: int):
    a, m = int(ultimo[:4]), int(ultimo[5:7])
    for _ in range(n):
        yield a, m
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)


def _ultimo_publicado(p: Portal, hoje: date) -> str:
    for ano in range(hoje.year, hoje.year - ANOS_ATRAS - 1, -1):
        ultimo = p.ultimo_mes(ano)
        if ultimo:
            return ultimo
    raise SemConsulta("a folha de pagamento do portal está vazia (nenhum mês publicado)")


def coletar(orgao: dict, meses: int, portal: Portal | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    p = portal or Portal(orgao)
    consulta = f"{PORTAL}/{p.gov}/folha-pagamento" if "/" in p.gov else orgao["link"]
    hoje = date.today()
    if orgao["orgao"] != "camara":
        achados = eleitos_pelo_nome(p, orgao)
        publicados = sorted({ln["competencia"] for ln in achados}, reverse=True)[:meses]
        achados = [ln for ln in achados if ln["competencia"] in publicados]
        if not achados:
            _ultimo_publicado(p, hoje)   # folha vazia: diz isso, não a falta do cargo
            raise SemConsulta(SEM_CARGO_PREFEITURA + ", e o prefeito e o vice eleitos não aparecem pelo nome do TSE")
        return _montar(orgao, achados, publicados, consulta, hoje)
    ultimo = _ultimo_publicado(p, hoje)

    achados: list[dict] = []
    publicados: list[str] = []
    # Do último mês para trás: os meses sem folha (buracos) não contam, mas param a busca depois de um ano a mais.
    for a, m in _meses_para_tras(ultimo, meses + 12):
        if len(publicados) >= meses:
            break
        linhas, na_folha = p.mes(a, m)
        if not na_folha:
            continue
        publicados.append(f"{a}-{m:02d}")
        achados += [ln | {"mandato": "vereador"} for ln in linhas]
    return _montar(orgao, achados, publicados, consulta, hoje)


def _montar(orgao: dict, achados: list[dict], publicados: list[str], consulta: str,
            hoje: date) -> tuple[list[Linha], dict]:
    out = []
    for ln in achados:
        base = dict(ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="ioorg", mandato=ln["mandato"],
                    nome=ln["nome"], cargo=ln["cargo"], competencia=ln["competencia"], liquido=None,
                    fonte=consulta, coletado_em=hoje.isoformat())
        if ln["mensal"] or not ln["decimo"]:
            out.append(Linha(**base, bruto=ln["mensal"] or None, situacao="mensal"))
        if ln["decimo"]:
            out.append(Linha(**base, bruto=ln["decimo"], situacao="13º salário"))
    resumo = {"consulta": consulta, "meses_publicados": len(publicados),
              "ultimo_mes": publicados[0] if publicados else "",
              "cargos": "; ".join(sorted({ln.cargo for ln in out}))}
    return out, resumo
