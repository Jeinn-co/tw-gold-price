"""Fetch Taiwan jewellers' association gold prices (TWD per 錢) and merge into data/prices.json.

Source: goldlegend.com history page, which embeds the last year of daily buy/sell prices.
Exchange rates (TWD per unit): Taiwan Business Bank's daily spot rates, stored as the buy/sell midpoint.
Only a currency the bank fails to return falls back: USD to the central bank's interbank closing rate,
JPY, EUR, HKD and GBP to Frankfurter's blended daily reference rates.
An invalid gold feed or published baseline stops the update before anything is written.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.parse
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
BANK_PAGE = "https://www.tbb.com.tw/zh-tw/personal/deposits/inquiry/exchange-rate/history"
BANK_API = "https://www.tbb.com.tw/api/client/ForeignExchange/GetHistoryForeignExchange/tbb"
FX_URL = "https://cpx.cbc.gov.tw/api/OpenData/FTDOpenData_Day"
REFERENCE_CURRENCIES = ("JPY", "EUR", "HKD", "GBP")
REFERENCE_URL = "https://api.frankfurter.dev/v2/rates?base=TWD&quotes=" + ",".join(REFERENCE_CURRENCIES)
# plausible NT$ per one unit; anything outside means the feed changed, so we refuse it
# the page defines the same currencies in js/snapshot.js CURRENCIES; tests/web.test.mjs checks they match
FX_RANGE = {"USD": (20, 50), "JPY": (0.05, 0.6), "EUR": (15, 75), "HKD": (1.5, 10), "GBP": (15, 90)}
MAX_RESPONSE_BYTES = 10 * 1024 * 1024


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
    if not isinstance(day, str) or not re.fullmatch(r"\d{8}", day):
        raise ValueError(f"invalid date format: {day!r}")
    return datetime.strptime(day, "%Y%m%d").strftime("%Y-%m-%d")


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


USER_AGENT = "Mozilla/5.0 (tw-gold-price)"


def _read(open_url: Callable, req: urllib.request.Request) -> bytes:
    url = req.full_url
    if not url.startswith("https://"):
        raise ValueError(f"only https URLs are allowed: {url}")
    with open_url(req, timeout=30) as res:
        if not res.geturl().startswith("https://"):
            raise ValueError(f"unexpected non-HTTPS redirect: {res.geturl()}")
        data = res.read(MAX_RESPONSE_BYTES + 1)
        if len(data) > MAX_RESPONSE_BYTES:
            raise ValueError(f"response from {url} exceeds {MAX_RESPONSE_BYTES} bytes")
        return data


def get(url: str) -> bytes:
    return _read(urllib.request.urlopen, urllib.request.Request(url, headers={"User-Agent": USER_AGENT}))


def bank_client() -> Callable[[str, str, str], bytes]:
    """The bank's history form needs a token and cookie from its page; load them once, then post per currency."""
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())
    token = None

    def history(ccy: str, start: str, end: str) -> bytes:
        nonlocal token
        if token is None:
            page = _read(opener.open, urllib.request.Request(BANK_PAGE, headers={"User-Agent": USER_AGENT}))
            m = re.search(r'name="__RequestVerificationToken" type="hidden" value="([^"]+)"', page.decode("utf-8"))
            if not m:
                raise ValueError("bank form token not found")
            token = m.group(1)
        body = urllib.parse.urlencode({
            "__RequestVerificationToken": token, "Curryency": ccy.lower(), "RateType": "1",  # 1 = spot
            "Range": "-1", "StartDate": start.replace("-", "/"), "EndDate": end.replace("-", "/"),
        }).encode("ascii")
        return _read(opener.open, urllib.request.Request(BANK_API, data=body, headers={
            "User-Agent": USER_AGENT, "X-Requested-With": "XMLHttpRequest",
            "Content-Type": "application/x-www-form-urlencoded"}))

    return history


def parse_bank(ccy: str, content: bytes) -> list[dict]:
    """Bank spot buy/sell per day, kept as their midpoint."""
    data = json.loads(content)
    if data.get("statusCode") != 200 or not isinstance(data.get("result"), list):
        raise ValueError(f"unexpected bank response: {data.get('message')!r}")
    rows = {}
    for r in data["result"]:
        if r["currencyCode"] != ccy:
            raise ValueError(f"bank returned {r['currencyCode']} for {ccy}")
        rows[r["sourceTime"][:10]] = round((float(r["buy"]) + float(r["sell"])) / 2, 6)
    return checked(ccy, [{"date": datetime.strptime(d, "%Y-%m-%d").date().isoformat(), "rate": rate}
                         for d, rate in sorted(rows.items())], 30)


def merge(old: list[dict], new: list[dict], *, now: datetime | None = None) -> list[dict]:
    by_date = {r["date"]: r for r in old} | {r["date"]: r for r in new}
    cutoff = ((now or datetime.now(TAIPEI)) - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    return [by_date[d] for d in sorted(by_date) if d >= cutoff]


@dataclass(frozen=True)
class SnapshotPlan:
    content: bytes | None
    publish: bool = False
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Baseline:
    content: bytes | None
    prices: list
    fx: dict


def _choose_baseline(
    checkout: bytes | None,
    fetch: Callable[[str], bytes],
    now: datetime,
    pages_event: str | None,
    bootstrap: bool,
) -> _Baseline:
    """Pages runs build on the published snapshot; local runs build on the checkout."""
    content = checkout
    from_pages = False
    if pages_event:
        try:
            content = fetch(f"{PUBLISHED_SNAPSHOT}?t={int(now.timestamp())}")
        except HTTPError as error:
            if error.code != 404 or pages_event != "workflow_dispatch" or not bootstrap:
                raise ValueError(f"cannot read published snapshot: {error}") from error
        except OSError as error:
            raise ValueError(f"cannot read published snapshot: {error}") from error
        else:
            from_pages = True

    name = "published snapshot" if from_pages else "saved snapshot"
    try:
        saved = json.loads(content) if content is not None else {}
    except ValueError as error:
        raise ValueError(f"{name} is not valid JSON") from error
    if not isinstance(saved, dict):
        raise ValueError(f"{name} has an invalid structure")
    prices = saved.get("prices", [])
    fx = saved.get("fx", {})
    if not isinstance(prices, list) or not isinstance(fx, dict):
        raise ValueError(f"{name} has an invalid structure")
    if from_pages and not prices:
        raise ValueError("published snapshot has no gold prices")
    return _Baseline(content, prices, fx)


def _refresh(
    baseline: _Baseline, fetch: Callable[[str], bytes], now: datetime,
    bank: Callable[[str, str, str], bytes] | None,
) -> tuple[list, dict, tuple[str, ...]]:
    """Gold must refresh; each exchange-rate source is best effort and keeps its old rates on failure."""
    prices = merge(baseline.prices, parse(fetch(SOURCE_URL).decode("utf-8")), now=now)
    if not prices:
        raise ValueError("no gold prices remain within the retention window")

    fx = {ccy: rows for ccy, rows in baseline.fx.items() if ccy in FX_RANGE}
    warnings = []
    start, end = (now.date() - timedelta(days=KEEP_DAYS)).isoformat(), now.date().isoformat()
    missing = []  # currencies the bank did not return; only these use the fallbacks
    for ccy in FX_RANGE:
        try:
            if bank is None:
                raise ValueError("no bank client")
            # the bank returns the whole window, so it replaces any fallback rates kept from earlier runs
            fx[ccy] = merge([], parse_bank(ccy, bank(ccy, start, end)), now=now)
        except Exception as error:  # noqa: BLE001
            if bank is not None:
                warnings.append(f"{ccy}/TWD (bank) fetch failed, trying fallback: {error}")
            missing.append(ccy)
    if "USD" in missing:
        try:
            fx["USD"] = merge(fx.get("USD", []), parse_fx(json.loads(fetch(FX_URL))), now=now)
        except Exception as error:  # noqa: BLE001
            warnings.append(f"USD/TWD (central bank) fetch failed, keeping previous rates: {error}")
    fallback = [ccy for ccy in REFERENCE_CURRENCIES if ccy in missing]
    if not fallback:
        return prices, fx, tuple(warnings)
    try:
        records = json.loads(fetch(f"{REFERENCE_URL}&from={start}&to={end}"))
        if not isinstance(records, list) or any(r["base"] != "TWD" for r in records):
            raise ValueError("unexpected Frankfurter response")
    except Exception as error:  # noqa: BLE001
        warnings.append(f"Frankfurter fetch failed, keeping previous rates: {error}")
    else:
        for ccy in fallback:
            try:
                rows = [{"date": datetime.strptime(r["date"], "%Y-%m-%d").date().isoformat(),
                         "rate": round(1 / float(r["rate"]), 6)} for r in records if r["quote"] == ccy]
                fx[ccy] = merge(fx.get(ccy, []), checked(ccy, rows, 30), now=now)
            except (ValueError, TypeError, KeyError, ZeroDivisionError) as error:
                warnings.append(f"{ccy}/TWD (Frankfurter) fetch failed, keeping previous rates: {error}")
    return prices, fx, tuple(warnings)


# (Pages event, data changed) -> (which snapshot to emit, deploy to Pages)
# a code push skips the refresh, so it always arrives here as unchanged
_PUBLISH_RULES: dict[tuple[str | None, bool], tuple[str | None, bool]] = {
    (None, False): (None, False),
    (None, True): ("fresh", False),
    ("push", False): ("baseline", True),
    ("schedule", False): (None, False),
    ("schedule", True): ("fresh", True),
    ("workflow_dispatch", False): ("baseline", True),
    ("workflow_dispatch", True): ("fresh", True),
}
_PAGES_EVENTS = frozenset(event for event, _ in _PUBLISH_RULES)


def plan_snapshot(
    checkout: bytes | None,
    fetch: Callable[[str], bytes],
    now: datetime,
    *,
    pages_event: str | None = None,
    bootstrap: bool = False,
    bank: Callable[[str, str, str], bytes] | None = None,
) -> SnapshotPlan:
    """Decide which snapshot bytes to write and whether Pages should deploy them."""
    if pages_event not in _PAGES_EVENTS:
        raise ValueError(f"unsupported pages_event: {pages_event!r}")
    baseline = _choose_baseline(checkout, fetch, now, pages_event, bootstrap)
    if pages_event == "push":
        prices, fx, warnings = baseline.prices, baseline.fx, ()
    else:
        prices, fx, warnings = _refresh(baseline, fetch, now, bank)

    emit, publish = _PUBLISH_RULES[(pages_event, prices != baseline.prices or fx != baseline.fx)]
    if emit is None:
        return SnapshotPlan(None, publish, warnings)
    if emit == "baseline":
        return SnapshotPlan(baseline.content, publish, warnings)
    content = json.dumps({
        "updated_at": now.isoformat(timespec="minutes"),
        "source": SOURCE_URL,
        "unit": "TWD/錢",
        "prices": prices,
        "fx": fx,
    }, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return SnapshotPlan(content, publish, warnings)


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
            bootstrap=os.getenv("PAGES_BOOTSTRAP") == "true", bank=bank_client(),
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
