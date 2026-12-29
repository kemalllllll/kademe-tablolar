"""Günlük kontrol: resmi kaynaklarda kademe sınırı / tarife değişikliği var mı?

İki yerden çalışır, çünkü BOTAŞ ve İGDAŞ GitHub'ın sunucularına kapalı (29 Aralık 2026):
  - IZLEYICI_KAPSAM=gazete   → GitHub Actions, her sabah: Resmî Gazete + yerel görev çalışıyor mu?
  - IZLEYICI_KAPSAM=sayfalar → sahibinin bilgisayarı, her gün (izleyici/yerel-gorev.sh): BOTAŞ ve İGDAŞ

Ne yapar:
  1. İzlenen sayfalardaki belge (PDF) listesine bakar.
  2. Yeni bir BOTAŞ "tüketim limitleri" PDF'i varsa indirir, okur, yeni revizyon olarak
     docs/latest.json'a ekler, denetler → cikti/pr.md (onay için çekme isteği metni).
  3. Okuyamadığı her değişikliği (yeni tarife PDF'i, belge listesi değişti, Resmî Gazete'de
     EPDK kararı, kaynağa günlerdir ulaşılamıyor) cikti/uyari.md'ye yazar → GitHub issue.
     Sayfa açılıp da içi beklendiği gibi değilse (engel sayfası, boş liste) "okunamadı" sayılır.
     Tarife sayfalarında yeni bir sayfa bağlantısı çıkarsa haber verir ve o sayfayı da izlemeye alır.
  4. Ne gördüğünü izleyici/durum.json'a kaydeder (bir sonraki gün karşılaştırmak için).

Rakamlar yalnızca resmi PDF'ten okunur; haber sitelerine bakılmaz.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from html import unescape
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))
from botas_limit import ayristir, metin  # noqa: E402

KOK = Path(__file__).resolve().parent.parent
PAKET = KOK / "docs" / "latest.json"
KAPSAM = os.environ.get("IZLEYICI_KAPSAM", "hepsi")  # hepsi | sayfalar | gazete
SAYFA_DURUM = KOK / "izleyici" / "durum.json"
# İki yer aynı dosyaya yazıp çakışmasın
DURUM = KOK / "izleyici" / "durum-gazete.json" if KAPSAM == "gazete" else SAYFA_DURUM
CIKTI = KOK / "cikti"

UA = "Mozilla/5.0 (compatible; kademe-tablolar-izleyici/1.0)"
ZAMAN_ASIMI = 45
ERISIM_UYARI_GUN = 3  # bu kadar gün üst üste ulaşılamazsa haber ver
YEREL_SESSIZ_GUN = 3  # yerel görev bu kadar gündür sonuç göndermediyse haber ver

# "isaret": sayfanın gerçekten geldiğini gösteren, menüde/içerikte hep bulunan metin.
# "belge_sart": sayfada en az bir belge olmalı; hiç yoksa sayfa eksik gelmiştir.
BOTAS_ISARET = "/Sayfa/satis-fiyat-tarifesi/439"
KAYNAKLAR = [
    {"ad": "BOTAŞ güncel tarife sayfası",
     "url": "https://www.botas.gov.tr/Sayfa/4-nisan-2026-tarihinden-itibaren-gecerli-botas-dogal-gaz-toptan-satis-fiyat-tarifesi/818",
     "isaret": BOTAS_ISARET, "belge_sart": True},
    {"ad": "BOTAŞ satış fiyat tarifesi listesi",
     "url": "https://www.botas.gov.tr/Sayfa/satis-fiyat-tarifesi/439",
     "isaret": BOTAS_ISARET},
    {"ad": "BOTAŞ duyurular",
     "url": "https://www.botas.gov.tr/Kategori/duyurular/2",
     "isaret": "/Sayfa/tarifeler/9"},
    {"ad": "İGDAŞ kademeli tarife",
     "url": "https://www.igdas.istanbul/musteri-hizmetleri/fiyat-tarifeleri/kademeli-tarife",
     "isaret": "kademeli-tarife", "belge_sart": True},
]
# 29 Aralık 2026'da BOTAŞ menüsünde bulunan tarife sayfaları; bunların dışındaki her tarife bağlantısı yenidir.
BILINEN_SAYFALAR = {
    "https://www.botas.gov.tr/Sayfa/4-nisan-2026-tarihinden-itibaren-gecerli-botas-dogal-gaz-toptan-satis-fiyat-tarifesi/818",
    "https://www.botas.gov.tr/Sayfa/satis-fiyat-tarifesi/439",
    "https://www.botas.gov.tr/Sayfa/iletim-tarifeleri/440",
    "https://www.botas.gov.tr/Sayfa/tarifeler/9",
}
TARIFE_SAYFASI = re.compile(r"botas\.gov\.tr/[^?#]*(?:tarife|limit|kademe|fiyat)[^?#]*/\d+$", re.I)
RESMI_GAZETE = "https://www.resmigazete.gov.tr/"
# Tarife kararları "Enerji Piyasası Düzenleme Kurulu Kararları" başlığıyla yayımlanır;
# vergi değişiklikleri ÖTV/KDV kararlarıyla. Genel sözcükler (elektrik, doğal gaz) her gün boşuna alarm üretir.
RG_ANAHTAR = ["ENERJİ PİYASASI DÜZENLEME KURULU", "Enerji Piyasası Düzenleme Kurulu",
              "Özel Tüketim Vergisi", "ÖZEL TÜKETİM VERGİSİ"]

LIMIT_PDF = re.compile(r"limit", re.I)


def indir(url: str, ikili: bool = False) -> bytes | str:
    son_hata: Exception | None = None
    for deneme in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=ZAMAN_ASIMI) as r:
                veri = r.read()
            return veri if ikili else veri.decode("utf-8", errors="replace")
        except Exception as e:  # noqa: BLE001 — ağ hataları çeşitli
            son_hata = e
            time.sleep(5 * (deneme + 1))
    raise son_hata  # type: ignore[misc]


def belge_baglantilari(html: str, taban: str) -> list[str]:
    linkler = re.findall(r'href\s*=\s*["\']([^"\']+\.(?:pdf|xlsx?|docx?))["\']', html, re.I)
    return sorted({urljoin(taban, unescape(l)) for l in linkler})


def tarife_sayfalari(html: str, taban: str) -> list[str]:
    """BOTAŞ sayfasındaki tarife/limit/kademe sayfalarına giden bağlantılar."""
    linkler = re.findall(r'href\s*=\s*["\']([^"\']+)["\']', html, re.I)
    tam = {urljoin(taban, unescape(l)).split("#")[0].rstrip("/") for l in linkler}
    return sorted(l for l in tam if TARIFE_SAYFASI.search(l))


class SayfaOkunamadi(Exception):
    """Sunucu cevap verdi ama gelen, beklenen sayfa değil."""


def sayfa_oku(k: dict) -> tuple[str, list[str]]:
    html = indir(k["url"])
    belgeler = belge_baglantilari(html, k["url"])
    neden = None
    if k.get("isaret") and k["isaret"] not in html:
        neden = "beklenen içerik yok"
    elif k.get("belge_sart") and not belgeler:
        neden = "belge listesi boş"
    if neden:
        baslik = re.search(r"<title[^>]*>([^<]*)", html, re.I)
        print(f"{k['ad']}: {neden}; {len(html)} karakter, başlık: {baslik.group(1).strip()[:80] if baslik else 'yok'}; "
              f"baş: {html[:200]!r}")
        raise SayfaOkunamadi(neden)
    return html, belgeler


def ozet(liste: list[str]) -> str:
    return hashlib.sha256("\n".join(liste).encode()).hexdigest()[:16]


def bugun() -> dt.date:
    # Türkiye saati (UTC+3); Actions UTC'de çalışır
    return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=3)).date()


def tahmini_yil(gun: dt.date) -> int:
    """Yılı yazmayan yıllık tablo: Ekim'den sonra yayımlandıysa gelecek yılın tablosudur."""
    return gun.year + 1 if gun.month >= 10 else gun.year


def yeni_revizyon(paket: dict, url: str, gun: dt.date) -> tuple[dict, list[str]]:
    notlar: list[str] = []
    with tempfile.TemporaryDirectory() as d:
        yol = Path(d) / "limit.pdf"
        yol.write_bytes(indir(url, ikili=True))
        text = metin(yol)
    try:
        s = ayristir(text)
    except ValueError as e:
        if "yıl" not in str(e):
            raise
        yil = tahmini_yil(gun)
        s = ayristir(text, yil)
        notlar.append(f"PDF'te yıl yazmıyor; yayın tarihine göre **{yil}** kabul edildi. Lütfen kontrol edin.")

    yil0 = s["aylar"][0][:4]
    ayni_yil = [r for r in paket["gasLimits"]["revisions"] if r["id"].startswith(yil0 + ".")]
    rid = f"{yil0}.{len(ayni_yil) + 1}"
    rev = {
        "id": rid,
        "yayin": gun.isoformat(),
        "gecerlilik": f"{s['aylar'][0]}-01",
        "kaynak": url,
        "not": f"İzleyici {gun.isoformat()} tarihinde buldu ({s['aylar'][0]} – {s['aylar'][-1]}). "
               "Yayın tarihi = bulunduğu gün.",
        "limits": s["limits"],
    }
    return rev, notlar


def denetle(yeni: Path, eski: Path) -> dict:
    p = subprocess.run(["node", str(KOK / "dogrulama" / "dogrula.ts"), str(yeni), str(eski)],
                       capture_output=True, text=True, encoding="utf-8")
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError:
        return {"hatalar": [f"Denetim çalışmadı: {p.stderr.strip()[:500]}"], "uyarilar": []}


def ornek_tablo(eski: dict, rev: dict) -> str:
    satirlar = ["| İl | Ay | Önce | Yeni |", "|---|---|---|---|"]
    for il in ["istanbul", "ankara", "izmir", "bursa", "antalya", "erzurum"]:
        for ay, v in rev["limits"].get(il, {}).items():
            once = None
            for r in eski["gasLimits"]["revisions"]:
                once = r["limits"].get(il, {}).get(ay, once)
            satirlar.append(f"| {eski['gasLimits']['iller'].get(il, il)} | {ay} | {once if once is not None else '—'} | {v} |")
    return "\n".join(satirlar)


def gazeteye_bak(durum: dict, uyarilar: list[str], gun: dt.date) -> None:
    # Resmî Gazete: bugünün sayısında enerji/vergi başlığı var mı?
    try:
        rg = indir(RESMI_GAZETE)
        bulunan = sorted({a for a in RG_ANAHTAR if a in rg})
        if bulunan and durum.get("resmi_gazete_son") != gun.isoformat():
            uyarilar.append(f"- **Resmî Gazete** ({gun.isoformat()}) bugünkü sayıda geçiyor: {', '.join(bulunan)}. "
                            f"Tarife/vergi kararı olabilir: {RESMI_GAZETE}")
        durum["resmi_gazete_son"] = gun.isoformat()
    except Exception as e:  # noqa: BLE001
        n = durum["erisilemeyen_gun"].get(RESMI_GAZETE, 0) + 1
        durum["erisilemeyen_gun"][RESMI_GAZETE] = n
        if n == ERISIM_UYARI_GUN:
            uyarilar.append(f"- **Resmî Gazete** {n} gündür açılmıyor ({type(e).__name__}).")


def yerel_gorev_calisiyor_mu(uyarilar: list[str], gun: dt.date) -> None:
    """BOTAŞ kontrolü bilgisayarda çalışıyor; durursa kimse fark etmez, o yüzden buradan bakılır."""
    son = json.loads(SAYFA_DURUM.read_text("utf-8"))["son_kontrol"][:10]
    n = (gun - dt.date.fromisoformat(son)).days
    if n >= YEREL_SESSIZ_GUN and n % YEREL_SESSIZ_GUN == 0:
        uyarilar.append(f"- **BOTAŞ kontrolü {n} gündür çalışmadı** (son: {son}). Bilgisayar kapalı kalmış ya da "
                        "\"Pitir BOTAS kontrolu\" zamanlanmış görevi durmuş olabilir. Yeni sınır var mı elle bakın: "
                        f"{KAYNAKLAR[1]['url']}")


def main() -> int:
    gun = bugun()
    CIKTI.mkdir(exist_ok=True)
    durum = json.loads(DURUM.read_text("utf-8")) if DURUM.exists() else {}
    durum.setdefault("bilinen_belgeler", [])
    durum.setdefault("belge_ozetleri", {})
    durum.setdefault("erisilemeyen_gun", {})
    paket = json.loads(PAKET.read_text("utf-8"))
    bilinen = set(durum["bilinen_belgeler"]) | {r["kaynak"] for r in paket["gasLimits"]["revisions"]}

    uyarilar: list[str] = []
    yeni_limit_pdfleri: list[str] = []
    bilinen_sayfalar = BILINEN_SAYFALAR | set(durum.get("ek_sayfalar", []))
    ek_sayfalar = list(durum.get("ek_sayfalar", []))
    ilk_calisma = not durum["belge_ozetleri"]

    # Kuyruk: çalışırken bulunan yeni tarife sayfası aynı gün okunsun, 2027 sınırları bir gün beklemesin.
    kuyruk = KAYNAKLAR + [{"ad": "BOTAŞ yeni tarife sayfası", "url": u, "isaret": BOTAS_ISARET} for u in ek_sayfalar]
    for k in kuyruk if KAPSAM != "gazete" else []:
        try:
            html, belgeler = sayfa_oku(k)
        except Exception as e:  # noqa: BLE001
            n = durum["erisilemeyen_gun"].get(k["url"], 0) + 1
            durum["erisilemeyen_gun"][k["url"]] = n
            # İçi boş gelen sayfa sessizce "değişiklik yok" sanılmasın: ilk gün, sonra her 3 günde bir haber ver.
            if isinstance(e, SayfaOkunamadi):
                if n == 1 or n % ERISIM_UYARI_GUN == 0:
                    uyarilar.append(f"- **{k['ad']}** okunamadı ({e}, {n}. gün). Sayfa tarayıcıda açılıyorsa kontrol "
                                    f"engellenmiş olabilir; yeni sınır var mı elle bakın: {k['url']}")
            elif n % ERISIM_UYARI_GUN == 0:
                uyarilar.append(f"- **{k['ad']}** {n} gündür açılmıyor ({type(e).__name__}). Adres değişmiş olabilir: {k['url']}")
            continue
        durum["erisilemeyen_gun"].pop(k["url"], None)
        for s in tarife_sayfalari(html, k["url"]):
            if s not in bilinen_sayfalar:
                bilinen_sayfalar.add(s)
                ek_sayfalar.append(s)
                kuyruk.append({"ad": "BOTAŞ yeni tarife sayfası", "url": s, "isaret": BOTAS_ISARET})
                uyarilar.append(f"- **BOTAŞ yeni bir tarife sayfası açtı**, artık o da izleniyor: {s}")
        o = ozet(belgeler)
        onceki = durum["belge_ozetleri"].get(k["url"])
        durum["belge_ozetleri"][k["url"]] = o
        yeniler = [b for b in belgeler if b not in bilinen]
        for b in yeniler:
            bilinen.add(b)
            if ilk_calisma:
                continue  # ilk gün mevcut belgeleri öğren, alarm verme
            if LIMIT_PDF.search(b.rsplit("/", 1)[-1]):
                yeni_limit_pdfleri.append(b)
            else:
                uyarilar.append(f"- **{k['ad']}** sayfasında yeni belge: {b}")
        if onceki and onceki != ozet([]) and onceki != o and not yeniler:
            uyarilar.append(f"- **{k['ad']}** sayfasındaki belge listesi değişti (belge kaldırılmış olabilir): {k['url']}")

    if KAPSAM != "sayfalar":
        gazeteye_bak(durum, uyarilar, gun)
    if KAPSAM == "gazete":
        yerel_gorev_calisiyor_mu(uyarilar, gun)

    # Yeni limit PDF'leri → yeni revizyon → çekme isteği
    pr_bolumleri: list[str] = []
    if yeni_limit_pdfleri:
        eski_paket = json.loads(json.dumps(paket))
        notlar: list[str] = []
        eklenen: list[dict] = []
        for url in yeni_limit_pdfleri:
            try:
                rev, n = yeni_revizyon(paket, url, gun)
            except Exception as e:  # noqa: BLE001
                uyarilar.append(f"- Yeni sınır PDF'i bulundu ama **okunamadı** ({e}). Elle bakılmalı: {url}")
                continue
            paket["gasLimits"]["revisions"].append(rev)
            paket["gasLimits"]["tableVersion"] = rev["id"]
            eklenen.append(rev)
            notlar += n
        if eklenen:
            paket["publishedAt"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            with tempfile.TemporaryDirectory() as d:
                eski_yol = Path(d) / "eski.json"
                eski_yol.write_text(json.dumps(eski_paket, ensure_ascii=False), "utf-8")
                yeni_yol = Path(d) / "yeni.json"
                yeni_yol.write_text(json.dumps(paket, ensure_ascii=False), "utf-8")
                sonuc = denetle(yeni_yol, eski_yol)
            if sonuc["hatalar"]:
                uyarilar.append("- Yeni sınır tablosu okundu ama **denetimden geçmedi**, yayımlanmadı:\n"
                                + "\n".join(f"  - {h}" for h in sonuc["hatalar"]))
            else:
                PAKET.write_text(json.dumps(paket, ensure_ascii=False, indent=1) + "\n", "utf-8")
                for rev in eklenen:
                    pr_bolumleri.append(
                        f"### Revizyon {rev['id']} ({rev['gecerlilik'][:7]} itibarıyla)\n\n"
                        f"Kaynak: {rev['kaynak']}\n\n{ornek_tablo(eski_paket, rev)}\n")
                if notlar or sonuc["uyarilar"]:
                    pr_bolumleri.append("### Dikkat\n\n" + "\n".join(f"- {x}" for x in notlar + sonuc["uyarilar"]))

    durum["ek_sayfalar"] = sorted(ek_sayfalar)
    durum["bilinen_belgeler"] = sorted(bilinen)
    durum["son_kontrol"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    DURUM.write_text(json.dumps(durum, ensure_ascii=False, indent=1) + "\n", "utf-8")

    if pr_bolumleri:
        (CIKTI / "pr.md").write_text(
            "BOTAŞ yeni kademe sınırları yayımladı. İzleyici PDF'i okudu ve denetimden geçirdi.\n\n"
            + "\n".join(pr_bolumleri)
            + "\n\n**Onaylamak için \"Merge\"e basın.** Birleştirince uygulamalar en geç bir gün içinde yeni sınırları alır.\n",
            "utf-8")
    if uyarilar:
        (CIKTI / "uyari.md").write_text(
            "Günlük kontrol, otomatik işlenemeyen bir değişiklik buldu. Elle bakılmalı:\n\n" + "\n".join(uyarilar) + "\n",
            "utf-8")
    print(f"kontrol bitti: {len(yeni_limit_pdfleri)} yeni limit PDF'i, {len(uyarilar)} uyarı, PR: {bool(pr_bolumleri)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
