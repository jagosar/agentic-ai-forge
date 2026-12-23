// The electricity bill of a month.

const WH_PER_KWH = 1000;

/** Cents per kilowatt-hour: `low` up to `stepWh` watt-hours of the month, `high` beyond. */
export type Tariff = { readonly stepWh: number; readonly low: number; readonly high: number };

/** The cost of the month in cents, rounded to the nearest one, halves up. */
export function monthlyCost(dailyWh: readonly number[], tariff: Tariff): number {
  const used = dailyWh.reduce((sum, reading) => sum + reading, 0);
  const cheap = Math.min(used, tariff.stepWh);
  const scaled = cheap * tariff.low + (used - cheap) * tariff.high;
  return Math.floor((scaled + WH_PER_KWH / 2) / WH_PER_KWH);
}

/** The index of the highest reading, the first of a tie; -1 with no readings. */
export function peakDay(dailyWh: readonly number[]): number {
  let best = -1;
  dailyWh.forEach((reading, day) => {
    if (best < 0 || reading > dailyWh[best]) {
      best = day;
    }
  });
  return best;
}
