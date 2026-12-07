"""Înregistrare de verificare: apelează stub-ul și afirmă contractul din lucrare (Laboratorul 5)."""
import json
from fastapi.testclient import TestClient

import main

SHEL = "5f0c3a2e-8b1d-4c6a-9e2f-1a7b3c9d4e01"
AZN = "a3d91f07-2c4e-4b8a-8f13-6e2d5c7b9a10"
HSBA = "c8e2b4d1-7f3a-4e95-a1c6-0b9d8e7f6a21"
BPDOT = "e1f4a7c2-9b3d-4f60-b8e5-2a1c3d4e5f32"
NEWL = "f3b8d1e6-4a2c-4d97-a3f8-8c9d0e1f2a65"
OLDX = "d4c3b2a1-0f9e-4d8c-8b7a-6a5b4c3d2e76"
UNKNOWN = "00000000-0000-4000-8000-000000000000"

main.WATCHLISTS.clear()
c = TestClient(main.app)
A = {"Authorization": "Bearer alice-token"}
B = {"Authorization": "Bearer bob-token"}


def ok(msg):
    print("ok ", msg)


def code(r):
    return r.json()["error"]["code"]


r = c.get("/v1/overview"); assert r.status_code == 401 and code(r) == "authentication_required"; ok("no token: 401 authentication_required")
r = c.get("/v1/trending?direction=up", headers=A); assert r.status_code == 400 and code(r) == "invalid_direction"; ok("bad direction: 400 invalid_direction")
r = c.get("/v1/trending", headers=A); assert r.status_code == 400 and code(r) == "invalid_direction"; ok("missing direction: 400 invalid_direction")
r = c.get("/v1/stocks/not-an-id/price", headers=A); assert r.status_code == 400 and code(r) == "invalid_stock_id"; ok("malformed stockId: 400 invalid_stock_id")
r = c.get("/v1/stocks?q=" + "x" * 101, headers=A); assert r.status_code == 400 and code(r) == "invalid_query"; ok("q too long: 400 invalid_query")
r = c.get(f"/v1/stocks/{SHEL}/history?range=2Y", headers=A); assert r.status_code == 400 and code(r) == "invalid_range"; ok("bad range: 400 invalid_range")
r = c.get("/v1/stocks?limit=101", headers=A); assert r.status_code == 400 and code(r) == "invalid_limit"; ok("limit 101: 400 invalid_limit")
r = c.get("/v1/stocks?indexGroup=FTSE_900", headers=A); assert r.status_code == 400 and code(r) == "invalid_index_group"; ok("bad indexGroup: 400 invalid_index_group")
r = c.get("/v1/stocks?cursor=garbage", headers=A); assert r.status_code == 400 and code(r) == "invalid_cursor"; ok("malformed cursor: 400 invalid_cursor")
r = c.get(f"/v1/stocks/{UNKNOWN}", headers=A); assert r.status_code == 404 and code(r) == "stock_not_found"; ok("unknown stock: 404 stock_not_found")

r = c.get("/v1/stocks?sector=Energy&limit=1", headers=A); assert r.status_code == 200
p1 = r.json(); assert len(p1["stocks"]) == 1 and p1["nextCursor"]
r = c.get("/v1/stocks?sector=Energy&limit=1&cursor=" + p1["nextCursor"], headers=A); p2 = r.json()
assert p2["stocks"][0]["stockId"] != p1["stocks"][0]["stockId"] and p2["nextCursor"] is None
ok("filtered page and keyset pagination: no duplicate, last page nextCursor null")
r = c.get("/v1/stocks?q=ZZZ", headers=A); assert r.status_code == 200 and r.json() == {"stocks": [], "nextCursor": None}; ok("empty page: stocks [] and nextCursor null")
r = c.get("/v1/stocks?sector=Financials&cursor=" + p1["nextCursor"], headers=A)
assert r.status_code == 400 and code(r) == "invalid_cursor"; ok("cursor reused with other query parameters: 400 invalid_cursor")
r = c.get("/v1/stocks?q=OLDX", headers=A); assert r.json()["stocks"] == []; ok("delisted Stock is not listed")

q = c.get(f"/v1/stocks/{HSBA}/price", headers=A).json()
assert q["price"] is None and q["freshness"] == "unavailable" and q["change"] is None; ok("unavailable price: 200, price null, never zero")
assert c.get(f"/v1/stocks/{SHEL}/price", headers=A).json()["freshness"] == "delayed"; ok("price within 25 min: delayed")
assert c.get(f"/v1/stocks/{AZN}/price", headers=A).json()["freshness"] == "aged"; ok("price 25-45 min old: aged")
assert c.get(f"/v1/stocks/{BPDOT}/price", headers=A).json()["freshness"] == "closing"; ok("previous-session close in first 45 min: closing")
n = c.get(f"/v1/stocks/{NEWL}/price", headers=A).json()
assert n["price"] == "245.0" and n["change"] is None and n["changePercent"] is None; ok("new listing: change and changePercent null, never 0")
rank = {s["ticker"] for g in c.get("/v1/overview", headers=A).json().values() if isinstance(g, list) for s in g}
assert "NEWL" not in rank and "HSBA" not in rank and "OLDX" not in rank; ok("new, unavailable and delisted Stocks are not ranked")

t1 = c.get("/v1/trending?direction=gainers&limit=1", headers=A).json()
t2 = c.get("/v1/trending?direction=gainers&limit=1&cursor=" + t1["nextCursor"], headers=A).json()
assert t1["stocks"][0]["ticker"] == "AZN" and t2["stocks"][0]["ticker"] == "SHEL" and t2["nextCursor"] is None
ok("trending: ranked by changePercent, pages do not repeat a Stock")

r = c.put(f"/v1/watchlist/items/{SHEL}", headers=A); assert r.status_code == 201; ok("first add: 201")
r = c.put(f"/v1/watchlist/items/{SHEL}", headers=A); assert r.status_code == 200; ok("repeated add: 200")
r = c.put(f"/v1/watchlist/items/{OLDX}", headers=A); assert r.status_code == 409 and code(r) == "stock_inactive"; ok("add delisted: 409 stock_inactive")
assert len(c.get("/v1/watchlist", headers=A).json()["items"]) == 1 and c.get("/v1/watchlist", headers=B).json()["items"] == []
ok("Watchlist owner comes from the token: Alice has 1 item, Bob has 0")
assert c.get(f"/v1/stocks/{SHEL}", headers=A).json()["inWatchlist"] is True and c.get(f"/v1/stocks/{SHEL}", headers=B).json()["inWatchlist"] is False
ok("inWatchlist reflects only the caller's own Watchlist")
r = c.delete(f"/v1/watchlist/items/{SHEL}", headers=A); assert r.status_code == 204; ok("remove: 204")
r = c.delete(f"/v1/watchlist/items/{SHEL}", headers=A); assert r.status_code == 204; ok("repeated remove: 204")

s = json.load(open("openapi.json"))
ops = [(p, m, o) for p, v in s["paths"].items() for m, o in v.items()]
assert len(s["paths"]) == 8 and len(ops) == 9 and not any("422" in o["responses"] for _, _, o in ops)
assert all({"bearerAuth": []} in o["security"] for _, _, o in ops)
ok("OpenAPI: 8 paths, 9 operations, no 422 responses, bearerAuth declared on every operation")
ids = {o["operationId"] for _, _, o in ops}
assert ids == {"getOverview", "listTrending", "listStocks", "getStock", "getPrice", "getHistory", "listWatchlist", "addToWatchlist", "removeFromWatchlist"}
ok("stable operationIds: " + ", ".join(sorted(ids)))
assert "enum" not in s["components"]["schemas"]["PriceQuote"]["properties"]["freshness"]
ok("freshness is a plain string, not an enum")
ex = s["paths"]["/v1/stocks"]["get"]["responses"]["200"]["content"]["application/json"]["examples"]["empty page"]["value"]
assert "nextCursor" in ex and ex["nextCursor"] is None
ex = s["paths"]["/v1/stocks/{stockId}/price"]["get"]["responses"]["200"]["content"]["application/json"]["examples"]["unavailable"]["value"]
assert "price" in ex and ex["price"] is None
ok("documented examples keep their null fields (nextCursor, price)")
print("all checks passed")
