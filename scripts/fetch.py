"""Fetch Taiwan jewellers' association gold prices (TWD per 錢) and merge into data/prices.json.

Source: goldlegend.com history page, which embeds the last year of daily buy/sell prices.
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


def merge(old: list[dict], new: list[dict]) -> list[dict]:
    by_date = {r["date"]: r for r in old} | {r["date"]: r for r in new}
    cutoff = (datetime.now(TAIPEI) - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    return [by_date[d] for d in sorted(by_date) if d >= cutoff]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "data"))
    args = ap.parse_args()

    req = urllib.request.Request(SOURCE_URL, headers={"User-Agent": "Mozilla/5.0 (tw-gold-price)"})
    with urllib.request.urlopen(req, timeout=30) as res:
        html = res.read().decode("utf-8")
    try:
        rows = parse(html)
    except ValueError as e:
        print(f"parse failed: {e}", file=sys.stderr)
        return 1

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "prices.json"
    old = json.loads(path.read_text())["prices"] if path.exists() else []
    prices = merge(old, rows)
    path.write_text(json.dumps({
        "updated_at": datetime.now(TAIPEI).isoformat(timespec="minutes"),
        "source": SOURCE_URL,
        "unit": "TWD/錢",
        "prices": prices,
    }, ensure_ascii=False, separators=(",", ":")))
    print(f"wrote {len(prices)} days, latest {prices[-1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
