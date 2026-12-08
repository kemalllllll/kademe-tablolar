// KOPYA: gaz-elektrik/engine/src/types.ts — değiştirmeyin, motor değişince yeniden kopyalayın.
export interface MeterReading {
  date: string; // YYYY-MM-DD
  value: number; // sayaç endeksi (m³ ya da kWh)
}

/** Dağıtım şirketinin resmi okuma dönemi: tüketim [start, end) aralığına aittir. */
export interface BillingPeriod {
  start: string;
  end: string;
}

/** Vergiler ve dağıtım bedeli dahil nihai fiyatlar (TL/m³). */
export interface GasPrices {
  tier1: number;
  tier2: number;
}

/** İlin aylık konut limitleri, Sm³. Anahtar 'YYYY-MM'. */
export type MonthlyGasLimits = Record<string, number>;

/** Kombiye ek elektrikli ısıtıcı. */
export type ElectricHeater =
  | {
      kind: 'klima';
      name?: string;
      /** Isıtma kapasitesi, kW termal (BTU/h ÷ 3412). */
      heatingKw: number;
      /** 7°C dış sıcaklıktaki COP (inverter ~3.2, eski on/off ~2.5). */
      ratedCop: number;
      /** Günde en çok kaç saat çalıştırılabilir (konfor ve kullanım). */
      maxHoursPerDay: number;
    }
  | {
      /** UFO, karbon, halojen, yağlı radyatör, fanlı ısıtıcı: 1 kWh elektrik → 1 kWh ısı. Tek oda ısıtır. */
      kind: 'rezistans';
      name?: string;
      /** Etiket gücü, kW (2000 W → 2). */
      powerKw: number;
      maxHoursPerDay: number;
    };

export interface HeatingEquipment {
  /** Kombi verimi (yoğuşmalı ~0.95, standart ~0.88). */
  boilerEfficiency: number;
  /** Boş liste: yalnızca kombi. */
  heaters: ElectricHeater[];
}
