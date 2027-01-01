"""Para quem as prefeituras de Mato Grosso pagaram: o Radar Despesa do TCE-MT (painel Qlik Sense).

    uv run pagamentos --uf MT                                # as 142 prefeituras, 2025
    uv run pagamentos --uf MT --municipio "Chapada dos Guimarães"   # uma cidade (junta-se às que já estão no arquivo)

O Tribunal de Contas de Mato Grosso publica os empenhos das prefeituras no painel público "Radar Despesa"
(https://radardespesa.tce.mt.gov.br/), um app do Qlik Sense em qapradar.tce.mt.gov.br. A leitura direta do Qlik
dá 403: o servidor só aceita a conexão vinda da página do Radar, que tem um filtro anti-robô (F5/TSPD). O
coletor abre a página num Chromium local (Playwright, grupo opcional `atende`), pede o token CSRF de dentro da
página e usa o token e o cookie da sessão para abrir o websocket do Engine.

A tabela Fato traz, por lançamento, o município, a unidade (prefeitura, Câmara, fundos, autarquias e instituto de
previdência), o credor (Cadastro Geral), o número do empenho, a natureza/elemento/modalidade da despesa, os valores
empenhado/liquidado/pago, a fonte do recurso e a destinação do recurso. O credor `Cadastro Geral CNPJ/CPF` traz o CPF
inteiro de pessoa física: o CPF nunca é gravado; só o `Cadastro Geral Nome RFB` é usado para empresas, e pessoa
física sai apenas no total e na contagem (um hash na memória). Não há número nem autor de emenda: a emenda aparece
pelos códigos estruturados de `Destinação Recurso (Detalhamento)` e, na falta deles, pela fonte 706/710.

Daí em diante, as mesmas regras da Paraíba (pagamentos.py) e de São Paulo (pagamentos_sp.py): só o pago conta;
operações entre unidades do município (modalidade 91) e consórcios ficam fora do total; folha, previdência, dívida
e bancos e outros órgãos públicos à parte dos fornecedores; pessoas físicas sem nome e sem CPF.

Saída em site/public/data/indicadores/pagamentos-mt.json, com cópia em pipeline/referencia/pagamentos-mt.json,
no formato de SP (fontes e deEmenda).
"""

from __future__ import annotations

import itertools
import json
import re
import secrets
import time
from collections import Counter, defaultdict

from . import cidades as c
from . import fonte_recurso as fr
from . import pagamentos as pb
from . import pagamentos_qlik as pq
from . import pagamentos_saida as saida
from . import pagamentos_sp as sp
from . import qlik as engine
from .cpf import conferir_json
from .qlik import ErroQlik

RADAR = "https://radardespesa.tce.mt.gov.br/"
HOST = "qapradar.tce.mt.gov.br"
APP = "d85663bc-8886-40ef-b0f3-517e4f5bc231"
PREFIXO_APP = "/radar-despesa/app/"
CSRF = "https://qapradar.tce.mt.gov.br/radar-despesa/qps/csrftoken?xrfkey={xrf}"
COOKIE = "X-Qlik-Session-Radar-Despesa"
CAMPO_ANO = "Exercício"
CAMPO_OFSS = "Orçamento Fiscal e da Seguridade Social – OFSS"
FONTE = "Tribunal de Contas do Estado de Mato Grosso (TCE-MT), painel Radar Despesa (Qlik Sense)"
PASTA = c.RAIZ / "data" / "raw" / "tce-mt"
ENTRA = ("a prefeitura, a Câmara, os fundos, as autarquias, as fundações e o instituto de previdência; "
         "consórcios de municípios ficam de fora")

MODELO = {
    "Fato": ["_Fonte", "_CgcIdentificacao", "_DESTREC_CODIGO", "_Empenho", "_Orgão", CAMPO_ANO, "Valor Empenhado", "Valor Pago"],
    "Entidade": ["Município", CAMPO_OFSS],
    "Cadastro Geral": ["Cadastro Geral CNPJ/CPF", "Cadastro Geral Nome RFB"],
    "Fonte": ["Código Fonte", "Fonte"],
    "Destinação Recurso": ["Código Destinação Recurso (Detalhamento)", "Destinação Recurso (Detalhamento)"],
    "Natureza Despesa": ["Código Natureza Despesa"],
    "Elemento Despesa": ["Código Elemento Despesa"],
    "Modalidade Aplicação": ["Código Modalidade Aplicação"],
    "Orgão": ["Orgão"],
}

DIMENSOES = [
    "Município",
    "Cadastro Geral Nome RFB",
    "Cadastro Geral CNPJ/CPF",
    "Código Fonte",
    "Código Destinação Recurso (Detalhamento)",
    "Código Natureza Despesa",
    "Código Elemento Despesa",
    "Código Modalidade Aplicação",
    "Orgão",
]
MEDIDAS = [
    "Sum([Valor Pago])",
    "Sum([Valor Empenhado])",
    "Count(DISTINCT If([Valor Pago]>0, [_Empenho]))",
]

NOMES_MT = {
    "CONQUISTA DOESTE": "CONQUISTA D OESTE",
    "FIGUEIROPOLIS DOESTE": "FIGUEIROPOLIS D OESTE",
    "GLORIA DOESTE": "GLORIA D OESTE",
    "LAMBARI DOESTE": "LAMBARI D OESTE",
    "MIRASSOL DOESTE": "MIRASSOL D OESTE",
    "SANTO ANTONIO DE LEVERGER": "SANTO ANTONIO DO LEVERGER",
}

DEST_UNIAO = {"3110000", "3120000", "3130000", "3110800", "3120800", "70000", "71000", "72000", "73000"}
DEST_ESTADO = {"3210000", "3220000"}
DEST_MUNICIPAL = {"1001750", "1002750", "1001111", "1002111", "1001112", "1002112", "750"}

# O nome do microempreendedor antigo termina com o CPF da pessoa, e o painel corta alguns nomes no meio do número
# ("FULANA DE TAL 12345678"): é uma pessoa, e o pedaço do CPF não pode sair. A raiz do próprio CNPJ no fim do nome não conta.
FIM_NUMERICO = re.compile(r"\s(\d[\d.\s/-]*\d)\W*$")

FONTES_VISTAS: Counter = Counter()
_LISTA = itertools.count(1)
JS_CSRF = """async (xrf) => {
  const r = await fetch('https://qapradar.tce.mt.gov.br/radar-despesa/qps/csrftoken?xrfkey=' + xrf, {credentials: 'include'});
  return {status: r.status, token: r.headers.get('qlik-csrf-token')};
}"""


def normalizar_codigo(codigo) -> str:
    d = re.sub(r"\D", "", str(codigo or ""))
    return d.lstrip("0") or ""


def classe_destinacao(codigo="", descricao="") -> int | None:
    c = normalizar_codigo(codigo)
    if c in DEST_UNIAO:
        return fr.EMENDA_UNIAO
    if c in DEST_ESTADO:
        return fr.EMENDA_ESTADO
    if c in DEST_MUNICIPAL:
        return fr.EMENDA_VEREADOR
    k = fr._chave(descricao) if descricao else ""
    if "EMENDA" in k and "CONSTITUCIONA" not in k:
        if "MUNICIP" in k:
            return fr.EMENDA_VEREADOR
        if "ESTAD" in k:
            return fr.EMENDA_ESTADO
        if "UNIAO" in k or "FEDERAL" in k:
            return fr.EMENDA_UNIAO
    return None


def classe_fonte(codigo_fonte="", descricao_fonte="", codigo_dest="", descricao_dest="") -> int:
    emenda = classe_destinacao(codigo_dest, descricao_dest)
    if emenda is not None:
        return emenda
    return fr.classe(str(codigo_fonte or ""), "", descricao_fonte or "")


def _desc(mapa: dict, codigo) -> str:
    if not codigo:
        return ""
    c = str(codigo).strip()
    return mapa.get(c) or mapa.get(normalizar_codigo(c)) or ""


def cpf_cortado(nome: str, doc: str) -> bool:
    """O nome termina com 5 a 10 números que não são o começo do CNPJ da empresa. O CPF inteiro, de 11, é de CPF_NO_NOME."""
    m = FIM_NUMERICO.search(nome)
    d = re.sub(r"\D", "", m[1]) if m else ""
    return 5 <= len(d) <= 10 and not doc.startswith(d)


def _credor(nome_bruto, doc_bruto) -> tuple[str, bool | None, str, str]:
    nome = " ".join((nome_bruto or "").split())
    if fr._chave(nome) in ("NAO CONSTA", "NAO INFORMADO"):
        nome = ""
    digits = re.sub(r"\D", "", str(doc_bruto or ""))
    if len(digits) == 11:
        return "", True, "", digits
    if len(digits) == 14:
        if cpf_cortado(nome, digits):
            return "", True, "", digits
        return digits, False, nome, ""
    return digits.zfill(14) if digits else "", None, nome, digits or nome


class Resumo:
    def __init__(self) -> None:
        self.pago = self.empenhado = self.intra = self.consorcios = 0.0
        self.n = 0
        self.tipos = [0.0] * len(pb.TIPOS)
        self.pessoas: set[int] = set()
        self.empresas = defaultdict(lambda: [Counter(), Counter(), 0.0, 0])
        self.fontes = [0.0] * len(fr.FONTES)
        self.de_emenda = defaultdict(float)
        self.linhas = 0

    def somar(self, *, unidade: str, nome: str, doc: str, pessoa_fisica: bool | None, grupo: str,
              modalidade: str, elemento: str, empenhado: float, pago: float, empenhos: int, fonte: int,
              pessoa: str = "") -> None:
        self.linhas += 1
        if pb.CONSORCIO_UG.match(unidade or ""):
            self.consorcios += pago
            return
        if modalidade == "91":
            self.intra += pago
            return
        self.empenhado += empenhado or 0.0
        if not pago:
            return
        linha = pq.Linha(chave="", unidade=unidade or "", doc=doc, nome=nome, pessoa_fisica=pessoa_fisica,
                         grupo=grupo, modalidade=modalidade, elemento=elemento,
                         empenhado=empenhado or 0.0, pago=pago)
        t = sp.tipo_do_credor(linha)
        self.pago += pago
        self.n += int(empenhos or 0)
        self.tipos[t] += pago
        self.fontes[fonte] += pago
        if t == pb.PESSOA:
            self.pessoas.add(hash(pessoa or doc or nome or ""))
        elif t == pb.EMPRESA:
            raiz = (doc or "")[:8]
            e = self.empresas[raiz]
            e[0][nome] += 1
            e[1][doc] += pago
            e[2] += pago
            e[3] += int(empenhos or 0)
            if fonte in fr.EMENDAS:
                self.de_emenda[raiz] += pago

    def fechar(self) -> dict:
        empresas = sorted(self.empresas.values(), key=lambda e: -e[2])
        r = {
            "pago": round(self.pago), "empenhado": round(self.empenhado), "n": self.n,
            "tipos": [round(v) for v in self.tipos], "intra": round(self.intra),
            "pessoas": len(self.pessoas), "empresas": len(self.empresas),
            "credores": [[pq.nome_mais_comum(e[0]), e[1].most_common(1)[0][0], round(e[2]), e[3]]
                         for e in empresas[:pb.MAIORES]],
        }
        if any(self.fontes):
            r["fontes"] = [round(v) for v in self.fontes]
            maiores = sorted(self.de_emenda.items(), key=lambda kv: -kv[1])[:pb.MAIORES]
            r["deEmenda"] = [
                [pq.nome_mais_comum(self.empresas[raiz][0]), self.empresas[raiz][1].most_common(1)[0][0], round(v)]
                for raiz, v in maiores
            ]
        return r


def resumir(linhas, mapa_fontes: dict | None = None, mapa_dest: dict | None = None) -> tuple[dict, Counter]:
    mapa_fontes = mapa_fontes or {}
    mapa_dest = mapa_dest or {}
    r = Resumo()
    fora: Counter = Counter()
    for l in linhas:
        if len(l) != len(DIMENSOES) + len(MEDIDAS):
            raise ValueError(f"linha do Radar com {len(l)} colunas em vez de {len(DIMENSOES) + len(MEDIDAS)}")
        _, nome_br, doc_br, cod_fonte, cod_dest, grupo, elemento, modalidade, orgao, pago, empenhado, empenhos = l
        fora["linhas"] += 1
        doc, pf, nome, pessoa = _credor(nome_br, doc_br)
        cod_f = str(cod_fonte).strip() if cod_fonte is not None else ""
        cod_d = str(cod_dest).strip() if cod_dest is not None else ""
        fonte = classe_fonte(cod_f, _desc(mapa_fontes, cod_f), cod_d, _desc(mapa_dest, cod_d))
        grupo_s = str(grupo or "").strip()
        elem_s = str(elemento or "").strip()
        mod_s = str(modalidade or "").strip()
        elem_s = elem_s.zfill(2) if elem_s else ""
        mod_s = mod_s.zfill(2) if mod_s else ""
        pago = float(pago or 0.0)
        empenhado = float(empenhado or 0.0)
        n_emp = int(empenhos or 0)
        if pago:
            FONTES_VISTAS[(cod_f, cod_d, fr.FONTES[fonte])] += pago
        r.somar(unidade=orgao or "", nome=nome, doc=doc, pessoa_fisica=pf, grupo=grupo_s,
                modalidade=mod_s, elemento=elem_s, empenhado=empenhado, pago=pago, empenhos=n_emp,
                fonte=fonte, pessoa=pessoa)
    fora["consorcios"] = r.consorcios
    return r.fechar(), fora


def _credenciais(tentativas: int = 3) -> tuple[str, str]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise SystemExit("o Radar Despesa de MT exige o grupo opcional `atende` (playwright) e `uv run playwright install chromium`") from e
    for tentativa in range(1, tentativas + 1):
        try:
            with sync_playwright() as pw:
                b = pw.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled"])
                try:
                    ctx = b.new_context(locale="pt-BR")
                    page = ctx.new_page()
                    page.goto(RADAR, wait_until="domcontentloaded", timeout=60_000)
                    cookie = None
                    for _ in range(60):
                        cookie = next((x["value"] for x in ctx.cookies() if x["name"] == COOKIE), None)
                        if cookie:
                            break
                        time.sleep(0.5)
                    if not cookie:
                        raise ErroQlik("o Radar não criou a sessão do Qlik (cookie ausente)")
                    res = page.evaluate(JS_CSRF, secrets.token_hex(8))
                    token = (res or {}).get("token")
                    if not token:
                        raise ErroQlik(f"o Radar não devolveu o token CSRF ({res})")
                    return token, cookie
                finally:
                    b.close()
        except Exception as e:
            if tentativa == tentativas:
                raise
            print(f"  Radar Despesa: falhou ({e}); tentando de novo em {10 * tentativa} s", flush=True)
            time.sleep(10 * tentativa)
    raise AssertionError


def selecionar_lista(s: engine.Sessao, doc: int, campo: str, valores: list) -> None:
    qid = f"mt-lista-{next(_LISTA)}"
    h = s.chamar("CreateSessionObject", doc, {
        "qInfo": {"qId": qid, "qType": "lista"},
        "qListObjectDef": {"qDef": {"qFieldDefs": [campo]},
                           "qInitialDataFetch": [{"qTop": 0, "qLeft": 0, "qWidth": 1, "qHeight": 10_000}]},
    })["qReturn"]["qHandle"]
    try:
        lay = s.chamar("GetLayout", h)["qLayout"]["qListObject"]
        rows = [linha[0] for p in lay["qDataPages"] for linha in p["qMatrix"]]
        alvos = {str(v).strip().upper() for v in valores}
        indices = [r["qElemNumber"] for r in rows if str(r["qText"]).strip().upper() in alvos]
        if len(indices) != len(alvos):
            raise ErroQlik(f"o campo {campo} não tem {valores} (tem {[r['qText'] for r in rows][:30]})")
        r = s.chamar("SelectListObjectValues", h, "/qListObjectDef", indices, False, False)
        if not r.get("qSuccess"):
            raise ErroQlik(f"não consegui selecionar {valores} em {campo}")
    finally:
        s.chamar("DestroySessionObject", doc, qid)


def conectar(token: str, cookie: str, pausa: float) -> engine.Sessao:
    caminho = f"{PREFIXO_APP}{APP}?qlik-csrf-token={token}"
    ws = engine.Websocket.conectar(
        HOST, caminho,
        cabecalhos={"Cookie": f"{COOKIE}={cookie}", "qlik-csrf-token": token},
    )
    return engine.Sessao(HOST, APP, pausa=pausa, ws=ws)


def abrir(ano: int, pausa: float) -> tuple[engine.Sessao, int]:
    token, cookie = _credenciais()
    s = conectar(token, cookie, pausa)
    try:
        doc = s.abrir_doc()
        s.conferir_campos(doc, MODELO)
        selecionar_lista(s, doc, CAMPO_ANO, [str(ano)])
        if s.valores(doc, CAMPO_OFSS) != ["Sim"]:
            raise ErroQlik(f"o filtro OFSS do Radar não está em Sim: {s.valores(doc, CAMPO_OFSS)}")
    except BaseException:
        s.__exit__()
        raise
    return s, doc


def mapas(s: engine.Sessao, doc: int) -> tuple[dict, dict]:
    fontes = {str(cod): (desc or "") for cod, desc, _ in s.ler_tabela(doc, ["Código Fonte", "Fonte"], ["Sum([Valor Pago])"])
              if cod is not None}
    dest = {str(cod): (desc or "") for cod, desc, _ in
            s.ler_tabela(doc, ["Código Destinação Recurso (Detalhamento)", "Destinação Recurso (Detalhamento)"], ["Sum([Valor Pago])"])
            if cod is not None}
    return fontes, dest


def ler_municipio(s: engine.Sessao, doc: int, mapa_fontes: dict, mapa_dest: dict) -> tuple[dict, Counter]:
    return resumir(s.ler_tabela(doc, DIMENSOES, MEDIDAS), mapa_fontes, mapa_dest)


def carregar(ano: int, so: list[str] | None, pausa: float, refazer: bool) -> tuple[dict, list[str]]:
    entes = {str(e["cod_ibge"]): e["ente"] for e in c.baixar_entes() if e["esfera"] == "M" and e["uf"] == "MT"}
    ibge_por_nome = {pb._chave(nome): ibge for ibge, nome in entes.items()}
    if so:
        pedidos = {pb._chave(n) for n in so}
        escolhidos = {ibge: nome for ibge, nome in entes.items() if pb._chave(nome) in pedidos}
        if len(escolhidos) < len(pedidos):
            raise SystemExit(f"município não encontrado no TCE-MT: {sorted(pedidos - {pb._chave(n) for n in escolhidos.values()})}")
    else:
        escolhidos = dict(entes)
    cache_arq = PASTA / f"resumos-{ano}.json"
    cache = json.loads(cache_arq.read_text(encoding="utf-8")) if cache_arq.exists() else {}
    PASTA.mkdir(parents=True, exist_ok=True)
    resultado: dict[str, dict] = {}
    pendentes: list[tuple[str, str]] = []
    for ibge, nome in sorted(escolhidos.items(), key=lambda kv: pb._chave(kv[1])):
        if ibge in cache and not refazer:
            resultado[ibge] = cache[ibge]
        else:
            pendentes.append((ibge, nome))
    print(f"MT {ano}: {len(escolhidos)} municípios ({len(cache)} já lidos antes)", flush=True)
    if not pendentes:
        return resultado, []
    s, doc = abrir(ano, pausa)
    sem_ibge: list[str] = []
    try:
        mapa_fontes, mapa_dest = mapas(s, doc)
        qlik_por_ibge: dict[str, str] = {}
        for qn in s.valores(doc, "Município"):
            ch = NOMES_MT.get(pb._chave(qn), pb._chave(qn))
            ibge = ibge_por_nome.get(ch)
            if ibge:
                qlik_por_ibge[ibge] = qn
        for i, (ibge, nome) in enumerate(pendentes, 1):
            qn = qlik_por_ibge.get(ibge)
            if not qn:
                sem_ibge.append(nome)
                continue
            t0 = time.time()
            for tentativa in range(1, 4):
                try:
                    s.selecionar(doc, "Município", [qn])
                    resumo, fora = ler_municipio(s, doc, mapa_fontes, mapa_dest)
                    break
                except (ErroQlik, OSError) as e:
                    if tentativa == 3:
                        raise
                    print(f"  {nome}: {e}; tentando de novo em {10 * tentativa} s", flush=True)
                    s.__exit__()
                    time.sleep(10 * tentativa)
                    s, doc = abrir(ano, pausa)
                    mapa_fontes, mapa_dest = mapas(s, doc)
            if not resumo["pago"]:
                print(f"  [{i}/{len(pendentes)}] {nome}: nenhum pagamento em {ano}", flush=True)
                continue
            resultado[ibge] = cache[ibge] = resumo
            cache_arq.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            print(f"  [{i}/{len(pendentes)}] {nome}: {pq.br(fora['linhas'])} linhas, {pq.br(resumo['n'])} empenhos, "
                  f"pago R$ {pq.br(resumo['pago'] / 1e6, 1)} mi ({time.time() - t0:.1f} s)", flush=True)
    finally:
        s.__exit__()
    return resultado, sem_ibge


def gravar(ano: int, mun: dict, so: list[str] | None) -> None:
    if sem_nome := pq.completar_nomes(mun):
        print(f"  {sem_nome} fornecedores sem nome nem no cadastro de CNPJ: aparecem pelo CNPJ")
    # O nome completado pelo cadastro também pode ser o de uma pessoa, com o CPF: sai das listas, como em completar_nomes.
    for resumo in mun.values():
        for lista in ("credores", "deEmenda"):
            if lista in resumo:
                resumo[lista] = [credor for credor in resumo[lista] if not cpf_cortado(credor[0], credor[1])]
    saida.conferir_credores("MT", mun)
    destino, referencia = pq.saida("MT")
    if so and referencia.exists():
        antigo = json.loads(referencia.read_text(encoding="utf-8"))
        if antigo.get("ano") == ano:
            mun = {**antigo["mun"], **mun}
    doc = {"fonte": FONTE, "ano": ano, "uf": "MT", "tipos": pb.TIPOS, "entra": ENTRA, "fontes": fr.FONTES,
           "mun": dict(sorted(mun.items()))}
    conferir_json(doc, referencia.name)
    texto = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    for arq in (destino, referencia):
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_text(texto, encoding="utf-8")
    pago = sum(m["pago"] for m in mun.values())
    print(f"MT {ano}: {len(mun)} municípios, pago R$ {pq.br(pago / 1e9, 2)} bi")
    print(f"saída: {destino.relative_to(c.RAIZ)} ({len(texto) / 1e3:.0f} KB) e {referencia.relative_to(c.RAIZ)}")
    saida.conferir("MT", ano, mun)


def rodar(ano: int, so: list[str] | None, pausa: float, refazer: bool = False) -> None:
    FONTES_VISTAS.clear()
    mun, sem_ibge = carregar(ano, so, pausa, refazer)
    if sem_ibge:
        print(f"  sem código do IBGE (ficaram de fora): {sem_ibge}")
    if FONTES_VISTAS:
        fr.imprimir(FONTES_VISTAS)
    gravar(ano, mun, so)
