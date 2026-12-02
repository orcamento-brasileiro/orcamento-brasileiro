"""Para quem as prefeituras de São Paulo pagaram: o interior pelo TCE-SP e a capital pelo TCM-SP.

    uv run pagamentos --uf SP               # as 645 cidades, 2025 (baixa cerca de 2,3 GB; leva uns minutos)
    uv run pagamentos --uf SP --refazer     # baixa os arquivos de novo

Duas fontes, porque a capital tem o seu próprio tribunal de contas:

- **644 cidades do interior e do litoral: TCE-SP (Audesp).** Um ZIP por ano com todas as prefeituras
  (https://transparencia.tce.sp.gov.br/sites/default/files/conjunto-dados/despesas-{ano}.zip, 2,1 GB em
  2025), com um CSV separado por ";" em que cada linha é uma fase de um empenho (empenhado, liquidado ou
  pago, com o valor e o mês), o órgão (prefeitura, Câmara, autarquias, fundações, instituto de
  previdência), o credor (nome e CPF/CNPJ) e a classificação da despesa. O CSV é lido direto do ZIP,
  linha a linha, e o ZIP é apagado no fim (são muitos GB).
- **A capital: TCM-SP.** Um CSV por ano com todos os empenhos da cidade de São Paulo
  (https://iris.tcm.sp.gov.br/assets/data/empenho/Empenho{ano}.csv, 180 MB em 2025; documentação em
  https://observatorio.tcm.sp.gov.br/Pagina/67782), uma linha por empenho, com o credor (CPF_CNPJ e
  Razão Social), a classificação e os valores empenhado, liquidado e pago no próprio ano (o que fica para
  o ano seguinte, restos a pagar, vem em colunas à parte e não entra). Entram a prefeitura, a Câmara, o
  Tribunal de Contas do Município, os fundos (inclusive os da previdência, FUNPREV e FUNFIN), as
  autarquias, as fundações e as empresas da prefeitura que dependem do orçamento dela (COHAB, SP
  Urbanismo, SPCine). O arquivo vem em CP850 (a codificação do DOS), com o cabeçalho estragado: as
  colunas são lidas pela posição, conferida antes da carga.

**Os dois servidores só respondem do Brasil** (como os de AC, SC e PE). A carga é feita à mão, de um
computador no Brasil, e fica em pipeline/referencia/pagamentos-sp.json; a publicação automática só copia
(`pagamentos --sem-baixar`).

Daí em diante, as mesmas regras da Paraíba (pagamentos.py): só o pago no ano conta; operações entre
unidades do município (modalidade 91) ficam fora do total; folha, previdência, dívida e bancos e outros
órgãos públicos à parte dos fornecedores; consórcios fora; pessoas físicas só no total e na contagem.
**O CPF é descartado na leitura**: da pessoa física só se guarda, na memória, um número embaralhado
(hash) para contar quantas pessoas são, e nem o nome nem o número vão para o arquivo. O CNPJ só é
guardado para pessoa jurídica.

Conferido com o que as prefeituras declararam ao Tesouro (DCA 2025, pago com ou sem as operações internas,
a mais próxima): das 643 cidades com DCA de 2025, 640 batem a menos de 5% e 636 a menos de 1%; a capital fica
0,005% abaixo (R$ 105.881 mi contra 105.887 mi). Destoam Ibirarema (+5,9%), Guaraci (+12,9%) e Rio das Pedras
(+13%), todas acima: o serviço de água (em Ibirarema e Rio das Pedras) ou o fundo de previdência
(Guaraci) pagou boa parte da diferença, e parecem ter ficado fora da conta mandada ao Tesouro.
Brotas e Sarutaiá só têm a DCA de 2024.

Saída em site/public/data/indicadores/pagamentos-sp.json, com cópia em pipeline/referencia/, no mesmo
formato do arquivo da Paraíba, mais duas coisas que só SP publica (blocos "Com que dinheiro a prefeitura pagou as
contas?" e "Quanto a prefeitura pagou sem licitação?" da página de cidade):

- **De onde veio o dinheiro** ("fontes", na ordem de FONTES): a fonte do recurso e o código de aplicação que a
  prefeitura informa em cada pagamento (caixa próprio, Fundeb, governo federal, governo do estado, emendas federais,
  emendas estaduais, emendas dos vereadores, empréstimos), e "deEmenda", os fornecedores que receberam dinheiro de
  emenda federal ou estadual. A capital também traz a fonte, só pela descrição (sem o código de aplicação).
- **Como a prefeitura comprou** ("modalidades", na ordem de MODALIDADES; só o interior, o TCM-SP não publica a
  modalidade): o que foi pago a fornecedores por pregão, concorrência, outras licitações, dispensa, inexigibilidade e
  sem modalidade informada, e "semLicitacao", os que mais receberam por dispensa ou inexigibilidade.

Os dois servidores derrubam a conexão no meio do arquivo de vez em quando: o download retoma do byte onde parou.
"""

from __future__ import annotations

import csv
import io
import json
import re
import urllib.request
import zipfile
from collections import Counter, defaultdict

from . import cidades as c
from . import pagamentos as pb
from . import pagamentos_qlik as qlik
from .fontes import CONTEXTO_TLS, USER_AGENT

URL_TCE = "https://transparencia.tce.sp.gov.br/sites/default/files/conjunto-dados/despesas-{ano}.zip"
URL_TCM = "https://iris.tcm.sp.gov.br/assets/data/empenho/Empenho{ano}.csv"
PASTA_TCE = c.RAIZ / "data" / "raw" / "tce-sp"
PASTA_TCM = c.RAIZ / "data" / "raw" / "tcm-sp"
FONTE = "Tribunal de Contas do Estado de São Paulo (TCE-SP), dados abertos de despesas dos municípios"
FONTE_CAPITAL = "Tribunal de Contas do Município de São Paulo (TCM-SP), dados abertos de empenhos da prefeitura"
CAPITAL = "3550308"
csv.field_size_limit(1 << 30)


def baixar(url: str, arq, refazer: bool = False):
    if arq.exists() and not refazer:
        return arq
    arq.parent.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_name(arq.name + ".parte")   # um .parte de uma carga interrompida é retomado de onde parou
    print(f"baixando {url}", flush=True)
    # O servidor do TCE-SP derruba a conexão no meio dos 2 GB de vez em quando: retoma do byte onde parou
    # (ele aceita Range) e confere o tamanho no fim.
    total = None
    if tmp.exists():   # o tamanho total vem de um HEAD, já que a retomada só diz o que falta
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT}),
                                    timeout=120, context=CONTEXTO_TLS) as resp:
            total = int(resp.headers.get("Content-Length", 0)) or None
    for tentativa in range(20):
        feito = tmp.stat().st_size if tmp.exists() else 0
        cab = {"User-Agent": USER_AGENT} | ({"Range": f"bytes={feito}-"} if feito else {})
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=cab), timeout=600, context=CONTEXTO_TLS) as resp, \
                    tmp.open("ab" if feito else "wb") as f:
                if feito and resp.status != 206:
                    raise SystemExit(f"{url}: o servidor não retomou do byte {feito} (HTTP {resp.status})")
                if total is None:
                    total = int(resp.headers.get("Content-Length", 0)) + feito or None
                while bloco := resp.read(1 << 20):
                    f.write(bloco)
        except (OSError, TimeoutError) as e:
            print(f"  a conexão caiu em {tmp.stat().st_size:,} bytes ({e}); retomando", flush=True)
            continue
        if total is None or tmp.stat().st_size >= total:
            break
        print(f"  veio {tmp.stat().st_size:,} de {total:,} bytes; retomando", flush=True)
    else:
        raise SystemExit(f"{url}: desisti depois de 20 tentativas")
    tmp.rename(arq)
    return arq


# Credores que os arquivos de SP trazem com nomes que as regras da Paraíba não reconhecem. Só valem para quem
# teria virado fornecedor ou pessoa física: um "FOLHA DE PAGAMENTO" com o CNPJ da própria prefeitura (em Santo
# André, R$ 65 mi em 2025), o serviço de água da própria cidade, FGTS, Pasep (FAT), associações de municípios.
FOLHA_NOME = re.compile(r"FOLHA (DE )?(PAG|PGT)|^FOLHA D[OA] |[(-] ?FOLHA\b|(EM|CONFORME) FOLHA|^PENS(AO|OES) (JUDICIA|ALIMENT)"
                        r"|FUNDO DE GARANTIA|\bFGTS\b|F\.G\.T\.S")
PREVIDENCIA_SP = re.compile(r"I\.N\.S\.S")
ORGAO_SP = re.compile(r"^SAAE\b|SERVI[CÇ]O AUT[OÔ]NOMO|^SERV\.? AUT|^MUNICIPIO\b|FUNDO DE AMPARO AO TRABALHADOR|^FUNDO DESENV"
                      r"|CONSORCIO DE MUNICIPIOS|UNIAO DOS MUNICIPIOS|\bUMMES\b|\bCOMAM\b|ASSOCIACAO DOS MUNICIPIOS")
# O arquivo do TCE-SP traz alguns nomes já estragados (o "ç" virou "ï¿½"): prefere-se outra grafia do mesmo
# fornecedor ou, sem nenhuma, a razão social do cadastro de CNPJ (pagamentos_qlik.completar_nomes).
ESTRAGADO = re.compile("ï¿½|\ufffd")


def tipo_do_credor(l: qlik.Linha) -> int:
    t = qlik.tipo_do_credor(l)
    if t in (pb.EMPRESA, pb.PESSOA):
        nome = pb._sem_acento(l.nome)
        if PREVIDENCIA_SP.search(nome):
            return pb.PREVIDENCIA
        if FOLHA_NOME.search(nome):
            return pb.FOLHA
        if ORGAO_SP.search(nome):
            return pb.ORGAO
    return t


# ---------------------------------------------------------------------------------------- de onde veio o dinheiro e se houve licitação

# De onde veio o dinheiro de cada pagamento (a fonte do recurso e o código de aplicação que a prefeitura informa ao
# tribunal). Na ordem em que saem no arquivo; a página junta como quiser.
FONTES = ["Da própria prefeitura", "Fundeb", "Do governo do estado", "Do governo federal",
          "Emendas de deputados federais e senadores", "Emendas de deputados estaduais", "Emendas dos vereadores",
          "Empréstimos", "Outras"]
PROPRIO, FUNDEB, ESTADO, UNIAO, EMENDA_UNIAO, EMENDA_ESTADO, EMENDA_VEREADOR, CREDITO, OUTRAS = range(len(FONTES))


def fonte_tce(fonte: str, aplicacao: str) -> int:
    """No Audesp, a emenda federal ou estadual vem na fonte "Transferências e convênios…" com o código de aplicação
    0800–0803 (individuais) ou 0900 (bancada), que diz se o dinheiro é da União ou do estado. A fonte "Emendas
    parlamentares individuais", com código de aplicação comum, é a emenda dos vereadores ao orçamento da própria
    cidade (dinheiro da prefeitura). O Fundeb vem como transferência estadual (ou federal, a complementação da União),
    com o código 026x/027x."""
    f, a = fonte.upper(), aplicacao.upper()
    if "EMENDAS PARLAMENTARES" in a:
        return EMENDA_UNIAO if "DA UNIÃO" in a else EMENDA_ESTADO if "DO ESTADO" in a else EMENDA_VEREADOR
    if f.startswith("EMENDAS PARLAMENTARES"):
        return EMENDA_VEREADOR
    if f.startswith(("TESOURO", "RECURSOS PRÓPRIOS")):
        return PROPRIO
    if "FUNDEB" in a:
        return FUNDEB
    if "ESTADUAIS" in f:
        return ESTADO
    if "FEDERAIS" in f:
        return UNIAO
    if "CRÉDITO" in f:
        return CREDITO
    return OUTRAS


# Como a prefeitura comprou de cada fornecedor (a modalidade de licitação que ela informa ao tribunal). Só para os
# fornecedores: a folha e os repasses não passam por licitação, e algumas prefeituras marcam a folha com uma modalidade
# qualquer (Osasco pôs a de 2025 como "RDC"). "Concurso" fica com os outros caminhos: Guarulhos o usa para os termos
# de colaboração com entidades. O que a prefeitura não informa ("outros/não aplicável") inclui contas de luz e água,
# contratos de gestão com organizações sociais e tarifas.
MODALIDADES = ["Pregão", "Concorrência", "Outras licitações", "Dispensa de licitação", "Inexigibilidade", "Outros caminhos ou não informado"]
PREGAO, CONCORRENCIA, OUTRA_LICITACAO, DISPENSA, INEXIGIVEL, SEM_MODALIDADE = range(len(MODALIDADES))


def modalidade_tce(m: str) -> int:
    m = m.upper()
    if m.startswith("PREGÃO"):
        return PREGAO
    if m.startswith("CONCORRÊNCIA"):
        return CONCORRENCIA
    if m.startswith(("TOMADA DE PREÇOS", "CONVITE", "RDC", "BEC", "LEILÃO", "DIÁLOGO")):
        return OUTRA_LICITACAO
    if m.startswith("DISPENSA"):
        return DISPENSA
    if m.startswith("INEXIG"):
        return INEXIGIVEL
    return SEM_MODALIDADE


def fonte_tcm(descricao: str) -> int:
    """A capital (TCM-SP) traz só a descrição da fonte ("Tesouro Municipal", "Transferências Federais"…), sem o código
    de aplicação: a emenda e o Fundeb aparecem só quando a descrição diz."""
    d = pb._sem_acento(descricao).upper()
    if "EMENDA" in d:
        return EMENDA_UNIAO if "FEDERA" in d or "UNIAO" in d else EMENDA_ESTADO if "ESTAD" in d else EMENDA_VEREADOR
    if "FUNDEB" in d or "CONSTITUCIONAL DA EDUCA" in d:   # "Fundo Constitucional da Educação"
        return FUNDEB
    if "TESOURO" in d or "PROPRI" in d or "MUNICIPA" in d or "PREVIDENCIA" in d:   # a previdência é dos servidores da cidade
        return PROPRIO
    if "ESTAD" in d:
        return ESTADO
    if "FEDERA" in d or "UNIAO" in d:
        return UNIAO
    if "CREDITO" in d or "OPERAC" in d:
        return CREDITO
    return OUTRAS


def nome_limpo(nomes: Counter) -> str:
    limpos = Counter({n: q for n, q in nomes.items() if not ESTRAGADO.search(n)})
    return qlik.nome_mais_comum(limpos)


class Acumulador:
    """Os empenhos de um município, somados como em pagamentos_qlik.resumir, mas linha a linha."""

    def __init__(self):
        self.pago = self.empenhado = self.intra = self.consorcios = 0.0
        self.tipos = [0.0] * len(pb.TIPOS)
        self.pessoas: set[int] = set()
        self.pagos: set[int] = set()   # empenhos com pagamento
        self.linhas = 0
        self.empresas = defaultdict(lambda: [Counter(), Counter(), 0.0, set()])
        self.fontes = [0.0] * len(FONTES)
        self.modalidades = [0.0] * len(MODALIDADES)   # só fornecedores
        self.tem_modalidade = False
        # Por fornecedor (raiz do CNPJ): o que recebeu de emenda federal ou estadual e o que recebeu sem licitação.
        self.de_emenda: dict[str, float] = defaultdict(float)
        self.sem_licitacao: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])

    def somar(self, l: qlik.Linha, doc_pessoa: str = "", fonte: int | None = None, modalidade: int | None = None) -> None:
        """Uma linha com o empenhado e/ou o pago de um empenho (no TCE-SP, cada fase vem numa linha; um
        empenho pago em várias vezes conta uma vez só, pela chave). `doc_pessoa` (o CPF, ou o código que o
        tribunal põe no lugar dele) só serve para contar pessoas: vira um hash na memória e é jogado fora.
        `fonte` e `modalidade` (posições em FONTES e MODALIDADES) vêm quando o arquivo traz."""
        if pb.CONSORCIO_UG.match(l.unidade):
            self.consorcios += l.pago
            return
        if l.modalidade == "91":
            self.intra += l.pago
            return
        self.empenhado += l.empenhado
        if not l.pago:
            return
        t = tipo_do_credor(l)
        self.linhas += 1
        chave = hash(l.chave) if l.chave else self.linhas
        self.pago += l.pago
        self.pagos.add(chave)
        self.tipos[t] += l.pago
        if fonte is not None:
            self.fontes[fonte] += l.pago
        if t == pb.PESSOA:
            self.pessoas.add(hash(doc_pessoa or l.doc or l.nome))
        elif t == pb.EMPRESA:
            raiz = l.doc[:8]   # filiais da mesma empresa juntas, pela raiz do CNPJ
            e = self.empresas[raiz]
            e[0][l.nome] += 1
            e[1][l.doc] += l.pago
            e[2] += l.pago
            e[3].add(chave)
            if fonte in (EMENDA_UNIAO, EMENDA_ESTADO):
                self.de_emenda[raiz] += l.pago
            if modalidade is not None:
                self.tem_modalidade = True
                self.modalidades[modalidade] += l.pago
                if modalidade in (DISPENSA, INEXIGIVEL):
                    self.sem_licitacao[raiz][modalidade == INEXIGIVEL] += l.pago

    def _lista(self, valores: dict, chave) -> list:
        """[nome, CNPJ, …valores] dos fornecedores com mais dinheiro em `valores` (por raiz do CNPJ)."""
        maiores = sorted(valores.items(), key=lambda kv: -chave(kv[1]))[:pb.MAIORES]
        saida = []
        for raiz, v in maiores:
            e = self.empresas[raiz]
            saida.append([nome_limpo(e[0]), e[1].most_common(1)[0][0], *([round(x) for x in v] if isinstance(v, list) else [round(v)])])
        return saida

    def resumo(self) -> dict:
        empresas = sorted(self.empresas.values(), key=lambda e: -e[2])
        r = {
            "pago": round(self.pago), "empenhado": round(self.empenhado), "n": len(self.pagos),
            "tipos": [round(v) for v in self.tipos], "intra": round(self.intra),
            "pessoas": len(self.pessoas), "empresas": len(self.empresas),
            "credores": [[nome_limpo(e[0]), e[1].most_common(1)[0][0], round(e[2]), len(e[3])] for e in empresas[:pb.MAIORES]],
        }
        if any(self.fontes):
            r["fontes"] = [round(v) for v in self.fontes]
            r["deEmenda"] = self._lista(self.de_emenda, lambda v: v)   # [nome, CNPJ, pago com emenda federal ou estadual]
        if self.tem_modalidade:
            r["modalidades"] = [round(v) for v in self.modalidades]
            r["semLicitacao"] = self._lista(self.sem_licitacao, sum)   # [nome, CNPJ, por dispensa, por inexigibilidade]
        return r


# ---------------------------------------------------------------------------------------- capital (TCM-SP)

# Posição das colunas no CSV do TCM-SP. O cabeçalho vem com os acentos estragados; por isso a carga
# confere estes nomes sem acento (só as letras ASCII) antes de ler.
COLUNAS_TCM = {
    "exercicio": (2, "Exerc"), "sigla": (5, "Sigla da empresa"), "empresa": (6, "Descri"),
    "grupo": (23, "digo do grupo de natureza da desp"), "modalidade": (25, "digo da modalidade de aplica"),
    "elemento": (27, "digo do elemento de desp"), "doc": (36, "CPF_CNPJ"), "nome": (37, "Raz"),
    "empenhado": (38, "Valor do empenho"), "cancelado": (39, "Cancelado"), "pago": (41, "Pago"),
    "fonte": (30, "fonte de rec"),
}


def linhas_tcm(arq):
    # Até 2025 o arquivo vinha em CP850; o de 2025 baixado em dezembro veio em UTF-8, com o cabeçalho cortado no meio
    # dos acentos (ele mesmo não é UTF-8 válido). Vale a codificação que decodificar as linhas de dados sem erro.
    with arq.open("rb") as f:
        inicio = f.read(1 << 20)
    try:
        inicio[inicio.find(b"\n") + 1 : inicio.rfind(b"\n")].decode("utf-8")
        codificacao = "utf-8"
    except UnicodeDecodeError:
        codificacao = "cp850"
    with arq.open(encoding=codificacao, errors="replace", newline="") as f:
        r = csv.reader(f)
        cab = next(r)
        for nome, (i, texto) in COLUNAS_TCM.items():
            if texto not in cab[i]:
                raise SystemExit(f"TCM-SP: a coluna {i} deveria ser {texto!r} e é {cab[i]!r}; o arquivo mudou")
        n = len(cab)
        for l in r:
            if not l:   # o arquivo de 2025 traz linhas em branco
                continue
            # Algumas observações trazem uma vírgula a mais; as colunas usadas vêm antes delas.
            if len(l) < n:
                raise SystemExit(f"TCM-SP: linha com {len(l)} colunas em vez de {n}: {l[:3]}")
            yield l


def resumir_tcm(arq, ano: int) -> tuple[dict, dict]:
    m = Acumulador()
    fora = {"linhas": 0, "outro_ano": 0, "unidades": Counter(), "fontes": Counter()}
    col = {k: i for k, (i, _) in COLUNAS_TCM.items()}
    for l in linhas_tcm(arq):
        fora["linhas"] += 1
        if l[col["exercicio"]] != str(ano):
            fora["outro_ano"] += 1
            continue
        doc = re.sub(r"\D", "", l[col["doc"]])
        pessoa = len(doc) == 11
        # Empenhado como na DCA: o valor do empenho menos o que foi cancelado.
        empenhado = float(l[col["empenhado"]] or 0) - float(l[col["cancelado"]] or 0)
        pago = float(l[col["pago"]] or 0)
        unidade = l[col["empresa"]]
        fora["unidades"][unidade] += pago
        fonte = fonte_tcm(l[col["fonte"]])
        fora["fontes"][(l[col["fonte"]].strip(), FONTES[fonte])] += pago
        m.somar(qlik.Linha(
            chave="", unidade=unidade, doc="" if pessoa else doc.zfill(14), nome=" ".join(l[col["nome"]].split()),
            pessoa_fisica=pessoa, grupo=l[col["grupo"]].strip(), modalidade=l[col["modalidade"]].strip().zfill(2),
            elemento=l[col["elemento"]].strip().zfill(2), empenhado=empenhado, pago=pago,
        ), doc_pessoa=doc if pessoa else "", fonte=fonte)
    return m.resumo(), fora


# ---------------------------------------------------------------------------------------- interior (TCE-SP)

COLUNAS_TCE = ["ano_exercicio", "codigo_municipio_ibge", "ds_orgao", "tp_despesa", "nr_empenho", "tp_identificador_despesa",
               "nr_identificador_despesa", "ds_despesa", "vl_despesa", "ds_elemento",
               "ds_fonte_recurso", "ds_cd_aplicacao_fixo", "ds_modalidade_lic"]
# Fases de cada empenho: o empenhado é o empenho mais os reforços, menos as anulações.
EMPENHADO = {"Empenhado": 1, "Reforço": 1, "Anulação": -1}
PAGO = "Valor Pago"
FASES = {*EMPENHADO, PAGO, "Valor Liquidado"}


def linhas_tce(arq):
    with zipfile.ZipFile(arq) as z:
        nome = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        with z.open(nome) as bruto:
            r = csv.reader(io.TextIOWrapper(bruto, encoding="latin-1", newline=""), delimiter=";")
            cab = next(r)
            if faltam := [k for k in COLUNAS_TCE if k not in cab]:
                raise SystemExit(f"TCE-SP: faltam as colunas {faltam} no arquivo; ele mudou")
            yield {k: cab.index(k) for k in COLUNAS_TCE}, len(cab)
            yield from r


def resumir_tce(arq, ano: int, ibges: set[str]) -> tuple[dict, dict]:
    mun: dict[str, Acumulador] = defaultdict(Acumulador)
    fora = {"linhas": 0, "tortas": 0, "outro_ano": Counter(), "sem_ibge": Counter(), "fases": Counter(), "negativo": Counter(),
            "unidades": Counter(), "identificador": Counter(), "fontes": Counter(), "modalidades": Counter()}
    it = linhas_tce(arq)
    col, n = next(it)
    i_ano, i_ibge, i_orgao, i_fase, i_emp, i_tipo, i_doc, i_nome, i_valor, i_elem, i_fonte, i_aplic, i_mod = (col[k] for k in COLUNAS_TCE)
    for l in it:
        fora["linhas"] += 1
        if len(l) != n:
            fora["tortas"] += 1
            continue
        fase = l[i_fase]
        v = pb.valor(l[i_valor])
        fora["fases"][fase] += v
        if v < 0:
            fora["negativo"][fase] += 1
        if fase not in FASES:
            continue
        if fase == "Valor Liquidado":
            continue
        # "22-2025": o número do empenho traz o ano. Pagamento de empenho de outro ano (restos a pagar) não entra,
        # como no "pago" da prestação de contas ao Tesouro.
        if l[i_ano] != str(ano) or not l[i_emp].strip().endswith(f"-{ano}"):
            fora["outro_ano"][fase] += v
            continue
        ibge = l[i_ibge].strip()
        if ibge not in ibges:
            fora["sem_ibge"][ibge] += v
            continue
        tipo = l[i_tipo]
        pessoa = "FÍSICA" in tipo
        doc = re.sub(r"\D", "", l[i_doc]) if "CNPJ" in tipo else ""
        fora["identificador"][tipo] += 1
        elem = re.sub(r"\D", "", l[i_elem].split(" - ")[0])   # "33903905 - SERVIÇOS…": categoria, grupo, modalidade, elemento, item
        orgao = " ".join(l[i_orgao].split())
        pago = v if fase == PAGO else 0.0
        fonte, modalidade = fonte_tce(l[i_fonte], l[i_aplic]), modalidade_tce(l[i_mod])
        if pago:
            fora["unidades"][orgao.upper()] += pago
            fora["fontes"][(l[i_fonte].strip(), l[i_aplic].strip()[:4], FONTES[fonte])] += pago
            fora["modalidades"][(l[i_mod].strip(), MODALIDADES[modalidade])] += pago
        mun[ibge].somar(qlik.Linha(
            chave=f"{orgao}|{l[i_emp].strip()}", unidade=orgao, doc=doc.zfill(14) if doc else "", nome=" ".join(l[i_nome].split()),
            pessoa_fisica=pessoa, grupo=elem[1:2], modalidade=elem[2:4], elemento=elem[4:6],
            empenhado=EMPENHADO.get(fase, 0) * v, pago=pago,
        ), doc_pessoa=l[i_doc] if pessoa else "", fonte=fonte, modalidade=modalidade)
        if fora["linhas"] % 2_000_000 == 0:
            print(f"  {qlik.br(fora['linhas'])} linhas", flush=True)
    return {ibge: m.resumo() for ibge, m in mun.items()}, fora


# ---------------------------------------------------------------------------------------- carga

ENTRA = ("a prefeitura, a Câmara e, onde existem, as autarquias (como o serviço de água e esgoto), as fundações, "
         "as empresas que dependem do orçamento da prefeitura e o instituto de previdência")
ENTRA_CAPITAL = ("a prefeitura, a Câmara, o Tribunal de Contas do Município, as autarquias (como o Hospital do Servidor), "
                 "as fundações, as empresas que dependem do orçamento da prefeitura (como a COHAB e a SP Urbanismo) "
                 "e os fundos da previdência")


def rodar(ano: int, refazer: bool = False, manter: bool = False) -> None:
    ibges = {str(e["cod_ibge"]) for e in c.baixar_entes() if e["esfera"] == "M" and e["uf"] == "SP"}

    arq_tcm = baixar(URL_TCM.format(ano=ano), PASTA_TCM / f"Empenho{ano}.csv", refazer)
    capital, fora_tcm = resumir_tcm(arq_tcm, ano)
    capital.update(fonte=FONTE_CAPITAL, entra=ENTRA_CAPITAL)
    print(f"capital (TCM-SP): {qlik.br(fora_tcm['linhas'])} empenhos, pago R$ {qlik.br(capital['pago'] / 1e9, 2)} bi"
          f" (mais R$ {qlik.br(capital['intra'] / 1e9, 2)} bi entre unidades)", flush=True)
    if fora_tcm["outro_ano"]:
        print(f"  empenhos de outro ano (fora): {fora_tcm['outro_ano']}")
    print("  fontes (R$ mi):", {f"{k[0]} → {k[1]}": round(v / 1e6) for k, v in fora_tcm["fontes"].most_common()})

    arq_tce = baixar(URL_TCE.format(ano=ano), PASTA_TCE / f"despesas-{ano}.zip", refazer)
    print(f"lendo {arq_tce.name} (o CSV dentro tem uns 15 GB; leva alguns minutos)", flush=True)
    mun, fora = resumir_tce(arq_tce, ano, ibges - {CAPITAL})
    print(f"interior (TCE-SP): {qlik.br(fora['linhas'])} linhas, {len(mun)} municípios, pago R$ "
          f"{qlik.br(sum(m['pago'] for m in mun.values()) / 1e9, 2)} bi")
    print(f"  por fase (R$ bi): { {k: round(v / 1e9, 2) for k, v in fora['fases'].items()} }")
    for chave in ("tortas", "outro_ano", "sem_ibge", "negativo", "identificador"):
        if fora[chave]:
            print(f"  {chave}: {fora[chave] if chave != 'sem_ibge' else dict(fora[chave].most_common(5))}")
    print("  fontes (R$ mi), fonte | aplicação → como entra:")
    for (f, a, classe), v in sorted(fora["fontes"].items(), key=lambda kv: -kv[1])[:60]:
        print(f"    {f} | {a} → {classe}: {round(v / 1e6)}")
    print("  modalidades (R$ mi, todos os credores):", {f"{k[0]} → {k[1]}": round(v / 1e6) for k, v in fora["modalidades"].most_common()})
    consorcios = sum(1 for u in fora["unidades"] if pb.CONSORCIO_UG.match(u))
    print(f"  {len(fora['unidades'])} unidades com pagamento ({consorcios} consórcios, fora do total)")
    if faltam := sorted(ibges - set(mun) - {CAPITAL}):
        print(f"  cidades sem nenhum pagamento no arquivo: {faltam}")

    mun[CAPITAL] = capital
    if sem_nome := qlik.completar_nomes(mun):
        print(f"  {sem_nome} fornecedores sem nome nem no cadastro de CNPJ: aparecem pelo CNPJ")
    destino, referencia = qlik.saida("SP")
    doc = {"fonte": FONTE, "ano": ano, "uf": "SP", "tipos": pb.TIPOS, "entra": ENTRA, "fontes": FONTES,
           "modalidades": MODALIDADES, "mun": dict(sorted(mun.items()))}
    texto = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    for arq in (destino, referencia):
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_text(texto, encoding="utf-8")
    print(f"saída: {destino.relative_to(c.RAIZ)} ({len(mun)} municípios, {len(texto) / 1e3:.0f} KB) e {referencia.relative_to(c.RAIZ)}")
    if not manter:
        arq_tce.unlink()   # 2 GB: o resumo já está guardado (rodar(ano, manter=True) guarda o ZIP para ler de novo)
        print(f"  apagado {arq_tce.relative_to(c.RAIZ)} (2 GB; o resumo já está gravado)")
