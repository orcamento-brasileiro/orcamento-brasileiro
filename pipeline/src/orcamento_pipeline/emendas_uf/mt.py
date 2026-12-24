"""Mato Grosso: a API do portal da transparência (transparencia-api.cge.mt.gov.br), com a chave pública da própria página.

Duas consultas por ano:
- `consolidacao-emendas`: uma linha por processo de cada emenda, com o deputado, o órgão e o que foi empenhado e pago. Só os
  convênios dizem quem recebe (`proponente`); os repasses fundo a fundo, metade do dinheiro, não dizem;
- `despesa-empenho-contratacao`: os empenhos do estado, com o nome de quem recebe ("FMS DE ARAGUAIANA"). O número do processo
  liga as duas, e só junto com o órgão: o mesmo número existe em órgãos diferentes.

A lista é pedida numa página só. Em várias páginas ela não vem sempre na mesma ordem, e o mesmo processo se repete ou some.
A consulta dos empenhos traz também pessoas físicas: o arquivo guardado só tem prefeituras, fundos e entidades.
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from collections import defaultdict

from .. import emendas_estaduais as ee
from ..cidade_no_texto import cidade_no_texto
from ..politicos import sem_acento

PAGINA = "https://transparencia.cge.mt.gov.br/consolidacao-emendas"
API = "https://transparencia-api.cge.mt.gov.br/api/v1/sigcon/"
META = {"nome": "Mato Grosso", "fonte": "Governo de Mato Grosso, Portal da Transparência: consolidação das emendas parlamentares e empenhos",
        "url": PAGINA, "pago": True, "pix": False}
NOTA = ("Mato Grosso não publica o valor indicado pelo deputado: o indicado aqui é o que o estado empenhou. A cidade vem de quem "
        "recebeu cada empenho. As emendas em que o próprio estado gastou o dinheiro, e as entidades sem cidade no nome, ficam só no "
        "total do estado.")
APELIDOS: dict[str, str] = {"carlos-avallone": "Carlos Avalone"}
# As consultas que juntam os empenhos que interessam: os que falam em emenda e os pagos a prefeituras e fundos municipais.
FILTROS = [("descricao_empenho", "EMENDA"), ("razao_social_credor", "FMS"), ("razao_social_credor", "FUNDO MUNICIPAL"),
           ("razao_social_credor", "PREFEITURA"), ("razao_social_credor", "MUNICIPIO")]
# Como o estado escreve algumas cidades, e o nome oficial.
GRAFIAS = {"VILA BELA DA SS TRINDADE": "VILA BELA DA SANTISSIMA TRINDADE", "POXOREO": "POXOREU", "NOVA BANDEIRANTE": "NOVA BANDEIRANTES",
           "SANTO ANTONIO DE LEVERGER": "SANTO ANTONIO DO LEVERGER"}
CAMPOS = ("parlamentar", "emenda", "proponente", "objeto", "cd_exercicio_processo_fiplan", "numr_processo_fiplan", "origem_fiplan",
          "ds_modalidade_aplicacao_fiplan", "valr_emp_liquido", "total_valr_liq", "total_valr_nob")
AREAS = [("SAUDE", "Saúde"), ("DESPORTIVO", "Esporte e lazer"), ("CULTURA, ESPORTE", "Cultura"), ("AGRICULTURA", "Agricultura"),
         ("ASSISTENCIA E EXTENSAO RURAL", "Agricultura"), ("ASSISTENCIA SOCIAL", "Assistência social"), ("UNIVERSIDADE", "Educação"),
         ("EDUCACAO", "Educação"), ("CIENCIA", "Ciência e tecnologia"), ("AMPARO A PESQUISA", "Ciência e tecnologia"),
         ("DESENVOLVIMENTO ECONOMICO", "Desenvolvimento econômico"), ("MINERACAO", "Desenvolvimento econômico"),
         ("INFRAESTRUTURA", "Infraestrutura"), ("SEGURANCA", "Segurança pública"), ("TRANSITO", "Segurança pública"),
         ("MEIO AMBIENTE", "Meio ambiente")]


def chave_api() -> str:
    """A chave pública que a própria página manda no cabeçalho X-API-Key (fica no JavaScript dela)."""
    def get(u: str) -> str:
        pedido = urllib.request.Request(u, headers={"User-Agent": ee.UA})
        return urllib.request.urlopen(pedido, timeout=60, context=ee.CONTEXTO_TLS).read().decode("utf-8", "replace")
    js = re.search(r'src="(/assets/index-[^"]+\.js)"', get(PAGINA)).group(1)
    return re.search(r'"X-API-Key":[^,}]*?"([\w-]{20,})"', get(urllib.parse.urljoin(PAGINA, js))).group(1)


def consulta(rota: str, chave: str, **filtros) -> list[dict]:
    """Uma consulta inteira, sem deixar no disco o arquivo bruto, que tem nomes de pessoas."""
    bruto = ee.PASTA / "MT" / "_consulta.json"
    try:
        return json.loads(ee.baixar(f"{API}{rota}?{urllib.parse.urlencode(filtros)}", bruto, True, {"X-API-Key": chave}))
    finally:
        bruto.unlink(missing_ok=True)


def limpo(s: str) -> str:
    return re.sub(r"[^A-Z0-9]+", " ", sem_acento(s or "").upper()).strip()


def processo(orgao: str, numero: str) -> str:
    return f"{limpo(orgao)}|{numero}"


def do_processo(r: dict) -> str:
    return processo(r["origem_fiplan"], f"{r['numr_processo_fiplan']}/{r['cd_exercicio_processo_fiplan']}")


def credores(empenhos: list[dict], processos: set[str]) -> dict[str, list]:
    """processo → [[quem recebeu, empenhado, pago, cidade citada no empenho]], só dos processos de emenda e sem pessoas físicas
    (CPF mascarado). Da descrição do empenho fica só a cidade."""
    saida: dict[str, dict] = defaultdict(dict)
    for x in empenhos:
        k = processo(x["unidade_orcamentaria"], x["processo_administrativo_fiplan"])
        if k in processos and len(re.sub(r"\D", "", x["cpf_cnpj"] or "")) == 14:
            saida[k][x["numero_empenho"]] = [" ".join(x["credor"].split()), float(x["saldo_empenhado"] or 0), float(x["saldo_pago"] or 0),
                                              cidade_no_texto(x["descricao_empenho"] or "", "MT")]
    return {k: list(v.values()) for k, v in saida.items()}


def dados(ano: int, forcar: bool, chave) -> tuple[list[dict], dict[str, list]]:
    emendas, empenhos = ee.PASTA / "MT" / f"emendas-{ano}.json", ee.PASTA / "MT" / f"credores-{ano}.json"
    if forcar or not emendas.exists() or not empenhos.exists():
        linhas = [{k: r.get(k) for k in CAMPOS} for r in consulta("consolidacao-emendas", chave(), ano=ano, limit=50000)]
        achados = [x for campo, valor in FILTROS
                   for x in consulta("despesa-empenho-contratacao", chave(), ano_empenho=ano, limit=50000, **{campo: valor})]
        ee.guardar_json(linhas, emendas)
        ee.guardar_json(credores(achados, {do_processo(r) for r in linhas}), empenhos)
    return json.loads(emendas.read_text(encoding="utf-8")), json.loads(empenhos.read_text(encoding="utf-8"))


def autor(nome: str) -> str:
    """ "Dep. Fabio Tardin - Fabinho" → "Fabio Tardin": o mesmo deputado vem com e sem o "Dep."."""
    return re.sub(r"\s+-\s+\w+$", "", re.sub(r"^\s*Dep(?:utad[oa])?\.?\s+", "", nome or "")).strip()


def grupo(modalidade: str) -> int:
    m = limpo(modalidade)
    return 0 if "MUNICIPIOS" in m else 1 if "PRIVADAS" in m else 2


def area_mt(orgao: str) -> str:
    o = sem_acento(orgao or "").upper()
    return next((a for pista, a in AREAS if pista in o), "Administração")


def cidade_do_nome(nome: str) -> int | None:
    """A cidade no nome de quem recebeu: "FMS DE COLNIZA", "PREFEITURA DE AGUA BOA"."""
    n = limpo(nome)
    for errado, certo in GRAFIAS.items():
        n = re.sub(rf"\b{errado}\b", certo, n)
    return cidade_no_texto(n, "MT")


def cidade(r: dict, recebedores: list[list]) -> int | None:
    pago, empenhado = float(r["total_valr_nob"] or 0), float(r["valr_emp_liquido"] or 0)
    # Processo com mais de um recebedor: vale o do empenho com o mesmo valor desta linha.
    if len({x[0] for x in recebedores}) > 1:
        recebedores = [x for x in recebedores if (pago and x[2] == pago) or x[1] == empenhado]
    achadas = {cidade_do_nome(x[0]) for x in recebedores}
    if len(achadas) == 1 and None not in achadas:
        return next(iter(achadas))
    if len(achadas - {None}) > 1:
        return None
    citadas = {x[3] for x in recebedores} - {None}
    return (cidade_do_nome(r["proponente"]) or cidade_no_texto(r["objeto"] or "", "MT")
            or (next(iter(citadas)) if len(citadas) == 1 else None))


def indicado(r: dict, recebedores: list[list], sozinha: bool) -> float:
    """O empenhado. Quando só uma parte foi liquidada, a consolidação conta o mesmo empenho mais de uma vez (e, no gasto do
    próprio estado, soma o contrato inteiro do órgão, com até R$ 29 bilhões numa linha). Nesses casos vale o valor do
    empenho do recebedor, se o processo é de uma linha só, ou então o que foi pago."""
    empenhado, liquidado, pago = (float(r[k] or 0) for k in ("valr_emp_liquido", "total_valr_liq", "total_valr_nob"))
    if liquidado == 0 or abs(empenhado - liquidado) < 1:
        return empenhado
    do_recebedor = sum(x[1] for x in recebedores)
    if sozinha and grupo(r["ds_modalidade_aplicacao_fiplan"]) != 2 and pago <= do_recebedor <= empenhado:
        return do_recebedor
    return pago


def quem_recebeu(r: dict, recebedores: list[list]) -> str:
    """O nome do empenho, quando o processo é de um recebedor só; senão, o do convênio."""
    nomes = {x[0] for x in recebedores}
    return ee.recebedor(nomes.pop() if len(nomes) == 1 else r["proponente"])


def ler(forcar: bool, ibge_de) -> list[ee.Linha]:
    hoje = ee.dt.date.today().year
    guardada: list[str] = []

    def chave() -> str:
        if not guardada:
            guardada.append(chave_api())
        return guardada[0]

    saida = []
    for ano in range(ee.PRIMEIRO_ANO, hoje + 1):
        emendas, recebeu = dados(ano, forcar or ano >= hoje - 1, chave)
        vezes: dict[str, int] = defaultdict(int)
        for r in emendas:
            vezes[do_processo(r)] += 1
        for r in emendas:
            k = do_processo(r)
            quem = recebeu.get(k, [])
            valor, pago = indicado(r, quem, vezes[k] == 1), float(r["total_valr_nob"] or 0)
            if not valor and not pago:
                continue
            nome = autor(r["parlamentar"])
            coletiva = bool(re.match(r"LIDERANCAS|COMISSAO|BANCADA|BLOCO|MESA", limpo(nome)))
            saida.append(ee.Linha("MT", ano, nome, coletiva, cidade(r, quem), grupo(r["ds_modalidade_aplicacao_fiplan"]),
                                  area_mt(r["origem_fiplan"]), False, valor, pago, r["emenda"] or "", quem_recebeu(r, quem),
                                  ee.finalidade(r["objeto"])))
    return saida
