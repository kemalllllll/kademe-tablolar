#!/usr/bin/env bash
# kontrol.py'nin çıktısına göre: durum dosyasını kaydet, onay için çekme isteği aç, uyarı varsa issue aç.
set -euo pipefail

git config user.name "kademe-izleyici"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
TARIH=$(TZ=Europe/Istanbul date +%F)

# 1) Yeni sınır tablosu → ayrı dalda çekme isteği (onay = Merge)
if [[ -f cikti/pr.md ]]; then
  DAL="guncelleme/$TARIH"
  if git ls-remote --exit-code --heads origin "$DAL" >/dev/null 2>&1; then
    echo "$DAL zaten var, yeni çekme isteği açılmadı"
  else
    git checkout -b "$DAL"
    git add docs/latest.json
    git commit -m "BOTAŞ yeni kademe sınırları ($TARIH)"
    git push origin "$DAL"
    gh pr create --base main --head "$DAL" \
      --title "Yeni kademe sınırları: onay bekliyor ($TARIH)" \
      --body-file cikti/pr.md
    git checkout main
  fi
fi

# 2) Ne görüldüğü (durum) doğrudan ana dala; paket dosyası burada değişmez
git checkout main -- docs/latest.json 2>/dev/null || true
git add izleyici/durum*.json
if ! git diff --cached --quiet; then
  git commit -m "Günlük kontrol $TARIH"
  git pull --rebase origin main # öbür kontrol araya kayıt eklemiş olabilir
  git push origin main
fi

# 3) Otomatik işlenemeyen değişiklik → issue
if [[ -f cikti/uyari.md ]]; then
  gh issue create --title "Kontrol edilmeli ($TARIH)" --body-file cikti/uyari.md
fi
