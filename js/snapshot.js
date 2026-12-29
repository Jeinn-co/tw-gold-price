// Reads data/prices.json (written by scripts/fetch.py) into chart rows.
// The page's currencies, in picker order; fetch.py's FX_RANGE must list the same codes (tests/web.test.mjs checks).

export const GOLD_POSTED_AT = "10:00"; // reference prices are posted at 10:00 Taipei time
export const INTL_POSTED_AT = "10:00"; // keep Taipei calendar date aligned with trading date

export const CURRENCIES = {
  USD: { digits: 3, axisDigits: 1, postedAt: "16:00" },
  JPY: { digits: 5, axisDigits: 3, postedAt: "16:00" },
  EUR: { digits: 3, axisDigits: 2, postedAt: "16:00" },
  HKD: { digits: 4, axisDigits: 3, postedAt: "16:00" },
  GBP: { digits: 3, axisDigits: 2, postedAt: "16:00" },
};

export const pawnOf = (sell) => Math.round((sell * 0.8) / 100) * 100;
export const recoveryOf = (sell) => Math.round((sell * 0.891) / 10) * 10;
export const SHOPS = ["jintai", "jiujiu"]; // shops whose buy-in price is charted; keys match fetch.py SHOPS

const taipei = (date, time) => Date.parse(`${date}T${time}:00+08:00`);

// { gold: [{t, sell, buy, recovery, pawn, jintai, jiujiu}] (a shop is null on days it has no quote), intl: [{t, price}], fx: {USD: [{t, rate}], …}, currencies: codes that have rates, updatedAt }
export function loadSnapshot(data) {
  const quotes = SHOPS.map((shop) => [shop, new Map((data.shops?.[shop] ?? []).map((r) => [r.date, r.price]))]);
  const gold = data.prices.map((p) => ({
    t: taipei(p.date, GOLD_POSTED_AT), sell: p.sell, buy: p.buy, recovery: recoveryOf(p.sell), pawn: pawnOf(p.sell),
    ...Object.fromEntries(quotes.map(([shop, byDate]) => [shop, byDate.get(p.date) ?? null])),
  }));
  const intl = (data.intl ?? []).map((p) => ({ t: taipei(p.date, INTL_POSTED_AT), price: p.price }));
  const fx = {};
  for (const [code, { postedAt }] of Object.entries(CURRENCIES)) {
    fx[code] = (data.fx?.[code] ?? []).map((r) => ({ t: taipei(r.date, postedAt), rate: r.rate }));
  }
  return {
    gold,
    intl,
    fx,
    currencies: Object.keys(CURRENCIES).filter((code) => fx[code].length),
    updatedAt: Date.parse(data.updated_at),
  };
}
