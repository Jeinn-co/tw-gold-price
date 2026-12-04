"""Offline self-check for parsing, merging and snapshot preparation (no network)."""

import json
import sys
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from fetch import (  # noqa: E402
    FX_URL, PUBLISHED_SNAPSHOT, REFERENCE_CURRENCIES, REFERENCE_URL, SOURCE_URL, TAIPEI,
    merge, parse, parse_fx, plan_snapshot,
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

cbc = [{"日期": f"202611{d:02d}", "NTD_USD": "32.935"} for d in range(1, 31)]
fx = parse_fx(cbc)
assert fx[0] == {"date": "2026-11-01", "rate": 32.935}, fx[0]
try:
    parse_fx([{"日期": "20261127", "NTD_USD": "3293.5"}] * 30)  # implausible rate
    raise AssertionError("expected ValueError")
except ValueError:
    pass

# Frankfurter quotes foreign units per NT$; the snapshot stores NT$ per foreign unit
per_twd = {"JPY": 4.878, "EUR": 0.028, "HKD": 0.238, "GBP": 0.0233}
reference = [{"date": f"2026-11-{d:02d}", "base": "TWD", "quote": c, "rate": per_twd[c]}
             for d in range(1, 31) for c in REFERENCE_CURRENCIES]
REFERENCE_BASE = REFERENCE_URL.partition("?")[0]

ref_fx = {c: [{"date": r["date"], "rate": round(1 / r["rate"], 6)} for r in reference if r["quote"] == c]
          for c in REFERENCE_CURRENCIES}

published = json.dumps({"prices": rows, "fx": {"USD": fx, **ref_fx}}).encode("utf-8")
checkout = json.dumps({"prices": rows[:-1]}).encode("utf-8")


def serve(snapshot, failing=(FX_URL,)):
    """Fake network: Pages serves `snapshot` (None = 404); URLs in `failing` are down."""
    def fetch(url):
        url = url.partition("?")[0]
        if url == PUBLISHED_SNAPSHOT and snapshot is None:
            raise HTTPError(url, 404, "not found", None, None)
        if url in failing:
            raise OSError(f"{url} unavailable")
        return {PUBLISHED_SNAPSHOT: snapshot, SOURCE_URL: html.encode("utf-8"),
                FX_URL: json.dumps(cbc).encode("utf-8"),
                REFERENCE_BASE: json.dumps(reference).encode("utf-8")}[url]
    return fetch


def expect_error(message, *args, **kwargs):
    try:
        plan_snapshot(*args, **kwargs)
        raise AssertionError(f"expected ValueError containing {message!r}")
    except ValueError as error:
        assert message in str(error), error


# a code push republishes the live snapshot untouched
plan = plan_snapshot(checkout, serve(published, failing=(SOURCE_URL, FX_URL, REFERENCE_BASE)), now, pages_event="push")
assert plan.publish and plan.content == published and not plan.warnings

# a scheduled run with nothing new deploys nothing; the central bank outage is only a warning
plan = plan_snapshot(checkout, serve(published), now, pages_event="schedule")
assert not plan.publish and plan.content is None and len(plan.warnings) == 1

# a code push must not fall back to the older checkout snapshot
expect_error("cannot read published snapshot", checkout, serve(None), now, pages_event="push")

# first deployment: a manual run with bootstrap builds from nothing when Pages has no snapshot
plan = plan_snapshot(None, serve(None), now, pages_event="workflow_dispatch", bootstrap=True)
assert plan.publish and len(json.loads(plan.content)["prices"]) == 30
expect_error("cannot read published snapshot", None, serve(None), now, pages_event="workflow_dispatch")

# a manual run with nothing new still redeploys the live snapshot
plan = plan_snapshot(checkout, serve(published), now, pages_event="workflow_dispatch")
assert plan.publish and plan.content == published

# new data on Pages runs is written and deployed
plan = plan_snapshot(None, serve(checkout), now, pages_event="schedule")
assert plan.publish and json.loads(plan.content)["prices"] == rows
assert json.loads(plan.content)["fx"]["JPY"][0] == {"date": "2026-11-01", "rate": round(1 / 4.878, 6)}

# a local run builds on the checkout and never deploys
plan = plan_snapshot(checkout, serve(None), now)
assert not plan.publish and json.loads(plan.content)["prices"] == rows
plan = plan_snapshot(published, serve(None), now)
assert not plan.publish and plan.content is None

# an unreadable baseline stops the update
expect_error("saved snapshot is not valid JSON", b"<html>", serve(published), now)
expect_error("published snapshot is not valid JSON", checkout, serve(b"<html>"), now, pages_event="schedule")

# a baseline without "fx" is unchanged when both rate sources are down
no_fx = json.dumps({"prices": rows}).encode("utf-8")
plan = plan_snapshot(no_fx, serve(None, failing=(FX_URL, REFERENCE_BASE)), now)
assert plan.content is None and len(plan.warnings) == 2

# the bank comes first; only a currency it fails to return uses the fallback
def bank(ccy, start, end):
    if ccy == "EUR":
        raise OSError("bank down for EUR")
    mid = {"USD": 32.95, "JPY": 0.2047, "HKD": 4.22, "GBP": 43.1}[ccy]
    result = [{"currencyCode": ccy, "rateType": "即期", "buy": mid - 0.01, "sell": mid + 0.01,
               "sourceTime": f"2026-11-{d:02d} 00:00:00"} for d in range(1, 31)]
    return json.dumps({"statusCode": 200, "message": "Success", "result": result}).encode("utf-8")


plan = plan_snapshot(no_fx, serve(None, failing=()), now, bank=bank)
fx_out = json.loads(plan.content)["fx"]
assert fx_out["JPY"][0] == {"date": "2026-11-01", "rate": 0.2047} and fx_out["USD"][0]["rate"] == 32.95, fx_out["USD"][0]
assert fx_out["EUR"][0]["rate"] == round(1 / per_twd["EUR"], 6)  # fallback
assert len(plan.warnings) == 1 and "EUR" in plan.warnings[0], plan.warnings

# an unknown Pages event fails before touching the network
expect_error("unsupported pages_event", checkout, serve(None), now, pages_event="pull_request")

print("ok")
