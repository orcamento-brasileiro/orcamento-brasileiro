"""Amazonas: os dados abertos do Portal da Transparência Fiscal (sistemas.sefaz.am.gov.br), um CSV por ano, sem login.

A página cifra os parâmetros da consulta com a chave pública que ela mesma publica (public.pem), e o servidor só
responde a pedidos nesse formato. `parametros` faz a mesma conta: o JSON vai em AES-256-CBC, com uma chave sorteada na
hora, e essa chave vai em RSA. O CSV que volta é aberto.
A cidade só aparece no texto do objeto ("Prefeitura Municipal de Tefé", "FMS de Coari").
"""

from __future__ import annotations

import base64
import json
import os
import re
import urllib.parse

from cryptography.hazmat.primitives import padding as enchimento
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .. import emendas_estaduais as ee
from ..cidade_no_texto import cidade_no_texto
from ..politicos import sem_acento

BASE = "https://sistemas.sefaz.am.gov.br/transparencia"
META = {"nome": "Amazonas", "fonte": "Governo do Amazonas, Portal da Transparência Fiscal: emendas parlamentares estaduais, dados abertos",
        "url": BASE + "/dadosabertos/emenda", "pago": True, "pix": True}
NOTA = ("O Amazonas não diz a cidade numa coluna: ela foi tirada do texto de cada emenda. Muitas pagam hospitais, secretarias e "
        "eventos do próprio estado e não citam cidade: essas ficam só no total do estado, fora das páginas das cidades. Uma parte das "
        "emendas é assinada pela bancada de um partido, e não por um deputado.")
APELIDOS: dict[str, str] = {"mayara-cruz-figueiredo-pinheiro-moreira-reis": "Dra Mayara"}
# Nomes de cidade escritos errado no portal, que a regra geral (cidade_no_texto) não pega.
TROCAS = [(r"\bboa vista dos ramos\b", "Boa Vista do Ramos"), (r"\bmunicipal e sa[uú]de\b", "Municipal de Saúde"), (r"\bmunc[ií]pio\b", "município"),
          (r"\bsanta izabel do rio negro\b", "Santa Isabel do Rio Negro"), (r"\bmunic[ií]pio de alvares\b", "município de Alvarães"),
          (r"\bcaapirnga\b", "Caapiranga"), (r"\bs[aã]o (?:de paulo|pulo) de oliven[cç]a\b", "São Paulo de Olivença"),
          (r"\bfundo a fundo a (?=[A-Z])", "fundo a fundo ao município de ")]
AREAS = [("SAUDE", "Saúde"), ("HOSPITAL", "Saúde"), ("PRONTO", "Saúde"), ("POLICLINICA", "Saúde"), ("MATERNIDADE", "Saúde"), ("SPA ", "Saúde"),
         ("ONCOLOGIA", "Saúde"), ("HEMOTERAPIA", "Saúde"), ("CULTURA", "Cultura"), ("AQUICULTURA", "Agricultura"),
         ("ASSISTENCIA SOCIAL", "Assistência social"), ("PROMOCAO SOCIAL", "Assistência social"), ("EDUCACAO", "Educação"),
         ("UNIVERSIDADE", "Educação"), ("DESPORTO E LAZER", "Esporte e lazer"), ("PRODUCAO RURAL", "Agricultura"), ("AGROPECUARI", "Agricultura"),
         ("DESENVOLVIMENTO SUSTENTAVEL", "Agricultura"), ("TURISMO", "Turismo"), ("DESENVOLVIMENTO ECONOMICO", "Desenvolvimento econômico"),
         ("POVOS INDIGENAS", "Direitos da cidadania"), ("DIREITOS", "Direitos da cidadania"), ("POLICIA", "Segurança pública"),
         ("BOMBEIROS", "Segurança pública"), ("SEGURANCA", "Segurança pública"), ("MEIO AMBIENTE", "Meio ambiente"),
         ("ENERGIA", "Energia"), ("SANEAMENTO", "Saneamento"), ("CIDADES", "Urbanismo"), ("DESENVOLVIMENTO URBANO", "Urbanismo"),
         ("PROJETOS ESPECIAIS", "Urbanismo"), ("ALTO RENDIMENTO", "Esporte e lazer"), ("DO INDIO", "Direitos da cidadania"),
         ("INSTITUTO DA MULHER", "Saúde"), ("MEDICINA TROPICAL", "Saúde"), ("MEDICAMENTOS", "Saúde"), ("PROTECAO ANIMAL", "Meio ambiente"),
         ("AMPARO A PESQUISA", "Ciência e tecnologia"), ("INFRAESTRUTURA", "Infraestrutura")]


def parametros(dados: dict, chave_publica: str) -> str:
    """Os parâmetros no formato que a página manda: ek (a chave sorteada, em RSA) e ed (o vetor inicial e o JSON, em AES)."""
    publica = serialization.load_der_public_key(base64.b64decode(chave_publica))
    chave, vetor = os.urandom(32), os.urandom(16)
    p = enchimento.PKCS7(128).padder()
    claro = p.update(json.dumps(dados, separators=(",", ":")).encode()) + p.finalize()
    cifra = Cipher(algorithms.AES(chave), modes.CBC(vetor)).encryptor()
    cifrado = cifra.update(claro) + cifra.finalize()
    return urllib.parse.urlencode({"ek": base64.b64encode(publica.encrypt(chave.hex().encode(), padding.PKCS1v15())).decode(),
                                   "ed": base64.b64encode(vetor + cifrado).decode()})


def area_am(orgao: str) -> str:
    o = sem_acento(orgao or "").upper() + " "
    if "AQUICULTURA" in o:                       # antes de "CULTURA"
        return "Agricultura"
    return next((a for pista, a in AREAS if pista in o), "Administração")


def arrumado(objeto: str) -> str:
    for errado, certo in TROCAS:
        objeto = re.sub(errado, certo, objeto or "", flags=re.I)
    return objeto or ""


def cidade(objeto: str) -> int | None:
    return cidade_no_texto(arrumado(objeto), "AM")


def grupo(objeto: str) -> int | None:
    """Quem recebe só aparece no texto: a prefeitura ou o fundo da cidade, ou uma entidade. Sem essas pistas, não se sabe."""
    t = sem_acento(arrumado(objeto)).upper()
    if re.search(r"\b(PREFEITURA|FUNDO MUNICIPAL|FMS|FMAS|SECRETARIA MUNICIPAL|FUNDO A FUNDO|TRANSFERENCIA ESPECIAL)\b", t):
        return 0
    if re.search(r"\bTERMOS? DE (FOMENTO|COLABORACAO)\b|\b(ASSOCIACAO|OSC|ONG|APAE|LIGA|FEDERACAO|COOPERATIVA)\b", t):
        return 1
    return None


def ler(forcar: bool, ibge_de) -> list[ee.Linha]:
    hoje = ee.dt.date.today().year
    chave_publica, saida = None, []
    for ano in range(ee.PRIMEIRO_ANO, hoje + 1):
        destino = ee.PASTA / "AM" / f"{ano}.csv"
        url = ""
        if forcar or ano >= hoje - 1 or not destino.exists():
            chave_publica = chave_publica or ee.baixar(BASE + "/public.pem", ee.PASTA / "AM" / "public.pem", True).decode()
            url = f"{BASE}/api/dadosabertos/emenda/estadual?{parametros({'exercicio': ano}, chave_publica)}"
        for r in ee.ler_csv(ee.baixar(url, destino, bool(url)), ";"):
            indicado, pago = float(r["vacadastrado"] or 0), float(r["vapago"] or 0)
            if not indicado and not pago:
                continue
            pix = "TRANSFERENCIA ESPECIAL" in sem_acento(r["objeto"]).upper()
            saida.append(ee.Linha("AM", ano, r["autor"], r["tipo"].upper() != "INDIVIDUAL", cidade(r["objeto"]), grupo(r["objeto"]),
                                  "Transferência especial" if pix else area_am(r["orgao"]), pix, indicado, pago, r["numero"], "",
                                  ee.finalidade(r["objeto"])))
    return saida
