# kademe-tablolar

Kademe uygulamasının kullandığı **resmi** doğalgaz kademe sınırları ve enerji tarifeleri.

- Uygulamalar günde bir kez şu dosyayı indirir: `https://kemalllllll.github.io/kademe-tablolar/latest.json`
- Rakamlar yalnızca resmi kaynaklardan (BOTAŞ, EPDK, Resmî Gazete) alınır. Her revizyonun `kaynak` alanında belgenin adresi yazar.

## Nasıl çalışır

1. **Her sabah 07:00** GitHub Actions `izleyici/kontrol.py`'yi çalıştırır.
2. BOTAŞ yeni bir "aylık tüketim limitleri" PDF'i yayımladıysa izleyici onu okur, denetler ve bir **çekme isteği** açar. **Merge = onay**; birleştirince uygulamalar en geç bir gün içinde yeni sınırları alır.
3. Otomatik okunamayan bir değişiklik (yeni tarife belgesi, Resmî Gazete'de EPDK kararı, günlerdir açılmayan kaynak) görürse bir **issue** açar.
4. Elle yapılan her değişiklik de `dogrula.yml` denetiminden geçer.

## Klasörler

| Yol | Ne |
|---|---|
| `docs/latest.json` | Yayımlanan paket (GitHub Pages) |
| `izleyici/kontrol.py` | Günlük kontrol (+ `test_kontrol.py`) |
| `izleyici/botas_limit.py` | BOTAŞ limit PDF ayrıştırıcısı (+ `test_botas_limit.py`, `ornekler/`) |
| `izleyici/durum.json` | Dün ne görüldü (karşılaştırma için) |
| `dogrulama/` | Uygulamanın denetim kodunun kopyası (`motor/`, değiştirmeyin) |

Elle güncelleme: `docs/latest.json`'da değişikliği yapın, ilgili `tableVersion`'ı artırın, çekme isteği açın.
