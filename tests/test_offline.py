"""Offline self-check for the parser and merge rules (no network). Run: python tests/test_offline.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from fetch import merge, parse, parse_fx, parse_taifex  # noqa: E402

# 2026-11-28 10:00 Taipei = 1795831200000; second sell point the same day must win
day = 1795831200000
pts = lambda vals: ",".join(f"[ {day + i * 86400000}, {v} ]" for i, v in enumerate(vals))
buy = [14040] * 30
sell = [14740] * 30
html = f"var buy = [ {pts(buy)} ];\nvar sell = [ {pts(sell)}, [ {day + 3600000}, 14800 ] ];"

rows = parse(html)
assert len(rows) == 30, len(rows)
assert rows[0] == {"date": "2026-11-28", "sell": 14800, "buy": 14040}, rows[0]

merged = merge([{"date": "2000-01-01", "sell": 1, "buy": 1}, {"date": "2026-11-28", "sell": 1, "buy": 1}], rows)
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

tx = parse_taifex([{"Date": f"202611{d:02d}", "USD/NTD": "32.935", "RMB/NTD": "4.949604"} for d in range(1, 11)])
assert list(tx) == ["CNY"] and tx["CNY"][0] == {"date": "2026-11-01", "rate": 4.949604}, tx  # no converted currencies

print("ok")
