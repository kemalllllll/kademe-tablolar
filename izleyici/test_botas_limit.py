"""Ayrıştırıcı testi: gerçek BOTAŞ PDF'lerinden yayımlanmış tablonun aynısı çıkmalı.

    python izleyici/test_botas_limit.py
"""

import json
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent
sys.path.insert(0, str(KOK))
from botas_limit import ayristir, metin  # noqa: E402

paket = json.loads((KOK.parent / "docs" / "latest.json").read_text("utf-8"))
revs = {r["id"]: r["limits"] for r in paket["gasLimits"]["revisions"]}

hatalar = []
for dosya, yil, rid in [("2026-yillik.pdf", 2026, "2026.1"), ("2026-kasim-aralik.pdf", None, "2026.2")]:
    s = ayristir(metin(KOK / "ornekler" / dosya), yil)
    if len(s["limits"]) != 81:
        hatalar.append(f"{dosya}: 81 il bekleniyordu, {len(s['limits'])}")
    for il, aylar in revs[rid].items():
        for ay, v in aylar.items():
            if s["limits"].get(il, {}).get(ay) != v:
                hatalar.append(f"{dosya}: {il} {ay} beklenen {v}, okunan {s['limits'].get(il, {}).get(ay)}")

# yıl yazmayan tablo yıl verilmeden okunmamalı
try:
    ayristir(metin(KOK / "ornekler" / "2026-yillik.pdf"))
    hatalar.append("yıllık tablo yıl verilmeden okundu")
except ValueError:
    pass

print("\n".join(hatalar[:20]) if hatalar else "botas_limit: tamam (2 PDF, 81 il, birebir)")
sys.exit(1 if hatalar else 0)
