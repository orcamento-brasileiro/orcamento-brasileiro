# /// script
# dependencies = ["faster-whisper", "numpy", "num2words"]
# ///
"""O voz.py do agente (~/work/sua-cidade/codigo/voz.py, na caixa mao) com a conferência pelo Whisper mais justa.
Três jeitos de escrever que recusavam um áudio certo:
- "pra"/"pro" contam como "para"/"para o" (a voz fala "pra"; numa frase com sete "para" a nota caía abaixo de 0,85);
- "12º" vira "décimo segundo" (o Whisper escreve o ordinal em algarismo);
- "por cento" sai das duas listas (o roteiro fala "noventa e sete, esgoto" e o Whisper escreve "97%");
- o endereço do site falado ("orçamento brasileiro ponto com ponto bê erre") e escrito ("orcamentobrasileiro.com.br") contam igual.

    uv run --no-project --script voz_vox.py <roteiro.json> <saida.wav>
"""
import importlib.util
import os
import re

from num2words import num2words

spec = importlib.util.spec_from_file_location("voz", os.path.expanduser("~/work/sua-cidade/codigo/voz.py"))
voz = importlib.util.module_from_spec(spec)
spec.loader.exec_module(voz)
_palavras = voz.palavras
GENERO = {"duas": "dois", "uma": "um"}
TROCA = {"pra": ["para"], "pro": ["para", "o"], "pros": ["para", "os"], "pras": ["para", "as"]}


SITE = re.compile(r"or[cç]amento\s*brasileiro(\s*(\.|ponto)\s*com(\s*(\.|ponto)\s*(br|b\.?\s*r\.?|b[eê]\s*-?\s*erre))?)?", re.I)


def palavras(s):
    s = SITE.sub(" sitedoorcamento ", s)  # "orçamento brasileiro ponto com ponto bê erre" = "orcamentobrasileiro.com.br"
    s = re.sub(r"(\d+)\s*[ºª°]", lambda m: " " + num2words(int(m.group(1)), lang="pt_BR", to="ordinal") + " ", s)
    ws = [x for w in _palavras(s) for x in TROCA.get(w, [w])]
    # o Whisper escreve "42 cidades" e o número volta no masculino: conferir sem gênero ("duas" = "dois")
    ws = [GENERO.get(w, w[:-5] + "entos" if w.endswith("entas") else w) for w in ws]
    return [w for i, w in enumerate(ws) if not (w == "por" and ws[i + 1:i + 2] == ["cento"]) and not (w == "cento" and ws[i - 1:i] == ["por"])]


voz.palavras = palavras
voz.main()
