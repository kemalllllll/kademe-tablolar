"""BOTAŞ "aylık tüketim limitleri" PDF'ini okur.

İki biçim biliniyor:
  1) Yıllık tablo:  "İL OCAK ŞUBAT ... ARALIK"           (yıl yazmaz → yil parametresi gerekir)
  2) Ara güncelleme: "İL KASIM 2026 ARALIK 2026"         (yıl başlıkta)
Her il bir satır: "İSTANBUL 136,01 259,35".

Çıktı: {"aylar": ["2026-11", ...], "limits": {"istanbul": {"2026-11": 136.01, ...}, ...}}
"""

from __future__ import annotations

import re
import sys
import json
from pathlib import Path

AYLAR = ["OCAK", "ŞUBAT", "MART", "NİSAN", "MAYIS", "HAZİRAN",
         "TEMMUZ", "AĞUSTOS", "EYLÜL", "EKİM", "KASIM", "ARALIK"]

_TR = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u"})


def il_anahtari(ad: str) -> str:
    """engine/src/tables.ts ilKey ile aynı kural."""
    k = ad.strip().replace("İ", "i").replace("I", "ı").lower().translate(_TR)
    k = re.sub(r"\s+", "-", k)
    return "afyonkarahisar" if k == "afyon" else k


def _sayi(s: str) -> float:
    return float(s.replace(".", "").replace(",", "."))


def metin(pdf: Path) -> str:
    from pypdf import PdfReader
    return "\n".join(p.extract_text() or "" for p in PdfReader(str(pdf)).pages)


def ayristir(text: str, yil: int | None = None) -> dict:
    satirlar = [s.strip() for s in text.splitlines() if s.strip()]
    baslik = next((s for s in satirlar if s.upper().startswith(("İL ", "IL "))), None)
    if not baslik:
        raise ValueError("Başlık satırı (İL ...) bulunamadı")
    b = baslik.upper()

    # "KASIM 2026" gibi yıllı aylar ya da yalnızca ay adları
    yilli = re.findall(r"(" + "|".join(AYLAR) + r")\s+(\d{4})", b)
    if yilli:
        aylar = [f"{y}-{AYLAR.index(a) + 1:02d}" for a, y in yilli]
    else:
        adlar = [a for a in re.findall(r"[A-ZÇĞİÖŞÜ]+", b) if a in AYLAR]
        if not adlar:
            raise ValueError("Başlıkta ay adı yok")
        if yil is None:
            raise ValueError("Tabloda yıl yazmıyor; yil parametresi gerekli")
        aylar = [f"{yil}-{AYLAR.index(a) + 1:02d}" for a in adlar]

    sayi = r"\d{1,3}(?:\.\d{3})*,\d{1,2}"
    satir_re = re.compile(r"^([A-ZÇĞİÖŞÜa-zçğıöşü .\-]+?)\s+((?:" + sayi + r"\s*)+)$")
    limits: dict[str, dict[str, float]] = {}
    for s in satirlar:
        m = satir_re.match(s)
        if not m:
            continue
        ad = m.group(1).strip()
        if ad.upper() in ("İL", "IL"):
            continue
        degerler = re.findall(sayi, m.group(2))
        if len(degerler) != len(aylar):
            raise ValueError(f"{ad}: {len(aylar)} değer bekleniyordu, {len(degerler)} var")
        limits[il_anahtari(ad)] = {ay: _sayi(v) for ay, v in zip(aylar, degerler)}
    return {"aylar": aylar, "limits": limits}


if __name__ == "__main__":
    yol = Path(sys.argv[1])
    yil = int(sys.argv[2]) if len(sys.argv) > 2 else None
    sonuc = ayristir(metin(yol), yil)
    print(json.dumps({"aylar": sonuc["aylar"], "il_sayisi": len(sonuc["limits"])}, ensure_ascii=False))
