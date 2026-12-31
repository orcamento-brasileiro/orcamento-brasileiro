"""Publica a folha municipal no bucket público (b2://orcamento-brasileiro-dados/folha-municipal/<versão>/).

Cada publicação vai para uma pasta nova, nunca sobrescreve outra: a Cloudflare guarda cache por 30 dias e um
arquivo trocado no mesmo endereço poderia ser servido velho. A versão é a data mais o sha1 dos arquivos, então
publicar duas vezes os mesmos dados dá a mesma pasta. O endereço da versão atual fica em
pipeline/referencia/folha-municipal/espelho.json (commitar junto).

Vai para o bucket: politicos.csv (os eleitos, mês a mês), orgaos.csv (o mapa), estado.csv (a situação de cada
órgão), pendentes.csv (os que faltam e por quê), tentativas.csv (cada tentativa de coleta, a evidência do índice de
transparência verificada) e LEIA-ME.md. Além disso, a pasta politicos/ (os brutos de cada robô)
vai para .../por-robo/, sem versão e com --compare-versions size, para não reenviar ~127 MB a cada publicação.
Nada de servidor que não seja eleito; nada de CPF.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from datetime import date
from pathlib import Path

from .comum import (CAMPOS, CAMPOS_ESTADO, ESPELHO, ESTADO_JUNTO, ORGAOS, PASTA_DADOS, PASTA_ESTADO, PASTA_POLITICOS,
                    PENDENTES, POLITICOS, gravar_csv, ler_csv, ler_estado, sem_credencial)

BUCKET = "orcamento-brasileiro-dados"
PREFIXO = "folha-municipal"
URL = f"https://dados.orcamentobrasileiro.com.br/file/{BUCKET}/{PREFIXO}"
LEIAME = """# Folha dos políticos municipais (orcamento.com.br)

Quanto ganham, mês a mês, prefeitos, vices e vereadores, lido no portal de transparência de cada prefeitura e Câmara.
Código: pipeline/src/orcamento_pipeline/folha_municipal/ no repositório orcamento-brasileiro/orcamento-brasileiro.

- politicos.csv: um eleito por mês. ibge, uf, municipio, orgao (prefeitura|camara), empresa do portal, mandato
  (prefeito|vice-prefeito|vereador), nome e cargo como estão no portal, competencia (AAAA-MM), bruto, liquido,
  situacao, fonte (link da consulta no portal), coletado_em.
- orgaos.csv: o mapa. Para cada órgão avaliado pelo PNTP/Atricon 2026, o link do critério 6.2 (remuneração nominal)
  e a empresa que faz o portal.
- estado.csv: a situação de cada órgão (coletado, sem-consulta, sem-eleitos, erro, fonte-conhecida, sem-fonte).
- pendentes.csv: os órgãos ainda sem dado e o motivo; foco_final=sim marca os que nenhum robô resolve sozinho.
- por-robo/<robô>.csv: os brutos de cada robô (mesmo formato do politicos.csv), guardados à parte; inclui as linhas
  sem nome e sem valor e as linhas repetidas (iguais campo a campo a outra, quando o portal lista o mês duas
  vezes), que ficam fora do politicos.csv.
- tentativas.csv: cada tentativa de coleta, de todas as rodadas, uma linha por órgão: momento (UTC), robo, versao do
  código, situacao, bloqueio (cpf, login, captcha, anti-robo, token), meses e linhas que vieram, colunas que o portal
  mostrou (lotação, vínculo, 13º/férias à parte), motivo da falha e o hash da evidência (da página do link, quando a
  coleta falhou; das linhas coletadas, quando deu certo). É de onde saem as notas e as marcas do índice de
  transparência verificada. Sem nome de pessoa.

Os valores são os que o portal mostra. Bruto pode incluir 13º, férias e atrasados no mês em que foram pagos.
Nome, cargo e remuneração de agentes públicos são públicos (Lei 12.527/2011, art. 8º; STF, ARE 652.777).
Versão {versao}, publicada em {data}. Cobertura: {cobertura}.
"""


def _b2(*args: str) -> None:
    comando = ["b2"] if shutil.which("b2") else ["uvx", "--from", "b2", "b2"]
    subprocess.run(comando + list(args), check=True)


def _vazia(r: dict) -> bool:
    """Linha sem nome e sem valor (bruto e líquido vazios ou zero): não diz nada; fica no arquivo do robô e fora do
    bucket (ex.: portal que esconde nome e valores)."""
    nada = lambda v: (v or "").strip() in ("", "0", "0.0", "0,00")  # noqa: E731
    return not (r.get("nome") or "").strip() and nada(r.get("bruto")) and nada(r.get("liquido"))


def sem_repetidas(linhas: list[dict]) -> list[dict]:
    """Tira a linha igual, campo a campo (menos a data da coleta), a outra já vista: o mesmo eleito no mesmo mês com
    o mesmo cargo, valores, situação e fonte. Vem do portal que lista a folha do mês duas vezes (Câmara de Floresta
    Azul/BA, mar/2026, no io.org.br: 24 linhas em vez de 12) e somaria o mês em dobro. Fica no arquivo do robô
    (por-robo/), sai só do politicos.csv. Linha sem nome não entra na conta: vereadores diferentes com o mesmo
    subsídio, num portal que esconde o nome, são iguais e não são repetição."""
    vistas, out = set(), []
    for r in linhas:
        if (r.get("nome") or "").strip():
            chave = tuple((k, r.get(k)) for k in sorted(r) if k != "coletado_em")
            if chave in vistas:
                continue
            vistas.add(chave)
        out.append(r)
    return out


def juntar() -> None:
    """politicos/<robô>.csv → politicos.csv e estado/<robô>.csv → estado.csv, os arquivos que vão para o bucket.

    Só entra a folha dos robôs que já têm estado/<robô>.csv neste ramo: a pasta de dados é comum a todas as sessões,
    e a folha de um robô ainda não juntado (nem conferido) fica de fora."""
    juntados = {f.stem for f in PASTA_ESTADO.glob("*.csv")}
    linhas = []
    for f in sorted(PASTA_POLITICOS.glob("*.csv")):
        if f.stem not in juntados:
            print(f"  fora: politicos/{f.name} (robô ainda não juntado)")
            continue
        todas = ler_csv(f)
        boas = [r for r in todas if not _vazia(r)]
        if len(boas) < len(todas):
            print(f"  fora: {len(todas) - len(boas)} linhas sem nome e sem valor em politicos/{f.name}")
        unicas = sem_repetidas(boas)
        if len(unicas) < len(boas):
            print(f"  fora: {len(boas) - len(unicas)} linhas repetidas (iguais a outra) em politicos/{f.name}")
        linhas += unicas
    linhas.sort(key=lambda r: (r["uf"], r["municipio"], r["orgao"], r["mandato"], r["nome"], r["competencia"]))
    gravar_csv(POLITICOS, linhas, CAMPOS)
    est = sorted(ler_estado(), key=lambda r: (r["uf"], r["municipio"], r["orgao"]))
    gravar_csv(ESTADO_JUNTO, est, CAMPOS_ESTADO)
    print(f"politicos.csv: {len(linhas)} linhas; estado.csv: {len(est)} órgãos")


TENTATIVAS = PASTA_DADOS / "tentativas.csv"
CAMPOS_TENTATIVAS_PUBLICAS = ["momento", "robo", "versao", "uf", "municipio", "orgao", "ibge", "empresa", "situacao",
                              "bloqueio", "meses_pedidos", "meses_com_valor", "primeiro_mes_dados", "ultimo_mes_dados",
                              "linhas", "com_bruto", "com_liquido", "colunas", "motivo", "evidencia"]


def tentativa_publica(t: dict) -> dict:
    """A linha que vai para o bucket: sem o caminho da evidência (a página fica privada) e sem parâmetros de URL,
    que às vezes levam token de sessão."""
    motivo = re.sub(r"(https?://[^\s?#]+)[?#]\S*", r"\1?…", sem_credencial(t.get("erro") or ""))
    motivo = re.sub(r"\d{3}\.\d{3}\.\d{3}-\d{2}", "[cpf]", motivo)
    ev = (t.get("evidencia") or "").split()
    if ev and ev[0].startswith("sha256:"):       # "sha256:<hash> http <status> <caminho privado>"
        evidencia = " ".join(ev[:3])
    elif ev and ev[0].startswith("linhas:"):     # o hash das linhas coletadas
        evidencia = ev[0]
    else:
        evidencia = "sem resposta" if ev[:2] == ["sem", "resposta:"] else ""
    return {**{c: t.get(c, "") for c in CAMPOS_TENTATIVAS_PUBLICAS}, "motivo": motivo, "evidencia": evidencia}


def juntar_tentativas() -> int:
    """tentativas/<robô>.csv → tentativas.csv (todas as rodadas, da mais antiga para a mais nova)."""
    linhas = [tentativa_publica(t) for f in sorted((PASTA_DADOS / "tentativas").glob("*.csv")) for t in ler_csv(f)]
    linhas.sort(key=lambda r: (r["momento"], r["uf"], r["municipio"], r["orgao"]))
    gravar_csv(TENTATIVAS, linhas, CAMPOS_TENTATIVAS_PUBLICAS)
    print(f"tentativas.csv: {len(linhas)} tentativas")
    return len(linhas)


def main(enviar: bool = True) -> dict:
    juntar()
    juntar_tentativas()
    arquivos = [POLITICOS, ORGAOS, ESTADO_JUNTO, PENDENTES, TENTATIVAS]
    for a in arquivos:
        if not a.exists():
            raise SystemExit(f"falta {a}: rode mapa, coletar e pendentes antes")
    h = hashlib.sha1()
    for a in arquivos:
        h.update(a.read_bytes())
    versao = f"{date.today().isoformat()}-{h.hexdigest()[:8]}"
    est = ler_csv(ESTADO_JUNTO)
    col = [r for r in est if r["situacao"] == "coletado"]
    cobertura = (f"{len({r['ibge'] for r in col if r['orgao'] == 'prefeitura'})} prefeituras e "
                 f"{len({r['ibge'] for r in col if r['orgao'] == 'camara'})} Câmaras com eleitos coletados")
    with tempfile.TemporaryDirectory() as tmp:
        pasta = Path(tmp)
        for a in arquivos:
            shutil.copy2(a, pasta / a.name)
        (pasta / "LEIA-ME.md").write_text(LEIAME.format(versao=versao, data=date.today().isoformat(),
                                                        cobertura=cobertura))
        if enviar:
            _b2("sync", "--compare-versions", "size", str(pasta), f"b2://{BUCKET}/{PREFIXO}/{versao}")
            if PASTA_POLITICOS.exists():
                brutos = sorted(PASTA_POLITICOS.glob("*.csv"))
                _b2("sync", "--compare-versions", "size", str(PASTA_POLITICOS),
                    f"b2://{BUCKET}/{PREFIXO}/por-robo")
                print(f"por-robo/: {len(brutos)} arquivos de robô")
    ponteiro = {"versao": versao, "publicado_em": date.today().isoformat(), "cobertura": cobertura,
                "arquivos": {a.name: f"{URL}/{versao}/{a.name}" for a in [*arquivos, Path("LEIA-ME.md")]},
                "por_robo": f"{URL}/por-robo/"}
    ESPELHO.write_text(json.dumps(ponteiro, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(ponteiro, ensure_ascii=False, indent=2))
    return ponteiro
