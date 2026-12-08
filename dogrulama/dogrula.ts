/**
 * Yayımlanacak paketi denetler (uygulamanın cihazda yaptığı denetimin aynısı + sıçrama kontrolü).
 *
 *   node dogrulama/dogrula.ts <yeni.json> [<eski.json>]
 *
 * Çıktı (stdout, JSON): { hatalar: string[], uyarilar: string[] }
 * Hata varsa çıkış kodu 1: paket yayımlanmamalı.
 * Uyarılar engellemez; onaylayan kişiye çekme isteğinde gösterilir.
 */
import { readFileSync } from 'node:fs';
import { compareVersions, validateBundle, type TableBundle } from './motor/remote.ts';
import { gasLimitsFor } from './motor/tables.ts';

const [yeniYol, eskiYol] = process.argv.slice(2);
const yeni = JSON.parse(readFileSync(yeniYol, 'utf-8')) as TableBundle;
const eski = eskiYol ? (JSON.parse(readFileSync(eskiYol, 'utf-8')) as TableBundle) : null;

const hatalar = validateBundle(yeni, eski ? { gasLimits: eski.gasLimits, tariff: eski.tariff } : undefined);
const uyarilar: string[] = [];

if (eski && !hatalar.length) {
  const gazDegisti = JSON.stringify(yeni.gasLimits) !== JSON.stringify(eski.gasLimits);
  const tarifeDegisti = JSON.stringify(yeni.tariff) !== JSON.stringify(eski.tariff);
  if (gazDegisti && compareVersions(yeni.gasLimits.tableVersion, eski.gasLimits.tableVersion) <= 0)
    hatalar.push('Gaz tablosu değişmiş ama sürüm numarası artmamış (uygulamalar almaz)');
  if (tarifeDegisti && compareVersions(yeni.tariff.tableVersion, eski.tariff.tableVersion) <= 0)
    hatalar.push('Tarife değişmiş ama sürüm numarası artmamış (uygulamalar almaz)');

  // Sıçrama kontrolü: yeni revizyonlardaki her değer, aynı ayın önceki değerine (ya da geçen yılın aynı ayına) göre
  const eskiIds = new Set(eski.gasLimits.revisions.map((r) => r.id));
  // Yalnızca bilgi: BOTAŞ'ın 30 Ekim 2026 güncellemesinde 115 değer %50'den fazla değişmişti (Erzurum Kasım 190 → 507).
  for (const r of yeni.gasLimits.revisions.filter((x) => !eskiIds.has(x.id))) {
    const buyukler: { metin: string; oran: number }[] = [];
    for (const [il, aylar] of Object.entries(r.limits)) {
      const once = gasLimitsFor(eski.gasLimits, il).limits;
      for (const [ay, v] of Object.entries(aylar)) {
        const onceki = once[ay] ?? once[`${Number(ay.slice(0, 4)) - 1}${ay.slice(4)}`];
        if (onceki === undefined) continue;
        const oran = Math.abs(v - onceki) / onceki;
        if (oran > 0.5) buyukler.push({ metin: `${il} ${ay}: ${onceki} → ${v} (%${Math.round(oran * 100)})`, oran });
      }
    }
    if (buyukler.length) {
      buyukler.sort((a, b) => b.oran - a.oran);
      uyarilar.push(
        `${r.id}: ${buyukler.length} değer %50'den fazla değişti (bilgi amaçlı). En büyükleri: ` +
          buyukler.slice(0, 5).map((x) => x.metin).join('; '),
      );
    }
  }
}

console.log(JSON.stringify({ hatalar, uyarilar }, null, 2));
process.exit(hatalar.length ? 1 : 0);
