// Reads data/prices.json (written by scripts/fetch.py) into chart rows.
// Each currency is defined once here; fetch.py's FX_RANGE lists the same codes.

export const GOLD_POSTED_AT = "10:00"; // reference prices are posted at 10:00 Taipei time

export const CURRENCIES = {
  USD: { digits: 3, axisDigits: 1, postedAt: "16:00" },
  JPY: { digits: 5, axisDigits: 3, postedAt: "16:00" },
  EUR: { digits: 3, axisDigits: 2, postedAt: "16:00" },
  HKD: { digits: 4, axisDigits: 3, postedAt: "16:00" },
  GBP: { digits: 3, axisDigits: 2, postedAt: "16:00" },
};

export const FX_CHOICES = ["USD", "JPY", "EUR", "HKD", "GBP"];

export const pawnOf = (sell) => Math.round((sell * 0.8) / 100) * 100;

const taipei = (date, time) => Date.parse(`${date}T${time}:00+08:00`);

// { gold: [{t, sell, buy, pawn}], fx: {USD: [{t, rate}], …}, currencies: codes that have rates, updatedAt }
export function loadSnapshot(data) {
  const gold = data.prices.map((p) => ({ t: taipei(p.date, GOLD_POSTED_AT), sell: p.sell, buy: p.buy, pawn: pawnOf(p.sell) }));
  const fx = {};
  for (const [code, { postedAt }] of Object.entries(CURRENCIES)) {
    fx[code] = (data.fx?.[code] ?? []).map((r) => ({ t: taipei(r.date, postedAt), rate: r.rate }));
  }
  return {
    gold,
    fx,
    currencies: Object.keys(CURRENCIES).filter((code) => fx[code].length),
    updatedAt: Date.parse(data.updated_at),
  };
}
