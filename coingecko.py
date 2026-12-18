"""Gets market data from the CoinGecko keyless API (no signup, no key)."""
import httpx

BASE_URL = "https://api.coingecko.com/api/v3"
HEADERS = {"accept": "application/json", "user-agent": "mini-crypto-app/1.0"}


class UpstreamError(Exception):
    """CoinGecko could not give us data right now."""


async def _get(path: str, params: dict | None = None):
    try:
        async with httpx.AsyncClient(base_url=BASE_URL, headers=HEADERS, timeout=15) as client:
            response = await client.get(path, params=params)
    except httpx.HTTPError as exc:
        raise UpstreamError(f"network error: {exc.__class__.__name__}") from exc

    if response.status_code == 429:
        raise UpstreamError("rate limited (429)")
    if response.status_code >= 400:
        raise UpstreamError(f"HTTP {response.status_code}")
    return response.json()


# Top 100 coins: price, market cap, volume, supply and a 7 day price list
async def fetch_markets() -> list[dict]:
    data = await _get(
        "/coins/markets",
        {
            "vs_currency": "usd",
            "order": "market_cap_desc",
            "per_page": 100,
            "page": 1,
            "sparkline": "true",
            "price_change_percentage": "24h,7d",
        },
    )
    if not isinstance(data, list) or not data:
        raise UpstreamError("unexpected /coins/markets response")
    return [_clean_coin(c) for c in data]


async def fetch_global() -> dict:
    data = (await _get("/global")).get("data")
    if not data:
        raise UpstreamError("unexpected /global response")
    return {
        "total_market_cap": (data.get("total_market_cap") or {}).get("usd"),
        "total_volume": (data.get("total_volume") or {}).get("usd"),
        "btc_dominance": (data.get("market_cap_percentage") or {}).get("btc"),
        "eth_dominance": (data.get("market_cap_percentage") or {}).get("eth"),
        "market_cap_change_24h": data.get("market_cap_change_percentage_24h_usd"),
        "active_cryptocurrencies": data.get("active_cryptocurrencies"),
        "markets": data.get("markets"),
    }


def _clean_coin(c: dict) -> dict:
    return {
        "id": c["id"],
        "symbol": (c.get("symbol") or "").upper(),
        "name": c.get("name"),
        "image": c.get("image"),
        "current_price": c.get("current_price"),
        "market_cap": c.get("market_cap"),
        "market_cap_rank": c.get("market_cap_rank"),
        "total_volume": c.get("total_volume"),
        "high_24h": c.get("high_24h"),
        "low_24h": c.get("low_24h"),
        "price_change_pct_24h": c.get("price_change_percentage_24h"),
        "price_change_pct_7d": c.get("price_change_percentage_7d_in_currency"),
        "circulating_supply": c.get("circulating_supply"),
        "total_supply": c.get("total_supply"),
        "max_supply": c.get("max_supply"),
        "ath": c.get("ath"),
        "sparkline": (c.get("sparkline_in_7d") or {}).get("price") or [],
    }