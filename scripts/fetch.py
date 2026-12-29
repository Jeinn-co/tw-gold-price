"""Fetch Taiwan jewellers' association gold prices (TWD per 錢) and merge into data/prices.json.

Source: goldlegend.com history page, which embeds the last year of daily buy/sell prices.
Exchange rates (TWD per unit) come from rate sources tried in priority order (rate_sources()):
Taiwan Business Bank's daily spot rates (buy/sell midpoint) first; a currency it fails to return falls back
to the central bank's interbank closing rate (USD) or Frankfurter's blended reference rates (the others).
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
from typing import Callable, Sequence
from urllib.error import HTTPError

SOURCE_URL = "https://www.goldlegend.com/tw/price/history"
INTL_URL = "https://query1.finance.yahoo.com/v8/finance/chart/GC=F?range=5y&interval=1d"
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
# the page lists the same currencies in js/snapshot.js CURRENCIES; tests/web.test.mjs checks the keys match
FX_RANGE = {"USD": (20, 50), "JPY": (0.05, 0.6), "EUR": (15, 75), "HKD": (1.5, 10), "GBP": (15, 90)}
# Jin Tai publishes no history; these two days were read from its page before daily collection began
SHOP_SEED = {"jintai": [{"date": "2026-12-19", "price": 13450}, {"date": "2026-12-21", "price": 13390}]}
INTL_RANGE = (500, 20000)  # plausible USD per troy ounce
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
    return [{"date": iso(r["日期"]), "rate": float(r["NTD_USD"])} for r in records]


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
    page = _read(opener.open, urllib.request.Request(BANK_PAGE, headers={"User-Agent": USER_AGENT}))
    m = re.search(r'name="__RequestVerificationToken" type="hidden" value="([^"]+)"', page.decode("utf-8"))
    if not m:
        raise ValueError("bank form token not found")
    token = m.group(1)

    def history(ccy: str, start: str, end: str) -> bytes:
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
        buy, sell = float(r["buy"]), float(r["sell"])
        if not (0 < buy <= sell):
            raise ValueError(f"implausible {ccy} buy/sell on {r['sourceTime'][:10]}: buy={buy} sell={sell}")
        rows[r["sourceTime"][:10]] = round((buy + sell) / 2, 6)
    return [{"date": datetime.strptime(d, "%Y-%m-%d").date().isoformat(), "rate": rate} for d, rate in sorted(rows.items())]


def parse_reference(records: list[dict], currencies: Sequence[str]) -> dict[str, list[dict]]:
    """Frankfurter quotes foreign units per NT$; flip each rate to NT$ per foreign unit."""
    if not isinstance(records, list) or any(r["base"] != "TWD" for r in records):
        raise ValueError("unexpected Frankfurter response")
    return {ccy: [{"date": datetime.strptime(r["date"], "%Y-%m-%d").date().isoformat(), "rate": round(1 / float(r["rate"]), 6)}
                  for r in records if r["quote"] == ccy] for ccy in currencies}


# One exchange-rate source: fetch(currencies, start, end) returns rows per currency, or an exception for a
# currency it could not get. A source that returns the whole window replaces the stored history; the others merge.
FetchRates = Callable[[tuple[str, ...], str, str], dict[str, "list[dict] | Exception"]]


@dataclass(frozen=True)
class RateSource:
    name: str
    currencies: frozenset[str]
    fetch: FetchRates
    replaces_history: bool = False


def bank_source(history: Callable[[str, str, str], bytes] | None = None) -> RateSource:
    def fetch(currencies: tuple[str, ...], start: str, end: str) -> dict:
        if not currencies:
            return {}
        client = history or bank_client()
        out: dict[str, list[dict] | Exception] = {}
        for ccy in currencies:
            try:
                out[ccy] = parse_bank(ccy, client(ccy, start, end))
            except Exception as error:  # noqa: BLE001
                out[ccy] = error
        return out
    return RateSource("bank", frozenset(FX_RANGE), fetch, replaces_history=True)


def central_bank_source(fetch_url: Callable[[str], bytes]) -> RateSource:
    return RateSource("central bank", frozenset({"USD"}),
                      lambda currencies, start, end: {"USD": parse_fx(json.loads(fetch_url(FX_URL)))})


def reference_source(fetch_url: Callable[[str], bytes]) -> RateSource:
    def fetch(currencies: tuple[str, ...], start: str, end: str) -> dict:
        return parse_reference(json.loads(fetch_url(f"{REFERENCE_URL}&from={start}&to={end}")), currencies)
    return RateSource("Frankfurter", frozenset(REFERENCE_CURRENCIES), fetch)


def rate_sources(
    fetch_url: Callable[[str], bytes],
    bank_history: Callable[[str, str, str], bytes] | None = None,
) -> tuple[RateSource, ...]:
    """Production rate sources, highest priority first."""
    return (bank_source(bank_history), central_bank_source(fetch_url), reference_source(fetch_url))


def refresh_fx(
    old: dict, sources: Sequence[RateSource], now: datetime,
) -> tuple[dict[str, list[dict]], list[str]]:
    """Each currency in FX_RANGE takes the first source that returns plausible rates for it.

    A failed source only costs a warning; a currency no source returns keeps its previous rates.
    Currencies no longer in FX_RANGE are dropped.
    """
    fx = {ccy: rows for ccy, rows in old.items() if ccy in FX_RANGE}
    start, end = (now.date() - timedelta(days=KEEP_DAYS)).isoformat(), now.date().isoformat()
    pending = list(FX_RANGE)
    warnings = []
    for source in sources:
        wanted = tuple(ccy for ccy in pending if ccy in source.currencies)
        if not wanted:
            continue
        try:
            results = source.fetch(wanted, start, end)
        except Exception as error:  # noqa: BLE001
            results = dict.fromkeys(wanted, error)
        for ccy in wanted:
            result = results.get(ccy, ValueError("not returned"))
            try:
                if isinstance(result, Exception):
                    raise result
                rows = checked(ccy, result, 30)
            except Exception as error:  # noqa: BLE001
                warnings.append(f"{ccy}/TWD ({source.name}) fetch failed: {error}")
                continue
            fx[ccy] = merge([] if source.replaces_history else fx.get(ccy, []), rows, now=now)
            pending.remove(ccy)
    warnings += [f"{ccy}/TWD: no source returned rates, keeping previous rates" for ccy in pending]
    return fx, warnings


def parse_intl(payload: dict) -> list[dict]:
    """Yahoo Finance COMEX gold futures (GC=F) daily close in USD/oz."""
    result = (payload.get("chart") or {}).get("result") or []
    if not result:
        raise ValueError("international gold chart result missing")
    timestamps = result[0].get("timestamp") or []
    closes = ((result[0].get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    by_date: dict[str, float] = {}
    lo, hi = INTL_RANGE
    for ts, close in zip(timestamps, closes):
        if close is None or not isinstance(close, (int, float)):
            continue
        price = round(float(close), 2)
        if not lo < price < hi:
            raise ValueError(f"implausible international gold price: {price}")
        day = datetime.fromtimestamp(int(ts), timezone.utc).strftime("%Y-%m-%d")
        by_date[day] = price
    rows = [{"date": day, "price": by_date[day]} for day in sorted(by_date)]
    if len(rows) < 30:
        raise ValueError(f"only {len(rows)} international gold days parsed")
    return rows


def refresh_intl(
    old: list[dict], fetch_url: Callable[[str], bytes], now: datetime,
) -> tuple[list[dict], list[str]]:
    """Best-effort refresh of international gold (USD/oz); keeps previous history on failure."""
    try:
        rows = parse_intl(json.loads(fetch_url(INTL_URL)))
    except Exception as error:  # noqa: BLE001
        return old, [f"international gold (Yahoo GC=F) fetch failed: {error}"]
    return merge(old, rows, now=now), []


def shop_row(day: str, sell: int, buy: int) -> dict:
    if not (1000 < buy <= sell < 100000):
        raise ValueError(f"implausible shop price on {day}: sell={sell} buy={buy}")
    return {"date": datetime.strptime(day, "%Y-%m-%d").date().isoformat(), "price": buy}


def parse_jintai(html: str) -> list[dict]:
    """Jin Tai's page shows only the current day's prices."""
    text = re.sub(r"<[^>]+>|\s+", "", html)
    m = re.search(r"牌價日期(\d{4})/(\d{1,2})/(\d{1,2})黃金刷卡價[\d,]+黃金賣出([\d,]+)黃金買入([\d,]+)", text)
    if not m:
        raise ValueError("gold prices not found on page")
    return [shop_row("-".join(m.groups()[:3]), *(int(v.replace(",", "")) for v in m.groups()[3:]))]


def parse_jiujiu(content: str) -> list[dict]:
    """Jiu Jiu's chart data: two daily series named from the customer's side, so the lower one is the shop's buy-in price."""
    chart = json.loads(content)["data"]["chartData"]
    first, second = (series["data"] for series in chart["datasets"])
    return [shop_row(day, max(a, b), min(a, b)) for day, a, b in zip(chart["labels"], first, second, strict=True)]


# shop -> (page, parser); the keys match js/snapshot.js SHOPS
SHOPS: dict[str, tuple[str, Callable[[str], list[dict]]]] = {
    "jintai": ("https://www.j-t.com.tw/", parse_jintai),
    "jiujiu": ("https://99golden.tw/gold.php?ajax=1&type=gold&days=90", parse_jiujiu),  # longer periods are monthly averages
}


def refresh_shops(
    old: dict, fetch_url: Callable[[str], bytes], now: datetime,
) -> tuple[dict[str, list[dict]], list[str]]:
    """Best-effort refresh of each shop's buy-in price (TWD per 錢); a failed shop keeps its previous history."""
    shops, warnings = {}, []
    for shop, (url, parse_shop) in SHOPS.items():
        rows = merge(SHOP_SEED.get(shop, []), old.get(shop, []), now=now)
        try:
            rows = merge(rows, parse_shop(fetch_url(url).decode("utf-8")), now=now)
        except Exception as error:  # noqa: BLE001
            warnings.append(f"{shop} buy-in price fetch failed: {error}")
        if rows:
            shops[shop] = rows
    return shops, warnings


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
    intl: list
    shops: dict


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
    intl = saved.get("intl", [])
    shops = saved.get("shops", {})
    if not (isinstance(prices, list) and isinstance(fx, dict) and isinstance(intl, list) and isinstance(shops, dict)):
        raise ValueError(f"{name} has an invalid structure")
    if from_pages and not prices:
        raise ValueError("published snapshot has no gold prices")
    return _Baseline(content, prices, fx, intl, shops)


def _refresh(
    baseline: _Baseline, fetch: Callable[[str], bytes], now: datetime, sources: Sequence[RateSource],
) -> tuple[list, dict, list, dict, tuple[str, ...]]:
    """Gold must refresh; the other series are best effort and keep old rows on failure."""
    prices = merge(baseline.prices, parse(fetch(SOURCE_URL).decode("utf-8")), now=now)
    if not prices:
        raise ValueError("no gold prices remain within the retention window")
    fx, fx_warnings = refresh_fx(baseline.fx, sources, now)
    intl, intl_warnings = refresh_intl(baseline.intl, fetch, now)
    shops, shop_warnings = refresh_shops(baseline.shops, fetch, now)
    return prices, fx, intl, shops, tuple(fx_warnings + intl_warnings + shop_warnings)


# (Pages event, data changed) -> (which snapshot to emit, deploy to Pages)
# a code push skips the refresh unless the live snapshot is missing a configured currency
_PUBLISH_RULES: dict[tuple[str | None, bool], tuple[str | None, bool]] = {
    (None, False): (None, False),
    (None, True): ("fresh", False),
    ("push", False): ("baseline", True),
    ("push", True): ("fresh", True),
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
    sources: Sequence[RateSource],
    pages_event: str | None = None,
    bootstrap: bool = False,
) -> SnapshotPlan:
    """Decide which snapshot bytes to write and whether Pages should deploy them."""
    if pages_event not in _PAGES_EVENTS:
        raise ValueError(f"unsupported pages_event: {pages_event!r}")
    baseline = _choose_baseline(checkout, fetch, now, pages_event, bootstrap)
    if pages_event == "push":
        warnings_list: list[str] = []
        prices = baseline.prices
        if any(not baseline.fx.get(ccy) for ccy in FX_RANGE):
            fx, fx_warnings = refresh_fx(baseline.fx, sources, now)
            warnings_list += fx_warnings
        else:
            fx = baseline.fx
        if not baseline.intl:
            intl, intl_warnings = refresh_intl(baseline.intl, fetch, now)
            warnings_list += intl_warnings
        else:
            intl = baseline.intl
        shops = baseline.shops
        warnings = tuple(warnings_list)
    else:
        prices, fx, intl, shops, warnings = _refresh(baseline, fetch, now, sources)

    changed = prices != baseline.prices or fx != baseline.fx or intl != baseline.intl or shops != baseline.shops
    emit, publish = _PUBLISH_RULES[(pages_event, changed)]
    if emit is None:
        return SnapshotPlan(None, publish, warnings)
    if emit == "baseline":
        return SnapshotPlan(baseline.content, publish, warnings)
    payload: dict = {
        "updated_at": now.isoformat(timespec="minutes"),
        "source": SOURCE_URL,
        "unit": "TWD/錢",
        "prices": prices,
        "fx": fx,
    }
    if intl:
        payload["intl"] = intl
    if shops:
        payload["shops"] = shops
    content = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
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
            sources=rate_sources(get), bootstrap=os.getenv("PAGES_BOOTSTRAP") == "true",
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
