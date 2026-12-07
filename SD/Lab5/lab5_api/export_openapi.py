"""Generează openapi.yaml și openapi.json din aplicația FastAPI (main.py).

Exemplele de răspuns se obțin chemând efectiv stub-ul (TestClient), deci documentul și codul nu se contrazic.
Se adaugă după generare, pentru că FastAPI scoate valorile null din exemple, iar null-urile sunt tocmai
faptele importante (price null = indisponibil, nextCursor null = ultima pagină).
"""
import json
import yaml
from fastapi.testclient import TestClient

import main

SHEL = "5f0c3a2e-8b1d-4c6a-9e2f-1a7b3c9d4e01"
AZN = "a3d91f07-2c4e-4b8a-8f13-6e2d5c7b9a10"
HSBA = "c8e2b4d1-7f3a-4e95-a1c6-0b9d8e7f6a21"
BPDOT = "e1f4a7c2-9b3d-4f60-b8e5-2a1c3d4e5f32"
OLDX = "d4c3b2a1-0f9e-4d8c-8b7a-6a5b4c3d2e76"

main.WATCHLISTS.clear()
c = TestClient(main.app)
A = {"Authorization": "Bearer alice-token"}
E: dict = {}


def add(path, method, status, name, value):
    E.setdefault((path, method, status), {})[name] = value


def get(url):
    r = c.get(url, headers=A)
    assert r.status_code == 200, (url, r.status_code, r.text)
    return r.json()


add("/v1/overview", "get", 200, "gainers and losers", get("/v1/overview"))
add("/v1/trending", "get", 200, "first page, more to follow", get("/v1/trending?direction=gainers&limit=1"))
add("/v1/trending", "get", 200, "empty list", {"stocks": [], "nextCursor": None})
add("/v1/stocks", "get", 200, "filtered page", get("/v1/stocks?sector=Energy&indexGroup=FTSE_100&limit=20"))
add("/v1/stocks", "get", 200, "empty page", get("/v1/stocks?q=zzz"))
add("/v1/stocks/{stockId}", "get", 200, "active Stock", get(f"/v1/stocks/{SHEL}"))
add("/v1/stocks/{stockId}", "get", 200, "delisted Stock", get(f"/v1/stocks/{OLDX}"))
add("/v1/stocks/{stockId}/price", "get", 200, "delayed", get(f"/v1/stocks/{SHEL}/price"))
add("/v1/stocks/{stockId}/price", "get", 200, "aged", get(f"/v1/stocks/{AZN}/price"))
add("/v1/stocks/{stockId}/price", "get", 200, "closing", get(f"/v1/stocks/{BPDOT}/price"))
add("/v1/stocks/{stockId}/price", "get", 200, "unavailable", get(f"/v1/stocks/{HSBA}/price"))
hist = get(f"/v1/stocks/{SHEL}/history?range=1M")
hist["points"] = hist["points"][:3]                       # scurtat în document
add("/v1/stocks/{stockId}/history", "get", 200, "1M daily points (shortened)", hist)
add("/v1/stocks/{stockId}/history", "get", 200, "no history yet", get(f"/v1/stocks/{HSBA}/history?range=1M"))
add("/v1/watchlist", "get", 200, "empty Watchlist", get("/v1/watchlist"))
r = c.put(f"/v1/watchlist/items/{SHEL}", headers=A); assert r.status_code == 201
add("/v1/watchlist/items/{stockId}", "put", 201, "newly added", r.json())
r = c.put(f"/v1/watchlist/items/{SHEL}", headers=A); assert r.status_code == 200
add("/v1/watchlist/items/{stockId}", "put", 200, "already present", r.json())
add("/v1/watchlist", "get", 200, "one item", get("/v1/watchlist"))
main.WATCHLISTS.clear()


def err(code, message):
    return {"error": {"code": code, "message": message}}


BAD = {"/v1/trending": ("invalid_direction", "direction must be gainers or losers"),
       "/v1/stocks": ("invalid_query", "q must be at most 100 characters"),
       "/v1/stocks/{stockId}": ("invalid_stock_id", "stockId must be a well-formed id"),
       "/v1/stocks/{stockId}/price": ("invalid_stock_id", "stockId must be a well-formed id"),
       "/v1/stocks/{stockId}/history": ("invalid_range", "range must be 1M, 3M, 6M, 1Y or 5Y"),
       "/v1/watchlist": ("invalid_limit", "limit must be a whole number from 1 to 100"),
       "/v1/watchlist/items/{stockId}": ("invalid_stock_id", "stockId must be a well-formed id")}
main.app.openapi_schema = None
base = main.get_openapi(title=main.app.title, version=main.app.version, routes=main.app.routes)
for path, ops in base["paths"].items():
    for method, op in ops.items():
        for status in op["responses"]:
            if status == "401":
                add(path, method, 401, "no token", err("authentication_required", "Missing, expired or invalid token"))
            elif status == "400":
                code, msg = BAD[path]
                add(path, method, 400, code, err(code, msg))
            elif status == "404":
                add(path, method, 404, "unknown Stock", err("stock_not_found", "No Stock exists with this id"))
            elif status == "409":
                add(path, method, 409, "delisted Stock", err("stock_inactive", "A delisted Stock cannot be added to a Watchlist"))
            elif status == "429":
                add(path, method, 429, "rate limited", err("rate_limited", "Too many requests, retry after the Retry-After time"))
            elif status == "503":
                add(path, method, 503, "unavailable", err("service_unavailable", "The service cannot complete the request now"))

main.EXAMPLES.update(E)
main.app.openapi_schema = None
schema = main.app.openapi()

with open("openapi.json", "w", encoding="utf8") as f:
    json.dump(schema, f, indent=2, ensure_ascii=False)
with open("openapi.yaml", "w", encoding="utf8") as f:
    yaml.safe_dump(schema, f, sort_keys=False, allow_unicode=True)
with open("examples.json", "w", encoding="utf8") as f:
    json.dump({f"{m.upper()} {p} {s}": v for (p, m, s), v in E.items()}, f, indent=2, ensure_ascii=False)

ops = sum(len(v) for v in schema["paths"].values())
print(f"OpenAPI {schema['openapi']}: {len(schema['paths'])} paths, {ops} operations -> openapi.yaml, openapi.json")
