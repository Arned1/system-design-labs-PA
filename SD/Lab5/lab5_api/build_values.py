"""Citește sursa durabilă (SQLite) și produce valorile JSON pentru cache. Rulat ca pas 2 din transcriere."""
import sqlite3, json, sys
db = sqlite3.connect("market.db"); db.row_factory = sqlite3.Row
CACHED_AT = sys.argv[2] if len(sys.argv) > 2 else "2026-11-30T09:46:10Z"
if sys.argv[1] == "price":
    ticker = sys.argv[3]
    r = db.execute("""SELECT s.ticker, l.price, s.currency, l.previous_close, l.provider_time
                      FROM latest_price l JOIN stock s USING (ticker) WHERE s.ticker=?""", (ticker,)).fetchone()
    print(json.dumps({"ticker": r["ticker"], "price": f'{r["price"]:.1f}', "unit": r["currency"],
        "previous_close": f'{r["previous_close"]:.1f}', "provider_time": r["provider_time"],
        "cached_at": CACHED_AT, "schema": 1}, separators=(",", ":")))
else:
    rows = db.execute("""SELECT s.ticker, s.name, l.price, s.currency, l.previous_close, l.provider_time,
                         (l.price - l.previous_close) * 100.0 / l.previous_close AS pct
                         FROM latest_price l JOIN stock s USING (ticker)""").fetchall()
    def item(r): return {"ticker": r["ticker"], "name": r["name"], "price": f'{r["price"]:.1f}', "unit": r["currency"],
        "previous_close": f'{r["previous_close"]:.1f}', "change_pct": f'{r["pct"]:.2f}', "provider_time": r["provider_time"]}
    gain = sorted([r for r in rows if r["pct"] > 0], key=lambda r: (-r["pct"], r["ticker"]))[:3]
    loss = sorted([r for r in rows if r["pct"] < 0], key=lambda r: (r["pct"], r["ticker"]))[:3]
    times = sorted(r["provider_time"] for r in rows)
    print(json.dumps({"market": "LSE_MAIN", "top_n": 3, "metric": "change_pct_vs_previous_close",
        "gainers": [item(r) for r in gain], "losers": [item(r) for r in loss],
        "oldest_provider_time": times[0], "newest_provider_time": times[-1],
        "computed_at": CACHED_AT, "schema": 1}, separators=(",", ":")))
