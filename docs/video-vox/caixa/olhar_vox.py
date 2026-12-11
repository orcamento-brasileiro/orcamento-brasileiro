#!/usr/bin/env python3
"""O olhar.py do agente (~/work/sua-cidade/codigo/olhar.py) com as instruções do vídeo Vox (agente/olhar.md desta pasta).

    python3 olhar_vox.py <pasta da cidade>
"""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("olhar", Path.home() / "work/sua-cidade/codigo/olhar.py")
olhar = importlib.util.module_from_spec(spec)
spec.loader.exec_module(olhar)
olhar.AQUI = Path(__file__).resolve().parent  # lê agente/olhar.md daqui
olhar.main()
