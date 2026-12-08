// KOPYA: gaz-elektrik/engine/src/dates.ts — değiştirmeyin, motor değişince yeniden kopyalayın.
// Tarihler 'YYYY-MM-DD', aylar 'YYYY-MM' biçiminde tutulur. Tüm hesap UTC gün bazındadır.

const DAY_MS = 86_400_000;

export function parseDate(s: string): number {
  const [y, m, d] = s.split('-').map(Number);
  return Date.UTC(y, m - 1, d);
}

export function formatDate(t: number): string {
  return new Date(t).toISOString().slice(0, 10);
}

export function addDays(date: string, n: number): string {
  return formatDate(parseDate(date) + n * DAY_MS);
}

/** b - a, gün olarak. */
export function daysBetween(a: string, b: string): number {
  return Math.round((parseDate(b) - parseDate(a)) / DAY_MS);
}

export function monthOf(date: string): string {
  return date.slice(0, 7);
}

export function daysInMonth(month: string): number {
  const [y, m] = month.split('-').map(Number);
  return new Date(Date.UTC(y, m, 0)).getUTCDate();
}

/** [start, end) aralığındaki günleri takvim aylarına böler. */
export function splitByMonth(start: string, end: string): { month: string; days: number }[] {
  const out: { month: string; days: number }[] = [];
  let cursor = start;
  while (parseDate(cursor) < parseDate(end)) {
    const month = monthOf(cursor);
    const nextMonthStart = addDays(`${month}-01`, daysInMonth(month));
    const segEnd = parseDate(nextMonthStart) < parseDate(end) ? nextMonthStart : end;
    out.push({ month, days: daysBetween(cursor, segEnd) });
    cursor = segEnd;
  }
  return out;
}

/** Takvimde bir ay sonrası; hedef ayda o gün yoksa ayın son günü (31 Ocak → 28/29 Şubat). */
export function addMonths(date: string, n: number): string {
  const [y, m, d] = date.split('-').map(Number);
  const target = `${new Date(Date.UTC(y, m - 1 + n, 1)).toISOString().slice(0, 7)}`;
  return `${target}-${String(Math.min(d, daysInMonth(target))).padStart(2, '0')}`;
}
