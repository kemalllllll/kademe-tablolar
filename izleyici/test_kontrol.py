"""İzleyici testi (internet gerekmez): boş gelen sayfa ve yeni tarife sayfası fark edilmeli.

    python izleyici/test_kontrol.py
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kontrol as k  # noqa: E402

GUNCEL, LISTE, DUYURU, IGDAS = (x["url"] for x in k.KAYNAKLAR)
MENU = '<a href="https://www.botas.gov.tr/Sayfa/satis-fiyat-tarifesi/439">x</a><a href="https://www.botas.gov.tr/Sayfa/tarifeler/9">y</a>'
BELGE = '<a href="https://www.botas.gov.tr/uploads/dosyaYoneticisi/1-tarife.pdf">b</a>'
YENI = "https://www.botas.gov.tr/Sayfa/1-ocak-2027-tarihinden-itibaren-gecerli-dogal-gaz-toptan-satis-fiyat-tarifesi/900"
NORMAL = {GUNCEL: MENU + BELGE, LISTE: MENU, DUYURU: MENU, IGDAS: 'kademeli-tarife <a href="/a.pdf">p</a>', k.RESMI_GAZETE: ""}


def calistir(sayfalar: dict, durum: dict | None) -> tuple[dict, str]:
    with tempfile.TemporaryDirectory() as d:
        k.CIKTI, k.DURUM = Path(d) / "cikti", Path(d) / "durum.json"
        if durum is not None:
            k.DURUM.write_text(json.dumps(durum), "utf-8")
        k.indir = lambda url, ikili=False: sayfalar[url]
        k.main()
        u = k.CIKTI / "uyari.md"
        return json.loads(k.DURUM.read_text("utf-8")), u.read_text("utf-8") if u.exists() else ""


temel, uyari = calistir(NORMAL, None)
assert uyari == "", uyari
d, uyari = calistir(NORMAL, temel)
assert uyari == "", "değişiklik yokken uyarı"

# Engel/boş sayfa: ilk gün uyarı, önceki özet korunur; 2. gün sessiz, 3. gün yine uyarı; düzelince yanlış alarm yok
bos = {**NORMAL, GUNCEL: "<title>Erişim engellendi</title>"}
d, uyari = calistir(bos, temel)
assert "okunamadı" in uyari and d["belge_ozetleri"][GUNCEL] == temel["belge_ozetleri"][GUNCEL]
d, uyari = calistir(bos, d)
assert uyari == "", uyari
d, uyari = calistir(bos, d)
assert "3. gün" in uyari
d, uyari = calistir(NORMAL, d)
assert uyari == "" and GUNCEL not in d["erisilemeyen_gun"], uyari

# Menü var ama belge listesi boş
_, uyari = calistir({**NORMAL, GUNCEL: MENU}, temel)
assert "belge listesi boş" in uyari

# 29 Aralık'ta boş kaydedilen özet, sayfa düzelince "belge kaldırıldı" alarmı üretmemeli
_, uyari = calistir(NORMAL, {**temel, "belge_ozetleri": {**temel["belge_ozetleri"], GUNCEL: k.ozet([])}})
assert uyari == "", uyari

# Yeni tarife sayfası: haber verilir, aynı gün okunur, ertesi gün izlenmeye devam eder ama tekrar haber verilmez
yeni_belge = '<a href="https://www.botas.gov.tr/uploads/dosyaYoneticisi/2-ocak-2027.pdf">b</a>'
yeni = {**NORMAL, LISTE: MENU + f'<a href="{YENI}">2027</a>', YENI: MENU + yeni_belge}
d, uyari = calistir(yeni, temel)
assert "yeni bir tarife sayfası" in uyari and "2-ocak-2027.pdf" in uyari and d["ek_sayfalar"] == [YENI], uyari
_, uyari = calistir(yeni, d)
assert uyari == "", uyari

print("kontrol: tamam (boş sayfa, yeni tarife sayfası, yanlış alarm yok)")
