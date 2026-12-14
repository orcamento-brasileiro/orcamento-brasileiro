# /// script
# dependencies = ["certifi"]
# ///
"""Uma linha para logs/seguidores.tsv: hora, seguidores e posts da conta (só leitura)."""
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import publicar_instagram as ig  # noqa: E402

d = ig.chama("GET", ig.CONTA, ig.token(), fields="followers_count,media_count")
print(f"{datetime.datetime.now().astimezone().isoformat(timespec='seconds')}\t{d['followers_count']}\t{d['media_count']}")
