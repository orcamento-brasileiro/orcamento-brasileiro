"""Emendas Pix: o que cada prefeitura já mostrou que pagou, repasse por repasse, com o link para as notas e os contratos.

    uv run emendas-pix-notas                 # baixa do Transferegov (~7 min), monta os arquivos e a cópia do site
    uv run emendas-pix-notas --versao        # só a data dos dados na fonte (AAAA-MM-DD)
    uv run emendas-pix-notas --montar        # remonta a partir do que já foi baixado
    uv run emendas-pix-notas --sem-baixar    # só copia pipeline/referencia/emendas-pix-notas.json para o site

Na emenda Pix (transferência especial), o dinheiro cai direto na conta da prefeitura, que depois presta contas no
Transferegov: um relatório por repasse, com os pagamentos (quem recebeu, quanto, quando) e os arquivos (nota, contrato,
foto). A IN 93/2024 do TCU pede o relatório até 30 de junho do ano seguinte ao do repasse e, dali em diante, todo ano,
até acabar. Para o que foi pago antes da norma (17/1/2024) e ainda não estava concluído, o primeiro prazo foi 30/6/2025
(art. 8º, na leitura da Nota Conjunta TCU/AGU/CGU/MGI de 8/10/2025). Quem escreve é a prefeitura: é o que ela informou, não
o que foi conferido.

Fonte: API pública do Transferegov (sem login), https://api-publica.transferegov.gestao.gov.br/especiais. Um repasse
é um "plano de ação"; só conta o que foi pago (tem ordem bancária). As quatro situações:
- mostra: há pelo menos um pagamento num relatório (mesmo "em elaboração": a página pública já mostra);
- vazio: há relatório pronto, mas sem nenhum pagamento na lista (ou só o do modelo antigo, que não tinha a lista);
- sem: passou o primeiro prazo e não há relatório pronto;
- prazo: o primeiro prazo ainda não chegou.

CPF: quem recebeu com CPF vira "Pessoa física", sem nome nem número. Dos textos (nome de MEI, descrição do pagamento,
objeto) sai todo CPF antes de gravar qualquer arquivo. Os PDFs das notas não são baixados: ficam no Transferegov.

Saídas:
- data/emendas-pix-notas/: as tabelas como vieram, só com as colunas usadas e sem CPF (brutos do bucket);
- data/publico/emendas-pix-notas/repasses.parquet e pagamentos.parquet: já cruzados (explorador do bucket);
- data/publico/emendas-pix-notas-fichas/<data>/cid/<ibge>.json: a lista inteira de cada cidade (bucket);
- pipeline/referencia/emendas-pix-notas.json: o resumo por cidade, com os maiores repasses (página da cidade).
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import time
import unicodedata
import urllib.error
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import duckdb

from . import cidades as c
from .painel_tcu_emendas import _CPF, Gravador, cnpj_valido, so_digitos, tirar_cpf

API = "https://api-publica.transferegov.gestao.gov.br/especiais"
BRUTOS = c.RAIZ / "data" / "emendas-pix-notas"
PUBLICO = c.RAIZ / "data" / "publico" / "emendas-pix-notas"
FICHAS = c.RAIZ / "data" / "publico" / "emendas-pix-notas-fichas"
REFERENCIA = c.RAIZ / "pipeline" / "referencia" / "emendas-pix-notas.json"
SAIDA = c.RAIZ / "site" / "public" / "data" / "indicadores" / "emendas-pix-notas.json"
URL = "https://dados.orcamentobrasileiro.com.br/file/orcamento-brasileiro-dados/explorador/emendas-pix-notas/fichas"
POR_PAGINA = 200      # o máximo que a API aceita
PARALELO = 4
TOP_COM, TOP_SEM, TOP_QUEM = 5, 3, 3   # na página da cidade: repasses com e sem pagamento, e empresas por repasse
PESSOA = "Pessoa física"
SITUACOES = ("mostra", "vazio", "sem", "prazo")

V, D, I = "VARCHAR", "DOUBLE", "BIGINT"
# tabela → (caminho na API, coluna que identifica a linha, colunas guardadas)
TABELAS: dict[str, tuple[str, str, dict[str, str]]] = {
    "beneficiarios": ("beneficiarios-especiais", "id_beneficiario", {
        "id_beneficiario": I, "uf_beneficiario": V, "nome_beneficiario": V, "cnpj_beneficiario": V}),
    "planos": ("planos-acao-especiais", "id_plano_acao", {
        "id_plano_acao": I, "codigo_plano_acao": V, "ano_plano_acao": I, "situacao_plano_acao": V, "id_beneficiario": I,
        "nome_parlamentar_emenda_plano_acao": V, "numero_emenda_parlamentar_plano_acao": V,
        "codigo_descricao_areas_politicas_publicas_plano_acao": V, "valor_custeio_plano_acao": D, "valor_investimento_plano_acao": D}),
    "executores": ("executores-especiais", "id_executor", {
        "id_executor": I, "id_plano_acao": I, "cnpj_executor": V, "nome_executor": V, "objeto_executor": V,
        "vl_custeio_executor": D, "vl_investimento_executor": D}),
    "relatorios": ("relatorios-gestao-novos-especiais", "id_relatorio_gestao_novo", {
        "id_relatorio_gestao_novo": I, "id_plano_acao": I, "id_executor": I, "data_relatorio_gestao_novo": V,
        "tipo_relatorio_gestao_novo": V, "situacao_relatorio_gestao_novo": V, "valor_executado_relatorio_gestao_novo": D,
        "valor_pendente_relatorio_gestao_novo": D}),
    "relatorios-antigos": ("relatorios-gestao-especiais", "id_relatorio_gestao", {
        "id_relatorio_gestao": I, "id_plano_acao": I, "situacao_relatorio_gestao": V, "valor_executado_relatorio_gestao": D,
        "descritivo_relatorio_gestao": V}),
    "empenhos": ("empenhos-especiais", "id_empenho", {"id_empenho": I, "id_plano_acao": I, "numero_empenho": V}),
    "documentos-habeis": ("documentos-habeis-especiais", "id_dh", {"id_dh": I, "id_empenho": I, "valor_dh": D}),
    "ordens-bancarias": ("ordens-pagamentos-ordens-bancarias-especiais", "id_op_ob", {
        "id_op_ob": I, "id_dh": I, "numero_ordem_bancaria": V, "data_emissao_ob": V}),
    "pagamentos": ("relatorios-gestao-documento-liquidacao-especiais", "id_relatorio_gestao_dl", {
        "id_relatorio_gestao_dl": I, "id_relatorio_gestao_novo": I, "tx_descricao_relatorio_gestao_dl": V,
        "tp_doc_recebedor_relatorio_gestao_dl": V, "tx_identificacao_recebedor_mascarado_relatorio_gestao_dl": V,
        "tx_nome_recebedor_relatorio_gestao_dl": V, "vl_pagamento_relatorio_gestao_dl": D,
        "dt_pagamento_relatorio_gestao_dl": V, "tx_natureza_relatorio_gestao_dl": V}),
}
TEXTOS = {"objeto_executor", "descritivo_relatorio_gestao", "tx_descricao_relatorio_gestao_dl",
          "codigo_descricao_areas_politicas_publicas_plano_acao"}


# ---------------------------------------------------------------- baixar

def pedir(caminho: str) -> dict:
    req = urllib.request.Request(f"{API}/{caminho}", headers={"User-Agent": c.USER_AGENT, "Accept": "application/json"})
    for tentativa in range(7):
        try:
            with urllib.request.urlopen(req, timeout=90, context=c.CONTEXTO_TLS) as r:
                return json.load(r)
        except (OSError, ValueError) as e:   # HTTPError, URLError e tempo esgotado são OSError
            if tentativa == 6 or (isinstance(e, urllib.error.HTTPError) and e.code in (400, 404)):
                raise
            time.sleep(min(60, 2 ** (tentativa + 1)))
    raise AssertionError


def versao() -> str:
    return pedir("data-atualizacao")["data_ultima_atualizacao"][:10]


def cpf_valido(d: str) -> bool:
    if len(d) != 11 or len(set(d)) == 1:
        return False
    return all((sum(int(d[i]) * (n + 1 - i) for i in range(n)) * 10) % 11 % 10 == int(d[n]) for n in (9, 10))


def texto_sem_cpf(s: str | None) -> str:
    """O texto sem CPF: sai o número de 11 dígitos escrito depois de "CPF" ou cujos dígitos verificadores conferem.
    Os outros (número de processo, de nota) ficam."""
    def troca(m: re.Match) -> str:
        return "" if "cpf" in m.group(0).lower() or cpf_valido("".join(m.groups())) else m.group(0)
    return _CPF.sub(troca, s or "").strip()


def limpar(linha: dict) -> dict:
    """A linha da API sem CPF: nada com CPF chega a um arquivo."""
    for k in TEXTOS & linha.keys():
        linha[k] = texto_sem_cpf(linha[k])
    if "tx_nome_recebedor_relatorio_gestao_dl" in linha:
        doc, nome = "tx_identificacao_recebedor_mascarado_relatorio_gestao_dl", "tx_nome_recebedor_relatorio_gestao_dl"
        cnpj = so_digitos(linha[doc])
        if linha["tp_doc_recebedor_relatorio_gestao_dl"] == "CNPJ" and cnpj_valido(cnpj):
            linha[doc], linha[nome] = cnpj, tirar_cpf(linha[nome])[0]
        else:
            linha[doc], linha[nome] = "", PESSOA
    return linha


def baixar() -> str:
    carga = versao()
    shutil.rmtree(BRUTOS, ignore_errors=True)
    BRUTOS.mkdir(parents=True)
    con = duckdb.connect()
    for tabela, (caminho, chave, colunas) in TABELAS.items():
        ini = time.monotonic()
        primeira = pedir(f"{caminho}?tamanho_da_pagina={POR_PAGINA}")
        total, vistos, g = primeira["total_items"], set(), Gravador(BRUTOS, tabela, colunas)
        with ThreadPoolExecutor(PARALELO) as ex:
            resto = ex.map(lambda n: pedir(f"{caminho}?tamanho_da_pagina={POR_PAGINA}&pagina={n}"), range(2, primeira["total_pages"] + 1))
            lidas = 0
            for doc in [primeira, *resto]:
                lidas += len(doc["data"])
                novas = [x for x in doc["data"] if x[chave] not in vistos]   # a fonte repete uma ou outra linha, em sequência
                novas = list({x[chave]: x for x in novas}.values())
                vistos.update(x[chave] for x in novas)
                g(limpar(x) for x in novas)
        # A fonte pode ganhar algumas linhas durante o download; perder linhas, não.
        if lidas < total:
            raise SystemExit(f"{tabela}: vieram {lidas} de {total} linhas; rode de novo")
        g.fechar(con)
        print(f"  {total:,} na fonte, {total - g.n} repetidas, {time.monotonic() - ini:.0f} s".replace(",", "."), flush=True)
    if versao() != carga:
        raise SystemExit(f"a fonte mudou durante o download ({carga} → {versao()}); rode de novo")
    (BRUTOS / "versao.json").write_text(json.dumps({"carga": carga}), encoding="utf-8")
    return carga


# ---------------------------------------------------------------- textos

# O começo que não diz nada: "Contratação de empresa especializada para execução de recapeamento" → "Recapeamento".
_ENCHE = re.compile(
    r"(?i)^(?:\W+|(?:meta|item|objeto|etapa)\s*\d*\s*[:.\-–—)]+\s*|\d{1,2}\s*[.\-–—)]+\s*(?=\D)|"
    r"(?:no valor de )?r\$\s*[\d.,]+\s*[-–—:,]?\s*|[\d./]{8,}(?=\D|$)\s*[-–—]?\s*|"
    r"(?:(?:a|o|os|as|esta|este)\s+)?(?:presentes?\s+)?(?:execu[çc][ãa]o|proposta|projeto|objeto|objetivo|plano|emenda|recursos?|transfer[êe]ncia)"
    r"(?:\s+d[aeo]\s+[^,.;:]{3,45}?|\s+especial)?\s+(?:visam?|prev[êe]|consiste (?:em|n[ao]s?)|t[eê]m (?:por|como) (?:objeto|objetivo|finalidade)|objetiva|"
    r"é|destinam?-se [àa]o?s?)(?=[\s:])\s*:?\s*(?:[ao]s?\s+)?|objeto d[ao] \w+\s*:\s*|"
    r"(?:com |utilizando )?recursos? (?:oriundos?|provenientes?) d[ea] emendas?(?: parlamentar(?:es)?| especial)*\s*[,:]?\s*(?:para\s+)?|"
    r"(?:pelo|sob o|em) regime de empreitada[^,.;]{0,30}? para (?:[ao]\s+)?|"
    r"(?:contrata[çc][ãa]o|contratar) (?:de |d[ao]s? )?(?:uma )?(?:empresas?|pessoas? jur[íi]dicas?)\b(?: de engenharia| do ramo)?"
    r"(?:,? ?(?:especializadas?|habilitadas?)(?: em| na| no)?(?: servi[çc]os de)?(?: engenharia| constru[çc][ãa]o civil)?)?,?\s*(?:para(?:\s+[ao]s?\b)?\s*)?|"
    r"(?:presta[çc][ãa]o|execu[çc][ãa]o|realiza[çc][ãa]o) (?:de |d[ao]s? )(?:obras? de |servi[çc]os? de |obras? e servi[çc]os? de )?)")
# Dali em diante é justificativa: "…, visando atender", ", cujo objetivo é", ". Salientamos que…"
_CORTE = re.compile(
    r"(?i)[,;.]?\s+(?:visando|objetivando|cujo|cuja|com (?:o )?objetivo|com a finalidade|com vistas?|com o intuito|a fim de|"
    r"beneficiando|destinad[ao]s?|para (?:atender|atendimento|suprir|melhor|manuten[çc][ãa]o e presta)|de acordo com|conforme|contemplando|"
    r"no valor de|incluindo|abrangendo|em atendimento|bem como)\b|(?:(?<=\w{4})|(?<=\)))\.(?=\s|[A-ZÀ-Ú])|;|\s*(?<!\d)\d{1,2}\s*[.\-–]\s*(?=[A-ZÀ-Ú])|\s*\bmeta\s+\d|[\s,(-]*\bcnpj\b")
_NA_CIDADE = r"(?i)[,\s]*\b(?:n[oa]|d[oa]|em)\s+(?:(?:sede|per[íi]metro urbano|zona urbana|[áa]rea urbana) d[oa]\s+)?(?:munic[íi]pio|cidade) (?:de |d[oa]s? )?{}\b(?:\s*[-–/,]\s*[A-Z]{{2}}\b)?"
_PEQUENAS = {"de", "da", "do", "das", "dos", "e", "em", "na", "no", "nas", "nos", "com", "para", "a", "o", "ao", "aos", "à", "às", "por", "ou", "as", "os", "um", "uma"}
_LUGAR = {"rua", "ruas", "avenida", "avenidas", "av", "travessa", "travessas", "praça", "bairro", "bairros", "distrito", "povoado", "comunidade",
          "loteamento", "jardim", "vila", "setor", "fazenda", "sítio", "santa", "santo", "são", "conjunto", "assentamento", "linha", "residencial", "rodovia"}
_SIGLAS = {"ubs", "upa", "samu", "apae", "caps", "cras", "creas", "cbuq", "led", "sus", "psf", "esf", "tsd", "pmf", "eta", "ete", "cmei", "emei",
           "emef", "gps", "tv", "uti", "smtt", "ti", "hp", "cv", "suv", "ii", "iii", "iv", "vi", "vii", "viii", "ix", "xi", "bpm", "gcm", "ong", "epi"}
# O que vem depois de "rua" ou "bairro" e não é nome: "ruas do município", "bairro rural".
_COMUNS = {"município", "municipio", "cidade", "sede", "zona", "rural", "urbana", "urbano", "centro", "vias", "ruas", "rua", "diversas", "diversos",
           "bairro", "bairros", "públicas", "públicos", "vicinais", "principal", "pavimentação", "asfáltica", "drenagem", "localidade", "quadra",
           "escola", "industrial", "calçamento", "trecho", "localizada", "localizado", "entre", "até", "sobre", "projetada", "coberta"}


_UFS = "AC|AL|AM|AP|BA|CE|DF|ES|GO|MA|MG|MS|MT|PA|PB|PE|PI|PR|RJ|RN|RO|RR|RS|SC|SE|SP|TO"
# O que não pode ficar pendurado antes das reticências: "… localizado na".
_PENDURADA = "|".join(sorted(_PEQUENAS)) + r"|pel[ao]s?|que|se|ser|sendo|duas|dois|localizad[ao]s?|utilizad[ao]s?|contendo|entre|sobre|qu[ae]l|\W+"


def _sem_acento(s: str) -> str:
    return unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().lower()


def minusculas(s: str, cidade: str) -> str:
    """Um texto todo em maiúsculas em letra normal, guardando siglas, o nome da cidade e o que vem depois de "rua", "bairro"…"""
    palavras, nome, da_cidade = [], False, {_sem_acento(p) for p in cidade.split() if len(p) > 3}
    for p in s.lower().split(" "):
        nua = p.strip(".,;:()\"'/-")
        if nua in _SIGLAS or re.fullmatch(r"[a-z]*\d+[a-z]+\d*|\d+x\d+", nua or "x"):
            p = p.upper() if nua in _SIGLAS else p
        elif nua in _LUGAR:
            nome = True
            if nua in ("santa", "santo", "são"):
                p = p.capitalize()
        elif nua in _COMUNS:
            nome = False
        elif nua in _PEQUENAS:
            if nua in ("com", "para", "em", "no", "na", "nos", "nas", "por"):
                nome = False
        elif nome or _sem_acento(nua) in da_cidade:
            p = p[:1].upper() + p[1:] if p[:1].isalpha() else p
        if p.endswith((".", ";", ")")) and nua not in _LUGAR:   # "av." não fecha a frase
            nome = False
        palavras.append(p)
    return " ".join(palavras)


def titulo(objeto: str | None, cidade: str, limite: int = 88) -> str:
    """O que a prefeitura disse que faria, em uma linha: o começo do objeto, sem o jargão nem a justificativa. Só corta e
    muda a caixa: nenhuma palavra é trocada. Vazio quando não sobra nada."""
    s = re.sub(r"\s+", " ", _CPF.sub("", (objeto or "").replace("\u00a0", " "))).strip()   # nenhum número de 11 dígitos na página
    if len({x for x in s.lower() if x.isalpha()}) < 3:   # "xxxxxxx", "*6"
        return ""
    # "15-Urbanismo / 451-Infraestrutura Urbana 6-Segurança…": a prefeitura colou a área do orçamento.
    if m := re.match(r"\d{1,2}\s*-\s*([^/\d]+?)\s*/\s*\d{3}\s*-\s*([^\d/]+)", s):
        return f"{m.group(1)}: {m.group(2).split(' - ')[0].strip(' -,;').lower()}"[:limite]
    inteiro = s
    for _ in range(4):
        novo = _ENCHE.sub("", s, count=1)
        if novo == s:
            break
        s = novo
    if len(s) < 8:
        s = inteiro
    m = next((m for m in _CORTE.finditer(s) if m.start() >= 14), None)
    if m:
        s = s[:m.start()]
    letras = [x for x in s[:limite] if x.isalpha()]   # só o pedaço que aparece: há texto que começa em maiúsculas e segue normal
    if letras and sum(x.isupper() for x in letras) > 0.6 * len(letras):
        s = minusculas(s, cidade)
    uf_no_fim = rf"(?i)\s*[-–/,(]\s*(?:{_UFS})\)?$"   # "… - PI"
    s = re.sub(uf_no_fim, "", s.strip(" ,;:.-–—/"))
    if cidade:   # a página já é da cidade
        curto = re.sub(_NA_CIDADE.format(re.escape(cidade)), "", s).strip()
        curto = re.sub(rf"(?i)\s*[-–/,]\s*{re.escape(cidade)}\W*$", "", curto)
        if len(curto) >= 14:
            s = curto
    s = re.sub(uf_no_fim, "", s.strip(" ,;:.-–—/"))
    if len(s) > limite:
        s = s[:limite].rsplit(" ", 1)[0]
        while " " in s and re.fullmatch(_PENDURADA, s.rsplit(" ", 1)[-1].lower().strip(",")):
            s = s.rsplit(" ", 1)[0]
        s = s.strip(" ,;:.-–—/(") + "…"
    return s[:1].upper() + s[1:]


# "NF 371", "Nota Fiscal nº 3024", "NFS-e 12", "nota 94", "DANFE 88"
_NOTA = re.compile(r"(?i)(?:\bnotas?\b(?!\s+de\s+(?:empenho|cr[ée]dito|liquida))(?:\s+fisca(?:l|is)\b)?(?:\s+(?:de servi[çc]os?|eletr[ôo]nicas?)\b)*|"
                   r"\bdanfe\b|\bn\.?\s?f\.?(?:[\s-]?s?[\s-]?es?|s)?(?![a-zà-ú]))"
                   r"(?:[\s.:\-–]*(?:n(?:[úu]mero|[.º°ºo]*)?[\s.:º°]*)?(\d[\d./-]*))?")


# "Notas fiscais 12, 13 e 14", "NF 10/11 e 12"
_VARIAS = re.compile(r"(?i)\b(?:notas?(?:\s+fisca(?:l|is))?|nfs?(?:-?e)?)\b[\s.:nº°o]*\d[\d./-]*\s*(?:,|;|\be\b|&)\s*(?:n[º°]\s*)?\d{2,}(?!\d*[/ªºa°])")


def nota(descricao: str | None) -> str | None:
    """O número da nota fiscal citada na descrição do pagamento; "" se cita uma nota sem número, ou várias; None se não cita."""
    if _VARIAS.search(descricao or ""):
        return ""
    achou = None
    for m in _NOTA.finditer(descricao or ""):
        n = re.sub(r"\.(?=\d{3}(?!\d))", "", m.group(1) or "").strip("./-")
        n = re.sub(r"^0+(?=\d)", "", n)
        if n and len(n) <= 9:   # as mais compridas (o ano na frente, 20260000041) não ajudam ninguém a achar a nota
            return n
        achou = ""
    return achou


def rotulo_docs(notas: list[str | None]) -> str:
    """Os pagamentos a uma empresa, contados: "nota 371", "3 notas" (todos citam uma nota numerada) ou "4 pagamentos"."""
    n, distintas = len(notas), {x for x in notas if x}
    if distintas and all(notas):
        return f"nota {next(iter(distintas))}" if len(distintas) == 1 else f"{len(distintas)} notas"
    if n == 1:
        return "1 pagamento" if notas[0] is None else "1 nota"
    return f"{n} pagamentos"


# ---------------------------------------------------------------- montar

def primeiro_prazo(pago_em: str) -> str:
    """30 de junho do ano seguinte; o que é de antes da norma teve até 30/6/2025. Igual a `anoDoPrazo`, no site."""
    return f"{max(int(pago_em[:4]) + 1, 2025)}-06-30"


def situacao(pagamentos: int, novos: list[str], antigos: list[str], pago_em: str, carga: str) -> tuple[str, str]:
    """(situação, motivo) de um repasse. O motivo é o que a página escreve ao lado de quem ainda não mostrou."""
    if pagamentos:
        return "mostra", ""
    if any(s != "Em elaboração" for s in novos):
        return "vazio", "vazio"
    if "DISPONIBILIZADO" in antigos:
        return "vazio", "antigo"
    if carga <= primeiro_prazo(pago_em):
        return "prazo", "prazo"
    return "sem", "elaborando" if novos or antigos else "sem"


def codigos_ibge(beneficiarios: list[tuple]) -> dict[int, tuple[int, str, str]]:
    """id do beneficiário → (código do IBGE, nome, UF), pelo CNPJ no cadastro do SICONFI; se não achar, pelo nome."""
    entes = c.baixar_entes()
    por_cnpj = {so_digitos(e["cnpj"]): e for e in entes if e.get("cnpj")}
    por_nome = {(_sem_acento(e["ente"]), e["uf"]): e for e in entes if e["esfera"] == "M"}
    saida, fora = {}, []
    for i, uf, nome, cnpj in beneficiarios:
        limpo = re.sub(r"^(municipio|prefeitura( municipal)?) d[eoa]s? ", "", _sem_acento(nome))
        e = por_cnpj.get(so_digitos(cnpj)) or por_nome.get((limpo, uf))
        if e:
            saida[i] = (e["cod_ibge"], e["ente"].strip(), e["uf"])
        else:
            fora.append(f"{nome} ({uf})")
    if fora:
        print(f"aviso: {len(fora)} beneficiários sem código do IBGE: {', '.join(fora[:5])}")
    return saida


def ler(tabela: str) -> list[dict]:
    r = duckdb.connect().execute(f"SELECT * FROM '{BRUTOS / (tabela + '.parquet')}'")
    cols = [d[0] for d in r.description]
    return [dict(zip(cols, x, strict=True)) for x in r.fetchall()]


def r0(x: float | None) -> int:
    return int(round(x or 0))


def cruzar(carga: str) -> tuple[list[dict], list[dict]]:
    """Os repasses pagos, com a situação de cada um, e os pagamentos que as prefeituras informaram neles."""
    ibge = codigos_ibge([(b["id_beneficiario"], b["uf_beneficiario"], b["nome_beneficiario"], b["cnpj_beneficiario"]) for b in ler("beneficiarios")])
    empenhos = {e["id_empenho"]: e["id_plano_acao"] for e in ler("empenhos")}
    documentos = {d["id_dh"]: d for d in ler("documentos-habeis")}
    valor, pago_em = defaultdict(float), {}
    pagos = set()
    for o in ler("ordens-bancarias"):
        d = documentos.get(o["id_dh"])
        if not d or not o["data_emissao_ob"]:
            continue
        p = empenhos[d["id_empenho"]]
        if d["id_dh"] not in pagos:
            pagos.add(d["id_dh"])
            valor[p] += d["valor_dh"] or 0
        pago_em[p] = min(pago_em.get(p, "9999"), o["data_emissao_ob"][:10])
    novos, antigos, objetos = defaultdict(list), defaultdict(list), {}
    for r in ler("relatorios"):
        novos[r["id_plano_acao"]].append(r)
    for r in ler("relatorios-antigos"):
        antigos[r["id_plano_acao"]].append(r["situacao_relatorio_gestao"])
    for e in ler("executores"):   # o objeto de quem ficou com a maior parte
        v = (e["vl_custeio_executor"] or 0) + (e["vl_investimento_executor"] or 0)
        if e["id_plano_acao"] not in objetos or v > objetos[e["id_plano_acao"]][0]:
            objetos[e["id_plano_acao"]] = (v, e["objeto_executor"])
    do_relatorio = defaultdict(list)
    for d in ler("pagamentos"):
        do_relatorio[d["id_relatorio_gestao_novo"]].append(d)

    repasses, pagamentos = [], []
    for p in sorted(ler("planos"), key=lambda p: p["id_plano_acao"]):
        i = p["id_plano_acao"]
        if valor[i] < 1 or p["id_beneficiario"] not in ibge:
            continue
        cod, cidade, uf = ibge[p["id_beneficiario"]]
        por_rel = {r["id_relatorio_gestao_novo"]: do_relatorio.get(r["id_relatorio_gestao_novo"], []) for r in novos[i]}
        linhas = [(rel, d) for rel, ds in por_rel.items() for d in ds]
        sit, motivo = situacao(len(linhas), [r["situacao_relatorio_gestao_novo"] for r in novos[i]], antigos[i], pago_em[i], carga)
        # O relatório do link: o único com pagamentos ou, sem pagamentos, o único que há. Com mais de um, a lista deles (0).
        candidatos = [rel for rel, ds in por_rel.items() if ds] or list(por_rel)
        emenda, autor = p["numero_emenda_parlamentar_plano_acao"] or "", (p["nome_parlamentar_emenda_plano_acao"] or "").strip()
        objeto = objetos.get(i, (0, ""))[1] or ""
        repasses.append({
            "ibge": cod, "cidade": cidade, "uf": uf, "repasse": i, "codigo": p["codigo_plano_acao"], "ano": p["ano_plano_acao"],
            "emenda": emenda, "autor": autor, "titulo": titulo(objeto, cidade), "objeto": objeto, "valor": round(valor[i], 2),
            "pago_em": pago_em[i], "situacao": sit, "motivo": motivo, "relatorio": candidatos[0] if len(candidatos) == 1 else 0,
            "informado": round(sum(d["vl_pagamento_relatorio_gestao_dl"] or 0 for _, d in linhas), 2), "pagamentos": len(linhas)})
        for rel, d in linhas:
            descricao = d["tx_descricao_relatorio_gestao_dl"] or ""
            dia = (d["dt_pagamento_relatorio_gestao_dl"] or "")[:10]
            pagamentos.append({
                "ibge": cod, "cidade": cidade, "uf": uf, "repasse": i, "relatorio": rel, "emenda": emenda, "autor": autor,
                "nome": d["tx_nome_recebedor_relatorio_gestao_dl"], "cnpj": d["tx_identificacao_recebedor_mascarado_relatorio_gestao_dl"],
                "valor": round(d["vl_pagamento_relatorio_gestao_dl"] or 0, 2),
                # A prefeitura digita a data: a de antes do repasse mais antigo (2020) ou depois de hoje é erro.
                "data": dia if "2020-01-01" <= dia <= carga else "", "nota": nota(descricao), "descricao": descricao})
    return repasses, pagamentos


def quem_recebeu(linhas: list[dict]) -> list[list]:
    """Por repasse: [nome, CNPJ, valor, "nota 371"], do maior para o menor. As filiais de uma empresa contam juntas, e as
    pessoas físicas ficam numa linha só."""
    grupos = defaultdict(list)
    for d in linhas:
        grupos[d["cnpj"][:8]].append(d)
    itens = [[ds[0]["nome"], ds[0]["cnpj"], r0(sum(d["valor"] for d in ds)), rotulo_docs([d["nota"] for d in ds])] for ds in grupos.values()]
    return sorted(itens, key=lambda x: (-x[2], x[1]))


def montar(carga: str) -> None:
    repasses, pagamentos = cruzar(carga)
    PUBLICO.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    for nome, linhas, tipos in (
        ("repasses", repasses, {"ibge": I, "repasse": I, "ano": I, "valor": D, "relatorio": I, "informado": D, "pagamentos": I}),
        ("pagamentos", pagamentos, {"ibge": I, "repasse": I, "relatorio": I, "valor": D}),
    ):
        g = Gravador(PUBLICO, nome, {k: tipos.get(k, V) for k in linhas[0]})
        g(sorted(linhas, key=lambda x: (x["uf"], x["ibge"], x["repasse"])))
        g.fechar(con)

    do_repasse, da_cidade = defaultdict(list), defaultdict(list)
    for d in pagamentos:
        do_repasse[d["repasse"]].append(d)
    for r in repasses:
        if r["ibge"] > 99:   # estados e DF (2 dígitos) ficam nos Parquets
            da_cidade[r["ibge"]].append(r)
    autores: dict[str, int] = {}
    pasta = FICHAS / carga / "cid"
    shutil.rmtree(FICHAS, ignore_errors=True)
    pasta.mkdir(parents=True)
    cidades = {}
    for ibge, rs in sorted(da_cidade.items()):
        rs.sort(key=lambda r: (-r["valor"], r["repasse"]))
        com, sem = [], []
        for r in rs:
            a = autores.setdefault(r["autor"], len(autores))
            comum = [r["repasse"], r["relatorio"], r["titulo"], a, r["ano"], r0(r["valor"])]
            if r["situacao"] == "mostra":
                quem = quem_recebeu(do_repasse[r["repasse"]])
                com.append([*comum, r0(r["informado"]), int(any(d["nota"] is not None for d in do_repasse[r["repasse"]])), len(quem), quem[:TOP_QUEM]])
            else:
                sem.append([*comum, r["motivo"], r["pago_em"][:7]])
        # Quem ainda está no prazo vem por último.
        sem.sort(key=lambda x: x[6] == "prazo")
        (pasta / f"{ibge}.json").write_text(json.dumps({"com": com, "sem": sem}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        cidades[ibge] = {
            "n": len(rs), "v": r0(sum(r["valor"] for r in rs)),
            # Num repasse, o informado pode passar do recebido (a prefeitura completou): conta até o valor dele.
            "m": r0(sum(max(0.0, min(r["informado"], r["valor"])) for r in rs)),
            "s": [sum(r["situacao"] == s for r in rs) for s in SITUACOES],
            "a": min(int(r["pago_em"][:4]) for r in rs), "q": sorted({x[3] for x in com + sem}),
            "com": com[:TOP_COM], "sem": sem[:TOP_SEM]}
    n = [sum(x["s"][k] for x in cidades.values()) for k in range(4)]
    v, m = sum(x["v"] for x in cidades.values()), sum(x["m"] for x in cidades.values())
    doc = {"carga": carga, "fichas": f"{URL}/{carga}", "autores": list(autores),
           "brasil": {"n": sum(n), "v": v, "m": m, "s": n}, "cidades": cidades}
    REFERENCIA.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tam = sum(f.stat().st_size for f in pasta.glob("*.json")) / 1e6
    print(f"saída: {REFERENCIA.relative_to(c.RAIZ)} ({len(cidades)} cidades; {REFERENCIA.stat().st_size / 1e6:.1f} MB); fichas {tam:.0f} MB")
    print(f"{sum(n)} repasses, R$ {v / 1e9:.2f} bi; pagamento informado de R$ {m / 1e9:.2f} bi ({100 * m / v:.0f} de cada 100): "
          + ", ".join(f"{s} {q}" for s, q in zip(SITUACOES, n, strict=True)))


def copiar() -> None:
    if not REFERENCIA.exists():
        print(f"sem {REFERENCIA.relative_to(c.RAIZ)}: a pergunta fica fora da página da cidade")
        return
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REFERENCIA, SAIDA)
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} (cópia da referência)")


def main() -> None:
    p = argparse.ArgumentParser(prog="emendas-pix-notas", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--versao", action="store_true", help="só mostra a data dos dados na fonte")
    g.add_argument("--montar", action="store_true", help="remonta a partir de data/emendas-pix-notas/, sem baixar")
    g.add_argument("--sem-baixar", action="store_true", help="só copia a referência para o site")
    args = p.parse_args()
    if args.versao:
        print(versao())
        return
    if not args.sem_baixar:
        montar(json.loads((BRUTOS / "versao.json").read_text(encoding="utf-8"))["carga"] if args.montar else baixar())
    copiar()


if __name__ == "__main__":
    main()
