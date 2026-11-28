"""Fetch Taiwan jewellers' association gold prices (TWD per 錢) and merge into data/prices.json.

Source: goldlegend.com history page, which embeds the last year of daily buy/sell prices.
USD/TWD: Central Bank of the Republic of China (Taiwan) open data, daily interbank closing rate (no token needed).
CNY/TWD: Taiwan Futures Exchange (TAIFEX) open data, daily reference rate (no token needed).
Only currencies with an officially published NT$ rate are kept; nothing is converted through the US dollar.
Neither source publishes buy/sell rates.
Exits non-zero before writing anything when the page cannot be parsed, so the published data stays as it was.
"""

import argparse
import json
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

SOURCE_URL = "https://www.goldlegend.com/tw/price/history"
TAIPEI = timezone(timedelta(hours=8))
KEEP_DAYS = 5 * 366  # keep at most five years
ROOT = Path(__file__).resolve().parent.parent
FX_URL = "https://cpx.cbc.gov.tw/api/OpenData/FTDOpenData_Day"
TAIFEX_URL = "https://openapi.taifex.com.tw/v1/DailyForeignExchangeRates"
# plausible NT$ per one unit; anything outside means the feed changed, so we refuse it
FX_RANGE = {"USD": (20, 50), "CNY": (3, 7)}


def parse_series(html: str, name: str) -> dict[str, int]:
    m = re.search(rf"var {name} = \[(.*?)\];", html, re.S)
    if not m:
        raise ValueError(f"series '{name}' not found on page")
    out = {}
    for ts, price in re.findall(r"\[\s*(\d+),\s*(\d+)\s*\]", m.group(1)):
        day = datetime.fromtimestamp(int(ts) / 1000, TAIPEI).strftime("%Y-%m-%d")
        out[day] = int(price)  # a later intraday update on the same day wins
    return out


def parse(html: str) -> list[dict]:
    buy, sell = parse_series(html, "buy"), parse_series(html, "sell")
    if len(sell) < 30:
        raise ValueError(f"only {len(sell)} days parsed; page layout may have changed")
    rows = []
    for day in sorted(sell.keys() & buy.keys()):
        s, b = sell[day], buy[day]
        if not (1000 < b <= s < 100000):
            raise ValueError(f"implausible price on {day}: sell={s} buy={b}")
        rows.append({"date": day, "sell": s, "buy": b})
    return rows


def iso(day: str) -> str:
    return f"{day[:4]}-{day[4:6]}-{day[6:]}"


def checked(ccy: str, rows: list[dict], min_days: int) -> list[dict]:
    lo, hi = FX_RANGE[ccy]
    for r in rows:
        if not lo < r["rate"] < hi:
            raise ValueError(f"implausible {ccy}/TWD on {r['date']}: {r['rate']}")
    if len(rows) < min_days:
        raise ValueError(f"only {len(rows)} {ccy} days parsed")
    return rows


def parse_fx(records: list[dict]) -> list[dict]:
    """Central bank USD/TWD."""
    return checked("USD", [{"date": iso(r["日期"]), "rate": float(r["NTD_USD"])} for r in records], 30)


def parse_taifex(records: list[dict]) -> dict[str, list[dict]]:
    """TAIFEX RMB/NTD, the one TAIFEX rate quoted directly in NT$ besides USD."""
    return {"CNY": checked("CNY", [{"date": iso(r["Date"]), "rate": float(r["RMB/NTD"])} for r in records], 10)}


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (tw-gold-price)"})
    with urllib.request.urlopen(req, timeout=30) as res:
        return res.read()


def merge(old: list[dict], new: list[dict]) -> list[dict]:
    by_date = {r["date"]: r for r in old} | {r["date"]: r for r in new}
    cutoff = (datetime.now(TAIPEI) - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    return [by_date[d] for d in sorted(by_date) if d >= cutoff]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "data"))
    args = ap.parse_args()

    html = get(SOURCE_URL).decode("utf-8")
    try:
        rows = parse(html)
    except ValueError as e:
        print(f"parse failed: {e}", file=sys.stderr)
        return 1

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "prices.json"
    saved = json.loads(path.read_text()) if path.exists() else {}
    prices = merge(saved.get("prices", []), rows)
    # exchange rates are a bonus: if a source is down, keep the rates we already have and still publish gold
    fx = {k: v for k, v in saved.get("fx", {}).items() if k in FX_RANGE}  # drop currencies we no longer publish
    try:
        fx["USD"] = merge(fx.get("USD", []), parse_fx(json.loads(get(FX_URL))))
    except Exception as e:  # noqa: BLE001
        print(f"USD/TWD (central bank) fetch failed, keeping previous rates: {e}", file=sys.stderr)
    try:
        for ccy, rows_ in parse_taifex(json.loads(get(TAIFEX_URL))).items():
            fx[ccy] = merge(fx.get(ccy, []), rows_)
    except Exception as e:  # noqa: BLE001
        print(f"TAIFEX fetch failed, keeping previous rates: {e}", file=sys.stderr)
    # prices.json is the site's cache: leave it untouched when nothing changed, so the workflow commits and deploys nothing
    if prices == saved.get("prices") and fx == saved.get("fx"):
        print(f"no change: {len(prices)} days, latest {prices[-1]}")
        return 0
    path.write_text(json.dumps({
        "updated_at": datetime.now(TAIPEI).isoformat(timespec="minutes"),
        "source": SOURCE_URL,
        "unit": "TWD/錢",
        "prices": prices,
        "fx_sources": {"USD": FX_URL, "CNY": TAIFEX_URL},
        "fx": fx,
    }, ensure_ascii=False, separators=(",", ":")))
    print(f"wrote {len(prices)} days, latest {prices[-1]}")
    for ccy, rows_ in fx.items():
        print(f"  {ccy}/TWD {len(rows_)} days, latest {rows_[-1] if rows_ else None}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
