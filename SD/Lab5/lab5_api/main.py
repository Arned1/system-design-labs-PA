"""Dashboard API v1 (LSE) - contract-first STUB pentru Laboratorul 5.

Toate handlerele returnează date fixe, sintetice (NU sunt cotații reale), calculate la un moment
înghețat (NOW). Scopul este să genereze documentul OpenAPI și să verifice contractul din lucrare,
nu să implementeze Dashboard-ul. Câmpurile stocate sunt snake_case, API-ul este camelCase.
"""
import base64
import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, Path, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

# Piața LSE: în noiembrie ora Londrei = UTC. Momentul înghețat face răspunsurile deterministe.
NOW = datetime(2026, 11, 30, 8, 30, tzinfo=timezone.utc)


# ----------------------------------------------------------------------------------------------
# Modele (snake_case în cod, camelCase în API)
# ----------------------------------------------------------------------------------------------
class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Quote(ApiModel):
    """Valori derivate pentru un preț. Nu se stochează; se calculează la fiecare răspuns."""
    price: Optional[str]            # șir zecimal sau null; niciodată zero pentru "lipsă"
    quote_unit: str                 # GBX (pence), GBP, USD sau EUR
    change: Optional[str]           # null dacă nu există previous_close
    change_percent: Optional[str]   # null dacă nu există previous_close
    freshness: str                  # delayed | aged | closing | unavailable (valorile necunoscute = unavailable)
    provider_time: Optional[str]    # ora furnizorului (UTC) sau null


class StockRef(ApiModel):
    stock_id: UUID
    ticker: str
    name: str


class RankedStock(Quote, StockRef):
    """Identitatea apare prima în JSON (Pydantic colectează câmpurile bazelor în ordine inversă)."""


class Overview(ApiModel):
    gainers: list[RankedStock]
    losers: list[RankedStock]
    computed_at: str


class TrendingPage(ApiModel):
    stocks: list[RankedStock]
    next_cursor: Optional[str]


class StockSummary(ApiModel):
    stock_id: UUID
    ticker: str
    name: str
    sector: Optional[str]
    index_group: str
    quote_unit: str


class StockPage(ApiModel):
    stocks: list[StockSummary]
    next_cursor: Optional[str]


class StockDetail(StockSummary):
    active: bool
    in_watchlist: bool


class StockIdOnly(ApiModel):
    stock_id: UUID


class PriceQuote(Quote, StockIdOnly):
    pass


class HistoryPoint(ApiModel):
    trading_date: str
    close_price: str


class History(ApiModel):
    stock_id: UUID
    range: str
    quote_unit: str
    points: list[HistoryPoint]
    missing_recent_days: int        # zile de tranzacționare încheiate care lipsesc la sfârșitul seriei


class WatchlistItem(RankedStock):
    added_at: str
    active: bool


class WatchlistPage(ApiModel):
    items: list[WatchlistItem]
    next_cursor: Optional[str]


class ErrorBody(ApiModel):
    code: str
    message: str


class ErrorResponse(ApiModel):
    error: ErrorBody


# ----------------------------------------------------------------------------------------------
# Date sintetice (fixe)
# ----------------------------------------------------------------------------------------------
def _t(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


# stock_id, ticker, name, sector, index_group, quote_unit, active, price, previous_close, provider_time
_STOCKS = [
    ("5f0c3a2e-8b1d-4c6a-9e2f-1a7b3c9d4e01", "SHEL", "Shell plc", "Energy", "FTSE_100", "GBX", True, "2745.5", "2731.0", "2026-11-30T08:15:00Z"),
    ("a3d91f07-2c4e-4b8a-8f13-6e2d5c7b9a10", "AZN", "AstraZeneca plc", "Health Care", "FTSE_100", "GBX", True, "11020.0", "10890.0", "2026-11-30T08:00:00Z"),
    ("c8e2b4d1-7f3a-4e95-a1c6-0b9d8e7f6a21", "HSBA", "HSBC Holdings plc", "Financials", "FTSE_100", "GBX", True, None, None, None),
    ("e1f4a7c2-9b3d-4f60-b8e5-2a1c3d4e5f32", "BP.", "BP p.l.c.", "Energy", "FTSE_100", "GBX", True, "455.3", "461.9", "2026-11-27T16:35:00Z"),
    ("b7a6d5c4-3e2f-4a1b-9c8d-7e6f5a4b3c43", "VOD", "Vodafone Group Plc", "Communication Services", "FTSE_100", "GBX", True, "71.2", "72.6", "2026-11-30T08:10:00Z"),
    ("f3b8d1e6-4a2c-4d97-a3f8-8c9d0e1f2a65", "NEWL", "Example Newco plc", None, "OTHER", "GBX", True, "245.0", None, "2026-11-30T08:15:00Z"),
    ("d4c3b2a1-0f9e-4d8c-8b7a-6a5b4c3d2e76", "OLDX", "Example Delisted plc", "Industrials", "FTSE_250", "GBX", False, None, None, None),
]
STOCKS = {
    s[0]: dict(stock_id=s[0], ticker=s[1], name=s[2], sector=s[3], index_group=s[4], quote_unit=s[5],
               active=s[6], price=s[7], previous_close=s[8], provider_time=s[9])
    for s in _STOCKS
}
WATCHLISTS: dict[str, dict[str, str]] = {}          # owner_user_id -> {stock_id: added_at}
SAMPLE_DAYS = ["2026-11-18", "2026-11-19", "2026-11-20", "2026-11-23", "2026-11-24", "2026-11-25", "2026-11-26", "2026-11-27"]
TOKENS = {"alice-token": "u-7c21a9e4", "bob-token": "u-91d0b3f2"}   # token sintetic -> subiect


# ----------------------------------------------------------------------------------------------
# Reguli derivate
# ----------------------------------------------------------------------------------------------
def _dec(s: str) -> Decimal:
    return Decimal(s)


def classify(provider_time: Optional[str]) -> str:
    """Regula de vechime din Laboratoarele 2-4, calculată din provider_time."""
    if provider_time is None:
        return "unavailable"
    pt = _t(provider_time)
    if pt.date() < NOW.date() and NOW.hour * 60 + NOW.minute < 8 * 60 + 45:
        return "closing"            # primele 45 de minute: prețul de închidere anterior (completarea din Lab 4)
    age_min = (NOW - pt).total_seconds() / 60
    if age_min <= 25:
        return "delayed"
    if age_min <= 45:
        return "aged"
    return "unavailable"


def quote_fields(s: dict) -> dict:
    fresh = classify(s["provider_time"])
    if fresh == "unavailable" or s["price"] is None:
        return dict(price=None, quote_unit=s["quote_unit"], change=None, change_percent=None,
                    freshness="unavailable", provider_time=s["provider_time"])
    change = pct = None
    if s["previous_close"] is not None:
        diff = _dec(s["price"]) - _dec(s["previous_close"])
        change = str(diff.quantize(Decimal("0.1"), ROUND_HALF_UP))
        pct = str((diff / _dec(s["previous_close"]) * 100).quantize(Decimal("0.01"), ROUND_HALF_UP))
    return dict(price=s["price"], quote_unit=s["quote_unit"], change=change, change_percent=pct,
                freshness=fresh, provider_time=s["provider_time"])


def ranked(s: dict) -> RankedStock:
    return RankedStock(stock_id=s["stock_id"], ticker=s["ticker"], name=s["name"], **quote_fields(s))


def summary(s: dict) -> StockSummary:
    return StockSummary(stock_id=s["stock_id"], ticker=s["ticker"], name=s["name"], sector=s["sector"],
                        index_group=s["index_group"], quote_unit=s["quote_unit"])


def eligible_ranked(direction: str) -> list[dict]:
    """Clasament: active, cu preț și previous_close, vechime diferită de unavailable; fără listări noi."""
    rows = []
    for s in STOCKS.values():
        q = quote_fields(s)
        if s["active"] and q["freshness"] != "unavailable" and q["change_percent"] is not None:
            rows.append((Decimal(q["change_percent"]), s))
    if direction == "gainers":
        rows = [r for r in rows if r[0] > 0]
        rows.sort(key=lambda r: (-r[0], r[1]["ticker"], r[1]["stock_id"]))
    else:
        rows = [r for r in rows if r[0] < 0]
        rows.sort(key=lambda r: (r[0], r[1]["ticker"], r[1]["stock_id"]))
    return [r[1] for r in rows]


# ----------------------------------------------------------------------------------------------
# Erori, autentificare, paginare
# ----------------------------------------------------------------------------------------------
class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, headers: Optional[dict] = None):
        self.status, self.code, self.message, self.headers = status, code, message, headers or {}


def error_json(status: int, code: str, message: str, headers: Optional[dict] = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}}, headers=headers)


bearer = HTTPBearer(auto_error=False, scheme_name="bearerAuth", description="Token semnat de acces (Lab 4)")


def current_user(creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer)) -> str:
    """Proprietarul Watchlist-ului vine NUMAI din subiectul tokenului, niciodată din cerere."""
    if creds is None or creds.credentials not in TOKENS:
        raise ApiError(401, "authentication_required", "Missing, expired or invalid token")
    return TOKENS[creds.credentials]


def _qhash(**params) -> str:
    return hashlib.sha1(json.dumps(params, sort_keys=True, default=str).encode()).hexdigest()[:8]


def encode_cursor(last_key: list, qhash: str) -> str:
    return base64.urlsafe_b64encode(json.dumps({"k": last_key, "q": qhash}).encode()).decode().rstrip("=")


def decode_cursor(cursor: str, qhash: str) -> list:
    try:
        raw = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        if raw["q"] != qhash:
            raise ValueError("cursor from a different query")
        return raw["k"]
    except Exception:
        raise ApiError(400, "invalid_cursor", "Cursor is malformed or was issued for a different query")


def page(items: list, key, limit: int, cursor: Optional[str], qhash: str):
    """Paginare keyset: cursorul păstrează valorile de sortare ale ultimului element, nu un offset."""
    if cursor:
        last = decode_cursor(cursor, qhash)
        items = [i for i in items if key(i) > last]
    chunk = items[:limit]
    nxt = encode_cursor(key(chunk[-1]), qhash) if len(items) > limit else None
    return chunk, nxt


def get_stock(stockId: UUID) -> dict:
    s = STOCKS.get(str(stockId))
    if s is None:
        raise ApiError(404, "stock_not_found", "No Stock exists with this id")
    return s


# ----------------------------------------------------------------------------------------------
# Router /v1: autentificarea este declarată o singură dată, pentru toate operațiile
# ----------------------------------------------------------------------------------------------
BAD_REQUEST = {400: {"model": ErrorResponse, "description": "The request itself is wrong; repeating it will not help"}}
COMMON_ERRORS = {
    401: {"model": ErrorResponse, "description": "Missing, expired or invalid token"},
    429: {"model": ErrorResponse, "description": "Too many requests; Retry-After header included"},
    503: {"model": ErrorResponse, "description": "Store unreachable or fallback limit full; Retry-After when a wait is known"},
}
NOT_FOUND = {**BAD_REQUEST, 404: {"model": ErrorResponse, "description": "Well-formed stockId that matches no Stock"}}

router = APIRouter(prefix="/v1", dependencies=[Depends(bearer)], responses=COMMON_ERRORS)


@router.get("/overview", response_model=Overview, operation_id="getOverview", tags=["Market"],
            summary="Market overview: top 3 gainers and top 3 losers")
def get_overview(user: str = Depends(current_user)):
    return Overview(gainers=[ranked(s) for s in eligible_ranked("gainers")[:3]],
                    losers=[ranked(s) for s in eligible_ranked("losers")[:3]],
                    computed_at="2026-11-30T08:29:10Z")


@router.get("/trending", response_model=TrendingPage, operation_id="listTrending", tags=["Market"],
            summary="Trending Stocks, one ranked page", responses=BAD_REQUEST)
def list_trending(
    direction: Literal["gainers", "losers"] = Query(..., description="gainers or losers"),
    limit: int = Query(20, ge=1, le=100),
    cursor: Optional[str] = Query(None, max_length=300, description="nextCursor of the previous page, same query"),
    user: str = Depends(current_user),
):
    qh = _qhash(direction=direction)
    rows = [(float(quote_fields(s)["change_percent"]) * (-1 if direction == "gainers" else 1), s["ticker"], s["stock_id"])
            for s in eligible_ranked(direction)]
    chunk, nxt = page(rows, lambda r: list(r), limit, cursor, qh)
    return TrendingPage(stocks=[ranked(STOCKS[r[2]]) for r in chunk], next_cursor=nxt)


@router.get("/stocks", response_model=StockPage, operation_id="listStocks", tags=["Stocks"],
            summary="Search by name or ticker and filter by sector or index group", responses=BAD_REQUEST)
def list_stocks(
    q: Optional[str] = Query(None, max_length=100, description="Matches name or ticker, trimmed; empty means no search"),
    sector: Optional[str] = Query(None, description="Exact sector name; an unknown sector gives an empty page"),
    indexGroup: Optional[Literal["FTSE_100", "FTSE_250", "FTSE_SMALLCAP", "OTHER"]] = Query(None),
    limit: int = Query(20, ge=1, le=100),
    cursor: Optional[str] = Query(None, max_length=300),
    user: str = Depends(current_user),
):
    text = (q or "").strip().lower()
    rows = [s for s in STOCKS.values() if s["active"]
            and (not text or text in s["ticker"].lower() or text in s["name"].lower())
            and (sector is None or s["sector"] == sector)
            and (indexGroup is None or s["index_group"] == indexGroup)]
    rows.sort(key=lambda s: (s["ticker"], s["stock_id"]))
    chunk, nxt = page(rows, lambda s: [s["ticker"], s["stock_id"]], limit, cursor,
                      _qhash(q=text, sector=sector, indexGroup=indexGroup))
    return StockPage(stocks=[summary(s) for s in chunk], next_cursor=nxt)


@router.get("/stocks/{stockId}", response_model=StockDetail, operation_id="getStock", tags=["Stocks"],
            summary="Stock reference data and whether the caller saved it", responses=NOT_FOUND)
def get_stock_detail(stockId: UUID = Path(...), user: str = Depends(current_user)):
    s = get_stock(stockId)
    saved = s["stock_id"] in WATCHLISTS.get(user, {})
    return StockDetail(**summary(s).model_dump(), active=s["active"], in_watchlist=saved)


@router.get("/stocks/{stockId}/price", response_model=PriceQuote, operation_id="getPrice", tags=["Stocks"],
            summary="Latest accepted price with change and freshness", responses=NOT_FOUND)
def get_price(stockId: UUID = Path(...), user: str = Depends(current_user)):
    s = get_stock(stockId)
    return PriceQuote(stock_id=s["stock_id"], **quote_fields(s))


@router.get("/stocks/{stockId}/history", response_model=History, operation_id="getHistory", tags=["Stocks"],
            summary="Daily closing prices for a range", responses=NOT_FOUND)
def get_history(stockId: UUID = Path(...),
                range: Literal["1M", "3M", "6M", "1Y", "5Y"] = Query("1M", description="Daily points for the range"),
                user: str = Depends(current_user)):
    s = get_stock(stockId)
    days = {"1M": 22, "3M": 66, "6M": 130, "1Y": 260, "5Y": 1300}[range]
    sample = SAMPLE_DAYS[-min(days, len(SAMPLE_DAYS)):]      # stub: cel mult 8 puncte fixe, în ordine cronologică
    pts = [] if s["price"] is None else [HistoryPoint(trading_date=d, close_price=s["price"]) for d in sample]
    return History(stock_id=s["stock_id"], range=range, quote_unit=s["quote_unit"], points=pts, missing_recent_days=0)


@router.get("/watchlist", response_model=WatchlistPage, operation_id="listWatchlist", tags=["Watchlist"],
            summary="The caller's own Watchlist, one page", responses=BAD_REQUEST)
def list_watchlist(limit: int = Query(20, ge=1, le=100),
                   cursor: Optional[str] = Query(None, max_length=300),
                   user: str = Depends(current_user)):
    mine = WATCHLISTS.get(user, {})
    rows = sorted(((added, STOCKS[sid]["ticker"], sid) for sid, added in mine.items()),
                  key=lambda r: (_neg(r[0]), r[1], r[2]))
    chunk, nxt = page(rows, lambda r: [_neg(r[0]), r[1], r[2]], limit, cursor, _qhash(owner="token"))
    return WatchlistPage(items=[item(STOCKS[r[2]], r[0]) for r in chunk], next_cursor=nxt)


def _neg(ts: str) -> str:
    """Cheie pentru ordinea 'cele mai noi primele' (invers lexicografic pe un timestamp ISO)."""
    return "".join(chr(0x10FFFF - ord(c)) for c in ts)


def item(s: dict, added_at: str) -> WatchlistItem:
    return WatchlistItem(stock_id=s["stock_id"], ticker=s["ticker"], name=s["name"], added_at=added_at,
                         active=s["active"], **quote_fields(s))


@router.put("/watchlist/items/{stockId}", response_model=WatchlistItem, operation_id="addToWatchlist",
            tags=["Watchlist"], summary="Add a Stock to the caller's Watchlist (idempotent)",
            responses={**NOT_FOUND, 200: {"model": WatchlistItem, "description": "Already in the Watchlist, no change"},
                       409: {"model": ErrorResponse, "description": "Delisted Stock cannot be added"}},
            status_code=201)
def add_to_watchlist(response: Response, stockId: UUID = Path(...), user: str = Depends(current_user)):
    s = get_stock(stockId)
    mine = WATCHLISTS.setdefault(user, {})
    if s["stock_id"] in mine:
        response.status_code = 200
        return item(s, mine[s["stock_id"]])
    if not s["active"]:
        raise ApiError(409, "stock_inactive", "A delisted Stock cannot be added to a Watchlist")
    mine[s["stock_id"]] = "2026-11-30T08:25:00Z"
    return item(s, mine[s["stock_id"]])


@router.delete("/watchlist/items/{stockId}", status_code=204, operation_id="removeFromWatchlist", tags=["Watchlist"],
               summary="Remove a Stock from the caller's Watchlist (idempotent)", responses=NOT_FOUND)
def remove_from_watchlist(stockId: UUID = Path(...), user: str = Depends(current_user)):
    s = get_stock(stockId)
    WATCHLISTS.get(user, {}).pop(s["stock_id"], None)
    return Response(status_code=204)


# ----------------------------------------------------------------------------------------------
# Aplicația: erorile de validare devin 400 cu cod specific, nu 422
# ----------------------------------------------------------------------------------------------
app = FastAPI(title="Personal Investment Dashboard API (LSE)", version="1.0.0",
              description="Contract v1 pentru Laboratorul 5. Handlerele sunt stub-uri cu date sintetice.")
app.include_router(router)

PARAM_CODES = {"direction": ("invalid_direction", "direction must be gainers or losers"),
               "range": ("invalid_range", "range must be 1M, 3M, 6M, 1Y or 5Y"),
               "limit": ("invalid_limit", "limit must be a whole number from 1 to 100"),
               "cursor": ("invalid_cursor", "cursor is malformed or was issued for a different query"),
               "q": ("invalid_query", "q must be at most 100 characters"),
               "indexGroup": ("invalid_index_group", "indexGroup must be FTSE_100, FTSE_250, FTSE_SMALLCAP or OTHER"),
               "stockId": ("invalid_stock_id", "stockId must be a well-formed id")}


@app.exception_handler(ApiError)
async def api_error_handler(request: Request, exc: ApiError):
    return error_json(exc.status, exc.code, exc.message, exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    name = str(exc.errors()[0]["loc"][-1])
    code, message = PARAM_CODES.get(name, ("invalid_request", "The request is not valid"))
    return error_json(400, code, message)


# ----------------------------------------------------------------------------------------------
# Documentul OpenAPI: se elimină 422, iar exemplele (inclusiv cele cu null) se adaugă după generare
# ----------------------------------------------------------------------------------------------
EXAMPLES: dict = {}     # {(cale, metodă, status): {nume: valoare}}, completat de export_openapi.py


def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(title=app.title, version=app.version, description=app.description, routes=app.routes)
    for path in schema["paths"].values():
        for op in path.values():
            op["responses"].pop("422", None)
    for (path, method, status), named in EXAMPLES.items():
        content = schema["paths"][path][method]["responses"][str(status)].setdefault("content", {})
        content.setdefault("application/json", {})["examples"] = {
            n: {"summary": n, "value": v} for n, v in named.items()}
    app.openapi_schema = schema
    return schema


app.openapi = custom_openapi
