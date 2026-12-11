// KOPYA: gaz-elektrik/engine/src/remote.ts — değiştirmeyin, motor değişince yeniden kopyalayın.
/**
 * Uzaktan güncellenen tablolar.
 *
 * Sunucu her gün resmi kaynakları (BOTAŞ, EPDK, Resmî Gazete…) kontrol eder ve
 * onaylanan tabloları tek bir paket (latest.json) olarak yayımlar. Uygulama bu paketi
 * indirir; ancak buradaki denetimlerden geçerse ve gömülü kopyadan yeniyse kullanır.
 * Bkz. guncelleme-plani.md.
 */
import { validateGasLimitTable, gasLimitsFor, ilKey, type GasLimitTable, type TariffTable } from './tables.ts';

export interface TableBundle {
  bundleVersion: 1;
  /** ISO tarih-saat: sunucunun paketi yayımladığı an. */
  publishedAt: string;
  gasLimits: GasLimitTable;
  tariff: TariffTable;
}

export interface Tables {
  gasLimits: GasLimitTable;
  tariff: TariffTable;
}

export interface ChosenTables extends Tables {
  /** Her tablonun nereden geldiği. */
  source: { gasLimits: 'gomulu' | 'uzak'; tariff: 'gomulu' | 'uzak' };
}

/** "2026.2" < "2026.3" < "2026.12.05". Parçalar sayı olarak karşılaştırılır. */
export function compareVersions(a: string, b: string): number {
  const pa = a.split('.').map(Number);
  const pb = b.split('.').map(Number);
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
    const d = (pa[i] ?? 0) - (pb[i] ?? 0);
    if (d !== 0) return d;
  }
  return 0;
}

const isNum = (v: unknown, min: number, max: number) => typeof v === 'number' && Number.isFinite(v) && v >= min && v <= max;

/** Tarife tablosunun yapısal ve mantıksal doğruluğu. */
export function validateTariffTable(t: TariffTable): string[] {
  const e: string[] = [];
  if (t?.schemaVersion !== 1) e.push('Tarife: desteklenmeyen şema sürümü');
  if (typeof t?.tableVersion !== 'string') e.push('Tarife: sürüm yok');
  const m = t?.elektrik?.mesken;
  if (!m) {
    e.push('Tarife: elektrik.mesken yok');
  } else {
    const k = m.kademe;
    if (!isNum(k?.gunlukEsikKwh, 1, 100)) e.push('Tarife: günlük eşik geçersiz');
    if (!isNum(k?.dusukTlKwh, 0.1, 50)) e.push('Tarife: düşük kademe fiyatı geçersiz');
    if (!isNum(k?.yuksekTlKwh, 0.1, 50)) e.push('Tarife: yüksek kademe fiyatı geçersiz');
    if (isNum(k?.dusukTlKwh, 0, 50) && isNum(k?.yuksekTlKwh, 0, 50) && k.yuksekTlKwh <= k.dusukTlKwh)
      e.push('Tarife: yüksek kademe düşükten pahalı olmalı');
    if (!isNum(m.kdv, 0, 0.5)) e.push('Tarife: elektrik KDV geçersiz');
    if (!isNum(m.etvOrani, 0, 0.5)) e.push('Tarife: ETV oranı geçersiz');
    if (!isNum(m.enerjiBileseniTlKwh, 0, 50)) e.push('Tarife: enerji bileşeni geçersiz');
  }
  const y = t?.elektrik?.yillikSonKaynakLimitiKwh;
  if (!y || !Object.keys(y).length) e.push('Tarife: yıllık son kaynak limiti yok');
  else
    for (const [yil, kwh] of Object.entries(y)) {
      if (!/^\d{4}$/.test(yil)) e.push(`Tarife: geçersiz yıl ${yil}`);
      if (!isNum(kwh, 500, 20000)) e.push(`Tarife: ${yil} limiti geçersiz`);
    }
  const g = (t as unknown as { dogalgaz?: { kdv: number; referansKwhPerSm3: number; gozlenen: unknown[] } }).dogalgaz;
  if (!g) e.push('Tarife: doğalgaz bölümü yok');
  else {
    if (!isNum(g.kdv, 0, 0.5)) e.push('Tarife: gaz KDV geçersiz');
    if (!isNum(g.referansKwhPerSm3, 8, 13)) e.push('Tarife: kWh/Sm³ katsayısı geçersiz');
    if (!Array.isArray(g.gozlenen) || !g.gozlenen.length) e.push('Tarife: gözlenen gaz fiyatı yok');
    else
      for (const o of g.gozlenen as Array<Record<string, unknown>>) {
        if (typeof o.il !== 'string') e.push('Tarife: gözlenen fiyatta il yok');
        if (!isNum(o.kademe1TlKwh, 0.1, 20)) e.push(`Tarife: ${String(o.il)} Kademe-1 fiyatı geçersiz`);
      }
    const b = (g as { botasToptan?: Record<string, unknown> }).botasToptan;
    if (b !== undefined) {
      if (!isNum(b.kademe1TlSm3, 1, 200) || !isNum(b.kademe2TlSm3, 1, 400)) e.push('Tarife: BOTAŞ toptan fiyatı geçersiz');
      else if ((b.kademe2TlSm3 as number) <= (b.kademe1TlSm3 as number)) e.push('Tarife: BOTAŞ Kademe-2 fiyatı Kademe-1\'den büyük olmalı');
      if (!isNum(b.ustIsilDegerKcalSm3, 8000, 10500)) e.push('Tarife: BOTAŞ ısıl değeri geçersiz');
    }
  }
  return e;
}

/**
 * İnen paketin denetimi. Boş dizi = kullanılabilir.
 * Gömülü tabloyla karşılaştırma da yapılır: uzaktaki gaz tablosu gömülüdeki revizyonların
 * hiçbirini kaybetmemeli (yanlış/eksik yayına karşı).
 */
export function validateBundle(b: unknown, embedded?: Tables): string[] {
  const x = b as TableBundle;
  if (!x || typeof x !== 'object') return ['Paket okunamadı'];
  const e: string[] = [];
  if (x.bundleVersion !== 1) e.push('Desteklenmeyen paket sürümü');
  if (typeof x.publishedAt !== 'string' || Number.isNaN(Date.parse(x.publishedAt))) e.push('Yayın tarihi geçersiz');
  if (!x.gasLimits) e.push('Gaz limit tablosu yok');
  else {
    if (typeof x.gasLimits.tableVersion !== 'string') e.push('Gaz tablosu sürümü yok');
    e.push(...validateGasLimitTable(x.gasLimits));
    if (embedded) {
      const ids = new Set((x.gasLimits.revisions ?? []).map((r) => r.id));
      for (const r of embedded.gasLimits.revisions) if (!ids.has(r.id)) e.push(`Gaz tablosunda ${r.id} revizyonu eksik`);
    }
  }
  if (!x.tariff) e.push('Tarife tablosu yok');
  else e.push(...validateTariffTable(x.tariff));
  return e;
}

/**
 * Kullanılacak tabloları seçer: uzak paket geçerliyse ve tablo gömülüden yeniyse uzaktakini,
 * değilse gömülüyü. Uygulama güncellenip gömülü tablo daha yeni hale gelirse eski önbellek
 * kendiliğinden devre dışı kalır.
 */
export function chooseTables(embedded: Tables, remote?: TableBundle | null): ChosenTables {
  const ok = remote && validateBundle(remote, embedded).length === 0;
  const useGas = !!ok && compareVersions(remote!.gasLimits.tableVersion, embedded.gasLimits.tableVersion) > 0;
  const useTariff = !!ok && compareVersions(remote!.tariff.tableVersion, embedded.tariff.tableVersion) > 0;
  return {
    gasLimits: useGas ? remote!.gasLimits : embedded.gasLimits,
    tariff: useTariff ? remote!.tariff : embedded.tariff,
    source: { gasLimits: useGas ? 'uzak' : 'gomulu', tariff: useTariff ? 'uzak' : 'gomulu' },
  };
}

/** İki tablo seçiminden hangisi daha yeni (yeni paket gerçekten bir şey değiştiriyor mu?). */
export function isNewer(next: Tables, current: Tables): boolean {
  return (
    compareVersions(next.gasLimits.tableVersion, current.gasLimits.tableVersion) > 0 ||
    compareVersions(next.tariff.tableVersion, current.tariff.tableVersion) > 0
  );
}

export interface LimitChange {
  month: string;
  old: number;
  new: number;
}

/** Kullanıcının ilinde, ilgilendiği aylarda değişen sınırlar (bildirim/kart metni için). */
export function limitChangesFor(
  oldTable: GasLimitTable,
  newTable: GasLimitTable,
  il: string,
  months: string[],
): LimitChange[] {
  if (!oldTable.iller[ilKey(il)] || !newTable.iller[ilKey(il)]) return [];
  const a = gasLimitsFor(oldTable, il).limits;
  const b = gasLimitsFor(newTable, il).limits;
  return months
    .filter((m) => a[m] !== undefined && b[m] !== undefined && Math.abs(a[m] - b[m]) >= 0.01)
    .map((m) => ({ month: m, old: a[m], new: b[m] }));
}
