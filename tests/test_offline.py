"""Offline self-check for parsing, merging and snapshot preparation (no network)."""

import json
import sys
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from fetch import (  # noqa: E402
    FX_RANGE, PUBLISHED_SNAPSHOT, SHOPS, SOURCE_URL, TAIPEI, RateSource,
    merge, parse, parse_bank, parse_fx, parse_jintai, parse_jiujiu, parse_reference, plan_snapshot, refresh_fx, refresh_shops,
)

# 2026-11-28 10:00 Taipei = 1795831200000; second sell point the same day must win
day = 1795831200000
pts = lambda vals: ",".join(f"[ {day + i * 86400000}, {v} ]" for i, v in enumerate(vals))
buy = [14040] * 30
sell = [14740] * 30
html = f"var buy = [ {pts(buy)} ];\nvar sell = [ {pts(sell)}, [ {day + 3600000}, 14800 ] ];"

rows = parse(html)
assert len(rows) == 30, len(rows)
assert rows[0] == {"date": "2026-11-28", "sell": 14800, "buy": 14040}, rows[0]

now = datetime(2026, 12, 3, tzinfo=TAIPEI)
merged = merge([{"date": "2000-01-01", "sell": 1, "buy": 1}, {"date": "2026-11-28", "sell": 1, "buy": 1}], rows, now=now)
assert merged[0]["date"] == "2026-11-28" and merged[0]["sell"] == 14800, merged[0]  # old dropped, new wins

try:
    parse("var buy = [ ];")
    raise AssertionError("expected ValueError")
except ValueError:
    pass

# --- shop buy-in prices ---
jintai = "<div>牌價日期 2026/12/29</div><div>黃金刷卡價</div><div>15,360</div><div>黃金賣出　</div><div>15,000</div><div>黃金買入　</div><div>13,200</div>"
jiujiu = json.dumps({"data": {"chartData": {"labels": ["2026-12-28"], "datasets": [{"data": [15140]}, {"data": [13940]}]}}})
assert parse_jintai(jintai) == [{"date": "2026-12-29", "price": 13200}]
assert parse_jiujiu(jiujiu) == [{"date": "2026-12-28", "price": 13940}]
for bad in ("<html></html>", jintai.replace("13,200", "99")):
    try:
        parse_jintai(bad)
        raise AssertionError("expected ValueError")
    except ValueError:
        pass
SHOP_PAGES = {url.partition("?")[0]: page.encode("utf-8")
              for (url, _), page in zip(SHOPS.values(), (jintai, jiujiu), strict=True)}
shop_history, warnings = refresh_shops({}, lambda url: SHOP_PAGES[url.partition("?")[0]], now)
assert [len(rows) for rows in shop_history.values()] == [3, 1] and not warnings, shop_history
# a shop that cannot be read keeps its history
assert refresh_shops(shop_history, lambda url: b"", now)[0] == shop_history

# --- exchange-rate parsers: each turns its source's format into NT$ per foreign unit ---
cbc = [{"日期": f"202611{d:02d}", "NTD_USD": "32.935"} for d in range(1, 31)]
assert parse_fx(cbc)[0] == {"date": "2026-11-01", "rate": 32.935}

bank_json = lambda ccy, code=None, buy=0.2027, sell=0.2067: json.dumps({"statusCode": 200, "message": "Success", "result": [
    {"currencyCode": code or ccy, "rateType": "即期", "buy": buy, "sell": sell, "sourceTime": "2026-11-01 00:00:00"}]}).encode()
assert parse_bank("JPY", bank_json("JPY")) == [{"date": "2026-11-01", "rate": 0.2047}]  # buy/sell midpoint
for ccy, bad in (
    ("JPY", bank_json("JPY", code="USD")),
    ("GBP", bank_json("GBP", buy=0, sell=42.75)),
    ("JPY", bank_json("JPY", buy=0.21, sell=0.20)),
):
    try:
        parse_bank(ccy, bad)
        raise AssertionError("expected ValueError")
    except ValueError:
        pass

assert parse_reference([{"date": "2026-11-01", "base": "TWD", "quote": "JPY", "rate": 5}], ("JPY",)) == {
    "JPY": [{"date": "2026-11-01", "rate": 0.2}]}
try:
    parse_reference([{"date": "2026-11-01", "base": "USD", "quote": "JPY", "rate": 150}], ("JPY",))
    raise AssertionError("expected ValueError")
except ValueError:
    pass


# --- rate-source priority ---
RATES = {"USD": 32.95, "JPY": 0.2047, "EUR": 35.65, "HKD": 4.209, "GBP": 42.75}
series = lambda rate: [{"date": f"2026-11-{d:02d}", "rate": rate} for d in range(1, 31)]


def source(name, rates, *, replaces=False, down=(), broken=False):
    """Fake rate source: 30 days at each rate in `rates`; currencies in `down` fail; `broken` fails the whole fetch."""
    def fetch(currencies, start, end):
        if broken:
            raise OSError(f"{name} unreachable")
        return {c: OSError(f"{name} down") if c in down else series(rates[c]) for c in currencies}
    return RateSource(name, frozenset(rates), fetch, replaces)


bank = lambda **kw: source("bank", RATES, replaces=True, **kw)
central = lambda **kw: source("central bank", {"USD": 32.9}, **kw)
reference = lambda **kw: source("Frankfurter", {c: RATES[c] * 1.01 for c in RATES if c != "USD"}, **kw)

# the first source that returns a currency wins; a failed currency falls through to the next one
fx, warnings = refresh_fx({}, (bank(down={"EUR", "USD"}), central(), reference()), now)
assert fx["JPY"] == series(0.2047) and fx["USD"] == series(32.9) and fx["EUR"] == series(RATES["EUR"] * 1.01), fx
assert sorted(w.split("/")[0] for w in warnings) == ["EUR", "USD"], warnings

# the bank returns the whole window, so it replaces old rows; a fallback merges into them
old = {"JPY": [{"date": "2026-10-15", "rate": 0.21}], "USD": [{"date": "2026-10-15", "rate": 32.1}], "CNY": series(4.9)}
fx, _ = refresh_fx(old, (bank(down={"USD"}), central(), reference()), now)
assert fx["JPY"] == series(0.2047) and fx["USD"][0] == {"date": "2026-10-15", "rate": 32.1}, fx["USD"][0]
assert "CNY" not in fx  # currencies outside FX_RANGE are dropped

# implausible rates are refused like a failure; with no source left the old rows stay
fx, warnings = refresh_fx(old, (source("bank", {"JPY": 20.47}, replaces=True),), now)
assert fx["JPY"] == old["JPY"] and any("implausible" in w for w in warnings), warnings
assert sum("no source returned" in w for w in warnings) == len(FX_RANGE), warnings

# a source that fails outright costs one warning per currency it was asked for
fx, warnings = refresh_fx({}, (bank(broken=True), central(), reference()), now)
assert fx["USD"] == series(32.9) and len(warnings) == len(FX_RANGE), warnings


# --- snapshot planning ---
SOURCES = (bank(), central(), reference())
published = json.dumps({"prices": rows, "fx": {c: series(r) for c, r in RATES.items()}, "shops": shop_history}).encode("utf-8")
checkout = json.dumps({"prices": rows[:-1]}).encode("utf-8")


def serve(snapshot, failing=()):
    """Fake network: Pages serves `snapshot` (None = 404); URLs in `failing` are down."""
    def fetch(url):
        url = url.partition("?")[0]
        if url == PUBLISHED_SNAPSHOT and snapshot is None:
            raise HTTPError(url, 404, "not found", None, None)
        if url in failing:
            raise OSError(f"{url} unavailable")
        return {PUBLISHED_SNAPSHOT: snapshot, SOURCE_URL: html.encode("utf-8"), **SHOP_PAGES}[url]
    return fetch


def plan(checkout, fetch, sources=SOURCES, **kwargs):
    return plan_snapshot(checkout, fetch, now, sources=sources, **kwargs)


def expect_error(message, *args, **kwargs):
    try:
        plan(*args, **kwargs)
        raise AssertionError(f"expected ValueError containing {message!r}")
    except ValueError as error:
        assert message in str(error), error


# a code push republishes the live snapshot untouched when all configured currencies exist
result = plan(checkout, serve(published, failing=(SOURCE_URL,)), (bank(broken=True),), pages_event="push")
assert result.publish and result.content == published and not result.warnings

# a code push refreshes FX (without touching gold) when the live snapshot is missing a configured currency
usd_only = json.dumps({"prices": rows, "fx": {"USD": series(RATES["USD"])}}).encode("utf-8")
result = plan(checkout, serve(usd_only, failing=(SOURCE_URL,)), pages_event="push")
assert result.publish and json.loads(result.content)["fx"]["JPY"] == series(0.2047) and not result.warnings

# a scheduled run with nothing new deploys nothing; a bank outage for one currency is only a warning
result = plan(checkout, serve(published), (bank(down={"EUR"}), central(), source("Frankfurter", {"EUR": RATES["EUR"]})),
              pages_event="schedule")
assert not result.publish and result.content is None and len(result.warnings) == 1, result.warnings

# a code push must not fall back to the older checkout snapshot
expect_error("cannot read published snapshot", checkout, serve(None), pages_event="push")

# first deployment: a manual run with bootstrap builds from nothing when Pages has no snapshot
result = plan(None, serve(None), pages_event="workflow_dispatch", bootstrap=True)
assert result.publish and len(json.loads(result.content)["prices"]) == 30
expect_error("cannot read published snapshot", None, serve(None), pages_event="workflow_dispatch")

# a manual run with nothing new still redeploys the live snapshot
result = plan(checkout, serve(published), pages_event="workflow_dispatch")
assert result.publish and result.content == published

# new data on Pages runs is written and deployed
result = plan(None, serve(checkout), pages_event="schedule")
assert result.publish and json.loads(result.content)["prices"] == rows
assert json.loads(result.content)["fx"]["JPY"] == series(0.2047)

# a local run builds on the checkout and never deploys
result = plan(checkout, serve(None))
assert not result.publish and json.loads(result.content)["prices"] == rows
result = plan(published, serve(None))
assert not result.publish and result.content is None

# an unreadable baseline stops the update
expect_error("saved snapshot is not valid JSON", b"<html>", serve(published))
expect_error("published snapshot is not valid JSON", checkout, serve(b"<html>"), pages_event="schedule")

# a baseline without "fx" is unchanged when every rate source is down
no_fx = json.dumps({"prices": rows, "shops": shop_history}).encode("utf-8")
result = plan(no_fx, serve(None), (bank(broken=True), central(broken=True), reference(broken=True)))
assert result.content is None and sum("no source returned" in w for w in result.warnings) == len(FX_RANGE)

# an unknown Pages event fails before touching the network
expect_error("unsupported pages_event", checkout, serve(None), pages_event="pull_request")

print("ok")
