"""Robô dos sites próprios do lote G1 (Nordeste) que publicam a folha mensal num endereço previsível, cada um do seu jeito.

São portais feitos por cada órgão (ou por um fornecedor que só aparece nele), sem captcha nem login. O robô escolhe o
leitor pelo endereço do link do órgão; cada leitor pede um mês e devolve as linhas {nome, cargo, bruto, liquido,
situacao}, e `_mensal.percorrer` anda do mês atual para trás guardando os eleitos do órgão.

- `palmeiradosindios.al.leg.br` (Câmara de Palmeira dos Índios): um CSV por mês,
  `/home/transparencia/recursos-humanos/folha-de-pagamento-AAAA/folha-de-pagamento-AAAA-MM.csv` (Latin-1, quatro
  linhas de título, depois Matricula, Servidor, Cargo, Bruto, Descontos, Liquido). Mês sem arquivo redireciona.
- `site.camarainhambupe.ba.gov.br` (Câmara de Inhambupe): `folha_pagamento.php?mes=M&ano=AAAA&export=json` →
  `{dados: [{nome_completo, cargo_funcao, total_bruto, total_liquido, ...}]}`.
- `cmsucupiradoriachao.ma.gov.br` (Câmara de Sucupira do Riachão): um CSV por mês,
  `/transparencia/folha-de-pagamentos/arquivos/<mês em 3 letras>-AAAA.csv` (";", Latin-1): NOME, VINCULO, CARGO,
  TIPO_FOLHA, SALARIO_BRUTO, SALARIO_LIQUIDO. O presidente vem só como "PRESIDENTE" (vínculo ELETIVO): o cargo de
  quem é ELETIVO sem cargo de mandato sai da lista de eleitos do TSE, pelo nome idêntico.

- `cmboavistadogurupi.ma.gov.br` (Câmara de Boa Vista do Gurupi): POST `/portal/portal-remuneracao-servidores`
  (pesquisaMes, pesquisaAno) → tabela HTML (Período, Matrícula, Servidor, CPF, Cargo, ..., Vl. Bruto, Desconto, Vl. Líquido).
- `governadorluizrocha.ma.gov.br` (Prefeitura de Governador Luiz Rocha): GET
  `/transparencia/folha?competencia=MM/AAAA&tipo_folha_id=1` → tabela HTML do mês inteiro; o nome vem em `<strong>`
  (o CPF mascarado, na mesma célula, é descartado); só há valor bruto.
- `palmeiradopiaui.pi.gov.br` (Prefeitura de Palmeira do Piauí): `/remuneracao-nominal?mes=M&ano=AAAA&export=xls`, que
  é uma tabela HTML (Nome, Cargo, Setor, Matrícula, Proventos, Descontos, Líquido).
- `cmmoncao.ma.gov.br` (Câmara de Monção): `/folhapagamento/getFolhas?competencia=AAAA-MM|1` → `{data: [{nome, cargo,
  valor_bruto, valor_liquido, ...}]}`.
- `dormentes.pe.leg.br` (Câmara de Dormentes): `/api/remuneracao-individualizada` com filtros de mês e ano, paginada
  (`last_page`); cada linha traz salario, salario_liquido, competencia (tipo de folha: só "Folha Mensal" entra),
  cargo.nome e vinculo.funcionario.nome.
- `baixagrandedoribeiro.pi.leg.br` (Câmara de Baixa Grande do Ribeiro): `/recursos-humanos?ano=AAAA&mes=M` traz no
  script da página a lista do mês inteiro, `dadosServidores = [...]` (nome, cargo, remuneracao_bruta,
  remuneracao_liquida).
- `apipref.procede.api.br/portal/servidores/<cidade>` (a API da página "Servidores" dos sites da Procede, que o robô
  procede não lê): `?referencia=AAAA-MM-01` → `{dados: [{nome, cargo_titulo, salario, liquido, ...}]}`, sem CPF. O
  líquido vem "0.00" em todas as linhas (não publicado): fica vazio.
- o sistema "folhas/servidores" (PHP com DataTables, sem marca), em qualquer site cujo link tenha
  `/servidores/folhas/servidores/`: POST `db.datatables.php` com os filtros entidade (0 = todas), processamento
  ("AAAA-MM-01.1" = folha mensal) e keyword (PREFEIT ou VEREAD) → `{data: [{nome, funcao, orgao, bruto, liquido}]}`.
- `senadorsa.ce.gov.br` (Prefeitura de Senador Sá): o "Quadro de Pessoal" lista os arquivos num JSON aberto
  (`backend-prefeitura-senador-sa.vercel.app/api/transparencia/arquivos/54`, título "FOLHA DE PAGAMENTO - <MÊS> -
  AAAA"); cada mês é um ZIP com a folha no leiaute do SIM do TCE-CE (texto Latin-1 separado por "|"). Só o arquivo
  "FOLHA NORMAL" é lido, em memória, e só duas colunas do registro K050 (matrícula e nome) e, do K250 (folha),
  matrícula, cargo, bruto e líquido. O K050 traz também CPF, PIS, nascimento e filiação, que nunca são lidos nem
  guardados; o ZIP não é gravado.
- `antoniomartins.rn.gov.br` (Prefeitura de Antônio Martins): a lista `publicacoes/folhaspagamento_list.php`
  (PHPRunner, filtro `?f=(ano~equals~AAAA)`) dá um PDF de texto por mês ("Folha sintética": Matric, Nome, Função,
  CH, Sal.Base, Vantag., descontos, Líquido). O bruto é o total de vantagens e o líquido é o último valor da linha;
  os descontos às vezes saem colados ("921,501.037,85") e não são lidos.
- sites fora do ar em duas visitas (06/12/2026): o "datapublic" da Câmara de Jacaraú (`186.235.48.242:8033`), o
  portal da Câmara de Andaraí (erro 500), o site da Prefeitura de Jussiape (página padrão do Plesk), o portal da
  Prefeitura de Paratinga (sem DNS) e o da Prefeitura de Passagem Franca do Piauí ("contrato inativo"). O leitor só
  tenta abrir o endereço: fora do ar, o órgão fica `erro`; se voltar, fica `sem-consulta` pedindo que alguém
  escreva o leitor.
- `www.portal.chapreta.al.leg.br` (Câmara de Chã Preta): `/servidores?export=json&referencia=MM/AAAA&page=N`
  (paginado, Laravel) → nome, cargo, valor_bruto, valor_liquido.
- `transparencia.doisriachos.al.leg.br` (Câmara de Dois Riachos): `servidores.php?sec=remuneracao&mes=AAAA-MM&
  cargo=VEREADOR&export=json` → nome, cargo, remuneracao_bruta (o líquido vem vazio).
- os sites com `/transparenciaapi/v1/servidores/filter` num IP próprio (Prefeituras de Bonito e de São Félix do
  Coribe): `?regime=AGP&mes=AAAA-MM-01&ano=AAAA-01-01` (AGP = agente político) → `{servidores: [...]}`; o bruto é
  salário-base + vantagens + gratificação.
- `esocialpmuibai.simweb.srv.br` (SimWeb, Prefeitura de Uibaí): POST `/Transparencia/ListaTransparencia` (modo folha,
  idTipoServidor 4 = agente político) → tabela HTML (Matrícula, Nome, Cargo, ..., Provento, Desconto, IRRF/INSS,
  Líquido).
- `alcantaras.ce.gov.br` e `camaraitarema.ce.gov.br` (o "detalhamento de pessoal" da Plugwin): a lista
  `/transparencia/detalhamento-pessoal` liga cada competência ("OUTUBRO/2026", folha normal) a um número; em
  Alcântaras a folha vem de `visualizar/<n>/json`, em Itarema da tabela HTML `detalhamento-pessoal/<n>?cargo=VEREADOR`
  (a exportação JSON de Itarema traz proventos zerados).
- `cmcoreau.ce.gov.br` (Câmara de Coreaú): `?p=folha_grupo&comp=MM/AAAA` → tabela HTML (Código, Nome, Função, Bruto,
  Descontos, Líquido). O site corta os nomes em umas 24 letras.
- `coelhoneto.ma.gov.br` (Prefeitura de Coelho Neto): `/transparenciafolha/folha/index.php?mes=<mês3>-AAAA` → tabela
  HTML do mês (Nome, CPF mascarado, Cargo, ..., Tipo Folha, Salário Bruto, Salário Líquido).
- `saojoaodospatos.ma.gov.br` (Prefeitura de São João dos Patos): `/folha/MM-AAAA.php` → tabela HTML (Competência,
  Nome, Vínculo, Cargo, ..., Tipo Folha, Carga Horária, Salário Bruto, Salário Líquido).
- `arez.rn.gov.br` (Prefeitura de Arês): `plugin.php?slug=recursos_humanos&page=export.php&section=servidores&
  format=json&competencia=AAAA-MM-01&cargo=PREFEITO` (e `VICE PREFEITO`) → Nome, Cargo, Bruta, Líquida.
- `transparencia.messias.al.gov.br` (Prefeitura de Messias): o site (Base44) lê a API aberta
  `base44.app/api/apps/<app>/entities/Servidor?q={"ano":AAAA,"mes":M,"cargo":{"$regex":"PREFEIT"}}`, sem login;
  bruto 0 vira líquido + descontos.
- `camara-sao-miguel-campos.jpassessoria.me` (JP Assessoria, Câmara de São Miguel dos Campos):
  `/gestao-de-pessoal/folha-de-pagamento/busca?mes=<Mês por extenso>&anos=AAAA` → tabela HTML (Servidor(a), CPF,
  Função/Cargo, Vínculo, Bruto, Descontos, Líquido).
- `igarapedomeio.ma.gov.br` (Wee Transparência, Prefeitura de Igarapé do Meio): o select da página `/folha` liga
  "FOLHA MM/AAAA" a um `<uuid>.json` em `/storage/folhas/` → nome, cargo_funcao, valor, liquido.
- `serrano.ma.gov.br` (Sistema FOPAG, Prefeitura de Serrano do Maranhão): `/servidores?mes_ano=MMAA&cargo=<id-NOME>`,
  um pedido para cada cargo de prefeito e vice do select da página → tabela HTML (Nome, Cargo, Provento, Líquido).
- `camaratimbiras.ma.gov.br` (Câmara de Timbiras): o mesmo `getFolhas` da Câmara de Monção.
- `transparencia.cupira.pe.leg.br` (Câmara de Cupira): `/folha/dados?ano=AAAA&mes=M&page=N&perPage=100` → `{rows:
  [{nome, cargo, vencimentos, valor_liquido_f, ...}]}` (o campo cpf, sem máscara, nunca é lido).
- `conceicaodocaninde.pi.leg.br` (G3 Infotech, Câmara de Conceição do Canindé): API aberta
  `municipality.g3infotech.app/api/public-employee-payrolls?governmentEntity=<id>&referenceMonth=M&referenceYear=AAAA`
  → name, position, grossSalary, netSalary.
- `gestaotransparente.com/servidor.php?id=N` (Prefeitura de Novo Santo Antônio): a mesma página do robô
  transpinstitucional (`servidor_cm.php` lá), com a folha do ano inteiro num `dataSet` (POST ano=AAAA); as funções de
  leitura são as daquele robô.
- `fazenda.majorizidoro.net.br` (Prefeitura de Major Isidoro): `/transparencia/salarios-subsidios` em modo DataTables
  (cargo 0013 = prefeito, 0014 = vice) dá nome, cargo e líquido do mês. O bruto só sai no detalhe, que pede o token
  CSRF do formulário: o robô não o pede e guarda só o líquido.
- os leitores trabalhosos (PDF, ASP.NET, detalhe por pessoa) ficam em `_sitesg1_extra.py` e entram em `LEITORES`.

Matrícula, CPF (alguns arquivos trazem o CPF inteiro), datas e dependentes nunca são lidos nem guardados: cada leitor
pega só as colunas de nome, cargo, vínculo e valores.
"""

from __future__ import annotations

import csv
import html
import io
import json
import re
import zipfile
from datetime import date
from urllib.parse import quote, urlsplit

from ..comum import SemConsulta, mandato
from ._g1_juntar import cargo_tse
from ._tabela import linhas as tabela_html, texto
from . import transpinstitucional
from ._sitesg1_extra import LEITORES_EXTRA
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("sitesg1",)
EMPRESA = "sitesg1"
MES3 = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def _csv(corpo: bytes, sep: str) -> list[dict]:
    texto = corpo.decode("latin-1")
    return list(csv.reader(io.StringIO(texto), delimiter=sep))


def _tabela(linhas: list[list[str]], cabecalho: str) -> list[dict]:
    """As linhas depois da linha de cabeçalho (a que começa com `cabecalho`), como dicionários."""
    for i, r in enumerate(linhas):
        if r and r[0].strip().upper() == cabecalho:
            nomes = [c.strip().upper() for c in r]
            return [dict(zip(nomes, x)) for x in linhas[i + 1:] if any(c.strip() for c in x)]
    return []


def palmeiradosindios(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    url = (f"{base}/home/transparencia/recursos-humanos/folha-de-pagamento-{ano}/"
           f"folha-de-pagamento-{ano}-{mes:02d}.csv")
    st, tipo, corpo = s.pedir(url)
    if st != 200 or "html" in tipo:
        return []
    return [{"nome": r.get("SERVIDOR"), "cargo": r.get("CARGO"), "bruto": r.get("BRUTO"), "liquido": r.get("LIQUIDO")}
            for r in _tabela(_csv(corpo, ","), "MATRICULA")]


def inhambupe(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    st, _, corpo = s.pedir(f"{base}/folha_pagamento.php?mes={mes}&ano={ano}&busca=&cargo_funcao=&export=json")
    if st >= 400:
        raise ConnectionError(f"{base}: {st}")
    dados = json.loads(corpo.decode("utf-8", "replace") or "null") or {}
    return [{"nome": x.get("nome_completo"), "cargo": x.get("cargo_funcao"), "bruto": x.get("total_bruto"),
             "liquido": x.get("total_liquido"), "situacao": x.get("lotacao") or ""}
            for x in dados.get("dados") or []]


def sucupira(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    st, tipo, corpo = s.pedir(f"{base}/transparencia/folha-de-pagamentos/arquivos/{MES3[mes - 1]}-{ano}.csv")
    if st != 200 or "html" in tipo:
        return []
    pelo_tse = orgao.setdefault("_pelo_tse", cargo_tse(orgao))
    out = []
    for r in _tabela(_csv(corpo, ";"), "COMPETENCIA"):
        if "MENSAL" not in (r.get("TIPO_FOLHA") or "").upper():
            continue
        cargo, vinculo = (r.get("CARGO") or "").strip(), (r.get("VINCULO") or "").strip()
        if not mandato(cargo) and vinculo.upper() == "ELETIVO":
            cargo = pelo_tse(r.get("NOME") or "") or cargo
        out.append({"nome": r.get("NOME"), "cargo": cargo, "bruto": r.get("SALARIO_BRUTO"),
                    "liquido": r.get("SALARIO_LIQUIDO"), "situacao": vinculo})
    return out


def _cabecalho(pagina: str) -> list[str]:
    return [texto(x).upper() for x in re.findall(r"<th[^>]*>(.*?)</th>", pagina, re.S | re.I)]


def _por_coluna(pagina: str, nome: str, cargo: str, bruto: str, liquido: str | None) -> list[dict]:
    """Linhas de uma tabela HTML pelas colunas do cabeçalho cujo título começa com cada texto dado."""
    cab = _cabecalho(pagina)
    def col(t):
        return next((i for i, c in enumerate(cab) if c.startswith(t)), None) if t else None
    i_n, i_c, i_b, i_l = col(nome), col(cargo), col(bruto), col(liquido)
    if None in (i_n, i_c, i_b):
        return []
    out = []
    for r in tabela_html(pagina):
        if len(r) <= max(i for i in (i_n, i_c, i_b, i_l) if i is not None):
            continue
        out.append({"nome": r[i_n], "cargo": r[i_c], "bruto": r[i_b], "liquido": r[i_l] if i_l is not None else None})
    return out


def boavistadogurupi(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    st, _, corpo = s.pedir(f"{base}/portal/portal-remuneracao-servidores",
                           form={"pesquisaMes": f"{mes:02d}", "pesquisaAno": str(ano), "botao_pesquisar": "Pesquisar"})
    if st >= 400:
        raise ConnectionError(f"{base}: {st}")
    return _por_coluna(corpo.decode("utf-8", "replace"), "SERVIDOR", "CARGO", "VL. BRUTO", "VL. LÍQUIDO")


def governadorluizrocha(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    st, _, corpo = s.pedir(f"{base}/transparencia/folha?competencia={mes:02d}/{ano}&tipo_folha_id=1")
    if st >= 400:
        raise ConnectionError(f"{base}: {st}")
    pagina = corpo.decode("utf-8", "replace")
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S | re.I):
        c = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)
        nome = re.search(r"<strong>(.*?)</strong>", c[0], re.S) if len(c) >= 7 else None
        if nome:   # só o nome em negrito: o CPF mascarado da mesma célula fica de fora
            out.append({"nome": texto(nome.group(1)), "cargo": texto(c[2]), "bruto": texto(c[6]), "liquido": None,
                        "situacao": texto(c[1].split("<br", 1)[0])})
    return out


def palmeiradopiaui(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    st, _, corpo = s.pedir(f"{base}/remuneracao-nominal?mes={mes}&ano={ano}&cargo=&nome=&export=xls")
    if st >= 400:
        raise ConnectionError(f"{base}: {st}")
    return _por_coluna(corpo.decode("utf-8", "replace"), "NOME", "CARGO", "PROVENTOS", "LÍQUIDO")


def moncao(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    st, _, corpo = s.pedir(f"{base}/folhapagamento/getFolhas?competencia={ano}-{mes:02d}|1&cargo=&nome=",
                           cabecalhos={"Accept": "application/json", "X-Requested-With": "XMLHttpRequest"})
    if st >= 400:
        raise ConnectionError(f"{base}: {st}")
    dados = json.loads(corpo.decode("utf-8", "replace") or "null") or {}
    return [{"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": x.get("valor_bruto"),
             "liquido": x.get("valor_liquido"), "situacao": x.get("unidade") or ""}
            for x in (dados.get("data") if isinstance(dados, dict) else dados) or []]


def dormentes(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    out, pagina, ultima = [], 1, 1
    while pagina <= ultima:
        url = (f"{base}/api/remuneracao-individualizada?filters[mes_competencia][$eq]={mes}"
               f"&filters[ano_competencia][$eq]={ano}&with[]=cargo&with[]=vinculo.funcionario"
               f"&pagination[page]={pagina}&pagination[pageSize]=100")
        st, _, corpo = s.pedir(url, cabecalhos={"Accept": "application/json"})
        if st >= 400:
            raise ConnectionError(f"{base}: {st}")
        dados = json.loads(corpo.decode("utf-8", "replace") or "null") or {}
        ultima = int(dados.get("last_page") or 1)
        for x in dados.get("data") or []:
            if "MENSAL" not in str(x.get("competencia") or "").upper():
                continue
            v = x.get("vinculo") or {}
            out.append({"nome": (v.get("funcionario") or {}).get("nome"), "cargo": (x.get("cargo") or {}).get("nome"),
                        "bruto": x.get("salario"), "liquido": x.get("salario_liquido"), "situacao": v.get("tipo") or ""})
        pagina += 1
    return out


def baixagrandedoribeiro(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    st, _, corpo = s.pedir(f"{base}/recursos-humanos?ano={ano}&mes={mes}")
    if st >= 400:
        raise ConnectionError(f"{base}: {st}")
    m = re.search(r"dadosServidores\s*=\s*(\[.*?\])\s*;", corpo.decode("utf-8", "replace"), re.S)
    if not m:
        return []
    return [{"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": x.get("remuneracao_bruta"),
             "liquido": x.get("remuneracao_liquida"), "situacao": x.get("lotacao") or ""}
            for x in json.loads(m.group(1), strict=False)]


def procede_api(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    cidade = urlsplit(orgao["link"]).path.rstrip("/").rsplit("/", 1)[-1]
    st, _, corpo = s.pedir(f"{base}/portal/servidores/{cidade}?referencia={ano}-{mes:02d}-01",
                           cabecalhos={"Accept": "application/json"})
    if st >= 400:
        raise ConnectionError(f"{base}/portal/servidores/{cidade}: {st}")
    dados = json.loads(corpo.decode("utf-8", "replace") or "null") or {}
    out = []
    for x in dados.get("dados") or []:
        if not str(x.get("referencia") or "").startswith(f"{ano}-{mes:02d}"):
            continue   # sem a referência pedida, a API devolve o mês mais recente
        liq = x.get("liquido")
        out.append({"nome": x.get("nome"), "cargo": x.get("cargo_titulo"), "bruto": x.get("salario"),
                    "liquido": liq if num(liq) else None, "situacao": x.get("tipo_servidor_titulo") or ""})
    return out


def folhas_datatables(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    chave = "PREFEIT" if orgao["orgao"] == "prefeitura" else "VEREAD"
    out, inicio = [], 0
    while True:
        form = {"draw": "1", "start": str(inicio), "length": "100",
                "filtros[0][name]": "entidade", "filtros[0][value]": "0",
                "filtros[1][name]": "processamento", "filtros[1][value]": f"{ano}-{mes:02d}-01.1",
                "filtros[2][name]": "keyword", "filtros[2][value]": chave}
        st, _, corpo = s.pedir(f"{base}db.datatables.php", form=form, cabecalhos={"X-Requested-With": "XMLHttpRequest"})
        if st >= 400:
            raise ConnectionError(f"{base}db.datatables.php: {st}")
        dados = json.loads(corpo.decode("utf-8", "replace") or "null") or {}
        lote = dados.get("data") or []
        out += [{"nome": x.get("nome"), "cargo": x.get("funcao"), "bruto": x.get("bruto"), "liquido": x.get("liquido"),
                 "situacao": x.get("orgao") or ""} for x in lote]
        inicio += len(lote)
        if not lote or inicio >= int(dados.get("iTotalDisplayRecords") or 0):
            return out


MESES = ["JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
SENADOR_SA_LISTA = "https://backend-prefeitura-senador-sa.vercel.app/api/transparencia/arquivos/54"


def senadorsa(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    if "_lista" not in orgao:
        st, _, corpo = s.pedir(SENADOR_SA_LISTA, cabecalhos={"Accept": "application/json"})
        if st >= 400:
            raise ConnectionError(f"{SENADOR_SA_LISTA}: {st}")
        dados = json.loads(corpo.decode("utf-8", "replace") or "[]")
        orgao["_lista"] = dados if isinstance(dados, list) else dados.get("data") or []
    titulo = f"FOLHA DE PAGAMENTO - {MESES[mes - 1]} - {ano}"
    item = next((x for x in orgao["_lista"]
                 if re.sub(r"\s+", " ", str(x.get("titulo") or "")).upper().strip() == titulo), None)
    if not item:
        return []
    st, _, corpo = s.pedir(base + item["caminho_arquivo"])
    if st >= 400:
        raise ConnectionError(f"{base}{item['caminho_arquivo']}: {st}")
    with zipfile.ZipFile(io.BytesIO(corpo)) as z:
        normal = [n for n in z.namelist() if n.upper().replace(" ", "").endswith("FOLHANORMAL")]
        if not normal:
            return []
        texto_sim = z.read(normal[0]).decode("latin-1")
    nomes, folha = {}, []
    for ln in texto_sim.splitlines():
        f = ln.split("|")
        if f[0] == "K050" and len(f) > 7:
            nomes[f[3]] = f[7]            # matrícula, nome; o resto do cadastro não é lido
        elif f[0] == "K250" and len(f) > 22 and f[8] == f"{mes:02d}{ano}":
            folha.append((f[7], f[13], f[22], f[21], f[15]))
    return [{"nome": nomes.get(m, ""), "cargo": c, "bruto": b, "liquido": l, "situacao": v}
            for m, c, b, l, v in folha]


LINHA_AM = re.compile(r"^\d{8}-\d\s+(\D+?)\s+\d{3}\s+(.+?)\s+\d{1,2}\s+([\d.]+,\d{2})\s+([\d.]+,\d{2})\s.*?([\d.]+,\d{2})$")


def antoniomartins(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    import pdfplumber

    lista = f"{base}/publicacoes/folhaspagamento_list.php"
    cache = orgao.setdefault("_pdfs", {})
    if ano not in cache:
        pagina = s.texto(f"{lista}?f=(ano~equals~{ano})&page=transparencia")
        cache[ano] = {}
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S | re.I):
            c = [texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
            a = re.search(r'href="([^"]*file\.php[^"]*)"', tr)
            if a and len(c) >= 3 and c[1] == str(ano) and c[2].isdigit():
                cache[ano][int(c[2])] = html.unescape(a.group(1))   # a última linha do mês (a retificada) vale
    if mes not in cache[ano]:
        return []
    st, _, corpo = s.pedir(f"{base}/publicacoes/{cache[ano][mes]}")
    if st >= 400:
        raise ConnectionError(f"{base}/publicacoes/{cache[ano][mes]}: {st}")
    out = []
    with pdfplumber.open(io.BytesIO(corpo)) as pdf:
        for pg in pdf.pages:
            for ln in (pg.extract_text() or "").splitlines():
                m = LINHA_AM.match(ln.strip())
                if m:
                    out.append({"nome": m[1], "cargo": m[2], "bruto": m[4], "liquido": m[5]})
    return out


def ainda_sem_leitor(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    """Portal que estava fora do ar quando o lote foi feito: erro enquanto não abrir, sem-consulta quando abrir."""
    try:
        st, _, corpo = s.pedir(orgao["link"])
    except ConnectionError as e:
        raise ConnectionError(f"o portal da folha está fora do ar ({e})") from e
    if st >= 400:
        raise ConnectionError(f"o portal da folha está fora do ar ({orgao['link']}: {st})")
    parado = re.search(r"Plesk|contrato\s+inativo|Default Web Site Page", corpo.decode("utf-8", "replace"), re.I)
    if parado:
        raise ConnectionError(f"o site não está no ar: {orgao['link']} mostra \"{parado.group(0)}\"")
    raise SemConsulta(f"o portal {base} voltou a abrir, mas o robô sitesg1 ainda não tem leitor para ele")



def _json(s: Sessao, url: str, **kw):
    st, _, corpo = s.pedir(url, cabecalhos={"Accept": "application/json"} | kw.pop("cabecalhos", {}), **kw)
    if st >= 400:
        raise ConnectionError(f"{url}: {st}")
    return json.loads(corpo.decode("utf-8-sig", "replace") or "null")   # há JSON com BOM (Igarapé do Meio)


def _html(s: Sessao, url: str, **kw) -> str:
    st, _, corpo = s.pedir(url, **kw)
    if st >= 400:
        raise ConnectionError(f"{url}: {st}")
    return corpo.decode("utf-8", "replace")


def chapreta_camara(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    out, pagina, ultima = [], 1, 1
    while pagina <= ultima:
        d = _json(s, f"{base}/servidores?export=json&referencia={mes:02d}%2F{ano}&offset=100&page={pagina}") or {}
        ultima = int(d.get("last_page") or 1)
        out += [{"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": x.get("valor_bruto"),
                 "liquido": x.get("valor_liquido"), "situacao": x.get("regime") or ""} for x in d.get("data") or []]
        pagina += 1
    return out


def doisriachos(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    d = _json(s, f"{base}/servidores.php?sec=remuneracao&mes={ano}-{mes:02d}&cargo=VEREADOR&export=json") or []
    return [{"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": x.get("remuneracao_bruta"),
             "liquido": x.get("remuneracao_liquida")} for x in d if x.get("mes_referencia") == f"{ano}-{mes:02d}"]


def transparenciaapi(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    d = _json(s, f"{base}/transparenciaapi/v1/servidores/filter?regime=AGP&mes={ano}-{mes:02d}-01&ano={ano}-01-01") or {}
    out = []
    for x in d.get("servidores") or []:
        partes = [num(x.get(k)) for k in ("salarioBase", "salarioVantagens", "salarioGratificacao")]
        out.append({"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": round(sum(p or 0 for p in partes), 2),
                    "liquido": x.get("salarioLiquido"), "situacao": x.get("tipoServidor") or ""})
    return out


def simweb(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    pagina = _html(s, f"{base}/Transparencia/ListaTransparencia", cabecalhos={"X-Requested-With": "XMLHttpRequest"},
                   form={"modo": "folha", "nomeFuncionario": "", "idTipoServidor": "4", "mes": str(mes), "ano": str(ano)})
    return [{"nome": c[1], "cargo": c[2], "bruto": c[-4], "liquido": c[-1]}
            for c in tabela_html(pagina, so_corpo=False) if len(c) >= 10]


def _plugwin_ids(s: Sessao, base: str, orgao: dict) -> dict:
    """{(ano, mês): n} das folhas normais da lista do detalhamento de pessoal (todas as páginas)."""
    if "_ids" not in orgao:
        ids, pagina = {}, 1
        while pagina <= 30:
            t = _html(s, f"{base}/transparencia/detalhamento-pessoal?page={pagina}")
            novos = 0
            for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S | re.I):
                m = re.search(r"\b([A-ZÇ]+)/(\d{4})\b", texto(tr).upper())
                n = re.search(r"detalhamento-pessoal/(?:visualizar/)?(\d+)", tr)
                if not (m and n) or m[1] not in MESES or re.search(r"13|D[EÉ]CIMO|F[EÉ]RIAS|ADIANT", texto(tr).upper()):
                    continue
                k = (int(m[2]), MESES.index(m[1]) + 1)
                if k not in ids:
                    ids[k] = int(n[1])
                    novos += 1
            if not novos or f"page={pagina + 1}" not in t:
                break
            pagina += 1
        orgao["_ids"] = ids
    return orgao["_ids"]


def alcantaras(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    n = _plugwin_ids(s, base, orgao).get((ano, mes))
    if n is None:
        return []
    d = _json(s, f"{base}/transparencia/detalhamento-pessoal/visualizar/{n}/json") or []
    return [{"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": x.get("total_proventos"),
             "liquido": x.get("liquido"), "situacao": x.get("vinculo") or ""} for x in d]


def itarema(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    n = _plugwin_ids(s, base, orgao).get((ano, mes))
    if n is None:
        return []
    return _por_coluna(_html(s, f"{base}/transparencia/detalhamento-pessoal/{n}?cargo=VEREADOR"),
                       "FUNCIONÁRIO", "CARGO", "PROVENTOS", "LÍQUIDO")


def coreau(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    return _por_coluna(_html(s, f"{base}/?p=folha_grupo&comp={mes:02d}%2F{ano}"), "NOME", "FUNÇÃO", "BRUTO", "LÍQUIDO")


def coelhoneto(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    pagina = _html(s, f"{base}/transparenciafolha/folha/index.php?mes={MES3[mes - 1]}-{ano}")
    return [r for r in _por_coluna(pagina, "NOME", "CARGO", "SALÁRIO BRUTO", "SALÁRIO LÍQUIDO")]


def saojoaodospatos(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    st, tipo, corpo = s.pedir(f"{base}/folha/{mes:02d}-{ano}.php")
    if st == 404 or (st < 400 and "html" in tipo and b"<td" not in corpo):
        return []
    if st >= 400:
        raise ConnectionError(f"{base}/folha/{mes:02d}-{ano}.php: {st}")
    out = []
    for c in tabela_html(corpo.decode("utf-8", "replace"), so_corpo=False):
        # Competência, Nome, Vínculo, Cargo, Setor, Matrícula, Situação, CPF, Dependentes, Admissão, Exoneração,
        # Tipo Folha, Carga Horária, Salário Bruto, Salário Líquido[, Detalhes]
        if len(c) >= 15 and "MENSAL" in c[11].upper():
            out.append({"nome": c[1], "cargo": c[3], "bruto": c[13], "liquido": c[14], "situacao": c[2]})
    return out


def ares(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    out = []
    for cargo in ("PREFEITO", "VICE PREFEITO"):
        d = _json(s, f"{base}/plugin.php?slug=recursos_humanos&page=export.php&section=servidores&format=json"
                     f"&competencia={ano}-{mes:02d}-01&cargo={quote(cargo)}") or []
        out += [{"nome": x.get("Nome"), "cargo": x.get("Cargo"), "bruto": x.get("Bruta"), "liquido": x.get("Líquida"),
                 "situacao": x.get("Situação") or ""} for x in d if x.get("Competência") == f"{mes:02d}/{ano}"]
    return out


MESSIAS_APP = "692623c593feb26b69dd1c10"


def messias(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    q = json.dumps({"ano": ano, "mes": mes, "cargo": {"$regex": "PREFEIT"}})
    d = _json(s, f"https://base44.app/api/apps/{MESSIAS_APP}/entities/Servidor?q={quote(q)}&limit=200") or []
    out = []
    for x in d:
        bruto, liq = num(x.get("bruto")), num(x.get("liquido"))
        if not bruto and liq is not None:
            bruto = round(liq + (num(x.get("descontos")) or 0), 2)
        out.append({"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": bruto, "liquido": liq,
                    "situacao": x.get("vinculo") or ""})
    return out


MESES_NOME = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
              "Novembro", "Dezembro"]


def jpassessoria(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    pagina = _html(s, f"{base}/gestao-de-pessoal/folha-de-pagamento/busca?mes={quote(MESES_NOME[mes - 1])}&anos={ano}")
    return _por_coluna(pagina, "SERVIDOR", "FUNÇÃO", "BRUTO", "LÍQUIDO")


def wee(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    if "_folhas" not in orgao:
        pagina = _html(s, f"{base}/folha")
        orgao["_folhas"] = {(int(a), int(m)): u for u, m, a in
                            re.findall(r"""<option value=['"]([\w-]+\.json)['"]>\s*FOLHA\s+(\d{2})/(\d{4})""", pagina)}
    arq = orgao["_folhas"].get((ano, mes))
    if not arq:
        return []
    d = _json(s, f"{base}/storage/folhas/{arq}") or []
    return [{"nome": x.get("nome"), "cargo": x.get("cargo_funcao"), "bruto": x.get("valor"), "liquido": x.get("liquido"),
             "situacao": x.get("vinculo") or ""} for x in d if "13" not in str(x.get("tipo_folha") or "")]


def serrano(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    if "_cargos" not in orgao:
        pagina = _html(s, f"{base}/servidores")
        orgao["_cargos"] = [v for v in re.findall(r'<option[^>]*value="(\d+-[^"]+)"', pagina)
                            if mandato(v.split("-", 1)[1])]
    out = []
    for c in orgao["_cargos"]:
        pagina = _html(s, f"{base}/servidores?mes_ano={mes:02d}{ano % 100:02d}&cargo={quote(c)}")
        sel = re.search(r'name="mes_ano".*?</select>', pagina, re.S)
        marcado = re.search(r"<option[^>]*selected[^>]*>([^<]*)<", sel.group(0)) if sel else None
        if not marcado or texto(marcado.group(1)).lower() != f"{MESES_NOME[mes - 1]}/{ano % 100:02d}".lower():
            return []   # mês fora da lista: o site devolve o último mês publicado
        out += [r | {"cargo": re.sub(r"^\d+-", "", r["cargo"])}
                for r in _por_coluna(pagina, "NOME", "CARGO", "PROVENTO", "LÍQUIDO")]
    return out


def cupira(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    out, pagina = [], 1
    while True:
        d = _json(s, f"{base}/folha/dados?ano={ano}&mes={mes}&page={pagina}&perPage=100") or {}
        lote = d.get("rows") or []
        out += [{"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": x.get("vencimentos"),
                 "liquido": x.get("valor_liquido_f"), "situacao": x.get("descricao") or ""} for x in lote]
        if not lote or len(out) >= int(d.get("total") or 0):
            return out
        pagina += 1


G3_ENTIDADES = {"conceicaodocaninde.pi.leg.br": "69d3a766b451c2d2b1e3e938"}


def g3infotech(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    ent = G3_ENTIDADES[(urlsplit(base).hostname or "").removeprefix("www.")]
    out, pagina, ultima = [], 1, 1
    while pagina <= ultima:
        d = _json(s, f"https://municipality.g3infotech.app/api/public-employee-payrolls?governmentEntity={ent}"
                     f"&registration=&cpf=&referenceMonth={mes}&referenceYear={ano}&limit=100&page={pagina}") or {}
        ultima = int((d.get("pages") or {}).get("lastPage") or 1)
        for x in d.get("rows") or []:
            cargo = x.get("position")
            if isinstance(cargo, dict):
                cargo = cargo.get("name") or cargo.get("description")
            out.append({"nome": x.get("name"), "cargo": cargo, "bruto": x.get("grossSalary"),
                        "liquido": x.get("netSalary")})
        pagina += 1
    pelo_tse = orgao.setdefault("_pelo_tse", cargo_tse(orgao))
    for r in out:   # alguns cargos vêm "NÃO INFORMADO"
        if not mandato(str(r["cargo"] or "")):
            r["cargo"] = pelo_tse(r["nome"] or "") or r["cargo"]
    return out


def gestaotransparente(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    fonte = orgao["link"].strip()
    anos = orgao.setdefault("_anos", {})
    if ano not in anos:
        st, _, corpo = s.pedir(fonte, form={"ano": str(ano)})
        if st >= 400:
            raise ConnectionError(f"{fonte} ano={ano}: {st}")
        pagina = corpo.decode("utf-8", "replace")
        if not transpinstitucional.pagina_inteira(pagina, ano):
            if str(ano) not in pagina:
                anos[ano] = []
                return []
            raise ConnectionError(f"{fonte} ano={ano}: a página veio cortada")
        anos[ano] = transpinstitucional.linhas_da_pagina(pagina)
    return [{"nome": r["nome"], "cargo": r["cargo"], "bruto": r["bruto"], "liquido": r["liquido"],
             "situacao": r["status"]} for r in anos[ano] if r["folha"].strip() in (f"{mes:02d}/{ano}", f"{mes}/{ano}")]



def majorisidoro(s: Sessao, base: str, ano: int, mes: int, orgao: dict) -> list[dict]:
    out = []
    for cargo in ("0013", "0014"):
        d = _json(s, f"{base}/transparencia/salarios-subsidios?draw=1&start=0&length=50&cargo={cargo}"
                     f"&mes={mes:02d}&ano={ano}&servidor=", cabecalhos={"X-Requested-With": "XMLHttpRequest"}) or {}
        out += [{"nome": x.get("nome"), "cargo": (x.get("cargo") or "").strip(), "bruto": None,
                 "liquido": x.get("valor_liquido")}
                for x in d.get("data") or [] if str(x.get("competencia") or "").startswith(f"{mes:02d}/{ano}/000")]
    return out


LEITORES = {
    "palmeiradosindios.al.leg.br": palmeiradosindios,
    "site.camarainhambupe.ba.gov.br": inhambupe,
    "cmsucupiradoriachao.ma.gov.br": sucupira,
    "cmboavistadogurupi.ma.gov.br": boavistadogurupi,
    "governadorluizrocha.ma.gov.br": governadorluizrocha,
    "palmeiradopiaui.pi.gov.br": palmeiradopiaui,
    "cmmoncao.ma.gov.br": moncao,
    "dormentes.pe.leg.br": dormentes,
    "baixagrandedoribeiro.pi.leg.br": baixagrandedoribeiro,
    "apipref.procede.api.br": procede_api,
    "senadorsa.ce.gov.br": senadorsa,
    "antoniomartins.rn.gov.br": antoniomartins,
    "186.235.48.242": ainda_sem_leitor,
    "portaldatransparencia.camaraandarai.ba.gov.br": ainda_sem_leitor,
    "jussiape.ba.gov.br": ainda_sem_leitor,
    "transparencia.paratinga.ba.gov.br": ainda_sem_leitor,
    "passagemfranca.pi.gov.br": ainda_sem_leitor,
    "portal.chapreta.al.leg.br": chapreta_camara,
    "transparencia.doisriachos.al.leg.br": doisriachos,
    "168.181.139.4": transparenciaapi,
    "138.59.82.10": transparenciaapi,
    "esocialpmuibai.simweb.srv.br": simweb,
    "alcantaras.ce.gov.br": alcantaras,
    "camaraitarema.ce.gov.br": itarema,
    "cmcoreau.ce.gov.br": coreau,
    "coelhoneto.ma.gov.br": coelhoneto,
    "saojoaodospatos.ma.gov.br": saojoaodospatos,
    "arez.rn.gov.br": ares,
    "transparencia.messias.al.gov.br": messias,
    "camara-sao-miguel-campos.jpassessoria.me": jpassessoria,
    "igarapedomeio.ma.gov.br": wee,
    "serrano.ma.gov.br": serrano,
    "camaratimbiras.ma.gov.br": moncao,
    "transparencia.cupira.pe.leg.br": cupira,
    "conceicaodocaninde.pi.leg.br": g3infotech,
    "gestaotransparente.com": gestaotransparente,
    "fazenda.majorizidoro.net.br": majorisidoro,
}
LEITORES.update(LEITORES_EXTRA)
DATATABLES = "/servidores/folhas/servidores/"


def leitor(orgao: dict):
    u = urlsplit((orgao.get("link") or "").strip())
    host = (u.hostname or "").removeprefix("www.")
    if DATATABLES in u.path:
        return folhas_datatables, f"{u.scheme or 'https'}://{u.netloc}{u.path.split(DATATABLES)[0]}{DATATABLES}"
    if host not in LEITORES:
        raise SemConsulta(f"o robô sitesg1 não conhece o site {host or orgao.get('link')}")
    return LEITORES[host], f"{u.scheme or 'https'}://{u.netloc}"


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.6, tempo=60)
    ler, base = leitor(orgao)
    o = dict(orgao)
    fonte = (orgao.get("link") or "").strip() or base
    return percorrer(orgao, EMPRESA, fonte, meses, lambda ano, mes: ler(s, base, ano, mes, o), hoje=hoje)
