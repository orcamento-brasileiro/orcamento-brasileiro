"""Propostas do Fundo Nacional de Saúde: a cidade de destino das emendas de saúde.

    uv run fns                 # baixa o que falta: 27 UFs, 2016–2024, todos os tipos de emenda que o FNS tem em cada ano
    uv run fns --forcar        # baixa tudo de novo
    uv run fns --conferir      # só lê o que já está baixado e mostra o resumo

Para que serve: no Portal da Transparência, o dinheiro de emenda que vai para a saúde pelo repasse
fundo a fundo aparece pago ao "BANCO DO BRASIL SA" (CNPJ 00000000000191), que é o banco pagador,
com sede em Brasília. São R$ 93 bi de 2016 a 2024 — perto de metade de todas as emendas pagas em
vários anos — sem a cidade que recebeu. A partir de 2025 o Portal já registra o fundo municipal.

As planilhas de propostas do FNS trazem, para cada proposta, o fundo de saúde que recebeu, o
município, a entidade, o CNPJ, o parlamentar que indicou e o valor pago. Com elas, `emendas.py` e
`explorador_emendas.py` trocam cada pagamento ao Banco do Brasil pelos municípios de destino,
rateando o valor do Portal (que continua sendo o total) pelo peso de cada destino no FNS.

Fonte: Ministério da Saúde, Fundo Nacional de Saúde, consulta de propostas
(https://consultafns.saude.gov.br/). Um POST para `recursos/proposta/planilha` com
`{"sgUf", "ano", "tpEmenda"}` devolve a planilha daquela UF e ano.

Os tipos: individual, de bancada (a obrigatória e a outra), de comissão e de relator, conforme o FNS
lista para cada ano (`recursos/proposta/tipos-emenda-por-ano`). O apelido do FNS ("RELATOR GERAL",
"BANCADA DO ACRE") bate com o autor do Portal; só o da comissão não bate, e ela vale pelo ano inteiro.

Dois parlamentares com o mesmo nome se separam pelo código do autor (ver HOMONIMOS). O Portal traz o código no
número da emenda; a planilha do FNS não traz, mas o apelido e o partido dizem de quem é cada linha.

Limites conhecidos:
- em 2017, e só nesse ano, a planilha traz no lugar do fundo a entidade privada beneficiada (hospital, Santa Casa, APAE). Aqui
  ela conta como entidade, porque a emenda era para ela. Mas quem recebeu do FNS foi o fundo de saúde, que repassa (Portaria
  GM/MS 788/2017, art. 6º): nas 30 consultadas em 31/12/2026, nenhum pagamento está no nome da entidade, e 49 das 66 propostas
  estão pagas ao fundo da prefeitura. Nos outros anos esse mesmo tipo de emenda só mostra o fundo, e conta como prefeitura;
- o ano da planilha é o ano da proposta, e o do Portal é o do pagamento. Os totais batem de perto
  (individuais: 2023, R$ 10,1 bi no FNS contra R$ 10,0 bi no Portal; 2024, R$ 12,3 bi contra R$ 12,0 bi);
- o que não é saúde (assistência social, sobretudo) não está no FNS e fica como está;
- o pagamento de um ano em que o parlamentar não tem proposta no FNS também fica como está, no Banco do Brasil.

As planilhas ficam em data/raw/fns/propostas-<tipo>/<UF>_<ano>.xlsx. Só os destinos (ano,
parlamentar, fundo e peso) vão para pipeline/referencia/fns-destinos.json.gz, que a publicação automática
usa: ela não baixa as planilhas. Depois de `uv run fns`, commitar essa cópia.
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import unicodedata
import time
import urllib.error
import urllib.request
import warnings
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import openpyxl

from . import cidades as c
from .fontes import CONTEXTO_TLS, USER_AGENT
from .rfb import casador

URL = "https://consultafns.saude.gov.br/recursos/proposta/planilha"
PASTA = c.RAIZ / "data" / "raw" / "fns"
FONTE = "Ministério da Saúde, Fundo Nacional de Saúde: propostas de emenda parlamentar"
BANCO_DO_BRASIL = "00000000000191"
UFS = sorted(c.SIGLAS.values())
ANOS = range(2016, 2025)   # a partir de 2025 o Portal já registra o fundo que recebeu
URL_TIPOS = "https://consultafns.saude.gov.br/recursos/proposta/tipos-emenda-por-ano"
# Os tipos como o FNS chama, a pasta de cada um e o tipo do Portal (tipo_curto em explorador_emendas.py).
TIPOS = {"INDIVIDUAL": ("propostas-individuais", "Individual"), "COMISSAO": ("propostas-comissao", "Comissão"),
         "BANCADA": ("propostas-bancada", "Bancada"), "BANCADA OBRIGATÓRIA": ("propostas-bancada-obrigatoria", "Bancada"),
         "RELATORIA": ("propostas-relatoria", "Relator")}
VAZIA = 4000        # planilha só com o cabeçalho tem cerca de 3,6 kB
TENTATIVAS = 4
AO_MESMO_TEMPO = 3  # o serviço do FNS monta cada planilha na hora; mais do que isso derruba
# (apelido, partido) no FNS → código do autor no Portal, para quem tem o mesmo nome de outro parlamentar com emenda de
# saúde no mesmo ano. De 2016 a 2024 só há este caso (conferido em 31/12/2026): Pedro Chaves, deputado de Goiás (3672) e
# senador de Mato Grosso do Sul (3843). A UF do destino não serve de regra: muita emenda vai para outro estado, como as de
# deputados do Distrito Federal para Goiás e parte das deste senador para São Paulo.
HOMONIMOS = {("pedro chaves", "PMDB"): "3672", ("pedro chaves", "PSC"): "3843", ("pedro chaves senador", "PSC"): "3843"}


def chave(nome: str) -> str:
    """"Dep. João da Silva" → "joao da silva", para casar o apelido do FNS com o autor do Portal."""
    n = unicodedata.normalize("NFKD", str(nome or "")).encode("ascii", "ignore").decode()
    n = re.sub(r"\s+", " ", re.sub(r"[^a-zA-Z ]", " ", n)).strip().lower()
    return re.sub(r"^(dep|sen|deputad[oa]|senador[a]?) ", "", n)


def autor_no_fns(apelido: str, partido: str) -> str:
    """O autor de uma linha da planilha: o apelido em chave() ou, para quem tem homônimo, o código do autor no Portal."""
    k = chave(apelido)
    codigo = HOMONIMOS.get((k, str(partido or "").strip().upper()))
    if not codigo and any(k == nome for nome, _ in HOMONIMOS):
        raise SystemExit(f"parei: o FNS traz {apelido!r} com o partido {partido!r}, e há mais de um parlamentar com este nome: "
                         "dizer em HOMONIMOS (fns.py) de quem é")
    return codigo or k


def autor_no_portal(autor: str, emenda: str) -> str:
    """O mesmo autor num pagamento do Portal. O código são os dígitos 5 a 8 do número da emenda; ele vale mais que o nome,
    porque o Portal também escreve o senador como "Pedro Chaves dos Santos Filho"."""
    codigo = emenda[4:8] if re.fullmatch(r"\d{12}", emenda or "") else ""
    return codigo if codigo in HOMONIMOS.values() else chave(autor)


def reais(x) -> float:
    if isinstance(x, (int, float)):
        return float(x or 0)
    t = str(x or "").replace("R$", "").strip()
    return float(t.replace(".", "").replace(",", ".") or 0)


def arquivo(tipo: str, uf: str, ano: int) -> Path:
    return PASTA / TIPOS[tipo][0] / f"{uf}_{ano}.xlsx"


def pedidos_baixados() -> list[tuple[str, str, int]]:
    """As planilhas que já estão em data/raw/fns, na ordem de TIPOS, ano e UF."""
    return [(t, uf, a) for t in TIPOS for a in ANOS for uf in UFS if arquivo(t, uf, a).exists()]


def tipos_do_ano(ano: int) -> list[str]:
    """Os tipos de emenda que o FNS tem naquele ano (a mesma consulta que a página dele faz)."""
    req = urllib.request.Request(f"{URL_TIPOS}?ano={ano}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120, context=CONTEXTO_TLS) as resp:
        return [t for t in json.load(resp)["resultado"] if t in TIPOS]


def baixar_um(tipo: str, uf: str, ano: int, forcar: bool) -> str:
    alvo = arquivo(tipo, uf, ano)
    if alvo.exists() and alvo.stat().st_size > 0 and not forcar:
        return ""
    alvo.parent.mkdir(parents=True, exist_ok=True)
    corpo = json.dumps({"sgUf": uf, "ano": str(ano), "tpEmenda": tipo}).encode()
    req = urllib.request.Request(URL, data=corpo, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
    for tentativa in range(TENTATIVAS):
        try:
            with urllib.request.urlopen(req, timeout=1800, context=CONTEXTO_TLS) as resp:
                dados = resp.read()
            break
        except (urllib.error.URLError, OSError) as erro:   # o FNS derruba conexões de vez em quando
            if tentativa == TENTATIVAS - 1:
                return f"{tipo} {uf} {ano}: falhou ({erro}); rode de novo para tentar só as que faltam"
            time.sleep(30 * (tentativa + 1))
    parcial = alvo.with_suffix(".parte")
    parcial.write_bytes(dados)
    parcial.replace(alvo)
    return f"{tipo} {uf} {ano}: {len(dados) / 1000:.0f} kB" + ("  (vazia)" if len(dados) < VAZIA else "")


def baixar(forcar: bool = False) -> None:
    pedidos = [(t, uf, a) for a in ANOS for t in tipos_do_ano(a) for uf in UFS]
    print(f"{len(pedidos)} planilhas no FNS ({len(pedidos) - len(pedidos_baixados())} a baixar)", flush=True)
    with ThreadPoolExecutor(max_workers=AO_MESMO_TEMPO) as pool:
        for linha in pool.map(lambda p: baixar_um(*p, forcar), pedidos):
            if linha:
                print(linha, flush=True)


@dataclass(frozen=True, slots=True)
class Parte:
    """Um destino de uma emenda de saúde, com a fatia que lhe cabe."""
    ibge: str
    uf: str
    municipio: str
    entidade: str
    cnpj: str
    natureza: str   # escrita como a do Portal, para `grupo()` classificar igual
    fracao: float


def _linhas_da_planilha(caminho: Path):
    # A planilha do FNS vem sem estilo padrão; o aviso do openpyxl repetido 270 vezes não ajuda ninguém.
    warnings.filterwarnings("ignore", message="Workbook contains no default style", module="openpyxl")
    livro = openpyxl.load_workbook(caminho, read_only=True, data_only=True)
    aba = livro.active
    aba.reset_dimensions()   # a planilha do FNS declara um tamanho errado; sem isso vem vazia
    linhas = aba.iter_rows(values_only=True)
    try:
        cabecalho = [re.sub(r"\W+", "_", chave(x)) for x in next(linhas)]
    except StopIteration:
        return
    for valores in linhas:
        yield dict(zip(cabecalho, valores))
    livro.close()


MUNICIPAL, ESTADUAL = "Fundo Público da Administração Municipal", "Fundo Público da Administração Estadual"
ENTIDADE = "Entidade Privada sem Fins Lucrativos"
# Quando o nome engana, vale o CNPJ. O "FUNDO ESPECIAL DE SAUDE", em Campo Grande, é do governo de Mato Grosso do Sul, e a
# APAE "DO MUNICIPIO DE ARAPIRACA" não é da prefeitura: é assim que o Portal registra os dois. Com eles, a regra do nome dá o
# mesmo que a natureza jurídica do Portal nos 5.985 CNPJs das planilhas que ele também traz (31/12/2026).
NATUREZA_DO_CNPJ = {"03517102000177": ESTADUAL, "16739798000128": ENTIDADE}


def _natureza(entidade: str, cnpj: str = "") -> str:
    """De quem é: da prefeitura, do governo do estado ou, em 2017, de uma entidade privada."""
    if cnpj in NATUREZA_DO_CNPJ:
        return NATUREZA_DO_CNPJ[cnpj]
    e = chave(entidade)
    if "estadual" in e or "estado" in e or "distrito federal" in e:
        return ESTADUAL
    return MUNICIPAL if re.search(r"fundo|munic|prefeitura|\bfms\b", e) else ENTIDADE


class Divisor:
    """Para cada (ano, tipo de emenda, parlamentar), os destinos do FNS e o peso de cada um. A natureza é posta de novo aqui,
    por onde passa também a cópia de referência, que pode ter sido gravada com uma regra antiga."""

    def __init__(self, pesos, sem_ibge: float, total: float):
        self._partes: dict[tuple, list[Parte]] = {}
        self.sem_ibge = sem_ibge
        self.total = total
        for chave_, destinos in pesos.items():
            destinos = {(*d[:5], _natureza(d[3], d[4])): v for d, v in destinos.items()}
            soma = sum(destinos.values())
            if soma <= 0:
                continue
            self._partes[chave_] = [Parte(*d, v / soma) for d, v in sorted(destinos.items(), key=lambda x: -x[1])]

    def partes(self, ano: int, tipo: str, autor: str, emenda: str) -> list[Parte] | None:
        """Os destinos de um pagamento do Portal, ou None quando o FNS não tem como dizer. `emenda` é o número da emenda."""
        if tipo == "Comissão":   # o apelido do FNS é o da comissão, não bate com o do Portal: vale o ano inteiro
            return self._partes.get((ano, tipo, ""))
        return self._partes.get((ano, tipo, autor_no_portal(autor, emenda) if tipo == "Individual" else chave(autor)))

    def __bool__(self) -> bool:
        return bool(self._partes)


@dataclass(frozen=True, slots=True)
class Proposta:
    """Uma linha paga das planilhas: a parte de um parlamentar numa proposta."""
    ano: int
    tipo: str        # "Individual" ou "Comissão"
    uf: str
    municipio: str   # como vem na planilha, em maiúsculas
    ibge: str        # "" quando o nome não foi reconhecido
    entidade: str
    cnpj: str
    natureza: str
    objeto: str      # "INCREMENTO PAP", "EQUIPAMENTO", "UBS"…
    autor: str       # o apelido do parlamentar, já em chave(), ou o código de quem tem homônimo
    valor: float     # a parte paga da indicação


def propostas():
    """Cada linha paga das planilhas já baixadas."""
    ibge_de = casador()
    for tipo, uf, ano in pedidos_baixados():
        caminho = arquivo(tipo, uf, ano)
        if not caminho.exists() or caminho.stat().st_size < VAZIA:
            continue
        nosso_tipo = TIPOS[tipo][1]
        for r in _linhas_da_planilha(caminho):
            proposta, pago = reais(r.get("valor_proposta")), reais(r.get("valor_pago"))
            if pago <= 0:
                continue
            indicado = reais(r.get("valor_ind_objeto")) or pago
            v = indicado * (pago / proposta) if proposta > 0 else pago
            if v <= 0:
                continue
            municipio, entidade = str(r.get("municipio") or "").strip(), " ".join(str(r.get("entidade") or "").split())
            cnpj = re.sub(r"\D", "", str(r.get("cnpj") or ""))
            yield Proposta(ano, nosso_tipo, uf, municipio, (ibge_de(municipio, uf) or "") if municipio else "", entidade,
                           cnpj, _natureza(entidade, cnpj),
                           " ".join(str(r.get("tipo") or "").upper().split()), autor_no_fns(r.get("apelido"), r.get("partido")), v)


REFERENCIA = c.RAIZ / "pipeline" / "referencia" / "fns-destinos.json.gz"
NATUREZA = {MUNICIPAL: "M", ESTADUAL: "E", ENTIDADE: "P"}


def _pesos_das_planilhas():
    pesos: dict[tuple, dict[tuple, float]] = defaultdict(lambda: defaultdict(float))
    sem_ibge = total = 0.0
    for p in propostas():
        total += p.valor
        if not p.ibge:
            sem_ibge += p.valor
            continue
        autor = "" if p.tipo == "Comissão" else p.autor
        pesos[(p.ano, p.tipo, autor)][(p.ibge, p.uf, p.municipio, p.entidade, p.cnpj, p.natureza)] += p.valor
    return pesos, sem_ibge, total


def gravar_referencia(pesos, sem_ibge: float, total: float) -> None:
    """Só os destinos, em pipeline/referencia/: a publicação automática não baixa as planilhas do FNS.
    Cada fundo aparece uma vez em "fundos"; cada ano, tipo e parlamentar lista [índice do fundo, R$]."""
    fundos = sorted({d for ds in pesos.values() for d in ds})
    indice = {d: i for i, d in enumerate(fundos)}
    doc = {"fonte": FONTE, "sem_ibge": round(sem_ibge), "total": round(total),
           "fundos": [[*d[:5], NATUREZA[d[5]]] for d in fundos],
           "destinos": {f"{ano}|{tipo}|{autor}": [[indice[d], round(v)] for d, v in sorted(ds.items())]
                        for (ano, tipo, autor), ds in sorted(pesos.items())}}
    texto = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    REFERENCIA.write_bytes(gzip.compress(texto, mtime=0))   # mtime fixo: o arquivo só muda quando o dado muda


def _pesos_da_referencia():
    doc = json.loads(gzip.decompress(REFERENCIA.read_bytes()))
    natureza = {v: k for k, v in NATUREZA.items()}
    fundos = [(*f[:5], natureza[f[5]]) for f in doc["fundos"]]
    pesos = {}
    for k, ds in doc["destinos"].items():
        ano, tipo, autor = k.split("|", 2)
        pesos[(int(ano), tipo, autor)] = {fundos[i]: v for i, v in ds}
    return pesos, doc["sem_ibge"], doc["total"]


def tem_planilhas() -> bool:
    return bool(pedidos_baixados())


def ler() -> Divisor:
    """O divisor: das planilhas baixadas, quando há; senão, da cópia de referência (publicação automática)."""
    if tem_planilhas():
        return Divisor(*_pesos_das_planilhas())
    if REFERENCIA.exists():
        return Divisor(*_pesos_da_referencia())
    return Divisor({}, 0.0, 0.0)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--forcar", action="store_true", help="baixa de novo as planilhas já salvas")
    p.add_argument("--conferir", action="store_true", help="não baixa nada; só lê o que já está em data/raw/fns")
    a = p.parse_args()
    if not a.conferir:
        baixar(a.forcar)
    pesos, sem_ibge, total = _pesos_das_planilhas()
    gravar_referencia(pesos, sem_ibge, total)
    print(f"{len(pesos)} combinações de ano, tipo e parlamentar; R$ {total / 1e9:.1f} bi nas planilhas; "
          f"R$ {sem_ibge / 1e6:.0f} mi sem cidade reconhecida")
    print(f"planilhas em {PASTA.relative_to(c.RAIZ)}; destinos em {REFERENCIA.relative_to(c.RAIZ)} "
          f"({REFERENCIA.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
