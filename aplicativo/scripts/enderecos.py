"""O endereço, o telefone e o CEP dos postos e hospitais, para a pessoa ligar ou ver o caminho:

    python3 scripts/enderecos.py <cnes_estabelecimentos_csv.zip> <unidades.json> <pasta>

O cadastro é o CNES, do Ministério da Saúde (data/raw/datasus/cnes); unidades.json é o arquivo do site com as unidades de cada prefeitura, e só elas entram. Do
telefone, só o fixo e o 0800: o celular do cadastro às vezes é o de quem trabalha lá. O número sem DDD recebe o das outras unidades da mesma cidade. Sai
<pasta>/enderecos.json: {código da unidade: [endereço, telefone, CEP]}.
"""

import csv
import io
import json
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

SEM_NUMERO = re.compile(r"^(S ?/? ?N|SN|0+|-+|\.+|SEM N.*|)$", re.I)


def telefone(texto: str, ddd: str = "") -> str:
    """ "(34) 3239-2511", "3239 2511", "0800 940 1000" → escrito igual em todos; vazio se não for um fixo certo."""
    primeiro = re.split(r"[/,;]| ou | RAMAL| R\.", texto.strip(), maxsplit=1, flags=re.I)[0]
    n = re.sub(r"\D", "", primeiro)
    if re.fullmatch(r"0?800\d{7}", n):
        n = n.zfill(11)
        return f"{n[:4]} {n[4:7]} {n[7:]}"
    n = n.removeprefix("0")
    if len(n) == 8 and ddd:
        n = ddd + n
    if not re.fullmatch(r"[1-9][1-9][2-5]\d{7}", n) or len(set(n[2:])) < 3:   # o fixo começa de 2 a 5; 3333-3333 é preenchimento
        return ""
    return f"({n[:2]}) {n[2:6]}-{n[6:]}"


ABREVIADOS = {"R": "RUA", "AV": "AVENIDA", "AVE": "AVENIDA", "TV": "TRAVESSA", "TRAV": "TRAVESSA", "PC": "PRAÇA", "PCA": "PRAÇA", "PÇA": "PRAÇA", "PRACA": "PRAÇA", "ROD": "RODOVIA", "AL": "ALAMEDA", "EST": "ESTRADA", "ESTR": "ESTRADA"}


def endereco(rua: str, numero: str) -> str:
    rua, numero = re.sub(r"\s+", " ", rua).strip(" ,.-"), numero.strip()
    primeira, _, resto = rua.partition(" ")
    rua = f"{ABREVIADOS.get(primeira.rstrip('.').upper(), primeira)} {resto}".strip()
    if len(rua) < 3:
        return ""
    # Um número com sete algarismos ou mais é o CEP, um telefone ou preenchimento; só com noves (9999), também é preenchimento.
    return rua if SEM_NUMERO.match(numero) or re.fullmatch(r"9{4,}", numero) or len(re.sub(r"\D", "", numero)) > 6 else f"{rua}, {numero}"


def ler(zipado: Path):
    with zipfile.ZipFile(zipado) as z, z.open(next(n for n in z.namelist() if n.endswith(".csv"))) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, "latin-1"), delimiter=";")


def main() -> None:
    zipado, unidades, pasta = map(Path, sys.argv[1:4])
    querem = {str(u[0]).zfill(7) for m in json.loads(unidades.read_text())["mun"].values() for u in m["unidades"]}
    linhas, ddds = {}, defaultdict(Counter)
    for linha in ler(zipado):
        n = re.sub(r"\D", "", linha["NU_TELEFONE"] or "").removeprefix("0")
        if len(n) in (10, 11) and not n.startswith("800"):
            ddds[linha["CO_IBGE"]][n[:2]] += 1
        codigo = linha["CO_CNES"].zfill(7)
        if codigo in querem:
            linhas[codigo] = linha
    r = {}
    for codigo, linha in sorted(linhas.items()):
        comum = ddds[linha["CO_IBGE"]].most_common(1)
        cep = re.sub(r"\D", "", linha["CO_CEP"] or "")
        tudo = [endereco(linha["NO_LOGRADOURO"] or "", linha["NU_ENDERECO"] or ""), telefone(linha["NU_TELEFONE"] or "", comum[0][0] if comum else ""), cep if len(cep) == 8 and int(cep) else ""]
        if any(tudo):
            r[codigo] = tudo
    if len(r) < 0.9 * len(querem):
        raise SystemExit(f"só {len(r)} de {len(querem)} unidades têm endereço no cadastro: o arquivo é outro?")
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "enderecos.json").write_text(json.dumps(r, ensure_ascii=False, separators=(",", ":")))
    print(f"{len(r)} de {len(querem)} unidades; {sum(bool(v[0]) for v in r.values())} com rua, {sum(bool(v[1]) for v in r.values())} com telefone, {sum(bool(v[2]) for v in r.values())} com CEP")


if __name__ == "__main__":
    main()
