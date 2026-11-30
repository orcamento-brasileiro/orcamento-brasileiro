"""Propostas do Fundo Nacional de Saúde: a cidade de destino das emendas de saúde.

    uv run fns                 # baixa o que falta (27 UFs, 2016–2024 individuais; 2024 também de comissão)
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

Limites conhecidos:
- só há planilha de emenda individual (2016 em diante) e de comissão (2024). As de bancada voltam
  vazias, então o que foi pago ao Banco do Brasil por bancada continua aparecendo em Brasília;
- o ano da planilha é o ano da proposta, e o do Portal é o do pagamento. Os totais batem de perto
  (2023: R$ 10,1 bi no FNS contra R$ 10,0 bi no Portal; 2024: R$ 12,3 bi contra R$ 12,0 bi);
- o que não é saúde (assistência social, sobretudo) não está no FNS e fica como está.

As planilhas ficam em data/raw/fns/<tipo>/<UF>_<ano>.xlsx.
"""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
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
ANOS_INDIVIDUAL = range(2016, 2025)
ANOS_COMISSAO = (2024,)
PEDIDOS = [("INDIVIDUAL", uf, ano) for ano in ANOS_INDIVIDUAL for uf in UFS] + \
          [("COMISSAO", uf, ano) for ano in ANOS_COMISSAO for uf in UFS]
VAZIA = 4000        # planilha só com o cabeçalho tem cerca de 3,6 kB
AO_MESMO_TEMPO = 3  # o serviço do FNS monta cada planilha na hora; mais do que isso derruba


def chave(nome: str) -> str:
    """"Dep. João da Silva" → "joao da silva", para casar o apelido do FNS com o autor do Portal."""
    n = unicodedata.normalize("NFKD", str(nome or "")).encode("ascii", "ignore").decode()
    n = re.sub(r"\s+", " ", re.sub(r"[^a-zA-Z ]", " ", n)).strip().lower()
    return re.sub(r"^(dep|sen|deputad[oa]|senador[a]?) ", "", n)


def reais(x) -> float:
    if isinstance(x, (int, float)):
        return float(x or 0)
    t = str(x or "").replace("R$", "").strip()
    return float(t.replace(".", "").replace(",", ".") or 0)


PASTAS = {"INDIVIDUAL": "propostas-individuais", "COMISSAO": "propostas-comissao"}


def arquivo(tipo: str, uf: str, ano: int) -> Path:
    return PASTA / PASTAS[tipo] / f"{uf}_{ano}.xlsx"


def baixar_um(tipo: str, uf: str, ano: int, forcar: bool) -> str:
    alvo = arquivo(tipo, uf, ano)
    if alvo.exists() and alvo.stat().st_size > 0 and not forcar:
        return ""
    alvo.parent.mkdir(parents=True, exist_ok=True)
    corpo = json.dumps({"sgUf": uf, "ano": str(ano), "tpEmenda": tipo}).encode()
    req = urllib.request.Request(URL, data=corpo, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=1800, context=CONTEXTO_TLS) as resp:
        dados = resp.read()
    parcial = alvo.with_suffix(".parte")
    parcial.write_bytes(dados)
    parcial.replace(alvo)
    return f"{tipo} {uf} {ano}: {len(dados) / 1000:.0f} kB" + ("  (vazia)" if len(dados) < VAZIA else "")


def baixar(forcar: bool = False) -> None:
    with ThreadPoolExecutor(max_workers=AO_MESMO_TEMPO) as pool:
        for linha in pool.map(lambda p: baixar_um(*p, forcar), PEDIDOS):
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


def _natureza(entidade: str) -> str:
    """O nome do fundo diz se quem recebeu foi a prefeitura ou o governo do estado."""
    e = chave(entidade)
    if "estadual" in e or "estado" in e or "distrito federal" in e:
        return "Fundo Público da Administração Estadual"
    return "Fundo Público da Administração Municipal"


class Divisor:
    """Para cada (ano, tipo de emenda, parlamentar), os destinos do FNS e o peso de cada um."""

    def __init__(self, pesos, sem_ibge: float, total: float):
        self._partes: dict[tuple, list[Parte]] = {}
        self.sem_ibge = sem_ibge
        self.total = total
        for chave_, destinos in pesos.items():
            soma = sum(destinos.values())
            if soma <= 0:
                continue
            self._partes[chave_] = [Parte(*d, v / soma) for d, v in sorted(destinos.items(), key=lambda x: -x[1])]

    def partes(self, ano: int, tipo: str, autor: str) -> list[Parte] | None:
        """Os destinos de um pagamento do Portal, ou None quando o FNS não tem como dizer."""
        if tipo == "Comissão":   # o apelido do FNS é o da comissão, não bate com o do Portal: vale o ano inteiro
            return self._partes.get((ano, tipo, ""))
        return self._partes.get((ano, tipo, chave(autor)))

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
    autor: str       # o apelido do parlamentar, já em chave()
    valor: float     # a parte paga da indicação


def propostas():
    """Cada linha paga das planilhas já baixadas."""
    ibge_de = casador()
    for tipo, uf, ano in PEDIDOS:
        caminho = arquivo(tipo, uf, ano)
        if not caminho.exists() or caminho.stat().st_size < VAZIA:
            continue
        nosso_tipo = "Individual" if tipo == "INDIVIDUAL" else "Comissão"
        for r in _linhas_da_planilha(caminho):
            proposta, pago = reais(r.get("valor_proposta")), reais(r.get("valor_pago"))
            if pago <= 0:
                continue
            indicado = reais(r.get("valor_ind_objeto")) or pago
            v = indicado * (pago / proposta) if proposta > 0 else pago
            if v <= 0:
                continue
            municipio, entidade = str(r.get("municipio") or "").strip(), " ".join(str(r.get("entidade") or "").split())
            yield Proposta(ano, nosso_tipo, uf, municipio, (ibge_de(municipio, uf) or "") if municipio else "", entidade,
                           re.sub(r"\D", "", str(r.get("cnpj") or "")), _natureza(entidade),
                           " ".join(str(r.get("tipo") or "").upper().split()), chave(r.get("apelido")), v)


def ler() -> Divisor:
    """Lê as planilhas já baixadas e monta o divisor."""
    pesos: dict[tuple, dict[tuple, float]] = defaultdict(lambda: defaultdict(float))
    sem_ibge = total = 0.0
    for p in propostas():
        total += p.valor
        if not p.ibge:
            sem_ibge += p.valor
            continue
        autor = "" if p.tipo == "Comissão" else p.autor
        pesos[(p.ano, p.tipo, autor)][(p.ibge, p.uf, p.municipio, p.entidade, p.cnpj, p.natureza)] += p.valor
    return Divisor(pesos, sem_ibge, total)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--forcar", action="store_true", help="baixa de novo as planilhas já salvas")
    p.add_argument("--conferir", action="store_true", help="não baixa nada; só lê o que já está em data/raw/fns")
    a = p.parse_args()
    if not a.conferir:
        baixar(a.forcar)
    d = ler()
    print(f"{len(d._partes)} combinações de ano, tipo e parlamentar; R$ {d.total / 1e9:.1f} bi nas planilhas; "
          f"R$ {d.sem_ibge / 1e6:.0f} mi sem cidade reconhecida")
    print(f"planilhas em {PASTA.relative_to(c.RAIZ)}")


if __name__ == "__main__":
    main()
