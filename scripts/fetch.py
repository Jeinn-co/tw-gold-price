"""Fetch Taiwan jewellers' association gold prices (TWD per 錢) and merge into data/prices.json.

Source: goldlegend.com history page, which embeds the last year of daily buy/sell prices.
USD/TWD: Central Bank of the Republic of China (Taiwan) open data, daily interbank closing rate (no token needed).
CNY/TWD: Taiwan Futures Exchange (TAIFEX) open data, daily reference rate (no token needed).
Only currencies with an officially published NT$ rate are kept; nothing is converted through the US dollar.
Neither source publishes buy/sell rates.
An invalid gold feed or published baseline stops the update before anything is written.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Callable
from urllib.error import HTTPError

SOURCE_URL = "https://www.goldlegend.com/tw/price/history"
PUBLISHED_SNAPSHOT = "https://jeinn-co.github.io/tw-gold-price/data/prices.json"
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
    days = sorted(sell.keys() & buy.keys())
    if len(days) < 30:
        raise ValueError(f"only {len(days)} complete gold days parsed; page layout may have changed")
    rows = []
    for day in days:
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


def merge(old: list[dict], new: list[dict], *, now: datetime | None = None) -> list[dict]:
    by_date = {r["date"]: r for r in old} | {r["date"]: r for r in new}
    cutoff = ((now or datetime.now(TAIPEI)) - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    return [by_date[d] for d in sorted(by_date) if d >= cutoff]


@dataclass(frozen=True)
class SnapshotPlan:
    content: bytes | None
    publish: bool = False
    warnings: tuple[str, ...] = ()


def plan_snapshot(
    checkout: bytes | None,
    fetch: Callable[[str], bytes],
    now: datetime,
    *,
    pages_event: str | None = None,
    bootstrap: bool = False,
) -> SnapshotPlan:
    """Decide which snapshot bytes to write and whether Pages should deploy them."""
    baseline = checkout
    from_pages = False
    if pages_event:
        try:
            baseline = fetch(f"{PUBLISHED_SNAPSHOT}?t={int(now.timestamp())}")
        except HTTPError as error:
            if error.code != 404 or pages_event != "workflow_dispatch" or not bootstrap:
                raise ValueError(f"cannot read published snapshot: {error}") from error
        except OSError as error:
            raise ValueError(f"cannot read published snapshot: {error}") from error
        else:
            from_pages = True

    baseline_name = "published snapshot" if from_pages else "saved snapshot"
    try:
        saved = json.loads(baseline) if baseline is not None else {}
    except ValueError as error:
        raise ValueError(f"{baseline_name} is not valid JSON") from error
    if not isinstance(saved, dict):
        raise ValueError(f"{baseline_name} has an invalid structure")
    saved_prices = saved.get("prices", [])
    saved_fx = saved.get("fx", {})
    if not isinstance(saved_prices, list) or not isinstance(saved_fx, dict):
        raise ValueError(f"{baseline_name} has an invalid structure")
    if from_pages and not saved_prices:
        raise ValueError("published snapshot has no gold prices")
    if pages_event == "push":
        return SnapshotPlan(baseline, publish=True)

    prices = merge(saved_prices, parse(fetch(SOURCE_URL).decode("utf-8")), now=now)
    if not prices:
        raise ValueError("no gold prices remain within the retention window")

    fx = {ccy: rows for ccy, rows in saved_fx.items() if ccy in FX_RANGE}
    warnings = []
    try:
        fx["USD"] = merge(fx.get("USD", []), parse_fx(json.loads(fetch(FX_URL))), now=now)
    except Exception as error:  # noqa: BLE001
        warnings.append(f"USD/TWD (central bank) fetch failed, keeping previous rates: {error}")
    try:
        for ccy, rows in parse_taifex(json.loads(fetch(TAIFEX_URL))).items():
            fx[ccy] = merge(fx.get(ccy, []), rows, now=now)
    except Exception as error:  # noqa: BLE001
        warnings.append(f"TAIFEX fetch failed, keeping previous rates: {error}")

    if prices == saved_prices and fx == saved.get("fx"):
        publish = pages_event == "workflow_dispatch"
        return SnapshotPlan(baseline if publish else None, publish, tuple(warnings))

    content = json.dumps({
        "updated_at": now.isoformat(timespec="minutes"),
        "source": SOURCE_URL,
        "unit": "TWD/錢",
        "prices": prices,
        "fx_sources": {"USD": FX_URL, "CNY": TAIFEX_URL},
        "fx": fx,
    }, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return SnapshotPlan(content, pages_event is not None, tuple(warnings))


def write_snapshot(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as file:
            draft = Path(file.name)
            file.write(content)
        draft.replace(path)
    finally:
        if draft is not None:
            draft.unlink(missing_ok=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "data"))
    ap.add_argument("--pages-event", choices=("push", "schedule", "workflow_dispatch"))
    args = ap.parse_args()

    path = Path(args.out) / "prices.json"
    try:
        checkout = path.read_bytes() if path.exists() else None
        plan = plan_snapshot(
            checkout, get, datetime.now(TAIPEI), pages_event=args.pages_event,
            bootstrap=os.getenv("PAGES_BOOTSTRAP") == "true",
        )
        for warning in plan.warnings:
            print(warning, file=sys.stderr)
        if plan.content is not None and plan.content != checkout:
            write_snapshot(path, plan.content)
        if args.pages_event and (github_output := os.getenv("GITHUB_OUTPUT")):
            with Path(github_output).open("a", encoding="utf-8") as output:
                output.write(f"publish={str(plan.publish).lower()}\n")
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"snapshot update failed: {error}", file=sys.stderr)
        return 1

    if plan.content is not None:
        print(f"snapshot ready: {path}")
    else:
        print("snapshot unchanged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
