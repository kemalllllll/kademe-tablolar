#!/usr/bin/env bash
# BOTAŞ ve İGDAŞ kontrolü; sahibinin bilgisayarında Windows zamanlanmış göreviyle her gün çalışır.
# Bu klasör yalnız göreve aittir: her çalışmada GitHub'daki son hâle döndürülür, içinde elle değişiklik yapmayın.
set -euo pipefail

# Fonksiyon içinde: git reset bu dosyayı çalışırken yenileyebilir, bash hepsini baştan okumuş olsun.
ana() {
cd "$(dirname "$0")/.."
mkdir -p gunluk
exec > >(tee "gunluk/$(date +%F).log") 2>&1
echo "başladı: $(date '+%F %T')"
export PYTHONUTF8=1 IZLEYICI_KAPSAM=sayfalar GIT_TERMINAL_PROMPT=0

git fetch -q origin main
git checkout -q -f main
git reset -q --hard origin/main
rm -rf cikti

python izleyici/test_botas_limit.py
python izleyici/test_kontrol.py > /dev/null
python izleyici/kontrol.py
bash izleyici/yayinla.sh
find gunluk -name '*.log' -mtime +60 -delete
echo "bitti: $(date '+%F %T')"
}

ana "$@"; exit
