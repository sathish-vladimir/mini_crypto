
from dotenv import load_dotenv

load_dotenv()

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Literal

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

import coingecko as cg
import db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("crypto")

REFRESH_SECONDS = int(os.getenv("REFRESH_SECONDS", "300")) 


#  fetch from Coingecko - save in mysql

async def refresh_market_data() -> None:
    try:
        coins = await cg.fetch_markets()
        db.upsert_coins(coins)
        log.info("saved %d coins from CoinGecko", len(coins))
        db.save_global(await cg.fetch_global())
        log.info("saved global market stats")
    except cg.UpstreamError as exc:
        log.warning("CoinGecko fetch failed: %s", exc)


async def refresh_loop() -> None:
    while True:
        await asyncio.sleep(REFRESH_SECONDS)
        await refresh_market_data()


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()                
    await refresh_market_data()
    task = asyncio.create_task(refresh_loop())
    yield
    task.cancel()


app = FastAPI(title="Mini Crypto API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)


def _iso(ts: int | None) -> str | None:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat() if ts else None



@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/coins")
def list_coins(
    search: str | None = Query(None, description="match name or symbol"),
    sort: Literal["market_cap", "rank", "price", "volume", "change_24h", "change_7d", "name"] = "market_cap",
    order: Literal["asc", "desc"] = "desc",
    filter: Literal["all", "gainers", "losers"] = "all",
    cap_tier: Literal["large", "mid", "small"] | None = None,
    min_price: float | None = Query(None, ge=0),
    max_price: float | None = Query(None, ge=0),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=100),
):
    items, total = db.query_coins(
        search, sort, order, filter, cap_tier, min_price, max_price, page, per_page
    )
    return {
        "items": items,
        "total": total,
        "page": page,
        "per_page": per_page,
        "has_more": page * per_page < total,
        "updated_at": _iso(db.last_updated()),
    }


@app.get("/market/stats")
def market_stats():
    saved = db.get_global()
    stats = saved["data"] if saved else {}
    gainers, losers = db.top_movers(5)
    return {
        **stats,
        "top_gainers": gainers,
        "top_losers": losers,
        "updated_at": _iso(saved["updated_at"]) if saved else None,
    }