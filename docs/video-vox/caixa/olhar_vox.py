#!/usr/bin/env python3
"""O olhar.py do agente (~/work/sua-cidade/codigo/olhar.py) com as instruções do vídeo Vox (agente/olhar.md desta pasta).

    python3 olhar_vox.py <pasta da cidade>
"""
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location("olhar", Path.home() / "work/sua-cidade/codigo/olhar.py")
olhar = importlib.util.module_from_spec(spec)
spec.loader.exec_module(olhar)
olhar.AQUI = Path(__file__).resolve().parent  # lê agente/olhar.md daqui


class _Json:
    """O olhar.py pede max_tokens 1500; o modelo gasta parte pensando e, no vídeo Vox (mais quadros e mais fala), a resposta
    vinha vazia ou cortada no meio do JSON (BH, 11/12). Aqui o pedido sai com folga, sem mexer no olhar.py do agente."""
    def __getattr__(self, nome):
        return getattr(json, nome)

    def dumps(self, o, *a, **k):
        if isinstance(o, dict) and "max_tokens" in o:
            o = {**o, "max_tokens": 8000}
        return json.dumps(o, *a, **k)


olhar.json = _Json()
olhar.main()
