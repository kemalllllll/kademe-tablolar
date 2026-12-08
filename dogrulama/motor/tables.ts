// KOPYA: gaz-elektrik/engine/src/tables.ts — değiştirmeyin, motor değişince yeniden kopyalayın.
// Uzaktan güncellenen tablolar: BOTAŞ gaz limitleri ve tarife. Uygulama gömülü kopyayla başlar,
// yeni sürüm indirilirse onu kullanır. Bu modül tabloları doğrular ve motorun beklediği biçime çevirir.

import { addMonths } from './dates.ts';
import type { MonthlyGasLimits } from './types.ts';

export interface GasLimitRevision {
  id: string;
  /** BOTAŞ'ın yayın tarihi (bilinmiyorsa null). */
  yayin: string | null;
  gecerlilik: string;
  kaynak: string;
  not?: string;
  /** il anahtarı → { 'YYYY-MM': Sm³ } */
  limits: Record<string, Record<string, number>>;
}

export interface GasLimitTable {
  schemaVersion: 1;
  tableVersion: string;
  unit: 'Sm3/ay';
  revisions: GasLimitRevision[];
  /** il anahtarı → görünen ad */
  iller: Record<string, string>;
}

export interface ElectricTariff {
  mesken: {
    kademe: { gunlukEsikKwh: number; dusukTlKwh: number; yuksekTlKwh: number };
    kdv: number;
    etvOrani: number;
    enerjiBileseniTlKwh: number;
  };
  yillikSonKaynakLimitiKwh: Record<string, number>;
}

export interface TariffTable {
  schemaVersion: 1;
  tableVersion: string;
  elektrik: ElectricTariff;
}

/** "İSTANBUL", "Afyon", "kahramanmaraş" → tablo anahtarı. */
export function ilKey(name: string): string {
  const key = name
    .trim()
    .toLocaleLowerCase('tr-TR')
    .replace(/[çğıöşü]/g, (c) => ({ ç: 'c', ğ: 'g', ı: 'i', ö: 'o', ş: 's', ü: 'u' })[c]!)
    .replace(/\s+/g, '-');
  return key === 'afyon' ? 'afyonkarahisar' : key;
}

/** Tablonun yapısal doğruluğu; uzaktan inen dosya bu kontrolden geçmezse gömülü kopya kullanılır. */
export function validateGasLimitTable(t: GasLimitTable): string[] {
  const errors: string[] = [];
  if (t.schemaVersion !== 1) errors.push('Desteklenmeyen şema sürümü');
  const iller = Object.keys(t.iller ?? {});
  if (iller.length !== 81) errors.push(`81 il bekleniyordu, ${iller.length} var`);
  for (const r of t.revisions ?? []) {
    for (const il of iller) {
      if (!r.limits[il]) errors.push(`${r.id}: ${il} eksik`);
    }
    for (const [il, months] of Object.entries(r.limits)) {
      for (const [m, v] of Object.entries(months)) {
        if (!/^\d{4}-\d{2}$/.test(m)) errors.push(`${r.id}/${il}: geçersiz ay ${m}`);
        if (!(typeof v === 'number' && v > 0 && v < 2000)) errors.push(`${r.id}/${il}/${m}: geçersiz limit ${v}`);
      }
    }
  }
  return errors;
}

export interface ResolvedLimits {
  limits: MonthlyGasLimits;
  /** Henüz yayımlanmamış, geçen yılın aynı ayından kopyalanan aylar. Kullanıcıya "tahmini" gösterilir. */
  estimatedMonths: string[];
  /** Her ay için hangi revizyondan geldiği. */
  revisionOf: Record<string, string>;
}

/**
 * Bir ilin aylık limitleri. Revizyonlar sırayla uygulanır, sonraki öncekini ezer.
 * asOf verilirse o tarihte henüz yayımlanmamış revizyonlar yok sayılır (geçmiş faturaları yeniden hesaplamak için).
 * months verilirse eksik aylar geçen yılın aynı ayından tahmin edilir (örn. Aralık–Ocak geçişli dönem, Ocak limiti yayımlanmadan).
 */
export function gasLimitsFor(
  table: GasLimitTable,
  il: string,
  opts: { asOf?: string; months?: string[] } = {},
): ResolvedLimits {
  const key = ilKey(il);
  if (!table.iller[key]) throw new Error(`Bilinmeyen il: ${il}`);
  const limits: MonthlyGasLimits = {};
  const revisionOf: Record<string, string> = {};
  for (const r of table.revisions) {
    if (opts.asOf && r.yayin && r.yayin > opts.asOf) continue;
    for (const [m, v] of Object.entries(r.limits[key] ?? {})) {
      limits[m] = v;
      revisionOf[m] = r.id;
    }
  }
  const estimatedMonths: string[] = [];
  for (const m of opts.months ?? []) {
    if (limits[m] !== undefined) continue;
    const prev = addMonths(`${m}-01`, -12).slice(0, 7);
    if (limits[prev] === undefined) throw new Error(`${table.iller[key]} için ${m} limiti yok ve tahmin edilemiyor`);
    limits[m] = limits[prev];
    revisionOf[m] = `tahmin:${prev}`;
    estimatedMonths.push(m);
  }
  return { limits, estimatedMonths, revisionOf };
}

/** Takvim yılının son kaynak (SKTT) limiti; yıl tabloda yoksa en son bilinen yılınki. */
export function annualElectricLimit(t: TariffTable, year: number): { kwh: number; estimated: boolean } {
  const table = t.elektrik.yillikSonKaynakLimitiKwh;
  if (table[String(year)] !== undefined) return { kwh: table[String(year)], estimated: false };
  const known = Object.keys(table).map(Number).filter((y) => y < year).sort((a, b) => b - a);
  if (!known.length) throw new Error(`${year} için elektrik limiti yok`);
  return { kwh: table[String(known[0])], estimated: true };
}

export interface ElectricBill {
  lowKwh: number;
  highKwh: number;
  /** KDV ve ETV hariç enerji bedeli. */
  energyCostTl: number;
  /** ETV + KDV dahil yaklaşık fatura. */
  approxTotalTl: number;
  /** Bir sonraki kWh'in KDV dahil fiyatı (karar motoru için). */
  marginalTlKwh: number;
}

/**
 * Mesken tek zamanlı fatura içi kademe: gün × eşik kadarı düşük, üstü yüksek fiyattan.
 * Varsayım: yalnızca aşan kısım yüksek fiyattan (doğrulanmalı).
 */
export function electricBill(t: TariffTable, kwh: number, days: number): ElectricBill {
  const { kademe, kdv, etvOrani, enerjiBileseniTlKwh } = t.elektrik.mesken;
  const threshold = kademe.gunlukEsikKwh * days;
  const lowKwh = Math.min(kwh, threshold);
  const highKwh = Math.max(0, kwh - threshold);
  const energyCostTl = lowKwh * kademe.dusukTlKwh + highKwh * kademe.yuksekTlKwh;
  const etv = kwh * enerjiBileseniTlKwh * etvOrani;
  const marginalBase = highKwh > 0 ? kademe.yuksekTlKwh : kademe.dusukTlKwh;
  return {
    lowKwh,
    highKwh,
    energyCostTl,
    approxTotalTl: (energyCostTl + etv) * (1 + kdv),
    marginalTlKwh: (marginalBase + enerjiBileseniTlKwh * etvOrani) * (1 + kdv),
  };
}

/** İl merkezi koordinatları ve aylık sıcaklık normalleri (engine/data/iller.json). */
export interface IlInfo {
  ad: string;
  lat: number;
  lon: number;
  rakim?: number;
  /** İl merkezi il adından farklıysa (Kocaeli → İzmit). */
  merkez?: string;
  normalC: number[];
  sapmaC: number[];
}

export interface IlTable {
  schemaVersion: 1;
  kaynak: string;
  iller: Record<string, IlInfo>;
}

export function ilInfo(table: IlTable, il: string): IlInfo {
  const info = table.iller[ilKey(il)];
  if (!info) throw new Error(`Bilinmeyen il: ${il}`);
  return info;
}
