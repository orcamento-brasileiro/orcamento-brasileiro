#!/usr/bin/env python3
"""O e-mail mensal de quem segue uma cidade ou um estado (só biblioteca padrão).

Para cada pessoa que confirmou, junta, de cada lugar que ela segue, o resumo das contas
(https://orcamento.com.br/seguir/resumo/<alvo>.json, gerado por site/src/lib/resumo.ts) e as novidades
coletadas antes do envio (licitações, contratos e emendas; pipeline: novidades_lugares.py). Só manda
e-mail se saiu algo depois do último e-mail dela (coluna `enviado` no D1). Um e-mail por pessoa, com um
bloco por lugar. O que é novo e como isso é escrito está em boletim_email.py.

Também manda, uma vez só, um lembrete a quem pediu e não confirmou (--lembretes, todo dia pelo workflow).
Pedido sem confirmação some em DIAS_SEM_CONFIRMAR dias.

Modos:
  boletim.py --lugares lugares.json   lê o banco e escreve que lugares coletar e desde que dia
  boletim.py --novidades novidades.json
                                      envia de verdade (precisa de todos os segredos)
  boletim.py --novidades novidades.json --ensaio --saida DIR
                                      lê o banco, monta os e-mails em DIR e não envia nem grava nada
  boletim.py --novidades novidades.json --teste-para EMAIL --teste-alvos mun-4205407,uf-SC
                                      manda um exemplo, como primeiro e-mail, sem tocar no banco
  boletim.py --lembretes              manda os lembretes de confirmação (aceita --ensaio e --teste-para)

Variáveis: CF_ACCOUNT_ID, CF_D1_TOKEN (permissão D1 Edit), D1_SEGUIR_ID, SMTP_SENHA,
SMTP_USUARIO (padrão: o remetente), SMTP_HOST (mail.inout.email), SMTP_PORTA (465),
BOLETIM_DE (boletim@orcamentobrasileiro.com.br), SITE (https://orcamento.com.br).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import smtplib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

import boletim_email as conteudo

SITE = os.environ.get("SITE", "https://orcamento.com.br").rstrip("/")
DE = os.environ.get("BOLETIM_DE", "boletim@orcamentobrasileiro.com.br")
DIAS_SEM_CONFIRMAR = 30
# O lembrete sai entre o 3º e o 7º dia. Com a rodada diária, todo mundo recebe no 3º; o limite é para quem ficou para trás:
# até dezembro de 2026, o e-mail de confirmação prometia apagar o endereço em 7 dias, e lembrar depois disso quebraria a promessa.
LEMBRETE_DE, LEMBRETE_ATE = 3, 7
# O logo vai dentro do e-mail (cid:), não como link: aparece mesmo com imagens externas bloqueadas.
MARCA = pathlib.Path(__file__).resolve().parents[2] / "site" / "public" / "email" / "marca.png"
MARCA_CID = "marca@orcamentobrasileiro.com.br"
PAUSA_S = 1.5


# ---------------------------------------------------------------- banco (API do D1)

def d1(sql: str, params: list | None = None) -> list[dict]:
    conta, token, banco = (os.environ.get(k) for k in ("CF_ACCOUNT_ID", "CF_D1_TOKEN", "D1_SEGUIR_ID"))
    if not (conta and token and banco):
        sys.exit("Faltam CF_ACCOUNT_ID, CF_D1_TOKEN ou D1_SEGUIR_ID.")
    req = urllib.request.Request(
        f"https://api.cloudflare.com/client/v4/accounts/{conta}/d1/database/{banco}/query",
        data=json.dumps({"sql": sql, "params": params or []}).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            corpo = json.load(r)
    except urllib.error.HTTPError as e:
        corpo = json.loads(e.read() or b"{}")
        msg = "; ".join(x.get("message", "") for x in corpo.get("errors", [])) or str(e)
        raise RuntimeError(f"D1: {msg}") from None
    if not corpo.get("success"):
        raise RuntimeError(f"D1: {corpo.get('errors')}")
    return corpo["result"][0].get("results", [])


def _dias_atras(n: int) -> str:
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=n)).isoformat()


def limpar() -> None:
    """Apaga os pedidos sem confirmação há DIAS_SEM_CONFIRMAR dias."""
    d1("DELETE FROM seguindo WHERE confirmado = 0 AND criado_em < ?", [_dias_atras(DIAS_SEM_CONFIRMAR)])
    d1("DELETE FROM pessoas WHERE id NOT IN (SELECT pessoa_id FROM seguindo)")


def inscritos(apagar: bool) -> dict[int, dict]:
    """Pessoas confirmadas e o que cada uma segue. No envio de verdade, antes, apaga os pedidos vencidos."""
    try:
        if apagar:
            limpar()
        linhas = d1("""SELECT p.id, p.email, p.token, s.alvo, s.enviado
                       FROM seguindo s JOIN pessoas p ON p.id = s.pessoa_id
                       WHERE s.confirmado = 1 ORDER BY p.id, s.criado_em""")
    except RuntimeError as e:
        if "no such table" in str(e):
            return {}  # ninguém se inscreveu ainda: as tabelas nascem na primeira inscrição
        raise
    pessoas: dict[int, dict] = {}
    for l in linhas:
        p = pessoas.setdefault(l["id"], {"id": l["id"], "email": l["email"], "token": l["token"], "alvos": []})
        p["alvos"].append((l["alvo"], json.loads(l["enviado"]) if l["enviado"] else None))
    return pessoas


def para_lembrar(gravar: bool) -> dict[int, dict]:
    """Quem recebeu o e-mail de confirmação entre LEMBRETE_ATE e LEMBRETE_DE dias atrás, não confirmou e ainda não foi
    lembrado. No envio de verdade, antes, cria a coluna do lembrete e apaga os pedidos vencidos."""
    try:
        # A coluna nasceu depois das tabelas; as funções do site não a leem.
        tem = any(c["name"] == "lembrado_em" for c in d1("PRAGMA table_info(pessoas)"))
        if gravar:
            limpar()
            if not tem:
                d1("ALTER TABLE pessoas ADD COLUMN lembrado_em TEXT")
        linhas = d1(f"""SELECT p.id, p.email, p.token, s.alvo
                        FROM pessoas p JOIN seguindo s ON s.pessoa_id = p.id
                        WHERE p.confirmado_em IS NULL AND s.confirmado = 0 {"AND p.lembrado_em IS NULL" if tem or gravar else ""}
                          AND p.pedido_em < ? AND p.pedido_em >= ?
                        ORDER BY p.id, s.criado_em""", [_dias_atras(LEMBRETE_DE), _dias_atras(LEMBRETE_ATE)])
    except RuntimeError as e:
        if "no such table" in str(e):
            return {}
        raise
    pessoas: dict[int, dict] = {}
    for l in linhas:
        pessoas.setdefault(l["id"], {"id": l["id"], "email": l["email"], "token": l["token"], "alvos": []})["alvos"].append(l["alvo"])
    return pessoas


# ---------------------------------------------------------------- resumos

_cache: dict[str, dict | None] = {}


def resumo(alvo: str) -> dict | None:
    if alvo not in _cache:
        try:
            req = urllib.request.Request(f"{SITE}/seguir/resumo/{alvo}.json", headers={"User-Agent": "orcamento-boletim"})
            with urllib.request.urlopen(req, timeout=30) as r:
                _cache[alvo] = json.load(r)
        except (urllib.error.URLError, json.JSONDecodeError) as e:
            print(f"  ! sem resumo para {alvo}: {e}", file=sys.stderr)
            _cache[alvo] = None
    return _cache[alvo]


# ---------------------------------------------------------------- o e-mail

def link_sair(token: str, alvo: str | None = None) -> str:
    q = {"t": token, **({"a": alvo} if alvo else {})}
    return f"{SITE}/seguir/sair?{urllib.parse.urlencode(q)}"


def _mensagem(para: str, assunto: str, doc: str, texto: str) -> EmailMessage:
    m = EmailMessage()
    m["From"] = formataddr(("Orçamento Brasileiro", DE))
    m["To"] = para
    m["Subject"] = assunto
    m["Date"] = formatdate(localtime=False, usegmt=True)  # sem Date, o Gmail manda para o spam
    m["Message-ID"] = make_msgid(domain=DE.split("@")[1])
    m["Reply-To"] = "contato@orcamentobrasileiro.com.br"
    m.set_content(texto)
    m.add_alternative(doc, subtype="html")
    m.get_body(("html",)).add_related(MARCA.read_bytes(), "image", "png", cid=f"<{MARCA_CID}>",
                                      filename="marca.png", disposition="inline")
    return m


def montar(pessoa: dict, blocos: list[dict]) -> EmailMessage:
    sair = [(t, link_sair(pessoa["token"], b["r"]["alvo"])) for t, b in zip(conteudo.nomes([b["r"] for b in blocos]), blocos)]
    m = _mensagem(pessoa["email"], *conteudo.documento(blocos, dt.date.today(), f"cid:{MARCA_CID}", sair, link_sair(pessoa["token"])))
    # Cancelar com um clique (RFC 8058): o POST vai para functions/api/sair.ts.
    m["List-Unsubscribe"] = f"<{SITE}/api/sair?t={urllib.parse.quote(pessoa['token'])}>"
    m["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    return m


def montar_lembrete(pessoa: dict, resumos: list[dict]) -> EmailMessage:
    link = f"{SITE}/api/confirmar?{urllib.parse.urlencode({'t': pessoa['token']})}"
    return _mensagem(pessoa["email"], *conteudo.lembrete(resumos, link, link_sair(pessoa["token"]), f"cid:{MARCA_CID}", DIAS_SEM_CONFIRMAR))


# ---------------------------------------------------------------- envio

class Correio:
    def __init__(self):
        self.senha = os.environ.get("SMTP_SENHA")
        if not self.senha:
            sys.exit("Falta SMTP_SENHA.")
        self.smtp: smtplib.SMTP_SSL | None = None

    def _abrir(self):
        self.smtp = smtplib.SMTP_SSL(os.environ.get("SMTP_HOST", "mail.inout.email"), int(os.environ.get("SMTP_PORTA", "465")), timeout=60)
        # `or`, não o padrão do get: no Actions, variável que não existe chega como texto vazio.
        self.smtp.login(os.environ.get("SMTP_USUARIO") or DE, self.senha)

    def mandar(self, m: EmailMessage):
        for tentativa in (1, 2):
            try:
                if not self.smtp:
                    self._abrir()
                self.smtp.send_message(m)
                return
            except (smtplib.SMTPServerDisconnected, ConnectionError, TimeoutError):
                self.smtp = None
                if tentativa == 2:
                    raise

    def fechar(self):
        if self.smtp:
            try:
                self.smtp.quit()
            except smtplib.SMTPException:
                pass


def lugares_e_desde(pessoas: dict[int, dict]) -> dict:
    """Que lugares coletar, e desde que dia: o do e-mail mais antigo entre as pessoas."""
    hoje = dt.date.today()
    pares = [x for p in pessoas.values() for x in p["alvos"]]
    return {"desde": min((conteudo.desde_de(enviado, hoje) for _, enviado in pares), default=hoje).isoformat(), "alvos": sorted({alvo for alvo, _ in pares})}


def lembretes(a: argparse.Namespace) -> None:
    if a.teste_para:
        pessoas = {0: {"id": 0, "email": a.teste_para, "token": "teste", "alvos": [x.strip() for x in a.teste_alvos.split(",")]}}
    else:
        pessoas = para_lembrar(gravar=not a.ensaio)
    print(f"{len(pessoas)} pessoa(s) para lembrar de confirmar.")
    correio = None if a.ensaio else Correio()
    enviados = 0
    try:
        for p in list(pessoas.values())[: a.limite]:
            resumos = [r for alvo in p["alvos"] if (r := resumo(alvo))]
            if not resumos:
                continue
            # Como no ensaio do boletim: o artefato é público, e o código da pessoa confirmaria a inscrição dela.
            m = montar_lembrete({**p, "token": "ensaio"} if a.ensaio else p, resumos)
            if a.ensaio:
                if a.saida:
                    a.saida.mkdir(parents=True, exist_ok=True)
                    (a.saida / f"lembrete-{p['id']}.html").write_text(m.get_body(("html",)).get_content(), encoding="utf-8")
                print(f"  [ensaio] {m['Subject']}")
                enviados += 1
                continue
            try:
                correio.mandar(m)
                enviados += 1
                print(f"  enviado: {m['Subject']}")
            except smtplib.SMTPRecipientsRefused:
                print(f"  ! endereço recusado (pessoa {p['id']})", file=sys.stderr)   # também conta como lembrado: não insiste todo dia
            if not a.teste_para:
                d1("UPDATE pessoas SET lembrado_em = ? WHERE id = ?", [dt.datetime.now(dt.timezone.utc).isoformat(), p["id"]])
            time.sleep(PAUSA_S)
    finally:
        if correio:
            correio.fechar()
    print(f"{enviados} lembrete(s) {'montados' if a.ensaio else 'enviados'}.")


def principal():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lugares", type=pathlib.Path, metavar="ARQ", help="só escreve os lugares seguidos, para a coleta das novidades")
    ap.add_argument("--novidades", type=pathlib.Path, metavar="ARQ", help="o que a coleta escreveu (novidades_lugares.py)")
    ap.add_argument("--ensaio", action="store_true", help="monta os e-mails sem enviar nem gravar")
    ap.add_argument("--saida", type=pathlib.Path, help="pasta para os e-mails do ensaio")
    ap.add_argument("--limite", type=int, default=400, help="no máximo tantos e-mails por rodada")
    ap.add_argument("--teste-para", help="manda um exemplo para este endereço, sem usar o banco")
    ap.add_argument("--teste-alvos", default="mun-4205407", help="lugares do exemplo, separados por vírgula")
    ap.add_argument("--lembretes", action="store_true", help="manda o lembrete a quem não confirmou, em vez do boletim")
    a = ap.parse_args()

    if a.lembretes:
        return lembretes(a)
    if not (a.lugares or a.novidades):
        ap.error("falta --novidades (ou --lugares, para só listar os lugares)")
    if a.teste_para:
        pessoa = {"id": 0, "email": a.teste_para, "token": "teste", "alvos": [(x.strip(), None) for x in a.teste_alvos.split(",")]}
        pessoas = {0: pessoa}
    else:
        pessoas = inscritos(apagar=not a.ensaio and not a.lugares)
    print(f"{len(pessoas)} pessoa(s) com inscrição confirmada.")
    if a.lugares:
        pedido = lugares_e_desde(pessoas)
        a.lugares.write_text(json.dumps(pedido), encoding="utf-8")
        print(f"{len(pedido['alvos'])} lugar(es) para coletar, desde {pedido['desde']}.")
        return
    coleta, hoje = json.loads(a.novidades.read_text(encoding="utf-8")), dt.date.today()

    correio = None if a.ensaio else Correio()
    enviados = adiados = recusados = 0
    try:
        for p in pessoas.values():
            if enviados >= a.limite:
                print(f"Limite de {a.limite} e-mails atingido; o resto fica para a próxima rodada.")
                break
            # Sem a coleta de um lugar, o e-mail sairia sem as novidades e elas contariam como já mandadas: fica para a próxima rodada.
            if any(coleta["lugares"].get(alvo, {"erro": True}).get("erro") for alvo, _ in p["alvos"]):
                adiados += 1
                continue
            blocos = []
            for alvo, enviado in p["alvos"]:
                r = resumo(alvo)
                if r and (b := conteudo.novidades(r, coleta, enviado, hoje)):
                    blocos.append(b)
            if not blocos:
                continue
            # O ensaio fica guardado no Actions: sem o código da pessoa, que serve para cancelar a inscrição dela.
            m = montar({**p, "token": "ensaio"} if a.ensaio else p, blocos)
            if a.ensaio:
                if a.saida:
                    a.saida.mkdir(parents=True, exist_ok=True)
                    (a.saida / f"{p['id']}.html").write_text(m.get_body(("html",)).get_content(), encoding="utf-8")
                    (a.saida / f"{p['id']}.txt").write_text(m.get_body(("plain",)).get_content(), encoding="utf-8")
                print(f"  [ensaio] {m['Subject']}")
                enviados += 1
                continue
            try:
                correio.mandar(m)
            except smtplib.SMTPRecipientsRefused:
                # Um endereço que não recebe mais não pode parar o envio dos outros.
                recusados += 1
                print(f"  ! endereço recusado (pessoa {p['id']})", file=sys.stderr)
                continue
            enviados += 1
            print(f"  enviado: {m['Subject']}")
            if not a.teste_para:
                quando = dt.datetime.now(dt.timezone.utc).isoformat()
                for b in blocos:
                    d1("UPDATE seguindo SET enviado = ?, enviado_em = ? WHERE pessoa_id = ? AND alvo = ?",
                       [json.dumps(conteudo.novo_estado(b["r"], coleta)), quando, p["id"], b["r"]["alvo"]])
            time.sleep(PAUSA_S)
    finally:
        if correio:
            correio.fechar()
    print(f"{enviados} e-mail(s) {'montados' if a.ensaio else 'enviados'}.")
    if adiados or recusados:
        print(f"{adiados} pessoa(s) ficaram para a próxima rodada (a coleta de um lugar falhou); {recusados} endereço(s) recusado(s).")


if __name__ == "__main__":
    principal()
