"""Offline self-check for parsing, merging and snapshot preparation (no network)."""

import json
import sys
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from fetch import (  # noqa: E402
    FX_URL, PUBLISHED_SNAPSHOT, SOURCE_URL, TAIPEI, TAIFEX_URL,
    merge, parse, parse_fx, parse_taifex, plan_snapshot,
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

fx = parse_fx([{"日期": f"202611{d:02d}", "NTD_USD": "32.935"} for d in range(1, 31)])
assert fx[0] == {"date": "2026-11-01", "rate": 32.935}, fx[0]
try:
    parse_fx([{"日期": "20261127", "NTD_USD": "3293.5"}] * 30)  # implausible rate
    raise AssertionError("expected ValueError")
except ValueError:
    pass

taifex = [{"Date": f"202611{d:02d}", "USD/NTD": "32.935", "RMB/NTD": "4.949604"} for d in range(1, 11)]
tx = parse_taifex(taifex)
assert list(tx) == ["CNY"] and tx["CNY"][0] == {"date": "2026-11-01", "rate": 4.949604}, tx  # no converted currencies

published = json.dumps({"prices": rows, "fx": {"USD": fx, **tx}}).encode("utf-8")
checkout = json.dumps({"prices": rows[:-1]}).encode("utf-8")


def read_snapshot_or_feeds(url):
    url = url.partition("?")[0]
    if url == FX_URL:
        raise OSError("central bank unavailable")
    return {PUBLISHED_SNAPSHOT: published, SOURCE_URL: html.encode("utf-8"),
            TAIFEX_URL: json.dumps(taifex).encode("utf-8")}[url]


def snapshot_missing(url):
    assert url.partition("?")[0] == PUBLISHED_SNAPSHOT, url
    raise HTTPError(url, 404, "not found", None, None)


plan = plan_snapshot(checkout, read_snapshot_or_feeds, now, pages_event="push")
assert plan.publish and plan.content == published

plan = plan_snapshot(checkout, read_snapshot_or_feeds, now, pages_event="schedule")
assert not plan.publish and plan.content is None and len(plan.warnings) == 1

try:
    plan_snapshot(checkout, snapshot_missing, now, pages_event="push")
    raise AssertionError("a code push must not publish the older checkout snapshot")
except ValueError as error:
    assert "cannot read published snapshot" in str(error)

print("ok")
