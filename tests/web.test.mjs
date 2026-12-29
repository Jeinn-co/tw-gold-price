// Offline checks for the page's pure modules. Run: node --test tests/*.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { DAY, createDateWindow, describeWindow, panWindow, recentWindow, zoomWindow } from "../js/date-window.js";
import { CURRENCIES, SHOPS, loadSnapshot, pawnOf, recoveryOf } from "../js/snapshot.js";

const days = (n) => Array.from({ length: n }, (_, i) => ({ t: i * DAY, value: 100 + i }));
const value = (row) => row.value;

test("a new chart opens on the last six months, or everything when history is shorter", () => {
  assert.deepEqual(recentWindow(days(400), 6), { start: 399 * DAY - 6 * 30.44 * DAY, end: 399 * DAY });
  assert.deepEqual(recentWindow(days(30), 6), { start: 0, end: 29 * DAY });
});

test("zoom keeps the pivot date in place and stops at one week", () => {
  const data = days(400);
  const visible = { start: 100 * DAY, end: 200 * DAY };
  const zoomed = zoomWindow(data, visible, 0.5, 0.5);
  assert.deepEqual(zoomed, { start: 125 * DAY, end: 175 * DAY });
  assert.equal(zoomWindow(data, visible, 0.001, 0.5).end - zoomWindow(data, visible, 0.001, 0.5).start, 7 * DAY);
  assert.equal(zoomWindow(data, { start: 0, end: 399 * DAY }, 2, 0.5), null); // already showing everything
});

test("pan stops at either end of the history", () => {
  const data = days(100);
  assert.deepEqual(panWindow(data, { start: 50 * DAY, end: 99 * DAY }, 0.5), null);
  assert.deepEqual(panWindow(data, { start: 10 * DAY, end: 20 * DAY }, -5), { start: 0, end: 10 * DAY });
});

test("presets, the pressed preset and the summary come from the window alone", () => {
  const data = days(200); // about 6.5 months of history
  const view = describeWindow(data, recentWindow(data, 3), value);
  const byMonths = Object.fromEntries(view.presets.map((p) => [p.months, p]));
  assert.equal(byMonths[60].hidden, true);
  assert.equal(byMonths[12].disabled, true);
  assert.equal(byMonths[12].hidden, false); // short presets stay visible, just disabled
  assert.equal(byMonths[6].disabled, false);
  assert.equal(view.pressedMonths, 3);
  assert.equal(view.summary.high.value, 299);
  assert.equal(view.summary.change, view.summary.last.value - view.summary.first.value);
  assert.equal(describeWindow(data, { start: 5 * DAY, end: 5 * DAY }, value).summary, null); // one point is not a period
});

test("each history key keeps its own window, and switching stops the transition", () => {
  const drawn = [];
  const queued = [];
  const frames = { request: (f) => queued.push(f), cancel: () => queued.splice(0), now: () => 0, reducedMotion: () => false };
  const windows = createDateWindow((range, final) => drawn.push({ range, final }), frames);
  const gold = days(400);
  windows.use("gold", gold);
  windows.preset(1, windows.current());
  assert.equal(queued.length, 1); // animating towards one month
  windows.use("USD", days(50));
  assert.equal(queued.length, 0);
  windows.accept({ start: DAY, end: 10 * DAY });
  windows.use("gold", gold);
  assert.deepEqual(windows.current(), recentWindow(gold, 1));
  windows.use("USD", days(50));
  assert.deepEqual(windows.current(), { start: DAY, end: 10 * DAY });
  assert.ok(drawn.at(-1).final);
});

test("the published snapshot loads into rows for every currency it carries", () => {
  const raw = JSON.parse(readFileSync(new URL("../data/prices.json", import.meta.url)));
  for (const code of Object.keys(raw.fx ?? {})) assert.ok(code in CURRENCIES, `${code} is missing from CURRENCIES`);
  const snapshot = loadSnapshot(raw);
  assert.equal(snapshot.gold.length, raw.prices.length);
  assert.equal(snapshot.gold[0].pawn, pawnOf(raw.prices[0].sell));
  assert.ok(snapshot.gold.every((row, i, rows) => i === 0 || row.t > rows[i - 1].t));
  for (const code of snapshot.currencies) assert.ok(snapshot.fx[code].every((row) => Number.isFinite(row.t) && row.rate > 0));
  assert.ok(Number.isFinite(snapshot.updatedAt));
});

test("the page and fetch.py maintain the same currencies", () => {
  const fetchPy = readFileSync(new URL("../scripts/fetch.py", import.meta.url), "utf8");
  const range = fetchPy.match(/^FX_RANGE = \{(.*)\}$/m);
  assert.ok(range, "FX_RANGE not found in scripts/fetch.py");
  const codes = [...range[1].matchAll(/"([A-Z]{3})"/g)].map((m) => m[1]);
  assert.deepEqual(codes.toSorted(), Object.keys(CURRENCIES).toSorted());
});

test("the jewelry estimate is 80% of the sell price, rounded to NT$100", () => {
  assert.equal(pawnOf(14740), 11800);
});

test("the resale estimate is 89.1% of the sell price, rounded to NT$10", () => {
  assert.equal(recoveryOf(14850), 13230);
});

test("each shop's buy-in price joins the gold row of the same date, or is null without a quote", () => {
  const prices = [{ date: "2026-12-21", sell: 15060, buy: 14360 }, { date: "2026-12-22", sell: 14830, buy: 14130 }];
  const { gold } = loadSnapshot({ prices, shops: { jintai: [{ date: "2026-12-21", price: 13390 }] } });
  assert.deepEqual(gold.map((row) => row.jintai), [13390, null]);
  assert.deepEqual(gold.map((row) => row.jiujiu), [null, null]);
});

test("the page and fetch.py collect the same shops", () => {
  const fetchPy = readFileSync(new URL("../scripts/fetch.py", import.meta.url), "utf8");
  const block = fetchPy.match(/^SHOPS: .* = \{([\s\S]*?)^\}/m);
  assert.ok(block, "SHOPS not found in scripts/fetch.py");
  assert.deepEqual([...block[1].matchAll(/^ {4}"(\w+)":/gm)].map((m) => m[1]), SHOPS);
});
